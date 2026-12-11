"""The wayside assignment, the mask and the check of the two
controllers.
"""

from __future__ import annotations

import copy
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from common.harness.edges import SystemEdges
from common.harness.hw_wayside_edges import sw_outputs
from common.harness.modules import TRACK_CONTROLLER_HW, TRACK_CONTROLLER_SW
from common.harness.wayside_mask import (
    AGREED_TICKS,
    DEFAULT_ASSIGNMENT,
    WAYSIDES,
    SyncCheck,
    assignment_text,
    combine,
    driven_by,
    load_assignment,
)
from utils.starter_programs import starter_program

_ROOT = Path(__file__).resolve().parents[3]
for _folder in ("TrackCtrlSW", "TrackCtrlHw"):
    if str(_ROOT / _folder) not in sys.path:
        sys.path.insert(0, str(_ROOT / _folder))

from track_ctrl import wire as sw_wire  # noqa: E402
from track_ctrl.layout import build_default_system  # noqa: E402
from track_ctrl.module import SwTrackController  # noqa: E402
from track_ctrl_hw import wire as hw_wire  # noqa: E402
from track_ctrl_hw.controller import HwTrackController  # noqa: E402
from track_ctrl_hw.territory import load_territory_file  # noqa: E402

SW, HW = TRACK_CONTROLLER_SW, TRACK_CONTROLLER_HW
EXAMPLE = _ROOT / "config" / "waysides.json"
DIFFER, AGREE = "TRACK_CONTROLLERS_DIFFER", "TRACK_CONTROLLERS_AGREE"


def _territory(name: str) -> Any:
    line, number = name.split("-")
    return load_territory_file(
        _ROOT / "TrackCtrlHw" / "data" / "waysides"
        / f"{line.lower()}_wayside_{number}_integration_test.json"
    )


class Both:
    """The two real modules on both lines, fed the same wire inputs."""

    def __init__(self, skip: tuple[tuple[str, str], ...] = ()) -> None:
        """Load both; ``skip`` names programs, (module, wayside), to
        leave.
        """
        self.sw, self.hw = SwTrackController(), HwTrackController()
        for line in build_default_system():
            self.sw.load_track(line)
        self.sections = {}
        for name in WAYSIDES:
            territory = _territory(name)
            self.hw.load_territory(territory)
            for key in territory.keys:
                self.sections[key.line, key.block_id] = key.section
            for module in (SW, HW):
                if (module, name) not in skip:
                    self.load(module, name)

    def load(self, module: str, name: str, extra: str = "") -> None:
        """Load the input data or controller configuration for the
        fixture.
        """
        line, number = name.split("-")
        source, file_name = starter_program(line, int(number))
        target = self.sw if module == SW else self.hw
        target.load_program(
            WAYSIDES[name][1][module], source + extra, file_name)

    def step(self, case: dict[str, Any] | None = None) -> dict[str, Any]:
        """Both modules' outputs in the SW form, through JSON."""
        case = case or {}

        def block(ref: tuple[str, str]) -> dict[str, str]:
            return {"line": ref[0], "block_id": ref[1]}

        def keyed(ref: tuple[str, str]) -> dict[str, str]:
            return {**block(ref), "section": self.sections[ref]}

        suggestions = case.get("suggestions", {})
        occupied = case.get("occupied", ())
        positions = case.get("positions", {})
        ours = self.sw.step(0.1, sw_wire.inputs_from_wire({
            "time_s": 1.0,
            "ctc": {
                "closed_blocks": [], "switch_commands": [],
                "route_requests": [],
                "suggestions": [
                    {"block": block(ref), "value": {
                        "speed_mps": speed, "authority_blocks": authority}}
                    for ref, (speed, authority) in suggestions.items()],
            },
            "track_model": {
                "occupied_blocks": [block(ref) for ref in occupied],
                "switch_positions": [
                    {"block": block(ref), "value": value}
                    for ref, value in positions.items()],
                "crossings_active": [], "signal_aspects": [],
            },
        }))
        theirs = self.hw.step(0.1, hw_wire.inputs_from_wire({
            "time_s": 1.0,
            "ctc": {
                "closed_blocks": [], "switch_commands": [],
                "route_requests": [],
                "suggestions": [
                    {**block(ref), "speed_mps": speed,
                     "authority_blocks": authority}
                    for ref, (speed, authority) in suggestions.items()],
            },
            "track_model": {
                "occupied_blocks": [keyed(ref) for ref in occupied],
                "switch_positions": [
                    {"block": keyed(ref), "position": value}
                    for ref, value in positions.items()],
                "crossings_active": [], "signal_aspects": [],
            },
        }))
        return {
            SW: json.loads(json.dumps(sw_wire.outputs_to_wire(ours))),
            HW: sw_outputs(json.loads(json.dumps(
                hw_wire.outputs_to_wire(theirs)))),
        }

    def all_suggested(self) -> dict[str, Any]:
        """A speed and authority for every block: each is commanded."""
        return {"suggestions": {ref: (5, 2) for ref in self.sections}}

    def random_case(self, rng: random.Random) -> dict[str, Any]:
        """Generate randomized inputs for one test case."""
        blocks = list(self.sections)
        switches = [
            (wayside.line, switch)
            for wayside in self.sw.controllers.values()
            for switch in wayside.config.switches
        ]
        return {
            "occupied": rng.sample(blocks, 16),
            "suggestions": {
                ref: (rng.randint(0, 20), rng.randint(0, 5))
                for ref in rng.sample(blocks, 110)
            },
            "positions": {
                ref: rng.choice(("normal", "reverse")) for ref in switches
            },
        }


def _mixed() -> dict[str, str]:
    return load_assignment(EXAMPLE)


def _circuits(outputs: dict[str, Any], line: str) -> dict[str, Any]:
    return {
        entry["block"]["block_id"]: entry["value"]
        for entry in outputs["track_model"]["track_circuits"]
        if entry["block"]["line"] == line
    }


class Configuration(unittest.TestCase):
    """The file names every wayside of both lines exactly once."""

    def load(self, text: str) -> dict[str, str]:
        """Load the input data or controller configuration for the
        fixture.
        """
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "waysides.json"
            path.write_text(text, encoding="utf-8")
            return load_assignment(path)

    def test_the_example_file(self) -> None:
        """Check the example file."""
        assigned = _mixed()
        self.assertEqual(list(assigned), list(WAYSIDES))
        self.assertEqual(assigned["Green-1"], SW)
        self.assertEqual(assigned["Green-2"], HW)
        # Both variants drive a part of each line.
        for line in ("Green", "Red"):
            self.assertEqual(
                {module for name, module in assigned.items()
                 if name.startswith(line)}, {SW, HW})

    def test_without_a_file_it_is_one_variant_per_line(self) -> None:
        """Check without a file it is one variant per line."""
        self.assertEqual(
            assignment_text(DEFAULT_ASSIGNMENT),
            "SW: Green-1, Green-2, Green-3; HW: Red-1, Red-2, Red-3")

    def test_anything_else_is_refused(self) -> None:
        """Check anything else is refused."""
        good = {name: "SW" for name in WAYSIDES}
        missing = dict(good)
        del missing["Red-2"]
        twice = json.dumps(good)[:-1] + ', "Red-1": "HW"}'
        for text, message in (
            (json.dumps(missing), "not assigned: Red-2"),
            (json.dumps({**good, "Blue-1": "SW"}), "no such wayside: Blue-1"),
            (json.dumps({**good, "Red-1": "both"}), "must be"),
            (json.dumps({**good, "Red-1": True}), "must be"),
            (json.dumps({**good, "Red-1": ["SW"]}), "must be"),
            (twice, "more than once: Red-1"),
            ("[]", "expected a JSON object"),
            ("{", "cannot read"),
        ):
            with self.subTest(text=text):
                with self.assertRaisesRegex(ValueError, message):
                    self.load(text)
        with self.assertRaisesRegex(ValueError, "cannot read"):
            load_assignment(EXAMPLE.with_name("nowhere.json"))


class Mask(unittest.TestCase):
    """Each wayside's output is that of the variant assigned to it."""

    def test_the_result_is_whole_and_comes_from_the_assigned_one(
        self,
    ) -> None:
        """Check the result is whole and comes from the assigned one."""
        both = Both()
        outputs = both.step(both.all_suggested())
        # Mark whose each value is: the speeds are never over 20.
        for module, mark in ((SW, 100), (HW, 200)):
            for entry in outputs[module]["track_model"]["track_circuits"]:
                entry["value"]["speed_mps"] = mark
        assigned = _mixed()
        result = combine(outputs, assigned)
        # No block is missing, and none comes twice.
        for field, entries in outputs[SW]["track_model"].items():
            def keys(of: list[Any]) -> list[tuple[str, str]]:
                return sorted((e["block"]["line"], e["block"]["block_id"])
                              for e in of)
            self.assertEqual(keys(result["track_model"][field]),
                             keys(entries), field)
        marks = {SW: 100, HW: 200}
        for name, (line, _) in WAYSIDES.items():
            circuits = _circuits(result, line)
            for key in _territory(name).keys:
                self.assertEqual(circuits[key.block_id]["speed_mps"],
                                 marks[assigned[name]], (name, key))
        self.assertEqual(
            [report["wayside_id"] for report in result["ctc_reports"]],
            ["GTC-01", "Green-2", "GTC-03", "Red-1", "RTC-02", "Red-3"])

    def test_with_everything_on_one_variant_the_other_changes_nothing(
        self,
    ) -> None:
        """Check with everything on one variant the other changes
        nothing.
        """
        both = Both()
        outputs = both.step(both.random_case(random.Random(2)))
        for module, other in ((SW, HW), (HW, SW)):
            broken = copy.deepcopy(outputs)
            for entry in broken[other]["track_model"]["switch_commands"]:
                entry["value"] = "nonsense"
            result = combine(broken, dict.fromkeys(WAYSIDES, module))
            self.assertEqual(result["ctc_reports"],
                             outputs[module]["ctc_reports"])
            self.assertEqual(result["track_model"],
                             outputs[module]["track_model"])

    def test_a_wayside_held_by_the_other_variant_is_not_ready(self) -> None:
        # HW has no program on Green-1, which SW drives. HW holds its
        # whole
        # Green Line, so Green-2, which it does drive, stands still.
        """Check a wayside held by the other variant is not ready."""
        both = Both(skip=((HW, "Green-1"),))
        result = combine(both.step(), _mixed())
        ready = {report["wayside_id"]: report["ready"]
                 for report in result["ctc_reports"]}
        self.assertEqual(ready, {
            "GTC-01": False, "Green-2": True, "GTC-03": True,
            "Red-1": True, "RTC-02": True, "Red-3": True})
        self.assertIn("no PLC program on the HW Track Controller",
                      result["ctc_reports"][0]["reason"])
        # It does not matter where HW drives nothing of the line.
        result = combine(both.step(), DEFAULT_ASSIGNMENT)
        self.assertTrue(all(r["ready"] for r in result["ctc_reports"]))

    def test_a_wayside_its_variant_has_not_loaded_is_not_ready(self) -> None:
        """Check a wayside its variant has not loaded is not ready."""
        both = Both()
        outputs = both.step()
        reports = outputs[HW]["ctc_reports"]
        outputs[HW]["ctc_reports"] = [
            r for r in reports if r["wayside_id"] != "Green-2"]
        result = combine(outputs, _mixed())
        report = result["ctc_reports"][1]
        self.assertEqual(
            (report["wayside_id"], report["ready"], report["blocks"]),
            ("Green-2", False, []))
        # SW's commands do not stand in for it.
        self.assertNotIn("60", _circuits(result, "Green"))
        # The same before HW has replied at all.
        result = combine({SW: outputs[SW]}, _mixed())
        self.assertEqual(
            [r["ready"] for r in result["ctc_reports"]],
            [True, False, True, False, True, False])


class Driven(unittest.TestCase):
    """Which waysides one variant drives, in report order."""

    def test_the_default_split_and_the_example_file(self) -> None:
        """Check the default split and the example file."""
        self.assertEqual(
            driven_by(DEFAULT_ASSIGNMENT, HW), ["Red-1", "Red-2", "Red-3"])
        self.assertEqual(
            driven_by(DEFAULT_ASSIGNMENT, SW),
            ["Green-1", "Green-2", "Green-3"],
        )
        self.assertEqual(
            driven_by(_mixed(), HW), ["Green-2", "Red-1", "Red-3"])

    def test_a_variant_that_drives_nothing(self) -> None:
        """Check a variant that drives nothing."""
        all_sw = {name: SW for name in WAYSIDES}
        self.assertEqual(driven_by(all_sw, HW), [])


class Check(unittest.TestCase):
    """The two variants' full outputs, compared before the mask."""

    def test_the_two_agree_on_both_lines(self) -> None:
        """Check the two agree on both lines."""
        both = Both()
        check = SyncCheck(_mixed())
        self.assertFalse(check.compared)
        rng = random.Random(3)
        moving = 0
        for _ in range(150):
            case = both.random_case(rng)
            outputs = both.step(case)
            self.assertEqual(check.compare(outputs[SW], outputs[HW]), [], case)
            moving += any(
                v["speed_mps"] for v in _circuits(outputs[SW], "Red").values())
        self.assertTrue(check.compared)
        self.assertEqual(check.mismatched, ())
        self.assertGreater(moving, 100)

    def test_one_variant_standing_in_for_both_always_agrees(self) -> None:
        # Any mismatch here would be the check's own.
        """Check one variant standing in for both always agrees."""
        both = Both()
        check = SyncCheck(_mixed())
        rng = random.Random(4)
        for _ in range(20):
            ours = both.step(both.random_case(rng))[SW]
            twin = copy.deepcopy(ours)
            for report in twin["ctc_reports"]:
                report["wayside_id"] = next(
                    ids[HW] for _, ids in WAYSIDES.values()
                    if ids[SW] == report["wayside_id"])
            self.assertEqual(check.compare(ours, twin), [])

    def test_every_kind_of_difference_is_named_with_both_values(self) -> None:
        """Check every kind of difference is named with both values."""
        both = Both()
        good = both.step(both.random_case(random.Random(5)))
        changes: list[tuple[str, Any, str]] = [
            ("track_circuits", {"speed_mps": 77, "authority_blocks": 1},
             "HW 77 m/s and 1 block"),
            ("switch_commands", "sideways", "HW sideways"),
            ("signal_commands", "purple", "HW purple"),
            ("crossing_commands", "ajar", "HW ajar"),
        ]
        for field, value, text in changes:
            with self.subTest(field=field):
                outputs = copy.deepcopy(good)
                entry = outputs[HW]["track_model"][field][0]
                entry["value"] = value
                events = SyncCheck(_mixed()).compare(outputs[SW], outputs[HW])
                self.assertEqual([e[:2] for e in events],
                                 [("harness", DIFFER)])
                self.assertIn(text, events[0][2])
                self.assertIn(f"block {entry['block']['block_id']} ",
                              events[0][2])
                self.assertIn("Green Line, Green-1 (GTC-01), SW drives it",
                              events[0][2])
        outputs = copy.deepcopy(good)
        outputs[HW]["track_model"]["track_circuits"].pop(0)
        events = SyncCheck(_mixed()).compare(outputs[SW], outputs[HW])
        self.assertIn("HW nothing", events[0][2])
        outputs = copy.deepcopy(good)
        report = outputs[HW]["ctc_reports"][0]["blocks"][0]["value"]
        report["occupied"] = not report["occupied"]
        events = SyncCheck(_mixed()).compare(outputs[SW], outputs[HW])
        self.assertIn("report: SW occupied", events[0][2])

    def test_a_program_committed_on_one_side_only(self) -> None:
        # It does the same, so only its fingerprint gives it away.
        """Check a program committed on one side only."""
        both = Both()
        check = SyncCheck(_mixed())
        both.load(SW, "Red-2", extra="// one more line\n")
        outputs = both.step()
        events = check.compare(outputs[SW], outputs[HW])
        self.assertEqual(len(events), 1)
        self.assertRegex(
            events[0][2],
            r"^Red Line, Red-2 \(RTC-02\), SW drives it: "
            r"PLC program: SW [0-9a-f]{12}, HW [0-9a-f]{12}$")
        self.assertEqual(check.mismatched, ("Red-2",))
        # It is logged once, not on every tick, and ends once HW has it.
        self.assertEqual(check.compare(outputs[SW], outputs[HW]), [])
        both.load(HW, "Red-2", extra="// one more line\n")
        events = []
        for _ in range(AGREED_TICKS):
            self.assertEqual(events, [])
            outputs = both.step()
            events = check.compare(outputs[SW], outputs[HW])
        self.assertEqual(events, [("harness", AGREE, "Red-2")])
        self.assertEqual(check.mismatched, ())

    def test_a_line_only_one_has_started_up_is_one_event(self) -> None:
        # HW holds all of Green for want of one program. Every block
        # differs, and the event says why instead.
        """Check a line only one has started up is one event."""
        both = Both(skip=((HW, "Green-3"),))
        outputs = both.step(both.random_case(random.Random(6)))
        events = SyncCheck(_mixed()).compare(outputs[SW], outputs[HW])
        self.assertEqual(len(events), 1)
        self.assertIn("PLC program: SW", events[0][2])
        self.assertIn("state: SW ready, HW not ready", events[0][2])
        self.assertNotIn("block", events[0][2])

    def test_a_wayside_loaded_on_one_side_only(self) -> None:
        """Check a wayside loaded on one side only."""
        outputs = Both().step()
        outputs[HW]["ctc_reports"].pop()
        events = SyncCheck(_mixed()).compare(outputs[SW], outputs[HW])
        self.assertEqual(len(events), 1)
        self.assertIn("Red-3 (RTC-03), HW drives it: database: SW loaded, "
                      "HW not loaded", events[0][2])

    def test_a_wayside_the_hardware_does_not_drive_may_be_left_off_it(
        self,
    ) -> None:
        # The hardware controller loads only the waysides it drives, so
        # the
        # others are not "not loaded" there: there is nothing to
        # compare.
        """Check a wayside the hardware does not drive may be left off
        it.
        """
        outputs = Both().step()
        ours = {name for name, who in _mixed().items() if who == SW}
        outputs[HW]["ctc_reports"] = [
            report for report in outputs[HW]["ctc_reports"]
            if report["wayside_id"] not in ours
        ]
        self.assertEqual(len(outputs[HW]["ctc_reports"]), 3)
        self.assertEqual(
            SyncCheck(_mixed()).compare(outputs[SW], outputs[HW]), [])

    def test_a_wayside_the_hardware_drives_is_still_compared(self) -> None:
        """Check a wayside the hardware drives is still compared."""
        outputs = Both().step()
        ours = {name for name, who in _mixed().items() if who == SW}
        outputs[HW]["ctc_reports"] = [
            report
            for report in outputs[HW]["ctc_reports"]
            if report["wayside_id"] not in ours
            and report["wayside_id"] != "Red-3"
        ]
        events = SyncCheck(_mixed()).compare(outputs[SW], outputs[HW])
        self.assertEqual(len(events), 1)
        self.assertIn("Red-3", events[0][2])

    def test_a_long_list_is_cut_short(self) -> None:
        """Check a long list is cut short."""
        both = Both()
        outputs = both.step(both.all_suggested())
        for entry in outputs[HW]["track_model"]["track_circuits"][:10]:
            entry["value"] = {"speed_mps": 9, "authority_blocks": 9}
        events = SyncCheck(_mixed()).compare(outputs[SW], outputs[HW])
        self.assertTrue(events[0][2].endswith("; and 6 more"), events)


class Wired(unittest.TestCase):
    """The harness's edges use them."""

    def test_a_mismatch_is_logged_and_the_assigned_output_kept(self) -> None:
        """Check a mismatch is logged and the assigned output kept."""
        both = Both()
        case = both.all_suggested()
        edges = SystemEdges(assignment=_mixed())
        self.assertIn("HW: Green-2", edges.assignment_text)

        def tick(number: int, change: bool) -> tuple[Any, Any]:
            # HW's outputs as it sends them.
            ours = both.step(case)[SW]
            theirs = json.loads(json.dumps(hw_wire.outputs_to_wire(
                both.hw.step(0.1, hw_wire.inputs_from_wire({
                    "time_s": 1.0,
                    "ctc": {"closed_blocks": [], "switch_commands": [],
                            "route_requests": [], "suggestions": []},
                    "track_model": {
                        "occupied_blocks": [], "switch_positions": [],
                        "crossings_active": [], "signal_aspects": []},
                }))))) if change else None
            fresh = {SW: ours}
            if theirs is not None:
                fresh[HW] = theirs
            return fresh, edges.tick_completed(number, 1.0, fresh)

        # HW did not reply to this tick: there is nothing to compare.
        _, events = tick(1, change=False)
        self.assertFalse(edges.sync.compared)
        # HW stepped on other inputs than SW.
        fresh, events = tick(2, change=True)
        self.assertIn(DIFFER, [event for _, event, _ in events])
        self.assertTrue(edges.sync.mismatched)
        self.assertIn(("harness", "WAYSIDES_READY", "Green"), events)
        sent = edges._masked(fresh)
        assert sent is not None
        green = _circuits(sent, "Green")
        ours = _circuits(fresh[SW], "Green")
        for key in _territory("Green-1").keys:
            self.assertEqual(green[key.block_id], ours[key.block_id])
        # HW was suggested nothing, so it sends Green-2's blocks
        # nothing.
        for key in _territory("Green-2").keys:
            self.assertIn(key.block_id, ours)
            self.assertNotIn(key.block_id, green)


if __name__ == "__main__":
    unittest.main()
