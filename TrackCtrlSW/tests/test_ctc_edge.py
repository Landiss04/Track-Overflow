"""Tests for the harness edge from the CTC Office to this module.

Run from ``TrackCtrlSW``::

    .venv/Scripts/python -m unittest discover -s tests -v

The edge imports both modules' boundary types, which only the harness
may. It needs no Qt.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "CTC-Office"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.harness.ctc_edges import ctc_to_track_controller  # noqa: E402
from common.harness.wayside_edges import track_controller_to_ctc  # noqa: E402
from ctc.interface import (  # noqa: E402
    BlockRef,
    SwitchCommand,
    TrackControllerOutputs,
    TrainSuggestion,
)
from track_ctrl.interface import BlockKey, Suggestion  # noqa: E402
from track_ctrl.module import SwTrackController  # noqa: E402
from track_ctrl.wire import outputs_to_wire  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rig import default_module  # noqa: E402


class CtcEdge(unittest.TestCase):
    """Exercise CTC edge."""
    def test_a_train_suggestion_becomes_its_blocks_suggestion(self) -> None:
        """Check a train suggestion becomes its blocks suggestion."""
        mapped = ctc_to_track_controller(TrackControllerOutputs(
            suggestions=(
                TrainSuggestion(
                    train_id="T1", line="Green", block_id="63",
                    suggested_speed_mps=18, authority_blocks=2),
            ),
        ))
        self.assertEqual(
            mapped.suggestions, {BlockKey("Green", "63"): Suggestion(18, 2)})

    def test_the_train_id_stops_at_the_edge(self) -> None:
        """Check the train ID stops at the edge."""
        mapped = ctc_to_track_controller(TrackControllerOutputs(
            suggestions=(
                TrainSuggestion("T1", "Green", "63", 18, 2),
                TrainSuggestion("T2", "Red", "63", 10, 5),
            ),
        ))
        # Same block number on two lines: two blocks, not one.
        self.assertEqual(len(mapped.suggestions), 2)
        self.assertNotIn("T1", repr(mapped))

    def test_two_suggestions_for_one_block_take_the_more_restrictive(
        self,
    ) -> None:
        """Check two suggestions for one block take the more
        restrictive.
        """
        mapped = ctc_to_track_controller(TrackControllerOutputs(
            suggestions=(
                TrainSuggestion("T1", "Green", "5", 18, 1),
                TrainSuggestion("T2", "Green", "5", 9, 4),
            ),
        ))
        self.assertEqual(
            mapped.suggestions, {BlockKey("Green", "5"): Suggestion(9, 1)})

    def test_closed_blocks_and_switch_commands_carry_over(self) -> None:
        """Check closed blocks and switch commands carry over."""
        mapped = ctc_to_track_controller(TrackControllerOutputs(
            closed_blocks=(BlockRef("Green", "7"),),
            switch_commands=(SwitchCommand("Green", "12", "reverse"),),
        ))
        self.assertEqual(mapped.closed_blocks, {BlockKey("Green", "7")})
        self.assertEqual(
            mapped.switch_commands, {BlockKey("Green", "12"): "reverse"})

    def test_a_route_request_is_not_a_switch_command(self) -> None:
        """Check a route request is not a switch command."""
        mapped = ctc_to_track_controller(TrackControllerOutputs(
            route_requests=(SwitchCommand("Green", "76", "normal"),),
        ))
        self.assertEqual(
            mapped.route_requests, {BlockKey("Green", "76"): "normal"})
        self.assertEqual(mapped.switch_commands, {})

    def test_nothing_sent_maps_to_nothing(self) -> None:
        """Check nothing sent maps to nothing."""
        mapped = ctc_to_track_controller(TrackControllerOutputs())
        self.assertEqual(mapped.suggestions, {})
        self.assertEqual(mapped.closed_blocks, frozenset())
        self.assertEqual(mapped.switch_commands, {})

    def test_the_mapped_suggestion_reaches_the_blocks_circuit(self) -> None:
        """Check the mapped suggestion reaches the blocks circuit."""
        from track_ctrl.interface import TrackControllerInputs

        module: SwTrackController = default_module()
        mapped = ctc_to_track_controller(TrackControllerOutputs(
            suggestions=(TrainSuggestion("T1", "Green", "8", 9, 2),),
        ))
        out = module.step(0.1, TrackControllerInputs(time_s=1.0, ctc=mapped))
        circuit = out.track_model.track_circuits[BlockKey("Green", "8")]
        self.assertEqual(
            (circuit.speed_mps, circuit.authority_blocks), (9, 2))
        # Only the block the train is in gets a circuit.
        self.assertEqual(list(out.track_model.track_circuits),
                         [BlockKey("Green", "8")])

    def test_the_lit_aspects_reach_the_ctc_office(self) -> None:
        """Check the lit aspects reach the CTC office."""
        from ctc.model import StubCtcOffice
        from ctc.wire import inputs_from_wire
        from track_ctrl.interface import (
            TrackControllerInputs, TrackModelInputs)

        module: SwTrackController = default_module()
        lit = {BlockKey("Green", "12"): "red",
               BlockKey("Green", "28"): "super_green"}
        out = module.step(0.1, TrackControllerInputs(
            time_s=1.0, track_model=TrackModelInputs(signal_aspects=lit)))
        report = track_controller_to_ctc(outputs_to_wire(out))
        self.assertEqual(
            sorted((s["signal_id"], s["aspect"])
                   for s in report["signals"]),
            [("12", "RED"), ("28", "SUPER_GREEN")])
        # The CTC Office takes them as they are.
        StubCtcOffice().validate_inputs(
            inputs_from_wire({"track_controller": report}))


if __name__ == "__main__":
    unittest.main()
