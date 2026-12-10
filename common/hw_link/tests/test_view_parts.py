"""A Track VIEW goes out a wayside a reply, so no reply builds the whole
thing.
"""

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
    """Create the Track Controller agent server for the test."""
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
    # HELLO started a session with an empty core; give it the
    # territories.
    server.core = loaded()
    return server


def step(tick):
    """Advance the fixture by one step."""
    return step_message(tick + 1, tick, 0.1, 18000 + tick / 10, inputs(tick))


def views(replies):
    """Return the view messages emitted by the test server."""
    return [r for r in replies if r["op"] == p.VIEW]


def test_parts_cover_the_snapshot(monkeypatch):
    """Check parts cover the snapshot."""
    core = loaded()
    full = unpack(core.view()["snapshot"])
    parts = [
        unpack(core.view_part(i)["snapshot"]) for i in range(len(WAYSIDES))
    ]
    assert core.view_part_count() == len(WAYSIDES) >= 2
    assert tuple(part.waysides[0] for part in parts) == full.waysides
    assert all(part.ticks == full.ticks and part.line ==
               full.line for part in parts)


def test_a_view_is_one_part_per_reply_at_the_same_rate(monkeypatch):
    """Check a view is one part per reply at the same rate."""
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
    """Provide the relay interface needed by the test."""
    def __init__(self):
        self.listeners = []
        # pylint: disable-next=invalid-name
        self.viewChanged = self

    def connect(self, listener):
        """Establish the test connection."""
        self.listeners.append(listener)


def test_the_host_assembles_the_parts_into_the_full_snapshot():
    """Check the host assembles the parts into the full snapshot."""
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
    """Check a part lost on the link leaves that wayside one view old.
    """
    from common.hw_link.remote_track import RemoteTrackController

    core = loaded()
    relay = Relay()
    remote = RemoteTrackController(relay)
    count = core.view_part_count()
    relay.listeners[0](core.view())  # a full VIEW, as an ACK carries
    old = remote.snapshot()
    relay.listeners[0](core.view_part(count - 1))  # the others never arrive
    assert remote.snapshot().waysides == old.waysides
