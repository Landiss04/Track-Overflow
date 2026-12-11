"""Tests for the harness's edges, roster and switch places.

No process runs here: the edges are pure functions and plain objects,
fed the JSON forms the modules send. The switch places are checked
against both modules' own readings of the layout files.

Run from the repository root with
``python -m unittest discover -s common/harness/tests``.
"""

from __future__ import annotations

import json
import sys
import unittest
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

_REPO = Path(__file__).resolve().parents[3]
for _folder in (_REPO, _REPO / "TrackModel", _REPO / "TrackCtrlSW"):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

from common.harness.edges import SystemEdges  # noqa: E402
from common.harness.modules import (  # noqa: E402
    CTC_OFFICE,
    TRACK_CONTROLLER_SW,
    TRACK_MODEL,
    TRAIN_CONTROLLER_HW,
    TRAIN_CONTROLLER_SW,
    TRAIN_MODEL,
)
from common.harness.roster import HW, SW, Roster  # noqa: E402
from common.harness.track_devices import (  # noqa: E402
    LAYOUT_FILES,
    SwitchPlace,
    TrackDevices,
    layout_dir,
    switch_places,
)
from common.harness.track_edges import (  # noqa: E402
    BlockNames,
    TicketSales,
    placement_report,
    track_model_to_ctc,
    track_model_to_train_model,
    train_model_to_track_model,
)
from common.harness.train_edges import (  # noqa: E402
    INERT_COMMANDS,
    train_controller_to_train_model,
    train_model_to_train_controller,
)
from common.harness.wayside_edges import (  # noqa: E402
    ctc_to_track_controller,
    line_ready,
    merge_ctc_inputs,
    track_controller_to_ctc,
    track_controller_to_track_model,
    track_model_to_track_controller,
)

SIM_TIME_S = 18_000.0
DT_S = 0.1

#: Some of the Track Model's block names, as its outputs list them.
TRACK_MODEL_BLOCKS = (
    "GREEN K-63", "GREEN K-64", "GREEN K-65", "GREEN K-66",
    "RED C-9", "BLUE A-1",
)


def commands(**changes: Any) -> dict[str, Any]:
    """A Train Controller's commands for one train."""
    return {
        "power_w": 1200.0,
        "service_brake": False,
        "emergency_brake": False,
        "door_command": [False, True],
        "light_command": [True, False],
        "temperature_setpoint_c": 22.2,
        "announcement": "GLENBURY",
        "power_verified": True,
        **changes,
    }


def report(**changes: Any) -> dict[str, Any]:
    """A Train Model's ``controller`` outputs for one train."""
    return {
        "actual_speed_mps": 4.5,
        "emergency_brake_active": True,
        "service_brake_active": False,
        "door_left_open": False,
        "door_right_open": True,
        "interior_lights_on": True,
        "exterior_lights_on": False,
        "cabin_temp_c": 21.5,
        "commanded_speed_mps": 12.5,
        "authority_blocks": 3,
        "beacon": None,
        **changes,
    }


class TrainEdgesTest(unittest.TestCase):
    """Each field lands where the other module reads it."""

    def test_commands_to_the_train_model(self) -> None:
        """Check commands to the train model."""
        mapped = train_controller_to_train_model(commands())
        self.assertEqual(mapped, {
            "power_cmd_w": 1200.0,
            "service_brake": False,
            "emergency_brake": False,
            "interior_lights": True,
            "exterior_lights": False,
            "door_left_open": False,
            "door_right_open": True,
            "temp_setpoint_c": 22.2,
            "announcement": "GLENBURY",
        })

    def test_report_to_the_train_controller(self) -> None:
        """Check report to the train controller."""
        self.assertEqual(train_model_to_train_controller(report()), {
            "actual_speed": 4.5,
            "commanded_speed": 12.5,
            "authority_blocks": 3,
            "emergency_brake_state": True,
            "service_brake_state": False,
            "door_state": [False, True],
            "light_state": [True, False],
            "cabin_temperature": 21.5,
        })

    def test_a_null_track_signal_reaches_the_controller(self) -> None:
        # Pickup failure: the Train Model sends null, and the Train
        # Controller reads it as one.
        """Check a null track signal reaches the controller."""
        mapped = train_model_to_train_controller(report(
            commanded_speed_mps=None, authority_blocks=None))
        self.assertEqual(
            (mapped["commanded_speed"], mapped["authority_blocks"]),
            (None, None))

    def test_a_beacon_is_passed_on_while_reported(self) -> None:
        """Check a beacon is passed on while reported."""
        mapped = train_model_to_train_controller(report(beacon={
            "station_name": "GLENBURY",
            "platform_side": "R",
            "underground": False,
        }))
        self.assertEqual(
            (mapped["beacon_station"], mapped["beacon_side"],
             mapped["beacon_underground"]),
            ("GLENBURY", "R", False),
        )

    def test_a_missing_field_is_an_error(self) -> None:
        """Check a missing field is an error."""
        broken = commands()
        del broken["power_w"]
        with self.assertRaises(KeyError):
            train_controller_to_train_model(broken)

    def test_inert_commands_hold_the_train(self) -> None:
        """Check inert commands hold the train."""
        self.assertEqual(INERT_COMMANDS["power_cmd_w"], 0.0)
        self.assertTrue(INERT_COMMANDS["service_brake"])
        self.assertFalse(INERT_COMMANDS["door_left_open"])
        self.assertFalse(INERT_COMMANDS["door_right_open"])


class RosterTest(unittest.TestCase):
    """Releases add trains and retirements remove them, once each."""

    def setUp(self) -> None:
        self.roster = Roster(CTC_OFFICE)

    def apply(
        self,
        released: Sequence[tuple[str, str]] = (),
        retired: Sequence[str] = (),
    ) -> list[tuple[str, str, str]]:
        """Apply one tick's events."""
        return self.roster.apply(
            {
                "new_trains": [
                    {"train_id": train_id, "line": line}
                    for train_id, line in released
                ],
                "retired_trains": [{"train_id": t} for t in retired],
            },
            SIM_TIME_S,
        )

    def test_release_and_retire(self) -> None:
        """Check release and retire."""
        events = self.apply(released=[("G1", "Green"), ("R1", "Red")])
        self.assertEqual(
            [entry.train_id for entry in self.roster], ["G1", "R1"]
        )
        self.assertEqual(
            [event[1] for event in events], ["TRAIN_ADDED", "TRAIN_ADDED"]
        )
        self.assertEqual(self.apply(retired=["G1"]),
                         [("harness", "TRAIN_REMOVED", "G1")])
        self.assertEqual([entry.train_id for entry in self.roster], ["R1"])

    def controllers(self) -> dict[str, str]:
        """Each train in service and the variant that drives it."""
        return {e.train_id: e.controller for e in self.roster}

    def test_the_first_train_is_hw_and_the_rest_sw(self) -> None:
        """Check the first train is hardware and the rest software."""
        self.apply(released=[("G1", "Green")])
        self.apply(released=[("R1", "Red")])
        self.apply(released=[("G2", "Green")])
        self.assertEqual(self.controllers(),
                         {"G1": HW, "R1": SW, "G2": SW})

    def test_two_releases_in_one_tick_give_hw_then_sw(self) -> None:
        """Check two releases in one tick give hardware then software.
        """
        self.apply(released=[("R1", "Red"), ("G1", "Green")])
        self.assertEqual(self.controllers(), {"R1": HW, "G1": SW})

    def test_the_next_release_after_the_hw_train_retires_is_hw(
        self,
    ) -> None:
        """Check the next release after the hardware train retires is
        hardware.
        """
        self.apply(released=[("G1", "Green"), ("G2", "Green")])
        self.apply(retired=["G2"])
        # An SW train retiring frees nothing.
        self.apply(released=[("R1", "Red")])
        self.assertEqual(self.controllers(), {"G1": HW, "R1": SW})
        self.apply(retired=["G1"])
        # The very next release is HW, on either line.
        self.apply(released=[("R2", "Red")])
        self.apply(released=[("G3", "Green")])
        self.assertEqual(self.controllers(),
                         {"R1": SW, "R2": HW, "G3": SW})

    def test_bad_events_are_refused_and_logged(self) -> None:
        """Check bad events are refused and logged."""
        self.apply(released=[("G1", "Green")])
        events = self.apply(
            released=[
                ("G1", "Green"),
                ("B1", "Blue"),
                (" G2", "Green"),
                ("G" * 33, "Green"),
            ],
            retired=["G9"],
        )
        self.assertEqual(len(events), 5)
        self.assertTrue(all(
            event[:2] == (CTC_OFFICE, "PROTOCOL_ERROR") for event in events
        ))
        self.assertEqual(len(self.roster), 1)

    def test_events_that_are_not_lists_are_refused(self) -> None:
        """Check events that are not lists are refused."""
        events = self.roster.apply(
            {"new_trains": {"train_id": "G1"}}, SIM_TIME_S
        )
        self.assertEqual(events[0][1], "PROTOCOL_ERROR")
        self.assertEqual(len(self.roster), 0)

    def test_no_events_is_no_change(self) -> None:
        """Check no events is no change."""
        self.assertEqual(self.roster.apply({}, SIM_TIME_S), [])


def feed(block_id: str = "GREEN K-64", **changes: Any) -> dict[str, Any]:
    """The Track Model's feed for one train."""
    return {
        "track_info": {
            "block_id": block_id,
            "grade_deg": 0.0,
            "elevation_m": 0.0,
            "speed_limit_mps": 19.4,
            "polarity": True,
            "station_name": None,
        },
        "track_signal": {"commanded_speed_mps": 12.5, "authority_blocks": 1},
        "beacon": {
            "station_name": "GLENBURY",
            "platform_side": "R",
            "underground": False,
        },
        "passengers_boarded": 0,
        **changes,
    }


def track_outputs(**changes: Any) -> dict[str, Any]:
    """A Train Model's ``track`` outputs for one train."""
    return {
        "block_id": "64",
        "offset_m": 12.0,
        "actual_speed_mps": 4.5,
        "block_changed": False,
        "passenger_capacity": 200,
        **changes,
    }


def track_model_outputs(
    occupied: tuple[str, ...] = (),
    feeds: dict[str, Any] | None = None,
    seen: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The Track Model's outputs, with the blocks it lists."""
    return {
        "controller": {
            "block_occupancy": {
                name: name in occupied for name in TRACK_MODEL_BLOCKS
            },
            "switch_states": {},
            "crossing_states": {},
            "signal_states": {},
        },
        "ctc": {"tickets_sold_now": {}},
        "train_feeds": feeds or {},
        "signal_seen": seen or {},
    }


class TrackEdgesTest(unittest.TestCase):
    """Blocks are renamed, and each field lands where it is read."""

    def setUp(self) -> None:
        self.names = BlockNames()
        self.names.learn(TRACK_MODEL_BLOCKS)

    def test_block_names_both_ways(self) -> None:
        """Check block names both ways."""
        self.assertEqual(
            self.names.track_model_name("Green", "63"), "GREEN K-63"
        )
        self.assertEqual(self.names.block("RED C-9"), ("Red", "9"))
        # The Blue Line is out of scope (D023).
        with self.assertRaises(KeyError):
            self.names.block("BLUE A-1")
        with self.assertRaises(KeyError):
            self.names.track_model_name("Green", "1")

    def test_no_names_before_the_track_model_reports(self) -> None:
        """Check no names before the track model reports."""
        self.assertFalse(BlockNames())
        self.assertTrue(self.names)

    def test_report_to_the_track_model(self) -> None:
        """Check report to the track model."""
        mapped = train_model_to_track_model(
            {"track": track_outputs(), "controller": report()},
            "Green", self.names,
        )
        self.assertEqual(mapped, {
            "block_id": "GREEN K-64",
            "offset_m": 12.0,
            "actual_speed_mps": 4.5,
            "block_changed": False,
            "passenger_capacity": 200,
            "doors_open": True,
        })

    def test_doors_open_means_either_door(self) -> None:
        """Check doors open means either door."""
        for left, right, either in (
            (False, False, False), (True, False, True), (False, True, True),
        ):
            mapped = train_model_to_track_model(
                {"track": track_outputs(), "controller": report(
                    door_left_open=left, door_right_open=right)},
                "Green", self.names,
            )
            self.assertIs(mapped["doors_open"], either)

    def test_feed_to_the_train_model(self) -> None:
        """Check feed to the train model."""
        mapped = track_model_to_train_model(feed(), self.names)
        self.assertEqual(mapped["track_info"]["block_id"], "64")
        self.assertEqual(mapped["track_signal"], {
            "commanded_speed_mps": 12.5, "authority_blocks": 1,
        })
        self.assertEqual(mapped["beacon"]["platform_side"], "R")
        self.assertIsNone(
            track_model_to_train_model(feed(beacon=None), self.names)[
                "beacon"]
        )

    def test_a_beacon_passes_unchanged_even_when_malformed(self) -> None:
        # The Train Model checks it, and rejects only that train.
        """Check a beacon passes unchanged even when malformed."""
        for changes in (
            {}, {"platform_side": "LR"}, {"platform_side": None},
            {"underground": "false"}, {"station_name": "S" * 120},
        ):
            beacon = {"station_name": "GLENBURY", "platform_side": "R",
                      "underground": False, **changes}
            mapped = track_model_to_train_model(feed(beacon=beacon),
                                                self.names)
            self.assertEqual(mapped["beacon"], beacon)

    def test_a_new_train_is_placed_at_rest(self) -> None:
        """Check a new train is placed at rest."""
        placed = placement_report("GREEN K-63")
        self.assertEqual(placed["block_id"], "GREEN K-63")
        self.assertEqual(placed["offset_m"], 0.0)
        self.assertFalse(placed["doors_open"])


#: The Green Line's switches: ID, point and light (``track_devices``).
# (ID, point, light): signals sit at switches, so a light stands at
# its switch's point (TM-2).
GREEN_SWITCHES = (
    ("12", "13", "13"), ("28", "28", "28"), ("58", "57", "57"),
    ("62", "63", "63"), ("76", "77", "77"), ("85", "85", "85"),
)


def _green(number: str) -> dict[str, str]:
    # One block in the Track Controller's form.
    return {"line": "Green", "block_id": number}


def wayside_outputs(
    ready: bool = True,
    occupied: tuple[str, ...] = (),
    circuits: Mapping[str, tuple[int, int]] | None = None,
    switches: Mapping[str, str] | None = None,
    lights: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """The Track Controller's outputs: one wayside, Green 62 to 66.

    Switch 62 stands on block 62 with its light, as the Track
    Controller names them, and block 65 holds a crossing, gates down.
    """
    return {
        "track_model": {
            "track_circuits": [
                {"block": _green(number),
                 "value": {"speed_mps": speed, "authority_blocks": blocks}}
                for number, (speed, blocks) in (circuits or {}).items()
            ],
            "switch_commands": [
                {"block": _green(number), "value": value}
                for number, value in (switches or {}).items()
            ],
            "crossing_commands": [],
            "signal_commands": [
                {"block": _green(number), "value": value}
                for number, value in (lights or {}).items()
            ],
        },
        "ctc_reports": [{
            "wayside_id": "GTC-03",
            "line": "Green",
            "sent_at_s": SIM_TIME_S,
            "ready": ready,
            "reason": "" if ready else "no PLC program",
            "program": "0123456789ab" if ready else "",
            "blocks": [
                {"block": _green(number), "value": {
                    "occupied": number in occupied,
                    "switch_position": "normal" if number == "62" else None,
                    "crossing_active": True if number == "65" else None,
                    "signal_aspect": "red" if number == "62" else None,
                }}
                for number in ("62", "63", "64", "65", "66")
            ],
        }],
    }


def suggestion(block: str, speed: int, blocks: int) -> dict[str, Any]:
    """One of G1's suggestions, in the CTC Office's form."""
    return {"train_id": "G1", "line": "Green", "block_id": block,
            "suggested_speed_mps": speed, "authority_blocks": blocks}


class TrackDevicesTest(unittest.TestCase):
    """Each switch's ID, point and light, as both modules read them."""

    devices: TrackDevices

    @classmethod
    def setUpClass(cls) -> None:
        cls.devices = TrackDevices.load()

    def test_the_green_switches(self) -> None:
        """Check the green switches."""
        self.assertEqual(
            [(place.switch_id, place.point, place.light)
             for place in self.devices.places("Green")],
            list(GREEN_SWITCHES),
        )

    def test_lookups_by_each_name(self) -> None:
        """Check lookups by each name."""
        place = SwitchPlace("Green", "62", "63", "63")
        self.assertEqual(self.devices.by_switch("Green", "62"), place)
        self.assertEqual(self.devices.by_point("Green", "63"), place)
        self.assertEqual(self.devices.by_light("Green", "63"), place)
        with self.assertRaises(KeyError):
            self.devices.by_switch("Red", "62")

    def test_the_track_model_reads_the_same_points_and_lights(self) -> None:
        """Check the track model reads the same points and lights."""
        from track_model.layout import load_layout

        for line, file_name in LAYOUT_FILES.items():
            layout = load_layout([str(layout_dir() / file_name)])
            names = BlockNames()
            names.learn(layout.blocks)
            places = self.devices.places(line)
            self.assertEqual(
                {place.point for place in places},
                {names.block(switch.point_block_id)[1]
                 for switch in layout.switches.values()},
            )
            self.assertEqual(
                {place.light for place in places},
                {names.block(block)[1] for block in layout.signal_block_ids},
            )
            # Each light stands at its own switch's point.
            for place in places:
                self.assertEqual(place.light, place.point)

    def test_the_track_controller_reads_the_same_ids_and_points(
        self,
    ) -> None:
        """Check the track controller reads the same IDs and points."""
        from track_ctrl.layout import load_layout_file

        for line, file_name in LAYOUT_FILES.items():
            parsed = load_layout_file(layout_dir() / file_name)
            self.assertEqual(
                {(switch_id, legs[0])
                 for switch_id, legs in parsed.switches.items()},
                {(place.switch_id, place.point)
                 for place in self.devices.places(line)},
            )

    def test_a_switch_it_cannot_read_is_refused(self) -> None:
        """Check a switch it cannot read is refused."""
        with self.assertRaises(ValueError):
            switch_places({"line": "Green", "blocks": [
                {"block_number": 1, "next_blocks": [2],
                 "infrastructure": {"switch": "1-2; 3-4"}},
                {"block_number": 2, "next_blocks": [1]},
            ]})


class WaysideEdgesTest(unittest.TestCase):
    """Into and out of the Track Controller, renamed both ways."""

    devices: TrackDevices

    @classmethod
    def setUpClass(cls) -> None:
        cls.devices = TrackDevices.load()

    def setUp(self) -> None:
        self.names = BlockNames()
        self.names.learn(TRACK_MODEL_BLOCKS)

    def test_suggestions_by_block_without_the_train(self) -> None:
        """Check suggestions by block without the train."""
        mapped = ctc_to_track_controller({"track_controller": {
            "suggestions": [
                suggestion("63", 12, 2),
                suggestion("64", 12, 1),
                {"train_id": "R1", "line": "Red", "block_id": "9",
                 "suggested_speed_mps": 8, "authority_blocks": 4},
            ],
            "closed_blocks": [
                {"line": "Green", "block_id": "70"},
                {"line": "Red", "block_id": "70"},
            ],
            "switch_commands": [
                {"line": "Green", "switch_id": "62", "position": "reverse"},
            ],
        }}, "Green")
        self.assertEqual(mapped, {
            "closed_blocks": [_green("70")],
            "switch_commands": [
                {"block": _green("62"), "value": "reverse"},
            ],
            "route_requests": [],
            "suggestions": [
                {"block": _green("63"),
                 "value": {"speed_mps": 12, "authority_blocks": 2}},
                {"block": _green("64"),
                 "value": {"speed_mps": 12, "authority_blocks": 1}},
            ],
        })

    def test_a_route_request_has_its_own_field_and_is_never_a_command(
        self,
    ) -> None:
        """Check a route request has its own field and is never a
        command.
        """
        sent = {"track_controller": {
            "suggestions": [],
            "closed_blocks": [],
            "switch_commands": [],
            "route_requests": [
                {"line": "Green", "switch_id": "76", "position": "normal"},
                {"line": "Red", "switch_id": "15", "position": "reverse"},
            ],
        }}
        mapped = ctc_to_track_controller(sent, "Green")
        self.assertEqual(mapped["route_requests"], [
            {"block": _green("76"), "value": "normal"},
        ])
        self.assertEqual(mapped["switch_commands"], [])
        # The HW shape, for Red.
        from common.harness.hw_wayside_edges import (
            ctc_to_track_controller as hw_ctc,
        )
        hw = hw_ctc(sent, "Red")
        self.assertEqual(hw["route_requests"], [
            {"line": "Red", "switch_id": "15", "position": "reverse"},
        ])
        self.assertEqual(hw["switch_commands"], [])
        # A request is not filtered against a command for the same
        # switch.
        both = {"track_controller": {**sent["track_controller"],
                "switch_commands": [{"line": "Green", "switch_id": "76",
                                     "position": "reverse"}]}}
        mapped = ctc_to_track_controller(both, "Green")
        self.assertEqual(len(mapped["route_requests"]), 1)
        self.assertEqual(len(mapped["switch_commands"]), 1)

    def test_a_ctc_that_sends_no_requests_maps_to_none(self) -> None:
        """Check a CTC that sends no requests maps to none."""
        mapped = ctc_to_track_controller({"track_controller": {
            "suggestions": [], "closed_blocks": [], "switch_commands": [],
        }}, "Green")
        self.assertEqual(mapped["route_requests"], [])

    def test_two_suggestions_for_one_block_take_the_lower_of_each(
        self,
    ) -> None:
        """Check two suggestions for one block take the lower of each.
        """
        mapped = ctc_to_track_controller({"track_controller": {
            "suggestions": [
                suggestion("64", 12, 1),
                {**suggestion("64", 9, 3), "train_id": "G2"},
            ],
            "closed_blocks": [],
            "switch_commands": [],
        }}, "Green")
        self.assertEqual(mapped["suggestions"], [
            {"block": _green("64"),
             "value": {"speed_mps": 9, "authority_blocks": 1}},
        ])

    def test_the_track_models_read_back_by_the_controllers_names(
        self,
    ) -> None:
        """Check the track models read back by the controllers names."""
        mapped = track_model_to_track_controller({"controller": {
            "block_occupancy": {
                "GREEN K-63": True, "GREEN K-64": False, "RED C-9": True,
                "BLUE A-1": True,
            },
            # Switch Green 62 has its point on 63 and its light on 64.
            "switch_states": {"GREEN K-63": "REVERSE"},
            "crossing_states": {"GREEN K-65": True},
            "signal_states": {"GREEN K-63": "SUPER_GREEN"},
        }}, "Green", self.names, self.devices)
        self.assertEqual(mapped, {
            "occupied_blocks": [_green("63")],
            "switch_positions": [
                {"block": _green("62"), "value": "reverse"},
            ],
            "crossings_active": [{"block": _green("65"), "value": True}],
            "signal_aspects": [
                {"block": _green("62"), "value": "super_green"},
            ],
        })

    def test_commands_to_the_track_model_by_its_names(self) -> None:
        """Check commands to the track model by its names."""
        mapped = track_controller_to_track_model(wayside_outputs(
            circuits={"63": (12, 2), "64": (12, 1)},
            switches={"62": "normal"},
            lights={"62": "yellow"},
        ), self.names, self.devices)
        self.assertEqual(mapped, {
            "commanded_speed_mps": {"GREEN K-63": 12.0, "GREEN K-64": 12.0},
            "commanded_authority": {"GREEN K-63": 2, "GREEN K-64": 1},
            "switch_commands": {"GREEN K-63": "NORMAL"},
            "crossing_commands": {},
            "signal_commands": {"GREEN K-63": "YELLOW"},
        })
        # Commanded speed is a float on the track signal (R24).
        speed = mapped["commanded_speed_mps"]["GREEN K-63"]
        self.assertIsInstance(speed, float)

    def test_a_switch_no_layout_lists_is_an_error(self) -> None:
        """Check a switch no layout lists is an error."""
        with self.assertRaises(KeyError):
            track_controller_to_track_model(
                wayside_outputs(switches={"63": "normal"}),
                self.names, self.devices,
            )

    def test_reports_to_the_ctc_office(self) -> None:
        """Check reports to the CTC office."""
        mapped = track_controller_to_ctc(
            wayside_outputs(ready=False, occupied=("64",))
        )
        self.assertEqual(mapped["waysides"], [{
            "wayside_id": "GTC-03", "line": "Green", "ready": False,
            "reason": "no PLC program",
        }])
        self.assertEqual(len(mapped["occupancy"]), 5)
        self.assertEqual(
            [each["block_id"] for each in mapped["occupancy"]
             if each["occupied"]],
            ["64"],
        )
        self.assertEqual(mapped["switches"], [
            {"line": "Green", "switch_id": "62", "position": "normal"},
        ])
        self.assertEqual(mapped["crossings"], [
            {"line": "Green", "crossing_id": "65", "state": "active"},
        ])
        # The aspect the light shows, upper-cased, named by its switch.
        self.assertEqual(mapped["signals"], [
            {"line": "Green", "signal_id": "62", "aspect": "RED"},
        ])

    def test_every_aspect_reaches_the_ctc_office_and_none_is_left_out(
        self,
    ) -> None:
        """Check every aspect reaches the CTC office and none is left
        out.
        """
        for aspect in ("red", "yellow", "green", "super_green"):
            with self.subTest(aspect=aspect):
                outputs = wayside_outputs()
                for entry in outputs["ctc_reports"][0]["blocks"]:
                    if entry["value"]["signal_aspect"] is not None:
                        entry["value"]["signal_aspect"] = aspect
                self.assertEqual(
                    track_controller_to_ctc(outputs)["signals"],
                    [{"line": "Green", "signal_id": "62",
                      "aspect": aspect.upper()}],
                )
        # A light with no read-back is not reported.
        outputs = wayside_outputs()
        for entry in outputs["ctc_reports"][0]["blocks"]:
            entry["value"]["signal_aspect"] = None
        self.assertEqual(track_controller_to_ctc(outputs)["signals"], [])

    def test_a_line_is_ready_once_every_wayside_on_it_is(self) -> None:
        """Check a line is ready once every wayside on it is."""
        def wayside(line: str, ready: bool) -> dict[str, Any]:
            return {"wayside_id": "X", "line": line, "ready": ready,
                    "reason": ""}

        self.assertFalse(line_ready([], "Green"))
        self.assertFalse(line_ready([wayside("Red", True)], "Green"))
        self.assertFalse(line_ready(
            [wayside("Green", True), wayside("Green", False)], "Green"
        ))
        self.assertTrue(line_ready(
            [wayside("Green", True), wayside("Red", False)], "Green"
        ))


class CtcEdgesTest(unittest.TestCase):
    """Into the CTC Office: every Track Controller, and ticket sales."""

    def test_reports_of_both_track_controllers_are_joined(self) -> None:
        """Check reports of both track controllers are joined."""
        green = track_controller_to_ctc(wayside_outputs(occupied=("64",)))
        red = {
            "occupancy": [{"line": "Red", "block_id": "9",
                           "occupied": True}],
            "switches": [],
            "crossings": [{"line": "Red", "crossing_id": "11",
                           "state": "inactive"}],
            "signals": [{"line": "Red", "signal_id": "9",
                         "aspect": "SUPER_GREEN"}],
            "waysides": [{"wayside_id": "RTC-01", "line": "Red",
                          "ready": False, "reason": "no PLC program"}],
        }
        merged = merge_ctc_inputs([green, red])
        for field in ("occupancy", "switches", "crossings", "signals",
                      "waysides"):
            self.assertEqual(merged[field], green[field] + red[field])
        self.assertTrue(line_ready(merged["waysides"], "Green"))
        self.assertFalse(line_ready(merged["waysides"], "Red"))
        self.assertEqual(merge_ctc_inputs([]), {
            "occupancy": [], "switches": [], "crossings": [],
            "signals": [], "waysides": [],
        })

    def test_ticket_sales_leave_out_stations_that_sold_none(self) -> None:
        """Check ticket sales leave out stations that sold none."""
        self.assertEqual(
            track_model_to_ctc({"ctc": {"tickets_sold_now": {
                "GLENBURY": 0, "DORMONT": 4,
            }}}),
            {"ticket_sales": {"DORMONT": 4}},
        )
        for bad in (-1, 1.5, True, "2"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                track_model_to_ctc(
                    {"ctc": {"tickets_sold_now": {"DORMONT": bad}}}
                )
        with self.assertRaises(KeyError):
            track_model_to_ctc({})

    def test_unsent_sales_wait_and_add_up(self) -> None:
        """Check unsent sales wait and add up."""
        sales = TicketSales()
        sales.add({"ctc": {"tickets_sold_now": {"DORMONT": 1}}})
        self.assertEqual(sales.send(), {"DORMONT": 1})
        # More sold while the CTC Office steps: they wait their turn.
        sales.add({"ctc": {"tickets_sold_now": {"DORMONT": 2}}})
        sales.delivered(True)
        self.assertEqual(sales.pending, {"DORMONT": 2})
        self.assertEqual(sales.send(), {"DORMONT": 2})
        sales.delivered(False)
        self.assertEqual(sales.send(), {"DORMONT": 2})
        sales.delivered(True)
        self.assertEqual(sales.send(), {})


class EdgeContractTest(unittest.TestCase):
    """What each edge makes, each module's own decoder accepts."""

    def setUp(self) -> None:
        self.names = BlockNames()
        self.names.learn(TRACK_MODEL_BLOCKS)
        self.devices = TrackDevices.load()

    def test_the_track_controller_takes_its_inputs(self) -> None:
        """Check the track controller takes its inputs."""
        from track_ctrl.wire import inputs_from_wire, outputs_from_wire

        # The helper is a Track Controller's outputs, as its wire has
        # it.
        outputs_from_wire(wayside_outputs(
            circuits={"63": (12, 2)}, switches={"62": "normal"},
            lights={"62": "green"},
        ))
        inputs = inputs_from_wire(json.loads(json.dumps({
            "time_s": SIM_TIME_S,
            "ctc": ctc_to_track_controller({"track_controller": {
                "suggestions": [suggestion("63", 12, 2)],
                "closed_blocks": [{"line": "Green", "block_id": "70"}],
                "switch_commands": [{"line": "Green", "switch_id": "62",
                                     "position": "reverse"}],
            }}, "Green"),
            "track_model": track_model_to_track_controller({"controller": {
                "block_occupancy": {"GREEN K-63": True},
                "switch_states": {"GREEN K-63": "NORMAL"},
                "crossing_states": {"GREEN K-65": False},
                "signal_states": {"GREEN K-63": "RED"},
            }}, "Green", self.names, self.devices),
        })))
        self.assertEqual(len(inputs.ctc.suggestions), 1)
        self.assertEqual(len(inputs.track_model.occupied_blocks), 1)

    def test_the_track_model_takes_its_commands(self) -> None:
        """Check the track model takes its commands."""
        from track_model.wire import decode_inputs

        commands = track_controller_to_track_model(wayside_outputs(
            circuits={"63": (12, 2)}, switches={"62": "reverse"},
            lights={"62": "super_green"},
        ), self.names, self.devices)
        inputs = decode_inputs(json.loads(json.dumps(
            {"controller": commands, "trains": {}}
        )))
        self.assertEqual(inputs.controller.commanded_authority,
                         {"GREEN K-63": 2})

    def test_the_ctc_office_takes_its_input(self) -> None:
        """Check the CTC office takes its input."""
        sys.path.insert(0, str(_REPO / "CTC-Office"))
        try:
            from ctc.wire import inputs_from_wire
        finally:
            sys.path.remove(str(_REPO / "CTC-Office"))
        inputs = inputs_from_wire(json.loads(json.dumps({
            "track_controller": track_controller_to_ctc(
                wayside_outputs(occupied=("64",))
            ),
        })))
        self.assertEqual(len(inputs.track_controller.waysides), 1)
        self.assertEqual(inputs.track_controller.crossings[0].state,
                         "active")

    def test_the_ctc_office_takes_the_track_models_sales(self) -> None:
        # Every station the Track Model sells at is one the CTC Office
        # knows: it refuses any other (R52), and no Blue Line station
        # reaches it (R67).
        """Check the CTC office takes the track models sales."""
        from track_model.interface import TrackConfig
        from track_model.model import TrackModel
        from track_model.module_process import layout_paths
        from track_model.wire import decode_inputs, encode_outputs

        sys.path.insert(0, str(_REPO / "CTC-Office"))
        try:
            from ctc.model import StubCtcOffice
            from ctc.wire import inputs_from_wire
        finally:
            sys.path.remove(str(_REPO / "CTC-Office"))
        model = TrackModel(TrackConfig(layout_paths(),
                                       tickets_per_minute=600.0))
        # Ticket demand on each line opens when its first train appears.
        trains = {
            "G1": placement_report("GREEN K-63"),
            "R1": placement_report("RED C-9"),
        }
        outputs = encode_outputs(model.step(DT_S, decode_inputs(
            {"controller": {}, "trains": trains}, SIM_TIME_S
        )))
        sales = TicketSales()
        sales.add(json.loads(json.dumps(outputs)))
        sold = sales.send()
        self.assertGreater(len(sold), 10)
        inputs = inputs_from_wire(json.loads(json.dumps({
            "track_model": {"ticket_sales": sold},
        })))
        StubCtcOffice().validate_inputs(inputs)


class SystemEdgesTest(unittest.TestCase):
    """Real edges for the wired modules, stub edges for the rest."""

    def setUp(self) -> None:
        self.edges = SystemEdges()
        self.tick = 1
        self.events = self.complete({
            CTC_OFFICE: {"new_trains": [
                {"train_id": "G1", "line": "Green"},
                {"train_id": "R1", "line": "Red"},
            ]},
            TRACK_MODEL: track_model_outputs(),
        })

    def complete(self, fresh: dict[str, Any]) -> list[Any]:
        """End the current tick with these new outputs."""
        events = self.edges.tick_completed(
            self.tick, SIM_TIME_S + self.tick * DT_S, fresh
        )
        self.tick += 1
        return events

    def inputs(self, consumer: str, outputs: dict) -> dict[str, Any]:
        """``consumer``'s inputs for the next tick."""
        return self.edges.inputs_for(
            consumer, self.tick, SIM_TIME_S + self.tick * DT_S, outputs
        )

    def test_release_is_logged(self) -> None:
        """Check release is logged."""
        self.assertEqual(
            [event[1:] for event in self.events],
            [("TRAIN_ADDED", "G1 on Green"), ("TRAIN_ADDED", "R1 on Red")],
        )

    def test_track_model_places_each_train_at_its_yard_exit(self) -> None:
        """Check track model places each train at its yard exit."""
        inputs = self.inputs(TRACK_MODEL, {})
        self.assertEqual(inputs["trains"], {
            "G1": placement_report("GREEN K-63"),
            "R1": placement_report("RED C-9"),
        })
        # No Track Controller has replied: nothing is commanded.
        self.assertEqual(inputs["controller"], {})

    def test_track_model_takes_the_train_models_report(self) -> None:
        """Check track model takes the train models report."""
        trains = self.inputs(TRACK_MODEL, {TRAIN_MODEL: {"trains": {
            "G1": {"track": track_outputs(), "controller": report()},
            "R1": {"track": track_outputs(block_id=""),
                   "controller": report()},
        }}})["trains"]
        self.assertEqual(trains["G1"]["block_id"], "GREEN K-64")
        self.assertTrue(trains["G1"]["doors_open"])
        # No block reported yet: still waiting where it was placed.
        self.assertEqual(trains["R1"], placement_report("RED C-9"))

    def test_track_model_takes_the_track_controllers_commands(
        self,
    ) -> None:
        """Check track model takes the track controllers commands."""
        controller = self.inputs(TRACK_MODEL, {
            TRACK_CONTROLLER_SW: wayside_outputs(
                circuits={"63": (12, 2)}, lights={"62": "green"}
            ),
        })["controller"]
        self.assertEqual(controller["commanded_authority"],
                         {"GREEN K-63": 2})
        self.assertEqual(controller["signal_commands"],
                         {"GREEN K-63": "GREEN"})
        self.assertNotIn("heater_commands", controller)

    def test_track_controller_takes_the_track_models_read_back(
        self,
    ) -> None:
        """Check track controller takes the track models read back."""
        self.assertEqual(self.inputs(TRACK_CONTROLLER_SW, {}), {
            "ctc": {"closed_blocks": [], "switch_commands": [],
                    "route_requests": [], "suggestions": []},
            "track_model": {"occupied_blocks": [], "switch_positions": [],
                            "crossings_active": [], "signal_aspects": []},
        })
        inputs = self.inputs(TRACK_CONTROLLER_SW, {
            TRACK_MODEL: track_model_outputs(("GREEN K-64", "RED C-9")),
        })
        # Both lines: every Track Controller runs both.
        self.assertEqual(
            inputs["track_model"]["occupied_blocks"],
            [_green("64"), {"line": "Red", "block_id": "9"}])

    def test_readiness_is_logged_as_it_changes(self) -> None:
        """Check readiness is logged as it changes."""
        edges = SystemEdges()

        def complete(tick: int, fresh: dict[str, Any]) -> list[Any]:
            for outputs in fresh.values():
                if "ctc_reports" in outputs:
                    # The line's two other waysides, ready throughout.
                    outputs["ctc_reports"] += [
                        {**wayside_outputs()["ctc_reports"][0],
                         "wayside_id": wayside_id, "blocks": []}
                        for wayside_id in ("GTC-01", "GTC-02")
                    ]
            return edges.tick_completed(tick, SIM_TIME_S + tick * DT_S,
                                        fresh)

        self.assertEqual(complete(1, {TRACK_MODEL: track_model_outputs()}),
                         [])
        self.assertEqual(
            complete(2, {TRACK_CONTROLLER_SW: wayside_outputs(
                ready=False)}),
            [(TRACK_CONTROLLER_SW, "WAYSIDES_NOT_READY",
              "Green: GTC-03: no PLC program")],
        )
        self.assertEqual(
            complete(3, {TRACK_CONTROLLER_SW: wayside_outputs(
                ready=False)}),
            [],
        )
        self.assertEqual(
            complete(4, {TRACK_CONTROLLER_SW: wayside_outputs()}),
            [(TRACK_CONTROLLER_SW, "WAYSIDES_READY", "Green")],
        )

    def test_the_ctc_office_takes_the_track_controllers_reports(
        self,
    ) -> None:
        """Check the CTC office takes the track controllers reports."""
        self.assertEqual(self.inputs(CTC_OFFICE, {}), {
            "track_controller": {"occupancy": [], "switches": [],
                                 "crossings": [], "signals": [],
                                 "waysides": []},
            "track_model": {"ticket_sales": {}},
        })
        sent = wayside_outputs(occupied=("64",))
        inputs = self.inputs(CTC_OFFICE, {
            TRACK_CONTROLLER_SW: sent,
            # The HW controller has not reported yet.
        })
        expected = track_controller_to_ctc(sent)
        # The line is not ready by its one loaded wayside alone.
        waysides = inputs["track_controller"].pop("waysides")
        self.assertEqual(waysides[-1:], expected.pop("waysides"))
        self.assertEqual(
            [(each["wayside_id"], each["ready"]) for each in waysides],
            [("GTC-01", False), ("GTC-02", False), ("GTC-03", True)])
        self.assertEqual(inputs["track_controller"], expected)

    def test_the_track_controller_takes_the_ctc_offices_suggestions(
        self,
    ) -> None:
        """Check the track controller takes the CTC offices suggestions.
        """
        inputs = self.inputs(TRACK_CONTROLLER_SW, {CTC_OFFICE: {
            "track_controller": {
                "suggestions": [suggestion("63", 12, 2),
                                suggestion("64", 12, 1)],
                "closed_blocks": [],
                "switch_commands": [],
            },
            "clock_paused": False,
            "clock_speedup": True,
            "new_trains": [],
            "retired_trains": [],
        }})
        self.assertEqual(inputs["ctc"]["suggestions"], [
            {"block": _green("63"),
             "value": {"speed_mps": 12, "authority_blocks": 2}},
            {"block": _green("64"),
             "value": {"speed_mps": 12, "authority_blocks": 1}},
        ])

    def test_each_ticket_sale_reaches_the_ctc_office_once(self) -> None:
        """Check each ticket sale reaches the CTC office once."""
        def sold(**sales: int) -> dict[str, Any]:
            return {**track_model_outputs(),
                    "ctc": {"tickets_sold_now": sales}}

        def sent() -> dict[str, int]:
            return self.inputs(CTC_OFFICE, {})["track_model"][
                "ticket_sales"]

        self.complete({TRACK_MODEL: sold(GLENBURY=2, DORMONT=0)})
        self.assertEqual(sent(), {"GLENBURY": 2})
        # The CTC Office stepped on them: gone.
        self.complete({CTC_OFFICE: {}, TRACK_MODEL: sold(DORMONT=1)})
        self.assertEqual(sent(), {"DORMONT": 1})
        # It refused that tick: sent again, with the next tick's.
        self.complete({TRACK_MODEL: sold(DORMONT=2, GLENBURY=1)})
        self.assertEqual(sent(), {"DORMONT": 3, "GLENBURY": 1})
        # A Track Model that misses a tick sells nothing on it, and
        # its last outputs are never counted twice.
        self.complete({CTC_OFFICE: {}})
        self.assertEqual(sent(), {})

    def test_train_model_takes_a_train_once_fed(self) -> None:
        """Check train model takes a train once fed."""
        self.assertEqual(self.inputs(TRAIN_MODEL, {})["trains"], {})
        trains = self.inputs(TRAIN_MODEL, {
            TRACK_MODEL: track_model_outputs(feeds={"G1": feed()}),
            TRAIN_CONTROLLER_SW: {"trains": {"G2": commands()}},
        })["trains"]
        self.assertEqual(set(trains), {"G1"})
        self.assertEqual(trains["G1"]["line"], "Green")
        self.assertEqual(trains["G1"]["controller"], dict(INERT_COMMANDS))
        self.assertEqual(trains["G1"]["track"]["track_info"]["block_id"],
                         "64")

    def test_train_model_gets_each_trains_commands(self) -> None:
        # G1, released first, is the HW train; only its own Train
        # Controller's commands count.
        """Check train model gets each trains commands."""
        trains = self.inputs(TRAIN_MODEL, {
            TRACK_MODEL: track_model_outputs(feeds={"G1": feed()}),
            TRAIN_CONTROLLER_HW: {"trains": {"G1": commands()}},
        })["trains"]
        self.assertEqual(trains["G1"]["controller"]["power_cmd_w"], 1200.0)
        trains = self.inputs(TRAIN_MODEL, {
            TRACK_MODEL: track_model_outputs(feeds={"G1": feed()}),
            TRAIN_CONTROLLER_SW: {"trains": {"G1": commands()}},
        })["trains"]
        self.assertEqual(trains["G1"]["controller"], dict(INERT_COMMANDS))

    def test_controller_takes_a_train_once_reported(self) -> None:
        """Check controller takes a train once reported."""
        self.assertEqual(
            self.inputs(TRAIN_CONTROLLER_SW, {})["trains"], {}
        )
        outputs = {
            TRAIN_MODEL: {"trains": {
                "G1": {"controller": report(), "track": {}},
                "R1": {"controller": report(), "track": {}},
            }},
            TRACK_MODEL: track_model_outputs(seen={"G1": "SUPER_GREEN"}),
        }
        # G1, released first, is the one HW train, on the Green Line;
        # R1 is SW, on the Red.
        trains = self.inputs(TRAIN_CONTROLLER_HW, outputs)["trains"]
        self.assertEqual(set(trains), {"G1"})
        self.assertEqual(trains["G1"]["line"], "Green")
        self.assertEqual(
            trains["G1"]["inputs"]["signal_light_ahead"], "SUPER_GREEN"
        )
        self.assertEqual(trains["G1"]["inputs"]["actual_speed"], 4.5)
        trains = self.inputs(TRAIN_CONTROLLER_SW, outputs)["trains"]
        self.assertEqual(set(trains), {"R1"})
        self.assertEqual(trains["R1"]["line"], "Red")

    def test_no_light_is_sent_on_a_tick_none_is_seen(self) -> None:
        """Check no light is sent on a tick none is seen."""
        trains = self.inputs(TRAIN_CONTROLLER_HW, {
            TRAIN_MODEL: {"trains": {"G1": {"controller": report()}}},
            TRACK_MODEL: track_model_outputs(seen={"G1": None}),
        })["trains"]
        self.assertNotIn("signal_light_ahead", trains["G1"]["inputs"])

    def test_a_train_that_leaves_the_track_leaves_every_input(
        self,
    ) -> None:
        """Check a train that leaves the track leaves every input."""
        self.complete({TRACK_MODEL: track_model_outputs(
            ("GREEN K-63",), feeds={"G1": feed()})})
        events = self.complete({TRACK_MODEL: track_model_outputs()})
        self.assertEqual(events, [("harness", "TRAIN_LEFT_TRACK", "G1")])
        self.assertEqual(self.complete({TRACK_MODEL: track_model_outputs()}),
                         [])
        outputs = {
            TRAIN_MODEL: {"trains": {"G1": {"controller": report(),
                                            "track": track_outputs()}}},
            TRACK_MODEL: track_model_outputs(feeds={"G1": feed()}),
        }
        self.assertNotIn("G1", self.inputs(TRACK_MODEL, outputs)["trains"])
        self.assertNotIn("G1", self.inputs(TRAIN_MODEL, outputs)["trains"])
        self.assertNotIn(
            "G1", self.inputs(TRAIN_CONTROLLER_SW, outputs)["trains"]
        )

    def test_explicit_stubs_get_producers_outputs_whole(self) -> None:
        """Check explicit stubs get producers outputs whole."""
        outputs = {TRAIN_MODEL: {"tick": 1}, CTC_OFFICE: {"tick": 1}}
        self.assertEqual(
            SystemEdges(wired=()).inputs_for(
                TRAIN_CONTROLLER_HW, 1, 18000.1, outputs
            ),
            {TRAIN_MODEL: {"tick": 1}},
        )

    def test_one_trains_rejection_is_logged_by_name(self) -> None:
        """Check one trains rejection is logged by name."""
        events = self.complete({
            TRAIN_MODEL: {"trains": {}, "rejected": {"G1": "too fast"}},
        })
        self.assertEqual(
            events, [(TRAIN_MODEL, "TICK_REJECTED", "G1: too fast")]
        )

    def test_retired_trains_leave_every_input(self) -> None:
        """Check retired trains leave every input."""
        self.complete({
            CTC_OFFICE: {"retired_trains": [{"train_id": "G1"}]},
        })
        self.assertEqual(
            set(self.inputs(TRACK_MODEL, {})["trains"]), {"R1"}
        )


if __name__ == "__main__":
    unittest.main()
