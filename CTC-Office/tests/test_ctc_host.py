"""Tests for the CTC window's host of the CTC module.

Run from ``CTC-Office`` with ``python -m unittest discover tests``.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from PySide6.QtCore import QCoreApplication  # noqa: E402

from ctc.interface import (  # noqa: E402
    BlockOccupancy,
    CrossingReport,
    CtcInputs,
    CtcSnapshot,
    SignalReport,
    SwitchReport,
    TrackControllerInputs,
    TrackModelInputs,
    WaysideStatus,
)
from ctc.model import StubCtcOffice  # noqa: E402
from ctc.schedule import load_schedule  # noqa: E402
from ctc_ui.ctc_host import CtcHost  # noqa: E402
from ctc_ui.display import MPS_TO_MPH, parse_time_of_day  # noqa: E402
from ctc_ui.sim_clock import SimulationClockBridge  # noqa: E402
from tests.occupancy import (  # noqa: E402
    At,
    at,
    own_block,
    place,
    ready_office,
    reports,
)

_APP = QCoreApplication.instance() or QCoreApplication(sys.argv[:1])


def _green(tickets: int) -> TrackModelInputs:
    """Track Model inputs: tickets sold at Glenbury, a Green station."""
    return TrackModelInputs({"GLENBURY": tickets})


def _sold(snap: CtcSnapshot, station: str = "GLENBURY") -> int:
    """Tickets sold so far at one station."""
    return snap.tickets_sold[station]


def _report(host: CtcHost, module: StubCtcOffice, *trains: At,
            **others) -> None:
    """Have the module follow ``trains`` where they are, and hand the
    window the Track Controller's report of them (occupancy only)."""
    place(module, *trains)
    host._receive_inputs(reports(*trains, **others))


def _host() -> tuple[CtcHost, StubCtcOffice, SimulationClockBridge]:
    module = ready_office()
    host = CtcHost(module)
    clock = SimulationClockBridge()
    host.follow_clock(clock)
    return host, module, clock


class ClockSpeedupTest(unittest.TestCase):
    """The window's clock speed is the module's clock_speedup output."""

    def test_clock_speed_drives_clock_speedup(self) -> None:
        """Check clock speed drives clock speedup."""
        host, module, clock = _host()
        changes: list[bool] = []
        host.clockSpeedupChanged.connect(
            lambda: changes.append(host.clockSpeedup))
        self.assertFalse(module.snapshot().outputs.clock_speedup)

        clock.setSpeed(10)
        self.assertTrue(module.snapshot().outputs.clock_speedup)
        # Pausing re-announces the speed; it is not a change.
        clock.pause()
        clock.setSpeed(1)
        self.assertFalse(module.snapshot().outputs.clock_speedup)
        self.assertEqual(changes[-1], False)
        self.assertIn(True, changes)


class ClockPausedTest(unittest.TestCase):
    """The window's Run / Pause is the module's clock_paused output."""

    def test_run_and_pause_drive_clock_paused(self) -> None:
        """Check run and pause drive clock paused."""
        host, module, clock = _host()
        # The clock starts paused, and so does the output.
        self.assertTrue(module.snapshot().outputs.clock_paused)
        clock.resume()
        self.assertFalse(module.snapshot().outputs.clock_paused)
        clock.pause()
        self.assertTrue(module.snapshot().outputs.clock_paused)


class TickTest(unittest.TestCase):
    """The clock steps the module with the latest inputs."""

    def test_inputs_wait_for_a_tick_and_tickets_count_once(self) -> None:
        """Check inputs wait for a tick and tickets count once."""
        host, module, clock = _host()
        inputs = CtcInputs(
            track_controller=TrackControllerInputs(
                occupancy=(BlockOccupancy("Green", "3", True),),
                waysides=(WaysideStatus("G1", "Green", True),
                          WaysideStatus("R1", "Red", True))),
            track_model=_green(4))
        host._receive_inputs(inputs)
        # Paused: the update is staged. The window keeps showing the
        # last applied reports, with a notice, until the clock runs.
        self.assertEqual(host.mapTrains, [])
        self.assertIsNone(module.snapshot().inputs)
        self.assertTrue(module.snapshot().inputs_staged)
        self.assertIn("staged", " ".join(host.notices))

        for _ in range(3):
            clock.clock.tick()
        self.assertEqual(host.mapTrains, [
            {"train": "", "line": "Green", "block": "3", "fraction": 0.5}])
        self.assertEqual(host.notices, [])
        snap = module.snapshot()
        self.assertEqual(_sold(snap), 4)
        self.assertAlmostEqual(snap.elapsed_s, 0.3)
        self.assertEqual(
            snap.inputs.track_controller.occupancy[0].block_id, "3")


class PanelDataTest(unittest.TestCase):
    """What the panels read, and what their actions do."""

    def test_not_ready_names_the_waysides(self) -> None:
        """Check not ready names the waysides."""
        host, _, clock = _host()
        host._receive_inputs(CtcInputs(
            track_controller=TrackControllerInputs(waysides=(
                WaysideStatus("G1", "Green", True),
                WaysideStatus("G2", "Green", False, "no PLC program"),
                WaysideStatus("R1", "Red", True)))))
        clock.clock.tick()
        (notice,) = [n for n in host.notices if "not ready" in n]
        self.assertIn("Green (wayside G2: no PLC program)", notice)
        self.assertNotIn("Red", notice)

    def test_not_ready_is_shown_and_closures_still_listed(self) -> None:
        # Nothing is sent to a Track Controller that is not ready, but
        # the dispatcher still sees their own closures and commands.
        """Check not ready is shown and closures still listed."""
        host, module, clock = _host()
        host.dispatchTrain("T1", "Green", "65", "")
        module.set_maintenance_mode(True)
        host.closeBlock("Green", "5")
        host.setSwitch("Green", "12", 1)
        _report(host, module, at("T1", "63"), ready=False)
        clock.clock.tick()
        self.assertIn("Track Controller not ready on Green (no wayside "
                      "has reported) and Red (no wayside has reported)",
                      " ".join(host.notices))
        # No train can be dispatched now.
        self.assertIn("not ready", host.dispatchTrain("T2", "Green", "65",
                                                      ""))
        self.assertEqual(host.trainDetail("T1")["authorityLimit"],
                         "Track Controller not ready")
        self.assertEqual(host.trainDetail("T1")["suggestedSpeed"], "\u2014")
        self.assertEqual(host.blockStates, {"Green:5": "closed"})
        self.assertEqual(host.switchDetail("Green", "12")["commanded"],
                         "reverse")
        self.assertEqual(module.snapshot().outputs.track_controller
                         .closed_blocks, ())
        # Ready: the notice goes and the train gets its authority.
        _report(host, module, at("T1", "63"))
        clock.clock.tick()
        self.assertNotIn("not ready", " ".join(host.notices))
        self.assertEqual(host.trainDetail("T1")["authorityBlocks"], "2")

    def test_block_states_never_show_a_failure(self) -> None:
        """Check block states never show a failure."""
        host, module, clock = _host()
        host.setMaintenanceMode(True)
        # Green 1 and 2 occupied with no train in them: the module
        # infers failures, which the window shows only as occupied.
        _report(host, module, occupied=[("Green", "1"), ("Green", "2")],
                crossings=[CrossingReport("Green", "19", "active")])
        clock.clock.tick()
        # Green 1 is occupied and Green 5 clear: both close at once.
        self.assertEqual(host.closeBlock("Green", "1"), "")
        self.assertEqual(host.closeBlock("Green", "5"), "")
        # Occupancy is drawn as trains, not a block state.
        self.assertEqual(host.blockStates,
                         {"Green:1": "closed", "Green:5": "closed"})
        self.assertEqual(host.crossingStates, {"Green:19": "active"})
        self.assertEqual(
            [(r["block"], r["state"]) for r in host.closures],
            [("Green 1", "Closed"), ("Green 5", "Closed")])
        self.assertEqual(
            [(t["train"], t["block"]) for t in host.mapTrains],
            [("", "1"), ("", "2")])

    def test_map_trains(self) -> None:
        """Check map trains."""
        host, module, clock = _host()
        place(module, at("T1", "3"))
        host._receive_inputs(CtcInputs(
            track_controller=TrackControllerInputs(
                occupancy=(BlockOccupancy("Green", "3", True),
                           BlockOccupancy("Red", "8", True),
                           BlockOccupancy("Red", "9", False)))))
        clock.clock.tick()
        self.assertEqual(host.mapTrains, [
            # Where in its block is not known: drawn at the middle.
            {"train": "T1", "line": "Green", "block": "3",
             "fraction": 0.5},
            # Occupied with no train in it: an unnamed train.
            {"train": "", "line": "Red", "block": "8", "fraction": 0.5}])

    def test_a_train_crossing_into_the_next_block(self) -> None:
        # Green 3 runs to 2. Once T1 has had time to cross 3, 2 becoming
        # occupied is T1, which then holds both until 3 clears.
        """Check a train crossing into the next block."""
        host, module, clock = _host()
        host.dispatchTrain("T1", "Green", "1", "")
        _report(host, module, at("T1", "3"))
        for _ in range(200):                # 20 s
            clock.clock.tick()
        host._receive_inputs(reports(occupied=[("Green", "3"),
                                               ("Green", "2")]))
        clock.clock.tick()
        self.assertEqual(host.trainDetail("T1")["block"], "3\u21922")
        self.assertEqual(
            [(t["train"], t["block"]) for t in host.mapTrains],
            [("T1", "2")])
        host._receive_inputs(reports(occupied=[("Green", "2")]))
        clock.clock.tick()
        self.assertEqual(host.trainDetail("T1")["block"], "2")

    def test_actions_return_errors_as_text(self) -> None:
        """Check actions return errors as text."""
        host, module, _ = _host()
        self.assertIn("maintenance", host.setSwitch("Green", "12", 1))
        host.setMaintenanceMode(True)
        self.assertEqual(host.setSwitch("Green", "12", 1), "")
        self.assertEqual(host.switchDetail("Green", "12"), {
            "normal": "12-13", "reverse": "1-13",
            "reported": "—", "commanded": "reverse", "held": ""})
        self.assertIn("08:30", host.dispatchTrain("T1", "Green", "65",
                                                  "8.30"))
        self.assertIn("has no block", host.closeBlock("Red", "150"))
        self.assertEqual(host.dispatchTrain("T1", "Green", "65", "08:30"),
                         "")
        self.assertEqual(module.snapshot().orders[0].arrival_s, 30600.0)

    def test_a_held_switch_says_why(self) -> None:
        # SCRUM-222: Red 15 commanded reverse, reported normal. A train
        # on 16, its points block, holds it there; with 16 clear the
        # wayside just has not moved it yet.
        """Check a held switch says why."""
        host, module, clock = _host()
        host.setMaintenanceMode(True)
        self.assertEqual(host.setSwitch("Red", "15", 1), "")
        normal = [SwitchReport("Red", "15", "normal")]
        _report(host, module, at("T1", "16", "Red"), switches=normal)
        clock.clock.tick()
        detail = host.switchDetail("Red", "15")
        self.assertEqual((detail["reported"], detail["commanded"]),
                         ("normal", "reverse"))
        self.assertIn("block 16", detail["held"])
        self.assertIn("locks the switch", detail["held"])
        _report(host, module, at("T1", "18", "Red"), switches=normal)
        clock.clock.tick()
        self.assertIn("Not moved yet", host.switchDetail("Red", "15")["held"])
        reverse = [SwitchReport("Red", "15", "reverse")]
        _report(host, module, at("T1", "18", "Red"), switches=reverse)
        clock.clock.tick()
        self.assertEqual(host.switchDetail("Red", "15")["held"], "")

    def test_a_train_at_its_destination_says_so(self) -> None:
        # SCRUM-221: not "En route" once it stands in its destination.
        """Check a train at its destination says so."""
        host, module, clock = _host()
        host.dispatchTrain("T1", "Green", "65", "")
        _report(host, module, at("T1", "64"))
        clock.clock.tick()
        self.assertEqual(host.trainDetail("T1")["status"], "En route")
        _report(host, module, at("T1", "65"))
        clock.clock.tick()
        self.assertEqual(host.trainDetail("T1")["status"], "At destination")

    def test_dispatch_preview(self) -> None:
        # Shown before Dispatch; nothing is ordered by it.
        """Check dispatch preview."""
        host, module, _ = _host()
        self.assertEqual(host.dispatchPreview("T1", "Green", "73"), {
            "suggestedSpeed": "40.3", "authorityBlocks": "10",
            "error": ""})
        self.assertEqual(module.snapshot().orders, ())
        host.setMaintenanceMode(True)
        host.closeBlock("Green", "73")
        preview = host.dispatchPreview("T1", "Green", "73")
        self.assertEqual((preview["suggestedSpeed"],
                          preview["authorityBlocks"]), ("—", "—"))
        self.assertIn("closed", preview["error"])

    def test_switches_are_labelled_by_both_legs(self) -> None:
        # Yard switches the file lists by one leg get their main-line
        # leg too, so every switch reads "normal; reverse".
        """Check switches are labelled by both legs."""
        host, _, _ = _host()
        self.assertEqual(
            [o["text"] for o in host.switchOptions("Red")][:2],
            ["9  (8-9; yard-9)", "15  (15-16; 1-16)"])
        self.assertIn("58  (57-58; 57-yard)",
                      [o["text"] for o in host.switchOptions("Green")])
        self.assertIn("62  (62-63; yard-63)",
                      [o["text"] for o in host.switchOptions("Green")])
        detail = host.switchDetail("Red", "9")
        self.assertEqual((detail["normal"], detail["reverse"]),
                         ("8-9", "yard-9"))

    def test_return_to_yard(self) -> None:
        # Selected train's Return to yard: the yard entry queued as its
        # last stop, after the one it heads for.
        """Check return to yard."""
        host, module, _ = _host()
        self.assertIn("not on the track", host.returnToYard("T1"))
        _report(host, module, at("T1", "56"))
        self.assertEqual(host.dispatchTrain("T1", "Green", "65", ""), "")
        self.assertEqual(host.returnToYard("T1"), "")
        self.assertEqual(host.trainDetail("T1")["destinationBlock"], "65")
        self.assertEqual(
            [(c["block"], c["name"], c["state"])
             for c in host.stopQueues["T1"]],
            [("65", "Glenbury", "heading"), ("57", "Yard", "queued")])

    def test_trains_merge_tracking_and_orders(self) -> None:
        """Check trains merge tracking and orders."""
        host, module, clock = _host()
        _report(host, module, at("T1", "9"))
        clock.clock.tick()
        host.dispatchTrain("T1", "Green", "65", "08:30")
        host.dispatchTrain("T2", "Red", "7", "")
        rows = {row["train"]: row for row in host.trains}
        self.assertEqual(rows["T1"]["block"], "9")
        # Its actual speed is never known; what the CTC suggests is.
        self.assertNotIn("speed", rows["T1"])
        suggestion = own_block(
            module.snapshot().outputs.track_controller.suggestions)
        self.assertEqual(rows["T1"]["suggestedSpeed"],
                         f"{suggestion.suggested_speed_mps * MPS_TO_MPH:.1f}")
        self.assertEqual((rows["T1"]["status"], rows["T2"]["status"]),
                         ("En route", "In yard"))
        self.assertEqual(rows["T1"]["destination"], "Glenbury (65)")
        self.assertEqual(rows["T1"]["eta"], "08:30")
        # Green 9 toward 65 runs down to 1, then through switch 12 (1 to
        # 13), which nothing has reported set: authority ends at 1.
        self.assertEqual(rows["T1"]["authority"], "8 (to 1)")
        self.assertEqual(rows["T1"]["authorityBlocks"], "8")
        self.assertEqual(rows["T1"]["authorityEnd"], "Block 1")
        self.assertEqual(rows["T1"]["authorityLimit"], "Switch 12 not set")
        self.assertEqual(rows["T2"]["block"], "—")
        self.assertEqual(rows["T2"]["authority"], "—")
        self.assertEqual(
            [o["value"] for o in host.trainOptions("Green")], ["T1", "G1"])

    def test_a_new_train_is_named_for_its_line(self) -> None:
        """Check a new train is named for its line."""
        host, module, _ = _host()
        self.assertEqual(host.trainOptions("Green")[-1],
                         {"value": "G1", "text": "New train (G1)"})
        self.assertEqual(host.trainOptions("Red")[-1]["value"], "R1")
        host.dispatchTrain("G1", "Green", "65", "")
        self.assertEqual(
            [o["value"] for o in host.trainOptions("Green")], ["G1", "G2"])

    def test_a_new_train_skips_the_schedules_runs(self) -> None:
        """Check a new train skips the schedules runs."""
        host, module, _ = _host()
        module.load_schedule(load_schedule(
            Path(__file__).resolve().parents[2]
            / "utils" / "schedule_v4.json"))
        self.assertEqual(host.trainOptions("Green")[-1]["value"], "G11")

    def test_arrival_estimate_runs_from_now(self) -> None:
        # T1 on Green 30 toward 37, with 05:02 asked for: the estimate
        # is the time now plus the run left, whatever was asked for.
        """Check arrival estimate runs from now."""
        host, module, clock = _host()
        _report(host, module, at("T1", "30"))
        clock.clock.tick()
        host.dispatchTrain("T1", "Green", "37", "05:02")
        host.dispatchTrain("T2", "Green", "65", "")
        first = host.arrivalEstimate("T1")
        now_s = 5 * 3600 + module.snapshot().elapsed_s
        estimate_s = parse_time_of_day(first["time"])
        # 7 blocks and a half: later than now, by under ten minutes.
        self.assertGreater(estimate_s, now_s)
        self.assertLess(estimate_s, now_s + 600)
        self.assertAlmostEqual(
            int(first["deviation"]),
            (estimate_s - (5 * 3600 + 120)) / 60, delta=1)
        # Standing still for half an hour, it is half an hour later.
        for _ in range(3):
            module.step(600.0, reports(at("T1", "30")))
        later = parse_time_of_day(host.arrivalEstimate("T1")["time"])
        self.assertEqual(later - estimate_s, 1800)
        # Still in the yard: nothing to estimate from.
        self.assertEqual(host.arrivalEstimate("T2"), {})
        self.assertEqual(host.arrivalEstimate("nobody"), {})

    def test_arrival_estimate_at_the_destination(self) -> None:
        """Check arrival estimate at the destination."""
        host, module, clock = _host()
        _report(host, module, at("T1", "37"))
        clock.clock.tick()
        host.dispatchTrain("T1", "Green", "37", "08:30")
        self.assertEqual(host.arrivalEstimate("T1"),
                         {"time": "Arrived", "deviation": ""})

    def test_selected_train_route(self) -> None:
        # T1 on Green 30 toward 37, T2 standing on 33: authority 1,
        # one empty block short of T2.
        """Check selected train route."""
        host, module, clock = _host()
        _report(host, module, at("T1", "30"), at("T2", "33"))
        clock.clock.tick()
        host.dispatchTrain("T1", "Green", "37", "")
        states = host.routeStates("T1")
        self.assertEqual(states["Green:31"], "authority")
        self.assertEqual(states["Green:32"], "beyond")
        self.assertEqual(states["Green:37"], "beyond")
        self.assertNotIn("Green:30", states)      # its own block
        detail = host.routeDetail("T1")
        self.assertEqual(detail["chips"], [
            {"block": "30", "occupancy": "occupied"},
            {"block": "31", "occupancy": "free"},
            {"block": "33", "occupancy": "occupied"}])
        self.assertEqual(detail["summary"], "Authority ends at block 31; "
                         "6 more to its destination, block 37.")
        # No order, no route.
        self.assertEqual(host.routeStates("T2"), {})
        self.assertEqual(host.routeDetail("T2")["chips"], [])

    def test_long_authority_chips_are_capped(self) -> None:
        """Check long authority chips are capped."""
        host, module, clock = _host()
        _report(host, module, at("T1", "63"))
        clock.clock.tick()
        host.dispatchTrain("T1", "Green", "75", "")
        chips = host.routeDetail("T1")["chips"]
        # Own block, eight within authority, then the other four.
        self.assertEqual(len(chips), 10)
        self.assertEqual(chips[-1], {"more": 4})
        self.assertEqual(host.routeDetail("T1")["summary"],
                         "Authority runs to its destination, block 75.")

    def test_authority_held_by_another_train(self) -> None:
        # T1 and T2 face each other on Green F, both bound for 24.
        """Check authority held by another train."""
        host, module, clock = _host()
        _report(host, module, at("T1", "20"), at("T2", "28"))
        clock.clock.tick()
        host.dispatchTrain("T1", "Green", "24", "")
        host.dispatchTrain("T2", "Green", "24", "")
        self.assertEqual(host.trainDetail("T2")["authorityLimit"],
                         "Block 24 held by T1")

    def test_reversal_alerts(self) -> None:
        # T5 on Red 28 cannot move (29 failed); T4 behind it wants 31,
        # which only reversing would reach.
        """Check reversal alerts."""
        host, module, clock = _host()
        trains = (at("T4", "20", "Red"), at("T5", "28", "Red"))
        switches = [SwitchReport("Red", "27", "normal")]
        failed = reports(*trains, occupied=[("Red", "29")],
                         switches=switches)
        _report(host, module, *trains, occupied=[("Red", "29")],
                switches=switches)
        host.dispatchTrain("T4", "Red", "31", "")
        host.dispatchTrain("T5", "Red", "45", "")
        clock.clock.tick()
        clock.clock.tick()
        alerts = {a["train"]: a for a in host.reversalAlerts}
        self.assertEqual(alerts["T4"], {
            "train": "T4", "line": "Red", "reverseAt": "33",
            "destination": "31",
            "blockedBy": "T5 is standing in block 28 and is not moving"})
        # The failure shows only as an occupied block.
        self.assertEqual(alerts["T5"]["blockedBy"], "block 29 is occupied")
        self.assertIn("reversing at block 33",
                      host.routeDetail("T4")["summary"])
        # Dismissed: gone until the situation clears and comes back.
        host.dismissReversal("T4")
        self.assertEqual([a["train"] for a in host.reversalAlerts], ["T5"])
        host._receive_inputs(reports(*trains, switches=switches))
        clock.clock.tick()
        clock.clock.tick()
        self.assertEqual(host.reversalAlerts, [])
        # Too soon for T5 to have got there: a failure again.
        host._receive_inputs(failed)
        clock.clock.tick()
        clock.clock.tick()
        self.assertIn("T4", [a["train"] for a in host.reversalAlerts])

    def test_closing_a_closed_block_says_so(self) -> None:
        """Check closing a closed block says so."""
        host, module, clock = _host()
        module.set_maintenance_mode(True)
        self.assertEqual(host.closureState("Green", "5"), "")
        self.assertEqual(host.closeBlock("Green", "5"), "")
        self.assertEqual(host.closureState("Green", "5"), "closed")
        self.assertEqual(host.closeBlock("Green", "5"),
                         "Green 5 is already closed.")
        # A block with a train in it closes at once too.
        _report(host, module, at("T1", "9"))
        clock.clock.tick()
        self.assertEqual(host.closeBlock("Green", "9"), "")
        self.assertEqual(host.closureState("Green", "9"), "closed")
        self.assertEqual(host.closeBlock("Green", "9"),
                         "Green 9 is already closed.")

    def test_authority_limit_at_the_destination(self) -> None:
        """Check authority limit at the destination."""
        host, module, clock = _host()
        _report(host, module, at("T1", "30"))
        clock.clock.tick()
        host.dispatchTrain("T1", "Green", "30", "")
        row = host.trainDetail("T1")
        self.assertEqual(row["authority"], "0 (to 30)")
        self.assertEqual(row["authorityLimit"], "At destination")

    def test_throughput_per_line(self) -> None:
        """Check throughput per line."""
        host, _, clock = _host()
        self.assertEqual(host.throughput, {"Green": "—",
                                           "Red": "—"})
        # Per line is the sum over the line's stations.
        host._receive_inputs(CtcInputs(track_model=TrackModelInputs({
            "GLENBURY": 20, "DORMONT": 10, "SHADYSIDE": 6})))
        for _ in range(3600):          # six simulated minutes of ticks
            clock.clock.tick()
        # Sales count once, on the first tick: 30 in a tenth of an hour.
        self.assertEqual(host.throughput, {"Green": "300", "Red": "60"})

    def test_signal_states_are_the_last_applied_aspects(self) -> None:
        """Check signal states are the last applied aspects."""
        host, module, clock = _host()
        self.assertEqual(host.signalStates, {})
        _report(host, module,
                signals=[SignalReport("Green", "12", "RED"),
                         SignalReport("Red", "9", "SUPER_GREEN")])
        # Staged only: the window shows what the module last applied,
        # as for every other report while the clock is paused.
        self.assertEqual(host.signalStates, {})
        clock.clock.tick()
        self.assertEqual(host.signalStates,
                         {"Green:12": "RED", "Red:9": "SUPER_GREEN"})
        # A light left out of the next report is no longer shown.
        _report(host, module,
                signals=[SignalReport("Green", "12", "YELLOW")])
        clock.clock.tick()
        self.assertEqual(host.signalStates, {"Green:12": "YELLOW"})

    def test_signal_aspects_never_change_what_is_suggested(self) -> None:
        # Display only: the same report with any aspects, or none,
        # gives the Track Controller the same suggestions.
        """Check signal aspects never change what is suggested."""
        sent = []
        for signals in ((), tuple(SignalReport("Green", s, "RED")
                                  for s in ("12", "28", "58", "62", "76",
                                            "85"))):
            host, module, clock = _host()
            host.dispatchTrain("T1", "Green", "65", "")
            _report(host, module, at("T1", "63"), signals=signals)
            clock.clock.tick()
            sent.append(module.snapshot().outputs.track_controller)
        self.assertTrue(sent[0].suggestions)
        self.assertEqual(sent[0], sent[1])

    def test_test_ui_changes_reach_the_window(self) -> None:
        # The link server's changed signal makes the panels re-read.
        """Check test UI changes reach the window."""
        host, module, _ = _host()
        seen: list[bool] = []
        host.stateChanged.connect(lambda: seen.append(True))
        module.set_maintenance_mode(True)
        module.set_block_closed("Red", "2", True)
        host._server.changed.emit()
        self.assertEqual(seen, [True])
        self.assertEqual(host.blockStates, {"Red:2": "closed"})

    def test_occupied_block_is_shown_closed(self) -> None:
        # Closed at once, with its train still on the map.
        """Check occupied block is shown closed."""
        host, module, clock = _host()
        _report(host, module, at("T1", "65"))
        clock.clock.tick()
        module.set_maintenance_mode(True)
        module.set_block_closed("Green", "65", True)
        self.assertEqual(
            [(r["block"], r["state"]) for r in host.closures],
            [("Green 65", "Closed")])
        self.assertEqual(host.blockStates, {"Green:65": "closed"})
        self.assertEqual([t["train"] for t in host.mapTrains], ["T1"])
        self.assertTrue(host.maintenanceMode)


class RedrawTest(unittest.TestCase):
    """A redraw notifies a panel model only when its value changed, and
    works each one out once (issue #66: QML rebuilds a list's delegates
    on every notification)."""

    _MODELS = ("trains", "blockStates", "mapTrains", "crossingStates",
               "signalStates", "closures", "switchCommandCount",
               "departures", "throughput", "notices", "stopQueues")

    def _count(self, host: CtcHost) -> dict[str, list[int]]:
        # Each model's notifications, and stateChanged's.
        seen: dict[str, list[int]] = {}
        for name in (*self._MODELS, "state", "clock"):
            seen[name] = []
            getattr(host, f"{name}Changed").connect(
                lambda name=name: seen[name].append(1))
        return seen

    def test_only_what_changed_is_notified(self) -> None:
        """Check only what changed is notified."""
        host, module, clock = _host()
        _report(host, module, at("T1", "3"))
        clock.clock.tick()
        seen = self._count(host)
        # T1 moves on: its row and the map change; nothing is closed,
        # crossed or commanded, so those are not sent again.
        _report(host, module, at("T1", "2"))
        clock.clock.tick()
        self.assertEqual(len(seen["state"]), 1)
        self.assertEqual(len(seen["trains"]), 1)
        self.assertEqual(len(seen["mapTrains"]), 1)
        for name in ("blockStates", "crossingStates", "signalStates",
                     "closures", "switchCommandCount", "departures",
                     "notices", "stopQueues"):
            self.assertEqual(seen[name], [], name)
        self.assertEqual(
            [t["block"] for t in host.mapTrains], ["2"])

    def test_a_redraw_with_nothing_new_sends_nothing(self) -> None:
        """Check a redraw with nothing new sends nothing."""
        host, module, clock = _host()
        _report(host, module, at("T1", "3"))
        clock.clock.tick()
        seen = self._count(host)
        host.refresh()
        host.refresh()
        self.assertEqual(sum(map(len, seen.values())), 0)

    def test_throughput_is_sent_when_it_changes(self) -> None:
        """Check throughput is sent when it changes."""
        host, _, clock = _host()
        seen = self._count(host)
        # Under a simulated minute it is a dash: each new second sends
        # the clock, not the unchanged throughput.
        for _ in range(100):                 # 10 s
            clock.clock.tick()
        self.assertEqual(len(seen["clock"]), 10)
        self.assertEqual(seen["throughput"], [1])
        host._receive_inputs(CtcInputs(track_model=_green(30)))
        for _ in range(600):                 # past the first minute
            clock.clock.tick()
        self.assertEqual(host.throughput["Green"], "1543")
        self.assertGreater(len(seen["throughput"]), 1)

    def test_a_panel_reads_the_redraws_values(self) -> None:
        # Every panel reading a model during the redraw gets the values
        # the redraw worked out, not a fresh copy of each.
        """Check a panel reads the redraws values."""
        host, module, clock = _host()
        _report(host, module, at("T1", "3"))
        snapshots: list[int] = []
        original = module.snapshot

        def counted() -> CtcSnapshot:
            snapshots.append(1)
            return original()

        module.snapshot = counted  # type: ignore[method-assign]
        read: list[object] = []
        host.trainsChanged.connect(
            lambda: read.extend([host.trains, host.trains]))
        clock.clock.tick()
        self.assertEqual(len(read), 2)
        self.assertEqual(read[0], read[1])
        # The step's own and the redraw's one; none per read.
        before = len(snapshots)
        self.assertEqual(host.trains, read[0])
        self.assertEqual(len(snapshots), before + 1)

    def test_outside_a_redraw_the_models_are_live(self) -> None:
        """Check outside a redraw the models are live."""
        host, module, clock = _host()
        clock.clock.tick()
        module.set_maintenance_mode(True)
        module.set_block_closed("Green", "5", True)
        # No redraw yet: read straight from the module.
        self.assertEqual(host.blockStates, {"Green:5": "closed"})

    def test_a_live_read_is_not_left_stale(self) -> None:
        # Under the harness the module steps between redraws. A panel
        # reading a model then holds a newer value than the one last
        # sent; if the model goes back before the next redraw, that
        # redraw still sends it, so the panel does not keep the newer.
        """Check a live read is not left stale."""
        host, module, clock = _host()
        host.setMaintenanceMode(True)
        _report(host, module, at("T1", "3"))
        clock.clock.tick()
        seen = self._count(host)
        module.set_block_closed("Green", "5", True)
        held = host.blockStates                  # a panel re-reads
        self.assertEqual(held, {"Green:5": "closed"})
        module.set_block_closed("Green", "5", False)
        _report(host, module, at("T1", "2"))
        clock.clock.tick()
        self.assertEqual(seen["blockStates"], [1])
        self.assertEqual(host.blockStates, {})

    def test_an_action_during_a_redraw_is_shown(self) -> None:
        # A panel acting while a redraw notifies it starts a redraw of
        # its own; the outer one stops there, and what the panels hold
        # is what the module now says.
        """Check an action during a redraw is shown."""
        host, module, clock = _host()
        host.setMaintenanceMode(True)
        _report(host, module, at("T1", "3"))
        acted: list[str] = []

        def close_once() -> None:
            if not acted:
                acted.append(host.closeBlock("Green", "9"))

        host.trainsChanged.connect(close_once)
        seen = self._count(host)
        clock.clock.tick()
        self.assertEqual(acted, [""])
        self.assertEqual(seen["blockStates"], [1])
        self.assertEqual(host._shown["blockStates"], {"Green:9": "closed"})
        self.assertEqual(host._shown["closures"], host.closures)
        self.assertIsNone(host._serving)

    def test_signal_states_are_sent_only_when_an_aspect_changes(
            self) -> None:
        """Check signal states are sent only when an aspect changes."""
        host, module, clock = _host()
        green = SignalReport("Green", "12", "GREEN")
        _report(host, module, at("T1", "3"), signals=[green])
        clock.clock.tick()
        seen = self._count(host)
        # T1 moves; the aspect stays: the signals are not sent again.
        _report(host, module, at("T1", "2"), signals=[green])
        clock.clock.tick()
        self.assertEqual(seen["signalStates"], [])
        _report(host, module, at("T1", "2"),
                signals=[SignalReport("Green", "12", "RED")])
        clock.clock.tick()
        self.assertEqual(seen["signalStates"], [1])
        self.assertEqual(host.signalStates, {"Green:12": "RED"})

    def test_dismissing_resends_the_notices(self) -> None:
        """Check dismissing resends the notices."""
        host, module, clock = _host()
        clock.clock.tick()
        seen = self._count(host)
        host.dismissNotices()
        self.assertEqual(seen["notices"], [1])
        # And the next change sends them again, though unchanged since
        # the last redraw: the dismissal may have changed what shows.
        _report(host, module, at("T1", "3"))
        clock.clock.tick()
        self.assertEqual(seen["notices"], [1, 1])


class StopsTest(unittest.TestCase):
    """The Dispatch panel's stops: its button, its list and its
    actions."""

    def test_the_button_says_dispatch_then_queue(self) -> None:
        """Check the button says dispatch then queue."""
        host, module, clock = _host()
        self.assertEqual(host.stopAction("T1"), "Dispatch train")
        self.assertEqual(host.addStop("T1", "Green", "65", "05:10"), "")
        self.assertEqual(host.stopAction("T1"), "Queue stop")
        _report(host, module, at("T1", "64"))
        clock.clock.tick()
        self.assertEqual(host.returnToYard("T1"), "")
        # The yard queued last: a stop given now goes before it.
        self.assertEqual(host.stopAction("T1"), "Queue stop")
        self.assertEqual(host.stopAction("T9"), "Dispatch train")

    def test_the_list_shows_every_stop_in_order(self) -> None:
        """Check the list shows every stop in order."""
        host, module, clock = _host()
        host.addStop("T1", "Green", "65", "05:10")
        host.addStop("T1", "Green", "73", "05:20:30")
        host.addStop("T1", "Green", "70", "")
        self.assertEqual(host.stopQueues["T1"], [
            {"index": 0, "line": "Green", "block": "65",
             "name": "Glenbury", "station": True, "arrival": "05:10",
             "state": "yard"},
            {"index": 1, "line": "Green", "block": "73",
             "name": "Dormont", "station": True, "arrival": "05:20:30",
             "state": "queued"},
            {"index": 2, "line": "Green", "block": "70",
             "name": "Block 70", "station": False, "arrival": "—",
             "state": "queued"},
        ])
        _report(host, module, at("T1", "64"))
        clock.clock.tick()
        self.assertEqual(host.stopQueues["T1"][0]["state"], "heading")
        _report(host, module, at("T1", "65"))
        clock.clock.tick()
        self.assertEqual(host.stopQueues["T1"][0]["state"], "at stop")
        host.returnToYard("T1")
        self.assertEqual(
            [(c["name"], c["state"]) for c in host.stopQueues["T1"]],
            [("Glenbury", "at stop"), ("Dormont", "queued"),
             ("Block 70", "queued"), ("Yard", "queued")])
        for _ in range(3):
            host.removeStop("T1", 0, [c["block"]
                                      for c in host.stopQueues["T1"]])
        self.assertEqual(
            [(c["name"], c["state"]) for c in host.stopQueues["T1"]],
            [("Yard", "returning")])

    def test_remove_and_move(self) -> None:
        """Check remove and move."""
        host, _, _ = _host()
        for block in ("65", "73", "77"):
            host.addStop("T1", "Green", block, "")
        self.assertEqual(host.moveStop("T1", 2, 0), "")
        self.assertEqual([c["block"] for c in host.stopQueues["T1"]],
                         ["77", "65", "73"])
        self.assertEqual(host.trainDetail("T1")["destinationBlock"], "77")
        self.assertEqual(host.removeStop("T1", 0), "")
        self.assertEqual([c["block"] for c in host.stopQueues["T1"]],
                         ["65", "73"])
        self.assertEqual(host.removeStop("T1", 1), "")
        self.assertIn("only stop", host.removeStop("T1", 0))
        self.assertIn("no stop", host.moveStop("T1", 0, 4))
        self.assertEqual([c["block"] for c in host.stopQueues["T1"]],
                         ["65"])

    def test_a_stale_list_changes_nothing(self) -> None:
        """Check a stale list changes nothing."""
        host, _, _ = _host()
        for block in ("65", "73", "77"):
            host.addStop("T1", "Green", block, "")
        shown = [c["block"] for c in host.stopQueues["T1"]]
        self.assertEqual(host.removeStop("T1", 0, shown), "")
        # The list the dispatcher acts on next is the one before.
        self.assertIn("changed", host.removeStop("T1", 1, shown))
        self.assertIn("changed", host.moveStop("T1", 1, 0, shown))
        self.assertEqual([c["block"] for c in host.stopQueues["T1"]],
                         ["73", "77"])

    def test_refusals_come_back_as_text(self) -> None:
        """Check refusals come back as text."""
        host, _, _ = _host()
        self.assertIn("08:61", host.addStop("T1", "Green", "65", "08:61"))
        self.assertNotIn("T1", host.stopQueues)
        host.addStop("T1", "Green", "65", "")
        self.assertIn("Red", host.addStop("T1", "Red", "16", ""))
        self.assertIn("last stop", host.addStop("T1", "Green", "65", ""))

    def test_the_list_is_sent_only_when_it_changes(self) -> None:
        """Check the list is sent only when it changes."""
        host, module, clock = _host()
        host.addStop("T1", "Green", "65", "")
        host.addStop("T1", "Green", "73", "")
        _report(host, module, at("T1", "63"))
        clock.clock.tick()
        seen: list[int] = []
        host.stopQueuesChanged.connect(lambda: seen.append(1))
        # Time passes, the train holds its block: the list is the same.
        for _ in range(20):
            clock.clock.tick()
        self.assertEqual(seen, [])
        host.moveStop("T1", 1, 0)
        self.assertEqual(seen, [1])


if __name__ == "__main__":
    unittest.main()
