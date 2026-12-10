"""Tests for the test harness driving the real Train Model.

These exercise ``TestHarnessState`` and ``TrainModelState`` from Python,
without loading any QML.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from train_model import harness as harness_module  # noqa: E402
from train_model.interface import TrainConfig  # noqa: E402
from train_model.link import LocalLink  # noqa: E402
from train_model.state import TrainModelState  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def qt_app() -> Iterator[None]:
    """Provide the Qt application the harness timer needs."""
    app = QCoreApplication.instance() or QCoreApplication([])
    yield
    del app


def make_harness() -> tuple[TrainModelState, Any]:
    """Return a fresh model state and a harness driving it."""
    state = TrainModelState()
    return state, harness_module.TestHarnessState(LocalLink(state))


def snap(state: TrainModelState) -> dict[str, Any]:
    """Read the state's snapshot property as QML would."""
    value: dict[str, Any] = state.property("snapshot")
    return value


def test_every_input_row_is_mapped() -> None:
    """Check that sending edited rows builds valid model inputs."""
    state, harness = make_harness()
    harness.set_input("block", "GREEN I")
    harness.sendInputs()
    assert harness.property("tick") == 1
    assert snap(state)["current_block"] == "GREEN I"


def test_send_boards_passengers_once() -> None:
    """Check that a sent boarding count updates the passenger count
    once.
    """
    state, harness = make_harness()
    harness.set_input("station", "GLENBURY")
    harness.set_input("left_door_command", True)
    harness.set_input("passengers_boarded", 30)
    harness.sendInputs()
    assert snap(state)["passengers"] == 30
    harness.advanceTick()
    harness.advanceTick()
    assert snap(state)["passengers"] == 30
    harness.sendInputs()
    assert snap(state)["passengers"] == 30
    harness.set_input("passengers_boarded", 30)
    harness.sendInputs()
    assert snap(state)["passengers"] == 60
    outputs = {row["name"]: row["value"]
               for row in harness.property("outputs")}
    assert outputs["passenger_capacity"] == snap(state)["capacity"] - 60


def test_boarding_raises_mass() -> None:
    """Check that boarding passengers raises the displayed mass."""
    cfg = TrainConfig()
    state, harness = make_harness()
    harness.set_input("station", "GLENBURY")
    harness.set_input("right_door_command", True)
    harness.set_input("passengers_boarded", 10)
    harness.sendInputs()
    expected = cfg.m_empty_kg + (cfg.n_crew + 10) * cfg.passenger_mass_kg
    assert snap(state)["loaded_mass"] == pytest.approx(expected)


def test_power_command_moves_the_train() -> None:
    """Check that the model, not a placeholder, produces the speed."""
    state, harness = make_harness()
    harness.set_input("power_command", 100_000.0)
    harness.sendInputs()
    for _ in range(20):
        harness.advanceTick()
    assert snap(state)["actual_speed"] > 0.0
    assert snap(state)["position_offset"] > 0.0


def test_brake_state_comes_from_the_model() -> None:
    """Check Brake State in the snapshot is the model's engaged state.
    """
    state, harness = make_harness()
    harness.set_input("service_brake_command", True)
    harness.sendInputs()
    assert snap(state)["service_brake"] is True
    state.setFailure("brake_failure", True)
    harness.advanceTick()
    assert snap(state)["service_brake"] is False
    assert snap(state)["emergency_brake"] is False


def test_passenger_pull_reported_next_tick() -> None:
    """Check a passenger pull latches and engages the emergency brake.
    """
    state, harness = make_harness()
    harness.sendInputs()
    state.applyEmergencyBrake()
    assert snap(state)["passenger_ebrake_pulled"] is True
    harness.advanceTick()
    assert snap(state)["emergency_brake"] is True
    state.releaseEmergencyBrake()
    assert snap(state)["passenger_ebrake_pulled"] is True
    harness.advanceTick()
    assert snap(state)["emergency_brake"] is True


def test_test_input_overrides_passenger_latch_both_ways() -> None:
    """Test commands clear the latch without resetting other train
    state.
    """
    state, harness = make_harness()
    harness.sendInputs()
    harness.set_input("passengers_boarded", 0)
    state.applyEmergencyBrake()
    harness.advanceTick()
    passengers = snap(state)["passengers"]
    # False was already displayed; clicking it must still clear the
    # latch.
    harness.set_input("emergency_brake_command", False)
    assert snap(state)["passenger_ebrake_pulled"] is True
    harness.sendInputs()
    assert snap(state)["passenger_ebrake_pulled"] is False
    assert snap(state)["emergency_brake"] is False
    assert snap(state)["passengers"] == passengers
    harness.set_input("emergency_brake_command", True)
    harness.sendInputs()
    assert snap(state)["emergency_brake"] is True
    harness.set_input("emergency_brake_command", False)
    harness.sendInputs()
    assert snap(state)["emergency_brake"] is False


def test_test_override_keeps_service_brake_engaged() -> None:
    """Passenger release leaves independently commanded service engaged.
    """
    state, harness = make_harness()
    harness.set_input("service_brake_command", True)
    harness.sendInputs()
    state.applyEmergencyBrake()
    harness.advanceTick()
    assert snap(state)["service_brake"] is True
    assert snap(state)["emergency_brake"] is True
    harness.set_input("emergency_brake_command", False)
    harness.sendInputs()
    assert snap(state)["emergency_brake"] is False
    assert snap(state)["service_brake"] is True


def test_test_override_preserves_brake_failure() -> None:
    """Testing overrides the passenger request, never injected faults.

    Brake failure blocks only the service brake, so the commanded
    emergency brake still engages while the failure stays injected.
    """
    state, harness = make_harness()
    harness.sendInputs()
    state.setFailure("brake_failure", True)
    state.applyEmergencyBrake()
    for command in [False, True, False]:
        harness.set_input("emergency_brake_command", command)
        harness.sendInputs()
        assert state.isFailed("brake_failure")
        assert not snap(state)["passenger_ebrake_pulled"]
        assert snap(state)["emergency_brake"] is command


def test_unrelated_sends_do_not_clear_passenger_latch() -> None:
    """The override is explicit and applies once per test selection."""
    state, harness = make_harness()
    harness.set_input("emergency_brake_command", False)
    harness.sendInputs()
    state.applyEmergencyBrake()
    harness.advanceTick()
    harness.set_input("power_command", 0)
    harness.sendInputs()
    assert snap(state)["passenger_ebrake_pulled"] is True
    assert snap(state)["emergency_brake"] is True


def test_reset_restores_a_fresh_model() -> None:
    """Check Reset module clears passengers, failures and the tick
    count.
    """
    state, harness = make_harness()
    harness.sendInputs()
    state.setFailure("engine_failure", True)
    harness.resetModule()
    assert harness.property("tick") == 0
    assert snap(state)["passengers"] == 0
    assert state.property("activeFailureCount") == 0


def test_both_platform_sides_are_accepted() -> None:
    """Check a beacon may announce platforms on both sides."""
    _, harness = make_harness()
    harness.set_input("beacon_station", "Station")
    harness.set_input("beacon_platform_side", "lr")
    assert harness.sendInputs()
    assert harness.inputError == ""


def test_invalid_platform_side_is_rejected() -> None:
    """Check an invalid beacon is rejected with a visible error."""
    _, harness = make_harness()
    harness.set_input("beacon_station", "Station")
    harness.set_input("beacon_platform_side", "X")
    assert not harness.sendInputs()
    assert "platform_side" in harness.inputError
