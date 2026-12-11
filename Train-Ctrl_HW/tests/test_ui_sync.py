"""Both views observe one model; staged test inputs are explicitly
separate.
"""

import os
from pathlib import Path
import subprocess
import sys

import pytest
from PySide6.QtCore import QCoreApplication

from train_model.harness import TestHarnessState as Harness
from train_model.link import LocalLink
from train_model.state import TrainModelState


@pytest.fixture
def pair():
    """Keep a Qt application alive for the harness timer."""
    app = QCoreApplication.instance() or QCoreApplication([])
    state = TrainModelState()
    yield state, Harness(LocalLink(state))
    assert app is not None


def outputs(harness):
    """Index the visible output rows by signal name."""
    return {row["name"]: row["value"] for row in harness.outputs}


def test_passenger_pull_updates_both_views_without_a_tick(pair):
    """Check passenger pull updates both views without a tick."""
    state, harness = pair
    before = state.snapshot
    state.applyEmergencyBrake()
    assert state.snapshot["emergency_brake"]
    assert harness.inputValues["emergency_brake_command"]
    assert harness.emergencyBrakeActive
    assert harness.tick == 0
    assert state.snapshot["position_offset"] == before["position_offset"]
    assert state.snapshot["clock"] == before["clock"]
    state.releaseEmergencyBrake()
    assert harness.inputValues["emergency_brake_command"]


LIVE_VALUES = {
    "power_command": 125000.0,
    "service_brake_command": True, "emergency_brake_command": False,
    "interior_light_command": True, "exterior_light_command": True,
    "left_door_command": True, "right_door_command": True,
    "commanded_speed": 12.5, "authority": 9,
    "beacon_station": "Station", "beacon_platform_side": "R",
    "beacon_underground": True, "block": "B2", "grade": 2.0,
    "elevation": 17.0, "speed_limit": 18.0, "polarity": True,
    "station": "Station", "passengers_boarded": 0,
    "temperature_setpoint": 22.5,
    "announcement": "Arriving",
}


def send(harness, values):
    """Stage every value and send them as one tick."""
    for name, value in values.items():
        harness.set_input(name, value)
    assert harness.sendInputs()


@pytest.mark.parametrize("name", list(LIVE_VALUES))
def test_every_input_shows_the_accepted_value_after_a_send(pair, name):
    """Check every input shows the accepted value after a send."""
    state, harness = pair
    send(harness, dict(LIVE_VALUES, passengers_boarded=7))
    assert harness.inputValues[name] == LIVE_VALUES[name]
    assert not harness.pendingInputs
    assert state.snapshot["grade"] == 2.0
    assert state.snapshot["elevation"] == 17.0
    assert state.snapshot["passengers"] == 7


@pytest.mark.parametrize("failure", [
    "engine_failure", "signal_pickup_failure", "brake_failure",
])
def test_failure_state_and_affected_values_change_while_paused(pair, failure):
    """Check failure state and affected values change while paused."""
    state, harness = pair
    send(harness, LIVE_VALUES)
    state.setFailure(failure, True)
    assert failure not in outputs(harness)  # not sent to the controller
    assert state.activeFailureCount == 1
    assert next(r for r in state.failures if r["name"] == failure)["active"]
    # There is no power output, so engine failure changes no control.
    fields = {
        "engine_failure": {},
        # Null readbacks leave the entered values (pickup sends null).
        "signal_pickup_failure": {},
        "brake_failure": {"service_brake_command": False},
    }[failure]
    for name, value in fields.items():
        assert harness.inputValues[name] == value
    # Sending an unrelated field must not feed failed readbacks into the
    # stored producer commands. Clearing the fault restores them.
    harness.set_input("announcement", "Updated")
    harness.sendInputs()
    state.setFailure(failure, False)
    for name in fields:
        assert harness.inputValues[name] == LIVE_VALUES[name]


def test_pending_edits_survive_ticks_and_are_not_automatically_sent(pair):
    """Check pending edits survive ticks and are not automatically sent.
    """
    state, harness = pair
    harness.sendInputs()
    harness.set_input("power_command", 12345)
    harness.set_input("temperature_setpoint", 24.5)
    harness.advanceTick()
    state.applyEmergencyBrake()
    assert harness.inputValues["power_command"] == 12345
    assert harness.inputValues["temperature_setpoint"] == 24.5
    assert harness.inputValues["emergency_brake_command"]
    assert set(harness.pendingInputs) == {
        "power_command", "temperature_setpoint"
    }
    assert state.command_values()["power_command"] == 0
    harness.sendInputs()
    assert not harness.pendingInputs
    assert state.command_values()["power_command"] == 12345


def test_reset_clears_drafts_faults_beacons_and_terrain(pair):
    """Check reset clears drafts faults beacons and terrain."""
    state, harness = pair
    initial = dict(harness.inputValues)
    state.step(1.0, Harness._build_inputs(LIVE_VALUES))
    state.applyEmergencyBrake()
    state.setFailure("engine_failure", True)
    harness.set_input("grade", 3)
    harness.resetModule()
    assert harness.inputValues == initial
    assert not harness.pendingInputs
    assert state.activeFailureCount == 0
    assert state.snapshot["grade"] == state.snapshot["elevation"] == 0
    assert state.snapshot["next_station"] == "—"
    assert state.snapshot["clock"] == harness.elapsed == "00:00:00"


def test_beacon_disappearance_and_clock_refresh(pair):
    """Check beacon disappearance and clock refresh."""
    state, harness = pair
    send(harness, {
        "beacon_station": "Station", "beacon_platform_side": "L",
        "beacon_underground": True,
    })
    # The beacon is not in the test UI's output table; the Train Model
    # window shows it. The module outputs it only on the station's own
    # block, which this one is not.
    assert "beacon_station" not in outputs(harness)
    assert state.snapshot["next_station"] == "Station"
    assert state.outputs().controller.beacon is None
    send(harness, {"beacon_station": "", "beacon_underground": False})
    for _ in range(8):
        harness.advanceTick()
    # The module's beacon output is gone; the window keeps the station
    # as the next one until the train reaches it.
    assert state.outputs().controller.beacon is None
    assert state.snapshot["next_station"] == "Station"
    assert state.snapshot["clock"] == harness.elapsed == "00:00:01"


def test_the_window_names_the_station_on_the_blue_line(pair):
    """B18: stopped at Station B, the window names the station."""
    state, harness = pair
    send(harness, {"power_command": 480_000.0})
    while state.outputs().track.block_id != "9":
        harness.advanceTick()
    # Past the beacon block, Station B is still the next station.
    send(harness, {"power_command": 0.0, "service_brake_command": True})
    while state.outputs().track.block_id == "9":
        harness.advanceTick()
    while state.outputs().controller.actual_speed_mps > 0.0:
        harness.advanceTick()
    send(harness, {"left_door_command": True})
    assert state.outputs().track.block_id == "10"
    assert state.snapshot["station"] == "Station B"
    assert state.snapshot["next_station"] == "—"


def run_gui_check(name, timeout):
    """Run a GUI check script in its own offscreen application."""
    script = Path(__file__).with_name(name)
    result = subprocess.run(
        [sys.executable, str(script)], capture_output=True, text=True,
        timeout=timeout, env={
            **os.environ, "QT_QPA_PLATFORM": "offscreen",
            "QT_QUICK_BACKEND": "software", "PYTHONDONTWRITEBYTECODE": "1",
        },
    )
    assert result.returncode == 0, result.stdout + result.stderr
    # A QML binding error is a failure even when the checks pass.
    assert ".qml:" not in result.stderr, result.stderr


def test_qml_live_bindings_and_edit_focus():
    """Exercise actual Qt Quick bindings in a separate GUI application.
    """
    run_gui_check("qml_sync_check.py", timeout=20)


def test_input_list_scrolls_in_place_and_outputs_are_trimmed():
    """The looping input list and the trimmed output table, in Qt Quick.
    """
    run_gui_check("input_list_check.py", timeout=30)


def test_readouts_never_show_a_negative_zero():
    """A value that rounds to zero reads 0.00, never -0.00."""
    run_gui_check("readout_sign_check.py", timeout=20)


def test_announcement_popup_and_red_active_failures():
    """The announcement popup and the failure buttons, in Qt Quick."""
    run_gui_check("announcement_check.py", timeout=30)


def test_emergency_brake_button_with_the_real_test_ui():
    """The overview button, driven from the test UI in its own process.
    """
    run_gui_check("ebrake_button_check.py", timeout=120)


def test_the_rows_show_the_starting_values_until_the_first_tick(pair):
    """Before any step the rows show what the first tick will send."""
    state, harness = pair
    # The fresh module reports its lights off; the rows show them on.
    assert not state.outputs().controller.interior_lights_on
    rows = harness.inputValues
    assert rows["interior_light_command"] and rows["exterior_light_command"]
    assert rows["power_command"] == 0.0
    assert harness.displayInputValues["temperature_setpoint"] == 70
    assert not harness.pendingInputs
    harness.advanceTick()
    ctl = state.outputs().controller
    assert ctl.interior_lights_on and ctl.exterior_lights_on
    assert ctl.actual_speed_mps == 0.0
    assert state.snapshot["next_station"] == "Station B"
    # From the first tick on, the rows read the module back.
    # A null readback (signal pickup failure) keeps the entered value.
    entered = harness.inputValues["commanded_speed"]
    state.setFailure("signal_pickup_failure", True)
    assert harness.inputValues["commanded_speed"] == entered is not None
    harness.resetModule()
    assert harness.inputValues["interior_light_command"]
