"""Tests for the track layout loader and the track map geometry.

Run from ``CTC-Office`` with ``python -m unittest discover tests``.
"""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ctc.track_layout import load_layout  # noqa: E402
from ctc_ui.track_map import (  # noqa: E402
    LABEL_POSITIONS,
    MAP_HEIGHT,
    MAP_WIDTH,
    SECTION_PATHS,
    TrackMapModel,
    build_map,
    place_on_block,
    split_polyline,
)


def _pairs(flat: list[float]) -> list[tuple[float, float]]:
    return list(zip(flat[0::2], flat[1::2]))


def _length(points: list[tuple[float, float]]) -> float:
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


class TrackLayoutTest(unittest.TestCase):

    """Exercise track layout."""
    def test_layout_files_load(self) -> None:
        """Check layout files load."""
        layout = load_layout()
        self.assertEqual(len(layout["Green"].blocks), 150)
        self.assertEqual(len(layout["Red"].blocks), 76)
        block = layout["Green"].blocks[0]
        self.assertIsInstance(block.block_id, str)   # IDs are strings


class SignalLightTest(unittest.TestCase):
    """Each switch's signal light stands at its points, not on the
    block the switch is listed on (agreed with the Track Model
    2026-10-28)."""

    def test_lights_stand_at_the_points(self) -> None:
        """Check lights stand at the points."""
        layout = load_layout()
        self.assertEqual(layout["Green"].light_blocks(), {
            "12": "13", "28": "28", "58": "57", "62": "63", "76": "77",
            "85": "85"})
        self.assertEqual(layout["Red"].light_blocks(), {
            "9": "9", "15": "16", "27": "27", "32": "33", "38": "38",
            "43": "44", "52": "52"})

    def test_the_harness_places_every_light_on_the_same_block(self) -> None:
        # The harness maps the Track Model's lights to the Track
        # Controller's names through the same places; the map must draw
        # each where the Track Model has it.
        """Check the harness places every light on the same block."""
        from common.harness.track_devices import TrackDevices

        devices = TrackDevices.load()
        for name, line in load_layout().items():
            with self.subTest(line=name):
                self.assertEqual(
                    line.light_blocks(),
                    {p.switch_id: p.light for p in devices.places(name)})

    def test_markers_are_drawn_at_the_lights_block(self) -> None:
        """Check markers are drawn at the lights block."""
        model = TrackMapModel(load_layout())
        drawn = {(b["line"], b["blockId"]): b for b in model.blocks}
        for light in model.signals:
            block = drawn[(light["line"], light["blockId"])]
            self.assertEqual((light["mid"], light["normal"]),
                             (block["mid"], block["normal"]))
            self.assertEqual(
                model.signalAt(f"{light['line']}:{light['blockId']}"),
                light)
        self.assertEqual(model.signalAt("Green:12"), {})
        self.assertEqual(model.signalAt("Green:13")["signalId"], "12")


class TrackMapTest(unittest.TestCase):

    """Exercise track map."""
    @classmethod
    def setUpClass(cls) -> None:
        cls.layout = load_layout()
        cls.map = build_map(cls.layout)

    def test_every_block_drawn_once(self) -> None:
        """Check every block drawn once."""
        for name, line in self.layout.items():
            drawn = [b["blockId"] for b in self.map["blocks"]
                     if b["line"] == name]
            self.assertEqual(sorted(drawn),
                             sorted(b.block_id for b in line.blocks))

    def test_every_section_has_path_and_label(self) -> None:
        """Check every section has path and label."""
        for name, line in self.layout.items():
            self.assertEqual(set(line.sections()), set(SECTION_PATHS[name]))
            self.assertEqual(set(line.sections()),
                             set(LABEL_POSITIONS[name]))

    def test_blocks_continuous_and_sized_by_length(self) -> None:
        """Check blocks continuous and sized by length."""
        for name, line in self.layout.items():
            for letter, blocks in line.sections().items():
                path = SECTION_PATHS[name][letter]
                pieces = split_polyline(path, [b.length_m for b in blocks])
                for a, b in zip(pieces, pieces[1:]):
                    self.assertLess(math.dist(a[-1], b[0]), 1e-6)
                self.assertLess(math.dist(pieces[-1][-1], path[-1]), 1e-6)
                total_px = _length(path)
                total_m = sum(b.length_m for b in blocks)
                for piece, block in zip(pieces, blocks):
                    self.assertAlmostEqual(
                        _length(piece) / total_px, block.length_m / total_m,
                        places=6, msg=f"{name} {block.block_id}")

    def test_markers_match_layout(self) -> None:
        """Check markers match layout."""
        stations = sum(b.station is not None
                       for line in self.layout.values()
                       for b in line.blocks)
        crossings = sum(b.railway_crossing
                        for line in self.layout.values()
                        for b in line.blocks)
        self.assertEqual(len(self.map["stations"]), stations)
        self.assertEqual(len(self.map["crossings"]), crossings)
        # One signal light per switch, named by the switch.
        self.assertEqual(
            sorted((s["line"], s["signalId"]) for s in self.map["signals"]),
            sorted((name, b.block_id) for name, line in self.layout.items()
                   for b in line.blocks if b.switch))

    def test_points_inside_drawing(self) -> None:
        """Check points inside drawing."""
        for block in self.map["blocks"]:
            for x, y in _pairs(block["points"]):
                self.assertTrue(0 <= x <= 850 and 0 <= y <= 930)


class BlockLabelTest(unittest.TestCase):
    """What the map needs to tell blocks apart."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.model = TrackMapModel()
        cls.blocks = {(b["line"], b["blockId"]): b
                      for b in cls.model.blocks}

    def test_block_details_in_display_units(self) -> None:
        # Green 24: 70 km/h, 300 m in the layout file.
        """Check block details in display units."""
        block = self.blocks[("Green", "24")]
        self.assertEqual(block["section"], "F")
        self.assertEqual(block["speedLimitMph"], 43)
        self.assertEqual(block["lengthFt"], 984)

    def test_label_and_tick_geometry(self) -> None:
        """Check label and tick geometry."""
        for block in self.blocks.values():
            points = _pairs(block["points"])
            # The tick sits where the block starts.
            self.assertEqual(tuple(block["tick"][:2]), points[0])
            # The normal is a unit vector.
            self.assertAlmostEqual(math.hypot(*block["normal"]), 1.0,
                                   places=2)
            self.assertGreater(block["drawnLength"], 0)

    def test_block_at_finds_the_nearest_block(self) -> None:
        """Check block at finds the nearest block."""
        x, y = self.blocks[("Green", "24")]["mid"]
        self.assertEqual(self.model.blockAt(x, y, 5.0, 0),
                         {"line": "Green", "blockId": "24"})
        # Off the track: nothing.
        self.assertEqual(self.model.blockAt(5.0, 5.0, 5.0, 0), {})
        # A line the map hides is never hit.
        self.assertEqual(self.model.blockAt(x, y, 5.0, 1), {})

    def test_block_at_matches_a_full_scan(self) -> None:
        # The speed-up must not change what is found: compare with the
        # nearest piece over every piece, on a grid across the map.
        """Check block at matches a full scan."""
        from ctc_ui.track_map import distance_to_piece
        for tolerance in (3.0, 10.0):
            for x in range(0, int(MAP_WIDTH), 37):
                for y in range(0, int(MAP_HEIGHT), 41):
                    best = None
                    for (line, block_id), piece in self.model._pieces.items():
                        distance = distance_to_piece((x, y), piece)
                        if distance <= tolerance and (
                                best is None or distance < best[0]):
                            best = (distance, line, block_id)
                    expected = ({} if best is None
                                else {"line": best[1], "blockId": best[2]})
                    self.assertEqual(
                        self.model.blockAt(float(x), float(y),
                                           tolerance, 0), expected,
                        (x, y, tolerance))

    def test_block_at_measures_only_nearby_pieces(self) -> None:
        # One pointer event must not walk every drawn block's segments
        # (it runs on the GUI thread for each mouse move).
        """Check block at measures only nearby pieces."""
        from unittest import mock
        x, y = self.blocks[("Green", "24")]["mid"]
        with mock.patch("ctc_ui.track_map.distance_to_piece",
                        wraps=__import__("ctc_ui.track_map",
                                         fromlist=["x"]).distance_to_piece
                        ) as spy:
            self.model.blockAt(x, y, 10.0, 0)
        self.assertLess(spy.call_count, len(self.model._pieces) // 4)

    def test_block_lookups(self) -> None:
        # QML asks for single blocks and small sets, never loops over
        # all of them (that re-reads the whole list per element).
        """Check block lookups."""
        self.assertEqual(self.model.blockInfo("Green:24"),
                         self.blocks[("Green", "24")])
        self.assertEqual(self.model.blockInfo("Green:999"), {})
        found = self.model.blocksIn(["Red:23", "Green:24", "Red:999"])
        self.assertEqual([(b["line"], b["blockId"]) for b in found],
                         [("Green", "24"), ("Red", "23")])
        self.assertEqual(self.model.blocksIn([]), [])

    def test_placed_trains_keep_their_block(self) -> None:
        """Check placed trains keep their block."""
        (train,) = self.model.placeTrains([
            {"train": "T1", "line": "Green", "block": "24",
             "fraction": 0.5}])
        self.assertEqual(train["block"], "24")


class TrainPlacementTest(unittest.TestCase):

    """Exercise train placement."""
    def test_place_on_block(self) -> None:
        """Check place on block."""
        self.assertEqual(place_on_block([(0, 0), (10, 0)], 0.25),
                         (2.5, 0.0, 0.0))
        # Clamped to the block, and never upside down: a track running
        # left or up still gives an angle within (-90, 90].
        self.assertEqual(place_on_block([(10, 0), (0, 0)], 2.0),
                         (0.0, 0.0, 0.0))
        self.assertEqual(place_on_block([(0, 10), (0, 0)], 0.5),
                         (0.0, 5.0, 90.0))
        # Along a bend: the second segment's heading.
        self.assertEqual(place_on_block([(0, 0), (10, 0), (10, 10)], 0.75),
                         (10.0, 5.0, 90.0))

    def test_place_trains_on_the_map(self) -> None:
        """Check place trains on the map."""
        model = TrackMapModel()
        placed = model.placeTrains([
            {"train": "T1", "line": "Green", "block": "62",
             "fraction": 0.5},
            {"train": "T9", "line": "Red", "block": "150",
             "fraction": 0.5}])                 # no such block: left out
        (train,) = placed
        self.assertEqual((train["train"], train["line"]), ("T1", "Green"))
        self.assertTrue(0 <= train["x"] <= MAP_WIDTH)
        self.assertTrue(0 <= train["y"] <= MAP_HEIGHT)
        self.assertTrue(-90 < train["angle"] <= 90)


if __name__ == "__main__":
    unittest.main()
