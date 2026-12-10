"""A Track VIEW crosses the USB link compressed, and arrives as it was.
"""

import base64
import json
import zlib

import pytest

from common.hw_link import protocol as p
from common.hw_link.agent import PiLinkServer
from common.hw_link.codec import unpack
from common.hw_link.tests.test_compact_outputs import (
    SIX,
    local_step,
    six_waysides,
    territory,
)
from common.hw_link.tests.test_track_checkpoint_split import inputs, settled
from common.hw_link.tests.test_transports_recovery import until
from PySide6.QtCore import QEventLoop, QTimer
from utils.harness_protocol import step_message
from utils.starter_programs import starter_program


def test_a_view_comes_back_exactly():
    """Check a view comes back exactly."""
    from common.hw_link.codec import compress_view, expand_view

    core = six_waysides()
    for tick in range(1, 40):
        local_step(core, tick)
    for view in [core.view()] + [
        core.view_part(i) for i in range(core.view_part_count())
    ]:
        packed = compress_view(view)
        assert "snapshot" not in packed and "snapshot_z" in packed
        assert json.dumps(expand_view(packed)) == json.dumps(view)
        assert len(json.dumps(packed)) < len(json.dumps(view)) / 6


def test_a_view_without_a_track_snapshot_is_left_alone():
    """Check a view without a track snapshot is left alone."""
    from common.hw_link.codec import compress_view, expand_view

    for view in ({"trains": {"R1": {}}}, {}, None, "text", [1, 2]):
        assert compress_view(view) == view
        assert expand_view(view) == view


def test_a_snapshot_that_is_not_finite_is_refused_on_the_pi():
    """Check a snapshot that is not finite is refused on the Pi."""
    from common.hw_link.codec import compress_view

    with pytest.raises(ValueError):
        compress_view({"snapshot": {"speed": float("nan")}})


def pause(ms):
    """Hold execution at the synchronization point in the test."""
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def packed(snapshot):
    """Pack a fixture view for transmission."""
    return base64.b64encode(zlib.compress(
        json.dumps(snapshot).encode())).decode()


@pytest.mark.parametrize(
    "text",
    [
        "not base64 !!",
        base64.b64encode(b"not zlib").decode(),
        base64.b64encode(zlib.compress(b"{not json")).decode(),
        base64.b64encode(zlib.compress(b'{"a": 1}')[:-4]).decode(),
        base64.b64encode(zlib.compress(b"0" * 20_000_000)).decode(),
        7,
    ],
)
def test_a_damaged_or_oversized_snapshot_is_refused(text):
    """Check a damaged or oversized snapshot is refused."""
    from common.hw_link.codec import expand_view

    with pytest.raises(ValueError):
        expand_view({"snapshot_z": text})


def test_the_agent_sends_the_track_view_compressed():
    """Check the agent sends the track view compressed."""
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
    views = []
    for tick in range(1, 8):
        for reply in server.handle(
            step_message(tick + 1, tick, 0.1, 18000 + tick / 10, inputs(tick))
        ):
            if reply["op"] == p.VIEW:
                views.append(reply["view"])
    assert views, "a VIEW part should have been sent"
    assert all(
        "snapshot_z" in view and "snapshot" not in view for view in views
    )
    assert all(len(p.encode(p.message(p.VIEW, 1, 1, view=view)))
               < 5000 for view in views)


def test_the_relay_hands_the_window_the_same_snapshots_through_a_real_agent(
    tmp_path,
):
    """Check the relay hands the window the same snapshots through a
    real agent.
    """
    from common.hw_link.relay import HardwareRelay
    from common.hw_link.remote_track import RemoteTrackController
    from common.hw_link.transport import ProcessTransport

    transport = ProcessTransport(
        "track-controller-hw", tmp_path / "track.jsonl"
    )
    relay = HardwareRelay("track-controller-hw", transport)
    ready, replies, events, views = [], [], [], []
    relay.ready.connect(lambda: ready.append(True))
    relay.reply.connect(replies.append)
    relay.diagnosticEvent.connect(events.append)
    relay.viewChanged.connect(views.append)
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

        # The ACKs of the loads carry the whole snapshot.
        whole = [v for v in views if "snapshot" in v and "part" not in v]
        assert whole
        assert settled(unpack(whole[-1]["snapshot"])) == settled(
            unpack(local.view()["snapshot"])
        )

        # The periodic VIEW goes a wayside at a time, once 0.2 s have
        # passed.
        for tick in range(1, 60):
            relay.submit_step(
                step_message(
                    tick + 1, tick, 0.1, 18000 + tick / 10, inputs(tick)
                )
            )
            until(lambda: len(replies) == tick)
            pause(25)
            if len([v for v in views if "part" in v]
                   ) >= local.view_part_count():
                break
        parts = [v for v in views if "part" in v]
        assert len(parts) >= local.view_part_count()
        for part in parts[: local.view_part_count()]:
            index, count = part["part"]
            sent = unpack(part["snapshot"]).waysides[0]
            expected = local.controller.snapshot_part(index).waysides[0]
            # What never changes after the load is the bulk of a part.
            assert sent.territory == expected.territory
        assert not [e for e in events if "SKIPPED" in e or "bad compact" in e]
    finally:
        relay.close()
