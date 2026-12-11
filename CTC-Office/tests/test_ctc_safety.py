"""Tests for the CTC Office's safety rules and input checks.

Run from ``CTC-Office`` with ``python -m unittest discover tests``.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ctc.actions import apply_action  # noqa: E402
from ctc.interface import (  # noqa: E402
    BlockOccupancy,
    BlockRef,
    CancelledOrder,
    CrossingReport,
    CtcInputs,
    SignalReport,
    SwitchReport,
    TrackControllerInputs,
    TrackControllerOutputs,
    WaysideStatus,
)
from ctc.model import (  # noqa: E402
    InvalidInputError,
    InvalidTimeStepError,
    MaintenanceModeRequiredError,
    StubCtcOffice,
    UnsafeActionError,
)
from ctc.schedule import parse_schedule  # noqa: E402
from ctc.track_layout import load_layout  # noqa: E402
from ctc.wire import WireFormatError, inputs_from_wire  # noqa: E402
from tests.occupancy import (  # noqa: E402
    DT_S,
    at,
    own_block,
    ready_office,
    reports,
    step_at,
)

_GREEN = load_layout()["Green"]


def _maintenance() -> StubCtcOffice:
    """A CTC in maintenance mode, with a ready Track Controller."""
    ctc = ready_office()
    step_at(ctc)
    ctc.set_maintenance_mode(True)
    return ctc


class AuthoritySafetyTest(unittest.TestCase):
    """No authority into a closed or failed block, or onto
    another line than the train's own. A failed block is one the CTC
    infers from occupancy, and the UIs never show it as one: an order
    into it is taken and kept, and the train waits short of it."""

    def test_no_authority_into_a_closed_block(self) -> None:
        """Check no authority into a closed block."""
        ctc = _maintenance()
        ctc.set_block_closed("Green", "65", True)
        with self.assertRaisesRegex(UnsafeActionError, "closed"):
            ctc.dispatch("T1", "Green", "65")
        self.assertEqual(ctc.snapshot().orders, ())

    def test_an_order_into_an_inferred_failure_is_kept(self) -> None:
        # Green 73 occupied with no train in it: a failure.
        """Check an order into an inferred failure is kept."""
        ctc = ready_office()
        step_at(ctc, occupied=[("Green", "73")])
        ctc.dispatch("T1", "Green", "73")
        step_at(ctc, at("T1", "70"), occupied=[("Green", "73")])
        snap = ctc.snapshot()
        self.assertEqual([o.train_id for o in snap.orders], ["T1"])
        self.assertEqual(snap.cancelled_orders, ())
        (limit,) = snap.authorities
        self.assertEqual((limit.blocks, limit.reason, limit.at),
                         (1, "occupied", "73"))
        # It clears: the train may go on in.
        step_at(ctc, at("T1", "70"))
        self.assertEqual(ctc.snapshot().authorities[0].blocks, 3)

    def test_no_authority_onto_another_line(self) -> None:
        """Check no authority onto another line."""
        ctc = ready_office()
        step_at(ctc, at("T5", "62"))
        with self.assertRaisesRegex(UnsafeActionError, "Green line"):
            ctc.dispatch("T5", "Red", "7")
        ctc.dispatch("T5", "Green", "65")
        # A train not on the track yet may go to either line.
        ctc.dispatch("T9", "Red", "7")


class TrackControllerReadyTest(unittest.TestCase):
    """The waysides are vital: the CTC sends the Track Controller
    nothing until it reports ready (a PLC program on every wayside)."""

    def _set_up(self) -> StubCtcOffice:
        # T1 out of the yard on Green 63 toward 65; a closure and a
        # switch command made in maintenance mode.
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "65")
        ctc.set_maintenance_mode(True)
        ctc.set_block_closed("Green", "5", True)
        ctc.set_switch("Green", "12", "reverse")
        ctc.place_train("T1", "Green", "63")
        return ctc

    def test_nothing_is_sent_until_ready(self) -> None:
        """Check nothing is sent until ready."""
        ctc = self._set_up()
        for not_ready in (CtcInputs(), reports(at("T1", "63"),
                                               ready=False)):
            with self.subTest(inputs=not_ready):
                out = ctc.step(DT_S, not_ready)
                self.assertEqual(out.track_controller,
                                 TrackControllerOutputs())
                # Kept, and shown: only not sent.
                snap = ctc.snapshot()
                self.assertEqual(snap.closed_blocks,
                                 (BlockRef("Green", "5"),))
                self.assertEqual(len(snap.switch_commands), 1)
                (limit,) = snap.authorities
                self.assertEqual((limit.blocks, limit.reason),
                                 (0, "not ready"))
        # Ready: everything goes out.
        track = ctc.step(DT_S, reports(at("T1", "63"))).track_controller
        suggestion = own_block(track.suggestions)
        self.assertEqual((suggestion.block_id, suggestion.authority_blocks),
                         ("63", 2))
        self.assertEqual(track.closed_blocks, (BlockRef("Green", "5"),))
        self.assertEqual(len(track.switch_commands), 1)
        # Ready lost (a new line loaded, say): nothing again.
        out = ctc.step(DT_S, reports(at("T1", "63"), ready=False))
        self.assertEqual(out.track_controller, TrackControllerOutputs())

    def test_no_train_moves_while_not_ready(self) -> None:
        # With no authority sent, 64 becoming occupied is not T1.
        """Check no train moves while not ready."""
        ctc = self._set_up()
        for _ in range(30):
            ctc.step(1.0, reports(at("T1", "63"), ready=False))
        ctc.step(1.0, reports(at("T1", "63"), occupied=[("Green", "64")],
                              ready=False))
        self.assertEqual([t.blocks for t in ctc.snapshot().trains],
                         [("63",)])

    def test_one_line_ready_and_not_the_other(self) -> None:
        # Green ready, Red not: Green trains get speed and authority,
        # and the Red closure and train get nothing.
        """Check one line ready and not the other."""
        ctc = self._set_up()
        ctc.dispatch("R1", "Red", "7")
        ctc.set_block_closed("Red", "2", True)
        ctc.place_train("R1", "Red", "9")
        track = ctc.step(DT_S, reports(at("T1", "63"), at("R1", "9", "Red"),
                                       ready=["Green"])).track_controller
        # T1's block and the next on its route.
        self.assertEqual({s.train_id for s in track.suggestions}, {"T1"})
        self.assertEqual(track.closed_blocks, (BlockRef("Green", "5"),))
        limits = {a.train_id: a for a in ctc.snapshot().authorities}
        self.assertEqual((limits["R1"].blocks, limits["R1"].reason),
                         (0, "not ready"))
        self.assertEqual(limits["T1"].reason, "destination")

    def test_no_dispatch_on_a_line_that_is_not_ready(self) -> None:
        """Check no dispatch on a line that is not ready."""
        ctc = StubCtcOffice()           # nothing reported yet
        with self.assertRaisesRegex(UnsafeActionError, "not ready"):
            ctc.dispatch("T1", "Green", "65")
        ctc.step(DT_S, reports(ready=["Red"]))
        with self.assertRaisesRegex(UnsafeActionError,
                                    "Green line's Track Controller"):
            ctc.dispatch("T1", "Green", "65")
        ctc.dispatch("T2", "Red", "7")
        # Staged reports count at once, as for every safety check.
        ctc.stage_inputs(reports())
        ctc.dispatch("T1", "Green", "65")
        self.assertEqual([o.train_id for o in ctc.snapshot().orders],
                         ["T1", "T2"])
        # Closures and switch commands are still taken, and kept.
        ctc.stage_inputs(reports(ready=False))
        ctc.set_maintenance_mode(True)
        ctc.set_block_closed("Green", "5", True)
        ctc.set_switch("Green", "12", "reverse")

    def test_a_line_is_ready_when_every_wayside_on_it_is(self) -> None:
        """Check a line is ready when every wayside on it is."""
        ctc = StubCtcOffice()
        green = (WaysideStatus("G1", "Green", True),
                 WaysideStatus("G2", "Green", False, "no PLC program"),
                 WaysideStatus("G3", "Green", True))
        ctc.step(DT_S, CtcInputs(track_controller=TrackControllerInputs(
            waysides=green)))
        # One wayside not ready holds the whole line, and says why.
        with self.assertRaisesRegex(UnsafeActionError,
                                    "wayside G2: no PLC program"):
            ctc.dispatch("T1", "Green", "65")
        # Red has no wayside reported at all.
        with self.assertRaisesRegex(UnsafeActionError,
                                    "no wayside has reported"):
            ctc.dispatch("T2", "Red", "7")
        ctc.step(DT_S, CtcInputs(track_controller=TrackControllerInputs(
            waysides=green[:1] + (WaysideStatus("G2", "Green", True),)
            + green[2:])))
        ctc.dispatch("T1", "Green", "65")

    def test_wayside_reports_are_checked(self) -> None:
        """Check wayside reports are checked."""
        bad = {
            "unknown line": WaysideStatus("W1", "Blue", True),
            "no ID": WaysideStatus(" ", "Green", True),
            "ready not a boolean": WaysideStatus(
                "W1", "Green", "yes"),  # type: ignore[arg-type]
            "reason not text": WaysideStatus(
                "W1", "Green", False, 5),  # type: ignore[arg-type]
        }
        for label, status in bad.items():
            with self.subTest(label), self.assertRaises(InvalidInputError):
                StubCtcOffice().step(DT_S, CtcInputs(
                    track_controller=TrackControllerInputs(
                        waysides=(status,))))
        # The same wayside both ready and not, in one report.
        with self.assertRaisesRegex(InvalidInputError, "reported as both"):
            StubCtcOffice().step(DT_S, CtcInputs(
                track_controller=TrackControllerInputs(waysides=(
                    WaysideStatus("W1", "Green", True),
                    WaysideStatus("W1", "Green", False)))))
        # Over the wire too.
        with self.assertRaises(WireFormatError):
            inputs_from_wire({"track_controller": {"waysides": "Green"}})


class SuggestedSpeedTest(unittest.TestCase):
    """Suggested speed stays under the current block's speed limit."""

    def test_a_little_under_the_current_block_limit(self) -> None:
        """Check a little under the current block limit."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "65")
        # Green 117 is limited to 15 km/h (4.2 m/s): suggest 3 m/s.
        out = step_at(ctc, at("T1", "117"))
        self.assertEqual(own_block(out.track_controller.suggestions)
                         .suggested_speed_mps, 3)

    def test_never_above_any_block_limit(self) -> None:
        """Check never above any block limit."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "65")
        for block in range(1, 151):
            out = step_at(ctc, at("T1", str(block)))
            suggestion = own_block(out.track_controller.suggestions)
            limit_mps = [b.speed_limit_kmh for b in
                         _GREEN.blocks if b.block_id == str(block)][0] / 3.6
            with self.subTest(block=block):
                self.assertLess(suggestion.suggested_speed_mps, limit_mps)

    def test_no_suggestion_before_the_train_is_on_the_track(self) -> None:
        """Check no suggestion before the train is on the track."""
        ctc = ready_office()
        ctc.dispatch("T9", "Green", "65")
        self.assertEqual(ctc.step(DT_S, CtcInputs())
                         .track_controller.suggestions, ())
        self.assertEqual([o.train_id for o in ctc.snapshot().orders],
                         ["T9"])


class SwitchSafetyTest(unittest.TestCase):

    """Exercise switch safety."""
    def test_no_switch_under_a_train(self) -> None:
        # A train the CTC follows, or occupancy it cannot explain.
        """Check no switch under a train."""
        for trains, occupied in (((at("T1", "12"),), ()),
                                 ((), (("Green", "12"),))):
            with self.subTest(trains=trains):
                ctc = _maintenance()
                step_at(ctc, *trains, occupied=occupied)
                with self.assertRaisesRegex(UnsafeActionError, "occupied"):
                    ctc.set_switch("Green", "12", "reverse")
                ctc.step(DT_S, CtcInputs())          # the train left
                ctc.set_switch("Green", "12", "reverse")


class ClosureTest(unittest.TestCase):
    """Closures are maintenance-only and wait for a train to leave."""

    def test_close_and_reopen_need_maintenance_mode(self) -> None:
        """Check close and reopen need maintenance mode."""
        ctc = ready_office()
        for closed in (True, False):
            with self.assertRaises(MaintenanceModeRequiredError):
                ctc.set_block_closed("Green", "5", closed)

    def test_closing_a_clear_block_cancels_orders_into_it(self) -> None:
        """Check closing a clear block cancels orders into it."""
        ctc = _maintenance()
        ctc.dispatch("T1", "Green", "65")
        ctc.set_block_closed("Green", "65", True)
        snap = ctc.snapshot()
        self.assertEqual(snap.outputs.track_controller.closed_blocks,
                         (BlockRef("Green", "65"),))
        self.assertEqual(snap.cancelled_orders, (CancelledOrder(
            "T1", "Green", "65", "block closed"),))

    def test_listed_until_reopened_even_out_of_maintenance(self) -> None:
        # The list is what locks the Track Controller out of a block:
        # leaving maintenance mode keeps it, reopening clears it.
        """Check listed until reopened even out of maintenance."""
        ctc = _maintenance()
        ctc.set_block_closed("Green", "5", True)
        ctc.set_block_closed("Red", "2", True)
        ctc.set_maintenance_mode(False)
        out = step_at(ctc)
        self.assertEqual(out.track_controller.closed_blocks,
                         (BlockRef("Green", "5"), BlockRef("Red", "2")))
        ctc.set_maintenance_mode(True)
        ctc.set_block_closed("Green", "5", False)
        out = step_at(ctc)
        self.assertEqual(out.track_controller.closed_blocks,
                         (BlockRef("Red", "2"),))

    def test_occupied_block_closes_at_once(self) -> None:
        """Check occupied block closes at once."""
        ctc = _maintenance()
        step_at(ctc, at("T1", "65"))
        ctc.dispatch("T2", "Green", "65")
        ctc.set_block_closed("Green", "65", True)
        snap = ctc.snapshot()
        # Closed with the train still in it: orders into it cancelled,
        # and listed for the Track Controller, which may not override
        # it from now on (block-closure).
        self.assertEqual(snap.outputs.track_controller.closed_blocks,
                         (BlockRef("Green", "65"),))
        self.assertEqual(snap.cancelled_orders[0].reason, "block closed")
        with self.assertRaisesRegex(UnsafeActionError, "closed"):
            ctc.dispatch("T3", "Green", "65")
        # It stays closed after the train has left, and after leaving
        # maintenance.
        ctc.set_maintenance_mode(False)
        step_at(ctc, at("T1", "66"))
        self.assertEqual(
            ctc.snapshot().outputs.track_controller.closed_blocks,
            (BlockRef("Green", "65"),))

    def test_reopen_an_occupied_closed_block(self) -> None:
        """Check reopen an occupied closed block."""
        ctc = _maintenance()
        step_at(ctc, at("T1", "65"))
        ctc.set_block_closed("Green", "65", True)
        ctc.set_block_closed("Green", "65", False)
        ctc.step(DT_S, CtcInputs())
        snap = ctc.snapshot()
        self.assertEqual(snap.closed_blocks, ())
        self.assertEqual(snap.outputs.track_controller.closed_blocks, ())


class InputCheckTest(unittest.TestCase):
    """Every reported value is checked, not just its block."""

    def test_bad_values_rejected(self) -> None:
        """Check bad values rejected."""
        cases = {
            "switch position": TrackControllerInputs(
                switches=(SwitchReport("Green", "12", "sideways"),)),
            "crossing state": TrackControllerInputs(
                crossings=(CrossingReport("Green", "19", "blinking"),)),
            "signal aspect": TrackControllerInputs(
                signals=(SignalReport("Green", "12", "PURPLE"),)),
            "signal aspect spelling": TrackControllerInputs(
                signals=(SignalReport("Green", "12", "red"),)),
            "signal off a switch": TrackControllerInputs(
                signals=(SignalReport("Green", "5", "RED"),)),
            "signal on an unknown line": TrackControllerInputs(
                signals=(SignalReport("Blue", "12", "RED"),)),
            "contradictory signal": TrackControllerInputs(signals=(
                SignalReport("Green", "12", "RED"),
                SignalReport("Green", "12", "GREEN"))),
            "occupancy flag": TrackControllerInputs(
                occupancy=(BlockOccupancy("Green", "5", "no"),)),
            "contradictory switch": TrackControllerInputs(switches=(
                SwitchReport("Green", "12", "normal"),
                SwitchReport("Green", "12", "reverse"))),
            "contradictory occupancy": TrackControllerInputs(occupancy=(
                BlockOccupancy("Green", "5", True),
                BlockOccupancy("Green", "5", False))),
        }
        for label, track in cases.items():
            with self.subTest(label), self.assertRaises(InvalidInputError):
                ready_office().step(DT_S,
                                    CtcInputs(track_controller=track))

    def test_every_aspect_and_a_repeated_signal_are_accepted(self) -> None:
        """Check every aspect and a repeated signal are accepted."""
        for aspect in ("RED", "YELLOW", "GREEN", "SUPER_GREEN"):
            signal = SignalReport("Green", "12", aspect)
            with self.subTest(aspect):
                ready_office().step(DT_S, CtcInputs(
                    track_controller=TrackControllerInputs(
                        signals=(signal, signal))))

    def test_signals_staged_while_paused_are_checked_the_same(
            self) -> None:
        # While the clock is paused reports are staged, not stepped
        # with; they are checked as they arrive, as a step checks them.
        """Check signals staged while paused are checked the same."""
        office = ready_office()
        green = SignalReport("Green", "12", "GREEN")
        office.stage_inputs(CtcInputs(track_controller=TrackControllerInputs(
            signals=(green, green))))
        with self.assertRaises(InvalidInputError):
            office.stage_inputs(CtcInputs(
                track_controller=TrackControllerInputs(signals=(
                    green, SignalReport("Green", "12", "RED")))))

    def test_repeated_identical_reports_are_fine(self) -> None:
        """Check repeated identical reports are fine."""
        ready_office().step(DT_S, CtcInputs(
            track_controller=TrackControllerInputs(
                switches=(SwitchReport("Green", "12", "normal"),
                          SwitchReport("Green", "12", "normal")),
                occupancy=(BlockOccupancy("Green", "5", True),
                           BlockOccupancy("Green", "5", True)))))

    def test_train_ids_are_trimmed(self) -> None:
        """Check train IDs are trimmed."""
        ctc = ready_office()
        ctc.dispatch(" T1 ", "Green", "65")
        ctc.dispatch("T1", "Green", "73")
        self.assertEqual([(o.train_id, o.destination_block_id)
                          for o in ctc.snapshot().orders], [("T1", "73")])
        ctc.place_train(" T2", "Green", "62")
        self.assertEqual(ctc.snapshot().trains[0].train_id, "T2")

    def test_the_dispatcher_cannot_cancel_an_order(self) -> None:
        # Not asked for by the customer: an order can be replaced
        # (reroute) but never withdrawn by the dispatcher.
        """Check the dispatcher cannot cancel an order."""
        ctc = ready_office()
        self.assertFalse(hasattr(ctc, "cancel_dispatch"))
        ctc.dispatch("T1", "Green", "65")
        with self.assertRaises(InvalidInputError):
            apply_action(ctc, "cancel_dispatch", {"train_id": "T1"})
        self.assertEqual([o.train_id for o in ctc.snapshot().orders],
                         ["T1"])

    def test_dt_must_be_a_real_number(self) -> None:
        """Check dt must be a real number."""
        for dt in (True, "0.1"):
            with self.subTest(dt=dt), self.assertRaises(InvalidTimeStepError):
                ready_office().step(dt, CtcInputs())  # type: ignore

    def test_schedule_stops_must_be_on_the_layout(self) -> None:
        """Check schedule stops must be on the layout."""
        def schedule(line: str, block: str):
            return parse_schedule({"time_unit": "s", "lines": [
                {"line": line, "trains": [{"train_id": "1", "stops": [
                    {"block_id": block, "arrival_s": 0}]}]}]})
        for line, block in (("Green", "999"), ("Blue", "1")):
            with self.subTest(line=line), self.assertRaises(
                    InvalidInputError):
                ready_office().load_schedule(schedule(line, block))
        ready_office().load_schedule(schedule("Green", "65"))


class StrictActionTest(unittest.TestCase):
    """Actions sent over a link take real booleans only."""

    def test_string_false_is_not_true(self) -> None:
        """Check string false is not true."""
        ctc = _maintenance()
        for op, args in (
                ("set_block_closed", {"line": "Green", "block_id": "3",
                                      "closed": "false"}),
                ("set_maintenance_mode", {"active": "false"}),
                ("set_clock_speedup", {"active": 0}),
                ("set_clock_paused", {"paused": "false"})):
            with self.subTest(op=op), self.assertRaises(InvalidInputError):
                apply_action(ctc, op, args)
        snap = ctc.snapshot()
        self.assertEqual(snap.outputs.track_controller.closed_blocks, ())
        self.assertTrue(snap.maintenance_mode)

    def test_wrongly_shaped_inputs_are_a_clear_error(self) -> None:
        """Check wrongly shaped inputs are a clear error."""
        for bad in ([], {"track_controller": []},
                    {"track_controller": {"occupancy": {"x": 1}}},
                    {"track_controller": {"occupancy": [5]}}):
            with self.subTest(bad=bad), self.assertRaises(WireFormatError):
                inputs_from_wire(bad)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
