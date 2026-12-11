"""How the harness builds every module's inputs, as integrated so far.

``SystemEdges`` gives the modules wired in their real edges (D005), and
gives every module still a stub its producers' outputs whole
(``stub_edges``). Phase 1 wired in the Train Model and the Train
Controller SW, Phase 2 the Track Model, Phase 3 the Track Controller
SW, and Phase 4 the CTC Office:

- Both Track Controllers run every wayside of both lines on the same
  inputs. Each wayside is assigned to one of them for the run; its
  commands and its report come from that one, and the other's are only
  compared with them (``wayside_mask``). Where they differ, the harness
  logs it and the assigned one's stand.
- The CTC Office takes each wayside's report from the Track Controller
  that drives it (occupancy, switches, crossings and the wayside's
  readiness; ``wayside_edges``), and the Track Model's ticket
  sales, each sale exactly once (R52, ``track_edges.TicketSales``).
  It runs the clock: the harness reads its ``clock_paused`` and
  ``clock_speedup`` (``core``).
- Nothing runs until a person has loaded a PLC program on every
  wayside (R44, R70): until each line's waysides are ready, the CTC
  Office releases no train and sends nothing for the line. The clock
  runs on. The harness logs each line's readiness as it changes.
- The trains in service are a roster (``roster``, D022) that the CTC
  Office's ``new_trains`` and ``retired_trains`` keep, each event
  applied exactly once.
- A released train enters at its line's yard exit block (D022). It
  joins the Track Model first, which places it there from a stand-in
  report (``track_edges.placement_report``) until its Train Model
  reports it. It joins its Train Model once the Track Model feeds it,
  and its Train Controller, the one the roster assigned it at release
  (one HW train at a time, ``roster``), once the Train Model reports
  it: each needs that input on every tick. Until its
  first commands arrive, the Train Model holds the train
  (``train_edges.INERT_COMMANDS``).
- Each Track Controller takes the CTC Office's suggestions, closures
  and switch commands for both lines, and the Track Model's occupancy
  and device read-back; the Track Model takes the masked
  per-block commands, switches, crossings and lights, and each train's
  Train Model report (``wayside_edges``, ``track_edges``). Each train's
  Train Model takes its Track Model feed and its Train Controller's
  commands; each Train Controller takes its Train Model's outputs and
  the light the Track Model showed it (``track_edges``,
  ``train_edges``).
- A train the Track Model stops feeding has left the track: it ran
  into the yard. It leaves every input, and the harness logs it, but
  it stays on the roster until the CTC Office retires it.
- A train the Train Model rejects on a tick is logged as the Train
  Model's ``TICK_REJECTED``, naming the train.

Every module steps on the outputs every module gave on the tick
before (R1), the CTC Office too: a report reaches it a tick after the
Track Controller makes it, and its suggestions reach the Track
Controller a tick later.

Every train's inputs to the Train Model and the Train Controller are
keyed by train ID under ``trains``, with its line, as their processes
expect (``train_model.module_process``, ``train_ctrl.module_process``).
The CTC Office's, the Track Model's and the Track Controller's are
their own (``ctc.wire``, ``track_model.wire``, ``track_ctrl.wire``).
"""

from __future__ import annotations

__all__ = ["CONTROLLER_FOR_VARIANT", "SystemEdges"]

from collections.abc import Collection, Iterable, Mapping
from typing import Any

from common.harness import hw_wayside_edges
from common.harness import wayside_edges
from common.harness.modules import (
    CTC_OFFICE,
    TRACK_CONTROLLER_HW,
    TRACK_CONTROLLER_SW,
    TRACK_MODEL,
    TRAIN_CONTROLLER_HW,
    TRAIN_CONTROLLER_SW,
    TRAIN_MODEL,
    WIRED_MODULES,
)
from common.harness.roster import HW, SW, Event, Roster
from common.harness.stub_edges import stub_inputs
from common.harness.track_devices import TrackDevices
from common.harness.track_edges import (
    YARD_EXIT_BLOCKS,
    BlockNames,
    TicketSales,
    placement_report,
    track_model_to_train_model,
    train_model_to_track_model,
)
from common.harness.train_edges import (
    INERT_COMMANDS,
    train_controller_to_train_model,
    train_model_to_train_controller,
)
from common.harness.wayside_edges import (
    line_ready,
    merge_ctc_inputs,
    track_controller_to_ctc,
    track_controller_to_track_model,
)
from common.harness.wayside_mask import (
    DEFAULT_ASSIGNMENT,
    WAYSIDES,
    SyncCheck,
    assignment_text,
    combine,
)

#: The module behind each Train Controller variant a train runs on.
CONTROLLER_FOR_VARIANT: Mapping[str, str] = {
    SW: TRAIN_CONTROLLER_SW,
    HW: TRAIN_CONTROLLER_HW,
}

#: Both Track Controllers run every line; ``wayside_mask`` picks whose
#: output drives each wayside.
TRACK_CONTROLLERS = (TRACK_CONTROLLER_SW, TRACK_CONTROLLER_HW)
LINES = ("Green", "Red")

HARNESS = "harness"

# A Track Controller's inputs before its producers have replied.
_NO_CTC: Mapping[str, Any] = {
    "closed_blocks": [], "switch_commands": [], "route_requests": [],
    "suggestions": [],
}
_NO_TRACK_MODEL: Mapping[str, Any] = {
    "occupied_blocks": [], "switch_positions": [], "crossings_active": [],
    "signal_aspects": [],
}


class SystemEdges:
    """Real edges into the modules wired in, stub edges for the rest."""

    def __init__(
        self,
        wired: Collection[str] = WIRED_MODULES,
        devices: TrackDevices | None = None,
        assignment: Mapping[str, str] = DEFAULT_ASSIGNMENT,
    ) -> None:
        """Prepare the edges, with no train in service.

        Args:
            wired: The modules that are real, not stubs.
            devices: Where each switch and light stands; read from the
                layout files if None.
            assignment: The Track Controller that drives each wayside
                (``wayside_mask.load_assignment``).
        """
        self._assignment = dict(assignment)
        self._sync = SyncCheck(self._assignment)
        # What each Track Controller last sent, and the two masked into
        # one: both the Track Model and the CTC Office take it.
        self._sent: dict[str, Mapping[str, Any]] = {}
        self._combined: dict[str, Any] | None = None
        self._wired = frozenset(wired)
        self._devices = TrackDevices.load() if devices is None else devices
        self._roster = Roster(CTC_OFFICE)
        self._names = BlockNames()
        self._sales = TicketSales()
        # Each line's readiness as last logged.
        self._ready: dict[str, bool] = {}
        # Trains the Track Model has fed, and those it fed and then
        # stopped feeding: they left the track.
        self._on_track: set[str] = set()
        self._off_track: set[str] = set()

    @property
    def roster(self) -> Roster:
        """The trains in service."""
        return self._roster

    @property
    def block_names(self) -> BlockNames:
        """The Track Model's block names, as learned so far."""
        return self._names

    @property
    def assignment_text(self) -> str:
        """Which Track Controller drives each wayside, for the log."""
        return assignment_text(self._assignment)

    @property
    def sync(self) -> SyncCheck:
        """Whether the two Track Controllers agree."""
        return self._sync

    def tick_completed(
        self,
        tick: int,
        sim_time_s: float,
        fresh: Mapping[str, Mapping[str, Any]],
    ) -> list[Event]:
        """Act on a tick's new outputs, once each.

        Applies the CTC Office's train events, logs each line's
        readiness as it changes, passes the Track Model's ticket sales
        on, and follows the trains on the track.

        Args:
            tick: The tick that is over.
            sim_time_s: Its simulation time.
            fresh: The outputs each module replied with on it.

        Returns:
            Events to log.
        """
        events: list[Event] = []
        if CTC_OFFICE in fresh:
            events += self._roster.apply(fresh[CTC_OFFICE], sim_time_s)
        rejected = fresh.get(TRAIN_MODEL, {}).get("rejected", {})
        if TRAIN_MODEL in self._wired and isinstance(rejected, Mapping):
            events += [
                (TRAIN_MODEL, "TICK_REJECTED", f"{train_id}: {reason}")
                for train_id, reason in rejected.items()
            ]
        events += self._track_controllers(fresh)
        # Sales the CTC Office stepped on are done with; this tick's
        # go to it on the next.
        self._sales.delivered(CTC_OFFICE in fresh)
        in_service = {entry.train_id for entry in self._roster}
        self._on_track &= in_service
        self._off_track &= in_service
        if TRACK_MODEL in fresh:
            track_model = fresh[TRACK_MODEL]
            self._names.learn(_occupancy(track_model))
            events += self._follow_trains(_feeds(track_model))
            if CTC_OFFICE in self._wired:
                self._sales.add(track_model)
        return events

    def inputs_for(
        self,
        consumer: str,
        tick: int,
        sim_time_s: float,
        outputs: Mapping[str, Mapping[str, Any]],
    ) -> dict[str, Any]:
        """Return one module's inputs for a tick.

        Raises:
            KeyError: If a producer's outputs lack a field its edge
                maps; the harness then skips the consumer this tick.
        """
        if consumer not in self._wired:
            return stub_inputs(consumer, outputs)
        if consumer == CTC_OFFICE:
            return self._ctc_inputs(outputs)
        if consumer == TRACK_MODEL:
            return self._track_model_inputs(outputs)
        if consumer in TRACK_CONTROLLERS:
            result = self._track_controller_inputs(consumer, outputs)
            if consumer == TRACK_CONTROLLER_HW:
                result["time_s"] = sim_time_s
            return result
        if consumer == TRAIN_MODEL:
            return self._train_model_inputs(outputs)
        if consumer in CONTROLLER_FOR_VARIANT.values():
            return self._train_controller_inputs(consumer, outputs)
        raise KeyError(f"no edges into {consumer} yet")

    def _ctc_inputs(
        self, outputs: Mapping[str, Mapping[str, Any]]
    ) -> dict[str, Any]:
        # What each wayside's Track Controller reported, and the ticket
        # sales the CTC Office has not stepped on.
        combined = self._masked(outputs)
        return {
            "track_controller": (
                merge_ctc_inputs([]) if combined is None
                else track_controller_to_ctc(combined)
            ),
            "track_model": {"ticket_sales": self._sales.send()},
        }

    def _masked(
        self, outputs: Mapping[str, Mapping[str, Any]]
    ) -> dict[str, Any] | None:
        # The Track Controllers' last outputs as one, or None before
        # either has replied. Kept until one of them sends new outputs.
        sent = {
            name: outputs[name] for name in TRACK_CONTROLLERS
            if name in self._wired and outputs.get(name)
        }
        if not sent:
            return None
        if self._combined is None or len(sent) != len(self._sent) or any(
            self._sent.get(name) is not each for name, each in sent.items()
        ):
            self._combined = combine(
                {name: _sw_form(name, each) for name, each in sent.items()},
                self._assignment,
            )
            self._sent = sent
        return self._combined

    def _track_controllers(
        self, fresh: Mapping[str, Mapping[str, Any]]
    ) -> list[Event]:
        # Whether the two agree on this tick, and each line's readiness.
        new = {
            name: fresh[name] for name in TRACK_CONTROLLERS
            if name in fresh and name in self._wired
        }
        if not new:
            return []
        events: list[Event] = []
        if len(new) == len(TRACK_CONTROLLERS):
            # Only outputs of one tick compare. One that rejected its
            # tick
            # is in the log already, and shows here if it has drifted.
            events += self._sync.compare(*(
                _sw_form(name, new[name]) for name in TRACK_CONTROLLERS
            ))
        combined = self._masked({**self._sent, **new})
        if combined is not None:
            for line in LINES:
                events += self._readiness(line, combined["ctc_reports"])
        return events

    def _readiness(
        self, line: str, waysides: list[Mapping[str, Any]]
    ) -> list[Event]:
        # One event when a line's readiness changes, once its waysides
        # have reported: which are not ready, and why.
        if not any(each["line"] == line for each in waysides):
            return []
        ready = line_ready(waysides, line)
        if self._ready.get(line) == ready:
            return []
        self._ready[line] = ready
        drivers = {
            self._assignment[name]
            for name, (each, _) in WAYSIDES.items() if each == line
        }
        source = drivers.pop() if len(drivers) == 1 else HARNESS
        if ready:
            return [(source, "WAYSIDES_READY", line)]
        reasons: dict[str, list[str]] = {}
        for each in waysides:
            if each["line"] == line and not each["ready"]:
                reasons.setdefault(each["reason"], []).append(
                    each["wayside_id"]
                )
        detail = "; ".join(
            f"{', '.join(ids)}: {reason or 'not ready'}"
            for reason, ids in reasons.items()
        )
        return [(source, "WAYSIDES_NOT_READY", f"{line}: {detail}")]

    def _follow_trains(self, feeds: Mapping[str, Any]) -> list[Event]:
        # Note each train the Track Model feeds; one it fed before and
        # feeds no more has left the track.
        events: list[Event] = []
        for entry in self._roster:
            train_id = entry.train_id
            if train_id in feeds:
                self._on_track.add(train_id)
            elif (train_id in self._on_track
                  and train_id not in self._off_track):
                self._off_track.add(train_id)
                events.append((HARNESS, "TRAIN_LEFT_TRACK", train_id))
        return events

    def _track_controller_inputs(
        self, consumer: str, outputs: Mapping[str, Mapping[str, Any]]
    ) -> dict[str, Any]:
        # What the CTC Office sends for both lines, and what the Track
        # Model reported of them: the same for both Track Controllers.
        edge = _wayside_mapping(consumer)
        ctc = outputs.get(CTC_OFFICE)
        track_model = outputs.get(TRACK_MODEL)
        return {
            "ctc": _joined(
                edge.ctc_to_track_controller(ctc, line) for line in LINES
            ) if ctc and CTC_OFFICE in self._wired else dict(_NO_CTC),
            "track_model": _joined(
                edge.track_model_to_track_controller(
                    track_model, line, self._names, self._devices
                )
                for line in LINES
            ) if track_model and TRACK_MODEL in self._wired
            else dict(_NO_TRACK_MODEL),
        }

    def _track_model_inputs(
        self, outputs: Mapping[str, Mapping[str, Any]]
    ) -> dict[str, Any]:
        # Each wayside's commands from its Track Controller, and every
        # train on the track: its Train Model's report, or, until the
        # Train Model reports a block for it, the stand-in that places
        # it at the yard exit.
        combined = self._masked(outputs) if self._names else None
        controller = {} if combined is None else (
            track_controller_to_track_model(
                combined, self._names, self._devices
            )
        )
        reports = _trains(outputs.get(TRAIN_MODEL))
        trains = {}
        for entry in self._roster:
            train_id = entry.train_id
            if train_id in self._off_track or not self._names:
                continue
            report = reports.get(train_id)
            if report is None or not report["track"]["block_id"]:
                trains[train_id] = placement_report(
                    self._names.track_model_name(
                        entry.line, YARD_EXIT_BLOCKS[entry.line]
                    )
                )
            else:
                trains[train_id] = train_model_to_track_model(
                    report, entry.line, self._names
                )
        return {"controller": controller, "trains": trains}

    def _train_model_inputs(
        self, outputs: Mapping[str, Mapping[str, Any]]
    ) -> dict[str, Any]:
        # Every train the Track Model feeds: its feed, and its own
        # Train Controller's last commands, or the inert ones before
        # the first.
        feeds = _feeds(outputs.get(TRACK_MODEL))
        commands = {
            variant: _trains(outputs.get(controller))
            for variant, controller in CONTROLLER_FOR_VARIANT.items()
        }
        trains = {}
        for entry in self._roster:
            train_id = entry.train_id
            feed = feeds.get(train_id)
            if feed is None or train_id in self._off_track:
                continue
            train_commands = commands[entry.controller].get(train_id)
            trains[train_id] = {
                "line": entry.line,
                "controller": (
                    dict(INERT_COMMANDS) if train_commands is None
                    else train_controller_to_train_model(train_commands)
                ),
                "track": track_model_to_train_model(feed, self._names),
            }
        return {"trains": trains}

    def _train_controller_inputs(
        self, consumer: str, outputs: Mapping[str, Mapping[str, Any]]
    ) -> dict[str, Any]:
        # The trains assigned to this controller that the Train Model
        # has reported: its outputs, and the light the train last saw.
        reports = _trains(outputs.get(TRAIN_MODEL))
        seen = (outputs.get(TRACK_MODEL) or {}).get("signal_seen") or {}
        trains = {}
        for entry in self._roster:
            train_id = entry.train_id
            report = reports.get(train_id)
            if (
                CONTROLLER_FOR_VARIANT[entry.controller] != consumer
                or report is None
                or train_id in self._off_track
            ):
                continue
            # The Train Model reports a station's beacon on the
            # station's own block, every tick the train is there, as the
            # Train Controller needs it (M6).
            inputs = train_model_to_train_controller(report["controller"])
            aspect = seen.get(train_id)
            if aspect is not None:
                inputs["signal_light_ahead"] = aspect
            trains[train_id] = {"line": entry.line, "inputs": inputs}
        return {"trains": trains}


def _wayside_mapping(module: str) -> Any:
    return hw_wayside_edges if module == TRACK_CONTROLLER_HW else wayside_edges


def _sw_form(module: str, outputs: Mapping[str, Any]) -> Mapping[str, Any]:
    # A Track Controller's outputs in the SW variant's JSON form.
    if module == TRACK_CONTROLLER_HW:
        return hw_wayside_edges.sw_outputs(outputs)
    return outputs


def _joined(parts: Iterable[Mapping[str, list[Any]]]) -> dict[str, list[Any]]:
    # Each line's lists as one.
    joined: dict[str, list[Any]] = {}
    for part in parts:
        for field, values in part.items():
            joined.setdefault(field, []).extend(values)
    return joined


def _trains(outputs: Mapping[str, Any] | None) -> Mapping[str, Any]:
    # One module's outputs per train; none from a stub or before the
    # module's first reply.
    trains = (outputs or {}).get("trains")
    return trains if isinstance(trains, Mapping) else {}


def _feeds(outputs: Mapping[str, Any] | None) -> Mapping[str, Any]:
    # The Track Model's feed for each train on the track.
    feeds = (outputs or {}).get("train_feeds")
    return feeds if isinstance(feeds, Mapping) else {}


def _occupancy(outputs: Mapping[str, Any] | None) -> Mapping[str, Any]:
    # The Track Model's occupancy, by its block names.
    controller = (outputs or {}).get("controller")
    if not isinstance(controller, Mapping):
        return {}
    occupancy = controller.get("block_occupancy")
    return occupancy if isinstance(occupancy, Mapping) else {}
