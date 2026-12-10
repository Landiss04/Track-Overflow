"""Drive the SW console on the bench and record evidence for the SW test plan.

Usage: python sw_evidence.py <shots_dir> <results_json>
Run from Train-Ctrl_HW with QT_QPA_PLATFORM=offscreen.
"""
import gc, json, os, sys, threading
sys.path[:0] = ['.', '..']
from PySide6.QtCore import QTimer, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
qInstallMessageHandler(lambda k, c, m: None)
app = QGuiApplication(sys.argv[:1])
threading.Timer(300, lambda: os._exit(3)).start()
import train_ctrl.app as app_mod
from train_ctrl import bench as bench_mod

SHOTS, OUT = sys.argv[1], sys.argv[2]
os.makedirs(SHOTS, exist_ok=True)
holder, results = {}, []
orig = bench_mod.BenchBackend.__init__
def init(self, *a, **k):
    orig(self, *a, **k); holder['b'] = self
bench_mod.BenchBackend.__init__ = init

KEYS = ("train_id", "operator", "armed", "manual", "mode_label", "kp", "ki",
        "gains_note", "target_mph", "actual_mph", "commanded_mph",
        "authority_blocks", "target_temp_f", "cabin_temp_f",
        "service_brake", "emergency_brake", "brake_note", "doors_left",
        "doors_right", "interior_lights", "exterior_lights", "announcement",
        "can_announce", "fault_engine", "fault_brake", "fault_pickup",
        "faulted", "power_kw", "clock")

def sw():
    return holder['b'].backends["SW"]

def snap(backend=None):
    s = dict((backend or sw()).snapshot)
    return {k: s.get(k) for k in KEYS}

def shot(name):
    for w in app.topLevelWindows():
        if w.objectName() == "console-SW" and w.isVisible():
            w.grabWindow().save(os.path.join(SHOTS, name + ".png"))
            return name + ".png"
    return "(no SW window)"

def record(case, action, ok, picture=None, **extra):
    row = dict(case=case, action=action, ok=bool(ok), shot=picture,
               state=snap(), **extra)
    results.append(row)
    print(("PASS " if ok else "FAIL ") + case + ": " + action, flush=True)

def script():
    b = holder['b']
    b.spawn_train(1, "GREEN LINE", "A"); yield 300
    b.spawn_train(2, "RED LINE", "A"); yield 400
    s = sw(); s.select_train("R-2"); b.select_train("R-2"); yield 200
    s.set_manual(False); yield 1500
    b.apply_bench_inputs({"commanded_speed": 20, "authority_blocks": 5}); yield 4000
    # On DORMONT's block: the beacon (platform on the left) is heard,
    # but the train has authority 5 and a commanded speed, so it has
    # not arrived; the driver stops it in Manual short of the stop.
    b.apply_bench_inputs({"at_station": True, "beacon_station": "DORMONT",
                          "beacon_side": "L"}); yield 500
    s.set_manual(True); s.set_target_mph(0.0)
    for _ in range(40):
        yield 500
        if snap()["actual_mph"] == 0.0:
            break
    yield 500
    s.set_door("right", True); yield 800
    st = snap()
    record("scrum-147", "on DORMONT's block, platform left, not arrived: "
           "driver opens RIGHT doors at a stand",
           not st["doors_right"], shot("11-scrum-147-right-door"),
           beacon_side=dict(s.snapshot).get("beacon_side"))
def run():
    gen = script()
    def tick():
        try:
            delay = next(gen)
        except StopIteration:
            json.dump(results, open(OUT, "w"), indent=1, default=str)
            print(f"done {sum(r['ok'] for r in results)}/{len(results)}",
                  flush=True)
            os._exit(0)
        except Exception as e:
            import traceback; traceback.print_exc()
            json.dump(results, open(OUT, "w"), indent=1, default=str)
            os._exit(2)
        QTimer.singleShot(delay, tick)
    tick()

QTimer.singleShot(800, run)
app_mod.run_bench()
