"""Test harness state for the Train Model test UI.

The harness supplies every input the Train Model would otherwise receive
from the Track Model and the Train Controller, and drives the clock, so
the module can be run and graded on its own. It runs in the test UI's
own process and reaches the module only through its boundary, over a
link (``train_model/link.py``): it sends ``TrainModelInputs`` each tick
and reads back only ``TrainModelOutputs``. Failures are set only in the
Train Model window; the test UI sees their effect in the outputs.

The harness drives every train in the Train Model: each tick steps all
of them, each with its own rows and its own stand-ins. The page shows
and edits the selected train. Trains are added and removed over the
link; a new one takes the next ID in the series ``T-1``, ``T-2``, ...,
and the last one cannot be removed.

Rows are built from the interface dictionary (v0.2). Array-valued
signals are presented as one row per element: ``Light Command``
(``bool[2]``) becomes the interior and exterior rows, ``Door command``
(``bool[2]``) becomes left and right, and the ``Track Signal`` struct is
flattened into its fields.

Controls read back live state from the outputs, with staged edits marked
pending. Sending applies every train's edits and advances one tick.
Later ticks reuse the last accepted inputs. The step that boards
passengers consumes the count at rest with a door open. Until then, the
count stays in its row. A later boarding event needs a new count.

Time comes from the shared simulation clock (``utils/system_clock.py``).
The module steps once per clock tick, and dt is the clock's fixed tick
length. ``ClockDriver`` ticks the clock in real time while it runs, at
1x or 10x; sending and advancing tick it by hand. Speed changes how
often ticks happen, never dt (D006).

A step is checked before its tick, with the module's own input rules
and for a reachable module, so input the module would reject never
advances the shared clock. Every ``DRIFT_CHECK_TICKS`` clock ticks the
harness compares the clock with the steps the module accepted and
reports any gap as drift.

As the stand-in Track Model, the harness loads the Blue Line by default
(``train_model/track_stub.py``): the track rows follow the train from
block to block, and an edit to one lasts until the next block change.
As the stand-in Train Controller, it limits the train's speed
(``train_model/speed_limiter.py``): the power sent each tick is the
entered power, lowered as needed to hold the speed at or below the
vehicle's maximum speed and the speed limit. The rows keep the entered
commands; only what is sent is limited. It also holds the station dwell
(D007): once a door opens with the train at rest at a station, it sends
no power, the service brake and the open doors for ``DWELL_S``, whatever
is entered, once per stop.

The output table shows the signals the Train Controller and the Track
Model act on; the passthroughs the Train Model window already shows are
left out of it.
"""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path
from typing import Any, Literal, cast

from PySide6.QtCore import Property, QObject, Signal, Slot

from train_model.interface import (
    Beacon,
    ControllerCommands,
    TrackInfo,
    TrackInputs,
    TrackSignal,
    TrainConfig,
    TrainModelInputs,
    TrainModelOutputs,
)
from train_model.link import FIRST_TRAIN_ID, LinkError, LocalLink, SocketLink
from train_model.model import MAX_COUNT, InvalidTimeStepError, TrainModel
from train_model.speed_limiter import SpeedLimiter
from train_model.track_stub import TrackStub, load_blue_line

# The simulation clock is shared by every module, so it lives in the
# repository-level utils/ package.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from utils.clock_driver import ClockDriver  # noqa: E402
from utils.beacon_codec import encode_beacon  # noqa: E402
from utils.system_clock import (  # noqa: E402
    ALLOWED_SPEEDS,
    DEFAULT_START_TIME_S,
    SystemClock,
)

#: Inputs, in interface-dictionary order. ``kind`` drives which editor
#: the view renders; ``unit`` is empty where the signal is
#: dimensionless. The rows use display units; staged commands use SI.
INPUT_SPEC: tuple[dict[str, Any], ...] = (
    {"name": "power_command", "kind": "float", "unit": "kW"},
    {
        "name": "service_brake_command",
        "kind": "bool",
        "unit": "",
    },
    {
        "name": "emergency_brake_command",
        "kind": "bool",
        "unit": "",
    },
    {
        "name": "interior_light_command",
        "kind": "bool",
        "unit": "",
    },
    {
        "name": "exterior_light_command",
        "kind": "bool",
        "unit": "",
    },
    {"name": "left_door_command", "kind": "bool", "unit": ""},
    {"name": "right_door_command", "kind": "bool", "unit": ""},
    {"name": "commanded_speed", "kind": "float", "unit": "mph"},
    {"name": "authority", "kind": "int", "unit": "blocks"},
    {
        "name": "beacon_station",
        "kind": "string",
        "unit": "",
    },
    {
        "name": "beacon_platform_side",
        "kind": "string",
        "unit": "",
    },
    {
        "name": "beacon_underground",
        "kind": "bool",
        "unit": "",
    },
    {"name": "block", "kind": "string", "unit": ""},
    {"name": "grade", "kind": "float", "unit": "deg"},
    {"name": "elevation", "kind": "float", "unit": "ft"},
    {"name": "speed_limit", "kind": "float", "unit": "mph"},
    # Track circuit polarity; flipping it is a block change.
    {"name": "polarity", "kind": "bool", "unit": ""},
    # Station in the current block; empty where there is none.
    {"name": "station", "kind": "string", "unit": ""},
    # A count, edited with PositiveIntField: 0 and up.
    {"name": "passengers_boarded", "kind": "uint", "unit": ""},
    {"name": "temperature_setpoint", "kind": "float", "unit": "°F"},
    {
        "name": "announcement",
        "kind": "string",
        "unit": "",
    },
)

#: Outputs read back from the module, in interface-dictionary order:
#: the signals the Train Controller and the Track Model act on. Outputs
#: the Train Model window already shows (brakes, doors, lights, cabin
#: temperature, speeds, authority, beacon) and the block-change flag
#: are left out.
_OUTPUT_SPEC: tuple[tuple[str, str, str], ...] = (
    ("position_block", "string", ""),
    ("position_offset", "float", "ft"),
    ("passenger_capacity", "int", ""),
)

# Shown where the module reports no block.
_NONE_SHOWN = "—"

#: What the stand-in producers send before anything has been entered:
#: a lit train at rest with its doors closed, no power and the cabin
#: set to 70 °F. A loaded track adds its first block, the next station,
#: and a commanded speed and authority (``TrackStub.start_signal``).
_INITIAL_COMMANDS: dict[str, Any] = {
    "power_command": 0.0, "service_brake_command": False,
    "emergency_brake_command": False,
    "interior_light_command": True,
    "exterior_light_command": True,
    "left_door_command": False, "right_door_command": False,
    "commanded_speed": 0.0, "authority": 0,
    "beacon_station": "", "beacon_platform_side": "L",
    "beacon_underground": False, "block": "", "grade": 0.0,
    "elevation": 0.0, "speed_limit": 0.0, "polarity": False,
    "station": "", "passengers_boarded": 0,
    "temperature_setpoint": (70.0 - 32.0) * 5.0 / 9.0,
    "announcement": "",
}

# Float outputs are shown to this many decimal places.
_OUTPUT_DECIMALS = 3

_DISPLAY_FACTORS = {"mph": 2.236936, "ft": 3.280840, "kW": 0.001}

#: Clock ticks between drift checks.
DRIFT_CHECK_TICKS = 30

#: Station dwell in seconds, fixed (D007). The stand-in Train Controller
#: holds the train at a station this long once a door opens there.
DWELL_S = 45.0

# The step was not tried: the Train Model process is not reachable.
_NOT_CONNECTED = "Train Model is not running"
# Shown in the header while the Train Model serves another test UI.
_REFUSED = "Another test UI open"

#: Either link: in this process (tests) or in the Train Model process.
Link = LocalLink | SocketLink


def _output_values(outputs: TrainModelOutputs) -> dict[str, Any]:
    """Output rows' backend values, keyed by row name."""
    ctl, trk, beacon = outputs.controller, outputs.track, (
        outputs.controller.beacon
    )
    return {
        "emergency_brake_state": ctl.emergency_brake_active,
        "service_brake_state": ctl.service_brake_active,
        "left_door_state": ctl.door_left_open,
        "right_door_state": ctl.door_right_open,
        "interior_light_state": ctl.interior_lights_on,
        "exterior_light_state": ctl.exterior_lights_on,
        "cabin_temp": ctl.cabin_temp_c,
        "commanded_speed": ctl.commanded_speed_mps,
        "authority": ctl.authority_blocks,
        "beacon_station": beacon.station_name if beacon else "",
        "beacon_platform_side": beacon.platform_side if beacon else "",
        "beacon_underground": beacon.underground if beacon else False,
        "position_block": trk.block_id or _NONE_SHOWN,
        "position_offset": trk.offset_m,
        "actual_speed": ctl.actual_speed_mps,
        "passenger_capacity": trk.passenger_capacity,
        "block_changed": trk.block_changed,
    }


def _live_values(outputs: TrainModelOutputs) -> dict[str, Any]:
    """Input rows that read back what the train is actually doing.

    A null readback (the track signal under pickup failure) leaves its
    row showing the entered value.
    """
    ctl = outputs.controller
    values = {
        "service_brake_command": ctl.service_brake_active,
        "emergency_brake_command": ctl.emergency_brake_active,
        "interior_light_command": ctl.interior_lights_on,
        "exterior_light_command": ctl.exterior_lights_on,
        "left_door_command": ctl.door_left_open,
        "right_door_command": ctl.door_right_open,
        "commanded_speed": ctl.commanded_speed_mps,
        "authority": ctl.authority_blocks,
    }
    return {
        name: value for name, value in values.items()
        if value is not None
    }


# Live before the first step: a passenger can pull the brake then.
_PRE_START_LIVE = ("emergency_brake_command",)


class _Train:
    """One train's stand-in producers and the test UI's rows for it."""

    def __init__(self, track: TrackStub | None) -> None:
        self.track = track
        # The stand-in Train Controller's speed limiter.
        self.limiter = SpeedLimiter()
        self.limiting = False
        # The station dwell still to run, and whether this stop has had
        # one; the next stop begins once the train moves.
        self.dwell_left_s = 0.0
        self.dwell_served = False
        # Accepted steps since the train was added or last reset.
        self.steps = 0
        # The commands the module last accepted from these producers.
        self.accepted: dict[str, Any] = self.initial_commands()
        self.pending: dict[str, Any] = {}
        # The rows' live values, as of the last sync.
        self.live: dict[str, Any] = dict(self.accepted)
        self.emergency_override_pending = False

    def initial_commands(self) -> dict[str, Any]:
        """Return the default commands for the first block."""
        values = dict(_INITIAL_COMMANDS)
        if self.track is not None:
            values |= self.track.inputs() | self.track.start_signal()
        return values

    def restart(self) -> None:
        """Every stand-in back to its start, for a fresh train."""
        if self.track is not None:
            self.track.reset()
        self.limiter.reset()
        self.limiting = False
        self.dwell_left_s = 0.0
        self.dwell_served = False
        self.accepted = self.initial_commands()
        self.emergency_override_pending = False
        self.steps = 0

    def carries_drafts(self, send: bool) -> bool:
        """Return whether the next tick will submit pending edits.

        Args:
            send: Whether the user requested immediate submission.

        Returns:
            Whether the tick will use pending edits.
        """
        # A send, and the train's first tick while edits are pending,
        # submit the drafts. Later ticks reuse only the accepted inputs.
        return send or (self.steps == 0 and bool(self.pending))

    def next_values(self, send: bool) -> dict[str, Any]:
        """Return the inputs that the next tick will submit.

        Args:
            send: Whether the user requested immediate submission.

        Returns:
            Accepted values with any edits due to be submitted applied.
        """
        if self.carries_drafts(send):
            return self.accepted | self.pending
        return self.accepted


class TestHarnessState(QObject):
    """Stand-in producers and clock for the Train Model (page 3b)."""

    # Keep the Qt signal, property, and slot names used by the views.
    inputsChanged = Signal()  # noqa: N815
    outputsChanged = Signal()  # noqa: N815
    runControlChanged = Signal()  # noqa: N815
    inputErrorChanged = Signal()  # noqa: N815
    connectedChanged = Signal()  # noqa: N815
    driftChanged = Signal()  # noqa: N815
    rosterChanged = Signal()  # noqa: N815

    def __init__(
        self,
        link: Link,
        parent: QObject | None = None,
        *,
        track: TrackStub | None | Literal["blue_line"] = "blue_line",
    ) -> None:
        """Stand in for the producers and the clock of every train.

        Args:
            link: The link to the Train Model.
            parent: The Qt parent.
            track: The track each train follows: the Blue Line by
                default, or None to enter every track row by hand.
        """
        super().__init__(parent)
        self._link = link
        self._input_error = ""
        self._link_error = False
        self._track = load_blue_line() if track == "blue_line" else track
        # The stand-in Train Controller's speed cap: the vehicle's
        # maximum speed, or the speed limit where that is lower.
        self._v_max_mps = TrainConfig().v_max_mps
        # One set of stand-ins per train, in roster order. Until the
        # Train Model is first reached, the train it starts with.
        self._trains: dict[str, _Train] = {
            FIRST_TRAIN_ID: _Train(self._track),
        }
        # The train whose rows the page shows and edits.
        self._selected = FIRST_TRAIN_ID
        # Accepted steps since the last reset; every step moves every
        # train. Steps are checked before their tick, so a clock tick
        # without one is drift.
        self._tick = 0
        # Clock ticks the module did not take, as of the last check.
        self._drift_ticks = 0
        # Set while a send ticks the clock, so that tick carries the
        # staged edits; the tick reports whether the module took them.
        self._send_requested = False
        self._send_accepted = False
        self._clock = SystemClock()
        self._clock.add_tick_listener(self._on_clock_tick)
        self._clock.add_state_listener(self.runControlChanged.emit)
        # The driver idles while the clock is held.
        self._driver = ClockDriver(self._clock, parent=self)
        self._driver.start()
        self._sync_roster()
        self._sync_inputs()
        link.outputsChanged.connect(self._on_outputs_changed)
        link.connectedChanged.connect(self._on_connected_changed)

    # ---------------------------------------------------------------- #
    # The roster
    # ---------------------------------------------------------------- #

    @property
    def _train(self) -> _Train:
        # The selected train's stand-ins.
        return self._trains[self._selected]

    def _outputs(self, train_id: str) -> TrainModelOutputs | None:
        # One train's last outputs; None while disconnected.
        trains = self._link.trains
        return trains.get(train_id) if trains is not None else None

    def _new_track(self) -> TrackStub | None:
        # Each train follows the line on its own.
        if self._track is None:
            return None
        if all(
            train.track is not self._track
            for train in self._trains.values()
        ):
            return self._track
        return TrackStub(self._track.name, self._track.route)

    def _sync_roster(self) -> None:
        # Match the stand-ins to the Train Model's trains. While it is
        # down the stand-ins are kept, drafts and all.
        trains = self._link.trains
        if not trains or list(trains) == list(self._trains):
            return
        ids = list(self._trains)
        kept = {
            train_id: self._trains[train_id]
            for train_id in trains if train_id in self._trains
        }
        for train_id in trains:
            if train_id not in kept:
                kept[train_id] = _Train(self._new_track())
        self._trains = {train_id: kept[train_id] for train_id in trains}
        if self._selected not in self._trains:
            # The next train in the roster, else the one before it.
            index = ids.index(self._selected)
            following = [i for i in ids[index + 1:] if i in self._trains]
            before = [i for i in ids[:index] if i in self._trains]
            self._selected = (
                following[0] if following
                else before[-1] if before
                else next(iter(trains))
            )
            self._emit_train_changed()
        self.rosterChanged.emit()

    def _emit_train_changed(self) -> None:
        # Everything the page shows is the selected train's.
        self.inputsChanged.emit()
        self.outputsChanged.emit()
        self.runControlChanged.emit()

    @Property("QVariantList", notify=rosterChanged)  # type: ignore[arg-type]
    # pylint: disable-next=invalid-name
    def trainIds(self) -> list[str]:  # noqa: N802
        """Every train's ID, in roster order."""
        return list(self._trains)

    @Property(str, notify=rosterChanged)
    # pylint: disable-next=invalid-name
    def selectedTrain(self) -> str:  # noqa: N802
        """The train whose rows the page shows and edits."""
        return self._selected

    @Property(int, notify=rosterChanged)
    # pylint: disable-next=invalid-name
    def selectedIndex(self) -> int:  # noqa: N802
        """The selected train's place in the roster."""
        return list(self._trains).index(self._selected)

    @Property(bool, notify=rosterChanged)
    # pylint: disable-next=invalid-name
    def canRemoveTrain(self) -> bool:  # noqa: N802
        """Whether a train can be removed: never the last one."""
        return len(self._trains) > 1

    @Slot(str)
    # pylint: disable-next=invalid-name
    def selectTrain(self, train_id: str) -> None:  # noqa: N802
        """Show and edit one train's rows; an unknown ID is ignored.

        Args:
            train_id: ID to display in the test UI.
        """
        if train_id not in self._trains or train_id == self._selected:
            return
        self._selected = train_id
        self.rosterChanged.emit()
        self._emit_train_changed()

    @Slot(result=bool)
    # pylint: disable-next=invalid-name
    def addTrain(self) -> bool:  # noqa: N802
        """Put a new train in service and select it."""
        try:
            train_id = self._link.add_train()
        except LinkError as exc:
            self._set_input_error(str(exc), link=not self._link.connected)
            return False
        self._sync_roster()
        self.selectTrain(train_id)
        return True

    @Slot(result=bool)
    # pylint: disable-next=invalid-name
    def removeTrain(self) -> bool:  # noqa: N802
        """Take the selected train out of service; never the last."""
        try:
            self._link.remove_train(self._selected)
        except LinkError as exc:
            self._set_input_error(str(exc), link=not self._link.connected)
            return False
        self._sync_roster()
        return True

    # ---------------------------------------------------------------- #
    # The link
    # ---------------------------------------------------------------- #

    def _on_outputs_changed(self) -> None:
        self._sync_roster()
        self.outputsChanged.emit()
        self._sync_inputs()

    def _on_connected_changed(self) -> None:
        if not self._link.connected:
            # Hold a running clock as soon as the Train Model drops,
            # rather than spend a tick on a step that cannot reach it.
            if not self._clock.is_paused:
                self.setRunning(False)
                self._set_input_error(self._not_connected(), link=True)
        else:
            if self._link_error:
                self._set_input_error("")
            self._sync_roster()
            if self._tick:
                # A test UI that reconnects drives fresh trains: a
                # restarted Train Model, or one reset as this test UI
                # took it over again. Its stand-ins start fresh too, so
                # their clock, track and dwell match it. Keep drafts.
                self._restart_stand_ins()
                self._sync_inputs()
                self.inputsChanged.emit()
                self.runControlChanged.emit()
        self.connectedChanged.emit()

    def _not_connected(self) -> str:
        # Why a step cannot reach the module.
        return getattr(self._link, "refusal", "") or _NOT_CONNECTED

    def _live_input_values(self, train_id: str) -> dict[str, Any]:
        # Live controls reflect actual state instead of stored commands.
        train = self._trains[train_id]
        values = dict(train.accepted)
        outputs = self._outputs(train_id)
        if outputs is None:
            return values
        live = _live_values(outputs)
        if train.steps == 0:
            # Before the first step the module has been told nothing, so
            # the rows show the starting values the first tick sends.
            # Only a passenger can change it before then.
            live = {
                name: live[name] for name in _PRE_START_LIVE
                if name in live
            }
        return values | live

    def _sync_inputs(self) -> None:
        changed = False
        for train_id, train in self._trains.items():
            live = self._live_input_values(train_id)
            if live != train.live:
                train.live = live
                changed = changed or train_id == self._selected
        if changed:
            self.inputsChanged.emit()

    @Property(bool, notify=connectedChanged)
    def connected(self) -> bool:
        """Whether the Train Model can be reached."""
        return self._link.connected

    @Property(str, notify=connectedChanged)
    # pylint: disable-next=invalid-name
    def disconnectedReason(self) -> str:  # noqa: N802
        """The header's word for why this test UI is not connected."""
        return _REFUSED if getattr(self._link, "refusal", "") else (
            "Not connected"
        )

    # ---------------------------------------------------------------- #
    # The selected train's rows
    # ---------------------------------------------------------------- #

    @Property("QVariantList", constant=True)  # type: ignore[arg-type]
    # pylint: disable-next=invalid-name
    def inputDefinitions(self) -> list[dict[str, Any]]:  # noqa: N802
        """Keep row identities stable so ticks preserve editor focus."""
        return [
            {key: row[key] for key in ("name", "kind", "unit")}
            for row in INPUT_SPEC
        ]

    @Property("QVariantMap", notify=inputsChanged)  # type: ignore[arg-type]
    # pylint: disable-next=invalid-name
    def inputValues(self) -> dict[str, Any]:  # noqa: N802
        """Return backend values for Python callers."""
        return self._train.live | self._train.pending

    @Property("QVariantMap", notify=inputsChanged)  # type: ignore[arg-type]
    # pylint: disable-next=invalid-name
    def displayInputValues(self) -> dict[str, Any]:  # noqa: N802
        """Convert SI command values to display units."""
        return self._display_values()

    def _display_values(self) -> dict[str, Any]:
        values = self._train.live | self._train.pending
        return {
            row["name"]: self._format(
                row["kind"],
                self._to_display(row["unit"], values[row["name"]]),
                decimals=6,
            )
            for row in INPUT_SPEC
        }

    @Property(str, notify=inputErrorChanged)
    # pylint: disable-next=invalid-name
    def inputError(self) -> str:  # noqa: N802
        """Return the rejection reason while keeping drafts editable."""
        return self._input_error

    def _set_input_error(self, message: str, link: bool = False) -> None:
        # ``link``: the error is about reaching the Train Model, so a
        # reconnect clears it.
        self._link_error = link and bool(message)
        if message != self._input_error:
            self._input_error = message
            self.inputErrorChanged.emit()

    @Property("QVariantMap", notify=inputsChanged)  # type: ignore[arg-type]
    # pylint: disable-next=invalid-name
    def pendingInputs(self) -> dict[str, Any]:  # noqa: N802
        """Which displayed values have not yet been sent."""
        return {name: True for name in self._train.pending}

    @Property("QVariantList", notify=inputsChanged)  # type: ignore[arg-type]
    def inputs(self) -> list[dict[str, Any]]:
        """Editable input rows."""
        values = self._display_values()
        return [dict(row, value=values[row["name"]]) for row in INPUT_SPEC]

    @Property("QVariantList", constant=True)  # type: ignore[arg-type]
    # pylint: disable-next=invalid-name
    def outputDefinitions(self) -> list[dict[str, Any]]:  # noqa: N802
        """Stable output rows: a tick updates values, not delegates."""
        return [
            {"name": name, "kind": kind, "unit": unit}
            for name, kind, unit in _OUTPUT_SPEC
        ]

    @Property("QVariantMap", notify=outputsChanged)  # type: ignore[arg-type]
    # pylint: disable-next=invalid-name
    def outputValues(self) -> dict[str, Any]:  # noqa: N802
        """Return output values by row name, or None if disconnected."""
        return {row["name"]: row["value"] for row in self._output_rows()}

    @Property("QVariantList", notify=outputsChanged)  # type: ignore[arg-type]
    def outputs(self) -> list[dict[str, Any]]:
        """Read-only output rows; empty values while disconnected."""
        return self._output_rows()

    def _output_rows(self) -> list[dict[str, Any]]:
        outputs = self._outputs(self._selected)
        values = _output_values(outputs) if outputs is not None else {}
        return [
            {
                "name": name,
                "kind": kind,
                "unit": unit,
                "value": (
                    self._format(kind, self._to_display(unit, values[name]))
                    if name in values else None
                ),
            }
            for name, kind, unit in _OUTPUT_SPEC
        ]

    @Property(bool, notify=outputsChanged)
    # pylint: disable-next=invalid-name
    def emergencyBrakeActive(self) -> bool:  # noqa: N802
        """Return whether the selected train is emergency braking."""
        outputs = self._outputs(self._selected)
        return bool(outputs and outputs.controller.emergency_brake_active)

    # ---------------------------------------------------------------- #
    # Run control
    # ---------------------------------------------------------------- #

    @Property(bool, notify=runControlChanged)
    def running(self) -> bool:
        """Whether the simulation clock is running rather than held."""
        return not self._clock.is_paused

    @Property("QVariantList", constant=True)  # type: ignore[arg-type]
    def speeds(self) -> list[int]:
        """Speed multipliers the clock accepts, slowest first."""
        return list(ALLOWED_SPEEDS)

    @Property(int, notify=runControlChanged)
    def speed(self) -> int:
        """Clock speed multiplier; 1 is real time."""
        return self._clock.speed

    @Property(int, notify=runControlChanged)
    def tick(self) -> int:
        """Ticks elapsed since the last reset."""
        return self._tick

    @Property(float, notify=runControlChanged)
    def dt(self) -> float:
        """Seconds per tick, fixed by the clock at any speed."""
        return self._clock.tick_s

    @Property(str, notify=runControlChanged)
    def elapsed(self) -> str:
        """Simulated time of day as 24-hour ``HH:MM:SS`` (D017)."""
        total = int(
            DEFAULT_START_TIME_S + self._tick * self._clock.tick_s
            + 1e-9
        ) % 86_400
        return f"{total // 3600:02d}:{total // 60 % 60:02d}:{total % 60:02d}"

    @Property(int, notify=driftChanged)
    # pylint: disable-next=invalid-name
    def driftTicks(self) -> int:  # noqa: N802
        """Clock ticks the module has not taken, as of the last check.

        Checked every ``DRIFT_CHECK_TICKS`` clock ticks; zero while the
        module keeps time with the shared clock.
        """
        return self._drift_ticks

    @Property(str, constant=True)
    # pylint: disable-next=invalid-name
    def trackName(self) -> str:  # noqa: N802
        """Return the track name or the label for manual track entry."""
        return self._track.name if self._track is not None else "Manual"

    @Property(float, notify=runControlChanged)
    # pylint: disable-next=invalid-name
    def speedCap(self) -> float:  # noqa: N802
        """Return the selected train's accepted speed cap in mph."""
        cap_mps = self._speed_cap_mps(self._train.accepted["speed_limit"])
        return cast(float, self._to_display("mph", cap_mps))

    @Property(bool, notify=runControlChanged)
    def limiting(self) -> bool:
        """Return whether the limiter changed the last train command."""
        return self._train.limiting

    @Property(float, notify=runControlChanged)
    # pylint: disable-next=invalid-name
    def dwellLeft(self) -> float:  # noqa: N802
        """Return the selected train's remaining dwell in seconds."""
        return self._train.dwell_left_s

    @Slot(str, "QVariant")
    # pylint: disable-next=invalid-name
    def setDisplayInput(self, name: str, value: Any) -> None:  # noqa: N802
        """Convert display units to SI and stage the edited input.

        Args:
            name: Name of the input row.
            value: Value in display units.
        """
        for row in INPUT_SPEC:
            if row["name"] == name:
                self.set_input(
                    name, self._from_display(
                        row["unit"], self._coerce(row["kind"], value)
                    )
                )
                return
        raise KeyError(f"unknown input: {name}")

    def set_input(self, name: str, value: Any) -> None:
        """Stage a backend-unit value for the selected train from Python
(not a QML entry point).

        Args:
            name: Name of the input row.
            value: Value in backend units.
        """
        train = self._train
        for row in INPUT_SPEC:
            if row["name"] != name:
                continue
            coerced = self._coerce(row["kind"], value)
            if name == "emergency_brake_command":
                # Clicking False must work even if the input is already
                # False but the separate passenger latch is active.
                train.emergency_override_pending = True
            if (
                    name in train.pending
                    and train.pending[name] == coerced
            ):
                return
            train.pending[name] = coerced
            self.inputsChanged.emit()
            return
        raise KeyError(f"unknown input: {name}")

    @Slot(result=bool)
    # pylint: disable-next=invalid-name
    def sendInputs(self) -> bool:  # noqa: N802
        """Submit edited inputs or show the rejection reason.

        The tick carries every train's staged edits.
        """
        if not self._can_step(send=True):
            return False
        # Tick the clock by hand; that tick carries the staged edits.
        self._send_requested = True
        self._send_accepted = False
        try:
            self._clock.tick()
        finally:
            self._send_requested = False
        return self._send_accepted

    @Slot(bool)
    # pylint: disable-next=invalid-name
    def setRunning(self, running: bool) -> None:  # noqa: N802
        """Run or hold the simulation clock.

        Args:
            running: Whether to run the test clock.
        """
        if not running:
            self._clock.pause()
        elif self._can_step(send=False):
            self._clock.resume()

    @Slot(int)
    # pylint: disable-next=invalid-name
    def setSpeed(self, speed: int) -> None:  # noqa: N802
        """Set the clock speed multiplier; one of ``speeds``.

        Args:
            speed: Requested playback multiplier.
        """
        self._clock.set_speed(speed)

    @Slot()
    # pylint: disable-next=invalid-name
    def advanceTick(self) -> None:  # noqa: N802
        """Advance every train one tick on its last sent inputs."""
        if self._can_step(send=False):
            self._clock.tick()

    @Slot()
    # pylint: disable-next=invalid-name
    def resetModule(self) -> None:  # noqa: N802
        """Restore fresh trains, initial commands and zero counters."""
        self._set_input_error("")
        for train in self._trains.values():
            train.pending.clear()
        self._restart_stand_ins()
        try:
            self._link.reset()
        except LinkError as exc:
            self._set_input_error(str(exc), link=True)
        self._sync_inputs()
        self.inputsChanged.emit()
        self.runControlChanged.emit()

    def _restart_stand_ins(self) -> None:
        # The clock and every stand-in back to their start, for fresh
        # trains. Resetting also holds the clock; the speed is kept.
        self._clock.reset()
        if self._drift_ticks:
            self._drift_ticks = 0
            self.driftChanged.emit()
        for train in self._trains.values():
            train.restart()
        self._tick = 0

    def _on_clock_tick(self, _sim_time_s: float, tick_s: float) -> None:
        # Every module step happens on a clock tick.
        send = self._send_requested
        # Consume the request first: a rejection holds the clock, and
        # the driver may run ticks already due before it stops.
        self._send_requested = False
        if send:
            self._send_accepted = self._submit(tick_s, send=True)
        elif (
            self._submit(tick_s, send=False)
            and not any(t.pending for t in self._trains.values())
        ):
            # A pending draft keeps the error that explains why it was
            # not sent; otherwise a good tick clears a stale one.
            self._set_input_error("")
        if self._clock.tick_count % DRIFT_CHECK_TICKS == 0:
            self._check_drift()

    def _labelled(self, train_id: str, message: str) -> str:
        # Name the train an error is about once there is more than one.
        return f"{train_id}: {message}" if len(self._trains) > 1 else message

    def _can_step(self, send: bool) -> bool:
        """Check the next step before its tick; report a rejection.

        Uses the module's own input rules, which need no module state;
        nothing is sent. Input any train would reject, or a module that
        cannot be reached, holds the clock instead of ticking it.
        """
        train_id = ""
        try:
            if not self._link.connected:
                raise LinkError(self._not_connected())
            for train_id, train in self._trains.items():
                TrainModel.validate_inputs(
                    self._clock.tick_s,
                    self._build_inputs(train.next_values(send)),
                )
        except LinkError as exc:
            self.setRunning(False)
            self._set_input_error(str(exc), link=True)
            return False
        except (ValueError, InvalidTimeStepError) as exc:
            self.setRunning(False)
            self._set_input_error(self._labelled(train_id, str(exc)))
            return False
        return True

    def _check_drift(self) -> None:
        # Each accepted step advances the module by one tick, so the
        # module's time is accepted steps x dt. The boundary does not
        # report the module's own time: a step the module took whose
        # reply was lost would also show here as drift.
        drift_ticks = self._clock.tick_count - self._tick
        if drift_ticks != self._drift_ticks:
            self._drift_ticks = drift_ticks
            self.driftChanged.emit()

    def _submit(self, dt: float, send: bool) -> bool:
        """Step every train once; report a rejection.

        ``send`` applies every train's staged edits. A train's first
        tick applies its edits too.
        """
        trains = self._trains
        values = {i: t.next_values(send) for i, t in trains.items()}
        drafts = {i for i, t in trains.items() if t.carries_drafts(send)}
        # Whether this step boards, judged as the module does: at rest
        # before the step, a door open.
        before = {i: self._outputs(i) for i in trains}
        # Rejected steps leave the limiters and dwell timers intact.
        saved = {
            i: (
                t.limiter.state, t.limiting, t.dwell_left_s,
                t.dwell_served
            ) for i, t in trains.items()
        }
        train_id = ""
        try:
            entered = {}
            for train_id in trains:
                entered[train_id] = self._build_inputs(values[train_id])
                # The entered values must be valid before the limiter
                # sees them.
                TrainModel.validate_inputs(dt, entered[train_id])
            train_id = ""
            inputs = {
                i: self._dwell(i, dt, self._limit(i, dt, entered[i]))
                for i in trains
            }
            outputs = self._link.step(
                dt, inputs, clear_passenger_brake={
                    i for i in drafts
                    if trains[i].emergency_override_pending
                },
            )
        except (ValueError, InvalidTimeStepError, LinkError) as exc:
            for i, t in trains.items():
                (
                    t.limiter.state, t.limiting, t.dwell_left_s,
                    t.dwell_served
                ) = saved[i]
            self.setRunning(False)
            link = isinstance(exc, LinkError)
            message = str(exc)
            if train_id and not link:
                message = self._labelled(train_id, message)
            self._set_input_error(message, link=link)
            return False
        for i, train in trains.items():
            self._accept(train, values[i], before[i], outputs[i])
            if i in drafts:
                train.emergency_override_pending = False
                train.pending.clear()
        self._tick += 1
        if drafts:
            self._set_input_error("")
            self.inputsChanged.emit()
        self._sync_inputs()
        self.runControlChanged.emit()
        return True

    def _accept(
        self, train: _Train, values: dict[str, Any],
        before: TrainModelOutputs | None, outputs: TrainModelOutputs,
    ) -> None:
        # Record the inputs a train's step was accepted on.
        # A boarding count is consumed by the step that boards it. Sent
        # before boarding is possible, it waits in its row.
        boards = (
            before is not None
            and before.controller.actual_speed_mps == 0.0
            and (
                values["left_door_command"]
                or values["right_door_command"]
            )
        )
        train.accepted = dict(
            values, passengers_boarded=(
                0 if boards else values["passengers_boarded"]
            )
        )
        if train.track is not None and train.track.follow(
                outputs.track.offset_m
        ):
            # The model sees a block change as a polarity flip, so flip
            # the polarity sent, which the tester may have typed.
            train.accepted |= train.track.inputs() | {
                "polarity": not values["polarity"],
            }
        train.steps += 1

    def _speed_cap_mps(self, speed_limit_mps: float) -> float:
        # A speed limit of 0 means none has been entered.
        if speed_limit_mps > 0.0:
            return min(self._v_max_mps, speed_limit_mps)
        return self._v_max_mps

    def _limit(
        self, train_id: str, dt: float, inputs: TrainModelInputs,
    ) -> TrainModelInputs:
        # Stand in for the Train Controller's speed regulation: lower
        # entered power, and brake if needed, to hold the speed cap.
        train = self._trains[train_id]
        outputs = self._outputs(train_id)
        speed = outputs.controller.actual_speed_mps if outputs else 0.0
        cmd = inputs.controller
        limited = train.limiter.apply(
            dt,
            self._speed_cap_mps(inputs.track.track_info.speed_limit_mps),
            speed,
            cmd.power_cmd_w,
            cmd.service_brake,
        )
        train.limiting = limited.limiting
        return dataclasses.replace(
            inputs, controller=dataclasses.replace(
                cmd, power_cmd_w=limited.power_w,
                service_brake=limited.service_brake,
            )
        )

    def _dwell(
        self, train_id: str, dt: float, inputs: TrainModelInputs,
    ) -> TrainModelInputs:
        # Stand in for the Train Controller's station dwell (D007):
        # once a door opens with the train at rest at a station, hold
        # it there, doors open, for DWELL_S. Once per stop.
        train = self._trains[train_id]
        outputs = self._outputs(train_id)
        if outputs is None:
            return inputs
        ctl = outputs.controller
        cmd = inputs.controller
        if ctl.actual_speed_mps != 0.0:
            train.dwell_served = False
        # A door this tick opens counts too: sent with power, it would
        # otherwise let the train leave before the dwell began.
        doors_open = (
            ctl.door_left_open or ctl.door_right_open
            or cmd.door_left_open or cmd.door_right_open
        )
        at_station = bool(inputs.track.track_info.station_name)
        if (
                train.dwell_left_s == 0.0
                and not train.dwell_served
                and ctl.actual_speed_mps == 0.0
                and doors_open
                and at_station
        ):
            train.dwell_left_s = DWELL_S
        if train.dwell_left_s == 0.0:
            return inputs
        # Whole ticks, so the dwell ends exactly on a tick.
        train.dwell_left_s = max(0.0, round(train.dwell_left_s - dt, 9))
        train.dwell_served = train.dwell_left_s == 0.0
        return dataclasses.replace(
            inputs, controller=dataclasses.replace(
                cmd, power_cmd_w=0.0, service_brake=True,
                door_left_open=cmd.door_left_open or ctl.door_left_open,
                door_right_open=cmd.door_right_open or ctl.door_right_open,
            )
        )

    @staticmethod
    def _build_inputs(values: dict[str, Any]) -> TrainModelInputs:
        """Map the harness rows onto the Train Model's input types."""
        station = values["beacon_station"]
        side = values["beacon_platform_side"].upper()
        beacon: Beacon | None = None
        if station:
            if side not in ("L", "R", "LR"):
                raise ValueError(
                    f"beacon_platform_side must be L, R or LR, got {side!r}"
                )
            encode_beacon(station, side, values["beacon_underground"])
            beacon = Beacon(
                station_name=station,
                platform_side=side,
                underground=values["beacon_underground"],
            )
        return TrainModelInputs(
            controller=ControllerCommands(
                power_cmd_w=values["power_command"],
                service_brake=values["service_brake_command"],
                emergency_brake=values["emergency_brake_command"],
                interior_lights=values["interior_light_command"],
                exterior_lights=values["exterior_light_command"],
                door_left_open=values["left_door_command"],
                door_right_open=values["right_door_command"],
                temp_setpoint_c=float(values["temperature_setpoint"]),
                announcement=values["announcement"],
            ),
            track=TrackInputs(
                track_info=TrackInfo(
                    block_id=values["block"],
                    grade_deg=values["grade"],
                    elevation_m=values["elevation"],
                    speed_limit_mps=values["speed_limit"],
                    polarity=values["polarity"],
                    station_name=values["station"] or None,
                ),
                track_signal=TrackSignal(
                    commanded_speed_mps=values["commanded_speed"],
                    authority_blocks=values["authority"],
                ),
                beacon=beacon,
                passengers_boarded=values["passengers_boarded"],
            ),
        )

    @staticmethod
    def _to_display(unit: str, value: Any) -> Any:
        """Canonical display factors from truth/conventions/units.md."""
        if value is None:
            return None
        if unit == "°F":
            return value * 9 / 5 + 32
        factor = _DISPLAY_FACTORS.get(unit)
        return value * factor if factor is not None else value

    @staticmethod
    def _from_display(unit: str, value: Any) -> Any:
        if unit == "°F":
            return (value - 32) * 5 / 9
        factor = _DISPLAY_FACTORS.get(unit)
        return value / factor if factor is not None else value

    @staticmethod
    def _format(
        kind: str, value: Any, decimals: int = _OUTPUT_DECIMALS,
    ) -> Any:
        """Round a numeric output for display in its declared kind."""
        if value is None:
            return None
        if kind in ("int", "uint"):
            return round(value)
        if kind == "float":
            return round(value, decimals)
        return value

    @staticmethod
    def _coerce(kind: str, value: Any) -> Any:
        """Convert a value from QML into the type the row declares."""
        if kind == "bool":
            return bool(value)
        if kind in ("int", "uint"):
            count = int(float(value))
            # The rows could not show it; the module would refuse it.
            if abs(count) > MAX_COUNT:
                raise ValueError(f"{count} is too large for a count")
            return count
        if kind == "float":
            return float(value)
        return str(value)
