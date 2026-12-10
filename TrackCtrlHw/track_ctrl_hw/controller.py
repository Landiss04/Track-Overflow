"""The hardware Track Controller: every wayside of both lines.

``HwTrackController`` implements the ``TrackController`` protocol in
``track_ctrl_hw.interface``. It holds one ``Wayside`` per loaded
database, and scans each of them once per step. The software Track
Controller does the same with the same waysides.

The track is safe only with every wayside running its program, so a
whole line stalls with any part of it: while one wayside is not ready,
every wayside of its line holds its fail-safe outputs. The other line
runs on.
"""

from __future__ import annotations

import math
from typing import Any, Iterable, Mapping

from track_ctrl_hw.errors import (
    InvalidInputError,
    InvalidTimeStepError,
    PlcError,
    TerritoryError,
)
from track_ctrl_hw.interface import (
    SIGNAL_ASPECTS,
    SWITCH_POSITIONS,
    BlockKey,
    BlockRef,
    ProgramInfo,
    Suggestion,
    SwitchPosition,
    Territory,
    TrackCircuitCommand,
    TrackControllerInputs,
    TrackControllerOutputs,
    TrackControllerSnapshot,
    TrackModelOutputs,
)
from track_ctrl_hw.wayside import Wayside


class HwTrackController:
    """Every loaded wayside controller. See ``TrackController``."""

    def __init__(self) -> None:
        self._waysides: dict[str, Wayside] = {}
        self._maintenance = False
        self._time_s: float | None = None
        self._ticks = 0

    # -- configuration, from the Track Controller UI -----------------

    @property
    def line(self) -> str | None:
        """The lines of the loaded waysides, ``Green and Red``; None
        before any is loaded."""
        lines = dict.fromkeys(
            wayside.territory.line for wayside in self._waysides.values()
        )
        return " and ".join(lines) or None

    @property
    def wayside_ids(self) -> tuple[str, ...]:
        """Loaded waysides, in load order."""
        return tuple(self._waysides)

    @property
    def ticks(self) -> int:
        """Steps taken since the last reset."""
        return self._ticks

    def not_ready_reasons(self) -> tuple[str, ...]:
        """What startup still needs, one line per cause; empty when
        every wayside is ready."""
        if not self._waysides:
            return ("No wayside database is loaded.",)
        return tuple(
            f"Wayside {wayside_id}: {wayside.not_ready_reason}"
            for wayside_id, wayside in self._waysides.items()
            if wayside.not_ready_reason
        )

    def load_territory(self, territory: Territory) -> tuple[str, ...]:
        """Add a wayside, or replace the one with the same ID.

        Returns:
            Notices for the user: a replaced wayside's program goes with
            it, as on the software Track Controller.

        Raises:
            TerritoryError: If the territory claims a block another
                wayside governs.
        """
        for other_id, other in self._waysides.items():
            if other_id == territory.wayside_id:
                continue
            shared = sorted(
                (key for key in territory.keys if other.owns(key)),
                key=lambda key: int(key.block_id),
            )
            if shared:
                raise TerritoryError(
                    f"Wayside {other_id} already governs block "
                    f"{shared[0].label}; a block belongs to one wayside."
                )
        wayside = Wayside(territory)
        notices: list[str] = []
        previous = self._waysides.get(territory.wayside_id)
        if previous is not None and previous.program is not None:
            notices.append(
                f"Wayside {territory.wayside_id}'s PLC program was unloaded "
                "with its old database. Load a program for the new one."
            )
        self._waysides[territory.wayside_id] = wayside
        return tuple(notices)

    def load_program(
        self, wayside_id: str, source: str, file_name: str,
        checksum: str | None = None,
    ) -> ProgramInfo:
        """Replace a wayside's PLC program; see ``TrackController``.

        Raises:
            PlcError: If the program has an error or a warning or does
                not fit, or no such wayside is loaded, or ``checksum``
                is
                given and the program does not have it.
        """
        wayside = self._waysides.get(wayside_id)
        if wayside is None:
            raise PlcError(f"No wayside {wayside_id} is loaded.")
        return wayside.load_program(
            source, file_name, self._time_s, checksum)

    def set_switch(
        self, wayside_id: str, switch_id: str,
        position: SwitchPosition | None,
    ) -> None:
        """Hold one switch by hand, or with ``None`` release it.

        It takes effect at the next scan. The CTC Office's command for
        the same switch still wins, a train still locks it, and the end
        of maintenance releases it.

        Raises:
            InvalidInputError: If maintenance is off, or there is no
            such
                wayside, switch or position.
        """
        wayside = self._waysides.get(wayside_id)
        if wayside is None:
            raise InvalidInputError(f"No wayside {wayside_id} is loaded.")
        if position is not None and not self._maintenance:
            raise InvalidInputError(
                "A switch can be set by hand only while the CTC Office has "
                "the system in maintenance."
            )
        wayside.set_hand_switch(switch_id, position)

    def reset(self) -> None:
        """Forget every scan and program; keep territories."""
        for wayside in self._waysides.values():
            wayside.reset()
        self._maintenance = False
        self._time_s = None
        self._ticks = 0

    # -- the module boundary -----------------------------------------

    def step(
        self, dt: float, inputs: TrackControllerInputs
    ) -> TrackControllerOutputs:
        """Scan every wayside once; see ``TrackController.step``."""
        if (
            isinstance(dt, bool)
            or not isinstance(dt, (int, float))
            or not math.isfinite(dt)
            or dt <= 0
        ):
            raise InvalidTimeStepError(
                f"dt must be finite and positive, got {dt!r}"
            )
        _validate(inputs)
        # One that is not ready stops its whole line: the first of each.
        stalls: dict[str, str] = {}
        for wayside_id, wayside in self._waysides.items():
            if wayside.not_ready_reason:
                stalls.setdefault(wayside.territory.line, (
                    f"Wayside {wayside_id} is not ready: "
                    f"{wayside.not_ready_reason}"
                ))
        # The CTC Office sends no mode flag: a switch command in effect
        # is
        # what maintenance mode looks like from here.
        maintenance = any(
            switch.key.ref in inputs.ctc.switch_commands
            for wayside in self._waysides.values()
            for switch in wayside.territory.switches
        )
        self._maintenance = maintenance
        if not maintenance:
            for wayside in self._waysides.values():
                wayside.release_hand_switches()
        circuits: dict[BlockKey, TrackCircuitCommand] = {}
        switches = {}
        crossings = {}
        signals = {}
        reports = []
        for wayside in self._waysides.values():
            result = wayside.scan(
                float(dt), inputs.time_s, inputs.ctc, inputs.track_model,
                stalls.get(wayside.territory.line, ""), maintenance,
            )
            circuits.update(result.track_circuits)
            switches.update(result.switch_commands)
            crossings.update(result.crossing_commands)
            signals.update(result.signal_commands)
            reports.append(result.report)
        self._time_s = inputs.time_s
        self._ticks += 1
        return TrackControllerOutputs(
            track_model=TrackModelOutputs(
                track_circuits=circuits,
                switch_commands=switches,
                crossing_commands=crossings,
                signal_commands=signals,
            ),
            ctc_reports=tuple(reports),
        )

    def snapshot(self) -> TrackControllerSnapshot:
        """Current state for display. No side effects."""
        not_ready = self.not_ready_reasons()
        return TrackControllerSnapshot(
            line=self.line,
            waysides=tuple(
                wayside.snapshot() for wayside in self._waysides.values()
            ),
            time_s=self._time_s,
            ticks=self._ticks,
            ready=not not_ready,
            not_ready=not_ready,
            maintenance=self._maintenance,
        )

    def snapshot_part(self, index: int) -> TrackControllerSnapshot:
        """``snapshot()`` holding only wayside ``index``. No side
        effects.

        The display is sent a wayside at a time, so no one reply builds
        and sends every wayside (see ``common/hw_link/agent.py``).
        """
        not_ready = self.not_ready_reasons()
        return TrackControllerSnapshot(
            line=self.line,
            waysides=(tuple(self._waysides.values())[index].snapshot(),),
            time_s=self._time_s,
            ticks=self._ticks,
            ready=not not_ready,
            not_ready=not_ready,
            maintenance=self._maintenance,
        )


def _validate(inputs: Any) -> None:
    # Reject anything step must not act on, before any state changes.
    if not isinstance(inputs, TrackControllerInputs):
        raise InvalidInputError("inputs must be TrackControllerInputs")
    if (
        isinstance(inputs.time_s, bool)
        or not isinstance(inputs.time_s, (int, float))
        or not math.isfinite(inputs.time_s)
        or inputs.time_s < 0
    ):
        raise InvalidInputError(
            f"time_s must be a finite, non-negative number, got "
            f"{inputs.time_s!r}"
        )
    ctc = inputs.ctc
    model = inputs.track_model
    _keys(ctc.closed_blocks, "closed_blocks", BlockRef)
    _keys(model.occupied_blocks, "occupied_blocks")
    _choices(ctc.switch_commands, SWITCH_POSITIONS, "switch_commands",
             BlockRef)
    _choices(ctc.route_requests, SWITCH_POSITIONS, "route_requests",
             BlockRef)
    _choices(model.switch_positions, SWITCH_POSITIONS, "switch_positions")
    _choices(model.signal_aspects, SIGNAL_ASPECTS, "signal_aspects")
    _keys(model.crossings_active, "crossings_active")
    for key, active in model.crossings_active.items():
        if not isinstance(active, bool):
            raise InvalidInputError(
                f"crossings_active[{key.label}] must be true or false"
            )
    _keys(ctc.suggestions, "suggestions", BlockRef)
    for key, suggestion in ctc.suggestions.items():
        if not isinstance(suggestion, Suggestion):
            raise InvalidInputError(
                f"suggestions[{key.label}] must be a Suggestion"
            )
        for name in ("speed_mps", "authority_blocks"):
            value = getattr(suggestion, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise InvalidInputError(
                    f"suggestions[{key.label}].{name} must be a whole "
                    f"number, got {value!r}"
                )
            if value < 0:
                raise InvalidInputError(
                    f"suggestions[{key.label}].{name} must not be "
                    f"negative, got {value}"
                )


def _keys(
    keys: Iterable[Any], name: str, kind: type = BlockKey
) -> None:
    # The CTC Office names blocks by BlockRef; the Track Model by
    # BlockKey.
    for key in keys:
        if not isinstance(key, kind):
            raise InvalidInputError(
                f"{name} must be keyed by {kind.__name__}"
            )


def _choices(
    values: Mapping[Any, Any],
    allowed: tuple[str, ...],
    name: str,
    kind: type = BlockKey,
) -> None:
    _keys(values, name, kind)
    for key, value in values.items():
        if value not in allowed:
            raise InvalidInputError(
                f"{name}[{key.label}] must be one of {', '.join(allowed)}, "
                f"got {value!r}"
            )
