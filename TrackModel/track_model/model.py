"""Track Model implementation.

One ``step`` per tick, in this order (see ``step``):

1. Validate the whole input; reject it before anything changes.
2. Store the Track Controller's commands. Commanded speed and
   authority are this tick's alone: a block not commanded on this tick
   reads zero, so each value is delivered once and then cleared
   (truth ``signals/track-signal.md``).
3. Work out each device's actual state: what was commanded, unless a
   failure overrides it.
4. Warm or cool each section's track toward its target temperature.
5. Move trains across block boundaries from their reported offsets.
6. Sell tickets, board passengers, and build every output.

Failures have fail-safe effects:

- Any failure (broken rail, track circuit, power): the block reads as
  occupied, and its track circuit carries nothing, so a train in it gets
  0 m/s and no authority.
- Power failure, in addition: the block's switch stays where it is, its
  signal light shows RED, its crossing gates go down, and its section's
  heaters turn off.

Values marked PROVISIONAL are stand-ins for open questions, listed in
``TrackModel/README.md``.
"""

from __future__ import annotations

import dataclasses
import math
import random
from collections.abc import Mapping
from dataclasses import dataclass

from track_model.interface import (
    Block,
    BlockEdit,
    CtcOutputs,
    InvalidInputError,
    SignalAspect,
    SwitchPosition,
    TrackConfig,
    TrackControllerCommands,
    TrackControllerOutputs,
    TrackFailure,
    TrackInfo,
    TrackModelInputs,
    TrackModelOutputs,
    TrackModelSnapshot,
    TrackSignal,
    TrainFeed,
    TrainReport,
    TrainView,
    UnknownIdError,
    is_finite,
    is_whole,
)
from track_model.layout import (
    YARD,
    Layout,
    LayoutError,
    line_of_file,
    load_layout,
)

#: Safe state for a light nobody has commanded yet, or with no power.
DEFAULT_ASPECT = SignalAspect.RED
#: PROVISIONAL: the Track Model never learns door state, so a train
#: counts as stopped at a station when its speed is exactly zero.
STOPPED_SPEED_MPS = 0.0
#: Ambient temperature at or below which every section's heater is on
#: (TM-3, Track Model owner 2026-10-26).
HEATER_ON_AT_C = 0.0
#: PROVISIONAL: ambient temperature until one arrives, 20 °C (68 °F).
#: The central harness sends none, so a run where nobody sets it in the
#: Track Model window uses this. It is above HEATER_ON_AT_C, so the
#: heaters start off and agree with the temperature shown (SCRUM-149).
DEFAULT_AMBIENT_C = 20.0
#: PROVISIONAL: how far running heaters hold a section's track above
#: ambient, once warmed up.
HEATER_RISE_C = 10.0
#: PROVISIONAL: how quickly track temperature follows its target. After
#: one time constant it has closed about 63% of the gap.
TRACK_TIME_CONSTANT_S = 300.0
#: PROVISIONAL: ticket demand. No station sells until a train has been
#: on its line. ``tickets_per_minute`` is the base rate per station. It
#: is scaled by how much service the station's line offers (free spaces on its trains, weighted by how fast they run)
#: and by how long the station has gone without a train boarding.
#: Free spaces on a line that fill the boost: at or above this, the full
#: SUPPLY_GAIN applies.
SUPPLY_FULL_SPACES = 200.0
#: Extra rate at full supply: 1.0 means up to double the base rate.
SUPPLY_GAIN = 1.0
#: A train at or above this speed counts as running at full speed.
SUPPLY_FULL_SPEED_MPS = 15.0
#: A moving train counts this fraction of its free spaces; a stopped one
#: counts the rest, so faster service means a bigger boost.
SUPPLY_STOPPED_SHARE = 0.5
#: Wait at a station before the crowd starts to grow, the wait at which
#: the rate peaks, and the wait at which people give up and turn away.
WAIT_FLAT_S = 60.0
WAIT_PEAK_S = 180.0
WAIT_GIVE_UP_S = 600.0
#: Rate multiplier at the peak, and once people have given up.
WAIT_PEAK_FACTOR = 1.5
WAIT_GIVE_UP_FACTOR = 0.5
#: PROVISIONAL: how fast passengers board a stopped train, per second.
#: A full train (222) takes about 28 s, inside the 45 s dwell (D007).
#: The first passenger steps on the tick the doors open (SCRUM-150).
BOARDING_PER_S = 8.0
#: PROVISIONAL: most people waiting at one station. Past this, no more
#: tickets sell until a train takes some.
MAX_WAITING = 300
#: PROVISIONAL: a train that has not moved for this long adds no supply.
IDLE_NO_SUPPLY_S = 120.0
#: Failures that cut the block's track circuit.
CIRCUIT_DEAD = frozenset({
    TrackFailure.BROKEN_RAIL, TrackFailure.TRACK_CIRCUIT, TrackFailure.POWER,
})


@dataclass(slots=True)
class _Train:
    """What the Track Model tracks for one train between ticks."""

    block_id: str
    # Behind the train in its forward direction; YARD if it came out of
    # the yard; None if unknown.
    previous_block_id: str | None
    polarity: bool
    offset_m: float = 0.0
    actual_speed_mps: float = 0.0
    entered_this_tick: bool = True
    # Free passenger spaces, from its last report.
    free_spaces: int = 0
    # When it last came to rest; None while moving.
    still_since_s: float | None = None
    # The block it last moved out of, either way. A report naming it is
    # stale: the Train Model has not yet seen the new Track Info.
    left_block_id: str | None = None
    # The Train Model restarts its offset at 0 in each new block. The
    # true distance into the block is its offset plus this carry: the
    # overshoot after moving forward, or the block's length (less the
    # overshoot) after rolling back into it.
    carry_m: float = 0.0
    # The carry that applied in the left block, and which way the train
    # left it, so a stale report from that block can correct the carry.
    left_carry_m: float = 0.0
    left_backward: bool = False
    # Passengers allowed on so far at this stop and not yet boarded, as
    # a fraction; None while it is not stopped at a station, doors open.
    board_credit: float | None = None


class TrackModel:
    """The Track Model. Constructed as ``TrackModel(config)``."""

    # State, set by _restart(). "_cmd" is what the Track Controller last
    # commanded; the matching name without it is the device's actual
    # state, which a failure can override.
    _blocks: dict[str, Block]
    _signal_set: set[str]
    _switch_cmd: dict[str, SwitchPosition]
    _switches: dict[str, SwitchPosition]
    _crossing_cmd: dict[str, bool]
    _signal_cmd: dict[str, SignalAspect]
    _heater_cmd: dict[str, bool]                 # by section
    _track_temp_c: dict[str, float]              # by section
    _temps_started: bool
    _failures: dict[str, TrackFailure]
    _commanded_speed: dict[str, float]           # this tick's only
    _authority: dict[str, int]                   # this tick's only
    _trains: dict[str, _Train]
    _waiting: dict[str, int]
    _last_sales: dict[str, int]                  # this tick, by station
    _last_boarded_s: dict[str, float]            # elapsed time, by station
    _station_lines: dict[str, set[str]]
    _open_lines: set[str]                        # lines a train has been on
    _rng: random.Random
    _ambient_temp_c: float
    _ambient_override_c: float | None   # set in the Track Model UI
    _elapsed_s: float
    _sim_time_s: float | None           # central clock, last step
    _outputs: TrackModelOutputs

    def __init__(self, config: TrackConfig) -> None:
        """Load the layout and start with every device at rest."""
        self.config = config
        # The file each line was loaded from, so one can be replaced.
        self._line_paths: dict[str, str] = {
            line_of_file(p): p for p in config.layout_paths
        }
        self._adopt(load_layout(self._line_paths.values()))
        self._restart()

    # ------------------------------------------------------------------ #
    # Protocol
    # ------------------------------------------------------------------ #

    def step(self, dt: float, inputs: TrackModelInputs) -> TrackModelOutputs:
        """Advance one tick. Rejects invalid input before changing state."""
        self._validate(dt, inputs)
        self._elapsed_s += dt
        self._sim_time_s = inputs.sim_time_s
        self._apply_commands(inputs.controller)
        # A temperature set in the Track Model window wins over the one
        # a sender gives, until the module restarts. The central harness
        # sends none: the window is the source (G-SIG-18).
        ambient: float | None = None
        if self._ambient_override_c is not None:
            ambient = self._ambient_override_c
        elif inputs.ambient_temp_c is not None:
            ambient = inputs.ambient_temp_c
        if ambient is not None:
            self._ambient_temp_c = ambient
        self._switch_heaters(ambient)
        self._update_track_temps(dt)
        self._move_trains(inputs.trains)
        self._last_sales = self._sell_tickets(dt)
        # A train that ran into the yard this tick gets no feed.
        feeds = {
            train_id: self._feed(self._trains[train_id], report, dt)
            for train_id, report in inputs.trains.items()
            if train_id in self._trains
        }
        self._outputs = TrackModelOutputs(
            controller=self._controller_outputs(),
            ctc=self._ctc_outputs(),
            train_feeds=feeds,
            signal_seen={
                train_id: self._signal_seen(train)
                for train_id, train in self._trains.items()
            },
        )
        return self._outputs

    def snapshot(self) -> TrackModelSnapshot:
        """Return the current state for display. No side effects."""
        return TrackModelSnapshot(
            blocks=tuple(self._blocks.values()),
            switches=tuple(self._layout.switches.values()),
            signal_block_ids=self._layout.signal_block_ids,
            beacons=self._layout.beacons,
            trains=tuple(
                TrainView(
                    train_id=train_id,
                    block_id=train.block_id,
                    previous_block_id=train.previous_block_id,
                    offset_m=train.offset_m,
                    actual_speed_mps=train.actual_speed_mps,
                    polarity=train.polarity,
                )
                for train_id, train in self._trains.items()
            ),
            waiting_passengers=dict(self._waiting),
            track_circuit={
                block_id: self._track_signal(block_id)
                for block_id in self._blocks
            },
            ambient_temp_c=self._ambient_temp_c,
            elapsed_s=self._elapsed_s,
            sim_time_s=self._sim_time_s,
            outputs=self._outputs,
        )

    def set_block_failure(self, block_id: str, failure: TrackFailure) -> None:
        """Inject or clear a failure. Reported at once, between steps.

        The Track Controller read-back (occupancy, lights, gates,
        heaters) changes immediately; a train in the block feels it from
        the next step, when its feed is next built.
        """
        self._require_block(block_id)
        self._failures[block_id] = failure
        self._outputs = dataclasses.replace(
            self._outputs, controller=self._controller_outputs()
        )

    def set_ambient_temp(self, temp_c: float) -> None:
        """Set the ambient temperature from the Track Model UI.

        It replaces the temperature the test UI sends, from the next
        step until the module restarts. Track temperature follows it.
        """
        if not is_finite(temp_c):
            raise InvalidInputError("ambient temperature is not finite")
        self._ambient_override_c = temp_c
        self._ambient_temp_c = temp_c

    def edit_block(self, block_id: str, edit: BlockEdit) -> None:
        """Test only: override a block's loaded stats."""
        self._require_block(block_id)
        if not all(v is None or is_finite(v) for v in edit.values()):
            raise InvalidInputError(f"non-finite edit for {block_id}")
        if edit.length_m is not None and edit.length_m <= 0:
            raise InvalidInputError(f"length must be positive: {block_id}")
        changes = {
            name: value
            for name, value in dataclasses.asdict(edit).items()
            if value is not None
        }
        self._blocks[block_id] = dataclasses.replace(
            self._blocks[block_id], **changes
        )

    def reset(self) -> None:
        """Test only: return to the freshly loaded state."""
        self._restart()

    def load_layout_file(self, path: str) -> str:
        """Load a layout file; return the line it describes.

        The file replaces the loaded line of the same name, or adds a new
        line. The module then restarts: no trains, devices at rest. A file
        that cannot be loaded raises ``LayoutError`` and changes nothing.
        """
        line = line_of_file(path)
        line_paths = {**self._line_paths, line: path}
        try:
            layout = load_layout(line_paths.values())
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            # A block record with a missing or malformed field.
            raise LayoutError(
                f"{path}: bad layout data ({type(error).__name__}: {error})"
            ) from error
        self._line_paths = line_paths
        self._adopt(layout)
        self._restart()
        return line

    # ------------------------------------------------------------------ #
    # Devices and failures
    # ------------------------------------------------------------------ #

    def _apply_commands(self, commands: TrackControllerCommands) -> None:
        # Store commands. Commanded speed and authority are replaced
        # whole: the track circuit carries this tick's values alone, so
        # a block not commanded now reads zero and a value delivered
        # now is gone next tick. Device commands absent here keep their
        # last value. A switch only moves to its command while its
        # block has power.
        self._commanded_speed = dict(commands.commanded_speed_mps)
        self._authority = dict(commands.commanded_authority)
        self._switch_cmd.update(commands.switch_commands)
        self._crossing_cmd.update(commands.crossing_commands)
        self._signal_cmd.update(commands.signal_commands)
        # Heater commands are not applied: the Track Model switches the
        # heaters itself (D026, ``_switch_heaters``). The field stays on
        # the boundary so a sender that still fills it is not refused.
        for switch_id, position in self._switch_cmd.items():
            if not self._powered_off(switch_id):
                self._switches[switch_id] = position

    def _powered_off(self, block_id: str) -> bool:
        # Whether this block has a power failure.
        return self._failures[block_id] is TrackFailure.POWER

    def _circuit_dead(self, block_id: str) -> bool:
        # Whether this block's track circuit is out.
        return self._failures[block_id] in CIRCUIT_DEAD

    def _signal_state(self, block_id: str) -> SignalAspect:
        # The colour a light actually shows: RED without power.
        if self._powered_off(block_id):
            return DEFAULT_ASPECT
        return self._signal_cmd[block_id]

    def _gate_closed(self, block_id: str) -> bool:
        # Gates go down without power (fail-safe).
        return self._powered_off(block_id) or self._crossing_cmd[block_id]

    def _switch_heaters(self, ambient_c: float | None) -> None:
        # The Track Model switches the heaters itself (D026; TM-3, Track
        # Model owner 2026-10-26): every section's heater is on at or
        # below HEATER_ON_AT_C ambient and off above it, with no
        # hysteresis. With no ambient this tick, or one not finite, they
        # keep their last state.
        if ambient_c is None or not is_finite(ambient_c):
            return
        on = ambient_c <= HEATER_ON_AT_C
        for section_id in self._heater_cmd:
            self._heater_cmd[section_id] = on

    def _heater_on(self, section_id: str) -> bool:
        # A section's heaters run if switched on and none of its blocks
        # has lost power.
        return self._heater_cmd[section_id] and not any(
            self._powered_off(b) for b in self._sections[section_id]
        )

    def _update_track_temps(self, dt: float) -> None:
        # Each section's track temperature moves toward ambient, plus
        # HEATER_RISE_C while its heaters run. Ambient itself is input.
        if not self._temps_started:
            self._track_temp_c = {
                s: self._ambient_temp_c for s in self._sections
            }
            self._temps_started = True
        share = 1.0 - math.exp(-dt / TRACK_TIME_CONSTANT_S)
        for section_id, temp in self._track_temp_c.items():
            target = self._ambient_temp_c + (
                HEATER_RISE_C if self._heater_on(section_id) else 0.0
            )
            self._track_temp_c[section_id] = temp + (target - temp) * share

    # ------------------------------------------------------------------ #
    # Trains
    # ------------------------------------------------------------------ #

    def _move_trains(self, reports: Mapping[str, TrainReport]) -> None:
        # Place, advance or drop each train from its Train Model report.
        # A report with no block ("") is a train not on the track yet.
        on_track = {
            train_id: report for train_id, report in reports.items()
            if report.block_id
        }
        for train_id in list(self._trains):
            if train_id not in on_track:
                del self._trains[train_id]
        for train_id, report in on_track.items():
            train = self._trains.get(train_id)
            if train is None or report.block_id not in (
                train.block_id, train.left_block_id
            ):
                # New train, or placed by the test UI. One placed where
                # the yard joins the line has come out of the yard.
                switch = self._layout.switches.get(report.block_id)
                came_from = (
                    YARD if switch is not None and switch.from_yard else None
                )
                train = _Train(report.block_id, came_from, polarity=False)
                self._trains[train_id] = train
            else:
                train.entered_this_tick = False
            train.actual_speed_mps = report.actual_speed_mps
            train.free_spaces = report.passenger_capacity
            if report.actual_speed_mps != STOPPED_SPEED_MPS:
                train.still_since_s = None
            elif train.still_since_s is None:
                train.still_since_s = self._elapsed_s
            if report.block_id != train.block_id:
                # Stale report from the block this train just left: the
                # Train Model has not seen the new Track Info yet. It has
                # moved on in the old block, so the carry grows with it.
                train.carry_m = self._carry_into(
                    train, report.offset_m + train.left_carry_m
                )
                continue
            train.offset_m = report.offset_m + train.carry_m
            self._advance(train_id, train, train.offset_m)

    def _advance(self, train_id: str, train: _Train, offset_m: float) -> None:
        # Move one train across a block boundary if its true offset says
        # so. previous_block_id is the block behind the train in its
        # forward direction, so it stays correct through rollbacks.
        length = self._blocks[train.block_id].length_m
        old = train.block_id
        backward = offset_m < 0.0
        if offset_m >= length:
            target = self._layout.next_block(
                old, train.previous_block_id, self._switches
            )
            behind: str | None = old
        elif backward:
            target = self._layout.previous_block(old, train.previous_block_id)
            behind = None if target == old else self._behind(target, old)
        else:
            return
        if target is None:
            # Rails lead into the yard: the train leaves the track.
            del self._trains[train_id]
            return
        if target == old:
            return  # Dead end; the train stays where it is.
        train.previous_block_id = behind
        train.left_block_id = old
        train.left_carry_m = train.carry_m
        train.left_backward = backward
        train.block_id = target
        train.carry_m = self._carry_into(train, offset_m)
        train.offset_m = train.carry_m
        train.polarity = not train.polarity
        train.entered_this_tick = True

    def _carry_into(self, train: _Train, offset_in_left_m: float) -> float:
        # Where the train is in its new block, given its true offset in
        # the block it left: past the end going forward, or back from
        # the far end of the new block after rolling back into it.
        if train.left_backward:
            return self._blocks[train.block_id].length_m + offset_in_left_m
        assert train.left_block_id is not None
        return offset_in_left_m - self._blocks[train.left_block_id].length_m

    def _behind(self, block_id: str, ahead: str) -> str | None:
        # The block beyond block_id on the side away from ahead, following
        # the switches as set; YARD where the rails lead into the yard,
        # None at a dead end.
        beyond = self._layout.next_block(block_id, ahead, self._switches)
        if beyond is None:
            return YARD
        return None if beyond == block_id else beyond

    # ------------------------------------------------------------------ #
    # Stations
    # ------------------------------------------------------------------ #

    def _sell_tickets(self, dt: float) -> dict[str, int]:
        # Each station rolls for one new ticket per tick. The base chance
        # gives tickets_per_minute whatever the tick length (TM-1): 0.02
        # at the 0.1 s system tick for the default 12 a minute. It is
        # scaled by the trains on the station's line and by its wait.
        # Returns the tickets sold this tick by station. No running total
        # is kept.
        base = self.config.tickets_per_minute * dt / 60.0
        supply = self._line_supply()
        self._open_demand()
        sales: dict[str, int] = {}
        for station in self._waiting:
            if not self._station_lines[station] & self._open_lines:
                sales[station] = 0   # no train has run on its line yet
                continue
            chance = min(1.0, (
                base
                * self._supply_factor(station, supply)
                * self._wait_factor(station)
            ))
            sold = int(
                self._rng.random() < chance
                and self._waiting[station] < MAX_WAITING
            )
            self._waiting[station] += sold
            sales[station] = sold
        return sales

    def _open_demand(self) -> None:
        # Demand on a line starts when its first train appears, and stays
        # on. The wait at its stations is timed from that moment.
        for train in self._trains.values():
            line = self._blocks[train.block_id].line
            if line in self._open_lines:
                continue
            self._open_lines.add(line)
            for station, lines in self._station_lines.items():
                if line in lines:
                    self._last_boarded_s[station] = self._elapsed_s

    def _line_supply(self) -> dict[str, float]:
        # Free spaces on each line's trains, counted more the faster the
        # train runs; a train at rest for IDLE_NO_SUPPLY_S counts for none.
        # A line with no trains is absent.
        supply: dict[str, float] = {}
        for train in self._trains.values():
            if (train.still_since_s is not None
                    and self._elapsed_s - train.still_since_s
                    >= IDLE_NO_SUPPLY_S):
                continue   # stuck: it is not serving anyone
            line = self._blocks[train.block_id].line
            speed = min(
                abs(train.actual_speed_mps) / SUPPLY_FULL_SPEED_MPS, 1.0
            )
            share = SUPPLY_STOPPED_SHARE + (1.0 - SUPPLY_STOPPED_SHARE) * speed
            supply[line] = supply.get(line, 0.0) + train.free_spaces * share
        return supply

    def _supply_factor(self, station: str, supply: dict[str, float]) -> float:
        # 1.0 with no service; up to 1 + SUPPLY_GAIN with plenty. A station
        # on several lines counts all of them.
        spaces = sum(
            supply.get(line, 0.0) for line in self._station_lines[station]
        )
        return 1.0 + SUPPLY_GAIN * min(spaces / SUPPLY_FULL_SPACES, 1.0)

    def _wait_factor(self, station: str) -> float:
        # Flat for a short wait, rising as the crowd builds, then falling
        # as people give up and leave.
        wait = self._elapsed_s - self._last_boarded_s[station]
        if wait <= WAIT_FLAT_S:
            return 1.0
        if wait <= WAIT_PEAK_S:
            span = (wait - WAIT_FLAT_S) / (WAIT_PEAK_S - WAIT_FLAT_S)
            return 1.0 + (WAIT_PEAK_FACTOR - 1.0) * span
        span = min((wait - WAIT_PEAK_S) / (WAIT_GIVE_UP_S - WAIT_PEAK_S), 1.0)
        drop = (WAIT_PEAK_FACTOR - WAIT_GIVE_UP_FACTOR) * span
        return WAIT_PEAK_FACTOR - drop

    def _board(
        self, train: _Train, block: Block, report: TrainReport, dt: float,
    ) -> int:
        # Board only when the Train Model will accept them: stopped in a
        # station block with a door open. They step on at BOARDING_PER_S,
        # not all in one tick (SCRUM-150): one on the first tick, then
        # the rate, carried over ticks as a fraction.
        station = block.station_name
        if (station is None or not report.doors_open
                or report.actual_speed_mps != STOPPED_SPEED_MPS):
            train.board_credit = None
            return 0
        if train.board_credit is None:
            train.board_credit = 1.0
        train.board_credit += BOARDING_PER_S * dt
        allowed = int(train.board_credit)
        boarded = min(
            self._waiting.get(station, 0), report.passenger_capacity, allowed
        )
        # Room or people ran out: unused whole places are not saved up.
        train.board_credit -= boarded if boarded == allowed else allowed
        self._waiting[station] -= boarded
        if boarded:
            self._last_boarded_s[station] = self._elapsed_s
        return boarded

    # ------------------------------------------------------------------ #
    # Outputs
    # ------------------------------------------------------------------ #

    def _track_signal(self, block_id: str) -> TrackSignal:
        # What a block's track circuit carries, per block. A dead circuit
        # carries no speed and no authority, and so does a block not
        # commanded on this tick: stop.
        if self._circuit_dead(block_id):
            return TrackSignal(commanded_speed_mps=0.0, authority_blocks=0)
        return TrackSignal(
            commanded_speed_mps=float(
                self._commanded_speed.get(block_id, 0.0)
            ),
            authority_blocks=self._authority.get(block_id, 0),
        )

    def _feed(
        self, train: _Train, report: TrainReport, dt: float,
    ) -> TrainFeed:
        # Everything one train receives from the track this tick.
        block = self._blocks[train.block_id]
        signal = self._track_signal(block.block_id)
        return TrainFeed(
            track_info=TrackInfo(
                block_id=block.block_id,
                grade_deg=block.grade_deg,
                elevation_m=block.elevation_m,
                speed_limit_mps=block.speed_limit_mps,
                polarity=train.polarity,
                station_name=block.station_name,
            ),
            track_signal=signal,
            beacon=self._layout.beacons.get(block.block_id),
            passengers_boarded=self._board(train, block, report, dt),
        )

    def _signal_seen(self, train: _Train) -> SignalAspect | None:
        # The light ahead of a train, every tick (TM-2, B1): walk the
        # rails ahead of it its way, with the switches as set, to the
        # first switch it comes onto from the point's fixed side, where
        # the light faces it. None when it reaches the yard or a dead end
        # first, or has gone round the whole line.
        here, came_from = train.block_id, train.previous_block_id
        for _ in range(len(self._blocks)):
            ahead = self._layout.next_block(here, came_from, self._switches)
            if ahead is None or ahead == here:
                return None
            switch = self._layout.switches.get(ahead)
            if switch is not None and here not in (
                    switch.normal_block_id, switch.reverse_block_id):
                return self._signal_state(ahead)
            here, came_from = ahead, here
        return None

    def _controller_outputs(self) -> TrackControllerOutputs:
        # Everything the Track Controller reads back: actual states.
        occupied = {train.block_id for train in self._trains.values()}
        return TrackControllerOutputs(
            block_occupancy={
                b: b in occupied or self._circuit_dead(b)
                for b in self._blocks
            },
            switch_states=dict(self._switches),
            crossing_states={
                b: self._gate_closed(b) for b in self._crossing_cmd
            },
            signal_states={
                b: self._signal_state(b) for b in self._signal_cmd
            },
            failure_status=dict(self._failures),
            heater_states={s: self._heater_on(s) for s in self._heater_cmd},
            track_temp_c=dict(self._track_temp_c),
        )

    def _ctc_outputs(self) -> CtcOutputs:
        # Ticket sales for the CTC Office: this tick only.
        return CtcOutputs(
            tickets_sold_now=dict(self._last_sales),
        )

    # ------------------------------------------------------------------ #
    # Validation and setup
    # ------------------------------------------------------------------ #

    def _validate(self, dt: float, inputs: TrackModelInputs) -> None:
        # Reject the whole tick before any state changes.
        if not is_finite(dt) or dt <= 0.0:
            raise InvalidInputError(f"dt must be finite and positive: {dt}")
        if inputs.ambient_temp_c is not None and not is_finite(
            inputs.ambient_temp_c
        ):
            raise InvalidInputError("ambient temperature is not finite")
        if inputs.sim_time_s is not None and (
            not is_finite(inputs.sim_time_s) or inputs.sim_time_s < 0.0
        ):
            raise InvalidInputError(
                "simulation time must be finite and not negative: "
                f"{inputs.sim_time_s}"
            )
        cmd = inputs.controller
        for block_id, speed in cmd.commanded_speed_mps.items():
            self._require_block(block_id)
            # A bool is an int to Python, but no speed.
            if isinstance(speed, bool) or not is_finite(speed) or speed < 0:
                raise InvalidInputError(
                    f"commanded speed for {block_id} must be a finite, "
                    f"non-negative m/s: {speed!r}"
                )
        for block_id, authority in cmd.commanded_authority.items():
            self._require_block(block_id)
            if not is_whole(authority) or authority < 0:
                raise InvalidInputError(
                    f"authority for {block_id} must be a whole, "
                    f"non-negative count of blocks: {authority!r}"
                )
        self._require_ids(cmd.switch_commands, self._switch_cmd, "switch")
        self._require_ids(cmd.crossing_commands, self._crossing_cmd,
                          "crossing")
        self._require_ids(cmd.signal_commands, self._signal_set, "signal")
        self._require_ids(cmd.heater_commands, self._heater_cmd,
                          "heater section")
        for train_id, report in inputs.trains.items():
            if report.block_id:     # "" = not on the track yet
                self._require_block(report.block_id)
            if not isinstance(report.doors_open, bool):
                raise InvalidInputError(f"doors_open for {train_id} not bool")
            if not (is_finite(report.offset_m)
                    and is_finite(report.actual_speed_mps)):
                raise InvalidInputError(f"non-finite report for {train_id}")
            if report.passenger_capacity < 0:
                raise InvalidInputError(f"negative capacity for {train_id}")

    def _require_block(self, block_id: str) -> None:
        # Raise if the block is not in the loaded layout.
        if block_id not in self._blocks:
            raise UnknownIdError(f"unknown block {block_id!r}")

    @staticmethod
    def _require_ids(
        given: Mapping[str, object], known: Mapping[str, object] | set[str],
        kind: str,
    ) -> None:
        # Raise if a command names a device that does not exist.
        for device_id in given:
            if device_id not in known:
                raise UnknownIdError(f"unknown {kind} {device_id!r}")

    def _adopt(self, layout: Layout) -> None:
        # Take a loaded layout and group its blocks by section.
        self._layout = layout
        self._sections: dict[str, list[str]] = {}
        for block in layout.blocks.values():
            self._sections.setdefault(block.section_id, []).append(
                block.block_id
            )

    def _restart(self) -> None:
        # Fresh state: every device at its safe default, no trains.
        layout = self._layout
        self._blocks = dict(layout.blocks)
        self._signal_set = set(layout.signal_block_ids)
        self._switch_cmd = {
            switch_id: SwitchPosition.NORMAL for switch_id in layout.switches
        }
        self._switches = dict(self._switch_cmd)
        self._crossing_cmd = {
            b.block_id: False for b in self._blocks.values() if b.has_crossing
        }
        self._signal_cmd = {
            block_id: DEFAULT_ASPECT for block_id in layout.signal_block_ids
        }
        self._heater_cmd = {s: False for s in self._sections}
        self._track_temp_c = {s: DEFAULT_AMBIENT_C for s in self._sections}
        self._temps_started = False
        self._failures = {
            block_id: TrackFailure.NONE for block_id in self._blocks
        }
        self._commanded_speed = {}
        self._authority = {}
        self._trains = {}
        self._waiting = {
            b.station_name: 0
            for b in self._blocks.values() if b.station_name is not None
        }
        self._last_sales = dict.fromkeys(self._waiting, 0)
        self._last_boarded_s = dict.fromkeys(self._waiting, 0.0)
        self._station_lines = {station: set() for station in self._waiting}
        for b in self._blocks.values():
            if b.station_name is not None:
                self._station_lines[b.station_name].add(b.line)
        self._open_lines = set()
        self._rng = random.Random(self.config.seed)
        self._ambient_temp_c = DEFAULT_AMBIENT_C
        self._ambient_override_c = None
        self._elapsed_s = 0.0
        self._sim_time_s = None
        self._outputs = TrackModelOutputs(
            controller=self._controller_outputs(),
            ctc=self._ctc_outputs(),
            train_feeds={},
            signal_seen={},
        )
