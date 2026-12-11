"""Unit tests for ``TrainControllerState`` driver actions and the tick.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QCoreApplication  # noqa: E402

from train_controller.train_controller_state import (  # noqa: E402
    TrainControllerState,
)

_APP = QCoreApplication.instance() or QCoreApplication([])


def _run(state: TrainControllerState, seconds: int) -> None:
    for _ in range(seconds):
        state.step(1.0)


class SpeedTargetTests(unittest.TestCase):

    """Exercise speed target."""
    def setUp(self) -> None:
        self.state = TrainControllerState()

    def test_seed_matches_wireframe(self) -> None:
        """Check seed matches wireframe."""
        snap = self.state.snapshot
        self.assertEqual(snap["current_speed_mph"], 32)
        self.assertEqual(snap["speed_limit_mph"], 45)
        self.assertEqual(snap["target_speed_mph"], 35)
        self.assertEqual(snap["authority_ft"], 10032)
        self.assertEqual(snap["current_block"], "GREEN I")
        self.assertEqual(snap["next_block"], "GREEN J")

    def test_faster_and_slower_step_one_mph(self) -> None:
        """Check faster and slower step one mph."""
        self.state.faster()
        self.assertEqual(self.state.snapshot["target_speed_mph"], 36)
        self.state.slower()
        self.state.slower()
        self.assertEqual(self.state.snapshot["target_speed_mph"], 34)

    def test_faster_clamps_at_speed_limit(self) -> None:
        """Check faster clamps at speed limit."""
        for _ in range(30):
            self.state.faster()
        self.assertEqual(self.state.snapshot["target_speed_mph"], 45)

    def test_slower_clamps_at_zero(self) -> None:
        """Check slower clamps at zero."""
        for _ in range(50):
            self.state.slower()
        self.assertEqual(self.state.snapshot["target_speed_mph"], 0)

    def test_use_ctc_target(self) -> None:
        """Check use CTC target."""
        self.state.faster()
        self.state.useCtcTarget()
        snap = self.state.snapshot
        self.assertEqual(snap["target_speed_mph"], 35)
        self.assertEqual(snap["target_set_by"], "CTC")

    def test_automatic_mode_locks_driver_speed(self) -> None:
        """Check automatic mode locks driver speed."""
        self.state.setMode("Automatic")
        self.state.faster()
        snap = self.state.snapshot
        self.assertEqual(snap["target_speed_mph"], 35)
        self.assertEqual(snap["target_set_by"], "CTC")


class BrakeTests(unittest.TestCase):

    """Exercise brake."""
    def setUp(self) -> None:
        self.state = TrainControllerState()

    def test_service_brake_slows_the_train(self) -> None:
        """Check service brake slows the train."""
        self.state.setServiceBrake(True)
        _run(self.state, 3)
        self.assertLess(self.state.snapshot["current_speed_mph"], 32)

    def test_emergency_brake_latches_until_office_release(self) -> None:
        """Check emergency brake latches until office release."""
        self.state.pullEmergencyBrake()
        _run(self.state, 10)
        snap = self.state.snapshot
        self.assertTrue(snap["emergency_brake"])
        self.assertEqual(snap["current_speed_mph"], 0)

        self.state.simulateOfficeRelease()
        _run(self.state, 3)
        self.assertFalse(self.state.snapshot["emergency_brake"])
        self.assertGreater(self.state.snapshot["current_speed_mph"], 0)

    def test_emergency_stops_faster_than_service(self) -> None:
        """Check emergency stops faster than service."""
        service = TrainControllerState()
        service.setServiceBrake(True)
        self.state.pullEmergencyBrake()
        _run(service, 3)
        _run(self.state, 3)
        self.assertLess(self.state.current_speed_mps,
                        service.current_speed_mps)


class TickTests(unittest.TestCase):

    """Exercise tick."""
    def setUp(self) -> None:
        self.state = TrainControllerState()

    def test_speed_eases_toward_target(self) -> None:
        """Check speed eases toward target."""
        _run(self.state, 10)
        self.assertEqual(self.state.snapshot["current_speed_mph"], 35)

    def test_distances_count_down(self) -> None:
        """Check distances count down."""
        _run(self.state, 5)
        snap = self.state.snapshot
        self.assertLess(snap["authority_ft"], 10032)
        self.assertLess(snap["station_distance_ft"], 4224)

    def test_train_advances_through_blocks(self) -> None:
        """Check train advances through blocks."""
        _run(self.state, 30)
        snap = self.state.snapshot
        self.assertEqual(snap["current_block"], "GREEN J")
        self.assertEqual(snap["blocks"][-1]["block_id"], "GREEN J")
        self.assertEqual(snap["blocks"][-1]["state"], "current")

    def test_train_stops_at_end_of_authority(self) -> None:
        """Check train stops at end of authority."""
        _run(self.state, 600)
        snap = self.state.snapshot
        self.assertEqual(snap["current_speed_mph"], 0)
        self.assertLess(snap["authority_ft"], 50)

    def test_clock_advances(self) -> None:
        """Check clock advances."""
        _run(self.state, 25)
        self.assertEqual(self.state.snapshot["clock"], "21:27:00")

    def test_cabin_temperature_drifts_to_setpoint(self) -> None:
        """Check cabin temperature drifts to setpoint."""
        _run(self.state, 60)
        self.assertEqual(self.state.snapshot["cabin_temp_f"], 68)


class DoorTests(unittest.TestCase):

    """Exercise door."""
    def setUp(self) -> None:
        self.state = TrainControllerState()

    def test_doors_stay_shut_while_moving(self) -> None:
        """Check doors stay shut while moving."""
        self.state.toggleLeftDoor()
        self.assertFalse(self.state.snapshot["left_door"])

    def test_platform_side_door_opens_when_stopped(self) -> None:
        """Check platform side door opens when stopped."""
        self.state.pullEmergencyBrake()
        _run(self.state, 10)
        self.state.toggleLeftDoor()
        self.state.toggleRightDoor()
        snap = self.state.snapshot
        self.assertTrue(snap["left_door"])
        self.assertFalse(snap["right_door"])

    def test_open_doors_hold_the_train(self) -> None:
        """Check open doors hold the train."""
        self.state.pullEmergencyBrake()
        _run(self.state, 10)
        self.state.toggleLeftDoor()
        self.state.simulateOfficeRelease()
        _run(self.state, 5)
        self.assertEqual(self.state.snapshot["current_speed_mph"], 0)


class ComfortTests(unittest.TestCase):

    """Exercise comfort."""
    def setUp(self) -> None:
        self.state = TrainControllerState()

    def test_temperature_setpoint_clamps(self) -> None:
        """Check temperature setpoint clamps."""
        for _ in range(30):
            self.state.warmer()
        self.assertEqual(self.state.snapshot["temp_setpoint_f"], 80)
        for _ in range(30):
            self.state.cooler()
        self.assertEqual(self.state.snapshot["temp_setpoint_f"], 60)

    def test_lights_toggle(self) -> None:
        """Check lights toggle."""
        self.state.setCabinLight(False)
        self.state.setHeadlight(False)
        snap = self.state.snapshot
        self.assertFalse(snap["cabin_light"])
        self.assertFalse(snap["headlight"])

    def test_announcement_expires(self) -> None:
        """Check announcement expires."""
        self.state.announceAgain()
        self.assertIn("[STATION]", self.state.snapshot["announcement"])
        _run(self.state, 6)
        self.assertEqual(self.state.snapshot["announcement"], "")


class GainTests(unittest.TestCase):

    """Exercise gain."""
    def setUp(self) -> None:
        self.state = TrainControllerState()

    def test_driver_cannot_change_gains(self) -> None:
        """Check driver cannot change gains."""
        self.state.adjustKp(1)
        self.state.applyGains()
        self.assertEqual(self.state.snapshot["kp"], 12.4)

    def test_engineer_adjusts_and_applies(self) -> None:
        """Check engineer adjusts and applies."""
        self.state.setUser("Engineer")
        self.state.setGainStep(0.1)
        self.state.adjustKp(1)
        self.state.adjustKi(-1)
        snap = self.state.snapshot
        self.assertAlmostEqual(snap["kp"], 12.5)
        self.assertAlmostEqual(snap["ki"], 0.75)
        self.assertEqual(snap["kp_in_use"], 12.4)

        self.state.applyGains()
        snap = self.state.snapshot
        self.assertAlmostEqual(snap["kp_in_use"], 12.5)
        self.assertAlmostEqual(snap["ki_in_use"], 0.75)

    def test_gains_never_go_negative(self) -> None:
        """Check gains never go negative."""
        self.state.setUser("Engineer")
        self.state.setGainStep(1.0)
        self.state.adjustKi(-1)
        self.assertEqual(self.state.snapshot["ki"], 0.0)


if __name__ == "__main__":
    unittest.main()
