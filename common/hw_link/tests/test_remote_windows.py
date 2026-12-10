"""Existing window backends drive remote cores through adapters."""

import pytest

from common.hw_link.tests.test_transports_recovery import (
    make_relay,
    request,
    until,
)
from common.hw_link.remote_train import RemoteTrainFleet
from common.hw_link.remote_track import RemoteTrackController
from common.hw_link.relay import HardwareRelay
from common.hw_link.transport import ProcessTransport
from common.hw_link.cores import ROOT
from utils.harness_protocol import step_message


def test_console_backend_direct_mutations_and_methods_reach_pi(tmp_path):
    """Check console backend direct mutations and methods reach Pi."""
    from train_ctrl.backend import ConsoleBackend

    relay, replies, events, views, errors = make_relay(tmp_path)
    fleet = RemoteTrainFleet(relay)
    try:
        relay.submit_step(request(1))
        until(lambda: "R1" in fleet)
        backend = ConsoleBackend(fleet=fleet)
        backend.select_train("R1")
        backend.select_operator(1)
        backend.commission_gains(120000, 8000)
        assert fleet.get("R1").armed
        assert fleet.get("R1").state.kp == 120000
        backend.select_operator(0)
        backend.set_manual(True)
        backend.set_target_mph(10)
        backend.toggle_service_brake()
        backend.set_target_temp_f(75)
        backend.set_interior_lights(False)
        backend.set_exterior_lights(False)
        backend.toggle_emergency_brake()
        assert views[-1]["trains"]["R1"]["state"]["emergency_brake"]
        backend.toggle_emergency_brake()
        assert not views[-1]["trains"]["R1"]["state"]["emergency_brake"]
        state = views[-1]["trains"]["R1"]["state"]
        assert state["manual"] and state["service_request"]
        assert not state["interior_lights"] and not state["exterior_lights"]
        assert state["target_mps"] > 0
        # The driver's repeat of the last automatic announcement runs on
        # the Pi (REQUIREMENTS.md M7): with none made yet, it is refused
        # there.
        assert fleet.get("R1").repeat_announcement() is False
        assert backend.snapshot["train_count"] == 1
        assert not errors
        backend._ui.stop()
    finally:
        relay.close()


def test_track_state_load_reload_report_and_maintenance(tmp_path):
    """Check track state load reload report and maintenance."""
    from track_ctrl_hw.errors import InvalidInputError
    from track_ctrl_hw.state import TrackControllerState
    from track_ctrl_hw.territory import load_territory_file
    from track_ctrl_hw.wire import inputs_to_wire
    from track_ctrl_hw.interface import (
        TrackControllerInputs,
        CtcInputs,
        BlockRef,
    )

    transport = ProcessTransport(
        "track-controller-hw", tmp_path / "track.jsonl"
    )
    relay = HardwareRelay("track-controller-hw", transport)
    remote = RemoteTrackController(relay)
    state = TrackControllerState(controller=remote)
    ready, replies, errors = [], [], []
    relay.ready.connect(lambda: ready.append(True))
    relay.reply.connect(replies.append)
    transport.diagnostic.connect(errors.append)
    relay.start()
    try:
        until(lambda: bool(ready))
        path = (
            ROOT
            / "TrackCtrlHw/data/waysides/red_wayside_1_integration_test.json"
        )
        plc = ROOT / "TrackCtrlHw/data/plc" / (path.stem + ".plc")
        state.loadDatabase(str(path))
        state.loadProgram(str(plc))
        territory = load_territory_file(path)
        assert remote.snapshot().waysides[0].program is not None
        # A reload drops the program through the real UI slot.
        state.loadDatabase(str(path))
        assert remote.snapshot().waysides[0].program is None
        state.loadProgram(str(plc))
        assert remote.snapshot().waysides[0].program is not None
        # Not in maintenance yet: refused on the Pi, and nothing is
        # held.
        with pytest.raises(InvalidInputError):
            remote.set_switch(territory.wayside_id, "15", "reverse")
        inputs = TrackControllerInputs(
            18000.1,
            ctc=CtcInputs(switch_commands={BlockRef("Red", "9"): "reverse"}),
        )
        relay.submit_step(
            step_message(7, 1, 0.1, 18000.1, inputs_to_wire(inputs))
        )
        until(lambda: len(replies) == 1)
        # Force an ACK snapshot without an extra core scan.
        remote.load_program(territory.wayside_id, plc.read_text(), plc.name)
        snapshot = remote.snapshot()
        assert snapshot.ticks == 1
        assert snapshot.waysides[0].report is not None
        assert snapshot.waysides[0].switch_requests
        # The CTC Office commands switch 9, so 15 may be set by hand. It
        # is
        # not replayed to a replaced Pi.
        remote.set_switch(territory.wayside_id, "15", "reverse")
        held = remote.snapshot().waysides[0].hand_switches
        assert {k.block_id: v for k, v in held.items()} == {"15": "reverse"}
        assert "set_switch" not in {
            frame["action"] for frame in relay._history}
        remote.set_switch(territory.wayside_id, "15", None)
        assert not remote.snapshot().waysides[0].hand_switches
        # A reset drops the programs, here and for a replaced Pi.
        remote.reset()
        assert remote.snapshot().waysides[0].program is None
        assert "load_program" not in {
            frame["action"] for frame in relay._history}
        assert not errors
    finally:
        state.close()
        relay.close()


def test_engineer_compound_action_precedes_queued_next_step(tmp_path):
    """Check engineer compound action precedes queued next step."""
    from train_ctrl.backend import ConsoleBackend

    relay, replies, events, views, errors = make_relay(tmp_path)
    fleet = RemoteTrainFleet(relay)
    sent = []
    original_write = relay.transport.write

    def observe(data):
        from common.hw_link import protocol as p

        sent.append(p.decode(p.unframe(data.rstrip(b"\n"))))
        original_write(data)

    relay.transport.write = observe
    try:
        relay.submit_step(request(1))
        until(lambda: "R1" in fleet)
        backend = ConsoleBackend(fleet=fleet)
        backend.select_operator(1)
        queued = []

        def next_tick(_identity, _reply):
            if not queued:
                queued.append(True)
                relay.submit_step(request(2))

        relay.completed.connect(next_tick)
        backend.commission_gains(120000, 8000)
        until(lambda: len(replies) == 2)
        step_index = next(
            i
            for i, item in enumerate(sent)
            if item["op"] == "STEP" and item["tick"] == 2
        )
        armed_index = next(
            i
            for i, item in enumerate(sent)
            if item.get("args", {}).get("field") == "armed"
        )
        assert armed_index < step_index
        preceding = [
            frame.get("args", {}).get("field") for frame in sent[:step_index]
        ]
        assert preceding[-4:] == ["kp", "ki", "integral", "armed"]
        from common.hw_link.cores import TrainCore

        local = TrainCore()
        local.step(request(1))
        local_backend = ConsoleBackend(fleet=local.fleet)
        local_backend.select_operator(1)
        local_backend.commission_gains(120000, 8000)
        import json

        expected = json.loads(json.dumps(local.step(request(2))))
        assert replies[-1]["outputs"] == expected
        local_backend._ui.stop()
        assert not errors
        backend._ui.stop()
    finally:
        relay.close()
