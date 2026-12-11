"""Tests for authority as a count of blocks (D013) and how the CTC
Office shortens it for what lies ahead.

Run from ``CTC-Office`` with ``python -m unittest discover tests``.
"""

from __future__ import annotations

import json
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ctc.interface import (  # noqa: E402
    CtcInputs,
    SwitchReport,
    TrainAuthority,
)
from ctc import routing  # noqa: E402
from ctc.model import StubCtcOffice, UnsafeActionError  # noqa: E402
from ctc.routing import (  # noqa: E402
    TrackGraph,
    authority,
    first_reversal,
    reversing_route,
)
from ctc.track_layout import Line, load_layout, load_line  # noqa: E402
from tests.occupancy import (  # noqa: E402
    DT_S,
    At,
    at,
    own_block,
    ready_office,
    step_at,
)

_LAYOUT = load_layout()
_GREEN = TrackGraph(_LAYOUT["Green"])
_RED = TrackGraph(_LAYOUT["Red"])
# Green 30 to 37: ascending blocks with no switch between them.
_GREEN_30_TO_37 = tuple(str(n) for n in range(30, 38))


def _train(train_id: str, block_id: str, line: str = "Green") -> At:
    return at(train_id, block_id, line)


def _authority(ctc: StubCtcOffice, train_id: str = "T1") -> TrainAuthority:
    (found,) = [a for a in ctc.snapshot().authorities
                if a.train_id == train_id]
    return found


class TrackGraphTest(unittest.TestCase):
    """Connections read from the layout files."""

    def test_neighbouring_blocks_are_joined(self) -> None:
        """Check neighbouring blocks are joined."""
        self.assertEqual(_GREEN.neighbors("5"), ("4", "6"))

    def test_switches_join_their_connections(self) -> None:
        """Check switches join their connections."""
        self.assertEqual(_GREEN.neighbors("13"), ("1", "12", "14"))
        self.assertEqual(_GREEN.neighbors("28"), ("27", "29", "150"))
        self.assertEqual(_RED.neighbors("27"), ("26", "28", "76"))

    def test_far_ends_of_switches_are_not_joined(self) -> None:
        # Green 100 joins 85 and 101 joins 77; they are not neighbours.
        """Check far ends of switches are not joined."""
        self.assertEqual(_GREEN.neighbors("100"), ("85", "99"))
        self.assertEqual(_GREEN.neighbors("101"), ("77", "102"))
        self.assertEqual(_RED.neighbors("66"), ("52", "65"))
        self.assertEqual(_RED.neighbors("67"), ("44", "68"))
        self.assertEqual(_RED.neighbors("71"), ("38", "70"))
        self.assertEqual(_RED.neighbors("72"), ("33", "73"))

    def test_yard_connections_are_left_out(self) -> None:
        """Check yard connections are left out."""
        self.assertEqual(_GREEN.neighbors("57"), ("56", "58"))
        self.assertEqual(_GREEN.neighbors("63"), ("62", "64"))

    def test_switch_positions(self) -> None:
        """Check switch positions."""
        normal, reverse = _GREEN.leg("12", "13"), _GREEN.leg("1", "13")
        assert normal is not None and reverse is not None
        self.assertEqual((normal.switch_id, normal.position),
                         ("12", "normal"))
        self.assertEqual((reverse.switch_id, reverse.position),
                         ("12", "reverse"))
        self.assertIsNone(_GREEN.leg("5", "6"))

    def test_a_route_never_turns_back_through_a_switch(self) -> None:
        # 12 -> 13 -> 1 would be shorter, but a train cannot pass from
        # one connection of switch 12 into the other.
        """Check a route never turns back through a switch."""
        route = _GREEN.route("12", "1")
        assert route is not None
        self.assertEqual(route[:3], ("12", "11", "10"))
        self.assertEqual(route[-1], "1")


def _line_from(blocks: list[dict]) -> Line:
    """A line read from a layout file holding ``blocks``."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "line.json"
        path.write_text(json.dumps({"line": "Test", "blocks": [
            {"block_number": n, "section": "A", "length_m": 100,
             "speed_limit_kmh": 50, **extra}
            for n, extra in blocks]}), encoding="utf-8")
        return load_line("Test", path)


class RouteCacheTest(unittest.TestCase):
    """A graph remembers the routes it found (issue #66): the same
    question gets the same answer as a search would give, whatever was
    asked in between, and nothing a caller does afterwards changes
    it."""

    def _questions(self, graph: TrackGraph, line: str, count: int,
                   seed: int) -> list[tuple]:
        # Starts, destinations, blocks to avoid and where the train came
        # from, drawn at random with a fixed seed; many asked twice.
        rng = random.Random(seed)
        blocks = [b.block_id for b in _LAYOUT[line].blocks]
        asked = []
        for _ in range(count):
            start = rng.choice(blocks)
            came_from = rng.choice([None, *graph.neighbors(start)])
            avoid = rng.sample(blocks, rng.randrange(0, 8))
            asked.append((start, rng.choice(blocks), avoid, came_from))
        return asked + rng.sample(asked, count // 2)

    def test_the_same_answer_as_a_search(self) -> None:
        """Check the same answer as a search."""
        for line in ("Green", "Red"):
            cached = TrackGraph(_LAYOUT[line])
            fresh = TrackGraph(_LAYOUT[line])
            for start, end, avoid, came_from in self._questions(
                    cached, line, 2000, seed=66):
                with self.subTest(line=line, start=start, end=end,
                                  avoid=avoid, came_from=came_from):
                    self.assertEqual(
                        cached.route(start, end, avoid, came_from),
                        fresh._search(start, end, frozenset(avoid),
                                      came_from))

    def test_avoid_changed_after_asking(self) -> None:
        # The set the caller passed is not what is remembered.
        """Check avoid changed after asking."""
        graph = TrackGraph(_LAYOUT["Green"])
        avoid = {"36"}
        self.assertIsNone(graph.route("30", "37", avoid))
        avoid.clear()
        self.assertEqual(graph.route("30", "37", avoid), _GREEN_30_TO_37)
        avoid.add("36")
        self.assertIsNone(graph.route("30", "37", avoid))

    def test_every_argument_is_part_of_the_question(self) -> None:
        # Same start, destination and avoid: came_from alone decides.
        # Red 31 to 30 having come from 32 is one block on; having come
        # from 30 it is the long way round the loop.
        """Check every argument is part of the question."""
        graph = TrackGraph(_LAYOUT["Red"])
        on = graph.route("31", "30", came_from="32")
        back = graph.route("31", "30", came_from="30")
        self.assertEqual(on, ("31", "30"))
        self.assertGreater(len(back), 2)
        self.assertEqual(graph.route("31", "30", came_from="32"), on)

    def test_it_forgets_when_full(self) -> None:
        """Check it forgets when full."""
        graph = TrackGraph(_LAYOUT["Green"])
        fresh = TrackGraph(_LAYOUT["Green"])
        with mock.patch.object(routing, "ROUTE_CACHE_SIZE", 16):
            for start, end, avoid, came_from in self._questions(
                    graph, "Green", 200, seed=7):
                self.assertEqual(
                    graph.route(start, end, avoid, came_from),
                    fresh._search(start, end, frozenset(avoid),
                                  came_from))
                self.assertLessEqual(len(graph._routes), 16)

    def test_neighbors_in_file_order(self) -> None:
        """Check neighbors in file order."""
        for line in ("Green", "Red"):
            graph = TrackGraph(_LAYOUT[line])
            order = [b.block_id for b in _LAYOUT[line].blocks]
            for block_id in order:
                self.assertEqual(
                    graph.neighbors(block_id),
                    tuple(sorted(graph._neighbors[block_id],
                                 key=order.index)))


class NextBlocksTest(unittest.TestCase):
    """``next_blocks`` in the layout files."""

    def test_read_with_the_yard_apart(self) -> None:
        """Check read with the yard apart."""
        line = _line_from([(1, {"next_blocks": [2]}),
                           (2, {"next_blocks": [3, "yard"]}),
                           (3, {"next_blocks": []})])
        first, second, _ = line.blocks
        self.assertEqual(first.next_blocks, ("2",))
        self.assertEqual((second.next_blocks, second.to_yard),
                         (("3",), True))

    def test_only_listed_moves_are_run(self) -> None:
        """Check only listed moves are run."""
        graph = TrackGraph(_line_from([(1, {"next_blocks": [2]}),
                                       (2, {"next_blocks": [3]}),
                                       (3, {"next_blocks": []})]))
        self.assertEqual(graph.route("1", "3"), ("1", "2", "3"))
        self.assertIsNone(graph.route("3", "1"))

    def test_without_next_blocks_both_ways(self) -> None:
        """Check without next blocks both ways."""
        graph = TrackGraph(_line_from([(1, {}), (2, {}), (3, {})]))
        self.assertEqual(graph.route("3", "1"), ("3", "2", "1"))

    def test_a_next_block_the_layout_does_not_join_is_refused(self) -> None:
        """Check a next block the layout does not join is refused."""
        line = _line_from([(1, {"next_blocks": [3]}), (2, {}), (3, {})])
        with self.assertRaisesRegex(ValueError, "does not join"):
            TrackGraph(line)


class DirectionTest(unittest.TestCase):
    """Direction of travel from the layout files."""

    def test_switch_far_blocks_join_at_the_right_end(self) -> None:
        # Green 1 joins 13 where 12 does: 13's low end.
        """Check switch far blocks join at the right end."""
        self.assertEqual(_GREEN.end("13", "1"), "low")
        self.assertEqual(_GREEN.end("13", "12"), "low")
        self.assertEqual(_GREEN.end("28", "150"), "high")
        self.assertEqual(_GREEN.end("100", "85"), "high")
        self.assertEqual(_GREEN.end("101", "77"), "low")

    def test_one_way_blocks_run_one_way(self) -> None:
        # A to C run 12 -> 1 only, then on to 13.
        """Check one way blocks run one way."""
        self.assertTrue(_GREEN.can_run("2", "1"))
        self.assertFalse(_GREEN.can_run("1", "2"))
        self.assertTrue(_GREEN.can_run("1", "13"))
        self.assertFalse(_GREEN.can_run("13", "1"))
        # Q runs into N at 85, never the other way.
        self.assertTrue(_GREEN.can_run("100", "85"))
        self.assertFalse(_GREEN.can_run("85", "100"))
        # D to F run both ways.
        self.assertTrue(_GREEN.can_run("20", "21"))
        self.assertTrue(_GREEN.can_run("21", "20"))

    def test_the_green_loop(self) -> None:
        """Check the green loop."""
        route = _GREEN.route("63", "62")
        assert route is not None
        expected = [*range(63, 101), *range(85, 76, -1), *range(101, 151),
                    *range(28, 12, -1), *range(12, 0, -1),
                    *range(13, 63)]
        self.assertEqual(route, tuple(str(n) for n in expected))

    def test_no_way_back_against_one_way_track(self) -> None:
        # Green 1 to 6 runs all the way round, not 1 -> 2 -> ... 6.
        """Check no way back against one way track."""
        route = _GREEN.route("1", "6")
        assert route is not None
        self.assertEqual(route[:2], ("1", "13"))
        self.assertGreater(len(route), 150)

    def test_red_runs_both_ways(self) -> None:
        """Check red runs both ways."""
        self.assertEqual(_RED.route("5", "3"), ("5", "4", "3"))
        self.assertEqual(_RED.route("3", "5"), ("3", "4", "5"))


class CountTest(unittest.TestCase):
    """``ctc.routing.authority`` on its own."""

    def test_counts_the_blocks_ahead_to_the_destination(self) -> None:
        """Check counts the blocks ahead to the destination."""
        limit = authority(_GREEN, "30", "37", {}, {})
        self.assertEqual((limit.blocks, limit.end_block_id, limit.reason),
                         (7, "37", "destination"))

    def test_zero_at_the_destination(self) -> None:
        """Check zero at the destination."""
        limit = authority(_GREEN, "37", "37", {}, {})
        self.assertEqual((limit.blocks, limit.end_block_id), (0, "37"))

    def test_carries_the_route_it_counted_along(self) -> None:
        """Check carries the route it counted along."""
        limit = authority(_GREEN, "30", "37", {"32": "occupied"}, {})
        self.assertEqual(limit.route, _GREEN_30_TO_37)
        self.assertEqual(authority(_GREEN, "30", "37", {}, {}).route,
                         _GREEN_30_TO_37)

    def test_stops_before_an_obstruction(self) -> None:
        # A closed block: up to the block before it.
        """Check stops before an obstruction."""
        limit = authority(_GREEN, "30", "37", {"32": "closed"}, {})
        self.assertEqual((limit.blocks, limit.end_block_id, limit.reason,
                          limit.at), (1, "31", "closed", "32"))

    def test_one_empty_block_before_an_occupied_one(self) -> None:
        # A train (or a failure) in 33: up to 31, leaving 32 empty.
        """Check one empty block before an occupied one."""
        limit = authority(_GREEN, "30", "37", {"33": "occupied"}, {})
        self.assertEqual((limit.blocks, limit.end_block_id, limit.reason,
                          limit.at), (1, "31", "occupied", "33"))
        # In 32, two ahead: none.
        limit = authority(_GREEN, "30", "37", {"32": "occupied"}, {})
        self.assertEqual((limit.blocks, limit.end_block_id), (0, "30"))

    def test_own_block_is_not_an_obstruction(self) -> None:
        """Check own block is not an obstruction."""
        limit = authority(_GREEN, "30", "37", {"30": "occupied"}, {})
        self.assertEqual(limit.blocks, 7)

    def test_stops_before_a_switch_not_set_for_the_route(self) -> None:
        # Green 26 to 30 runs 28 -> 29: switch 28's normal connection.
        # Block 28 holds the points, and a train on it locks the
        # switch, so the count ends a block short of it, at 27.
        """Check stops before a switch not set for the route."""
        for switches in ({}, {"28": "reverse"}):
            with self.subTest(switches=switches):
                limit = authority(_GREEN, "26", "30", {}, switches)
                self.assertEqual((limit.blocks, limit.end_block_id,
                                  limit.reason, limit.at),
                                 (1, "27", "switch", "28"))
        limit = authority(_GREEN, "26", "30", {}, {"28": "normal"})
        self.assertEqual((limit.blocks, limit.reason), (4, "destination"))

    def test_never_ends_on_a_block_that_locks_the_switch(self) -> None:
        # A train standing on the block a switch is listed on, or on
        # its points block, locks it: authorized there with the switch
        # set against it, it would wait for a switch that can no longer
        # move (the Green 76 and Red 16 lockups of 2026-11-09).
        """Check never ends on a block that locks the switch."""
        red = TrackGraph(_LAYOUT["Red"])
        for graph, start, destination, switches, expected in (
                # Green 76 is listed on 76; its points are on 77.
                (_GREEN, "73", "80", {"76": "reverse"}, (2, "75")),
                (_GREEN, "76", "80", {"76": "reverse"}, (0, "76")),
                # Back in by 78 -> 77 -> 101, off the points block.
                (_GREEN, "80", "102", {"76": "normal"}, (2, "78")),
                # Red 15 is listed on 15; its points are on 16.
                (red, "12", "17", {"15": "reverse"}, (2, "14")),
                (red, "19", "14", {"15": "reverse"}, (2, "17")),
                (red, "19", "1", {"15": "normal"}, (2, "17")),
                # From 1, neither the listed block nor the points.
                (red, "3", "17", {"15": "normal"}, (2, "1"))):
            with self.subTest(start=start, destination=destination):
                limit = authority(graph, start, destination, {}, switches)
                (switch,) = switches
                self.assertEqual(
                    (limit.blocks, limit.end_block_id, limit.reason,
                     limit.at), (*expected, "switch", switch))

    def test_other_stops_never_leave_it_on_a_locking_block(self) -> None:
        # SCRUM-140: the switch is checked before any other reason in
        # each step, so an occupied, closed, reserved or no longer
        # granted block just past the switch still ends the count off
        # its locking blocks (Green 76 and 77), at 75.
        """Check other stops never leave it on a locking block."""
        for obstructions, reserved, keep in (
                ({"77": "occupied"}, {}, None),
                ({"77": "closed"}, {}, None),
                ({"78": "occupied"}, {}, None),
                ({}, {"77": "T9"}, None),
                ({}, {}, ("73", "74", "75", "76"))):
            with self.subTest(obstructions=obstructions, reserved=reserved,
                              keep=keep):
                limit = authority(_GREEN, "73", "80", obstructions,
                                  {"76": "reverse"}, reserved, keep)
                self.assertEqual(limit.end_block_id, "75")
                self.assertNotIn(limit.end_block_id,
                                 _GREEN.locking_blocks("76"))


class GapTest(unittest.TestCase):
    """No authority ends next to another train's block or authority:
    the waysides would hold both trains (Landis 2026-10-28)."""

    def test_no_move_into_the_one_empty_block(self) -> None:
        # Landis's example: 30 and 32 occupied, 31 empty. The train in
        # 30 may not take 31, next to 32.
        """Check no move into the one empty block."""
        limit = authority(_GREEN, "30", "37", {"32": "occupied"}, {})
        self.assertEqual((limit.blocks, limit.end_block_id, limit.reason,
                          limit.at), (0, "30", "occupied", "32"))

    def test_not_next_to_a_train_past_the_destination(self) -> None:
        """Check not next to a train past the destination."""
        limit = authority(_GREEN, "30", "37", {"38": "occupied"}, {})
        self.assertEqual((limit.blocks, limit.end_block_id, limit.at),
                         (6, "36", "38"))

    def test_not_next_to_a_train_on_a_switchs_other_leg(self) -> None:
        # 28 joins 27, 29 and 150: a train in 150 is next to 28 though
        # the route runs 27 to 28 to 29.
        """Check not next to a train on a switchs other leg."""
        for obstructions, reserved, reason, held_by in (
                ({"150": "occupied"}, {}, "occupied", ""),
                ({}, {"150": "T9"}, "reserved", "T9")):
            with self.subTest(reason=reason):
                limit = authority(_GREEN, "26", "28", obstructions,
                                  {"28": "normal"}, reserved)
                self.assertEqual(
                    (limit.blocks, limit.end_block_id, limit.reason,
                     limit.at, limit.held_by),
                    (1, "27", reason, "150", held_by))

    def test_not_next_to_a_train_beyond_a_switch_set_against(self) -> None:
        # CTC-3: switch 76 reversed joins 77 to 101, not 76. A train
        # on 77 is still next to 76, so the follower on 75 waits there
        # (Landis and Harry Tye 2026-10-28).
        """Check not next to a train beyond a switch set against."""
        limit = authority(_GREEN, "75", "85", {"77": "occupied"},
                          {"76": "reverse"})
        self.assertEqual((limit.blocks, limit.end_block_id), (0, "75"))
        # With 77 clear, the count still stops short of the switch, and
        # of block 76, from which the train would lock it.
        limit = authority(_GREEN, "75", "85", {}, {"76": "reverse"})
        self.assertEqual((limit.blocks, limit.end_block_id, limit.reason,
                          limit.at), (0, "75", "switch", "76"))

    def test_a_closed_block_ahead_needs_no_gap(self) -> None:
        # Only trains hold each other; a closed block holds no one.
        """Check a closed block ahead needs no gap."""
        limit = authority(_GREEN, "30", "37", {"33": "closed"}, {})
        self.assertEqual((limit.blocks, limit.end_block_id), (2, "32"))


class StubAuthorityTest(unittest.TestCase):
    """The stub recomputes authority from the reports every step."""

    def test_a_train_ahead_shortens_authority_until_it_moves(self) -> None:
        """Check a train ahead shortens authority until it moves."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "37")
        # T2 in 33: T1 may run to 31, one empty block short of it.
        out = step_at(ctc, _train("T1", "30"), _train("T2", "33"))
        suggestion = own_block(out.track_controller.suggestions)
        self.assertEqual(suggestion.authority_blocks, 1)
        self.assertEqual(_authority(ctc), TrainAuthority(
            "T1", "Green", 1, "31", "occupied", "33", _GREEN_30_TO_37))
        # T2 moves on to 38, just past the destination: T1 may not
        # end in 37, next to it (Landis 2026-10-28).
        out = step_at(ctc, _train("T1", "30"), _train("T2", "38"))
        self.assertEqual(
            own_block(out.track_controller.suggestions).authority_blocks,
            6)
        self.assertEqual(_authority(ctc).at, "38")
        # Once T2 is a block further on, the authority grows back.
        out = step_at(ctc, _train("T1", "30"), _train("T2", "39"))
        self.assertEqual(
            own_block(out.track_controller.suggestions).authority_blocks,
            7)

    def test_occupancy_no_train_explains_counts(self) -> None:
        """Check occupancy no train explains counts."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "37")
        step_at(ctc, _train("T1", "30"), occupied=[("Green", "34")])
        limit = _authority(ctc)
        # Inferred to have failed, but held up as by any occupied block,
        # a block short of it.
        self.assertEqual((limit.blocks, limit.reason, limit.at),
                         (2, "occupied", "34"))

    def test_a_closed_block_shortens_authority_until_reopened(self) -> None:
        """Check a closed block shortens authority until reopened."""
        ctc = ready_office()
        ctc.set_maintenance_mode(True)
        ctc.dispatch("T1", "Green", "37")
        step_at(ctc, _train("T1", "30"))
        ctc.set_block_closed("Green", "35", True)
        self.assertEqual(_authority(ctc), TrainAuthority(
            "T1", "Green", 4, "34", "closed", "35", _GREEN_30_TO_37))
        self.assertEqual(own_block(ctc.snapshot().outputs.track_controller
                                   .suggestions).authority_blocks, 4)
        ctc.set_block_closed("Green", "35", False)
        self.assertEqual(_authority(ctc).blocks, 7)

    def test_an_occupied_closed_block_shortens_authority(self) -> None:
        # A block closes at once, even with a train in it.
        """Check an occupied closed block shortens authority."""
        ctc = ready_office()
        ctc.set_maintenance_mode(True)
        ctc.dispatch("T1", "Green", "37")
        step_at(ctc, _train("T1", "30"), _train("T2", "33"))
        ctc.set_block_closed("Green", "33", True)
        limit = _authority(ctc)
        self.assertEqual((limit.blocks, limit.reason, limit.at),
                         (2, "closed", "33"))

    def test_switches_count_only_as_reported(self) -> None:
        """Check switches count only as reported."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "30")
        step_at(ctc, _train("T1", "26"))
        self.assertEqual(_authority(ctc).blocks, 1)
        # A command is not a report: still stops before the switch.
        ctc.set_maintenance_mode(True)
        ctc.set_switch("Green", "28", "normal")
        self.assertEqual(_authority(ctc).blocks, 1)
        step_at(ctc, _train("T1", "26"),
                switches=[SwitchReport("Green", "28", "normal")])
        self.assertEqual(_authority(ctc).blocks, 4)

    def test_the_switch_it_stops_short_of_is_still_requested(self) -> None:
        # Its authority ends at 27, clear of switch 28's points, and
        # the route request for 28 goes out all the same.
        """Check the switch it stops short of is still requested."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "30")
        out = step_at(ctc, _train("T1", "26"))
        self.assertEqual(
            [(r.switch_id, r.position)
             for r in out.track_controller.route_requests],
            [("28", "normal")])

    def test_zero_once_at_the_destination(self) -> None:
        """Check zero once at the destination."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "37")
        step_at(ctc, _train("T1", "37"))
        self.assertEqual(_authority(ctc), TrainAuthority(
            "T1", "Green", 0, "37", "destination", route=("37",)))

    def test_zero_on_another_line_than_the_order(self) -> None:
        """Check zero on another line than the order."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "37")
        step_at(ctc, _train("T1", "37", line="Red"))
        self.assertEqual(_authority(ctc), TrainAuthority(
            "T1", "Red", 0, "37", "no route"))

    def test_no_authority_before_the_train_is_on_the_track(self) -> None:
        """Check no authority before the train is on the track."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "37")
        ctc.step(DT_S, CtcInputs())
        self.assertEqual(ctc.snapshot().authorities, ())


class ExclusiveAuthorityTest(unittest.TestCase):
    """No block within two trains' authorities (exclusive-authority)."""

    def _head_on(self) -> StubCtcOffice:
        # Green 20 to 24 and 28 to 24 face each other on F, which runs
        # both ways: both want 24.
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "24")
        ctc.dispatch("T2", "Green", "24")
        return ctc

    _FACING = (_train("T1", "20"), _train("T2", "28"))

    def test_a_contested_block_goes_to_one_train(self) -> None:
        """Check a contested block goes to one train."""
        ctc = self._head_on()
        step_at(ctc, *self._FACING)
        t1, t2 = _authority(ctc, "T1"), _authority(ctc, "T2")
        # No arrival times: T1 first, by train ID. T2 stops at 26,
        # one empty block short of T1's authority: ending in 25, next
        # to T1 in 24, would hold both trains (Landis 2026-10-28).
        self.assertEqual((t1.blocks, t1.reason), (4, "destination"))
        self.assertEqual((t2.blocks, t2.end_block_id, t2.reason, t2.at,
                          t2.held_by), (2, "26", "reserved", "24", "T1"))
        ahead = set(t1.route[1:t1.blocks + 1])
        self.assertFalse(ahead & set(t2.route[1:t2.blocks + 1]))

    def test_the_train_most_behind_schedule_goes_first(self) -> None:
        """Check the train most behind schedule goes first."""
        ctc = self._head_on()
        ctc.dispatch("T2", "Green", "24", arrival_s=8 * 3600)
        step_at(ctc, *self._FACING)
        self.assertEqual(_authority(ctc, "T2").blocks, 4)
        t1 = _authority(ctc, "T1")
        self.assertEqual((t1.blocks, t1.reason, t1.held_by),
                         (2, "reserved", "T2"))

    def test_less_slack_goes_first(self) -> None:
        """Check less slack goes first."""
        ctc = self._head_on()
        ctc.dispatch("T1", "Green", "24", arrival_s=9 * 3600)
        ctc.dispatch("T2", "Green", "24", arrival_s=8 * 3600)
        step_at(ctc, *self._FACING)
        self.assertEqual(_authority(ctc, "T2").reason, "destination")
        self.assertEqual(_authority(ctc, "T1").held_by, "T2")

    def test_a_granted_block_is_kept(self) -> None:
        """Check a granted block is kept."""
        ctc = self._head_on()
        step_at(ctc, *self._FACING)
        # T2 becomes more urgent, but T1 already holds 21 to 24.
        ctc.dispatch("T2", "Green", "24", arrival_s=5 * 3600)
        step_at(ctc, *self._FACING)
        self.assertEqual(_authority(ctc, "T1").blocks, 4)
        self.assertEqual(_authority(ctc, "T2").held_by, "T1")

    def test_blocks_passed_are_given_up(self) -> None:
        """Check blocks passed are given up."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "37")
        step_at(ctc, _train("T1", "30"))
        # T1 moves on to 34; T2 behind it can now run up to 32, one
        # empty block short of it.
        ctc.dispatch("T2", "Green", "37")
        step_at(ctc, _train("T1", "34"), _train("T2", "29"))
        t2 = _authority(ctc, "T2")
        self.assertEqual(t2.route[1:t2.blocks + 1],
                         ("30", "31", "32"))
        self.assertEqual((t2.reason, t2.at), ("occupied", "34"))


def _red(ctc: StubCtcOffice, *trains: tuple[str, str], failed=(),
         switches=(), steps: int = 1) -> None:
    """Step with trains on Red at their blocks and ``failed`` blocks
    occupied with no train in them, which the CTC infers have failed."""
    for _ in range(steps):
        step_at(ctc, *(_train(t, b, line="Red") for t, b in trains),
                occupied=[("Red", b) for b in failed],
                switches=[SwitchReport("Red", s, p) for s, p in switches])


class RerouteTest(unittest.TestCase):
    """Routes go round unusable blocks and trains that are not moving,
    if the detour is not too long; otherwise the train waits."""

    # Red 27 -> 76 ... 72 -> 33 bypasses 28 to 32.
    _BYPASS = ("27", "76", "75", "74", "73", "72", "33")

    def test_round_an_inferred_failure(self) -> None:
        """Check round an inferred failure."""
        ctc = ready_office()
        ctc.dispatch("T1", "Red", "35")
        _red(ctc, ("T1", "20"), failed=("30",))
        route = _authority(ctc).route
        self.assertIn("76", route)
        self.assertNotIn("30", route)

    def test_round_a_train_that_is_not_moving(self) -> None:
        # T5 on 28 cannot move: 29 has failed. T4 goes round it.
        """Check round a train that is not moving."""
        ctc = ready_office()
        ctc.dispatch("T4", "Red", "35")
        ctc.dispatch("T5", "Red", "45")
        # The second step: T5 had no authority, so it is stuck.
        _red(ctc, ("T4", "20"), ("T5", "28"), failed=("29",), steps=2)
        t4 = _authority(ctc, "T4")
        self.assertEqual(t4.route[7:14], self._BYPASS)

    def test_not_round_a_train_that_is_moving(self) -> None:
        # T5 on 28 is on its way: T4 follows it rather than go round.
        """Check not round a train that is moving."""
        ctc = ready_office()
        ctc.dispatch("T4", "Red", "35")
        ctc.dispatch("T5", "Red", "45")
        _red(ctc, ("T4", "20"), ("T5", "28"), switches=(("27", "normal"),),
             steps=2)
        t4 = _authority(ctc, "T4")
        self.assertNotIn("76", t4.route)
        self.assertEqual((t4.reason, t4.at), ("occupied", "28"))

    def test_waits_rather_than_take_a_long_detour(self) -> None:
        # Red 31 is inside the bypassed stretch: reaching it round T5
        # would mean looping far round, so T4 waits behind T5.
        """Check waits rather than take a long detour."""
        ctc = ready_office()
        ctc.dispatch("T4", "Red", "31")
        ctc.dispatch("T5", "Red", "45")
        _red(ctc, ("T4", "20"), ("T5", "28"), failed=("29",),
             switches=(("27", "normal"),), steps=2)
        t4 = _authority(ctc, "T4")
        self.assertEqual(t4.route, tuple(str(n) for n in range(20, 32)))
        self.assertEqual((t4.reason, t4.at), ("occupied", "28"))


class ReversalTest(unittest.TestCase):
    """A train only reversing would get round is held, never reversed,
    and says where it would reverse."""

    def _held(self, t4_destination: str) -> StubCtcOffice:
        # T5 on Red 28 cannot move (29 has failed); T4 behind it on 20.
        ctc = ready_office()
        ctc.dispatch("T4", "Red", t4_destination)
        ctc.dispatch("T5", "Red", "45")
        _red(ctc, ("T4", "20"), ("T5", "28"), failed=("29",),
             switches=(("27", "normal"),), steps=2)
        return ctc

    def test_reversing_route_and_where(self) -> None:
        """Check reversing route and where."""
        route = reversing_route(_RED, "20", "31", {"28"})
        assert route is not None
        self.assertEqual(first_reversal(_RED, route), "33")
        self.assertEqual(route[-3:], ("33", "32", "31"))
        # A route that needs no reversal has none.
        plain = _RED.route("20", "31")
        assert plain is not None
        self.assertEqual(first_reversal(_RED, plain), "")

    def test_held_trains_say_where_they_would_reverse(self) -> None:
        """Check held trains say where they would reverse."""
        ctc = self._held("31")
        t4, t5 = _authority(ctc, "T4"), _authority(ctc, "T5")
        self.assertEqual((t4.reverse_at, t4.reason, t4.at),
                         ("33", "occupied", "28"))
        # The failure shows only as an occupied block.
        self.assertEqual((t5.reverse_at, t5.reason, t5.at),
                         ("27", "occupied", "29"))
        # Held, not reversed: T4 still runs toward T5 and stops a block
        # short of it.
        self.assertEqual(t4.route[1:t4.blocks + 1],
                         tuple(str(n) for n in range(21, 27)))

    def test_no_reversal_when_a_detour_will_do(self) -> None:
        """Check no reversal when a detour will do."""
        t4 = _authority(self._held("35"), "T4")
        self.assertEqual(t4.reverse_at, "")
        self.assertIn("76", t4.route)

    def test_no_reversal_when_only_waiting_on_a_moving_train(self) -> None:
        """Check no reversal when only waiting on a moving train."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "37")
        ctc.dispatch("T2", "Green", "40")
        for _ in range(2):
            step_at(ctc, _train("T1", "30"), _train("T2", "32"))
        self.assertEqual(_authority(ctc, "T1").reverse_at, "")


class SafeSpeedTest(unittest.TestCase):
    """Suggested speed lets the train stop within its authority."""

    def _speed(self, out) -> int:
        return own_block(out.track_controller.suggestions,
                         "T1").suggested_speed_mps

    def test_capped_by_the_room_to_stop(self) -> None:
        """Check capped by the room to stop."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "70")
        # Green 63 is limited to 70 km/h (18 m/s suggested), but with
        # only block 64 (100 m, flat) ahead, a train in 66: a full
        # train brakes at 1.06 m/s^2 after running on 3 s
        # (STOP_REACTION_S): v*3 + v^2/(2 * 1.06) = 100, v = 11.
        out = step_at(ctc, _train("T1", "63"), _train("T2", "66"))
        self.assertEqual(self._speed(out), 11)
        out = step_at(ctc, _train("T1", "63"), _train("T2", "80"))
        self.assertEqual(self._speed(out), 18)

    def test_a_downhill_block_leaves_less_room_to_stop(self) -> None:
        # 100 m flat (Green 64) against 100 m at -4.5 % (Green 10).
        """Check a downhill block leaves less room to stop."""
        ctc = ready_office()
        self.assertEqual(
            ctc._suggested_speed_mps("Green", "63", ("64",)), 11)
        self.assertEqual(
            ctc._suggested_speed_mps("Green", "63", ("10",)), 9)

    def test_zero_with_no_authority(self) -> None:
        """Check zero with no authority."""
        ctc = ready_office()
        ctc.dispatch("T1", "Green", "70")
        out = step_at(ctc, _train("T1", "63"), _train("T2", "64"))
        self.assertEqual(self._speed(out), 0)
        ctc.dispatch("T1", "Green", "63")
        self.assertEqual(self._speed(ctc.snapshot().outputs), 0)


class PreviewTest(unittest.TestCase):
    """Before Dispatch, the CTC shows what a dispatch would send."""

    def _suggestion(self, ctc: StubCtcOffice) -> tuple[int, int]:
        sent = own_block(ctc.snapshot().outputs.track_controller.suggestions)
        return sent.suggested_speed_mps, sent.authority_blocks

    def test_preview_matches_what_dispatch_sends(self) -> None:
        """Check preview matches what dispatch sends."""
        ctc = ready_office()
        step_at(ctc, _train("T1", "30"), _train("T2", "34"))
        preview = ctc.preview_dispatch("T1", "Green", "37")
        # Nothing ordered by previewing.
        self.assertEqual(ctc.snapshot().orders, ())
        self.assertEqual((preview.block_id, preview.authority_blocks),
                         ("30", 2))
        ctc.dispatch("T1", "Green", "37")
        step_at(ctc, _train("T1", "30"), _train("T2", "34"))
        self.assertEqual(self._suggestion(ctc),
                         (preview.suggested_speed_mps,
                          preview.authority_blocks))

    def test_a_train_in_the_yard_counts_from_the_yard_exit(self) -> None:
        """Check a train in the yard counts from the yard exit."""
        ctc = ready_office()
        step_at(ctc)
        preview = ctc.preview_dispatch("T9", "Green", "73")
        self.assertEqual((preview.block_id, preview.authority_blocks),
                         ("63", 10))
        self.assertGreater(preview.suggested_speed_mps, 0)

    def test_refused_as_dispatch_is(self) -> None:
        """Check refused as dispatch is."""
        ctc = ready_office()
        step_at(ctc)
        ctc.set_maintenance_mode(True)
        ctc.set_block_closed("Green", "73", True)
        with self.assertRaisesRegex(UnsafeActionError, "closed"):
            ctc.preview_dispatch("T9", "Green", "73")
        self.assertEqual(ctc.snapshot().orders, ())


class RouteRequestTest(unittest.TestCase):
    """The CTC asks the Track Controller to set each switch for the
    train routed over it (``route_requests``); a request, not a
    command."""

    def _two_trains(self, urgent: str) -> StubCtcOffice:
        # A, at Red 25, is sent into the 72-76 siding (74): switch 27
        # reverse. B, at 30, is sent down the main line through 27 to
        # 20: switch 27 normal. The one with an arrival time is urgent.
        ctc = ready_office()
        trains = (_train("A", "25", "Red"), _train("B", "30", "Red"))
        step_at(ctc, *trains)
        due = 5 * 3600 + 600
        ctc.dispatch("A", "Red", "74", due if urgent == "A" else None)
        ctc.dispatch("B", "Red", "20", due if urgent == "B" else None)
        step_at(ctc, *trains)
        return ctc

    def _requests(self, ctc: StubCtcOffice) -> list[tuple[str, str, str]]:
        return [(r.line, r.switch_id, r.position) for r in
                ctc.snapshot().outputs.track_controller.route_requests]

    def test_the_switch_short_of_the_authority_is_requested(self) -> None:
        # A's authority stops before 27, not set for the siding: the
        # request is what lets the wayside set it.
        """Check the switch short of the authority is requested."""
        ctc = self._two_trains("A")
        self.assertEqual((_authority(ctc, "A").reason,
                          _authority(ctc, "A").at), ("switch", "27"))
        self.assertEqual(self._requests(ctc), [("Red", "27", "reverse")])

    def test_the_most_urgent_train_has_the_switch(self) -> None:
        """Check the most urgent train has the switch."""
        self.assertEqual(self._requests(self._two_trains("B")),
                         [("Red", "27", "normal")])


if __name__ == "__main__":
    unittest.main()
