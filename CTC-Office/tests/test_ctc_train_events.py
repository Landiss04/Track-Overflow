"""Tests for the train events in the CTC Office's outputs (D022; R35,
R46, R47): ``new_trains`` when it releases a train from the yard, and
``retired_trains`` when a train sent back to the yard has stopped at the
yard entry block. Each event is in the outputs of exactly one step. A
manual train is sent back by the dispatcher's "return to yard" action
(R66).

Run from ``CTC-Office`` with ``python -m unittest discover tests``.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ctc.interface import (  # noqa: E402
    CtcOffice,
    CtcOutputs,
    NewTrain,
    RetiredTrain,
    TrackControllerOutputs,
    TrainSuggestion,
)
from ctc.model import (  # noqa: E402
    InvalidInputError,
    StubCtcOffice,
    UnsafeActionError,
)
from ctc.schedule import Schedule, load_schedule  # noqa: E402
from ctc.scheduler import TO_YARD, Progress  # noqa: E402
from ctc.wire import outputs_from_wire, to_wire  # noqa: E402
from tests.occupancy import ready_office, reports  # noqa: E402

SCHEDULE = load_schedule(
    Path(__file__).resolve().parents[2] / "utils" / "schedule_v4.json")


def _step(ctc: StubCtcOffice, *blocks: str, line: str = "Green",
          dt: float = 1.0, ready: bool = True,
          others: tuple[tuple[str, str], ...] = ()) -> CtcOutputs:
    """Step with ``blocks`` of ``line`` (and ``others``) occupied."""
    return ctc.step(dt, reports(
        occupied=[(line, b) for b in blocks] + list(others), ready=ready))


def _released(out: CtcOutputs) -> list[tuple[str, str]]:
    return [(t.train_id, t.line) for t in out.new_trains]


def _retired(out: CtcOutputs) -> list[str]:
    return [t.train_id for t in out.retired_trains]


class ReleaseTest(unittest.TestCase):
    """The CTC releases a waiting train from the yard, and reports it
    once, only when R46's conditions hold."""

    def test_released_once_then_found_at_the_exit_block(self) -> None:
        """Check released once then found at the exit block."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "70")
        self.assertEqual(_released(_step(ctc)), [("T1", "Green")])
        # Not again, while it is on its way out or once it is on track.
        self.assertEqual(_released(_step(ctc)), [])
        out = _step(ctc, "63")
        self.assertEqual(_released(out), [])
        self.assertEqual([t.train_id for t in ctc.snapshot().trains],
                         ["T1"])
        for _ in range(5):
            self.assertEqual(_released(_step(ctc, "63")), [])
        # The snapshot repeats only the last step's events: none.
        self.assertEqual(ctc.snapshot().outputs.new_trains, ())

    def test_snapshot_repeats_the_last_steps_events(self) -> None:
        """Check snapshot repeats the last steps events."""
        ctc = ready_office()
        ctc.dispatch("T1", "Red", "7")
        out = _step(ctc, line="Red")
        self.assertEqual(out.new_trains, (NewTrain("T1", "Red"),))
        self.assertEqual(ctc.snapshot().outputs, out)

    def test_not_while_the_line_is_not_ready(self) -> None:
        """Check not while the line is not ready."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "70")
        for _ in range(3):
            self.assertEqual(_released(_step(ctc, ready=False)), [])
        self.assertEqual(_released(_step(ctc)), [("T1", "Green")])

    def test_not_while_the_exit_block_is_occupied(self) -> None:
        """Check not while the exit block is occupied."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "70")
        # 63 is occupied with no train released: a failure. T1 waits.
        ctc.stage_inputs(reports(occupied=[("Green", "63")]))
        for _ in range(3):
            self.assertEqual(_released(_step(ctc, "63")), [])
        self.assertEqual(ctc.snapshot().trains, ())
        self.assertEqual(_released(_step(ctc)), [("T1", "Green")])

    def test_not_while_a_train_is_authorized_into_it(self) -> None:
        # T2 in Green 62 is sent through 63: its authority holds 63.
        """Check not while a train is authorized into it."""
        ctc = ready_office()
        ctc.place_train("T2", "Green", "62")
        ctc.dispatch("T2", "Green", "70")
        ctc.dispatch("T1", "Green", "70")
        out = _step(ctc, "62")
        self.assertEqual(_released(out), [])
        (limit,) = [a for a in ctc.snapshot().authorities
                    if a.train_id == "T2"]
        self.assertIn("63", limit.route[1:limit.blocks + 1])
        # T2 passes through 63 and 64 and on to 65; then T1 may go.
        for blocks in (("62", "63"), ("63",), ("63", "64"), ("64",),
                       ("64", "65")):
            ctc.place_train("T2", "Green", blocks[-1])
            self.assertEqual(_released(_step(ctc, *blocks)), [])
        ctc.place_train("T2", "Green", "65")
        self.assertEqual(_released(_step(ctc, "65")), [("T1", "Green")])

    def test_not_next_to_a_train(self) -> None:
        # Out on 63 next to T2 in 64, the wayside would hold them both.
        """Check not next to a train."""
        ctc = ready_office()
        ctc.place_train("T2", "Green", "64")
        ctc.dispatch("T2", "Green", "70")
        ctc.dispatch("T1", "Green", "70")
        self.assertEqual(_released(_step(ctc, "64")), [])

    def test_not_next_to_a_block_a_train_is_authorized_into(self) -> None:
        """Check not next to a block a train is authorized into."""
        ctc = ready_office()
        ctc.place_train("T2", "Green", "61")
        ctc.dispatch("T2", "Green", "62")
        ctc.dispatch("T1", "Green", "70")
        self.assertEqual(_released(_step(ctc, "61")), [])

    def test_not_next_to_a_failed_block(self) -> None:
        # A failed block reads occupied, so the wayside holds beside it.
        """Check not next to a failed block."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "70")
        self.assertEqual(_released(_step(ctc, "62")), [])

    def test_not_while_the_scheduler_holds_the_run(self) -> None:
        """Check not while the scheduler holds the run."""
        runs = tuple(t for t in SCHEDULE.trains
                     if t.line == "Green" and t.train_id == "1")
        ctc = ready_office()
        ctc.load_schedule(Schedule("G1 only", runs))
        ctc.set_automatic_mode(True)
        # G1 is due and ordered, but 63 is occupied (a failure).
        ctc.stage_inputs(reports(occupied=[("Green", "63")]))
        self.assertEqual(_released(_step(ctc, "63")), [])
        self.assertEqual([o.train_id for o in ctc.snapshot().orders],
                         ["G1"])
        # The dispatcher pauses automatic dispatch: the run holds.
        ctc.set_dispatch_paused(True)
        self.assertEqual(_released(_step(ctc)), [])
        self.assertEqual(_released(_step(ctc)), [])
        # Outside automatic mode the schedule holds too.
        ctc.set_dispatch_paused(False)
        ctc.set_automatic_mode(False)
        self.assertEqual(_released(_step(ctc)), [])
        ctc.set_automatic_mode(True)
        self.assertEqual(_released(_step(ctc)), [("G1", "Green")])

    def test_runs_held_past_their_time_leave_a_headway_apart(self) -> None:
        # G1 and G2 are due 180 s apart. Both are kept in the yard past
        # their times (63 reads occupied); once it clears they still
        # leave 180 s apart, not one straight after the other.
        """Check runs held past their time leave a headway apart."""
        runs = tuple(t for t in SCHEDULE.trains
                     if t.line == "Green" and t.train_id in ("1", "2"))
        ctc = ready_office()
        ctc.load_schedule(Schedule("G1 and G2", runs))
        ctc.set_automatic_mode(True)
        ctc.stage_inputs(reports(occupied=[("Green", "63")]))
        self.assertEqual(_released(_step(ctc, "63")), [])
        self.assertEqual(_released(_step(ctc, "63", dt=400.0)), [])
        self.assertEqual(_released(_step(ctc)), [("G1", "Green")])
        # G1 is out and gone (lost here, to leave the track clear).
        _step(ctc, "63")
        self.assertEqual(_released(_step(ctc)), [])
        self.assertEqual(ctc.snapshot().lost_trains, ("G1",))
        self.assertEqual(_released(_step(ctc, dt=100.0)), [])
        self.assertEqual(_released(_step(ctc, dt=70.0)), [])
        self.assertEqual(_released(_step(ctc, dt=10.0)), [("G2", "Green")])

    def test_four_runs_held_past_their_time_stay_a_headway_apart(
            self) -> None:
        # SCRUM-144 (Run B): G4 to G7 left 23 to 34 s apart after a
        # hold, against a 180 s headway. Here G1 to G4 are all kept in
        # the yard past their times; once it clears, each leaves the
        # schedule's headway after the one before, never sooner.
        """Check four runs held past their time stay a headway apart."""
        runs = tuple(t for t in SCHEDULE.trains
                     if t.line == "Green" and t.train_id in ("1", "2", "3",
                                                             "4"))
        headways = {f"G{t.train_id}": t.departure_s for t in runs}
        ctc = ready_office()
        ctc.load_schedule(Schedule("G1 to G4", runs))
        ctc.set_automatic_mode(True)
        ctc.stage_inputs(reports(occupied=[("Green", "63")]))
        self.assertEqual(_released(_step(ctc, "63")), [])
        self.assertEqual(_released(_step(ctc, "63", dt=700.0)), [])
        now, released_at, out_on_63 = 701.0, {}, False
        while len(released_at) < 4 and now < 2000.0:
            # A released train shows on 63 for a step, then is gone.
            out = _step(ctc, *(("63",) if out_on_63 else ()))
            now += 1.0
            out_on_63 = False
            for train_id, _ in _released(out):
                released_at[train_id] = now
                out_on_63 = True
        self.assertEqual(sorted(released_at), ["G1", "G2", "G3", "G4"])
        order = sorted(released_at, key=released_at.get)
        self.assertEqual(order, ["G1", "G2", "G3", "G4"])
        for before, after in zip(order, order[1:]):
            with self.subTest(before=before, after=after):
                self.assertGreaterEqual(
                    released_at[after] - released_at[before],
                    headways[after] - headways[before])

    def test_manual_trains_keep_no_headway(self) -> None:
        """Check manual trains keep no headway."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "70")
        ctc.dispatch("T2", "Green", "70")
        self.assertEqual(_released(_step(ctc)), [("T1", "Green")])
        _step(ctc, "63")
        self.assertEqual(_released(_step(ctc)), [("T2", "Green")])

    def test_one_per_line_at_a_time_most_behind_schedule_first(
            self) -> None:
        """Check one per line at a time most behind schedule first."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "70")
        ctc.dispatch("T2", "Green", "70", arrival_s=8 * 3600)
        ctc.dispatch("T3", "Red", "7")
        out = _step(ctc)
        # One per line: T2 has a requested arrival, so it goes first.
        self.assertEqual(sorted(_released(out)),
                         [("T2", "Green"), ("T3", "Red")])
        # T1 waits while T2 is released but not yet out, and while it
        # holds 63.
        self.assertEqual(_released(_step(ctc)), [])
        self.assertEqual(_released(_step(ctc, "63")), [])
        for _ in range(10):
            self.assertEqual(_released(_step(ctc, "63")), [])
        self.assertEqual(_released(_step(ctc, "63", "64")), [])
        # 63 clear, but T2 in 64 is next to it.
        self.assertEqual(_released(_step(ctc, "64")), [])
        self.assertEqual(_released(_step(ctc, "64", "65")), [])
        # One block clear behind T2, and its authority runs on from
        # there.
        self.assertEqual(_released(_step(ctc, "65")), [("T1", "Green")])

    def test_a_released_train_holds_its_exit_block(self) -> None:
        # Released, not yet seen: no other train is given 63.
        """Check a released train holds its exit block."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "70")
        _step(ctc)
        ctc.place_train("T2", "Green", "62")
        ctc.dispatch("T2", "Green", "64")
        _step(ctc, "62")
        (limit,) = [a for a in ctc.snapshot().authorities
                    if a.train_id == "T2"]
        self.assertEqual((limit.blocks, limit.reason, limit.at,
                          limit.held_by), (0, "reserved", "63", "T1"))

    def test_only_a_released_train_is_found_leaving_the_yard(self) -> None:
        # 63 becomes occupied on the step T1 is ordered, before the
        # CTC has released it: that is not T1.
        """Check only a released train is found leaving the yard."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "70")
        out = _step(ctc, "63")
        self.assertEqual((_released(out), ctc.snapshot().trains), ([], ()))

    def test_ids_are_the_ctcs(self) -> None:
        """Check IDs are the ctcs."""
        ctc = ready_office()
        ctc.dispatch("  Train 7 ", "Green", "70")
        self.assertEqual(_released(_step(ctc)), [("Train 7", "Green")])


class RetireTest(unittest.TestCase):
    """A run sent back to the yard is retired at the yard entry block
    once it has stopped there, with authority 0 at its destination."""

    def _to_yard(self) -> StubCtcOffice:
        # G1 on its way back to the yard, in Green 56, sent to 57.
        runs = tuple(t for t in SCHEDULE.trains
                     if t.line == "Green" and t.train_id == "1")
        ctc = ready_office()
        ctc.load_schedule(Schedule("G1 only", runs))
        ctc.set_automatic_mode(True)
        # The clock runs: the schedule starts, and is timed from now.
        ctc.set_clock_paused(False)
        plan = ctc._auto.plans[0]
        # At its plan's last 56: it runs through 56 and 57 before.
        self.assertEqual(plan.path[plan.yard_index - 1:plan.yard_index + 1],
                         ("56", "57"))
        ctc._auto.progress["G1"] = Progress(
            TO_YARD, len(plan.stops), at=plan.yard_index - 1)
        ctc.dispatch("G1", "Green", "57")
        ctc.place_train("G1", "Green", "56")
        return ctc

    def test_retired_once_when_stopped_at_the_yard_entry(self) -> None:
        """Check retired once when stopped at the yard entry."""
        ctc = self._to_yard()
        for _ in range(10):
            out = _step(ctc, "56")
            self.assertEqual(_retired(out), [])
        # It crosses into 57, its destination: still moving.
        self.assertEqual(_retired(_step(ctc, "56", "57")), [])
        out = _step(ctc, "57", dt=0.5)
        self.assertEqual(_retired(out), [])
        (here,) = out.track_controller.suggestions
        self.assertEqual((here.block_id, here.authority_blocks), ("57", 0))
        # Once it can no longer be moving, braking at the service rate
        # since it was told to stop, it is retired: once.
        events = []
        for _ in range(20):
            events += _retired(_step(ctc, "57", dt=0.5))
        self.assertEqual(events, ["G1"])
        # Retired: nothing more is sent for it, and its order is gone.
        snap = ctc.snapshot()
        self.assertEqual(snap.outputs.track_controller.suggestions, ())
        self.assertEqual(snap.orders, ())
        # The harness removes it, which clears 57: the run is done, the
        # train is not lost, and nothing is released or retired again.
        out = _step(ctc)
        self.assertEqual((_retired(out), _released(out)), ([], []))
        snap = ctc.snapshot()
        self.assertEqual(snap.lost_trains, ())
        self.assertEqual(snap.trains, ())
        (run,) = snap.scheduled_runs
        self.assertEqual(run.status, "done")
        for _ in range(3):
            out = _step(ctc)
            self.assertEqual((_retired(out), _released(out)), ([], []))

    def test_not_retired_short_of_the_yard_entry(self) -> None:
        """Check not retired short of the yard entry."""
        ctc = self._to_yard()
        for _ in range(30):
            self.assertEqual(_retired(_step(ctc, "56")), [])

    def test_a_manual_train_at_57_is_not_retired(self) -> None:
        # Not sent back to the yard (no return-to-yard action): a train
        # whose destination is Overbrook stops there and stays.
        """Check a manual train at 57 is not retired."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "57")
        ctc.place_train("T1", "Green", "57")
        for _ in range(30):
            self.assertEqual(_retired(_step(ctc, "57")), [])
        self.assertEqual([t.train_id for t in ctc.snapshot().trains],
                         ["T1"])


class ReturnToYardTest(unittest.TestCase):
    """The dispatcher's "return to yard" action (R66, D022) sends a
    manual train to its line's yard entry block, where it is retired
    the same way as a scheduled run: once, when it has stopped there
    with authority 0 at its destination."""

    def _manual(self, block: str = "56", line: str = "Green",
                train_id: str = "T1") -> StubCtcOffice:
        # A manual train on the track, with an order elsewhere.
        ctc = ready_office()
        ctc.place_train(train_id, line, block)
        ctc.dispatch(train_id, line, "65" if line == "Green" else "16")
        return ctc

    def _orders(self, ctc: StubCtcOffice) -> dict[str, str]:
        return {o.train_id: o.destination_block_id
                for o in ctc.snapshot().orders}

    def test_part_of_the_module_contract(self) -> None:
        """Check part of the module contract."""
        self.assertTrue(callable(getattr(CtcOffice, "return_to_yard")))

    def test_ordered_to_the_yard_entry_and_retired_once(self) -> None:
        """Check ordered to the yard entry and retired once."""
        ctc = self._manual()
        ctc.return_to_yard("T1")
        # The yard is queued after 65; once 65 goes, it is next.
        ctc.remove_stop("T1", 0)
        (order,) = ctc.snapshot().orders
        self.assertEqual((order.line, order.destination_block_id,
                          order.arrival_s), ("Green", "57", None))
        for _ in range(5):
            self.assertEqual(_retired(_step(ctc, "56")), [])
        self.assertEqual(_retired(_step(ctc, "56", "57")), [])
        events = _retired(_step(ctc, "57", dt=0.5))
        for _ in range(20):
            events += _retired(_step(ctc, "57", dt=0.5))
        self.assertEqual(events, ["T1"])
        snap = ctc.snapshot()
        self.assertEqual(snap.outputs.track_controller.suggestions, ())
        self.assertEqual(snap.orders, ())
        # The harness removes it; 57 clears. It is not lost, and nothing
        # is released or retired again.
        for _ in range(3):
            out = _step(ctc)
            self.assertEqual((_retired(out), _released(out)), ([], []))
        snap = ctc.snapshot()
        self.assertEqual((snap.trains, snap.lost_trains), ((), ()))

    def test_red_goes_back_to_block_9(self) -> None:
        """Check red goes back to block 9."""
        ctc = self._manual("7", "Red", "R7")
        ctc.return_to_yard(" R7 ")
        ctc.remove_stop("R7", 0)
        self.assertEqual(self._orders(ctc), {"R7": "9"})
        ctc.place_train("R7", "Red", "9")
        events: list[str] = []
        for _ in range(20):
            events += _retired(_step(ctc, "9", line="Red", dt=0.5))
        self.assertEqual(events, ["R7"])

    def test_a_train_not_on_the_track_is_refused(self) -> None:
        """Check a train not on the track is refused."""
        ctc = ready_office()
        # Waiting in the yard with an order, or never seen at all.
        ctc.dispatch("T2", "Green", "70")
        for train_id in ("T2", "T9", "", "   "):
            with self.subTest(train=train_id):
                with self.assertRaises(InvalidInputError):
                    ctc.return_to_yard(train_id)
        self.assertEqual(self._orders(ctc), {"T2": "70"})

    def test_safety_refusals_change_nothing(self) -> None:
        # The yard entry block closed, with or without a train in it.
        """Check safety refusals change nothing."""
        ctc = self._manual()
        ctc.set_maintenance_mode(True)
        ctc.set_block_closed("Green", "57", True)
        with self.assertRaisesRegex(UnsafeActionError, "closed"):
            ctc.return_to_yard("T1")
        self.assertEqual(self._orders(ctc), {"T1": "65"})
        ctc.set_block_closed("Green", "57", False)
        ctc.place_train("T3", "Green", "57")
        ctc.stage_inputs(reports(occupied=[("Green", "56"),
                                           ("Green", "57")]))
        ctc.set_block_closed("Green", "57", True)
        with self.assertRaisesRegex(UnsafeActionError, "closed"):
            ctc.return_to_yard("T1")
        self.assertEqual(self._orders(ctc), {"T1": "65"})

    def test_refused_while_the_line_is_not_ready(self) -> None:
        """Check refused while the line is not ready."""
        ctc = self._manual()
        ctc.stage_inputs(reports(occupied=[("Green", "56")], ready=False))
        with self.assertRaisesRegex(UnsafeActionError, "not ready"):
            ctc.return_to_yard("T1")
        self.assertEqual(self._orders(ctc), {"T1": "65"})

    def test_a_run_of_the_schedule_is_refused(self) -> None:
        # The schedule sends its own runs back to the yard.
        """Check a run of the schedule is refused."""
        runs = tuple(t for t in SCHEDULE.trains
                     if t.line == "Green" and t.train_id == "1")
        ctc = ready_office()
        ctc.load_schedule(Schedule("G1 only", runs))
        ctc.place_train("G1", "Green", "56")
        with self.assertRaisesRegex(InvalidInputError, "schedule"):
            ctc.return_to_yard("G1")
        self.assertEqual(self._orders(ctc), {})

    def test_a_new_order_withdraws_the_return(self) -> None:
        # On its way back, then given an order of its own (here, to 57
        # too): it stops there like any manual train, and is not
        # retired.
        """Check a new order withdraws the return."""
        ctc = self._manual()
        ctc.return_to_yard("T1")
        ctc.remove_stop("T1", 0)
        ctc.dispatch("T1", "Green", "57")
        ctc.place_train("T1", "Green", "57")
        for _ in range(30):
            self.assertEqual(_retired(_step(ctc, "57")), [])
        self.assertEqual(self._orders(ctc), {"T1": "57"})


class WireTest(unittest.TestCase):
    """The events in JSON, as the harness's roster reads them."""

    def test_round_trip_and_shape(self) -> None:
        """Check round trip and shape."""
        out = CtcOutputs(
            track_controller=TrackControllerOutputs(suggestions=(
                TrainSuggestion("G1", "Green", "63", 18, 2),
                TrainSuggestion("G1", "Green", "64", 17, 1))),
            new_trains=(NewTrain("G1", "Green"), NewTrain("R1", "Red")),
            retired_trains=(RetiredTrain("G2"),))
        data = json.loads(json.dumps(to_wire(out)))
        self.assertEqual(data["new_trains"],
                         [{"train_id": "G1", "line": "Green"},
                          {"train_id": "R1", "line": "Red"}])
        self.assertEqual(data["retired_trains"], [{"train_id": "G2"}])
        self.assertEqual(outputs_from_wire(data), out)

    def test_left_out_is_no_events(self) -> None:
        """Check left out is no events."""
        out = outputs_from_wire({"clock_paused": False})
        self.assertEqual((out.new_trains, out.retired_trains), ((), ()))

    def test_the_roster_applies_them(self) -> None:
        """Check the roster applies them."""
        from common.harness.roster import Roster
        roster = Roster("ctc-office")
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "70")
        roster.apply(to_wire(_step(ctc)), 1.0)
        for _ in range(3):
            events = roster.apply(to_wire(_step(ctc)), 2.0)
            self.assertEqual(events, [])
        self.assertEqual([(t.train_id, t.line) for t in roster],
                         [("T1", "Green")])


if __name__ == "__main__":
    unittest.main()
