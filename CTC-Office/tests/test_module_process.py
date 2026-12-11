"""The CTC Office process the harness drives, without the harness.

The process's step is called directly, as the harness's ``STEP`` would
call it: the JSON form of the inputs and outputs (``ctc.wire``), a bad
input refusing the tick and changing nothing, ticket sales counted once
per step, the harness's time in the window's header, Run, Pause and the
speed reaching the harness as ``STATE`` (R51), no test link (D025), the
window redrawn after the reply, and the test-only options that stand in
for the dispatcher.

Run from ``CTC-Office`` with ``python -m unittest discover tests``.
"""

from __future__ import annotations

import json
import os
import sys
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from PySide6.QtCore import QCoreApplication  # noqa: E402

from ctc.module_process import (  # noqa: E402
    WINDOW_REFRESH_MS,
    WINDOW_REFRESH_MS_AT_SPEEDUP,
    CtcOfficeProcess,
    Dispatch,
    _parse_args,
    layout_files,
)
from ctc.schedule import load_schedule  # noqa: E402
from ctc.track_layout import load_layout  # noqa: E402
from ctc_ui.ctc_host import CtcHost  # noqa: E402
from ctc_ui.harness_clock import time_of_day_text  # noqa: E402
from utils.module_link import TickRejectedError  # noqa: E402

_APP = QCoreApplication.instance() or QCoreApplication(sys.argv[:1])

DT_S = 0.1
FIVE_AM_S = 18_000.0
SECONDS_PER_DAY = 86_400.0
_LAYOUT = load_layout(layout_files())
SCHEDULE_FILE = (
    Path(__file__).resolve().parents[2] / "utils" / "schedule_v4.json"
)


def waysides(ready: bool = True) -> list[dict[str, Any]]:
    """The Green Line's six waysides, as the Track Controller
    reports."""
    return [
        {"wayside_id": f"GTC-0{n}", "line": "Green", "ready": ready,
         "reason": "" if ready else "no PLC program"}
        for n in range(1, 7)
    ]


def wire_inputs(
    occupied: tuple[str, ...] = (),
    ready: bool = True,
    sales: dict[str, int] | None = None,
) -> dict[str, Any]:
    """The module's inputs as the harness sends them."""
    return {
        "track_controller": {
            "occupancy": [
                {"line": "Green", "block_id": block, "occupied": True}
                for block in occupied
            ],
            "switches": [],
            "crossings": [],
            "waysides": waysides(ready),
        },
        "track_model": {"ticket_sales": dict(sales or {})},
    }


def wait_for(condition: Callable[[], bool], timeout_s: float = 3.0) -> bool:
    """Spin the event loop until ``condition`` holds or time runs
    out."""
    deadline = time.monotonic() + timeout_s
    while not condition() and time.monotonic() < deadline:
        _APP.processEvents()
    return condition()


class _ProcessCase(unittest.TestCase):
    """A process to step, as the harness steps it."""

    def make(self, **options: Any) -> CtcOfficeProcess:
        """A process on a fresh module, its pushes recorded."""
        self.host = CtcHost(layout=_LAYOUT, serve_test_ui=False)
        self.addCleanup(self.host.deleteLater)
        process = CtcOfficeProcess(
            self.host, "unused", parent=self.host, **options
        )
        self.pushed: list[dict[str, Any]] = []
        patcher = mock.patch.object(
            process._link, "push_state", self.pushed.append
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        return process

    def setUp(self) -> None:
        self.process = self.make()
        self.tick = 0

    def step(self, inputs: dict[str, Any] | None = None) -> dict[str, Any]:
        """One step, its inputs and outputs through JSON."""
        self.tick += 1
        sent = json.loads(json.dumps(inputs or wire_inputs()))
        return json.loads(json.dumps(self.process.step(
            self.tick, DT_S, FIVE_AM_S + self.tick * DT_S, sent
        )))


class ProcessTest(_ProcessCase):
    """One step at a time, as the harness sends them."""

    def test_the_outputs_are_the_modules_json_form(self) -> None:
        """Check the outputs are the modules JSON form."""
        outputs = self.step()
        self.assertEqual(
            set(outputs["track_controller"]),
            {"suggestions", "closed_blocks", "switch_commands",
             "route_requests"},
        )
        self.assertIs(outputs["clock_paused"], True)
        self.assertIs(outputs["clock_speedup"], False)

    def test_it_opens_no_test_link(self) -> None:
        # D025: the harness drives the module, and nothing else does.
        """Check it opens no test link."""
        self.assertIsNone(self.host._server)

    def test_a_bad_input_refuses_the_tick_and_changes_nothing(
        self,
    ) -> None:
        """Check a bad input refuses the tick and changes nothing."""
        self.step(wire_inputs(sales={"GLENBURY": 2}))
        before = self.host.module.snapshot()
        missing = wire_inputs()
        del missing["track_controller"]["waysides"][0]["ready"]
        for bad in (
            {**wire_inputs(), "extra": {}},
            missing,
            wire_inputs(occupied=("999",)),
            wire_inputs(sales={"NOWHERE": 1}),
            wire_inputs(sales={"GLENBURY": -1}),
            {"track_controller": {"occupancy": "63"}},
        ):
            with self.subTest(bad=bad), self.assertRaises(TickRejectedError):
                self.process.step(2, DT_S, FIVE_AM_S, bad)
        with self.assertRaises(TickRejectedError):
            self.process.step(2, -DT_S, FIVE_AM_S, wire_inputs())
        self.assertEqual(self.host.module.snapshot(), before)

    def test_signal_aspects_arrive_over_the_wire(self) -> None:
        """Check signal aspects arrive over the wire."""
        wire = wire_inputs()
        wire["track_controller"]["signals"] = [
            {"line": "Green", "signal_id": "12", "aspect": "YELLOW"},
            {"line": "Red", "signal_id": "15", "aspect": "SUPER_GREEN"}]
        self.step(wire)
        self.assertEqual(self.host.signalStates,
                         {"Green:12": "YELLOW", "Red:15": "SUPER_GREEN"})
        # A bad aspect refuses the tick, like any other bad input.
        before = self.host.module.snapshot()
        wire["track_controller"]["signals"][0]["aspect"] = "yellow"
        with self.assertRaises(TickRejectedError):
            self.process.step(99, DT_S, FIVE_AM_S + 99, wire)
        self.assertEqual(self.host.module.snapshot(), before)

    def test_each_steps_ticket_sales_count_once(self) -> None:
        """Check each steps ticket sales count once."""
        self.step(wire_inputs(sales={"GLENBURY": 3}))
        self.step(wire_inputs(sales={"GLENBURY": 2, "DORMONT": 1}))
        self.step()
        sold = self.host.module.snapshot().tickets_sold
        self.assertEqual((sold["GLENBURY"], sold["DORMONT"]), (5, 1))

    def test_the_header_shows_the_harness_time(self) -> None:
        """Check the header shows the harness time."""
        clock = self.process.clock
        self.assertEqual(clock.property("timeText"), "05:00:00")
        self.process.step(1, DT_S, FIVE_AM_S + 3_725.0, wire_inputs())
        self.assertEqual(clock.property("timeText"), "06:02:05")
        # Unwrapped: a day on is the same time of day.
        self.assertEqual(
            time_of_day_text(FIVE_AM_S + SECONDS_PER_DAY), "05:00:00"
        )

    def test_it_starts_paused_at_1x(self) -> None:
        """Check it starts paused at 1x."""
        clock = self.process.clock
        self.assertTrue(clock.property("paused"))
        self.assertEqual(clock.property("speed"), 1)

    def test_run_pause_and_speed_go_to_the_harness_at_once(self) -> None:
        """Check run pause and speed go to the harness at once."""
        clock = self.process.clock
        # Before READY nothing may go: READY comes first.
        clock.resume()
        self.assertEqual(self.pushed, [])
        self.process._announce()
        self.assertEqual(
            self.pushed, [{"clock_paused": False, "clock_speedup": False}]
        )
        clock.setSpeed(10)
        clock.pause()
        clock.pause()
        self.assertEqual(self.pushed[1:], [
            {"clock_paused": False, "clock_speedup": True},
            {"clock_paused": True, "clock_speedup": True},
        ])
        # The outputs carry them too.
        outputs = self.step()
        self.assertEqual(
            (outputs["clock_paused"], outputs["clock_speedup"]),
            (True, True),
        )

    def test_the_window_redraws_after_the_reply(self) -> None:
        """Check the window redraws after the reply."""
        redraws: list[int] = []
        self.host.stateChanged.connect(lambda: redraws.append(1))
        self.step()
        self.assertEqual(redraws, [])
        self.assertTrue(wait_for(
            lambda: bool(redraws), timeout_s=10 * WINDOW_REFRESH_MS / 1000
        ))

    def test_the_redraw_interval_stretches_at_10x(self) -> None:
        # EXPERIMENT (10x-pi-speed): a slower redraw while the clock is
        # at 10x.
        """Check the redraw interval stretches at 10x."""
        self.step()
        self.assertEqual(self.process._redraw.interval(), WINDOW_REFRESH_MS)
        self.process._redraw.stop()
        with mock.patch.object(type(self.process.clock), "speed", 10):
            self.step()
        self.assertEqual(
            self.process._redraw.interval(), WINDOW_REFRESH_MS_AT_SPEEDUP
        )


class TestOptionsTest(_ProcessCase):
    """The options that stand in for the dispatcher, in tests only."""

    def test_run_on_ready_presses_run_after_ready(self) -> None:
        """Check run on ready presses run after ready."""
        process = self.make(run_on_ready=True)
        self.assertEqual(self.pushed, [])
        process._announce()
        self.assertEqual(
            self.pushed, [{"clock_paused": False, "clock_speedup": False}]
        )

    def test_speedup_from_the_start(self) -> None:
        """Check speedup from the start."""
        process = self.make(speedup_at_tick=0, run_on_ready=True)
        process._announce()
        self.assertEqual(self.pushed[-1],
                         {"clock_paused": False, "clock_speedup": True})

    def test_speedup_at_a_tick_is_pressed_after_its_reply(self) -> None:
        """Check speedup at a tick is pressed after its reply."""
        self.process = self.make(speedup_at_tick=2)
        self.process._announce()
        self.assertFalse(self.step()["clock_speedup"])
        # Pressed after the reply to step 2, so its outputs say 1x.
        self.assertFalse(self.step()["clock_speedup"])
        self.assertTrue(wait_for(lambda: bool(self.pushed)))
        self.assertTrue(self.pushed[-1]["clock_speedup"])
        self.assertTrue(self.step()["clock_speedup"])

    def test_a_dispatch_waits_for_its_line_to_be_ready(self) -> None:
        """Check a dispatch waits for its line to be ready."""
        self.process = self.make(
            dispatches=[Dispatch("G1", "Green", "65")]
        )
        self.step(wire_inputs(ready=False))
        self.assertEqual(self.host.module.snapshot().orders, ())
        self.assertEqual(len(self.process.pending_dispatches), 1)
        self.step()
        (order,) = self.host.module.snapshot().orders
        self.assertEqual(
            (order.train_id, order.line, order.destination_block_id),
            ("G1", "Green", "65"),
        )
        self.assertEqual(self.process.pending_dispatches, ())

    def test_a_train_given_again_queues_its_next_stops(self) -> None:
        """Check a train given again queues its next stops."""
        self.process = self.make(dispatches=[
            Dispatch("G1", "Green", "65"), Dispatch("G1", "Green", "73"),
            Dispatch("G1", "Green", "77"),
        ])
        self.step()
        snap = self.host.module.snapshot()
        self.assertEqual([o.destination_block_id for o in snap.orders],
                         ["65"])
        self.assertEqual(
            [s.destination_block_id for s in snap.queued_stops],
            ["73", "77"])

    def test_the_options_parse(self) -> None:
        """Check the options parse."""
        options = _parse_args([
            "--harness", "server", "--run-on-ready",
            "--speedup-at-tick", "0", "--dispatch", "G1:Green:65",
        ])
        self.assertEqual(options.dispatch, [Dispatch("G1", "Green", "65")])
        self.assertEqual(options.speedup_at_tick, 0)
        for bad in (["--dispatch", "G1:Green"], ["--speedup-at-tick", "-1"]):
            with self.subTest(bad=bad), mock.patch("sys.stderr"), \
                    self.assertRaises(SystemExit):
                _parse_args(["--harness", "server", *bad])


class HarnessTimeTest(_ProcessCase):
    """The module's time is the time of each ``STEP`` (D017), so a tick
    it refused or never got does not shift its schedule."""

    def test_a_refused_or_missed_tick_does_not_shift_the_time(self) -> None:
        """Check a refused or missed tick does not shift the time."""
        module = self.host.module
        self.step()
        with self.assertRaises(TickRejectedError):
            self.process.step(2, DT_S, FIVE_AM_S + 0.2, {"bad": 1})
        # Tick 3 never reached it; tick 4 does.
        self.process.step(4, DT_S, FIVE_AM_S + 0.4, wire_inputs())
        self.assertAlmostEqual(module.snapshot().elapsed_s, 0.4)
        self.assertEqual(self.process.clock.property("timeText"),
                         "05:00:00")
        self.process.step(5, DT_S, FIVE_AM_S + 3_725.0, wire_inputs())
        self.assertAlmostEqual(module.snapshot().elapsed_s, 3_725.0)
        self.assertEqual(self.process.clock.property("timeText"),
                         "06:02:05")

    def test_the_schedule_runs_on_the_harness_time(self) -> None:
        # G2 is due out of the yard at 05:03:00.
        """Check the schedule runs on the harness time."""
        module = self.host.module
        module.load_schedule(load_schedule(SCHEDULE_FILE))
        module.set_automatic_mode(True)
        self.step()
        self.process.step(1_800, DT_S, FIVE_AM_S + 180.0, wire_inputs())
        (g2,) = [run for run in module.snapshot().scheduled_runs
                 if run.train_id == "G2"]
        self.assertEqual(g2.status, "in yard")


if __name__ == "__main__":
    unittest.main()
