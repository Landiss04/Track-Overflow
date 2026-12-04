"""TrackController adapter injected into the existing window state."""

from __future__ import annotations

import dataclasses
import time
from typing import Any
from .codec import unpack
from .relay import HardwareRelay


class RemoteTrackController:
    """Cached display snapshots; all mutable control state lives on the Pi."""

    def __init__(self, relay: HardwareRelay) -> None:
        from track_ctrl_hw.interface import TrackControllerSnapshot

        self.relay = relay
        self._snapshot = TrackControllerSnapshot(None, (), None, 0, False, ())
        # Each wayside's latest snapshot, for a VIEW sent a wayside at a time.
        self._parts: dict[int, Any] = {}
        self._part_count = 0
        relay.viewChanged.connect(self._view)

    def _view(self, view: dict[str, Any]) -> None:
        if "snapshot" not in view:
            return
        began = time.perf_counter()
        snapshot = unpack(view["snapshot"])
        # EXPERIMENT (hw_pi_test only): read by the relay's VIEW tally.
        self.relay.view_unpack_s = (
            getattr(self.relay, "view_unpack_s", 0.0)
            + time.perf_counter() - began
        )
        if "part" not in view:
            self._snapshot = snapshot
            self._parts = dict(enumerate(snapshot.waysides))
            self._part_count = len(self._parts)
            return
        index, count = view["part"]
        if count != self._part_count:
            # A territory was loaded: start over from this VIEW.
            self._parts = {}
            self._part_count = count
        self._parts[index] = snapshot.waysides[0]
        # The window sees the new snapshot once the last part is in. A part
        # lost on the link leaves that wayside one VIEW old, not missing.
        if index == count - 1 and len(self._parts) == count:
            self._snapshot = dataclasses.replace(
                snapshot,
                waysides=tuple(self._parts[i] for i in range(count)),
            )

    @property
    def wayside_ids(self) -> tuple[str, ...]:
        return tuple(w.territory.wayside_id for w in self._snapshot.waysides)

    @property
    def ticks(self) -> int:
        return self._snapshot.ticks

    @property
    def line(self) -> str | None:
        return self._snapshot.line

    def snapshot(self) -> Any:
        return self._snapshot

    def load_territory(self, territory: Any) -> Any:
        from track_ctrl_hw.errors import TerritoryError
        from track_ctrl_hw.wire import territory_to_wire

        try:
            return (
                self.relay.call_action(
                    "load_territory",
                    {"territory": territory_to_wire(territory)},
                )
                or ()
            )
        except (ValueError, ConnectionError) as error:
            raise TerritoryError(str(error)) from error

    def load_program(
        self, wayside_id: str, source: str, file_name: str
    ) -> Any:
        from track_ctrl_hw.errors import PlcError

        try:
            return unpack(
                self.relay.call_action(
                    "load_program",
                    {
                        "wayside_id": wayside_id,
                        "source": source,
                        "file_name": file_name,
                    },
                )
            )
        except (ValueError, ConnectionError) as error:
            raise PlcError(
                str(error), getattr(error, "diagnostics", ())
            ) from error

    def set_switch(
        self, wayside_id: str, switch_id: str, position: str | None
    ) -> None:
        """Set a switch by hand. Not replayed to a replaced Pi: it is state
        of the moment, like a lock."""
        from track_ctrl_hw.errors import InvalidInputError

        try:
            self.relay.call_action(
                "set_switch",
                {
                    "wayside_id": wayside_id,
                    "switch_id": switch_id,
                    "position": position,
                },
            )
        except (ValueError, ConnectionError) as error:
            raise InvalidInputError(str(error)) from error

    def reset(self) -> None:
        self.relay.call_action("reset", {})

    def step(self, dt: float, inputs: Any) -> Any:
        # The standalone test-link must never become a second driver.
        from track_ctrl_hw.errors import InvalidInputError

        raise InvalidInputError(
            "The central harness is the sole Pi clock driver."
        )
