"""The CTC Office module as hosted by the CTC Office window.

The window owns the one live CTC module. It also serves that module to
the CTC test UI over ``ctc.socket_link``, so both windows act on the
same state:

- Until the central harness exists, the window's simulation clock steps
  the module every tick with the latest Track Controller and Track Model
  inputs. The test UI replaces those inputs on Send.
- Dispatcher actions taken in the window (dispatch, block closures,
  switch positions, the operating mode and the clock speed) go straight
  to the module and are pushed to any connected test UI.
- Actions the test UI sends reach the window through the link server's
  ``changed`` signal, and every panel re-reads the module.

Under the central harness (``ctc.module_process``) the harness owns the
clock and steps the module (D005, D017), so the host opens no test link
(D025: the test UI stands in for the Track Controller, which the harness
runs itself). The process calls ``step_at`` once per tick and
``refresh`` when the window is due a redraw, never inside a step.

Values cross into QML in display units (mph); the module stays in SI.
The Track Controller reports only occupancy, so trains are where the
module has followed them to, and a block the module infers has failed
shows only as occupied.
"""

from __future__ import annotations

import dataclasses
import math
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Mapping

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from ctc.interface import (
    BlockRef,
    CtcInputs,
    CtcOffice,
    CtcOutputs,
    CtcSnapshot,
    DispatchOrder,
    ScheduledRun,
    TrackModelInputs,
    TrainAuthority,
    TrainSuggestion,
    WaysideStatus,
)
from ctc.model import (
    SUGGESTED_SPEED_MARGIN_MPS,
    CtcError,
    StubCtcOffice,
    ready_lines,
)
from ctc.routing import TrackGraph
from ctc.schedule import load_schedule
from ctc.scheduler import SIMULATION_START_S
from ctc.socket_link import CtcLinkServer
from ctc.track_layout import Line, load_layout, station_lines
from ctc_ui.display import (
    MPS_TO_MPH,
    TimeOfDayError,
    block_key,
    format_time_of_day,
    parse_time_of_day,
)

if TYPE_CHECKING:
    from ctc_ui.sim_clock import SimulationClockBridge

#: The shared clock's fast-forward speed; clock_speedup means this.
SPEEDUP_FACTOR = 10

#: Shown for a value that is not known yet.
NO_VALUE = "—"

_SWITCH_POSITIONS = ("normal", "reverse")

_BLOCKED_LABELS = {
    "occupied": "occupied",
    "closed": "closed",
}


def _switch_legs(line: str, block_id: str, text: str) -> tuple[str, str]:
    """A switch's normal and reverse connections from its layout text,
    as ``("12-13", "1-13")``: normal first, as the Track Model reads
    the file. A yard switch the file lists by its yard leg alone gets
    its main-line leg too: ``"57-yard"`` is 57-58 or 57 to the yard,
    ``"Yard-63"`` is 62-63 or the yard to 63, and Red 9's ``"75-yard"``
    is 8-9 or the yard to 9 (D028, proposed)."""
    if line == "Red" and block_id == "9" and text.strip() == "75-yard":
        text = "Yard-9"
    legs = ["-".join(end.strip() for end in part.split("-"))
            for part in text.split(";")]
    if len(legs) == 2:
        return legs[0], legs[1]
    first, last = (end.strip() for end in legs[0].split("-"))
    if last.lower() == "yard":
        return f"{first}-{int(first) + 1}", f"{first}-yard"
    if first.lower() == "yard":
        return f"{int(last) - 1}-{last}", f"yard-{last}"
    return legs[0], NO_VALUE


def _wayside_waiting(status: WaysideStatus) -> str:
    """One wayside that is not ready, for a notice."""
    return f"wayside {status.wayside_id}: {status.reason or 'not ready'}"


def _run_status(run: ScheduledRun) -> str:
    """A run's Status cell: where it is in its schedule."""
    stop = (run.stop_station.title() if run.stop_station
            else f"block {run.stop_block_id}")
    return {
        "queued": "Queued",
        "held": "Held",
        "in yard": "In yard",
        "en route": f"To {stop}",
        "dwelling": f"At {stop}",
        "to yard": "To yard",
        "done": "Done",
    }.get(run.status, run.status)


def _status(tracked: bool, order: DispatchOrder | None,
            lost: bool, at_destination: bool = False) -> str:
    """A train's Status column: where it is, as far as the CTC knows.
    "At destination" once it stands wholly in its order's block, as the
    stop list's "at stop" (SCRUM-221)."""
    if order is None:
        return "No order" if tracked else NO_VALUE
    if tracked:
        return "At destination" if at_destination else "En route"
    # Dropped quietly: the order stands, but where the train is is not
    # known.
    return "Not located" if lost else "In yard"


def _authority_limit(limit: TrainAuthority) -> str:
    """Why a train's authority ends where it does, short enough for a
    key-value row: "Block 24 occupied", "Switch 12 not set"."""
    if limit.reason == "destination":
        return "At destination" if limit.blocks == 0 else "Destination"
    if limit.reason == "switch":
        return f"Switch {limit.at} not set"
    if limit.reason in _BLOCKED_LABELS:
        return f"Block {limit.at} {_BLOCKED_LABELS[limit.reason]}"
    if limit.reason == "reserved":
        return f"Block {limit.at} held by {limit.held_by}"
    if limit.reason == "not ready":
        return "Track Controller not ready"
    if limit.reason == "held":
        return f"Held at {limit.at} by the schedule"
    return "No route"


#: Blocks within authority shown as chips in the Selected train panel.
ROUTE_CHIPS = 8

#: The Selected train panel's arrival once the train is at its
#: destination.
ARRIVED = "Arrived"

_KMH_PER_MPS = 3.6


def _mph(speed_mps: float) -> str:
    return f"{speed_mps * MPS_TO_MPH:.1f}"


def _block_number(block_id: str) -> tuple[int, str]:
    # Sort blocks by number where the ID is a number, for display only.
    return (int(block_id) if block_id.isdigit() else -1, block_id)


def _blocks(shown: list[Any] | None) -> list[str] | None:
    """The block IDs a QML list of stops' blocks holds, or None."""
    if shown is None:
        return None
    return [str(block) for block in shown]


class CtcHost(QObject):
    """Bindable CTC module for ``Main.qml``, served to the test UI."""

    #: Anything the panels show changed: re-read the bound properties.
    stateChanged = Signal()  # noqa: N815
    #: Simulated time moved on (once per simulated second), or the
    #: module changed: what moves with time alone needs re-reading.
    clockChanged = Signal()  # noqa: N815
    maintenanceModeChanged = Signal()  # noqa: N815
    clockSpeedupChanged = Signal()  # noqa: N815
    scheduleChanged = Signal()  # noqa: N815
    noticesChanged = Signal()  # noqa: N815
    # One per panel model, sent by a redraw only when the model's value
    # is not the one last sent (``_VIEWS``): QML rebuilds a model's
    # delegates on every notification, changed or not.
    trainsChanged = Signal()  # noqa: N815
    blockStatesChanged = Signal()  # noqa: N815
    mapTrainsChanged = Signal()  # noqa: N815
    crossingStatesChanged = Signal()  # noqa: N815
    signalStatesChanged = Signal()  # noqa: N815
    closuresChanged = Signal()  # noqa: N815
    switchCommandCountChanged = Signal()  # noqa: N815
    departuresChanged = Signal()  # noqa: N815
    throughputChanged = Signal()  # noqa: N815
    stopQueuesChanged = Signal()  # noqa: N815

    def __init__(self, module: CtcOffice | None = None,
                 layout: Mapping[str, Line] | None = None,
                 parent: QObject | None = None,
                 serve_test_ui: bool = True) -> None:
        """Host ``module``, or a new one on ``layout``.

        ``serve_test_ui`` False opens no test link: under the harness
        nothing but the harness drives the module (D005, D025).
        """
        super().__init__(parent)
        self._layout = dict(load_layout() if layout is None else layout)
        # Each named station's line, for throughput per line.
        self._station_lines = station_lines(self._layout)
        self._module = (module if module is not None
                        else StubCtcOffice(layout=self._layout))
        self._server: CtcLinkServer | None = None
        if serve_test_ui:
            self._server = CtcLinkServer(self._module, parent=self,
                                         set_inputs=self._receive_inputs)
            self._server.changed.connect(self._refresh)
        # The latest Track Controller and Track Model inputs, stepped
        # with on every tick.
        self._inputs = CtcInputs()
        self._schedule_file = ""
        self._schedule_error = ""
        self._last_state: object = None
        self._revision = 0
        self._last_second = -1
        # Each panel model's value as last sent (``_VIEWS``), and, while
        # a redraw notifies the panels, the values it worked out, so
        # every panel reading a model gets them without recomputing.
        self._shown: dict[str, Any] = {}
        self._serving: dict[str, Any] | None = None
        # Counts redraws, so that a redraw a panel's action starts while
        # another is notifying is noticed by the outer one.
        self._redraws = 0
        self._clock: SimulationClockBridge | None = None
        # Self-cancelled orders already dismissed from the notices.
        self._cancelled_seen = 0
        # Reversal alerts the dispatcher dismissed: (train, line, block
        # it would reverse in). Forgotten once the situation clears, so
        # it alerts again if it comes back.
        self._reversals_seen: set[tuple[str, str, str]] = set()

    def start(self) -> None:
        """Start serving the test UI. The window works either way."""
        if self._server is not None and not self._server.listen():
            print("CTC test UI link unavailable: could not listen.",
                  file=sys.stderr)

    @staticmethod
    def already_running() -> bool:
        """True if another CTC Office window is already running."""
        return CtcLinkServer.is_running()

    def stop(self) -> None:
        """Stop serving the test UI; call before the app shuts down."""
        if self._server is not None:
            self._server.close()

    # -- Clock --------------------------------------------------------

    def follow_clock(self, clock: SimulationClockBridge) -> None:
        """Step the module on the window's clock, and keep the
        clock_speedup and clock_paused outputs in step with it."""
        def apply_speed() -> None:
            # speedChanged also fires on pause; repeats are ignored.
            self.setClockSpeedup(clock.speed == SPEEDUP_FACTOR)

        def apply_paused() -> None:
            self.setClockPaused(bool(clock.paused))
        clock.speedChanged.connect(apply_speed)
        clock.pausedChanged.connect(apply_paused)
        apply_speed()
        apply_paused()
        self._clock = clock
        clock.pausedChanged.connect(self._notify_notices)
        clock.clock.add_tick_listener(self._on_tick)

    def _on_tick(self, sim_time_s: float, tick_s: float) -> None:
        try:
            self._module.step(tick_s, self._inputs)
        except CtcError as error:
            # Inputs are validated on arrival, so this is a module bug.
            print(f"CTC step failed: {error}", file=sys.stderr)
            return
        # Ticket sales count tickets sold since the previous tick, so a
        # sale is stepped with once.
        if self._inputs.track_model.ticket_sales:
            self._inputs = dataclasses.replace(
                self._inputs, track_model=TrackModelInputs())
        self._refresh()

    # -- Under the central harness ------------------------------------

    def step_at(self, dt: float, sim_time_s: float,
                inputs: CtcInputs) -> CtcOutputs:
        """Step the module once for the harness, at its time.

        The module takes ``sim_time_s`` as its time (D017), so a tick
        it refused or never got does not put its schedule behind. The
        window is not redrawn: call ``refresh``.

        Raises:
            CtcError: If the module rejects the step; nothing changed.
        """
        outputs = self._module.step(dt, inputs, sim_time_s)
        self._inputs = inputs
        return outputs

    def refresh(self) -> None:
        """Redraw whatever changed since the last redraw."""
        self._refresh()

    @property
    def module(self) -> CtcOffice:
        """The CTC Office module this host holds."""
        return self._module

    def _receive_inputs(self, inputs: CtcInputs) -> None:
        """New inputs from the test UI.

        They are staged in the module, so the dispatcher's safety checks
        use them at once, and applied at the next tick: while the clock
        is paused they change nothing, and the window keeps showing the
        last applied reports. Raises if the module rejects them.
        """
        self._module.stage_inputs(inputs)
        self._inputs = inputs

    def _applied(self, snap: CtcSnapshot | None = None) -> CtcInputs:
        """The reports the module last stepped with: what to show."""
        if snap is None:
            snap = self._module.snapshot()
        applied = snap.inputs
        return applied if applied is not None else CtcInputs()

    #: The panel models a redraw sends only when changed: the name (its
    #: value comes from ``_view_<name>``), the signal that notifies it,
    #: and whether time alone moves it.
    _VIEWS: tuple[tuple[str, str, bool], ...] = (
        ("notices", "noticesChanged", False),
        ("trains", "trainsChanged", False),
        ("blockStates", "blockStatesChanged", False),
        ("mapTrains", "mapTrainsChanged", False),
        ("crossingStates", "crossingStatesChanged", False),
        ("signalStates", "signalStatesChanged", False),
        ("closures", "closuresChanged", False),
        ("switchCommandCount", "switchCommandCountChanged", False),
        ("departures", "departuresChanged", False),
        ("throughput", "throughputChanged", True),
        ("stopQueues", "stopQueuesChanged", False),
    )

    def _view(self, name: str) -> Any:
        """A panel model's value: the one the redraw now notifying the
        panels worked out, or else worked out now."""
        serving = self._serving
        if serving is not None and name in serving:
            return serving[name]
        # Read live, the reader may now hold a value newer than the one
        # last sent; if the model then goes back to that one before the
        # next redraw, comparing with it would leave the reader stale.
        # Forget it, so that the next redraw sends the model.
        self._shown.pop(name, None)
        return getattr(self, f"_view_{name}")(self._module.snapshot())

    def _refresh(self) -> None:
        """Tell the panels and the test UI about any change.

        Each panel model is worked out once, from one snapshot, and its
        signal sent only if it differs from what was last sent. QML
        rebuilds a list's delegates on every notification, so sending
        an unchanged one costs the window most of a redraw.
        ``stateChanged`` (``revision``) still goes out on any change,
        for what QML reads through a slot.
        """
        snap = self._module.snapshot()
        state = (dataclasses.replace(snap, elapsed_s=0.0), self._inputs)
        second = int(snap.elapsed_s)
        changed = state != self._last_state
        new_second = second != self._last_second
        if not (changed or new_second):
            return
        if changed:
            self._last_state = state
            self._reversals_seen &= self._reversal_keys(snap)
            self._revision += 1
        if new_second:
            self._last_second = second
        self._redraws += 1
        redraw = self._redraws
        # A change can move every model; time alone, only throughput,
        # which moves with time and with every sale.
        views = [(name, signal) for name, signal, timed in self._VIEWS
                 if changed or timed]
        self._serving = {name: getattr(self, f"_view_{name}")(snap)
                         for name, _ in views}
        try:
            if changed:
                self.stateChanged.emit()
                self.maintenanceModeChanged.emit()
                self.clockSpeedupChanged.emit()
                self.scheduleChanged.emit()
            self.clockChanged.emit()
            for name, signal in views:
                if self._redraws != redraw:
                    # A panel's action redrew meanwhile, from a newer
                    # state, and sent every model that changed.
                    break
                value = self._serving[name]
                if name in self._shown and self._shown[name] == value:
                    continue
                self._shown[name] = value
                getattr(self, signal).emit()
        finally:
            if self._redraws == redraw:
                self._serving = None
        if self._server is not None:
            self._server.push()

    def _notify_notices(self) -> None:
        """Make the panels re-read the notices, whatever was last
        sent."""
        self._shown.pop("notices", None)
        self.noticesChanged.emit()

    def _act(self, action: Any, *args: Any) -> str:
        """Run a dispatcher action; return its error text, or ""."""
        try:
            action(*args)
        except CtcError as error:
            return str(error)
        self._refresh()
        return ""

    @Property(int, notify=stateChanged)
    def revision(self) -> int:
        """Bumped on every change. QML bindings that call a slot read
        it, so they re-evaluate when the module changes."""
        return self._revision

    # -- Layout options -----------------------------------------------

    @Property(list, constant=True)
    # pylint: disable-next=invalid-name
    def lineNames(self) -> list[str]:  # noqa: N802
        """The lines of the loaded layout, by name."""
        return list(self._layout)

    @Slot(str, result=list)
    # pylint: disable-next=invalid-name
    def blockOptions(self, line: str) -> list[str]:  # noqa: N802
        """Every block ID on ``line``, for a block picker."""
        layout_line = self._layout.get(line)
        if layout_line is None:
            return []
        return [block.block_id for block in layout_line.blocks]

    @Slot(str, result=list)
    # pylint: disable-next=invalid-name
    def switchOptions(self, line: str) -> list[dict[str, str]]:  # noqa
        """Every switch on ``line``, with its legs."""
        layout_line = self._layout.get(line)
        if layout_line is None:
            return []
        return [{"value": block.block_id,
                 "text": "{}  ({}; {})".format(
                     block.block_id,
                     *_switch_legs(line, block.block_id, block.switch))}
                for block in layout_line.blocks if block.switch]

    @Slot(str, result=list)
    # pylint: disable-next=invalid-name
    def stationOptions(self, line: str) -> list[dict[str, str]]:  # noqa
        """Every station block on ``line``, named."""
        layout_line = self._layout.get(line)
        if layout_line is None:
            return []
        return [{"value": block_id,
                 "text": f"{name.title()} · block {block_id}"}
                for name, block_ids in layout_line.stations().items()
                for block_id in block_ids]

    # -- Trains -------------------------------------------------------

    def _orders(self, snap: CtcSnapshot) -> dict[str, DispatchOrder]:
        return {order.train_id: order for order in snap.orders}

    def _suggestions(self, snap: CtcSnapshot) -> dict[str, TrainSuggestion]:
        # Each train's suggestion for the block it is in. One with
        # authority also has one for the next block (R49), listed
        # before it, so the last per train is the one shown.
        return {s.train_id: s
                for s in snap.outputs.track_controller.suggestions}

    def _train_lines(self, snap: CtcSnapshot) -> dict[str, str]:
        """Every known train and its line: followed, then ordered."""
        lines = {o.train_id: o.line for o in snap.orders}
        for train in snap.trains:
            lines[train.train_id] = train.line
        return dict(sorted(lines.items()))

    def _destination(self, line: str, block_id: str) -> str:
        layout_line = self._layout.get(line)
        block = layout_line.block(block_id) if layout_line else None
        if block is not None and block.station:
            return f"{block.station.title()} ({block_id})"
        return f"Block {block_id}"

    def _train_row(self, train_id: str, line: str,
                   snap: CtcSnapshot) -> dict[str, Any]:
        tracked = {t.train_id: t for t in snap.trains}.get(train_id)
        order = self._orders(snap).get(train_id)
        suggestion = self._suggestions(snap).get(train_id)
        limit = {a.train_id: a for a in snap.authorities}.get(train_id)
        return {
            "train": train_id,
            "line": line,
            # Both blocks, tail first, while it crosses a boundary.
            "block": ("\u2192".join(tracked.blocks) if tracked
                      else NO_VALUE),
            # Its actual speed is never known: only what the CTC
            # suggests.
            "suggestedSpeed": (_mph(suggestion.suggested_speed_mps)
                               if suggestion else NO_VALUE),
            # The table's compact form; the readouts show the count
            # alone (a telemetry value is a short number and a unit).
            "authority": (f"{limit.blocks} (to {limit.end_block_id})"
                          if limit else NO_VALUE),
            "authorityBlocks": str(limit.blocks) if limit else NO_VALUE,
            "authorityEnd": (f"Block {limit.end_block_id}"
                             if limit else NO_VALUE),
            "authorityLimit": (_authority_limit(limit)
                               if limit else NO_VALUE),
            "destination": (self._destination(
                order.line, order.destination_block_id)
                if order else NO_VALUE),
            "destinationBlock": (order.destination_block_id
                                 if order else ""),
            "eta": (format_time_of_day(order.arrival_s)
                    if order and order.arrival_s is not None
                    else NO_VALUE),
            "status": _status(tracked is not None, order,
                              train_id in snap.lost_trains,
                              tracked is not None and order is not None
                              and tracked.blocks
                              == (order.destination_block_id,)),
            "tracked": tracked is not None,
        }

    @Property(list, notify=trainsChanged)
    def trains(self) -> list[dict[str, Any]]:
        """Rows for the Train occupancy window."""
        return self._view("trains")

    def _view_trains(self, snap: CtcSnapshot) -> list[dict[str, Any]]:
        return [self._train_row(train_id, line, snap)
                for train_id, line in self._train_lines(snap).items()]

    @Slot(str, result="QVariantMap")
    # pylint: disable-next=invalid-name
    def trainDetail(self, train_id: str) -> dict[str, Any]:  # noqa: N802
        """One train's row, or an empty map if it is not known."""
        snap = self._module.snapshot()
        line = self._train_lines(snap).get(train_id)
        if line is None:
            return {}
        return self._train_row(train_id, line, snap)

    @Property(int, notify=clockChanged)
    # pylint: disable-next=invalid-name
    def clockSecond(self) -> int:  # noqa: N802
        """The simulated second last shown: changes as the clock runs,
        for what moves with time alone (``arrivalEstimate``)."""
        return self._last_second

    @Slot(str, result="QVariantMap")
    # pylint: disable-next=invalid-name
    def arrivalEstimate(self, train_id: str) -> dict[str, str]:  # noqa
        """When one train should reach its destination, from where it
        is now: ``time`` (``HH:MM``, or "Arrived") and ``deviation``
        (whole minutes after its requested arrival, signed; "" with
        none). Empty for a train not on the track or with no route.

        The time now plus the run over the rest of its route at the
        speed the CTC suggests (each block's limit less the margin),
        from the middle of the block it is in. A train that waits makes
        no progress, so its estimate moves on with the clock and is
        never in the past.
        """
        snap = self._module.snapshot()
        limit = {a.train_id: a for a in snap.authorities}.get(train_id)
        layout_line = self._layout.get(limit.line) if limit else None
        if limit is None or not limit.route or layout_line is None:
            return {}
        run_s = 0.0
        for i, block_id in enumerate(limit.route):
            block = layout_line.block(block_id)
            if block is None:
                return {}
            speed_mps = (block.speed_limit_kmh / _KMH_PER_MPS
                         - SUGGESTED_SPEED_MARGIN_MPS)
            if speed_mps > 0:
                run_s += block.length_m / speed_mps * (1.0 if i else 0.5)
        there = len(limit.route) == 1
        estimate_s = SIMULATION_START_S + snap.elapsed_s + run_s
        order = self._orders(snap).get(train_id)
        due_s = order.arrival_s if order else None
        return {
            # To the minute, rounded up: it is an estimate.
            "time": (ARRIVED if there else format_time_of_day(
                math.ceil(estimate_s / 60) * 60)),
            "deviation": ("" if due_s is None or there
                          else f"{round((estimate_s - due_s) / 60):+d}"),
        }

    def _authority(self, train_id: str) -> TrainAuthority | None:
        snap = self._module.snapshot()
        return {a.train_id: a for a in snap.authorities}.get(train_id)

    @Slot(str, result="QVariantMap")
    # pylint: disable-next=invalid-name
    def routeStates(self, train_id: str) -> dict[str, str]:  # noqa: N802
        """A train's route for the map: ``Line:block`` -> ``authority``
        (blocks it may still enter) or ``beyond`` (the rest of the way
        to its destination). Empty with no train, order or route."""
        limit = self._authority(train_id)
        if limit is None:
            return {}
        ahead = limit.route[1:]
        return {block_key(limit.line, block_id):
                ("authority" if i < limit.blocks else "beyond")
                for i, block_id in enumerate(ahead)}

    @Slot(str, result="QVariantMap")
    # pylint: disable-next=invalid-name
    def routeDetail(self, train_id: str) -> dict[str, Any]:  # noqa: N802
        """A train's route for the Selected train panel.

        ``chips``: its own block, then the blocks within authority (the
        first ``ROUTE_CHIPS``, then ``{more: n}`` for the rest), then
        the block the authority stops before, if a block stops it; each
        ``{block, occupancy}`` for a TrackBlock (style guide 6.4).
        ``summary``: one line on the rest of the way.
        """
        limit = self._authority(train_id)
        if limit is None or not limit.route:
            return {"chips": [],
                    "summary": ("No route to its destination."
                                if limit else "")}
        snap = self._module.snapshot()
        line = limit.line
        occupied = {o.block_id
                    for o in self._applied().track_controller.occupancy
                    if o.occupied and o.line == line}
        closed = {b.block_id
                  for b in snap.closed_blocks
                  if b.line == line}

        def occupancy(block_id: str) -> str:
            return ("closed" if block_id in closed
                    else "occupied" if block_id in occupied else "free")

        ahead = limit.route[1:limit.blocks + 1]
        chips: list[dict[str, Any]] = [
            {"block": b, "occupancy": occupancy(b)}
            for b in (limit.route[0], *ahead[:ROUTE_CHIPS])]
        if len(ahead) > ROUTE_CHIPS:
            chips.append({"more": len(ahead) - ROUTE_CHIPS})
        if limit.reason in _BLOCKED_LABELS:
            chips.append({"block": limit.at,
                          "occupancy": occupancy(limit.at)})
        destination = limit.route[-1]
        remaining = len(limit.route) - 1 - limit.blocks
        if limit.blocks == 0 and remaining == 0:
            summary = f"At its destination, block {destination}."
        elif remaining == 0:
            summary = (f"Authority runs to its destination, block "
                       f"{destination}.")
        else:
            summary = (f"Authority ends at block {limit.end_block_id}; "
                       f"{remaining} more to its destination, block "
                       f"{destination}.")
        if limit.reverse_at:
            summary += (f" Getting round means reversing at block "
                        f"{limit.reverse_at}; the CTC does not reverse "
                        "trains, so it waits.")
        return {"chips": chips, "summary": summary}

    @Slot(str, result=list)
    # pylint: disable-next=invalid-name
    def trainOptions(self, line: str) -> list[dict[str, str]]:  # noqa
        """Trains on a line, then a new train with the next free ID,
        named as the schedule names its runs: the line's initial and a
        number, not one a run of the loaded schedule has or will
        have."""
        snap = self._module.snapshot()
        known = self._train_lines(snap)
        options = [{"value": train_id, "text": train_id}
                   for train_id, train_line in known.items()
                   if train_line == line]
        taken = {*known, *snap.lost_trains,
                 *(run.train_id for run in snap.scheduled_runs)}
        number = 1
        while f"{line[:1]}{number}" in taken:
            number += 1
        new_id = f"{line[:1]}{number}"
        options.append({"value": new_id, "text": f"New train ({new_id})"})
        return options

    # -- Track state
    # ----------------------------------------------------

    @Property(dict, notify=blockStatesChanged)
    # pylint: disable-next=invalid-name
    def blockStates(self) -> dict[str, str]:  # noqa: N802
        """``Line:block`` -> closed, for the map.

        Occupancy is drawn as trains instead; see ``mapTrains``. A
        block the module infers has failed is drawn only as occupied.
        """
        return self._view("blockStates")

    # pylint: disable-next=invalid-name
    def _view_blockStates(  # noqa: N802
            self, snap: CtcSnapshot) -> dict[str, str]:
        return {block_key(block.line, block.block_id): "closed"
                for block in snap.closed_blocks}

    @Property(list, notify=mapTrainsChanged)
    # pylint: disable-next=invalid-name
    def mapTrains(self) -> list[dict[str, Any]]:  # noqa: N802
        """Trains to draw on the map: ``{train, line, block,
        fraction}``.

        A train the module is following sits at the middle of its head
        block (where in the block is not known); the block behind it,
        while it crosses a boundary, is part of it. Any other occupied
        block (a train not followed, or an inferred failure) gets an
        unnamed train at its middle, so occupancy always shows.
        """
        return self._view("mapTrains")

    # pylint: disable-next=invalid-name
    def _view_mapTrains(  # noqa: N802
            self, snap: CtcSnapshot) -> list[dict[str, Any]]:
        track = self._applied(snap).track_controller
        trains = []
        placed: set[tuple[str, str]] = set()
        for train in snap.trains:
            trains.append({"train": train.train_id, "line": train.line,
                           "block": train.blocks[-1], "fraction": 0.5})
            placed.update((train.line, b) for b in train.blocks)
        for occupancy in track.occupancy:
            key = (occupancy.line, occupancy.block_id)
            if occupancy.occupied and key not in placed:
                trains.append({"train": "", "line": occupancy.line,
                               "block": occupancy.block_id,
                               "fraction": 0.5})
                placed.add(key)
        return trains

    @Property(dict, notify=crossingStatesChanged)
    # pylint: disable-next=invalid-name
    def crossingStates(self) -> dict[str, str]:  # noqa: N802
        """``Line:crossing`` -> inactive | active, as last reported."""
        return self._view("crossingStates")

    # pylint: disable-next=invalid-name
    def _view_crossingStates(  # noqa: N802
            self, snap: CtcSnapshot) -> dict[str, str]:
        return {block_key(c.line, c.crossing_id): c.state
                for c in self._applied(snap).track_controller.crossings}

    @Property(dict, notify=signalStatesChanged)
    # pylint: disable-next=invalid-name
    def signalStates(self) -> dict[str, str]:  # noqa: N802
        """``Line:switch`` -> RED | YELLOW | GREEN | SUPER_GREEN: the
        aspect each signal light last reported, by its switch's ID. A
        light with no report is absent. Display only: aspects never feed
        an authority or a speed."""
        return self._view("signalStates")

    # pylint: disable-next=invalid-name
    def _view_signalStates(  # noqa: N802
            self, snap: CtcSnapshot) -> dict[str, str]:
        return {block_key(s.line, s.signal_id): s.aspect
                for s in self._applied(snap).track_controller.signals}

    @Property(list, notify=closuresChanged)
    def closures(self) -> list[dict[str, Any]]:
        """Closed blocks, for Active closures."""
        return self._view("closures")

    def _view_closures(self, snap: CtcSnapshot) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = [
            {"block": f"{block.line} {block.block_id}", "state": "Closed",
             "line": block.line, "blockId": block.block_id}
            for block in snap.closed_blocks]
        rows.sort(key=lambda r: (r["line"], _block_number(r["blockId"])))
        return rows

    @Slot(str, str, result="QVariantMap")
    # pylint: disable-next=invalid-name
    def switchDetail(self, line: str,  # noqa: N802
                     switch_id: str) -> dict[str, str]:
        """A switch's connections, reported and commanded positions, and
        ``held``: why a commanded switch is not where it was commanded
        ("" when it is, or nothing is commanded). A train on a block
        that locks it (its listed block or its points block,
        ``TrackGraph.locking_blocks``) holds it there; otherwise the
        wayside has not moved it yet (SCRUM-222)."""
        layout_line = self._layout.get(line)
        block = layout_line.block(switch_id) if layout_line else None
        if block is None or not block.switch:
            return {}
        normal, reverse = _switch_legs(line, switch_id, block.switch)
        applied = self._applied().track_controller
        reported = {(s.line, s.switch_id): s.position
                    for s in applied.switches}
        commanded = {
            (c.line, c.switch_id): c.position
            for c in self._module.snapshot().switch_commands}
        now = reported.get((line, switch_id))
        wanted = commanded.get((line, switch_id))
        held = ""
        if wanted is not None and now is not None and wanted != now:
            occupied = {o.block_id for o in applied.occupancy
                        if o.occupied and o.line == line}
            locking = sorted(
                TrackGraph(layout_line).locking_blocks(switch_id)
                & occupied, key=_block_number)
            held = (f"Held {now}: a train is on block {locking[0]}, which "
                    "locks the switch until it leaves." if locking
                    else f"Not moved yet: the wayside still reports {now}.")
        return {
            "normal": normal,
            "reverse": reverse,
            "reported": now if now is not None else NO_VALUE,
            "commanded": wanted if wanted is not None else NO_VALUE,
            "held": held,
        }

    @Property(int, notify=switchCommandCountChanged)
    # pylint: disable-next=invalid-name
    def switchCommandCount(self) -> int:  # noqa: N802
        """How many switches the dispatcher commands."""
        return self._view("switchCommandCount")

    # pylint: disable-next=invalid-name
    def _view_switchCommandCount(  # noqa: N802
            self, snap: CtcSnapshot) -> int:
        return len(snap.switch_commands)

    # -- Throughput ---------------------------------------------------

    def _view_throughput(self, snap: CtcSnapshot) -> dict[str, str]:
        """Tickets per hour on each line since the simulation started,
        keyed by line name; a dash until a simulated minute has
        passed."""
        hours = snap.elapsed_s / 3600
        sold = {line: 0 for line in sorted(self._layout)}
        for station, tickets in snap.tickets_sold.items():
            sold[self._station_lines[station]] += tickets
        return {line: (f"{tickets / hours:.0f}"
                       if snap.elapsed_s >= 60 else NO_VALUE)
                for line, tickets in sold.items()}

    @Property(dict, notify=throughputChanged)
    def throughput(self) -> dict[str, str]:
        """Tickets per hour on each line since 05:00."""
        return self._view("throughput")

    # -- Notices ------------------------------------------------------

    @Property(list, notify=noticesChanged)
    def notices(self) -> list[str]:
        """Messages for the dispatcher, newest last."""
        return list(self._view("notices")["notices"])

    def _view_notices(self, snap: CtcSnapshot) -> dict[str, list[Any]]:
        """The notices and the reversal alerts, which ``noticesChanged``
        notifies together."""
        return {"notices": self._notices(snap),
                "reversalAlerts": self._reversal_alerts(snap)}

    def _notices(self, snap: CtcSnapshot) -> list[str]:
        found = []
        waysides = self._applied(snap).track_controller.waysides
        ready = ready_lines(waysides)
        waiting = []
        for line in self._layout:
            if line in ready:
                continue
            held = [s for s in waysides if s.line == line and not s.ready]
            waiting.append(
                f"{line} ({'; '.join(_wayside_waiting(s) for s in held)})"
                if held else f"{line} (no wayside has reported)")
        if waiting:
            found.append(
                "Track Controller not ready on " + " and ".join(waiting)
                + " \u2014 nothing is sent to a line, and no train can be "
                "dispatched on it, until every wayside on it has a PLC "
                "program.")
        if snap.inputs_staged and self._clock is not None \
                and self._clock.paused:
            found.append("Track Controller update staged \u2014 it "
                         "applies when the clock runs.")
        for cancelled in snap.cancelled_orders[self._cancelled_seen:]:
            found.append(
                f"Order for {cancelled.train_id} to {cancelled.line} "
                f"block {cancelled.destination_block_id} cancelled: "
                f"{cancelled.reason}.")
        return found

    @staticmethod
    def _reversal_keys(snap: CtcSnapshot) -> set[tuple[str, str, str]]:
        return {(a.train_id, a.line, a.reverse_at)
                for a in snap.authorities if a.reverse_at}

    @staticmethod
    def _blocked_by(limit: TrainAuthority, snap: CtcSnapshot) -> str:
        """What stops a held train, as a clause: "T5 is standing in
        block 28", "block 29 is closed"."""
        if limit.reason == "occupied":
            standing = [t.train_id for t in snap.trains
                        if t.line == limit.line and limit.at in t.blocks]
            if standing:
                return (f"{standing[0]} is standing in block {limit.at} "
                        "and is not moving")
            return f"block {limit.at} is occupied"
        return {
            "closed": f"block {limit.at} is closed",
            "reserved": f"block {limit.at} is held by {limit.held_by}",
            "switch": f"switch {limit.at} is not set for its route",
            "held": (f"the schedule holds it at block {limit.at} until "
                     "the trains going the other way are through"),
        }.get(limit.reason, "there is no route without reversing")

    @Property(list, notify=noticesChanged)
    # pylint: disable-next=invalid-name
    def reversalAlerts(self) -> list[dict[str, str]]:  # noqa: N802
        """Trains the CTC holds because only reversing would get them
        round what blocks them: ``{train, line, reverseAt, destination,
        blockedBy}``. The CTC never reverses a train; the dispatcher
        decides."""
        return list(self._view("notices")["reversalAlerts"])

    def _reversal_alerts(self, snap: CtcSnapshot) -> list[dict[str, str]]:
        orders = self._orders(snap)
        alerts = []
        for limit in snap.authorities:
            key = (limit.train_id, limit.line, limit.reverse_at)
            if not limit.reverse_at or key in self._reversals_seen:
                continue
            order = orders.get(limit.train_id)
            alerts.append({
                "train": limit.train_id,
                "line": limit.line,
                "reverseAt": limit.reverse_at,
                "destination": (order.destination_block_id
                                if order else ""),
                "blockedBy": self._blocked_by(limit, snap),
            })
        return alerts

    @Slot(str)
    # pylint: disable-next=invalid-name
    def dismissReversal(self, train_id: str) -> None:  # noqa: N802
        """Stop alerting about one train's reversal until it clears."""
        snap = self._module.snapshot()
        self._reversals_seen |= {key for key in self._reversal_keys(snap)
                                 if key[0] == train_id}
        self._notify_notices()

    @Slot()
    # pylint: disable-next=invalid-name
    def dismissNotices(self) -> None:  # noqa: N802
        """Clear the cancelled-order notices (a staged update stays
        until it applies)."""
        self._cancelled_seen = len(self._module.snapshot().cancelled_orders)
        self._notify_notices()

    # -- Dispatcher actions -------------------------------------------

    @Slot(str, str, str, str, result=str)
    # pylint: disable-next=invalid-name
    def dispatchTrain(self, train_id: str, line: str,  # noqa: N802
                      block_id: str, arrival_text: str) -> str:
        """Dispatch or reroute a train; arrival is optional HH:MM."""
        arrival: float | None = None
        if arrival_text.strip():
            try:
                arrival = parse_time_of_day(arrival_text)
            except TimeOfDayError as error:
                return str(error)
        return self._act(self._module.dispatch, train_id, line, block_id,
                         arrival)

    @Slot(str, str, str, result="QVariantMap")
    # pylint: disable-next=invalid-name
    def dispatchPreview(self, train_id: str, line: str,  # noqa: N802
                        block_id: str) -> dict[str, str]:
        """The suggested speed and authority a dispatch would lead to,
        for the readouts before Dispatch; ``error`` says why there are
        none."""
        try:
            preview = self._module.preview_dispatch(train_id, line, block_id)
        except CtcError as error:
            return {"suggestedSpeed": NO_VALUE, "authorityBlocks": NO_VALUE,
                    "error": str(error)}
        return {"suggestedSpeed": _mph(preview.suggested_speed_mps),
                "authorityBlocks": str(preview.authority_blocks),
                "error": ""}

    # -- Stops (Manual mode)
    # --------------------------------------------

    @Property(dict, notify=stopQueuesChanged)
    # pylint: disable-next=invalid-name
    def stopQueues(self) -> dict[str, list[dict[str, Any]]]:  # noqa: N802
        """Each ordered train's stops, by train ID, for the Dispatch
        panel's list: the stop it is heading for first, then the ones
        queued after it. Each ``{index, block, name, station, arrival,
        state}``; ``state`` is ``yard`` (not on the track yet),
        ``heading``, ``at stop``, ``returning`` (to the yard) or
        ``queued``. A yard stop, heading there or queued last
        (``return_to_yard``), is named "Yard"."""
        return self._view("stopQueues")

    # pylint: disable-next=invalid-name
    def _view_stopQueues(  # noqa: N802
            self, snap: CtcSnapshot) -> dict[str, list[dict[str, Any]]]:
        heads = {t.train_id: t.blocks for t in snap.trains}
        queued: dict[str, list[DispatchOrder]] = {}
        for stop in snap.queued_stops:
            queued.setdefault(stop.train_id, []).append(stop)
        returning = set(snap.returning_trains)
        yard_queued = set(snap.yard_queued)
        result = {}
        for order in snap.orders:
            train_id = order.train_id
            blocks = heads.get(train_id)
            if train_id in returning:
                first = "returning"
            elif blocks is None:
                first = "yard"
            elif blocks == (order.destination_block_id,):
                first = "at stop"
            else:
                first = "heading"
            stops = [order, *queued.get(train_id, ())]
            result[train_id] = [
                self._stop_card(i, stop, first if i == 0 else "queued",
                                yard=(i == 0 and train_id in returning)
                                or (i == len(stops) - 1 and i > 0
                                    and train_id in yard_queued))
                for i, stop in enumerate(stops)]
        return result

    def _stop_card(self, index: int, stop: DispatchOrder,
                   state: str, yard: bool = False) -> dict[str, Any]:
        layout_line = self._layout.get(stop.line)
        block = (layout_line.block(stop.destination_block_id)
                 if layout_line else None)
        station = block is not None and block.station is not None
        return {
            "index": index,
            "line": stop.line,
            "block": stop.destination_block_id,
            "name": ("Yard" if yard
                     else block.station.title() if station and block.station
                     else f"Block {stop.destination_block_id}"),
            "station": station,
            "arrival": (format_time_of_day(stop.arrival_s)
                        if stop.arrival_s is not None else NO_VALUE),
            "state": state,
        }

    @Slot(str, result=str)
    # pylint: disable-next=invalid-name
    def stopAction(self, train_id: str) -> str:  # noqa: N802
        """The Dispatch panel's button for a train: "Dispatch train"
        when it has no order (a new train, or one with none left), else
        "Queue stop" (on its way back to the yard too: the stop goes
        before the yard)."""
        snap = self._module.snapshot()
        return ("Queue stop" if train_id in self._orders(snap)
                else "Dispatch train")

    @Slot(str, str, str, str, result=str)
    # pylint: disable-next=invalid-name
    def addStop(self, train_id: str, line: str,  # noqa: N802
                block_id: str, arrival_text: str) -> str:
        """Dispatch a train to a station or block, or queue the stop
        after its last (``stopAction``); arrival is optional HH:MM.
        Return the refusal's text, or ""."""
        arrival: float | None = None
        if arrival_text.strip():
            try:
                arrival = parse_time_of_day(arrival_text)
            except TimeOfDayError as error:
                return str(error)
        return self._act(self._module.queue_stop, train_id, line,
                         block_id, arrival)

    @Slot(str, int, list, result=str)
    # pylint: disable-next=invalid-name
    def removeStop(self, train_id: str, index: int,  # noqa: N802
                   shown: list[str] | None = None) -> str:
        """Remove one of a train's stops (0: the one it is heading
        for); return the refusal's text, or "". ``shown`` is the
        stops' blocks as the list showed them: if the train has moved
        on since, nothing is removed (``CtcOffice.remove_stop``)."""
        return self._act(self._module.remove_stop, train_id, index,
                         _blocks(shown))

    @Slot(str, int, int, list, result=str)
    # pylint: disable-next=invalid-name
    def moveStop(self, train_id: str, from_index: int,  # noqa: N802
                 to_index: int, shown: list[str] | None = None) -> str:
        """Move one of a train's stops; return the refusal's text, or
        "". ``shown`` as for ``removeStop``."""
        return self._act(self._module.move_stop, train_id, from_index,
                         to_index, _blocks(shown))

    @Slot(str, result=str)
    # pylint: disable-next=invalid-name
    def returnToYard(self, train_id: str) -> str:  # noqa: N802
        """Queue the yard as a manual train's last stop, after the ones
        it has, where it is retired (R66, D022); return the refusal's
        text, or "" (``CtcOffice.return_to_yard``)."""
        return self._act(self._module.return_to_yard, train_id)

    @Slot(str, str, result=str)
    # pylint: disable-next=invalid-name
    def closeBlock(self, line: str, block_id: str) -> str:  # noqa: N802
        """Close a block; says so instead if it already is, which the
        module would otherwise do silently."""
        state = self.closureState(line, block_id)
        if state:
            return f"{line} {block_id} is already {state}."
        return self._act(self._module.set_block_closed, line, block_id,
                         True)

    @Slot(str, str, result=str)
    # pylint: disable-next=invalid-name
    def closureState(self, line: str, block_id: str) -> str:  # noqa: N802
        """``closed``, or "" for an open block."""
        block = BlockRef(line, block_id)
        return ("closed" if block in self._module.snapshot().closed_blocks
                else "")

    @Slot(str, str, result=str)
    # pylint: disable-next=invalid-name
    def reopenBlock(self, line: str, block_id: str) -> str:  # noqa: N802
        """Reopen a closed block; the refusal's text, or ""."""
        return self._act(self._module.set_block_closed, line, block_id,
                         False)

    @Slot(str, str, int, result=str)
    # pylint: disable-next=invalid-name
    def setSwitch(self, line: str, switch_id: str,  # noqa: N802
                  position: int) -> str:
        """Command a switch: position 0 is normal, 1 reverse."""
        if position not in (0, 1):
            return "Choose Normal or Reverse."
        return self._act(self._module.set_switch, line, switch_id,
                         _SWITCH_POSITIONS[position])

    @Slot(str, str, result=str)
    # pylint: disable-next=invalid-name
    def releaseSwitch(self, line: str, switch_id: str) -> str:  # noqa
        """Release a commanded switch; refusal or ""."""
        return self._act(self._module.release_switch, line, switch_id)

    # -- Operating mode and clock speed -------------------------------

    @Property(bool, notify=maintenanceModeChanged)
    # pylint: disable-next=invalid-name
    def maintenanceMode(self) -> bool:  # noqa: N802
        """Whether the module is in maintenance mode."""
        return self._module.snapshot().maintenance_mode

    @Slot(bool)
    # pylint: disable-next=invalid-name
    def setMaintenanceMode(self, active: bool) -> None:  # noqa: N802
        """Apply the window's operating mode to the module."""
        if active != self.maintenanceMode:
            self._act(self._module.set_maintenance_mode, active)

    @Property(bool, notify=clockSpeedupChanged)
    # pylint: disable-next=invalid-name
    def clockSpeedup(self) -> bool:  # noqa: N802
        """Whether the module asks for 10x (True) or 1x."""
        return self._module.snapshot().outputs.clock_speedup

    @Slot(bool)
    # pylint: disable-next=invalid-name
    def setClockSpeedup(self, active: bool) -> None:  # noqa: N802
        """Apply the window's clock speed (10x is True) to the
        module."""
        if active != self.clockSpeedup:
            self._act(self._module.set_clock_speedup, active)

    @Slot(bool)
    # pylint: disable-next=invalid-name
    def setClockPaused(self, paused: bool) -> None:  # noqa: N802
        """Apply the window's Run / Pause to the module's clock_paused
        output, for the central harness."""
        if paused != self._module.snapshot().outputs.clock_paused:
            self._act(self._module.set_clock_paused, paused)

    # -- Schedule -----------------------------------------------------

    @Property(str, notify=scheduleChanged)
    # pylint: disable-next=invalid-name
    def scheduleFile(self) -> str:  # noqa: N802
        """The loaded schedule's file name, or ""."""
        return self._schedule_file

    @Property(str, notify=scheduleChanged)
    # pylint: disable-next=invalid-name
    def scheduleError(self) -> str:  # noqa: N802
        """Why the last schedule failed to load, or ""."""
        return self._schedule_error

    @Property(str, notify=scheduleChanged)
    # pylint: disable-next=invalid-name
    def scheduleStart(self) -> str:  # noqa: N802
        """When the loaded schedule's time zero is: set the moment the
        clock runs with it loaded, whatever the time then."""
        snap = self._module.snapshot()
        if not snap.scheduled_runs:
            return ""
        if snap.schedule_start_s is None:
            return "T = 0 when you press Run"
        return f"T = 0 at {format_time_of_day(snap.schedule_start_s)}"

    @Property(list, notify=departuresChanged)
    def departures(self) -> list[dict[str, Any]]:
        """Every run of the schedule as a row for the Departures table:
        when it is due out of the yard, its train, and how far it has
        got."""
        return self._view("departures")

    def _view_departures(self, snap: CtcSnapshot) -> list[dict[str, Any]]:
        return [
            {"time": format_time_of_day(run.departure_s),
             "train": run.train_id,
             "status": _run_status(run)}
            for run in snap.scheduled_runs
        ]

    @Property(bool, notify=scheduleChanged)
    # pylint: disable-next=invalid-name
    def dispatchRunning(self) -> bool:  # noqa: N802
        """Automatic dispatch is carrying out a loaded schedule."""
        snap = self._module.snapshot()
        return (snap.automatic_mode and not snap.dispatch_paused
                and bool(snap.scheduled_runs))

    @Property(bool, notify=scheduleChanged)
    # pylint: disable-next=invalid-name
    def dispatchPaused(self) -> bool:  # noqa: N802
        """Whether automatic dispatch is paused."""
        return self._module.snapshot().dispatch_paused

    @Slot(bool)
    # pylint: disable-next=invalid-name
    def setDispatchPaused(self, paused: bool) -> None:  # noqa: N802
        """Pause or resume automatic dispatch."""
        self._act(self._module.set_dispatch_paused, paused)

    @Slot(bool)
    # pylint: disable-next=invalid-name
    def setAutomaticMode(self, active: bool) -> None:  # noqa: N802
        """The window's operating mode is Automatic (or no longer)."""
        self._act(self._module.set_automatic_mode, active)

    @Slot(QUrl)
    # pylint: disable-next=invalid-name
    def loadSchedule(self, url: QUrl) -> None:  # noqa: N802
        """Load a schedule file; on failure keep the current one."""
        path = Path(url.toLocalFile())
        try:
            schedule = load_schedule(path)
            # The module checks it against the track too.
            self._module.load_schedule(schedule)
        except CtcError as error:
            self._schedule_error = str(error)
        else:
            self._schedule_file = path.name
            self._schedule_error = ""
            self._refresh()
        self.scheduleChanged.emit()
