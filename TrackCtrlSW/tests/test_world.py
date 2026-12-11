"""Tests for the stand-in world and what it does to a controller.

Run from ``TrackCtrlSW``::

    .venv/Scripts/python -m unittest discover -s tests -v

No Qt is needed. Each test drives the Qt-free module through the world,
exactly as the test UI does each tick, and reads the controller's input
card and outputs.

All of these use GTC-01, the first Green wayside. It owns blocks 1 to 50
and 145 to 150; switch 12 (reverse leg to block 1), whose signal stands
on block 12; and crossing 19. Blocks 1 to 12 are posted at 12 m/s, 13 to
16 at 19 m/s.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rig import Rig  # noqa: E402
from track_ctrl.controller import TrackController  # noqa: E402
from track_ctrl.errors import InvalidInputError  # noqa: E402
from track_ctrl_test.world import (  # noqa: E402
    DEFAULT_SUGGESTED_AUTHORITY,
    DEFAULT_SUGGESTED_SPEED_MPS,
)


def bare_program(
    controller: TrackController,
    gate: bool = True,
    reverse_switch: bool = False,
) -> str:
    """A program that drives every output and reads only the speed.

    It passes every suggestion (``gate``), lights every signal GREEN and
    never arms a crossing, so it is a program that ignores the world.
    Only the vital layer can react to anything.
    """
    lines = []
    for name in controller.output_names():
        if name.startswith("AUTH_"):
            value = "1" if gate else "0"
        elif name.endswith("_G"):
            value = "1"
        elif name.startswith("SW_"):
            value = "1" if reverse_switch else "0"
        elif name.startswith("CMD_"):
            value = name.replace("CMD_", "SPD_")
            lines.append(f"VAR_IN {value}")
        else:
            value = "0"
        lines.append(f"VAR_OUT {name}")
        lines.append(f"{name} := {value}")
    return chr(10).join(lines) + chr(10)


class WorldAndController(unittest.TestCase):
    """What the CTC and Track Model can do to a controller."""

    def setUp(self) -> None:
        self.rig = Rig()
        self.world = self.rig.world
        self.controller = self.rig.controller
        self.key = self.rig.key
        self.rig.settle()

    def circuit(self, block: str) -> tuple[int, int]:
        """Return the circuit data for the requested block."""
        return self.controller.track_circuits[block]

    def aspect(self) -> str:
        """Return the signal aspect for the requested block."""
        return self.controller.aspects["12"]

    def rules(self) -> list[str]:
        """Build the PLC rule input for the scenario."""
        return [item.rule for item in self.controller.overrides]

    def commit(self, source: str) -> None:
        """Commit the PLC program to the test controller."""
        self.controller.commit(source, "test.plc")
        self.rig.settle()

    # --- the Track Model ---

    def test_occupancy_reaches_the_input_card(self) -> None:
        """Check occupancy reaches the input card."""
        self.world.set_occupancy(self.key("3"), True)
        self.rig.tick()
        self.assertTrue(self.controller.occupancy["3"])
        self.assertEqual(self.controller.trains["3"], "TEST")

        self.world.set_occupancy(self.key("3"), False)
        self.rig.tick()
        self.assertFalse(self.controller.occupancy["3"])
        self.assertNotIn("3", self.controller.trains)

    def test_occupancy_on_the_signal_block_turns_it_red(self) -> None:
        """Check occupancy on the signal block turns it red."""
        self.assertEqual(self.aspect(), "GREEN")
        self.world.set_occupancy(self.key("12"), True)
        self.rig.tick()
        self.assertEqual(self.aspect(), "RED")

    def test_a_train_on_the_points_turns_the_signal_red(self) -> None:
        # Switch 12 is listed on 12; its points are on 13.
        """Check a train on the points turns the signal red."""
        self.world.set_occupancy(self.key("13"), True)
        self.rig.tick()
        self.assertEqual(self.aspect(), "RED")

    def test_the_vital_code_turns_a_signal_red(self) -> None:
        # A program that always shows green: a train on or a closure of
        # either block, and a moving switch, override it.
        """Check the vital code turns a signal red."""
        self.commit(bare_program(self.controller))
        self.assertEqual(self.aspect(), "GREEN")
        for block in ("12", "13"):
            self.world.set_occupancy(self.key(block), True)
            self.rig.tick()
            self.assertEqual(self.aspect(), "RED", block)
            self.assertIn("signal_protects_block", self.rules())
            self.world.set_occupancy(self.key(block), False)
            self.world.set_closed(self.key(block), True)
            self.rig.tick()
            self.assertEqual(self.aspect(), "RED", block)
            self.world.set_closed(self.key(block), False)
            self.rig.tick()
            self.assertEqual(self.aspect(), "GREEN", block)
        self.world.set_switch_stuck(self.key("12"), True)
        self.commit(bare_program(self.controller, reverse_switch=True))
        self.assertEqual(self.aspect(), "RED")

    def test_a_moving_switch_stops_its_points_block_too(self) -> None:
        """Check a moving switch stops its points block too."""
        self.world.set_switch_stuck(self.key("12"), True)
        self.commit(bare_program(self.controller, reverse_switch=True))
        self.assertEqual(self.circuit("12"), (0, 0))
        self.assertEqual(self.circuit("13"), (0, 0))
        self.assertGreater(self.circuit("14")[1], 0)

    def test_the_vital_code_holds_a_train_the_program_lets_go(self) -> None:
        # Block 6 leads to block 5.
        """Check the vital code holds a train the program lets go."""
        self.commit(bare_program(self.controller))
        self.world.set_occupancy(self.key("6"), True)
        self.world.set_occupancy(self.key("5"), True)
        self.rig.tick()
        self.assertEqual(self.circuit("6"), (0, 0))
        self.assertGreater(self.circuit("5")[1], 0)
        self.assertIn("next_block_occupied", self.rules())

    def test_occupancy_ahead_makes_the_program_show_yellow(self) -> None:
        """Check occupancy ahead makes the program show yellow."""
        self.world.set_occupancy(self.key("14"), True)
        self.rig.tick()
        self.assertEqual(self.aspect(), "YELLOW")

    def test_the_crossing_arms_when_a_train_is_beside_it(self) -> None:
        """Check the crossing arms when a train is beside it."""
        self.assertFalse(self.controller.crossing_commands["19"])
        self.world.set_occupancy(self.key("18"), True)
        self.rig.tick()
        self.assertTrue(self.controller.crossing_commands["19"])

    def test_a_train_waits_for_the_train_ahead_of_it(self) -> None:
        # An empty block beside a train passes its suggestion: it is the
        # block the CTC Office preloads for the train about to enter it.
        """Check a train waits for the train ahead of it."""
        self.world.set_occupancy(self.key("6"), True)
        self.rig.tick()
        self.assertEqual(self.circuit("5"), (12, 4))
        self.assertEqual(self.circuit("6"), (12, 4))
        self.assertEqual(self.circuit("7"), (12, 4))
        # Block 6 leads to block 5. A train in 5 holds the one in 6
        # behind
        # it; the leader, whose next block 4 is clear, keeps its values.
        self.world.set_occupancy(self.key("5"), True)
        self.rig.tick()
        self.assertEqual(self.circuit("5"), (12, 4))
        self.assertEqual(self.circuit("6"), (0, 0))
        self.assertEqual(self.circuit("7"), (12, 4))
        # The vital layer does not count blocks: a block farther away
        # keeps the authority the CTC suggested.
        self.assertEqual(self.circuit("3"), (12, 4))

    def test_clear_occupancy(self) -> None:
        """Check clear occupancy."""
        keys = [self.key(each) for each in ("3", "9", "20")]
        for key in keys:
            self.world.set_occupancy(key, True)
        self.world.clear_occupancy(keys)
        self.rig.tick()
        self.assertFalse(any(self.controller.occupancy.values()))

    def test_a_failed_block_is_only_an_occupied_one(self) -> None:
        # There is no failure input: the Track Model reports a broken
        # rail as presence, and the controller reacts as to a train,
        # holding the train behind it.
        """Check a failed block is only an occupied one."""
        self.world.set_occupancy(self.key("6"), True)
        self.world.set_occupancy(self.key("5"), True)
        self.rig.tick()
        self.assertEqual(self.circuit("6"), (0, 0))

    def test_a_switch_that_will_not_follow_stops_its_block(self) -> None:
        # The program throws switch 12 and the machine does not follow,
        # so the controller sees it mid-throw: the block is held at
        # speed 0 whether or not the program remembers to hold it.
        """Check a switch that will not follow stops its block."""
        self.world.set_switch_stuck(self.key("12"), True)
        self.commit(bare_program(self.controller, reverse_switch=True))
        self.assertEqual(self.circuit("12")[0], 0)
        self.assertIn("switch_moving", self.rules())

    def test_a_switch_that_follows_is_not_held(self) -> None:
        """Check a switch that follows is not held."""
        self.commit(bare_program(self.controller, reverse_switch=True))
        self.assertTrue(self.controller.switch_commands["12"])
        self.assertEqual(
            self.world.switch_positions[self.key("12")], "reverse"
        )
        self.assertNotIn("switch_moving", self.rules())

    def test_every_program_gets_the_vital_code_attached(self) -> None:
        # The program throws switch 12 under a train; the vital code,
        # PLC code attached after it, holds the switch where it is.
        """Check every program gets the vital code attached."""
        self.world.set_occupancy(self.key("12"), True)
        self.commit(bare_program(self.controller, reverse_switch=True))
        self.assertFalse(self.controller.switch_commands["12"])
        self.assertIn("switch_locked_under_train", self.rules())
        self.assertIn("OUT_SW_12", self.controller.vital_source)

    def test_a_train_on_the_points_block_also_locks_the_switch(self) -> None:
        # Switch 12 is listed on block 12 but its points are on block
        # 13.
        """Check a train on the points block also locks the switch."""
        point = self.controller.config.switches["12"][0]
        self.assertNotEqual(point, "12")
        self.world.set_occupancy(self.key(point), True)
        self.commit(bare_program(self.controller, reverse_switch=True))
        self.assertFalse(self.controller.switch_commands["12"])
        self.assertIn("switch_locked_under_train", self.rules())

    def test_signals_and_crossings_come_back_as_readback(self) -> None:
        """Check signals and crossings come back as readback."""
        self.world.set_occupancy(self.key("18"), True)
        self.rig.settle()
        self.assertTrue(self.world.crossings_active[self.key("19")])
        self.assertEqual(self.world.signal_aspects[self.key("12")], "green")
        self.world.set_occupancy(self.key("12"), True)
        self.rig.settle()
        self.assertEqual(self.world.signal_aspects[self.key("12")], "red")

    # --- the CTC Office ---

    def test_closing_a_block_zeroes_that_blocks_circuit_only(self) -> None:
        """Check closing a block zeroes that blocks circuit only."""
        self.world.set_closed(self.key("7"), True)
        self.rig.tick()
        self.assertEqual(self.circuit("7"), (0, 0))
        self.assertEqual(self.circuit("9"), (12, 4))
        self.world.set_closed(self.key("7"), False)
        self.rig.tick()
        self.assertEqual(self.circuit("7"), (12, 4))

    def test_suggestions_are_per_block(self) -> None:
        """Check suggestions are per block."""
        self.world.set_suggestion(self.key("3"), 9, 2)
        self.rig.tick()
        self.assertEqual(self.circuit("3"), (9, 2))
        self.assertEqual(self.circuit("4"), (12, 4))      # untouched

    def test_one_part_of_a_suggestion_can_change_alone(self) -> None:
        """Check one part of a suggestion can change alone."""
        self.world.set_suggestion(self.key("3"), speed_mps=8)
        self.rig.tick()
        self.assertEqual(self.circuit("3"), (8, 4))
        self.world.set_suggestion(self.key("3"), authority_blocks=1)
        self.rig.tick()
        self.assertEqual(self.circuit("3"), (8, 1))

    def test_the_stand_in_ctc_suggests_under_the_posted_limit(self) -> None:
        # Keeping speed under the limit is the CTC's job, not the
        # wayside's.
        """Check the stand in CTC suggests under the posted limit."""
        self.assertEqual(self.circuit("3"), (12, 4))      # limit is 12
        self.assertEqual(self.circuit("14"), (15, 4))     # limit is 19

    def test_a_suggestion_under_the_limit_passes_unchanged(self) -> None:
        # Block 3 is posted at 12 m/s. A speed with zero authority is
        # the CTC Office's to prevent: it goes down the circuit as sent.
        """Check a suggestion under the limit passes unchanged."""
        self.world.set_suggestion(self.key("3"), 11, 0)
        self.rig.tick()
        self.assertEqual(self.circuit("3"), (11, 0))

    def test_a_suggestion_over_the_limit_is_clamped_to_it(self) -> None:
        """Check a suggestion over the limit is clamped to it."""
        self.world.set_suggestion(self.key("3"), 15, 2)
        self.rig.tick()
        self.assertEqual(self.circuit("3"), (12, 2))
        self.assertIn("speed_clamped", self.rules())

    def test_the_clamp_is_exact_for_every_limit_and_speed(self) -> None:
        # The clamp is Boolean code, so check it against min() over
        # every
        # posted limit on the line and every speed up to well past what
        # the speed bits can hold.
        """Check the clamp is exact for every limit and speed."""
        from track_ctrl import vital

        controller = self.controller
        width = vital.SPEED_BITS
        for block in controller.blocks:
            limit = block.whole_speed_limit_mps
            for speed in range(0, 2 * (1 << width) + 5):
                controller.set_suggestion(block.block_id, speed, 3)
                controller.scan()
                self.assertEqual(
                    controller.track_circuits[block.block_id][0],
                    min(speed, limit),
                    (block.block_id, limit, speed),
                )
            controller.clear_suggestion(block.block_id)

    def test_a_program_sets_the_speed_up_to_the_posted_limit(self) -> None:
        # Block 3 is posted at 12 m/s; the CTC Office suggests 12.
        """Check a program sets the speed up to the posted limit."""
        source = bare_program(self.controller)
        for speed, expected in ((0, 0), (7, 7), (12, 12), (13, 12), (31, 12)):
            mine = source
            for bit in range(5):
                mine = mine.replace(
                    f"CMD_3_{bit} := SPD_3_{bit}",
                    f"CMD_3_{bit} := {speed >> bit & 1}")
            self.commit(mine)
            with self.subTest(speed=speed):
                self.assertEqual(self.circuit("3"), (expected, 4))

    def test_a_speed_over_31_is_clamped_not_refused(self) -> None:
        """Check a speed over 31 is clamped not refused."""
        for speed in (32, 33, 64, 1000):
            self.world.set_suggestion(self.key("3"), speed, 4)
            self.rig.tick()
            self.assertEqual(self.circuit("3"), (12, 4))

    def test_a_suggestion_can_be_set_on_every_block_at_once(self) -> None:
        """Check a suggestion can be set on every block at once."""
        keys = [self.key(block.block_id) for block in self.controller.blocks]
        self.world.set_all_suggestions(keys, 5, 3)
        self.rig.tick()
        self.assertEqual(
            set(self.controller.suggestions.values()),
            {(5, 3)},
        )
        self.assertEqual(self.circuit("3"), (5, 3))
        self.assertEqual(self.circuit("24"), (5, 3))

    def test_a_block_with_no_suggestion_gets_no_track_circuit(self) -> None:
        """Check a block with no suggestion gets no track circuit."""
        self.world.clear_suggestion(self.key("3"))
        self.rig.tick()
        self.assertNotIn("3", self.controller.track_circuits)
        self.assertIn("4", self.controller.track_circuits)

    def test_a_program_that_withholds_a_block_sends_it_nothing(self) -> None:
        """Check a program that withholds a block sends it nothing."""
        self.commit(bare_program(self.controller, gate=False))
        self.assertEqual(self.circuit("5"), (0, 0))

    def test_maintenance_mode_is_system_wide(self) -> None:
        """Check maintenance mode is system wide."""
        self.rig.dispatcher_in_maintenance()
        self.rig.tick()
        self.assertTrue(self.rig.module.maintenance)
        for controller in self.rig.module.controllers.values():
            self.assertTrue(controller.maintenance)
        self.rig.dispatcher_in_maintenance(False)
        self.rig.tick()
        self.assertFalse(any(
            c.maintenance for c in self.rig.module.controllers.values()))

    def test_maintenance_does_not_hold_speed_or_authority(self) -> None:
        """Check maintenance does not hold speed or authority."""
        self.rig.dispatcher_in_maintenance()
        self.rig.tick()
        self.assertEqual(self.circuit("5"), (12, 4))
        self.assertNotIn("maintenance_hold", self.rules())

    def test_a_ctc_switch_command_is_obeyed_only_in_maintenance(self) -> None:
        # The starter program reads CTCSW_12/CTCREV_12 and obeys them.
        """Check a CTC switch command is obeyed only in maintenance."""
        self.world.set_switch_command(self.key("12"), "reverse")
        self.rig.tick()
        self.assertFalse(self.controller.switch_commands["12"])
        self.world.set_maintenance(True)
        self.rig.tick()
        self.assertTrue(self.controller.switch_commands["12"])
        self.assertNotIn("switch_locked_under_train", self.rules())

    def test_a_program_may_read_the_ctc_command(self) -> None:
        """Check a program may read the CTC command."""
        self.assertIn("CTCSW_12", self.controller.input_names())
        self.assertIn("CTCREV_12", self.controller.input_names())
        self.assertNotIn("CTCCMD_12", self.controller.input_names())

    def test_a_ctc_command_wins_over_a_program_that_ignores_it(self) -> None:
        """Check a CTC command wins over a program that ignores it."""
        self.rig.dispatcher_in_maintenance()
        self.world.set_switch_command(self.key("12"), "reverse")
        self.commit(bare_program(self.controller, reverse_switch=False))
        self.assertTrue(self.controller.switch_commands["12"])
        self.assertIn("ctc_switch_command", self.rules())

    def test_a_ctc_command_wins_over_a_hand_set_switch(self) -> None:
        """Check a CTC command wins over a hand set switch."""
        self.rig.dispatcher_in_maintenance()
        self.world.set_switch_command(self.key("12"), "reverse")
        self.controller.manual_switches["12"] = False
        self.rig.tick()
        self.assertTrue(self.controller.switch_commands["12"])

    def test_a_hand_set_switch_is_obeyed_when_the_ctc_has_not_commanded(
        self,
    ) -> None:
        """Check a hand set switch is obeyed when the CTC has not
        commanded.
        """
        self.rig.dispatcher_in_maintenance()
        self.rig.tick()
        self.controller.manual_switches["12"] = True
        self.rig.tick()
        self.assertTrue(self.controller.switch_commands["12"])
        self.assertIn("manual_switch", self.rules())

    def test_ending_maintenance_releases_commands_and_hand_settings(
        self,
    ) -> None:
        """Check ending maintenance releases commands and hand settings.
        """
        self.rig.dispatcher_in_maintenance()
        self.world.set_switch_command(self.key("12"), "reverse")
        self.rig.tick()
        self.controller.manual_switches["12"] = True
        self.rig.dispatcher_in_maintenance(False)
        self.rig.tick()
        self.assertEqual(self.controller.ctc_switch_commands, {})
        self.assertEqual(self.controller.manual_switches, {})
        self.assertFalse(self.controller.switch_commands["12"])

    def test_a_switch_under_a_train_does_not_move(self) -> None:
        """Check a switch under a train does not move."""
        self.world.set_occupancy(self.key("12"), True)
        self.world.set_maintenance(True)
        self.world.set_switch_command(self.key("12"), "reverse")
        self.rig.tick()
        self.assertFalse(self.controller.switch_commands["12"])
        self.assertIn("switch_locked_under_train", self.rules())

    def test_yellow_halves_the_speed_of_its_block(self) -> None:
        """Check yellow halves the speed of its block."""
        self.world.set_occupancy(self.key("14"), True)    # ahead: yellow
        self.world.set_suggestion(self.key("12"), 11, 3)
        self.rig.tick()
        self.assertEqual(self.aspect(), "YELLOW")
        self.assertEqual(self.circuit("12"), (5, 3))
        self.assertIn("aspect_speed_cap", self.rules())

    def test_a_wayside_with_no_program_holds_everything(self) -> None:
        """Check a wayside with no program holds everything."""
        from rig import default_module
        from track_ctrl.interface import TrackControllerInputs, CtcInputs
        from track_ctrl.interface import BlockKey, Suggestion

        module = default_module(programs=False)
        out = module.step(0.1, TrackControllerInputs(
            time_s=1.0,
            ctc=CtcInputs(suggestions={
                BlockKey("Green", "3"): Suggestion(9, 2)}),
        ))
        self.assertEqual(
            {(c.speed_mps, c.authority_blocks)
             for c in out.track_model.track_circuits.values()}, {(0, 0)})
        # No report yet: where the wayside last commanded them.
        self.assertEqual(
            set(out.track_model.switch_commands.values()), {"normal"})
        self.assertEqual(
            set(out.track_model.signal_commands.values()), {"red"})
        self.assertTrue(out.track_model.crossing_commands)
        self.assertTrue(all(out.track_model.crossing_commands.values()))

    def test_crossings_default_to_armed_until_a_program_runs(self) -> None:
        """Check crossings default to armed until a program runs."""
        from rig import default_module
        from track_ctrl.interface import BlockKey, TrackControllerInputs

        module = default_module(programs=False)
        crossings = {
            each.key(c)
            for each in module.controllers.values()
            for c in each.config.crossings
        }
        self.assertIn(BlockKey("Green", "19"), crossings)
        out = module.step(0.1, TrackControllerInputs(time_s=1.0))
        self.assertEqual(out.track_model.crossing_commands,
                         dict.fromkeys(crossings, True))
        # Once every wayside has a program, the program decides.
        module.load_starter_programs()
        out = module.step(0.1, TrackControllerInputs(time_s=1.1))
        self.assertEqual(out.track_model.crossing_commands,
                         dict.fromkeys(crossings, False))


class TheWorldItself(unittest.TestCase):
    """The stand-in's own behaviour, apart from the controller."""

    def test_it_suggests_for_every_block_by_default(self) -> None:
        """Check it suggests for every block by default."""
        rig = Rig()
        rig.settle()
        controller = rig.controller
        self.assertEqual(
            len(controller.suggestions), len(controller.blocks))
        first = controller.suggestions["1"]
        self.assertEqual(
            first,
            # Block 1 is posted at 12 m/s, under the default of 15.
            (
                min(DEFAULT_SUGGESTED_SPEED_MPS, 12),
                DEFAULT_SUGGESTED_AUTHORITY,
            ),
        )

    def test_trains_move_by_simulated_time(self) -> None:
        """Check trains move by simulated time."""
        rig = Rig(trains=True)
        train = rig.world.trains[0]
        start = train.block_index
        rig.world.advance(train.seconds_per_block - 0.01)
        self.assertEqual(train.block_index, start)
        rig.world.advance(0.02)
        self.assertEqual(train.block_index, start + 1)

    def test_a_train_reaches_the_controller_as_occupancy(self) -> None:
        """Check a train reaches the controller as occupancy."""
        rig = Rig(trains=True)
        rig.tick()
        placed = rig.world.train_blocks()
        self.assertTrue(placed)
        for key in placed:
            owner = next(
                c for c in rig.module.controllers.values()
                if c.config.owns(key.block_id)
                and c.config.line_name.startswith(key.line)
            )
            # The boundary carries presence, never a train's identity.
            self.assertTrue(owner.occupancy[key.block_id])

    def test_hand_edits_survive_while_trains_move(self) -> None:
        """Check hand edits survive while trains move."""
        rig = Rig(trains=True)
        rig.world.set_occupancy(rig.key("5"), True)
        rig.world.set_suggestion(rig.key("5"), 3, 2)
        rig.world.clear_suggestion(rig.key("6"))
        before = [t.block_index for t in rig.world.trains]
        for _ in range(80):
            rig.tick()
        self.assertNotEqual(before, [t.block_index for t in rig.world.trains])
        controller = rig.controller
        self.assertTrue(controller.occupancy["5"])
        suggestion = controller.suggestions["5"]
        self.assertEqual(suggestion, (3, 2))
        self.assertNotIn("6", controller.suggestions)

    def test_a_hand_clear_masks_only_its_own_block(self) -> None:
        """Check a hand clear masks only its own block."""
        rig = Rig(trains=True)
        key = next(iter(rig.world.train_blocks()))
        rig.world.set_occupancy(key, False)
        self.assertNotIn(key, rig.world.occupied())
        others = set(rig.world.train_blocks()) - {key}
        self.assertTrue(others <= rig.world.occupied())

    def test_regrouping_the_waysides_keeps_the_world(self) -> None:
        """Check regrouping the waysides keeps the world."""
        from track_ctrl.layout import (
            default_layout_dir, load_layout_file,
        )
        from rig import topology

        rig = Rig(trains=True)
        trains = list(rig.world.trains)
        rig.world.set_closed(rig.key("7"), True)
        parsed = load_layout_file(default_layout_dir() / "green_line.json")
        rig.module.load_track(parsed.divide(5))
        # The same blocks under other waysides: nothing for the world to
        # relearn, so nothing moves and nothing is forgotten.
        self.assertFalse(rig.world.load_topology(topology(rig.module)))
        self.assertEqual(rig.world.trains, trains)
        self.assertIn(rig.key("7"), rig.world.closed)

    def test_a_line_that_changed_starts_again(self) -> None:
        """Check a line that changed starts again."""
        from rig import topology

        rig = Rig(trains=True)
        red_trains = [t for t in rig.world.trains if t.line == "Red"]
        entries = [
            e for e in topology(rig.module)
            if not (e["line_key"] == "Green" and e["id"] == "GTC-03")
        ]
        rig.world.set_closed(rig.key("7"), True)
        self.assertTrue(rig.world.load_topology(entries))
        self.assertEqual(
            [t for t in rig.world.trains if t.line == "Red"], red_trains)
        green_blocks = len(rig.world.lines["Green"])
        self.assertLess(green_blocks, 150)
        self.assertIn(rig.key("7"), rig.world.closed)


class Rejection(unittest.TestCase):
    """Bad input is refused and changes nothing (REQ-NFR-004)."""

    def setUp(self) -> None:
        self.rig = Rig()
        self.world = self.rig.world
        self.key = self.rig.key

    def state(self) -> object:
        """Return the controller state under test."""
        world = self.world
        return (
            dict(world.suggestions), set(world.closed),
            dict(world.occupancy_overrides), world.maintenance,
            dict(world.switch_commands), set(world.stuck_switches),
        )

    def refuses(self, action: object) -> None:
        """Check that the controller rejects the supplied input."""
        before = self.state()
        with self.assertRaises(InvalidInputError):
            action()  # type: ignore[operator]
        self.assertEqual(before, self.state())

    def test_unknown_blocks_and_switches(self) -> None:
        """Check unknown blocks and switches."""
        stray = self.key("NOPE")
        self.refuses(lambda: self.world.set_occupancy(stray, True))
        self.refuses(lambda: self.world.set_closed(stray, True))
        self.refuses(lambda: self.world.set_suggestion(stray, 5))
        self.refuses(lambda: self.world.clear_suggestion(stray))
        self.refuses(
            lambda: self.world.set_switch_command(self.key("3"), "normal"))
        self.refuses(lambda: self.world.set_switch_stuck(self.key("3"), True))

    def test_a_block_on_no_line_is_unknown(self) -> None:
        """Check a block on no line is unknown."""
        self.refuses(
            lambda: self.world.set_occupancy(self.key("3", "Blue"), True))

    def test_speeds_and_authorities_are_whole_non_negative_numbers(
        self,
    ) -> None:
        """Check speeds and authorities are whole non negative numbers.
        """
        key = self.key("3")
        for bad in (-1, 12.5, float("inf"), float("nan"), "fast", True):
            self.refuses(
                lambda: self.world.set_suggestion(key, speed_mps=bad)
            )  # type: ignore[arg-type]
        for bad in (-1, 1.5, float("nan"), True):
            self.refuses(
                lambda: self.world.set_suggestion(key, authority_blocks=bad))

    def test_a_bad_value_leaves_every_block_as_it_was(self) -> None:
        """Check a bad value leaves every block as it was."""
        keys = [self.key(each) for each in ("3", "4", "5")]
        self.refuses(
            lambda: self.world.set_all_suggestions(keys, 5, -1))

    def test_switch_positions_are_validated(self) -> None:
        """Check switch positions are validated."""
        self.refuses(
            lambda: self.world.set_switch_command(self.key("12"), "sideways")
        )  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
