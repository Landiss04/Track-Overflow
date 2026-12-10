"""CTC-1 Red review plans and sequential seeded scheduler snapshots.

Real schedule loading and AutoDispatcher transitions are exercised here.
World heads are seeded; these tests establish neither continuous travel
nor physics/separation acceptance. They check the reservation rule
``two-way-zone-direction-reservation`` as it stands since Landis's
2026-11-12 decisions: with Red's passing sidings on, the runs go out on
the main line and come back on the parallel track (72-76 beside 28-32,
67-71 beside 39-43), so the shared stretches are 9-27, 33-38 and 44-52;
the loop 53-66 is one way; a train claims only the next stretch; one-way
track takes no more trains than it holds a block apart; a turned train
waits a block short of the loop's end while a follower is in the stretch
outbound; and a returning train holds the yard stretch until retired.

Re-baselined for SCRUM-146: the earlier version asserted the superseded
single zone 9...52 and a wait at 65 for every follower.
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for folder in (ROOT, ROOT / "CTC-Office"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from common.harness.tests.test_review_scenarios import (  # noqa: E402
    review_schedule,
)
from ctc.model import StubCtcOffice  # noqa: E402
from ctc.schedule import parse_schedule  # noqa: E402
from ctc.scheduler import (  # noqa: E402
    Cancel,
    DONE,
    DWELLING,
    HELD,
    IN_YARD,
    Order,
    Progress,
    QUEUED,
    SIMULATION_START_S,
    TO_YARD,
    World,
)

ZONE = "9"


def _dispatcher(count):
    """Load the shared review schedule's Red half through the model."""
    red = next(
        line
        for line in review_schedule(count)["lines"]
        if line["line"] == "Red"
    )
    ctc = StubCtcOffice()
    ctc.load_schedule(parse_schedule({"time_unit": "s", "lines": [red]}))
    return ctc._auto


def _world(offset_s, orders, heads=None):
    """Create one ready Red snapshot with no train reported lost."""
    return World(
        now_s=SIMULATION_START_S + offset_s,
        ready_lines=frozenset({"Red"}),
        heads=dict(heads or {}),
        orders=dict(orders),
        lost=frozenset(),
    )


def _carry(orders, actions):
    """Apply returned dispatch actions to the next World's order map."""
    for action in actions:
        if isinstance(action, Order):
            orders[action.train_id] = action.block_id
        else:
            assert isinstance(action, Cancel)
            del orders[action.train_id]


def _where(auto, train_id):
    """A run's status, leg, place along its path and place to wait."""
    progress = auto.progress[train_id]
    return progress.status, progress.leg, progress.at, progress.wait


def _holders(auto):
    """The runs on, or sent on, a pass through zone 9."""
    return [
        plan.train_id
        for plan in auto.plans
        if auto._held_spans(plan, ZONE)
    ]


ZONES = {"9": (9, 27), "33": (33, 38), "44": (44, 52)}
SPANS = (("9", 0, 18), ("33", 24, 29), ("44", 35, 43),
         ("44", 58, 66), ("33", 72, 77), ("9", 83, 101))


def _blocks(first, last):
    """Block IDs from ``first`` to ``last``, either way, both included.
    """
    step = 1 if last >= first else -1
    return tuple(str(n) for n in range(first, last + step, step))


@pytest.mark.parametrize("count", [2, 3])
def test_review_red_plans_out_on_the_main_line_and_back_on_the_sidings(
        count):
    """Out 9...52 on the main line, round the loop one way, back on the
    parallel track: three short shared stretches."""
    auto = _dispatcher(count)
    assert [plan.train_id for plan in auto.plans] == [
        f"R{number}" for number in range(1, count + 1)
    ]
    assert [plan.departure_s for plan in auto.plans] == [
        SIMULATION_START_S + 180 * index for index in range(count)
    ]
    assert auto.zones["Red"] == {
        str(block): zone
        for zone, (first, last) in ZONES.items()
        for block in range(first, last + 1)
    }
    for plan in auto.plans:
        assert plan.path == (
            _blocks(9, 66) + _blocks(52, 44) + _blocks(67, 71)
            + _blocks(38, 33) + _blocks(72, 76) + _blocks(27, 9))
        assert plan.stop_indexes == (7,)
        assert plan.path[7] == plan.stops[0].block_id == "16"
        assert plan.yard_index == 101
        assert plan.path[101] == plan.yard_block_id == "9"
        assert auto._spans[plan.train_id] == SPANS


@pytest.mark.parametrize("count", [2, 3])
def test_review_red_trains_go_out_as_far_as_there_is_room(count):
    """Due runs go out while the one-way track past the first stretch
    (28-32) has room: two, a block apart. Each claims only its next
    stretch on the way round."""
    auto = _dispatcher(count)
    lead = auto.plans[0]
    orders = {}

    actions = auto.step(_world(400, orders))
    assert actions == [
        Order(plan.train_id, "Red", "16", plan.stops[0].due_s)
        for plan in auto.plans[:2]
    ]
    _carry(orders, actions)
    assert _holders(auto) == ["R1", "R2"]
    if count == 3:
        assert auto.progress["R3"] == Progress(HELD, leg=0, at=-1)

    actions = auto.step(_world(401, orders, {"R1": "16"}))
    assert actions == []
    assert auto.progress["R1"] == Progress(
        DWELLING, leg=0, dwell_until_s=SIMULATION_START_S + 446, at=7
    )

    # Dwell up: on to the yard, through 33-38, no further than 42, the
    # one-way track a block short of 44-52.
    actions = auto.step(_world(446, orders, {"R1": "16", "R2": "12"}))
    assert actions == [Order("R1", "Red", "9", lead.stops[0].due_s + 45)]
    _carry(orders, actions)
    assert _where(auto, "R1") == (TO_YARD, 1, 7, lead.path.index("42"))
    assert auto.hold_at("R1") == "42"

    # At 42: 44-52 next, and on round the loop to 65, a block short of
    # its end. R1 is off 28-32, so with three runs R3 now goes out.
    actions = auto.step(_world(447, orders, {"R1": "42", "R2": "16"}))
    assert actions == ([Order("R3", "Red", "16", auto.plans[2].stops[0].due_s)]
                       if count == 3 else [])
    _carry(orders, actions)
    assert _where(auto, "R1") == (TO_YARD, 1, lead.path.index("42"),
                                  lead.path.index("65"))

    # At 65 with no train in 44-52 outbound: back through it and onto
    # the siding, to 70, short of 33-38.
    actions = auto.step(_world(448, orders, {"R1": "65", "R2": "16"}))
    assert actions == []
    assert _where(auto, "R1") == (TO_YARD, 1, lead.path.index("65"),
                                  lead.path.index("70"))
    assert auto.hold_at("R1") == "70"


def test_review_red_turned_train_waits_while_a_follower_goes_out():
    """R1 at the loop's end waits while R2 is in 44-52 outbound, then
    comes back once R2 is round. R3's way out starts with another
    stretch (9-27), so it still goes out."""
    auto = _dispatcher(3)
    lead = auto.plans[0]
    wait = lead.path.index("65")
    auto.progress["R1"] = Progress(TO_YARD, leg=1, at=33, wait=wait)
    auto.progress["R2"] = Progress(TO_YARD, leg=1, at=33, wait=wait)
    orders = {"R1": "9", "R2": "9"}

    actions = auto.step(_world(500, orders, {"R1": "65", "R2": "45"}))
    assert actions == [
        Order("R3", "Red", "16", auto.plans[2].stops[0].due_s)
    ]
    assert _where(auto, "R1") == (HELD, 1, wait, wait)
    assert auto._waiting_span(lead) == ("44", 58, 66)

    # R2 is round the loop behind it: R1 comes back.
    actions = auto.step(_world(501, orders, {"R1": "65", "R2": "64"}))
    assert actions == []
    assert _where(auto, "R1") == (TO_YARD, 1, wait, lead.path.index("70"))
    assert auto._waiting_span(lead) is None


def test_review_red_yard_block_held_until_retired():
    """A returning train holds zone 9 inbound until it is back in the
    yard; only then does the next run go out."""
    auto = _dispatcher(2)
    lead, follower = auto.plans
    auto.progress["R1"] = Progress(TO_YARD, leg=1, at=lead.yard_index)
    orders = {"R1": "9"}
    actions = auto.step(_world(400, orders, {"R1": "9"}))
    assert actions == []
    assert auto.progress["R2"] == Progress(HELD, leg=0, at=-1)
    assert _holders(auto) == ["R1"]

    # Its block clears without a lost report: done, and R2 goes out.
    actions = auto.step(_world(401, orders))
    assert actions == [
        Cancel("R1"),
        Order("R2", "Red", "16", follower.stops[0].due_s),
    ]
    assert auto.progress["R1"] == Progress(DONE, leg=1, at=lead.yard_index)
    assert auto.progress["R2"] == Progress(IN_YARD, leg=0, at=-1)
    assert QUEUED not in {p.status for p in auto.progress.values()}
