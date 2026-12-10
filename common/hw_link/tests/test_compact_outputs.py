"""A Track step's block reports cross the USB link as columns, and
arrive as they were.
"""

import copy
import json
from pathlib import Path

import pytest

from common.hw_link import protocol as p
from common.hw_link.agent import PiLinkServer
from common.hw_link.cores import TrackCore
from common.hw_link.tests.test_track_checkpoint_split import inputs
from common.hw_link.tests.test_transports_recovery import until
from track_ctrl_hw.territory import load_territory_file
from track_ctrl_hw.wire import territory_to_wire
from utils.harness_protocol import step_message
from utils.starter_programs import starter_program

DATA = Path(__file__).resolve().parents[3] / \
            "TrackCtrlHw" / "data" / "waysides"
SIX = [(line, n) for line in ("Green", "Red") for n in (1, 2, 3)]


def territory(line, number):
    """Build the territory used by the controller fixture."""
    return load_territory_file(
        DATA / f"{line.lower()}_wayside_{number}_integration_test.json")


def six_waysides():
    """A Track core with all six waysides and the starter programs."""
    core = TrackCore()
    for line, number in SIX:
        loaded = territory(line, number)
        core.action("load_territory", {"territory": territory_to_wire(loaded)})
        source, name = starter_program(line, number)
        core.action(
            "load_program",
            {
                "wayside_id": loaded.wayside_id,
                "source": source,
                "file_name": name,
            },
        )
    return core


def local_step(core, tick):
    """Run a local controller step for comparison."""
    return core.step(
        {"dt": 0.1, "sim_time_s": 18000 + tick / 10, "inputs": inputs(tick)}
    )


def block(number, occupied=False, **more):
    """Return the requested block from the fixture."""
    entry = {
        "block": {"line": "Green", "section": "A", "block_id": str(number)},
        "occupied": occupied,
        "switch_position": None,
        "crossing_active": None,
        "signal_aspect": None,
    }
    entry.update(more)
    return entry


def outputs_with(blocks):
    """Build an output response with the supplied data."""
    return {"ctc_reports": [
        {"wayside_id": "Green-1", "blocks": blocks}], "other": 1}


def test_the_real_six_wayside_outputs_come_back_exactly():
    """Check the real six wayside outputs come back exactly."""
    from common.hw_link.codec import compact_reports, expand_reports

    core = six_waysides()
    for tick in range(1, 121):
        out = local_step(core, tick)
        before = copy.deepcopy(out)
        packed = compact_reports(out)
        assert (
            out == before
        ), "compacting must not touch what the core returned"
        # The same dicts in the same order, not only equal ones.
        assert json.dumps(expand_reports(packed)) == json.dumps(out)
    # The reports were 93% of the reply; the rest is the Track Model's
    # commands.
    assert (
        len(json.dumps(packed["ctc_reports"]))
        < len(json.dumps(out["ctc_reports"])) / 8
    )
    assert len(json.dumps(packed)) < len(json.dumps(out)) / 5


def test_the_agent_sends_the_blocks_as_columns():
    """Check the agent sends the blocks as columns."""
    server = PiLinkServer("track-controller-hw")
    server.handle(
        p.message(
            p.HELLO,
            1,
            module="track-controller-hw",
            session="s",
            protocol=p.VERSION,
            agent_version="test",
            agent_hash="test-hash",
        )
    )
    server.core = six_waysides()
    request = step_message(2, 1, 0.1, 18000.1, inputs(1))
    reply = next(r for r in server.handle(request) if r["op"] == "OUTPUTS")
    blocks = reply["outputs"]["ctc_reports"][0]["blocks"]
    assert isinstance(blocks, dict), "the blocks should be columns on the link"
    assert len(p.encode(reply)) < 6000


def test_a_wayside_in_an_unusual_shape_is_left_as_it_is():
    """Check a wayside in an unusual shape is left as it is."""
    from common.hw_link.codec import compact_reports, expand_reports

    odd = [
        outputs_with([]),
        outputs_with("not a list"),
        outputs_with([block(1), {"block": {"line": "Green"}}]),
        outputs_with([block(1, extra=True)]),
        outputs_with([block(1, occupied=[1])]),
        {"ctc_reports": "none"},
        {"no_reports": True},
        [1, 2, 3],
    ]
    for outputs in odd:
        assert compact_reports(outputs) == outputs
        assert expand_reports(compact_reports(outputs)) == outputs


def test_a_one_is_not_a_true():
    """Check a one is not a true."""
    from common.hw_link.codec import compact_reports, expand_reports

    # A True equals a 1, so runs could join them and lose which it was:
    # a
    # column that mixes the two is not compacted at all.
    mixed = outputs_with(
        [
            block(1, occupied=True),
            block(2, occupied=1),
            block(3, occupied=True),
        ]
    )
    assert compact_reports(mixed) == mixed
    assert json.dumps(expand_reports(compact_reports(mixed))) == json.dumps(
        mixed
    )

    # One type throughout compacts, and keeps that type.
    ints = outputs_with([block(1, occupied=1), block(
        2, occupied=1), block(3, occupied=0)])
    packed = compact_reports(ints)
    assert packed["ctc_reports"][0]["blocks"]["occupied"] == [[1, 2], [0, 1]]
    assert json.dumps(expand_reports(packed)) == json.dumps(ints)


@pytest.mark.parametrize(
    "damage",
    [
        lambda c: c.update(n=c["n"] + 1),
        lambda c: c.update(block_id=c["block_id"][:-1]),
        lambda c: c.update(occupied=[[False, 0]]),
        lambda c: c.update(occupied=[[False, 1]]),
        lambda c: c.pop("section"),
    ],
)
def test_a_damaged_column_list_is_refused(damage):
    """Check a damaged column list is refused."""
    from common.hw_link.codec import compact_reports, expand_reports

    packed = compact_reports(outputs_with(
        [block(1), block(2, True), block(3)]))
    damage(packed["ctc_reports"][0]["blocks"])
    with pytest.raises((ValueError, KeyError, TypeError)):
        expand_reports(packed)


def test_the_relay_hands_the_harness_the_same_outputs_through_a_real_agent(
    tmp_path,
):
    """Check the relay hands the harness the same outputs through a real
    agent.
    """
    from common.hw_link.relay import HardwareRelay
    from common.hw_link.remote_track import RemoteTrackController
    from common.hw_link.transport import ProcessTransport

    transport = ProcessTransport(
        "track-controller-hw", tmp_path / "track.jsonl"
    )
    relay = HardwareRelay("track-controller-hw", transport)
    ready, replies, events = [], [], []
    relay.ready.connect(lambda: ready.append(True))
    relay.reply.connect(replies.append)
    relay.diagnosticEvent.connect(events.append)
    relay.start()
    try:
        until(lambda: bool(ready))
        remote = RemoteTrackController(relay)
        for line, number in SIX:
            loaded = territory(line, number)
            remote.load_territory(loaded)
            source, name = starter_program(line, number)
            remote.load_program(loaded.wayside_id, source, name)
        local = six_waysides()
        for tick in range(1, 6):
            relay.submit_step(
                step_message(
                    tick + 1, tick, 0.1, 18000 + tick / 10, inputs(tick)
                )
            )
            until(lambda: len(replies) == tick)
            expected = json.loads(json.dumps(local_step(local, tick)))
            assert replies[-1]["outputs"] == expected
            assert isinstance(replies[-1]["outputs"]
                              ["ctc_reports"][0]["blocks"], list)
        assert not [e for e in events if "SKIPPED" in e or "bad compact" in e]
    finally:
        relay.close()


def test_the_core_step_metric_does_not_count_compacting_the_reply(monkeypatch):
    """Check the core step metric does not count compacting the reply.
    """
    from common.hw_link import agent
    import time

    def slow_compact(outputs):
        time.sleep(0.03)
        return outputs

    monkeypatch.setattr(agent, "compact_reports", slow_compact)
    server = PiLinkServer("track-controller-hw")
    server.handle(
        p.message(
            p.HELLO,
            1,
            module="track-controller-hw",
            session="s",
            protocol=p.VERSION,
            agent_version="test",
            agent_hash="test-hash",
        )
    )
    reply = next(
        r
        for r in server.handle(step_message(2, 1, 0.1, 18000.1, inputs(1)))
        if r["op"] == "OUTPUTS"
    )
    metrics = reply["metrics"]
    assert metrics["compact_s"] >= 0.03
    assert metrics["core_step_s"] < 0.02, "compacting is not the core step"


def track_server():
    """Create the Track Controller agent server for the test."""
    server = PiLinkServer("track-controller-hw")
    server.handle(
        p.message(
            p.HELLO,
            1,
            module="track-controller-hw",
            session="s",
            protocol=p.VERSION,
            agent_version="test",
            agent_hash="test-hash",
        )
    )
    server.core = six_waysides()
    return server


def test_the_agent_notes_when_a_step_repeats_the_last_steps_inputs():
    """Check the agent notes when a step repeats the last steps inputs.
    """
    server = track_server()
    same = []
    # inputs(tick) moves its occupancy and closure every few ticks.
    for tick in (1, 2, 3, 3, 3, 4, 4):
        request = step_message(
            tick + 10 * len(same), tick, 0.1, 18000 + len(same), inputs(tick)
        )
        server.handle(request)
        same.append(server.inputs_same)
    # The first step has nothing before it; a step whose inputs equal
    # the one
    # before is a repeat, whatever time the step carries.
    assert same[0] is False
    assert same[3] is True and same[4] is True and same[6] is True


def test_the_step_cost_line_counts_the_repeats():
    """Check the step cost line counts the repeats."""
    import types
    from common.hw_link.agent import _StepTally

    tally = _StepTally()
    for same in (True, True, False, True):
        server = types.SimpleNamespace(
            journal_s=0,
            checkpoint_s=0,
            disk_wait_s=0,
            decode_s=0,
            inputs_same=same,
        )
        tally.add(0.007, 0.0, {"metrics": {}}, server)
    assert "inputs_same=3/4" in tally.line()


def test_a_train_agent_does_not_count_repeats():
    """Check a train agent does not count repeats."""
    server = PiLinkServer("train-controller-hw")
    assert server.inputs_same is False
