"""The starter program sets each Green switch for the train coming to
it.

Run from ``TrackCtrlSW``::

    python -m unittest discover -s tests -v

A train runs the Green Line from the yard exit (63) all the way round to
the yard entry block (57). On the way it passes four switches that must
be set for it, and the CTC Office counts a train's authority only up to
a switch not reported set for its route
(``arbitration/authority-stops-before-obstruction``), trailing moves
included:

====== ===== ======================================= =================
switch point needs                                   seen by
====== ===== ======================================= =================
12     13    reverse for 1 -> 13; normal for 14 -> 12 GTC-01 (1..50,
28     28    reverse for 150 -> 28; normal for 27 -> 29 145..150)
76     77    normal for 76 -> 78; reverse for 78 -> 101 GTC-02 (51..101)
85     85    reverse for 100 -> 84; normal for 84 -> 86 GTC-02
====== ===== ======================================= =================

A wayside sees its own blocks and the ones just beyond them, and a
program reads only the shared names (``OCC_n``, ``CLOSED_n``,
``SWREV_s``, ``MAINT``), so it cannot
see which way a train is heading: a suggestion never enters the PLC. A
train on a leg is taken to be coming for the points. These tests drive
the Green module at its boundary, as the harness does, with the
generated starter programs.
"""

from __future__ import annotations

import sys
import unittest
from collections.abc import Iterable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from track_ctrl.controller import default_program_source  # noqa: E402
from track_ctrl.interface import (  # noqa: E402
    BlockKey,
    CtcInputs,
    Suggestion,
    SwitchPosition,
    TrackControllerInputs,
    TrackModelInputs,
)
from track_ctrl.layout import build_default_system  # noqa: E402
from track_ctrl.module import SwTrackController  # noqa: E402
from track_ctrl.plc import compile_program  # noqa: E402

DT = 0.1


def _green() -> SwTrackController:
    module = SwTrackController()
    for line in build_default_system():
        if line.key == "Green":
            module.load_track(line)
    module.load_starter_programs()
    return module


def _key(block: str) -> BlockKey:
    return BlockKey("Green", block)


class _Line:
    """The Green module, stepped one tick at a time."""

    def __init__(self) -> None:
        self.module = _green()
        self.time_s = 0.0
        self.switches: dict[str, SwitchPosition] = {}

    def tick(
        self,
        occupied: Iterable[str] = (),
        suggested: Iterable[str] = (),
        commands: dict[str, SwitchPosition] | None = None,
        requests: dict[str, SwitchPosition] | None = None,
    ) -> dict[str, SwitchPosition]:
        """Step once; return every switch's commanded position by ID.

        The Track Model's read-back follows the last tick's commands,
        as its switches do.
        """
        self.time_s += DT
        out = self.module.step(DT, TrackControllerInputs(
            time_s=self.time_s,
            ctc=CtcInputs(
                suggestions={
                    _key(block): Suggestion(10, 2) for block in suggested
                },
                switch_commands={
                    _key(block): position
                    for block, position in (commands or {}).items()
                },
                route_requests={
                    _key(block): position
                    for block, position in (requests or {}).items()
                },
            ),
            track_model=TrackModelInputs(
                occupied_blocks=frozenset(_key(b) for b in occupied),
                switch_positions={
                    _key(block): position
                    for block, position in self.switches.items()
                },
            ),
        ))
        self.switches = {
            key.block_id: position
            for key, position in out.track_model.switch_commands.items()
        }
        return self.switches


class AtRest(unittest.TestCase):
    """With no train near, every switch stands normal."""

    def test_every_switch_stands_normal(self) -> None:
        """Check every switch stands normal."""
        switches = _Line().tick()
        self.assertEqual(
            switches,
            dict.fromkeys(("12", "28", "58", "62", "76", "85"), "normal"),
        )


class Switch76(unittest.TestCase):
    """Points at 77: from 76 out to 78 (normal), from 78 on to 101
    (reverse)."""

    def test_an_outbound_train_on_78_does_not_throw_it(self) -> None:
        # 77..85 is run both ways, so a train on 78 may be heading out
        # toward 79 (S1 in the Schedule v4 findings): the switch stays.
        """Check an outbound train on 78 does not throw it."""
        line = _Line()
        self.assertEqual(
            line.tick(occupied={"78"}, suggested={"78", "79"})["76"],
            "normal",
        )

    def test_reverse_for_a_train_on_78_when_the_ctc_requests_it(
        self,
    ) -> None:
        # Only the CTC Office knows the train on 78 is coming back to 77
        # and on to 101; its route request says so.
        """Check reverse for a train on 78 when the CTC requests it."""
        line = _Line()
        self.assertEqual(
            line.tick(occupied={"78"}, suggested={"78", "77"},
                      requests={"76": "reverse"})["76"],
            "reverse",
        )

    def test_a_request_for_a_train_on_78_beats_a_train_on_76(self) -> None:
        # G1 on 78 is routed on to 101; G3 waits on 76. The CTC Office's
        # request sets reverse, so G1 does not reach 77 with the switch
        # against it and lock it there.
        """Check a request for a train on 78 beats a train on 76."""
        line = _Line()
        self.assertEqual(
            line.tick(occupied={"78", "76"}, suggested={"78", "77"},
                      requests={"76": "reverse"})["76"],
            "reverse",
        )

    def test_a_train_held_on_76_does_not_lock_it(self) -> None:
        # 76 is the listed block, the points are on 77. A train on 76
        # commanded speed 0 does not move onto the points, so the CTC
        # Office's request may set the switch for another train.
        """Check a train held on 76 does not lock it."""
        line = _Line()
        line.tick(occupied={"78"}, suggested={"78", "77"},
                  requests={"76": "reverse"})
        self.assertEqual(line.switches["76"], "reverse")
        self.assertEqual(
            line.tick(occupied={"76"}, requests={"76": "normal"})["76"],
            "normal",
        )

    def test_a_train_moving_on_76_still_locks_it(self) -> None:
        """Check a train moving on 76 still locks it."""
        line = _Line()
        line.tick(occupied={"78"}, suggested={"78", "77"},
                  requests={"76": "reverse"})
        self.assertEqual(
            line.tick(occupied={"76"}, suggested={"76"},
                      requests={"76": "normal"})["76"],
            "reverse",
        )

    def test_with_no_train_seen_the_request_still_sets_it(self) -> None:
        """Check with no train seen the request still sets it."""
        line = _Line()
        self.assertEqual(line.tick(requests={"76": "reverse"})["76"],
                         "reverse")

    def test_held_reverse_while_the_train_is_on_the_points(self) -> None:
        """Check held reverse while the train is on the points."""
        line = _Line()
        line.tick(occupied={"78"}, suggested={"78", "77"},
                  requests={"76": "reverse"})
        for _ in range(3):
            self.assertEqual(
                line.tick(occupied={"77"}, suggested={"77"})["76"],
                "reverse",
            )
        # Gone on to 101: the points are clear, and nothing is coming.
        self.assertEqual(line.tick()["76"], "normal")

    def test_normal_for_a_train_about_to_enter_76(self) -> None:
        # 76 is the block switch 76 is listed on, so the switch locks
        # once
        # the train is in it: it must be normal before.
        """Check normal for a train about to enter 76."""
        line = _Line()
        line.tick(occupied={"78"}, suggested={"78", "77"},
                  requests={"76": "reverse"})
        self.assertEqual(line.switches["76"], "reverse")
        self.assertEqual(line.tick(suggested={"76"})["76"], "normal")
        self.assertEqual(
            line.tick(occupied={"76"}, suggested={"76", "77"})["76"],
            "normal",
        )

    def test_held_normal_while_a_train_from_76_is_on_the_points(
        self,
    ) -> None:
        """Check held normal while a train from 76 is on the points."""
        line = _Line()
        line.tick(suggested={"76"})
        line.tick(occupied={"76"}, suggested={"76", "77"})
        # On 77 with no authority on, so nothing is preloaded.
        self.assertEqual(line.tick(occupied={"77"}, suggested={"77"})["76"],
                         "normal")

    def test_two_trains_coming_for_both_legs_hold_it(self) -> None:
        """Check two trains coming for both legs hold it."""
        line = _Line()
        self.assertEqual(
            line.tick(occupied={"76", "78"})["76"],
            "normal",
        )


class Switch28(unittest.TestCase):
    """Points at 28: from 150 on to 27 (reverse), from 27 out to 29
    (normal)."""

    def test_a_train_on_27_does_not_throw_it(self) -> None:
        # 13..28 is run both ways: a train on 27 may be heading to 26.
        """Check a train on 27 does not throw it."""
        line = _Line()
        line.tick(requests={"28": "reverse"})
        self.assertEqual(
            line.tick(occupied={"27"}, suggested={"27", "26"},
                      requests={"28": "reverse"})["28"],
            "reverse",
        )

    def test_normal_for_a_train_on_27_when_the_ctc_requests_it(
        self,
    ) -> None:
        """Check normal for a train on 27 when the CTC requests it."""
        line = _Line()
        line.tick(occupied={"150"}, suggested={"150"})
        self.assertEqual(line.switches["28"], "reverse")
        self.assertEqual(
            line.tick(occupied={"27"}, suggested={"27", "28"},
                      requests={"28": "normal"})["28"],
            "normal",
        )
        # On 28 it is locked, and held, normal.
        self.assertEqual(
            line.tick(occupied={"28"}, suggested={"28", "29"})["28"],
            "normal",
        )

    def test_reverse_for_a_train_on_150_held_while_it_is_on_28(self) -> None:
        """Check reverse for a train on 150 held while it is on 28."""
        line = _Line()
        self.assertEqual(line.tick()["28"], "normal")
        self.assertEqual(
            line.tick(occupied={"150"}, suggested={"150"})["28"], "reverse")
        self.assertEqual(line.tick(occupied={"28"}, suggested={"28", "27"})
                         ["28"], "reverse")


class Switch12(unittest.TestCase):
    """Points at 13: from 14 on to 12 (normal), from 1 out to 14
    (reverse)."""

    def test_reverse_for_a_train_on_1(self) -> None:
        """Check reverse for a train on 1."""
        line = _Line()
        self.assertEqual(
            line.tick(occupied={"2"}, suggested={"2", "1"})["12"],
            "normal",
        )
        self.assertEqual(line.tick(occupied={"1"}, suggested={"1"})["12"],
                         "reverse")

    def test_held_reverse_while_the_train_is_on_the_points(self) -> None:
        """Check held reverse while the train is on the points."""
        line = _Line()
        line.tick(occupied={"1"}, suggested={"1"})
        self.assertEqual(line.switches["12"], "reverse")
        # On 13 (the points; the switch is listed on 12), heading for
        # 14.
        self.assertEqual(
            line.tick(occupied={"13"}, suggested={"13", "14"})["12"],
            "reverse",
        )
        self.assertEqual(line.tick(occupied={"14"}, suggested={"14"})["12"],
                         "normal")

    def test_normal_for_a_train_on_14_about_to_enter_13(self) -> None:
        """Check normal for a train on 14 about to enter 13."""
        line = _Line()
        line.tick(occupied={"1"}, suggested={"1"})
        line.tick()
        self.assertEqual(
            line.tick(occupied={"14"}, suggested={"14", "13"})["12"],
            "normal",
        )


class Switch85(unittest.TestCase):
    """Points at 85: from 100 on to 84 (reverse), from 84 out to 86
    (normal)."""

    def test_reverse_for_a_train_on_100(self) -> None:
        """Check reverse for a train on 100."""
        line = _Line()
        self.assertEqual(
            line.tick(occupied={"100"}, suggested={"100"})["85"],
            "reverse",
        )
        self.assertEqual(
            line.tick(occupied={"85"}, suggested={"85", "84"})["85"],
            "reverse",
        )
        self.assertEqual(line.tick(occupied={"84"}, suggested={"84"})["85"],
                         "normal")


class YardSwitches(unittest.TestCase):
    """The yard is a black box (D022): no route runs into or out of it,
    so its switches stay normal. A train is retired stopped at 57."""

    def test_a_train_stopping_at_57_leaves_58_normal(self) -> None:
        """Check a train stopping at 57 leaves 58 normal."""
        line = _Line()
        self.assertEqual(
            line.tick(occupied={"56"}, suggested={"56", "57"})["58"],
            "normal",
        )
        self.assertEqual(line.tick(occupied={"57"}, suggested={"57"})["58"],
                         "normal")


class Maintenance(unittest.TestCase):
    """In maintenance the program throws nothing reverse, as before, but
    it still moves no switch whose points are occupied."""

    def test_normal_unless_a_train_is_on_the_points(self) -> None:
        """Check normal unless a train is on the points."""
        line = _Line()
        line.tick(occupied={"78"}, suggested={"78", "77"},
                  requests={"76": "reverse"})
        line.tick(occupied={"77"}, suggested={"77"})
        self.assertEqual(line.switches["76"], "reverse")
        # The dispatcher sets switch 12: maintenance mode, system-wide.
        held = line.tick(occupied={"77"}, suggested={"77"},
                         commands={"12": "reverse"})
        self.assertEqual((held["12"], held["76"]), ("reverse", "reverse"))
        self.assertEqual(line.tick(commands={"12": "reverse"})["76"],
                         "normal")
        # A train on 150 does not throw 28 until maintenance ends.
        self.assertEqual(
            line.tick(occupied={"150"}, commands={"12": "reverse"})["28"],
            "normal")
        self.assertEqual(line.tick(occupied={"150"})["28"], "reverse")


class InputImage(unittest.TestCase):
    """What a program on the wayside of switch 76 may read."""

    def test_the_inputs_are_the_shared_names(self) -> None:
        """Check the inputs are the shared names."""
        controller = _green().controller("GTC-02")
        names = controller.input_names()
        for name in ("SWREV_76", "MAINT", "SPD_77_4", "OCC_102",
                     "CLOSED_102"):
            self.assertIn(name, names)
        for name in ("FAIL_77", "SUG_77", "PEER_OCC_71", "HAND_76",
                     "OCC_103", "SPD_102_0"):
            self.assertNotIn(name, names)
        self.assertNotIn("AUTH_102", controller.output_names())
        controller.set_suggestion("77", 10, 1)
        controller.set_neighbour("102", True, False)
        image = controller.build_scan_inputs()
        self.assertEqual([image[f"SPD_77_{b}"] for b in range(5)],
                         [False, True, False, True, False])
        self.assertTrue(image["OCC_102"])
        self.assertFalse(image["CLOSED_102"])

    def test_a_train_is_held_for_one_over_the_wayside_edge(self) -> None:
        """Check a train is held for one over the wayside edge."""
        module = _green()
        out = module.step(DT, TrackControllerInputs(
            time_s=1.0,
            ctc=CtcInputs(suggestions={_key("50"): Suggestion(10, 2)}),
            track_model=TrackModelInputs(
                occupied_blocks=frozenset({_key("50"), _key("51")})),
        ))
        circuit = out.track_model.track_circuits[_key("50")]
        self.assertEqual((circuit.speed_mps, circuit.authority_blocks), (0, 0))

    def test_every_generated_program_compiles_clean(self) -> None:
        """Check every generated program compiles clean."""
        for line in build_default_system():
            module = SwTrackController()
            module.load_track(line)
            for wayside_id in module.wayside_ids:
                controller = module.controller(wayside_id)
                program = compile_program(default_program_source(controller))
                self.assertEqual(
                    controller.diagnose(program), (),
                    f"{line.key} {wayside_id}",
                )


if __name__ == "__main__":
    unittest.main()
