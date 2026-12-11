"""Record test evidence from the HW console on the bench.

Usage: python hw_console_cases.py <shots_dir> <results_json>
Run from Train-Ctrl_HW with QT_QPA_PLATFORM=offscreen.
"""
import json
import os
import sys
import threading
import traceback

from PySide6.QtCore import QTimer, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
qInstallMessageHandler(lambda k, c, m: None)
app = QGuiApplication(sys.argv[:1])
threading.Timer(300, lambda: os._exit(3)).start()
# Resolve the local controller and shared packages from the bench cwd.
sys.path[:0] = ['.', '..']
import train_ctrl.app as app_mod  # noqa: E402
from train_ctrl import bench as bench_mod  # noqa: E402

SHOTS, OUT = sys.argv[1], sys.argv[2]
os.makedirs(SHOTS, exist_ok=True)
holder, results = {}, []
orig = bench_mod.BenchBackend.__init__


def init(self, *a, **k):
    """Capture the bench backend after its normal initialization."""
    orig(self, *a, **k)
    holder['b'] = self


bench_mod.BenchBackend.__init__ = init

KEYS = ("train_id", "operator", "armed", "manual", "mode_label", "kp", "ki",
        "gains_note", "target_mph", "actual_mph", "commanded_mph",
        "authority_blocks", "target_temp_f", "cabin_temp_f",
        "service_brake", "emergency_brake", "brake_note", "doors_left",
        "doors_right", "interior_lights", "exterior_lights", "announcement",
        "can_announce", "fault_engine", "fault_brake", "fault_pickup",
        "faulted", "power_kw", "clock")


def hardware_console():
    """Return the HW console backend."""
    return holder['b'].backends["HW"]


def snap(backend=None):
    """Read the current console snapshot."""
    s = dict((backend or hardware_console()).snapshot)
    return {k: s.get(k) for k in KEYS}


def shot(name):
    """Save a screenshot of the visible HW console."""
    for w in app.topLevelWindows():
        if w.objectName() == "console-HW" and w.isVisible():
            w.grabWindow().save(os.path.join(SHOTS, name + ".png"))
            return name + ".png"
    return "(no HW window)"


def record(case, action, ok, picture=None, **extra):
    """Record and print a test case result."""
    row = dict(case=case, action=action, ok=bool(ok), shot=picture,
               state=snap(), **extra)
    results.append(row)
    print(("PASS " if ok else "FAIL ") + case + ": " + action, flush=True)


def script():
    """Drive the console and yield delays between actions."""
    b = holder['b']
    # TC-SW spawn rule: first HW, rest SW.
    b.spawn_train(1, "GREEN LINE", "A")
    yield 300
    b.spawn_train(2, "RED LINE", "A")
    yield 300
    b.spawn_train(3, "GREEN LINE", "A")
    yield 500
    hw_ids = [t["id"] for t in b.backends["HW"].trains]
    sw_ids = [t["id"] for t in b.backends["SW"].trains]
    record("spawn", "spawn G-1, R-2, G-3", hw_ids == ["G-1"] and
           sw_ids == ["R-2", "G-3"], hw=hw_ids, sw=sw_ids)
    s = hardware_console()
    s.select_train("G-1")
    b.select_train("G-1")
    yield 300
    record("signed-out", "G-1 selected, nobody signed in",
           snap()["operator"] == "" and not snap()["armed"],
           shot("01-signed-out"))
    s.select_operator(0)
    yield 200
    record("driver-before-gains", "driver sign-in before gains refused",
           snap()["operator"] == "")
    s.select_operator(1)
    yield 400
    record("engineer", "engineer signs in, gains pop-up",
           snap()["operator"] == "engineer", shot("02-gains-popup"))
    s.commission_gains(-5.0, 8000.0)
    yield 400
    st = snap()
    record("negative-kp", "Kp -5 refused", not st["armed"] and
           "negative" in st["gains_note"], shot("03-negative-kp-refused"))
    s.commission_gains(400000.0, 8000.0)
    yield 2500
    st = snap()
    record("gains-set", "Kp 400000 Ki 8000 commissioned", st["armed"] and
           st["kp"] == 400000.0 and st["operator"] == "driver",
           shot("04-gains-set"))
    s.select_operator(1)
    yield 300
    record("engineer-spent", "engineer refused after commissioning",
           snap()["operator"] == "driver")
    # Track signal from the bench.
    b.apply_bench_inputs({"commanded_speed": 40, "authority_blocks": 20,
                          "at_station": False})
    yield 600
    s.set_manual(True)
    yield 300
    record("manual", "Manual mode", snap()["manual"] is True)
    for asked, want in ((75, 75), (90, 80), (50, 60), (68, 68)):
        s.set_target_temp_f(asked)
        yield 200
        record(f"temp-{asked}", f"cabin setpoint {asked} F",
               snap()["target_temp_f"] == want, want=want)
    s.set_target_mph(25.3)
    yield 200
    record("dial", "dial target 25.3 mph",
           abs(snap()["target_mph"] - 25.3) < 0.051)
    s.set_target_mph(55.0)
    yield 200
    record("dial-cap", "target 55 mph over commanded 40",
           snap()["target_mph"] <= 40.0 + 1e-6, got=snap()["target_mph"])
    s.set_target_mph(30.0)
    yield 8000
    st = snap()
    record("driving", "Manual 30 mph, train accelerates",
           st["actual_mph"] > 5 and st["power_kw"] > 0, shot("05-driving"))
    s.set_door("left", True)
    yield 300
    record("door-moving", "door open refused while moving",
           not snap()["doors_left"])
    s.set_interior_lights(True)
    s.set_exterior_lights(True)
    yield 400
    st = snap()
    record("lights-on", "interior and exterior on",
           st["interior_lights"] and st["exterior_lights"])
    s.set_interior_lights(False)
    yield 400
    record("lights-off", "interior off", not snap()["interior_lights"])
    s.toggle_service_brake()
    yield 300
    v0 = snap()["actual_mph"]
    yield 1500
    st = snap()
    record("service-brake", "service brake slows the train",
           st["service_brake"] and st["actual_mph"] < v0,
           shot("06-service-brake"), before=v0)
    s.toggle_service_brake()
    yield 3000
    s.toggle_emergency_brake()
    yield 300
    s.toggle_emergency_brake()
    yield 200
    st = snap()
    record("ebrake-moving", "e-brake on; release refused while moving",
           st["emergency_brake"] and "moving" in st["brake_note"],
           shot("07-ebrake"))
    for _ in range(40):
        yield 500
        if snap()["actual_mph"] == 0.0:
            break
    record("ebrake-stop", "e-brake stops the train",
           snap()["actual_mph"] == 0.0)
    s.toggle_emergency_brake()
    yield 400
    record("ebrake-release", "driver releases at a stand",
           not snap()["emergency_brake"])
    s.set_target_mph(0.0)
    yield 500
    s.set_door("right", True)
    yield 600
    record("door-stand", "right doors open at a stand away from a station",
           snap()["doors_right"], shot("08-doors"))
    s.set_door("right", False)
    yield 600
    record("door-close", "right doors close", not snap()["doors_right"])
    s.announce()
    yield 300
    record("announce", "repeat with nothing sent is a no-op",
           snap()["announcement"] in ("", None))
    # Failures injected on the bench, one at a time.
    for row, key in (("failure_engine", "fault_engine"),
                     ("failure_brake", "fault_brake"),
                     ("failure_signal_pickup", "fault_pickup")):
        s.set_target_mph(20.0)
        yield 4000
        b.apply_bench_inputs({row: True})
        yield 300
        if key == "fault_brake":
            s.toggle_service_brake()
        for _ in range(30):
            yield 500
            if snap()[key]:
                break
        yield 500
        st = snap()
        name = row.split("_", 1)[1]
        record(f"fail-{name}", f"{name} failure detected, e-brake",
               st[key] and st["emergency_brake"], shot(f"09-fail-{name}"))
        for _ in range(40):
            yield 500
            if snap()["actual_mph"] == 0.0:
                break
        if snap()["service_brake"]:
            s.toggle_service_brake()
            yield 300
        b.apply_bench_inputs({row: False})
        yield 500
        still = snap()[key]
        # The driver's test (REQUIREMENTS.md section 4): the engine is
        # tested by releasing the e-brake at a stand; the brake by
        # pressing it; the signal pickup by the next Track Signal.
        if snap()["emergency_brake"]:
            s.toggle_emergency_brake()
            yield 300
        if key == "fault_brake":
            s.toggle_service_brake()
            yield 300
        for _ in range(20):
            yield 500
            if not snap()[key]:
                break
        if snap()["service_brake"]:
            s.toggle_service_brake()
            yield 300
        if snap()["emergency_brake"]:
            s.toggle_emergency_brake()
            yield 300
        record(f"clear-{name}", f"{name} cleared on the bench; latched until "
               "the driver's test, then resolved",
               (still or key == "fault_pickup") and not snap()[key],
               latched_after_bench_clear=still)
    # Automatic mode.
    s.set_manual(False)
    yield 6000
    st = snap()
    record("automatic", "Automatic follows the commanded 40 mph",
           not st["manual"] and st["actual_mph"] > 5, shot("10-automatic"))
    # Sim rate and pause.
    b.set_sim_rate(1)
    yield 300
    record("10x", "10x simulation rate", b.sim_rate == 10)
    b.set_paused(True)
    yield 300
    c0 = snap()["clock"]
    yield 1500
    record("pause", "pause holds the clock", snap()["clock"] == c0)
    b.set_paused(False)
    b.set_sim_rate(0)
    yield 300
    # HW slot freed on retire.
    b.spawn_train(4, "RED LINE", "A")
    yield 400
    went_sw = [t["id"] for t in b.backends["SW"].trains]
    b.remove_train("G-1")
    yield 300
    b.spawn_train(5, "GREEN LINE", "A")
    yield 400
    hw_ids = [t["id"] for t in b.backends["HW"].trains]
    record("hw-slot", "R-4 spawned while G-1 runs goes SW; remove G-1, "
           "G-5 goes HW", "R-4" in went_sw and hw_ids == ["G-5"],
           hw=hw_ids, sw=went_sw)


def run():
    """Schedule the console test sequence on the Qt event loop."""
    gen = script()

    def tick():
        """Advance the test sequence or write its final results."""
        try:
            delay = next(gen)
        except StopIteration:
            with open(OUT, "w") as output:
                json.dump(results, output, indent=1, default=str)
            print(f"done {sum(r['ok'] for r in results)}/{len(results)}",
                  flush=True)
            os._exit(0)
        except Exception:
            traceback.print_exc()
            with open(OUT, "w") as output:
                json.dump(results, output, indent=1, default=str)
            os._exit(2)
        QTimer.singleShot(delay, tick)

    tick()


QTimer.singleShot(800, run)
app_mod.run_bench()
