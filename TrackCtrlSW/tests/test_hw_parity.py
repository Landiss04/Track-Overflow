"""The software and hardware Track Controllers behave the same.

Run from ``TrackCtrlSW``::

    python -m unittest discover -s tests -v

Both variants are stepped side by side on the same cut of each line,
with the same programs, and their whole outputs and readiness compared.
The
inputs are random and unrealistic on purpose: the vital code has to hold
for any.
"""

from __future__ import annotations

import json
import random
import sys
import unittest
from pathlib import Path
from typing import Any, Callable
from unittest import mock

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "TrackCtrlSW"))
sys.path.insert(0, str(_ROOT / "TrackCtrlHw"))

from track_ctrl import interface as sw_io  # noqa: E402
from track_ctrl import plc as sw_plc  # noqa: E402
from track_ctrl.controller import default_program_source  # noqa: E402
from track_ctrl.errors import (  # noqa: E402
    InvalidInputError as SwInputError,
    InvalidProgramError,
)
from track_ctrl.layout import build_default_system  # noqa: E402
from track_ctrl.module import SwTrackController  # noqa: E402
from track_ctrl_hw import interface as hw_io  # noqa: E402
from track_ctrl_hw import plc as hw_plc  # noqa: E402
from track_ctrl_hw import wayside as hw_wayside  # noqa: E402
from track_ctrl_hw.controller import HwTrackController  # noqa: E402
from track_ctrl_hw.errors import (  # noqa: E402
    InvalidInputError as HwInputError,
    PlcError,
)
from track_ctrl_hw.territory import load_territory_file  # noqa: E402

LINES = {line.key: line for line in build_default_system()}
TERRITORIES = {
    key: tuple(
        load_territory_file(
            _ROOT / "TrackCtrlHw" / "data" / "waysides"
            / f"{key.lower()}_wayside_{number}_integration_test.json")
        for number in (1, 2, 3)
    )
    for key in LINES
}
SPEED_BITS = range(5)


def random_bits(rng: random.Random, config: Any) -> str:
    """A program that drives every output from random inputs."""
    names = sorted(f"{kind}_{n}" for n in config.block_ids
                   for kind in ("OCC", "CLOSED"))
    speeds = [f"SPD_{n}_{b}" for n in config.block_ids for b in SPEED_BITS]
    outputs = [f"AUTH_{n}" for n in config.block_ids]
    outputs += [f"CMD_{n}_{b}" for n in config.block_ids for b in SPEED_BITS]
    for s in config.switches:
        outputs += [f"SW_{s}", *config.aspect_outputs(s)]
    outputs += [f"XING_{c}" for c in config.crossings]
    lines = ["VAR_IN " + " ".join(names + speeds),
             "VAR_OUT " + " ".join(outputs)]
    for name in outputs:
        # Mostly 1 for what lets a train go, so that some do.
        if name.startswith("AUTH_"):
            lines.append(f"{name} := NOT {rng.choice(names)}")
        elif name.startswith("CMD_"):
            lines.append(f"{name} := {rng.choice(speeds)} OR "
                         f"{rng.choice(names)}")
        else:
            lines.append(f"{name} := {rng.choice(speeds)} XOR "
                         f"{rng.choice(names)}")
    return "\n".join(lines) + "\n"


def permissive(config: Any) -> str:
    """A program that asks for everything, so only the vital code acts.
    """
    lines = [
        "VAR_OUT " + " ".join(f"AUTH_{n}" for n in config.block_ids),
        *(f"AUTH_{n} := 1" for n in config.block_ids),
    ]
    for n in config.block_ids:
        lines += [
            "VAR_IN " + " ".join(f"SPD_{n}_{b}" for b in SPEED_BITS),
            "VAR_OUT " + " ".join(f"CMD_{n}_{b}" for b in SPEED_BITS),
            *(f"CMD_{n}_{b} := SPD_{n}_{b}" for b in SPEED_BITS),
        ]
    for s in config.switches:
        red, yellow, green, super_green = config.aspect_outputs(s)
        lines += [
            f"VAR_IN REQSW_{s} REQREV_{s}",
            f"VAR_OUT SW_{s} {red} {yellow} {green} {super_green}",
            f"SW_{s} := REQSW_{s} AND REQREV_{s}",
            f"{red} := 0", f"{yellow} := 0", f"{green} := 0",
            f"{super_green} := 1",
        ]
    for c in config.crossings:
        lines += [f"VAR_OUT XING_{c}", f"XING_{c} := 0"]
    return "\n".join(lines) + "\n"


class Pair:
    """Both variants on one line, with the same programs: the starters,
    or
    what ``write`` makes of each wayside's configuration."""

    def __init__(
        self, line: str, write: Callable[[Any], str] | None = None
    ) -> None:
        self.line = line
        self.layout = LINES[line]
        self.sections = {
            b.block_id: b.section for b in self.layout.blocks}
        self.sw, self.hw = SwTrackController(), HwTrackController()
        self.sw.load_track(self.layout)
        for config, territory in zip(
            self.layout.controllers, TERRITORIES[line]
        ):
            controller = self.sw.controller(config.controller_id)
            source = (default_program_source(controller) if write is None
                      else write(config))
            self.hw.load_territory(territory)
            self.load(config.controller_id, territory.wayside_id, source)

    def load(self, sw_id: str, hw_id: str, source: str) -> None:
        """Load the input data or controller configuration for the
        fixture.
        """
        self.sw.load_program(sw_id, source, "same.plc")
        self.hw.load_program(hw_id, source, "same.plc")

    def wayside(self, number: int) -> tuple[str, str]:
        """A wayside's ID on the software and on the hardware variant.
        """
        return (self.layout.controllers[number].controller_id,
                TERRITORIES[self.line][number].wayside_id)

    def step(
        self, occupied: set[str], closed: set[str],
        suggestions: dict[str, tuple[int, int]],
        commands: dict[str, Any], requests: dict[str, Any],
        positions: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Advance the fixture by one step."""
        line = self.line
        ours = self.sw.step(0.1, sw_io.TrackControllerInputs(
            time_s=1.0,
            ctc=sw_io.CtcInputs(
                closed_blocks=frozenset(
                    sw_io.BlockKey(line, b) for b in closed),
                switch_commands={
                    sw_io.BlockKey(line, b): p for b, p in commands.items()},
                route_requests={
                    sw_io.BlockKey(line, b): p for b, p in requests.items()},
                suggestions={sw_io.BlockKey(line, b): sw_io.Suggestion(*v)
                             for b, v in suggestions.items()},
            ),
            track_model=sw_io.TrackModelInputs(
                occupied_blocks=frozenset(
                    sw_io.BlockKey(line, b) for b in occupied),
                switch_positions={
                    sw_io.BlockKey(line, b): p for b, p in positions.items()},
            ),
        ))

        def key(b: str) -> hw_io.BlockKey:
            return hw_io.BlockKey(line, self.sections[b], b)

        theirs = self.hw.step(0.1, hw_io.TrackControllerInputs(
            time_s=1.0,
            ctc=hw_io.CtcInputs(
                closed_blocks=frozenset(
                    hw_io.BlockRef(line, b) for b in closed),
                switch_commands={
                    hw_io.BlockRef(line, b): p for b, p in commands.items()},
                route_requests={
                    hw_io.BlockRef(line, b): p for b, p in requests.items()},
                suggestions={hw_io.BlockRef(line, b): hw_io.Suggestion(*v)
                             for b, v in suggestions.items()},
            ),
            track_model=hw_io.TrackModelInputs(
                occupied_blocks=frozenset(key(b) for b in occupied),
                switch_positions={key(b): p for b, p in positions.items()},
            ),
        ))
        return self._flat(ours), self._flat(theirs)

    @staticmethod
    def _flat(out: Any) -> dict[str, Any]:
        model = out.track_model
        return {
            "circuits": {
                k.block_id: (v.speed_mps, v.authority_blocks)
                for k, v in model.track_circuits.items()},
            "switches": {
                k.block_id: v for k, v in model.switch_commands.items()},
            "signals": {
                k.block_id: v for k, v in model.signal_commands.items()},
            "crossings": {
                k.block_id: v for k, v in model.crossing_commands.items()},
            "reports": [
                (r.ready, r.reason, sorted(
                    (k.block_id, b.occupied, b.switch_position)
                    for k, b in r.blocks.items()))
                for r in out.ctc_reports],
        }

    def random_case(self, rng: random.Random) -> tuple[Any, ...]:
        """Generate randomized inputs for one test case."""
        blocks = [b.block_id for b in self.layout.blocks]
        switches = list(self.layout.switches)
        either = ("normal", "reverse")
        occupied = set(rng.sample(blocks, rng.randint(0, 14)))
        closed = set(rng.sample(blocks, rng.choice((0, 0, 1, 4))))
        # Speeds over 31 m/s too, which both clamp, and stops.
        return (
            occupied, closed,
            {b: (rng.choice((0, rng.randint(1, 40))), rng.randint(0, 6))
             for b in rng.sample(blocks, len(blocks) // 2)},
            {s: rng.choice(either) for s in switches if rng.random() < 0.2},
            {s: rng.choice(either) for s in switches if rng.random() < 0.5},
            {s: rng.choice(either) for s in switches if rng.random() < 0.95},
        )


class OneCut(unittest.TestCase):
    """A wayside of either variant governs the same blocks and devices.
    """

    def test_the_databases_are_the_software_cut(self) -> None:
        """Check the databases are the software cut."""
        for line, layout in LINES.items():
            for config, territory in zip(
                layout.controllers, TERRITORIES[line], strict=True
            ):
                with self.subTest(wayside=config.controller_id):
                    self.assertEqual(
                        sorted(config.block_ids),
                        sorted(b.key.block_id for b in territory.blocks))
                    self.assertEqual(dict(config.switches), {
                        s.switch_id: (s.point, s.normal_end, s.reverse_end)
                        for s in territory.switches})
                    self.assertEqual(
                        sorted(config.crossings),
                        sorted(c.block_id for c in territory.crossings))

    def test_the_green_databases_are_exact_cuts_of_the_layout(self) -> None:
        """Check the green databases are exact cuts of the layout."""
        rows = {
            row["block_number"]: row for row in json.loads(
                (_ROOT / "TrackModel" / "green_line.json").read_text(
                    encoding="utf-8"))["blocks"]}
        found = []
        for number in (1, 2, 3):
            data = json.loads((
                _ROOT / "TrackCtrlHw" / "data" / "waysides"
                / f"green_wayside_{number}_integration_test.json"
            ).read_text(encoding="utf-8"))
            for row in data["blocks"]:
                self.assertEqual(row, rows[row["block_number"]])
                found.append(row["block_number"])
        self.assertEqual(sorted(found), sorted(rows))

    def test_switches_and_their_legs_share_a_wayside(self) -> None:
        """Check switches and their legs share a wayside."""
        split = {
            (line, switch, leg)
            for line, layout in LINES.items()
            for config in layout.controllers
            for switch, legs in config.switches.items()
            for leg in legs
            if leg != "yard" and not config.owns(leg)
        }
        # Red 76 stays with 73..75, as the hardware variant has it.
        self.assertEqual(split, {("Red", "27", "76")})


class OneInputList(unittest.TestCase):
    """Exercise one input list."""
    def test_a_program_may_read_the_same_names_on_either_variant(self) -> None:
        """Check a program may read the same names on either variant."""
        module = SwTrackController()
        for layout in LINES.values():
            module.load_track(layout)
        for line, layout in LINES.items():
            for config, territory in zip(
                layout.controllers, TERRITORIES[line]
            ):
                with self.subTest(wayside=config.controller_id):
                    controller = module.controller(config.controller_id)
                    self.assertEqual(
                        set(controller.input_names()),
                        set(hw_wayside.input_names(territory)))
                    self.assertEqual(
                        set(controller.output_names()),
                        set(hw_wayside.output_names(territory)))


class SameBehaviour(unittest.TestCase):
    """Exercise same behaviour."""
    def compare(self, pair: Pair, seed: int, cases: int) -> list[Any]:
        """Compare the outputs from the two controller variants."""
        rng = random.Random(seed)
        found = []
        for number in range(cases):
            case = pair.random_case(rng)
            ours, theirs = pair.step(*case)
            self.assertEqual(
                ours, theirs, f"{pair.line} case {number}: {case}")
            found.append((case, ours))
        return found

    def test_the_vital_code_does_the_same_to_a_program_that_asks_for_all(
        self,
    ) -> None:
        """Check the vital code does the same to a program that asks for
        all.
        """
        for line in LINES:
            self.compare(Pair(line, permissive), 20261204, 400)

    def test_the_starter_programs_do_the_same_on_both(self) -> None:
        """Check the starter programs do the same on both."""
        for line in LINES:
            found = self.compare(Pair(line), 4, 600)
            # The comparison is of something: yellow signals, held
            # trains
            # and moving ones all occur.
            self.assertTrue(any(
                "yellow" in out["signals"].values() for _, out in found))
            self.assertTrue(any(
                speed for _, out in found
                for speed, _ in out["circuits"].values()))

    def test_random_programs_do_the_same_on_both(self) -> None:
        """Check random programs do the same on both."""
        for line in LINES:
            for seed in range(4):
                rng = random.Random(seed)
                self.compare(
                    Pair(line, lambda config: random_bits(rng, config)),
                    seed, 100)

    def test_a_yellow_signal_halves_the_speed_on_both(self) -> None:
        """Check a yellow signal halves the speed on both."""
        pair = Pair("Green", lambda config: permissive(config).replace(
            "SIG_12_Y := 0", "SIG_12_Y := 1").replace(
            "SIG_12_SG := 1", "SIG_12_SG := 0"))
        at_rest = {s: "normal" for s in pair.layout.switches}
        for speed in range(40):
            ours, theirs = pair.step(
                set(), set(), {"12": (speed, 3)}, {}, {}, at_rest)
            self.assertEqual(ours, theirs)
            self.assertEqual(ours["signals"]["12"], "yellow")
            self.assertEqual(ours["circuits"]["12"], (min(speed, 12) // 2, 3))

    def test_a_train_commanded_speed_0_frees_the_switch_on_both(self) -> None:
        # Switch 12 is listed on 12, with its points in 13.
        """Check a train commanded speed 0 frees the switch on both."""
        pair = Pair("Green", permissive)
        at_rest = {s: "normal" for s in pair.layout.switches}
        for occupied, closed, speed, expected in (
            ({"12"}, set(), 8, "normal"),
            ({"12"}, set(), 0, "reverse"),
            ({"12"}, {"12"}, 8, "reverse"),
            ({"13"}, {"13"}, 0, "normal"),
        ):
            with self.subTest(occupied=occupied, closed=closed, speed=speed):
                ours, theirs = pair.step(
                    occupied, closed, {"12": (speed, 3), "13": (speed, 3)},
                    {}, {"12": "reverse"}, at_rest)
                self.assertEqual(ours, theirs)
                self.assertEqual(ours["switches"]["12"], expected)


class SameHolds(unittest.TestCase):
    """What stops a line, and what it then sends, is the same."""

    def check_held(self, pair: Pair) -> None:
        """Check the expected held outputs."""
        rng = random.Random(9)
        for _ in range(30):
            case = pair.random_case(rng)
            ours, theirs = pair.step(*case)
            self.assertEqual(ours, theirs, case)
            self.assertEqual(set(ours["signals"].values()), {"red"})
            self.assertTrue(all(ours["crossings"].values()))
            self.assertEqual(ours["circuits"], {b: (0, 0) for b in case[2]})
            for switch, position in case[5].items():
                self.assertEqual(ours["switches"][switch], position)

    def test_one_wayside_without_a_program_stops_the_whole_line(self) -> None:
        """Check one wayside without a program stops the whole line."""
        for line in LINES:
            pair = Pair(line, permissive)
            pair.sw.reset()
            pair.hw.reset()
            for number in (0, 1, 2):
                # Nothing runs until the last program is loaded: a reset
                # dropped them all.
                self.check_held(pair)
                pair.load(*pair.wayside(number),
                          permissive(pair.layout.controllers[number]))
            at_rest = {s: "normal" for s in pair.layout.switches}
            ours, theirs = pair.step(
                set(), set(), {"5": (5, 2)}, {}, {}, at_rest)
            self.assertEqual(ours, theirs)
            self.assertEqual(ours["circuits"], {"5": (5, 2)})

    def test_a_channel_fault_is_latched_and_stops_the_whole_line(self) -> None:
        """Check a channel fault is latched and stops the whole line."""
        pair = Pair("Green", permissive)
        at_rest = {s: "normal" for s in pair.layout.switches}
        case: tuple[Any, ...] = (set(), set(), {"5": (5, 2), "60": (5, 2)},
                                 {}, {}, at_rest)

        def broken(real: Any) -> Any:
            def scan_b(program: Any, image: Any) -> dict[str, bool]:
                values = dict(real(program, image))
                if "AUTH_5" in values:
                    values["AUTH_5"] = not values["AUTH_5"]
                return values
            return scan_b

        with mock.patch.object(
            sw_plc.Program, "scan_b", broken(sw_plc.Program.scan_b)
        ), mock.patch.object(
            hw_plc.Program, "scan_b", broken(hw_plc.Program.scan_b)
        ):
            ours, theirs = pair.step(*case)
        self.assertEqual(ours, theirs)
        self.assertEqual([r[0] for r in ours["reports"]], [False, True, True])
        self.assertIn("disagree on AUTH_5", ours["reports"][0][1])
        self.check_held(pair)
        pair.load(*pair.wayside(0), permissive(pair.layout.controllers[0]))
        ours, theirs = pair.step(*case)
        self.assertEqual(ours, theirs)
        self.assertEqual(ours["circuits"], {"5": (5, 2), "60": (5, 2)})


class SameHandSetSwitches(unittest.TestCase):
    """Exercise same hand set switches."""
    def test_hand_set_then_overruled_locked_and_released(self) -> None:
        """Check hand set then overruled locked and released."""
        pair = Pair("Green", permissive)
        sw_id, hw_id = pair.wayside(0)
        at_rest = {s: "normal" for s in pair.layout.switches}
        # Any other switch commanded is what maintenance looks like.
        other = next(s for s in pair.layout.switches if s != "12")
        maintenance = {other: "normal"}

        def at(commands: dict[str, str], occupied: set[str]) -> str:
            ours, theirs = pair.step(
                occupied, set(), {}, commands, {}, at_rest)
            self.assertEqual(ours, theirs)
            return ours["switches"]["12"]

        with self.assertRaises(HwInputError):
            pair.hw.set_switch(hw_id, "12", "reverse")
        with self.assertRaises(SwInputError):
            pair.sw.set_switch(sw_id, "12", "reverse")
        self.assertEqual(at(maintenance, set()), "normal")
        pair.sw.set_switch(sw_id, "12", "reverse")
        pair.hw.set_switch(hw_id, "12", "reverse")
        self.assertEqual(at(maintenance, set()), "reverse")
        self.assertEqual(at(maintenance, {"13"}), "normal")
        self.assertEqual(at({"12": "normal"}, set()), "normal")
        self.assertEqual(at(maintenance, set()), "reverse")
        self.assertEqual(at({}, set()), "normal")
        self.assertEqual(at(maintenance, set()), "normal")


class SameCommitGate(unittest.TestCase):
    """Exercise same commit gate."""
    def test_a_program_is_refused_by_both_or_by_neither(self) -> None:
        """Check a program is refused by both or by neither."""
        pair = Pair("Green", permissive)
        sw_id, hw_id = pair.wayside(0)
        good = permissive(pair.layout.controllers[0])
        lines = good.splitlines()
        rng = random.Random(1)
        cases = [(good, True), (good + "SPARE := 1\n", True)]
        for extra in ("AUTH_5 := 0", "VAR_IN OCC_5 OCC_5", "X := GHOST",
                      "VAR_OUT SPARE", "VAR_IN HAND_12", "VAR_IN OCC_99",
                      "X := (", "VAR_IN OCC_5\nOCC_5 := 1"):
            cases.append((good + extra + "\n", False))
        for _ in range(25):
            # Any line lost leaves something undriven or undeclared.
            at = rng.randrange(len(lines))
            cases.append(("\n".join(lines[:at] + lines[at + 1:]), None))
        for source, expected in cases:
            taken = []
            for load, wayside, error in (
                (pair.sw.load_program, sw_id, InvalidProgramError),
                (pair.hw.load_program, hw_id, PlcError),
            ):
                try:
                    load(wayside, source, "case.plc")
                    taken.append(True)
                except error:
                    taken.append(False)
            self.assertEqual(taken[0], taken[1], source[-200:])
            if expected is not None:
                self.assertEqual(taken[0], expected, source[-60:])

    def test_the_hardware_red_programs_run_on_the_software_variant(
        self,
    ) -> None:
        """Check the hardware red programs run on the software variant.
        """
        pair = Pair("Red", permissive)
        for number in (0, 1, 2):
            path = (_ROOT / "TrackCtrlHw" / "data" / "plc"
                    / f"red_wayside_{number + 1}_integration_test.plc")
            pair.load(*pair.wayside(number),
                      path.read_text(encoding="utf-8"))
        rng = random.Random(2)
        for _ in range(300):
            case = pair.random_case(rng)
            ours, theirs = pair.step(*case)
            self.assertEqual(ours, theirs, case)


if __name__ == "__main__":
    unittest.main()
