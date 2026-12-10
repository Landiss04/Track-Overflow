"""The module: scans, fail-safe holds, maintenance and the report."""

from __future__ import annotations

import hashlib
import math
import unittest
from dataclasses import replace
from unittest import mock

from track_ctrl_hw.controller import HwTrackController
from track_ctrl_hw.errors import (
    InvalidInputError,
    InvalidTimeStepError,
    PlcError,
    TerritoryError,
)
from track_ctrl_hw.interface import (
    BlockRef,
    CtcInputs,
    Suggestion,
    TrackCircuitCommand,
    TrackController,
    TrackControllerInputs,
)
from track_ctrl_hw.plc import Program
from track_ctrl_hw.territory import parse_territory
from track_ctrl_hw.wayside import input_names, speed_limit_whole_mps

from tests.support import (
    complete,
    inputs,
    keys,
    loaded,
    program_source,
    territory,
)


def circuits(controller: HwTrackController, **kwargs: object):
    """Return the track circuit values observed by the fixture."""
    out = controller.step(0.1, inputs(controller, **kwargs))  # type: ignore
    by_number = {
        k.block_id: v for k, v in out.track_model.track_circuits.items()
    }
    return out, by_number


class Contract(unittest.TestCase):
    """Exercise contract."""
    def test_satisfies_the_protocol(self) -> None:
        """Check satisfies the protocol."""
        controller: TrackController = HwTrackController()
        self.assertIsNotNone(controller)
        for name in ("step", "snapshot", "load_territory", "load_program",
                     "reset"):
            self.assertTrue(callable(getattr(HwTrackController, name)))

    def test_rejects_bad_time_steps(self) -> None:
        """Check rejects bad time steps."""
        controller = loaded(1)
        for dt in (0, -0.1, math.inf, math.nan, True, "0.1"):
            with self.subTest(dt=dt), self.assertRaises(InvalidTimeStepError):
                controller.step(dt, inputs(controller))  # type: ignore

    def test_rejects_bad_inputs_before_any_change(self) -> None:
        """Check rejects bad inputs before any change."""
        controller = loaded(1)
        k = keys(controller)
        before = controller.snapshot()
        bad = [
            replace(inputs(controller), time_s=-1),
            replace(inputs(controller), time_s=math.nan),
            replace(inputs(controller), ctc=CtcInputs(
                suggestions={k["3"].ref: Suggestion(-1, 2)})),
            replace(inputs(controller), ctc=CtcInputs(
                suggestions={k["3"].ref: Suggestion(5.5, 2)})),  # type: ignore
            replace(inputs(controller), ctc=CtcInputs(
                switch_commands={k["12"].ref: "sideways"})),  # type: ignore
            replace(inputs(controller), ctc=CtcInputs(
                route_requests={k["12"].ref: "sideways"})),  # type: ignore
            replace(inputs(controller), ctc=CtcInputs(
                route_requests={k["12"]: "reverse"})),  # type: ignore
            # The CTC Office names blocks by BlockRef, not BlockKey.
            replace(inputs(controller), ctc=CtcInputs(
                closed_blocks=frozenset({k["3"]}))),  # type: ignore
        ]
        for case in bad:
            with self.subTest(case), self.assertRaises(InvalidInputError):
                controller.step(0.1, case)
        self.assertEqual(controller.snapshot(), before)

    def test_ignores_blocks_it_does_not_govern(self) -> None:
        """Check ignores blocks it does not govern."""
        controller = loaded(1)
        other = replace(keys(controller)["3"], line="Red").ref
        step = TrackControllerInputs(
            time_s=1.0, ctc=CtcInputs(suggestions={other: Suggestion(5, 5)})
        )
        out = controller.step(0.1, step)
        self.assertEqual(out.track_model.track_circuits, {})


class Loading(unittest.TestCase):
    """Exercise loading."""
    def test_waysides_of_both_lines_run_side_by_side(self) -> None:
        # The same block numbers on the other line are other blocks.
        """Check waysides of both lines run side by side."""
        green = territory(1)
        controller = loaded(1)
        self.assertEqual(controller.line, "Green")
        red = replace(
            green, line="Red", wayside_id="R1",
            blocks=tuple(replace(b, key=replace(b.key, line="Red"))
                         for b in green.blocks),
            switches=tuple(replace(s, key=replace(s.key, line="Red"))
                           for s in green.switches),
            crossings=tuple(replace(k, line="Red") for k in green.crossings),
        )
        controller.load_territory(red)
        self.assertEqual(controller.line, "Green and Red")
        # Red has no program: it holds, and Green runs on.
        out = controller.step(0.1, TrackControllerInputs(
            time_s=1.0, ctc=CtcInputs(suggestions={
                BlockRef(line, "3"): Suggestion(5, 5)
                for line in ("Green", "Red")
            })))
        sent = {key.line: value for key, value
                in out.track_model.track_circuits.items()
                if key.block_id == "3"}
        self.assertEqual(sent["Green"].speed_mps, 5)
        self.assertEqual((sent["Red"].speed_mps,
                          sent["Red"].authority_blocks), (0, 0))
        self.assertEqual([r.ready for r in out.ctc_reports], [True, False])
        # A report carries its program's fingerprint, "" without one.
        self.assertEqual(
            [r.program for r in out.ctc_reports],
            [hashlib.sha256(
                program_source(1).encode("utf-8")).hexdigest()[:12], ""])

    def test_a_block_belongs_to_one_wayside(self) -> None:
        """Check a block belongs to one wayside."""
        controller = loaded(1, programs=False)
        clash = replace(territory(2), wayside_id="9",
                        blocks=territory(1).blocks[:2], switches=(),
                        crossings=())
        with self.assertRaises(TerritoryError):
            controller.load_territory(clash)

    def test_a_reload_unloads_the_program_and_says_so(self) -> None:
        """Check a reload unloads the program and says so."""
        controller = loaded(1)
        (notice,) = controller.load_territory(territory(1))
        self.assertIn("Wayside 1's PLC program was unloaded", notice)
        self.assertIsNone(controller.snapshot().waysides[0].program)
        self.assertFalse(controller.snapshot().ready)

    def test_a_reload_with_another_database_unloads_it_too(self) -> None:
        """Check a reload with another database unloads it too."""
        controller = loaded(1)
        smaller = replace(territory(1), blocks=territory(1).blocks[10:])
        smaller = parse_territory({
            "line": "Green", "wayside": "1",
            "blocks": [
                {"block_number": int(b.key.block_id), "section": b.key.section,
                 "length_m": b.length_m, "speed_limit_kmh": 45}
                for b in smaller.blocks
            ],
        })
        notices = controller.load_territory(smaller)
        self.assertEqual(len(notices), 1)
        self.assertIsNone(controller.snapshot().waysides[0].program)

    def test_program_must_fit_the_wayside(self) -> None:
        """Check program must fit the wayside."""
        controller = loaded(1, programs=False)
        for source in ("VAR_IN OCC_99\n", "VAR_OUT SW_13\n", "X := (\n"):
            with self.subTest(source), self.assertRaises(PlcError):
                controller.load_program("1", source, "bad.plc")
        with self.assertRaises(PlcError):
            controller.load_program("7", "VAR_IN OCC_1\n", "x.plc")

    def test_a_program_with_a_warning_is_refused_and_changes_nothing(
        self,
    ) -> None:
        """Check a program with a warning is refused and changes
        nothing.
        """
        controller = loaded(1)
        before = controller.snapshot()
        good = program_source(1)
        for source, problem in (
            (good + "AUTH_3 := 0\n", "assigned again"),
            (good + "SPARE := NEVER_SET\n", "NEVER_SET"),
            ("VAR_OUT AUTH_3\nAUTH_3 := 1\n", "CMD is not driven"),
        ):
            with self.subTest(problem), self.assertRaises(PlcError) as error:
                controller.load_program("1", source, "warn.plc")
            self.assertTrue(
                any(problem in each for each in error.exception.diagnostics),
                error.exception.diagnostics)
        self.assertEqual(controller.snapshot(), before)

    def test_the_samples_have_no_problems(self) -> None:
        # Loading refuses a warning, so loading them is the check.
        """Check the samples have no problems."""
        self.assertTrue(loaded(1, 2, 3).snapshot().ready)


class FailSafe(unittest.TestCase):
    """Exercise fail safe."""
    def test_no_program_holds_everything(self) -> None:
        """Check no program holds everything."""
        controller = loaded(1, programs=False)
        out, by_number = circuits(
            controller, suggestions={"3": (10, 4)}, occupied=["3"]
        )
        self.assertEqual(by_number["3"], TrackCircuitCommand(0, 0))
        signals = list(out.track_model.signal_commands.values())
        self.assertEqual(signals, ["red"])
        self.assertTrue(all(out.track_model.crossing_commands.values()))
        wayside = controller.snapshot().waysides[0]
        self.assertEqual(wayside.holding, "no PLC program")

    def test_new_program_holds_until_its_first_scan(self) -> None:
        """Check new program holds until its first scan."""
        controller = loaded(1)
        circuits(controller, suggestions={"3": (10, 4)})
        controller.load_program("1", program_source(1), "again.plc")
        wayside = controller.snapshot().waysides[0]
        self.assertEqual(set(wayside.signal_commands.values()), {"red"})
        self.assertEqual(
            {k.block_id: v for k, v in wayside.track_circuits.items()},
            {"3": TrackCircuitCommand(0, 0)},
        )
        circuits(controller, suggestions={"3": (10, 4)})
        self.assertEqual(controller.snapshot().waysides[0].holding, "")

    def test_channel_disagreement_is_a_latched_channel_fault(self) -> None:
        """Check channel disagreement is a latched channel fault."""
        controller = loaded(1)
        real = Program.scan_b

        def broken(program: Program, image: object) -> dict[str, bool]:
            values = real(program, image)  # type: ignore[arg-type]
            values["AUTH_3"] = not values["AUTH_3"]
            return values

        with mock.patch.object(Program, "scan_b", broken):
            _, by_number = circuits(controller, suggestions={"3": (10, 4)})
        self.assertEqual(by_number["3"], TrackCircuitCommand(0, 0))
        scan = controller.snapshot().waysides[0].scan
        self.assertFalse(scan.channels_agree)
        self.assertIn("AUTH_3", scan.channel_fault)
        # Latched: a healthy scan does not clear it...
        _, by_number = circuits(controller, suggestions={"3": (10, 4)})
        self.assertEqual(by_number["3"], TrackCircuitCommand(0, 0))
        # ...a new program does.
        controller.load_program("1", program_source(1), "fresh.plc")
        _, by_number = circuits(controller, suggestions={"3": (10, 4)})
        self.assertEqual(by_number["3"], TrackCircuitCommand(10, 4))


class VitalBlockOverAProgram(unittest.TestCase):
    """The vital block restricts whatever the program drives."""

    def test_a_closed_block_gets_no_authority(self) -> None:
        """Check a closed block gets no authority."""
        controller = loaded(1, programs=False)
        controller.load_program(
            "1", complete("VAR_OUT AUTH_3\nAUTH_3 := 1\n", territory(1)),
            "x.plc",
        )
        _, by_number = circuits(
            controller, closed=["3"], suggestions={"3": (10, 4)},
        )
        self.assertEqual(by_number["3"], TrackCircuitCommand(0, 0))

    def test_the_speed_limit_caps_the_program(self) -> None:
        """Check the speed limit caps the program."""
        controller = loaded(1, programs=False)
        source = "VAR_IN SPD_3_0..4\nVAR_OUT AUTH_3 CMD_3_0..4\n"
        source += "AUTH_3 := 1\n" + "".join(
            f"CMD_3_{bit} := SPD_3_{bit}\n" for bit in range(5)
        )
        controller.load_program("1", complete(source, territory(1)), "x.plc")
        # 30 m/s on a 12 m/s block goes out as 12.
        _, by_number = circuits(controller, suggestions={"3": (30, 4)})
        self.assertEqual(by_number["3"], TrackCircuitCommand(12, 4))

    def test_no_speed_without_authority(self) -> None:
        """Check no speed without authority."""
        controller = loaded(1, programs=False)
        source = "VAR_IN SPD_3_0..4\nVAR_OUT CMD_3_0..4\n" + "".join(
            f"CMD_3_{bit} := SPD_3_{bit}\n" for bit in range(5)
        )
        controller.load_program("1", complete(source, territory(1)), "x.plc")
        _, by_number = circuits(controller, suggestions={"3": (10, 4)})
        self.assertEqual(by_number["3"], TrackCircuitCommand(0, 0))

    def test_a_switch_stays_under_a_train(self) -> None:
        """Check a switch stays under a train."""
        controller = loaded(1, programs=False)
        controller.load_program(
            "1", complete("VAR_OUT SW_12\nSW_12 := 1\n", territory(1)),
            "x.plc",
        )
        k = keys(controller)
        out, _ = circuits(controller, occupied=["12", "13"])
        self.assertEqual(out.track_model.switch_commands[k["12"]], "normal")

    def test_a_crossing_is_active_for_a_train_whatever_the_program(
        self,
    ) -> None:
        """Check a crossing is active for a train whatever the program.
        """
        controller = loaded(1, programs=False)
        controller.load_program("1", complete("", territory(1)), "x.plc")
        k = keys(controller)
        out, _ = circuits(controller, occupied=["19"])
        self.assertTrue(out.track_model.crossing_commands[k["19"]])

    def test_a_signal_shows_red_unless_exactly_one_aspect_is_lit(
        self,
    ) -> None:
        """Check a signal shows red unless exactly one aspect is lit."""
        controller = loaded(1, programs=False)
        k = keys(controller)
        for lit, expected in (
            ((), "red"),
            (("G", "SG"), "red"),
            (("R", "SG"), "red"),
            (("Y", "G"), "red"),
            (("SG",), "super_green"),
            (("G",), "green"),
            (("Y",), "yellow"),
        ):
            source = "".join(
                f"VAR_OUT SIG_12_{suffix}\nSIG_12_{suffix} := 1\n"
                for suffix in lit)
            controller.load_program(
                "1", complete(source, territory(1)), "sig.plc")
            circuits(controller)
            with self.subTest(lit=lit):
                out, _ = circuits(controller)
                self.assertEqual(
                    out.track_model.signal_commands[k["12"]], expected
                )


class SamplePrograms(unittest.TestCase):
    """The protections the sample programs apply themselves."""

    def test_separation(self) -> None:
        """Check separation."""
        controller = loaded(1)
        _, by_number = circuits(
            controller, occupied=["3", "8", "9"],
            suggestions={"3": (12, 4), "8": (12, 2)},
        )
        self.assertEqual(by_number["3"], TrackCircuitCommand(12, 4))
        self.assertEqual(by_number["8"], TrackCircuitCommand(0, 0))

    def test_speed_clamped_to_the_whole_limit(self) -> None:
        """Check speed clamped to the whole limit."""
        controller = loaded(1)
        # 45 km/h is 12.5 m/s: 12 is the highest whole m/s allowed.
        _, by_number = circuits(controller, suggestions={"3": (30, 4)})
        self.assertEqual(by_number["3"], TrackCircuitCommand(12, 4))

    def test_a_suggestion_over_31_is_clamped_not_refused(self) -> None:
        # Five bits carry at most 31 m/s; 32 read as bits alone would be
        # 0.
        """Check a suggestion over 31 is clamped not refused."""
        controller = loaded(1)
        for speed in (31, 32, 33, 64, 1000):
            _, by_number = circuits(controller, suggestions={"3": (speed, 4)})
            self.assertEqual(by_number["3"], TrackCircuitCommand(12, 4))

    def test_every_speed_capped_on_every_block(self) -> None:
        """Check every speed capped on every block."""
        controller = loaded(1, 2, 3)
        limits = {
            block.key.block_id: speed_limit_whole_mps(block.speed_limit_mps)
            for wayside in controller.snapshot().waysides
            for block in wayside.territory.blocks
        }
        for speed in range(32):
            _, by_number = circuits(
                controller,
                suggestions={n: (speed, 3) for n in limits},
            )
            for number, limit in limits.items():
                self.assertEqual(
                    by_number[number],
                    TrackCircuitCommand(min(speed, limit), 3),
                    f"block {number}, {speed} m/s",
                )

    def test_held_authority_sends_no_speed(self) -> None:
        """Check held authority sends no speed."""
        controller = loaded(1)
        _, by_number = circuits(
            controller, occupied=["4"], suggestions={"3": (10, 4)}
        )
        self.assertEqual(by_number["3"], TrackCircuitCommand(0, 0))

    def test_closed_block_sends_zero(self) -> None:
        """Check closed block sends zero."""
        controller = loaded(1, 2, 3)
        for block in ("3", "13", "29", "77"):
            with self.subTest(block=block):
                _, by_number = circuits(
                    controller, closed=[block],
                    suggestions={block: (5, 4)},
                )
                self.assertEqual(by_number[block],
                                 TrackCircuitCommand(0, 0))

    def test_switch_moves_by_program_then_locks_under_a_train(self) -> None:
        """Check switch moves by program then locks under a train."""
        controller = loaded(1)
        k = keys(controller)
        out, _ = circuits(controller, occupied=["1"])
        self.assertEqual(out.track_model.switch_commands[k["12"]], "reverse")
        # A train on the switch's own block holds it where it reports.
        out, _ = circuits(controller, occupied=["12"])
        self.assertEqual(out.track_model.switch_commands[k["12"]], "reverse")
        # Clear, the program returns it to normal.
        out, _ = circuits(controller)
        self.assertEqual(out.track_model.switch_commands[k["12"]], "normal")

    def test_disagreeing_switch_reddens_its_signal_and_route(self) -> None:
        """Check disagreeing switch reddens its signal and route."""
        controller = loaded(1)
        k = keys(controller)
        out, by_number = circuits(
            controller, reported={"12": "reverse"},
            suggestions={"13": (10, 3), "1": (10, 3), "5": (10, 3)},
        )
        self.assertEqual(out.track_model.signal_commands[k["12"]], "red")
        self.assertEqual(by_number["13"], TrackCircuitCommand(0, 0))
        self.assertEqual(by_number["1"], TrackCircuitCommand(0, 0))
        self.assertEqual(by_number["5"], TrackCircuitCommand(10, 3))
        state = controller.snapshot().waysides[0].switches[0]
        self.assertFalse(state.agreeing)

    def test_crossing_active_for_a_train_at_or_beside_it(self) -> None:
        """Check crossing active for a train at or beside it."""
        controller = loaded(1)
        k = keys(controller)
        for occupied, expected in (
            (["18"], True), (["19"], True), (["20"], True),
            (["17"], False), ([], False),
        ):
            with self.subTest(occupied=occupied):
                out, _ = circuits(controller, occupied=occupied)
                self.assertEqual(
                    out.track_model.crossing_commands[k["19"]], expected
                )


class Maintenance(unittest.TestCase):
    """Exercise maintenance."""
    def test_the_program_obeys_ctc_switch_commands(self) -> None:
        """Check the program obeys CTC switch commands."""
        controller = loaded(1)
        k = keys(controller)
        # On its own the program would reverse the switch for a train on
        # block 1; the sample program obeys the CTC Office instead.
        out, _ = circuits(controller, occupied=["1"],
                          switch_commands={"12": "normal"})
        self.assertEqual(out.track_model.switch_commands[k["12"]], "normal")
        out, _ = circuits(controller, switch_commands={"12": "reverse"})
        self.assertEqual(out.track_model.switch_commands[k["12"]], "reverse")
        wayside = controller.snapshot().waysides[0]
        self.assertEqual(wayside.switch_requests, {k["12"]: "reverse"})

    def test_ctc_commands_win_over_the_program(self) -> None:
        """Check CTC commands win over the program."""
        controller = loaded(1, programs=False)
        # A program that ignores the CTC Office is overridden.
        controller.load_program(
            "1", complete("", territory(1)), "x.plc"
        )
        k = keys(controller)
        out, _ = circuits(controller, switch_commands={"12": "reverse"})
        self.assertEqual(out.track_model.switch_commands[k["12"]], "reverse")

    def test_ctc_command_still_locked_under_a_train(self) -> None:
        """Check CTC command still locked under a train."""
        controller = loaded(1)
        k = keys(controller)
        out, _ = circuits(controller, occupied=["13"],
                          switch_commands={"12": "reverse"})
        self.assertEqual(out.track_model.switch_commands[k["12"]], "normal")

    def test_program_resumes_when_commands_end(self) -> None:
        """Check program resumes when commands end."""
        controller = loaded(1)
        k = keys(controller)
        circuits(controller, switch_commands={"12": "reverse"})
        out, _ = circuits(controller)
        self.assertEqual(out.track_model.switch_commands[k["12"]], "normal")


class HandSetSwitches(unittest.TestCase):
    """A person at the wayside holds a switch, in maintenance only."""

    def setUp(self) -> None:
        self.controller = loaded(1, 2)
        self.k = keys(self.controller)
        # Maintenance is the CTC Office commanding any switch of the
        # line.
        self.elsewhere = {"28": "normal"}

    def commanded(self, **kwargs: object) -> str:
        """Return the command on the specified track circuit."""
        out, _ = circuits(self.controller, **kwargs)
        return out.track_model.switch_commands[self.k["12"]]

    def test_refused_outside_maintenance(self) -> None:
        """Check refused outside maintenance."""
        self.commanded()
        with self.assertRaises(InvalidInputError):
            self.controller.set_switch("1", "12", "reverse")
        self.assertEqual(self.commanded(), "normal")

    def test_refused_for_an_unknown_switch_or_position(self) -> None:
        """Check refused for an unknown switch or position."""
        self.commanded(switch_commands=self.elsewhere)
        for wayside, switch, position in (
            ("9", "12", "normal"), ("1", "28", "normal"),
            ("1", "12", "sideways"),
        ):
            with self.subTest((wayside, switch, position)):
                with self.assertRaises(InvalidInputError):
                    self.controller.set_switch(
                        wayside, switch, position)  # type: ignore

    def test_held_until_released(self) -> None:
        """Check held until released."""
        self.commanded(switch_commands=self.elsewhere)
        self.controller.set_switch("1", "12", "reverse")
        for _ in range(3):
            self.assertEqual(
                self.commanded(switch_commands=self.elsewhere), "reverse")
        self.controller.set_switch("1", "12", None)
        self.assertEqual(
            self.commanded(switch_commands=self.elsewhere), "normal")

    def test_released_when_maintenance_ends(self) -> None:
        """Check released when maintenance ends."""
        self.commanded(switch_commands=self.elsewhere)
        self.controller.set_switch("1", "12", "reverse")
        self.assertEqual(
            self.commanded(switch_commands=self.elsewhere), "reverse")
        self.assertEqual(self.commanded(), "normal")
        self.assertEqual(
            self.commanded(switch_commands=self.elsewhere), "normal")

    def test_the_ctc_command_wins_and_a_train_locks_it(self) -> None:
        """Check the CTC command wins and a train locks it."""
        self.commanded(switch_commands=self.elsewhere)
        self.controller.set_switch("1", "12", "reverse")
        self.assertEqual(
            self.commanded(switch_commands={"12": "normal"}), "normal")
        self.assertEqual(self.commanded(
            switch_commands=self.elsewhere, occupied=["13"]), "normal")


class RouteRequests(unittest.TestCase):
    """Exercise route requests."""
    FOLLOW = ("VAR_IN REQSW_12 REQREV_12\nVAR_OUT SW_12\n"
              "SW_12 := REQSW_12 AND REQREV_12\n")

    def test_every_switch_gets_request_inputs(self) -> None:
        """Check every switch gets request inputs."""
        names = input_names(territory(1))
        self.assertIn("REQSW_12", names)
        self.assertIn("REQREV_12", names)

    def test_a_program_reads_the_request(self) -> None:
        """Check a program reads the request."""
        controller = loaded(1, programs=False)
        controller.load_program(
            "1", complete(self.FOLLOW, territory(1)), "follow.plc")
        k = keys(controller)
        for requests, expected in (({"12": "reverse"}, "reverse"),
                                   ({"12": "normal"}, "normal"),
                                   ({}, "normal")):
            with self.subTest(requests=requests):
                out, _ = circuits(controller, route_requests=requests)
                self.assertEqual(
                    out.track_model.switch_commands[k["12"]], expected)

    def test_a_request_for_another_line_is_ignored(self) -> None:
        """Check a request for another line is ignored."""
        controller = loaded(1, programs=False)
        controller.load_program(
            "1", complete(self.FOLLOW, territory(1)), "follow.plc")
        k = keys(controller)
        sent = inputs(controller)
        sent = replace(sent, ctc=replace(
            sent.ctc, route_requests={BlockRef("Red", "27"): "reverse"}))
        out = controller.step(0.1, sent)
        self.assertEqual(out.track_model.switch_commands[k["12"]], "normal")

    def test_closures_are_named_by_line_and_block(self) -> None:
        """Check closures are named by line and block."""
        controller = loaded(1)
        k = keys(controller)
        _, by_number = circuits(controller, closed=["3"],
                                suggestions={"3": (10, 4)})
        self.assertEqual(by_number["3"], TrackCircuitCommand(0, 0))
        self.assertEqual(k["3"].ref.label, "Green:3")
        wayside = controller.snapshot().waysides[0]
        self.assertEqual(wayside.closed_blocks, frozenset({k["3"]}))


class Report(unittest.TestCase):
    """Exercise report."""
    def test_one_report_per_wayside_keyed_by_block(self) -> None:
        """Check one report per wayside keyed by block."""
        controller = loaded(1, 2, 3)
        k = keys(controller)
        out, _ = circuits(controller, time_s=3600.0, occupied=["4", "22"],
                          lit={"12": "yellow"})
        self.assertEqual([r.wayside_id for r in out.ctc_reports],
                         ["1", "2", "3"])
        first = out.ctc_reports[0]
        self.assertEqual(first.sent_at_s, 3600.0)
        self.assertEqual(first.line, "Green")
        self.assertTrue(first.ready)
        self.assertEqual(first.reason, "")
        self.assertEqual(len(first.blocks), 20)
        self.assertTrue(first.blocks[k["4"]].occupied)
        self.assertEqual(first.blocks[k["12"]].switch_position, "normal")
        self.assertIsNone(first.blocks[k["13"]].switch_position)
        self.assertIsNone(first.blocks[k["19"]].crossing_active)
        # The aspect the Track Model reports lit, only where a signal
        # is.
        self.assertEqual(first.blocks[k["12"]].signal_aspect, "yellow")
        self.assertIsNone(first.blocks[k["13"]].signal_aspect)
        self.assertIsNone(
            out.ctc_reports[1].blocks[k["28"]].signal_aspect
        )
        self.assertTrue(out.ctc_reports[1].blocks[k["22"]].occupied)

    def test_reset_forgets_scans_and_drops_programs(self) -> None:
        """Check reset forgets scans and drops programs."""
        controller = loaded(1)
        circuits(controller, occupied=["1"])
        controller.reset()
        snapshot = controller.snapshot()
        self.assertEqual(snapshot.ticks, 0)
        wayside = snapshot.waysides[0]
        self.assertIsNone(wayside.report)
        self.assertIsNone(wayside.program)
        self.assertEqual(wayside.switches[0].commanded, "normal")


class Ready(unittest.TestCase):
    """Exercise ready."""
    def test_nothing_loaded_is_not_ready(self) -> None:
        """Check nothing loaded is not ready."""
        controller = HwTrackController()
        snapshot = controller.snapshot()
        self.assertFalse(snapshot.ready)
        self.assertEqual(snapshot.not_ready,
                         ("No wayside database is loaded.",))
        out = controller.step(0.1, TrackControllerInputs(time_s=1.0))
        self.assertEqual(out.ctc_reports, ())
        self.assertFalse(out.ready)

    def test_a_wayside_without_a_program_is_not_ready(self) -> None:
        """Check a wayside without a program is not ready."""
        controller = loaded(1, programs=False)
        out, _ = circuits(controller)
        (report,) = out.ctc_reports
        self.assertFalse(report.ready)
        self.assertEqual(report.reason, "no PLC program")
        self.assertEqual(controller.snapshot().not_ready,
                         ("Wayside 1: no PLC program",))

    def test_the_line_stalls_until_every_wayside_is_ready(self) -> None:
        """Check the line stalls until every wayside is ready."""
        controller = loaded(1)
        controller.load_territory(territory(2))
        k = keys(controller)
        out, by_number = circuits(
            controller, occupied=["1", "19"], suggestions={"3": (10, 4)}
        )
        first, second = out.ctc_reports
        # Wayside 1 is started up, and says so, but holds fail-safe.
        self.assertTrue(first.ready)
        self.assertFalse(second.ready)
        self.assertFalse(out.ready)
        self.assertEqual(out.not_ready(), (second,))
        self.assertEqual(by_number["3"], TrackCircuitCommand(0, 0))
        self.assertEqual(out.track_model.switch_commands[k["12"]], "normal")
        self.assertTrue(out.track_model.crossing_commands[k["19"]])
        held = controller.snapshot().waysides[0].holding
        self.assertIn("Wayside 2 is not ready", held)
        # A program on wayside 2 starts the whole line.
        controller.load_program("2", program_source(2), "w2.plc")
        out, by_number = circuits(
            controller, occupied=["1"], suggestions={"3": (10, 4)}
        )
        self.assertTrue(all(r.ready for r in out.ctc_reports))
        self.assertTrue(out.ready)
        self.assertTrue(controller.snapshot().ready)
        self.assertEqual(by_number["3"], TrackCircuitCommand(10, 4))
        self.assertEqual(out.track_model.switch_commands[k["12"]], "reverse")

    def test_a_channel_fault_is_not_ready(self) -> None:
        """Check a channel fault is not ready."""
        controller = loaded(1)
        real = Program.scan_b

        def broken(program: Program, image: object) -> dict[str, bool]:
            values = real(program, image)  # type: ignore[arg-type]
            values["AUTH_3"] = not values["AUTH_3"]
            return values

        with mock.patch.object(Program, "scan_b", broken):
            out, _ = circuits(controller)
        self.assertFalse(out.ctc_reports[0].ready)
        self.assertIn("AUTH_3", out.ctc_reports[0].reason)

    def test_ready_survives_a_new_program_but_not_a_reset(self) -> None:
        """Check ready survives a new program but not a reset."""
        controller = loaded(1)
        controller.load_program("1", program_source(1), "again.plc")
        self.assertTrue(controller.snapshot().ready)
        controller.reset()
        self.assertFalse(controller.snapshot().ready)

    def test_a_database_the_program_no_longer_fits_loses_ready(self) -> None:
        """Check a database the program no longer fits loses ready."""
        controller = loaded(1)
        smaller = parse_territory({
            "line": "Green", "wayside": "1",
            "blocks": [
                {"block_number": int(b.key.block_id), "section": b.key.section,
                 "length_m": b.length_m, "speed_limit_kmh": 45}
                for b in territory(1).blocks[10:]
            ],
        })
        controller.load_territory(smaller)
        self.assertFalse(controller.snapshot().ready)


if __name__ == "__main__":
    unittest.main()
