"""CTC Office boundary contract.

These are the CTC Office's own boundary types (decision D005). The
central harness owns one pure mapping function per producer-to-consumer
edge, translating other modules' types into these and back; until the
modules are integrated, the CTC test UI stands in for the neighbors
through ``ctc.link``. Other modules' struct layouts do not appear here,
and ``common/interfaces.py`` is never imported (decision D008).

The CTC exchanges data with two modules:

- Track Controller: sends block occupancy, switch states, crossing
  states and signal aspects in; receives suggested speed and authority
  per train, the blocks closed in maintenance mode (which it may not
  override) and switch commands out. Occupancy is all it says about
  trains: no train IDs, positions or speeds, and a failed block reports
  occupied (``block-occupancy``, proposed on ``ctc-deployment``). The
  CTC follows its own trains from it (``ctc.tracking``).
- Track Model: sends ticket sales per station in.

It also sends the central harness the clock commands (speedup and
pause) and two one-time train events (D022): ``new_trains``, each train
it released from the yard on that step, and ``retired_trains``, each
train it retired. The CTC Office creates every train and its IDs are
the train IDs (``conventions/identifiers.md``).

Units are backend units per ``truth/conventions/units.md``: speeds in
m/s, distances in m. Every ID is a string
(``truth/conventions/identifiers.md``). Authority is a count of blocks,
not an ID (decision D013, proposed on ``ctc-interfacing``). Block
numbers repeat across
lines, so every block, switch, crossing and signal reference carries
its ``line`` too. A switch or crossing is identified by the block it is
listed on in the track layout file; a signal light, one per switch, by
its switch's ID.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, Mapping, Protocol, Sequence

if TYPE_CHECKING:
    from ctc.schedule import Schedule

SwitchPosition = Literal["normal", "reverse"]
CrossingState = Literal["inactive", "active"]
SignalAspect = Literal["RED", "YELLOW", "GREEN", "SUPER_GREEN"]


# ------------------------------------------------------------------ #
# Inputs
# ------------------------------------------------------------------ #

@dataclass(frozen=True, slots=True)
class BlockOccupancy:
    """Occupancy of one block, as detected by the Track Controller."""

    line: str
    block_id: str
    occupied: bool


@dataclass(frozen=True, slots=True)
class SwitchReport:
    """A switch's position, as the wayside reports it."""
    line: str
    switch_id: str
    position: SwitchPosition


@dataclass(frozen=True, slots=True)
class CrossingReport:
    """A crossing's state, as the wayside reports it."""
    line: str
    crossing_id: str
    state: CrossingState


@dataclass(frozen=True, slots=True)
class SignalReport:
    """The aspect lit at one signal light, as the Track Controller reads
    it back from the Track Model. There is one light per switch, named
    by the switch's ID (the block the switch is listed on); it stands
    at the switch's points (``ctc.track_layout.Line.light_blocks``).
    Shown on the map only: an aspect never changes an authority or a
    speed."""

    line: str
    signal_id: str
    aspect: SignalAspect


@dataclass(frozen=True, slots=True)
class WaysideStatus:
    """Whether one wayside controller is started up: a PLC program on
    its territory. From the ``ready`` and ``reason`` of the wayside's
    report to the CTC Office (``CtcReport`` on ``Track-Ctrl-SW``)."""

    wayside_id: str
    line: str
    ready: bool
    # Why it is not ready; "" when it is.
    reason: str = ""


@dataclass(frozen=True, slots=True)
class TrackControllerInputs:
    """From the Track Controller, every tick."""

    # Occupied or not, per block; a block not listed is unoccupied. A
    # train and a failure look the same.
    occupancy: tuple[BlockOccupancy, ...] = ()
    switches: tuple[SwitchReport, ...] = ()
    crossings: tuple[CrossingReport, ...] = ()
    # The aspect at each signal light; a light the Track Controller has
    # no read-back for is left out.
    signals: tuple[SignalReport, ...] = ()
    # Every wayside's startup, as each reports it
    # (``track-controller-ready``, proposed on ``Track-Ctrl-SW``). The
    # waysides are vital: a line is ready only once a wayside on it has
    # reported and every wayside on it is ready. Until then the CTC
    # sends nothing for the line and dispatches no train on it.
    waysides: tuple[WaysideStatus, ...] = ()


@dataclass(frozen=True, slots=True)
class TrackModelInputs:
    """From the Track Model, every tick."""

    # Tickets sold at each station since the previous tick, by station
    # name as in the layout files: {"DORMONT": 12, "GLENBURY": 4}. A
    # station that sold none may be left out
    # (truth/signals/ticket-sales.md).
    ticket_sales: Mapping[str, int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class CtcInputs:
    """Everything the CTC Office reads in one step."""
    track_controller: TrackControllerInputs = TrackControllerInputs()
    track_model: TrackModelInputs = TrackModelInputs()


# ------------------------------------------------------------------ #
# Outputs
# ------------------------------------------------------------------ #

@dataclass(frozen=True, slots=True)
class TrainSuggestion:
    """Suggested speed and authority for one train in one block. The
    Track Controller sees only which blocks are occupied, so the block
    says which track circuit to send this speed and authority down
    (``suggested-speed``, ``suggested-authority``).

    Up to two per train: one for the block the train is in and, while
    its authority there is at least 1, one for the next block on its
    route, with authority one less. The second closes the gap between
    the train entering that block and the CTC seeing it there, during
    which the block would otherwise carry nothing. The next block is
    always within the train's own exclusive authority, so no two
    trains' suggestions name the same block."""

    train_id: str
    line: str
    # The block these values are for: the block the train's head is in,
    # as the CTC has followed it from occupancy (``ctc.tracking``; while
    # it crosses into the next block, the one it is entering), or the
    # next block on its route. Authority is counted from this block.
    block_id: str
    # Whole m/s: a target for safe spacing, not the train's own speed;
    # never above this block's speed limit, and low enough to stop
    # within the authority counted from this block.
    suggested_speed_mps: int
    # Blocks ahead of this block the train may still enter; 0 means
    # stop before leaving it.
    authority_blocks: int


@dataclass(frozen=True, slots=True)
class BlockRef:
    """One block: block numbers repeat across lines."""

    line: str
    block_id: str


@dataclass(frozen=True, slots=True)
class SwitchCommand:
    """A switch position set by the dispatcher in maintenance mode.

    Normal is the first connection the layout file lists for the switch,
    reverse the second.
    """

    line: str
    switch_id: str
    position: SwitchPosition


@dataclass(frozen=True, slots=True)
class TrackControllerOutputs:
    """To the Track Controller, every tick."""

    suggestions: tuple[TrainSuggestion, ...] = ()
    # Blocks the dispatcher closed in maintenance mode, the full set
    # every tick; a block not listed is open. A block is listed from the
    # moment its closure is requested (even with a train still in it)
    # until it is reopened. The Track Controller may not override a
    # listed block (``maintenance-closure-lock``, proposed on
    # ``ctc-interfacing``).
    closed_blocks: tuple[BlockRef, ...] = ()
    # The dispatcher's switch positions, set in maintenance mode; they
    # outlast it until released (``maintenance-closure-lock``).
    switch_commands: tuple[SwitchCommand, ...] = ()
    # The position each switch should take for the train the CTC routes
    # over it: within its authority, or where its authority stops short
    # of the switch (``switch-route-request``, proposed). A request, not
    # a command: the Track Controller sets the switch when it is safe,
    # and a ``switch_commands`` entry for the same switch wins.
    route_requests: tuple[SwitchCommand, ...] = ()


@dataclass(frozen=True, slots=True)
class NewTrain:
    """A train the CTC Office released from the yard on this step: it
    creates the train then (D022). The harness places it at its line's
    yard exit block (Green 63, Red 9) and adds it to the Train Model and
    the line's Train Controller."""

    # The CTC Office's ID for the train, used unchanged by every module
    # (``conventions/identifiers.md``).
    train_id: str
    line: str


@dataclass(frozen=True, slots=True)
class RetiredTrain:
    """A train the CTC Office retired on this step: back at its line's
    yard entry block (Green 57, Red 9), stopped, with authority 0 at
    its destination (D022). The harness removes it, which clears the
    block."""

    train_id: str


@dataclass(frozen=True, slots=True)
class CtcOutputs:
    """Everything the CTC Office sends in one step."""
    track_controller: TrackControllerOutputs = TrackControllerOutputs()
    # Clock speedup command, for the central harness to relay to every
    # module so all run at one speed: True for 10x, False for 1x.
    clock_speedup: bool = False
    # Clock pause command, for the central harness: True while the
    # dispatcher has the shared clock paused, False once they resume it
    # (D017: the CTC Office pauses and resumes the clock through the
    # harness). The simulation starts paused. While the clock is paused
    # no step happens, so the harness reads it from ``snapshot()`` too.
    clock_paused: bool = True
    # One-time events, for the central harness's roster (D022): the
    # trains released from the yard on this step, and the trains
    # retired on it. Each appears in the outputs of exactly one step,
    # so the harness applies it exactly once. ``snapshot()`` repeats the
    # last step's events for display; apply them from ``step`` only.
    new_trains: tuple[NewTrain, ...] = ()
    retired_trains: tuple[RetiredTrain, ...] = ()


@dataclass(frozen=True, slots=True)
class ScheduledRun:
    """One run of the loaded schedule, and how far it has got
    (``ctc.scheduler``)."""

    line: str
    # The run's number in the schedule file.
    run_id: str
    # The train ID it is dispatched as: run numbers repeat across lines,
    # so the line's initial goes first ("G1").
    train_id: str
    # Due to leave the yard, in simulated seconds since midnight.
    departure_s: float
    # "queued", "held" (due to move on, but a stretch of two-way track
    # ahead has another train in it), "in yard", "en route", "dwelling",
    # "to yard" or "done".
    status: str
    # The stop it is heading for, stopped at, or held to go to; "" when
    # none.
    stop_block_id: str = ""
    stop_station: str = ""
    # Due at that stop, in simulated seconds since midnight; None when
    # there is no stop.
    stop_due_s: float | None = None
    # Stops reached so far, of how many.
    stops_done: int = 0
    stops_total: int = 0


@dataclass(frozen=True, slots=True)
class DispatchOrder:
    """A dispatcher's order for one train: where, and by when."""

    train_id: str
    line: str
    destination_block_id: str
    # Requested arrival, simulated seconds since midnight; None if the
    # dispatcher set only a destination.
    arrival_s: float | None = None


@dataclass(frozen=True, slots=True)
class CancelledOrder:
    """An order the CTC dropped on its own, and why."""

    train_id: str
    line: str
    destination_block_id: str
    # "block closed"
    reason: str


@dataclass(frozen=True, slots=True)
class TrainAuthority:
    """Where one train's authority runs out, and why, for display."""

    train_id: str
    line: str
    blocks: int
    # The last block the train may enter: its own when ``blocks`` is 0.
    end_block_id: str
    # "destination", "occupied" (a failed block too: the CTC never
    # shows one), "closed", "reserved" (within another
    # train's authority), "switch", "held" (the schedule holds it there,
    # round a loop, until the zone ahead is clear) or "no route".
    reason: str
    # The block or switch the reason names; "" for "destination" and
    # "no route".
    at: str = ""
    # The route the authority is counted along: the train's own block
    # first, then every block to the destination. The first ``blocks``
    # after the train's own are within authority. Empty for "no route".
    route: tuple[str, ...] = ()
    # For "reserved": the train whose authority holds that block.
    held_by: str = ""
    # Where the train would have to reverse to get round what blocks
    # its route (a closed or failed block, or a train that is not
    # moving), when no other route gets it there; "" otherwise. The CTC
    # never reverses a train: it waits, and the dispatcher is alerted.
    reverse_at: str = ""


@dataclass(frozen=True, slots=True)
class TrackedTrain:
    """Where the CTC Office has followed one of its trains to."""

    train_id: str
    line: str
    # The blocks it holds, tail first, head last: one, or two while it
    # crosses a block boundary.
    blocks: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CtcSnapshot:
    """Full observable state for the CTC UIs."""

    outputs: CtcOutputs
    inputs: CtcInputs | None = None
    # Simulated seconds since the simulation started (05:00:00, D017):
    # under the harness, the last step's time less the start.
    elapsed_s: float = 0.0
    # Tickets sold at each named station since the simulation started,
    # by station name.
    tickets_sold: Mapping[str, int] = field(default_factory=dict)
    # Every run of the loaded schedule, by departure time.
    scheduled_runs: tuple[ScheduledRun, ...] = ()
    # The loaded schedule's time zero, in simulated seconds since
    # midnight, once it has started (the clock ran with it loaded);
    # None before then, or with no schedule.
    schedule_start_s: float | None = None
    # Dispatcher orders, by train ID: each train's stop it is heading
    # for.
    orders: tuple[DispatchOrder, ...] = ()
    # Stops queued after each train's order (Manual mode), by train ID,
    # then in the order the train is to make them.
    queued_stops: tuple[DispatchOrder, ...] = ()
    # Manual trains sent back to the yard ("return to yard"), whose
    # order to the yard entry block still stands.
    returning_trains: tuple[str, ...] = ()
    # Manual trains whose last queued stop is the yard ("return to
    # yard" queued after their other stops): that stop is the last of
    # their ``queued_stops``.
    yard_queued: tuple[str, ...] = ()
    # The dispatcher's closed blocks and switch
    # commands. The same as in ``outputs`` while the Track Controller is
    # ready; kept here while it is not, when nothing is sent to it.
    closed_blocks: tuple[BlockRef, ...] = ()
    switch_commands: tuple[SwitchCommand, ...] = ()
    # Orders the CTC cancelled itself, oldest first (the last few).
    cancelled_orders: tuple[CancelledOrder, ...] = ()
    # Authority of every train that has one, by train ID.
    authorities: tuple[TrainAuthority, ...] = ()
    # Reports received while time was not passing (the clock paused);
    # they apply at the next step.
    inputs_staged: bool = False
    # Trains the CTC is following from occupancy, by train ID. Blocks
    # it has inferred to have failed are not given: the UIs show them
    # only as occupied.
    trains: tuple[TrackedTrain, ...] = ()
    # Ordered trains it lost track of (their blocks cleared, outside the
    # yard); dropped quietly.
    lost_trains: tuple[str, ...] = ()
    # The dispatcher's operating mode. Not sent to any module: the
    # Track Controller gets ``closed_blocks`` instead.
    maintenance_mode: bool = False
    # Automatic mode: runs of the loaded schedule dispatch themselves,
    # unless the dispatcher has paused them.
    automatic_mode: bool = False
    dispatch_paused: bool = False


# ------------------------------------------------------------------ #
# Module contract
# ------------------------------------------------------------------ #

class CtcOffice(Protocol):
    """The CTC Office module, stepped by the harness."""

    def step(self, dt: float, inputs: CtcInputs,
             sim_time_s: float | None = None) -> CtcOutputs:
        """Advance one tick.

        dt is fixed by the harness and must be finite and positive.
        ``sim_time_s`` is the harness's simulation time at the end of
        the tick (D017: unwrapped seconds, 05:00:00 is 18 000): given,
        it is the module's time from then on, so a tick the module
        refused or never got does not put it behind; it must be finite
        and after the module's time. Left out (the standalone window and
        tests), the module's time moves on by dt. Invalid inputs are
        rejected before any state is changed.
        """
        ...

    def snapshot(self) -> CtcSnapshot:
        """Current state for display. No side effects."""
        ...

    def validate_inputs(self, inputs: CtcInputs) -> None:
        """Raise if ``step`` would reject these inputs. No side
        effects."""
        ...

    def stage_inputs(self, inputs: CtcInputs) -> None:
        """Take reports that arrive while no time passes (the clock is
        paused). They change nothing until the next ``step``, but the
        dispatcher's safety checks use them at once. Rejects what
        ``step`` would reject."""
        ...

    # Dispatcher actions from the CTC UI. Not cross-module inputs.

    def dispatch(self, train_id: str, line: str,
                 destination_block_id: str,
                 arrival_s: float | None = None) -> None:
        """Send a train toward a destination block on its line.

        A train that already has an order is rerouted: the new order
        replaces the old one. Refused (safety) into a closed or
        failed block, and onto a line other than the train's own.
        """
        ...

    def queue_stop(self, train_id: str, line: str,
                   destination_block_id: str,
                   arrival_s: float | None = None) -> None:
        """Add a stop after the last of a train's stops (Manual mode).
        A train with no order, or on its way back to the yard, is
        dispatched to it instead. Once a train has stopped at a stop and
        dwelt there (D007) it is sent on to the next; after the last it
        stays there. Refused as ``dispatch`` is, and for a run of the
        loaded schedule."""
        ...

    def remove_stop(self, train_id: str, index: int,
                    expected: Sequence[str] | None = None) -> None:
        """Remove one of a train's stops (0: the one it is heading
        for, which sends it on to the next). Refused for its only stop.
        With ``expected`` (the stops' blocks as the dispatcher saw
        them), refused unless they are still the train's stops."""
        ...

    def move_stop(self, train_id: str, from_index: int,
                  to_index: int,
                  expected: Sequence[str] | None = None) -> None:
        """Move one of a train's stops to another place in its order.
        A new first stop is the one it heads for at once, unless the
        train could not stop for it (refused). ``expected`` as for
        ``remove_stop``."""
        ...

    def preview_dispatch(self, train_id: str, line: str,
                         destination_block_id: str) -> TrainSuggestion:
        """The suggested speed and authority ``dispatch`` would lead
        to now, from the block the train is in (or its line's yard exit
        block, for a train in the yard). Refused as ``dispatch`` is. No
        side effects."""
        ...

    def return_to_yard(self, train_id: str) -> None:
        """Send a manual train on the track back to the yard (R66,
        D022): an order to its line's yard entry block (Green 57, Red
        9), where it is retired once it has stopped. Refused for a train
        not on the track and for a run of the loaded schedule, and
        (safety) as ``dispatch`` refuses."""
        ...

    def set_block_closed(self, line: str, block_id: str,
                         closed: bool) -> None:
        """Close a block for maintenance, or reopen it. Maintenance
        mode only. A block closes at once, even with a train in it,
        and orders into it are cancelled."""
        ...

    def set_switch(self, line: str, switch_id: str,
                   position: SwitchPosition) -> None:
        """Command a switch position. Maintenance mode only, and
        refused (safety) while the switch's block is occupied."""
        ...

    def release_switch(self, line: str, switch_id: str) -> None:
        """Drop the command for one switch, if there is one.
        Maintenance mode only."""
        ...

    def set_maintenance_mode(self, active: bool) -> None:
        """Enter or leave maintenance mode. Closed blocks and switch
        commands outlast it; only the dispatcher removes them, in
        maintenance mode."""
        ...

    def set_clock_speedup(self, active: bool) -> None:
        """Command the shared clock to 10x (True) or 1x (False)."""
        ...

    def set_clock_paused(self, paused: bool) -> None:
        """Command the shared clock to pause (True) or resume
        (False)."""
        ...

    def load_schedule(self, schedule: Schedule) -> None:
        """Replace the schedule. Its time zero is the moment it starts:
        now if the clock is running, else when the clock next runs. In
        automatic mode its runs dispatch themselves when due
        (``ctc.scheduler``)."""
        ...

    def set_automatic_mode(self, active: bool) -> None:
        """Enter or leave automatic mode. Outside it, the schedule
        holds: no run leaves the yard or a stop."""
        ...

    def set_dispatch_paused(self, paused: bool) -> None:
        """Pause or resume automatic dispatch."""
        ...
