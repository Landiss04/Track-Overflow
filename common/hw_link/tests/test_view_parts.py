"""A Track VIEW goes out a wayside a reply, so no reply builds the whole thing."""

from common.hw_link import agent, protocol as p
from common.hw_link.agent import PiLinkServer
from common.hw_link.codec import unpack
from common.hw_link.tests.test_track_checkpoint_split import (
    WAYSIDES,
    inputs,
    loaded,
)
from utils.harness_protocol import step_message


def track_server(monkeypatch, clock):
    monkeypatch.setattr(agent.time, "monotonic", lambda: clock[0])
    server = PiLinkServer("track-controller-hw")
    server.handle(
        p.message(
            p.HELLO,
            1,
            module="track-controller-hw",
            session="test",
            protocol=p.VERSION,
            agent_version="test",
            agent_hash="test-hash",
        )
    )
    # HELLO started a session with an empty core; give it the territories.
    server.core = loaded()
    return server


def step(tick):
    return step_message(tick + 1, tick, 0.1, 18000 + tick / 10, inputs(tick))


def views(replies):
    return [r for r in replies if r["op"] == p.VIEW]


def test_parts_cover_the_snapshot(monkeypatch):
    core = loaded()
    full = unpack(core.view()["snapshot"])
    parts = [
        unpack(core.view_part(i)["snapshot"]) for i in range(len(WAYSIDES))
    ]
    assert core.view_part_count() == len(WAYSIDES) >= 2
    assert tuple(part.waysides[0] for part in parts) == full.waysides
    assert all(part.ticks == full.ticks and part.line == full.line for part in parts)


def test_a_view_is_one_part_per_reply_at_the_same_rate(monkeypatch):
    clock = [10.0]
    server = track_server(monkeypatch, clock)
    seen = []
    for tick in range(1, 4):
        clock[0] += 0.005
        seen += views(server.handle(step(tick)))
    assert [v["view"]["part"] for v in seen] == [
        [i, len(WAYSIDES)] for i in range(len(WAYSIDES))
    ]
    # Nothing more until the interval has passed again.
    clock[0] += 0.05
    assert not views(server.handle(step(4)))
    clock[0] += 0.2
    assert views(server.handle(step(5)))[0]["view"]["part"][0] == 0


class Relay:
    def __init__(self):
        self.listeners = []
        self.viewChanged = self

    def connect(self, listener):
        self.listeners.append(listener)


def test_the_host_assembles_the_parts_into_the_full_snapshot():
    from common.hw_link.remote_track import RemoteTrackController

    core = loaded()
    relay = Relay()
    remote = RemoteTrackController(relay)
    count = core.view_part_count()
    for index in range(count):
        before = remote.snapshot()
        relay.listeners[0](core.view_part(index))
        # The window sees nothing new until the last part is in.
        assert (remote.snapshot() is before) == (index < count - 1)
    assert remote.snapshot() == unpack(core.view()["snapshot"])


def test_a_part_lost_on_the_link_leaves_that_wayside_one_view_old():
    from common.hw_link.remote_track import RemoteTrackController

    core = loaded()
    relay = Relay()
    remote = RemoteTrackController(relay)
    count = core.view_part_count()
    relay.listeners[0](core.view())  # a full VIEW, as an ACK carries
    old = remote.snapshot()
    relay.listeners[0](core.view_part(count - 1))  # the others never arrive
    assert remote.snapshot().waysides == old.waysides
