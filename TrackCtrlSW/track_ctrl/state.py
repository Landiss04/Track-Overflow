"""The QObject bridge between the wayside runtime and the QML views.

QML owns every visual; this class owns every value. The views read
plain dicts and lists through ``Property`` and change state only
through ``Slot`` calls, so the whole module can be driven from Python
in a test without a window.

The run / commit rule lives here because it is a workflow rule rather
than a safety rule: RUN compiles the editor buffer and scans it against
a copy of the live inputs, and COMMIT is refused until the buffer that
was run is the buffer on screen. The programmer therefore cannot put
anything on the track that they have not just watched execute.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot

from track_ctrl.controller import TrackController
from track_ctrl.plc import (
    SEVERITY_ERROR,
    compile_program,
    has_errors,
    source_checksum,
)
from track_ctrl.display import mps_to_mph
from track_ctrl.models import BlockListModel, list_property
from track_ctrl.interface import (
    TrackControllerInputs,
    TrackControllerOutputs,
)
from track_ctrl.layout import (
    NEUTRAL_LINE_COLOR,
    LineLayout,
    LayoutError,
    default_layout_dir,
    load_layout_file,
)
from track_ctrl.module import SwTrackController, clock_text
from track_ctrl.stimulus import output_rows, suggestion_rows

#: How often the views are refreshed while the clock runs, in ms.
UI_REFRESH_MS = 200

#: What the header shows before a track is loaded.
_NO_CONTROLLER: dict[str, Any] = {
    "id": "", "line": "", "file": "", "iteration": 0, "maintenance": False,
    "mode": "No track loaded", "block_count": 0, "span": "", "circuits": 0,
    "carrying": 0, "suggested_blocks": 0, "committed_at": "",
    "override_count": 0,
}

#: Buffer name before a track, or a program, gives it one.
UNTITLED = "untitled.plc"

#: Explorer entry number for the attached vital code.
VITAL_ENTRY = -1

#: Lines kept in the terminal scrollback.
TERMINAL_DEPTH = 200


class TrackControllerState(QObject):
    """Everything the Program and View tabs display."""

    clockChanged = Signal()  # noqa: N815
    selectionChanged = Signal()  # noqa: N815
    bufferChanged = Signal()  # noqa: N815
    terminalChanged = Signal()  # noqa: N815
    controllerChanged = Signal()  # noqa: N815
    maintenanceChanged = Signal()  # noqa: N815
    tabChanged = Signal()  # noqa: N815
    externalChanged = Signal()  # noqa: N815

    def __init__(
        self,
        parent: QObject | None = None,
        lines: Sequence[LineLayout] | None = None,
    ) -> None:
        """Build the module's UI state.

        The module has no clock and no world of its own. Whatever drives
        it, the central harness or the test UI, calls :meth:`step` once
        per tick of the shared clock (D017), with the tick's inputs.
        It starts with no track and no program: the programmer loads a
        track, then writes or loads a program for every wayside. Until
        then it is not ready and the editor is empty.

        Args:
            parent: Optional Qt parent.
            lines: Lines to load at once, in place of the programmer's
                Load track; none when None. The central harness runs
                this variant on the Green Line (R77,
                ``track_ctrl.module_process``).
        """
        super().__init__(parent)
        self._system = SwTrackController()
        for line in lines or ():
            self._system.load_track(line)

        #: Only for the header badges: whether the sender's clock is
        #: held
        #: and how fast it runs. The clock is not this module's.
        self._clock_paused = True
        self._clock_speed = 1
        #: Whether a test UI or harness is connected to drive the
        #: module.
        self._driven = False

        #: Empty until a track is loaded.
        self._line_name = ""
        self._controller_id = ""
        if self._system.lines:
            first = self._system.lines[0]
            self._line_name = first.name
            self._controller_id = first.controllers[0].controller_id

        self._buffer: str = ""
        self._buffer_file = ""
        self._terminal: list[str] = []
        self._diagnostics: list[dict[str, Any]] = []
        self._sandbox: dict[str, Any] = {}
        #: The buffer text of the last successful RUN. COMMIT is only
        #: offered while this still matches what is on screen.
        self._verified_source: str | None = None
        #: Which explorer entry is open: 0 is the live buffer, any
        #: other number is that committed iteration, shown read-only.
        self._open_iteration = 0
        #: Set by a tick, cleared when the views are told; see _flush.
        self._dirty = False
        #: 0 is the Program tab, 1 is the View tab. Held here rather
        #: than
        #: in QML so a remote stimulus can drive it like a click does.
        self._active_tab = 0

        self._block_model = BlockListModel(self)
        # Kept in step with the selected controller on every change, so
        # the tile grids update the rows that changed and nothing else.
        self.controllerChanged.connect(self._sync_blocks)
        self.selectionChanged.connect(self._sync_blocks)
        self._sync_blocks()

        self._load_buffer_from_controller()

        # The clock ticks every 0.1 simulated seconds, 100 times a real
        # second at 10x. Telling QML on every tick would rebuild every
        # list that often, so ticks only mark the state dirty and the
        # views are refreshed at a steady, readable rate.
        self._refresh = QTimer(self)
        self._refresh.setInterval(UI_REFRESH_MS)
        self._refresh.timeout.connect(self._flush)
        self._refresh.start()

    # --- helpers -----------------------------------------------------

    @property
    def _controller(self) -> TrackController | None:
        """The selected controller, or None before a track is loaded."""
        return self._system.controllers.get(self._controller_id)

    def _log(self, line: str) -> None:
        self._terminal.append(line)
        del self._terminal[:-TERMINAL_DEPTH]

    def _stamp(self) -> str:
        # Simulated time, so the terminal agrees with the header clock.
        # Before the first tick there is none, so wall time stands in.
        time_s = self._system.time_s
        if time_s is None:
            return datetime.now().strftime("%H:%M:%S")
        return clock_text(time_s)

    def _load_buffer_from_controller(self) -> None:
        """Open the committed program of the selected controller.

        A wayside with no program opens an empty buffer: nothing is
        written for the programmer.
        """
        controller = self._controller
        self._verified_source = None
        self._open_iteration = 0
        self._sandbox = {}
        self._diagnostics = []
        self._terminal = []
        if controller is None:
            self._buffer = ""
            self._buffer_file = UNTITLED
            self._log(f"[{self._stamp()}] no track is loaded")
            return
        program = controller.program
        self._buffer = program.source if program is not None else ""
        self._buffer_file = controller.file_name
        self._log(
            f"[{self._stamp()}] opened {controller.file_name} from "
            f"{controller.config.controller_id} "
            + (f"(iteration #{controller.iteration})" if program is not None
               else "(no program yet)")
        )

    def step(
        self, dt: float, inputs: TrackControllerInputs
    ) -> TrackControllerOutputs:
        """Run one tick of the module, and mark the views for a refresh.

        This is the call the central harness makes. The views are
        refreshed at a steady rate rather than on every tick; see
        ``_flush``.
        """
        outputs = self._system.step(dt, inputs)
        self._dirty = True
        return outputs

    # --- startup ------------------------------------------------------

    @Property(bool, notify=controllerChanged)
    def ready(self) -> bool:
        """Whether startup is done: a line is loaded, every wayside
        programmed.

        Until it is, the whole module drives its fail-safe outputs and
        tells the CTC Office it is not ready.
        """
        return self._system.ready

    @Property(str, notify=controllerChanged)
    # pylint: disable-next=invalid-name
    def notReadyReason(self) -> str:  # noqa: N802
        """What startup still needs, for the header; empty when ready.
        """
        reasons = self._system.not_ready_reasons()
        if not reasons:
            return ""
        more = len(reasons) - 1
        return reasons[0] + (f" (and {more} more)" if more else "")

    def load_starter_programs(self) -> None:
        """Commit the generated starter program to every wayside
        without one, as a programmer loading each would. For tests,
        which
        have no programmer; the UI never calls it."""
        self._show_loaded(self._system.load_starter_programs())

    def _show_loaded(self, loaded: list[str]) -> None:
        if not loaded:
            return
        self._log(
            f"[{self._stamp()}] starter programs loaded on "
            f"{len(loaded)} wayside(s)"
        )
        if self._controller_id in loaded:
            self._load_buffer_from_controller()
            self.bufferChanged.emit()
        self.terminalChanged.emit()
        self.selectionChanged.emit()
        self.controllerChanged.emit()

    def load_programs(
        self, programs: Mapping[str, tuple[str, str, str | None]]
    ) -> None:
        """Commit a program to each of these waysides at launch.

        Args:
            programs: The source, file name and expected SHA-256 (or
                ``None``) by wayside ID.

        Raises:
            InvalidProgramError: If one is refused, its checksum
                included.
        """
        for wayside_id, (source, file_name, checksum) in programs.items():
            self._system.load_program(wayside_id, source, file_name, checksum)
        self._show_loaded(list(programs))

    def set_clock_status(self, paused: bool, speed: int) -> None:
        """Note the sender's clock state, for the header badges."""
        self._clock_paused = paused
        self._clock_speed = speed
        self.clockChanged.emit()

    def _flush(self) -> None:
        if not self._dirty:
            return
        self._dirty = False
        self.clockChanged.emit()
        self.controllerChanged.emit()

    # --- clock and selection -----------------------------------------

    @Property(str, notify=clockChanged)
    def clock(self) -> str:
        """Simulated time of day of the last tick, ``HH:MM:SS`` (D017).
        """
        time_s = self._system.time_s
        return "--:--:--" if time_s is None else clock_text(time_s)

    @Property(bool, notify=clockChanged)
    # pylint: disable-next=invalid-name
    def clockPaused(self) -> bool:  # noqa: N802
        """Whether the shared clock is held."""
        return self._clock_paused

    @Property(int, notify=clockChanged)
    # pylint: disable-next=invalid-name
    def clockSpeed(self) -> int:  # noqa: N802
        """The shared clock's speed: 1 or 10."""
        return self._clock_speed

    @list_property(selectionChanged)
    def lines(self) -> list[dict[str, Any]]:
        """Every line, with the totals the View tab's first column
        shows.
        """
        summary: list[dict[str, Any]] = []
        for line in self._system.lines:
            occupied = sum(
                1
                for controller in self._system.controllers_for(line.name)
                for flag in controller.occupancy.values()
                if flag
            )
            closed = sum(
                1
                for controller in self._system.controllers_for(line.name)
                for state in controller.closed.values()
                if state
            )
            summary.append(
                {
                    "name": line.name,
                    "color": line.color,
                    "controllers": len(line.controllers),
                    "blocks": len(line.blocks),
                    "occupied": occupied,
                    "closed": closed,
                    "trains": occupied,
                    "selected": line.name == self._line_name,
                }
            )
        return summary

    @list_property(selectionChanged)
    def controllers(self) -> list[dict[str, Any]]:
        """The controllers on the selected line."""
        rows: list[dict[str, Any]] = []
        for controller in self._system.controllers_for(self._line_name):
            blocks = controller.blocks
            occupied = sum(
                1
                for block in blocks
                if controller.occupancy.get(block.block_id, False)
            )
            rows.append(
                {
                    "id": controller.config.controller_id,
                    "span": controller.span,
                    "block_count": len(blocks),
                    "occupied": occupied,
                    "iteration": controller.iteration,
                    "maintenance": controller.maintenance,
                    "selected": (
                        controller.config.controller_id == self._controller_id
                    ),
                }
            )
        return rows

    @Property(str, notify=selectionChanged)
    # pylint: disable-next=invalid-name
    def selectedLine(self) -> str:  # noqa: N802
        """Name of the line currently selected."""
        return self._line_name

    @Property(str, notify=selectionChanged)
    # pylint: disable-next=invalid-name
    def selectedController(self) -> str:  # noqa: N802
        """Id of the controller currently selected."""
        return self._controller_id

    @Property(str, notify=selectionChanged)
    # pylint: disable-next=invalid-name
    def selectedLineColor(self) -> str:  # noqa: N802
        """Identity colour of the selected line."""
        if not self._line_name:
            return NEUTRAL_LINE_COLOR
        return self._system.line(self._line_name).color

    @Property(bool, notify=selectionChanged)
    # pylint: disable-next=invalid-name
    def hasTrack(self) -> bool:  # noqa: N802
        """Whether a track has been loaded."""
        return self._controller is not None

    @Property(bool, notify=controllerChanged)
    # pylint: disable-next=invalid-name
    def hasProgram(self) -> bool:  # noqa: N802
        """Whether the selected wayside has a committed program running.
        """
        controller = self._controller
        return controller is not None and controller.program is not None

    @Property(str, notify=controllerChanged)
    # pylint: disable-next=invalid-name
    def holdReason(self) -> str:  # noqa: N802
        """Why the selected wayside holds its fail-safe outputs, or "".
        """
        controller = self._controller
        return "" if controller is None else controller.holding

    @Property(QUrl, constant=True)
    # pylint: disable-next=invalid-name
    def layoutFolder(self) -> QUrl:  # noqa: N802
        """Where the track layout files live, to open the file dialog
        in.
        """
        return QUrl.fromLocalFile(str(default_layout_dir()))

    @Slot(str)
    # pylint: disable-next=invalid-name
    def selectLine(self, name: str) -> None:  # noqa: N802
        """Select a line and its first controller."""
        if name == self._line_name:
            return
        self._line_name = name
        self._controller_id = (
            self._system.line(name).controllers[0].controller_id
        )
        self._load_buffer_from_controller()
        self.selectionChanged.emit()
        self.bufferChanged.emit()
        self.terminalChanged.emit()
        self.controllerChanged.emit()
        self.maintenanceChanged.emit()

    @Slot(str)
    # pylint: disable-next=invalid-name
    def selectController(self, controller_id: str) -> None:  # noqa: N802
        """Select a controller and open its committed program."""
        if controller_id == self._controller_id:
            return
        if controller_id not in self._system.controllers:
            raise KeyError(f"unknown controller: {controller_id}")
        self._controller_id = controller_id
        self._load_buffer_from_controller()
        self.selectionChanged.emit()
        self.bufferChanged.emit()
        self.terminalChanged.emit()
        self.controllerChanged.emit()
        self.maintenanceChanged.emit()

    # --- the selected controller -------------------------------------

    @Property("QVariantMap", notify=controllerChanged)
    def controller(self) -> dict[str, Any]:
        """Header and summary values for the selected controller."""
        controller = self._controller
        if controller is None:
            return dict(_NO_CONTROLLER)
        carrying = sum(
            1 for circuit in controller.track_circuits.values()
            if circuit[0] > 0
        )
        return {
            "id": controller.config.controller_id,
            "line": controller.config.line_name,
            "file": controller.file_name,
            "iteration": controller.iteration,
            "maintenance": controller.maintenance,
            "mode": (
                "Maintenance (CTC)" if controller.maintenance else "Automatic"
            ),
            "block_count": len(controller.blocks),
            "span": controller.span,
            "circuits": len(controller.track_circuits),
            "carrying": carrying,
            "suggested_blocks": len(controller.suggestions),
            "committed_at": (
                controller.history[0].committed_at
                if controller.history
                else ""
            ),
            "override_count": len(controller.overrides),
        }

    def _block_rows(self) -> list[dict[str, Any]]:
        """One row per block the selected controller owns."""
        controller = self._controller
        rows: list[dict[str, Any]] = []
        if controller is None:
            return rows
        for block in controller.blocks:
            occupied = controller.occupancy.get(block.block_id, False)
            closed = controller.closed.get(block.block_id, False)
            feature = ""
            if block.block_id in controller.config.switches:
                feature = "SWITCH"
            if block.block_id in controller.config.crossings:
                feature = "XING"
            if block.block_id in controller.config.signals:
                feature = "SIGNAL"
            if block.station is not None:
                feature = "STATION"

            rows.append(
                {
                    "blockId": block.block_id,
                    "label": block.label,
                    "section": block.section,
                    "number": block.index,
                    "occupied": occupied,
                    "closed": closed,
                    "train": controller.trains.get(block.block_id, ""),
                    "feature": feature,
                    "speedLimit": round(mps_to_mph(block.speed_limit_mps)),
                    "station": block.station or "",
                }
            )
        return rows

    def _sync_blocks(self) -> None:
        self._block_model.update(self._block_rows())

    @Property(QObject, constant=True)
    # pylint: disable-next=invalid-name
    def blockModel(self) -> QObject:  # noqa: N802
        """The selected controller's blocks, updated in place."""
        return self._block_model

    @Property("QVariantMap", notify=controllerChanged)
    # pylint: disable-next=invalid-name
    def blockCounts(self) -> dict[str, Any]:  # noqa: N802
        """How many blocks the selected controller owns, and their
        state.
        """
        controller = self._controller
        if controller is None:
            return {"total": 0, "occupied": 0, "closed": 0}
        return {
            "total": len(controller.blocks),
            "occupied": sum(
                1 for flag in controller.occupancy.values() if flag
            ),
            "closed": sum(
                1 for flag in controller.closed.values() if flag
            ),
        }

    @list_property(controllerChanged)
    def outputs(self) -> list[dict[str, Any]]:
        """Commanded outputs, as the View tab and watch pane list them.
        """
        controller = self._controller
        return [] if controller is None else output_rows(controller)

    @list_property(controllerChanged)
    # pylint: disable-next=invalid-name
    def suggestionRows(self) -> list[dict[str, Any]]:  # noqa: N802
        """The CTC Office's suggestion for each block, as display rows.
        """
        controller = self._controller
        return [] if controller is None else suggestion_rows(controller)

    @list_property(controllerChanged)
    def overrides(self) -> list[dict[str, Any]]:
        """Vital restrictions currently applied to the program's output.
        """
        return [
            {
                "rule": override.rule,
                "signal": override.signal,
                "message": override.message,
            }
            for override in (
                () if self._controller is None
                else self._controller.overrides
            )
        ]

    # --- the editor --------------------------------------------------

    @Property(str, notify=bufferChanged)
    def buffer(self) -> str:
        """The editor buffer: what RUN compiles and COMMIT promotes."""
        return self._buffer

    @Property(str, notify=bufferChanged)
    # pylint: disable-next=invalid-name
    def bufferFile(self) -> str:  # noqa: N802
        """Name of the file open in the editor."""
        return self._buffer_file

    @Property(bool, notify=bufferChanged)
    # pylint: disable-next=invalid-name
    def bufferDirty(self) -> bool:  # noqa: N802
        """Whether the live buffer differs from the committed program.

        A history entry on screen is never "dirty": it is a record, not
        a draft.
        """
        if self._open_iteration != 0:
            return False
        controller = self._controller
        if controller is None or controller.program is None:
            return bool(self._buffer)
        return controller.program.source != self._buffer

    @Property(bool, notify=bufferChanged)
    # pylint: disable-next=invalid-name
    def canCommit(self) -> bool:  # noqa: N802
        """Whether COMMIT is allowed right now.

        Only after a clean RUN of exactly this text: committing
        something that has not been executed in the sandbox is the one
        thing the workflow exists to prevent.
        """
        return (
            self._verified_source is not None
            and self._verified_source == self._buffer
        )

    @list_property(bufferChanged)
    def files(self) -> list[dict[str, Any]]:
        """Explorer entries: the live file plus the committed history.
        """
        controller = self._controller
        if controller is None:
            return [{
                "name": self._buffer_file, "detail": "NO TRACK",
                "iteration": 0, "current": True, "readonly": False,
            }]
        entries: list[dict[str, Any]] = [
            {
                "name": controller.file_name,
                "detail": (
                    "NOT COMMITTED" if controller.program is None
                    else "COMMITTED" if self._open_iteration != 0
                    else "EDITED" if self.bufferDirty else "COMMITTED"
                ),
                "iteration": 0,
                "current": self._open_iteration == 0,
                "readonly": False,
            }
        ]
        for entry in controller.history:
            entries.append(
                {
                    "name": entry.file_name,
                    "detail": f"#{entry.number} · {entry.committed_at}",
                    "iteration": entry.number,
                    "current": entry.number == self._open_iteration,
                    "readonly": True,
                }
            )
        # The vital code attached to every program on this wayside:
        # shown so the programmer can read it, never edited.
        entries.append(
            {
                "name": "vital.plc",
                "detail": "ATTACHED TO EVERY PROGRAM",
                "iteration": VITAL_ENTRY,
                "current": self._open_iteration == VITAL_ENTRY,
                "readonly": True,
            }
        )
        return entries

    @Property(bool, notify=bufferChanged)
    # pylint: disable-next=invalid-name
    def bufferReadOnly(self) -> bool:  # noqa: N802
        """Whether the open buffer is a committed iteration.

        History is a record of what ran, so it is shown rather than
        edited. Editing resumes on returning to the live buffer.
        """
        return self._open_iteration != 0

    @list_property(bufferChanged)
    def diagnostics(self) -> list[dict[str, Any]]:
        """Compiler messages from the last RUN, for the parser pane."""
        return list(self._diagnostics)

    @Property("QVariantMap", notify=bufferChanged)
    def sandbox(self) -> dict[str, Any]:
        """Outputs the last RUN produced on the duplicate state."""
        return dict(self._sandbox)

    @list_property(terminalChanged)
    def terminal(self) -> list[str]:
        """Terminal scrollback for the docked output pane."""
        return list(self._terminal)

    @Slot(str)
    # pylint: disable-next=invalid-name
    def setBuffer(self, text: str) -> None:  # noqa: N802
        """Replace the editor buffer from the text area."""
        if text == self._buffer:
            return
        self._buffer = text
        # Any edit invalidates the previous run: what was verified is
        # no longer what is on screen.
        self.bufferChanged.emit()

    @Slot(int)
    # pylint: disable-next=invalid-name
    def openFile(self, iteration: int) -> None:  # noqa: N802
        """Open a history entry, or return to the live buffer."""
        controller = self._controller
        if controller is None:
            if iteration != 0:
                raise KeyError("no track is loaded")
            return
        if iteration == 0:
            self._load_buffer_from_controller()
        elif iteration == VITAL_ENTRY:
            self._buffer = controller.vital_source
            self._buffer_file = "vital.plc"
            self._verified_source = None
            self._open_iteration = VITAL_ENTRY
            self._log(
                f"[{self._stamp()}] opened the vital code attached to "
                f"every program on {controller.config.controller_id} "
                "(read-only)"
            )
        else:
            entry = next(
                (item for item in controller.history
                 if item.number == iteration),
                None,
            )
            if entry is None:
                raise KeyError(f"unknown iteration: {iteration}")
            self._buffer = entry.source
            self._buffer_file = entry.file_name
            self._verified_source = None
            self._open_iteration = entry.number
            self._log(
                f"[{self._stamp()}] opened iteration #{entry.number} "
                f"({entry.file_name}) read-only"
            )
        self.bufferChanged.emit()
        self.terminalChanged.emit()

    @Slot(QUrl)
    # pylint: disable-next=invalid-name
    def loadProgramFromUrl(self, url: QUrl) -> None:  # noqa: N802
        """Read a .plc file chosen in the file dialog into the buffer.
        """
        self.loadProgramFromPath(url.toLocalFile())

    @Slot(str)
    # pylint: disable-next=invalid-name
    def loadProgramFromPath(self, file_path: str) -> None:  # noqa: N802
        """Read a .plc file from disk into the buffer.

        File I/O stays on the Python side: QML owns visuals and this
        class owns state, so a read failure is reported into the same
        terminal as everything else rather than raising inside a view.
        """
        path = Path(file_path)
        try:
            with path.open(encoding="utf-8") as handle:
                source = handle.read()
        except OSError as error:
            self._log(f"[{self._stamp()}] could not read {path.name}: {error}")
            self.terminalChanged.emit()
            return
        self.loadProgramFile(path.name, source)

    @Slot(str, str)
    # pylint: disable-next=invalid-name
    def loadProgramFile(  # noqa: N802
        self, file_name: str, source: str,
    ) -> None:
        """Load an external .plc file into the buffer.

        A loaded file takes the same RUN then COMMIT path as anything
        typed by hand; nothing reaches the track on load alone.
        """
        self._buffer = source
        self._buffer_file = file_name
        self._verified_source = None
        self._open_iteration = 0
        self._sandbox = {}
        self._diagnostics = []
        self._log(
            f"[{self._stamp()}] loaded {file_name} into the buffer, checksum "
            f"{source_checksum(source)[:12]} — run it before committing"
        )
        self.bufferChanged.emit()
        self.terminalChanged.emit()

    @Slot()
    # pylint: disable-next=invalid-name
    def newFile(self) -> None:  # noqa: N802
        """Start a fresh, empty program."""
        controller = self._controller
        self._buffer = ""
        self._buffer_file = (
            UNTITLED if controller is None
            else f"{controller.config.controller_id.lower()}_new.plc"
        )
        self._verified_source = None
        self._open_iteration = 0
        self._sandbox = {}
        self._diagnostics = []
        self._log(f"[{self._stamp()}] new, empty buffer")
        self.bufferChanged.emit()
        self.terminalChanged.emit()

    # --- run and commit ----------------------------------------------

    @Slot()
    def run(self) -> None:
        """Compile the buffer and scan it against duplicate state.

        Nothing here touches the committed program or the live outputs.
        The controller's inputs are copied first, so the candidate
        program sees exactly the world the live one does without being
        able to change it.
        """
        controller = self._controller
        stamp = self._stamp()
        if controller is None:
            self._verified_source = None
            self._log(f"[{stamp}] load a track first: there is no wayside "
                      "to run this program against")
            self.terminalChanged.emit()
            return
        program = compile_program(self._buffer)
        # The compiler's own diagnostics, plus how the program fits this
        # controller: names it does not have, outputs it leaves
        # undriven.
        found = controller.diagnose(program)

        self._diagnostics = [
            {
                "severity": item.severity,
                "line": item.line,
                "message": item.message,
            }
            for item in found
        ]

        if has_errors(found):
            errors = sum(
                1
                for item in found
                if item.severity == SEVERITY_ERROR
            )
            self._verified_source = None
            self._sandbox = {}
            self._log(
                f"[{stamp}] compile failed — {errors} error(s); "
                "nothing was sent to the wayside"
            )
            for item in found:
                self._log(f"[{stamp}] {item.format()}")
            self.bufferChanged.emit()
            self.terminalChanged.emit()
            return

        trial = controller.trial(program)
        if trial.channel_fault:
            self._diagnostics.append({
                "severity": SEVERITY_ERROR, "line": 0,
                "message": trial.channel_fault,
            })

        # Warnings found while scanning are added to the compiler's, so
        # the parser pane and the commit gate see one list. The static
        # check already catches most of them; only new ones are added.
        # A line the compiler already flagged is not reported twice: the
        # scan's undefined-read warning is the same problem seen later.
        seen = {item.line for item in found if item.line > 0}
        for warning in trial.warnings:
            if warning.line not in seen:
                seen.add(warning.line)
                self._diagnostics.append(
                    {
                        "severity": warning.severity,
                        "line": warning.line,
                        "message": warning.message,
                    }
                )

        # Only a buffer that ran with no diagnostic at all is verified.
        # A warning on a vital program is not cosmetic: each one means
        # an output or input does something other than the code says.
        clean = not self._diagnostics
        self._verified_source = self._buffer if clean else None
        circuits = trial.track_circuits
        self._sandbox = {
            "circuits": len(circuits),
            "carrying": sum(1 for c in circuits.values() if c[0] > 0),
            "booleans": program.boolean_count,
            "lines": program.line_count,
            "overrides": len(trial.overrides),
        }

        self._log(
            f"[{stamp}] compiled {self._buffer_file} — "
            f"{program.line_count} lines, {program.boolean_count} booleans, "
            "0 errors"
        )
        self._log(f"[{stamp}] sandbox scan on duplicate state — live "
                  "outputs untouched")
        for line in trial.log:
            self._log(line)
        for entry in self._diagnostics:
            self._log(
                f"[{stamp}] {entry['severity'].upper():<7} line "
                f"{entry['line']:>3}  {entry['message']}"
            )
        if clean:
            self._log(
                f"[{stamp}] run complete — COMMIT will put this on "
                f"{controller.config.controller_id}, checksum "
                f"{source_checksum(self._buffer)[:12]}"
            )
        else:
            self._log(
                f"[{stamp}] run complete with {len(self._diagnostics)} "
                "warning(s) — COMMIT is blocked until they are resolved"
            )

        self.bufferChanged.emit()
        self.terminalChanged.emit()

    @Slot()
    def commit(self) -> None:
        """Promote the verified buffer to the live controller."""
        if not self.canCommit:
            if self._diagnostics and self._verified_source is None:
                reason = (
                    f"resolve the {len(self._diagnostics)} "
                    "warning(s) or error(s) first"
                )
            else:
                reason = "run this exact buffer first"
            self._log(f"[{self._stamp()}] commit refused — {reason}")
            self.terminalChanged.emit()
            return

        controller = self._controller
        stamp = self._stamp()
        if controller is None:
            self._log(f"[{stamp}] commit refused — no track is loaded")
            self.terminalChanged.emit()
            return
        # The checksum of the text that ran clean goes with the commit,
        # and the wayside recomputes it over what it installs: only the
        # program that was run can reach the track.
        assert self._verified_source is not None
        checksum = source_checksum(self._verified_source)
        try:
            entry = controller.commit(
                self._buffer, self._buffer_file, checksum)
        except ValueError as error:
            self._verified_source = None
            self._log(f"[{stamp}] commit refused — {error}")
            self.bufferChanged.emit()
            self.terminalChanged.emit()
            return
        self._system.rescan(controller.config.controller_id)

        self._log(
            f"[{stamp}] committed iteration #{entry.number} to "
            f"{controller.config.controller_id} — {entry.file_name} is "
            f"now executing; checksum {checksum[:12]} verified"
        )
        self._verified_source = None

        self.bufferChanged.emit()
        self.terminalChanged.emit()
        self.controllerChanged.emit()
        self.selectionChanged.emit()

    # --- maintenance mode (the CTC Office's) --------------------------

    @Property(bool, notify=maintenanceChanged)
    def maintenance(self) -> bool:
        """Whether the CTC Office has the system in maintenance mode.

        Shown, never set, from this UI: the CTC Office owns maintenance
        mode and this module obeys it.
        """
        controller = self._controller
        return False if controller is None else controller.maintenance

    @list_property(maintenanceChanged)
    def switches(self) -> list[dict[str, Any]]:
        """Switches the manual-switch dialog can set."""
        controller = self._controller
        rows: list[dict[str, Any]] = []
        if controller is None:
            return rows
        for switch_id in controller.config.switches:
            block = next(
                block
                for block in controller.blocks
                if block.block_id == switch_id
            )
            command = controller.ctc_switch_commands.get(switch_id)
            rows.append(
                {
                    "id": switch_id,
                    "block": block.label,
                    "reverse": controller.switch_commands.get(
                        switch_id, False
                    ),
                    "manual": switch_id in controller.manual_switches,
                    "ctc_command": (
                        "" if command is None
                        else "REVERSE" if command else "NORMAL"
                    ),
                    "normal_to": controller.config.switch_normal_end(
                        switch_id
                    ),
                    "reverse_to": controller.config.switch_reverse_end(
                        switch_id
                    ),
                }
            )
        return rows

    @Slot(str, bool)
    # pylint: disable-next=invalid-name
    def setSwitch(self, switch_id: str, reverse: bool) -> None:  # noqa: N802
        """Hand-set one switch. Only while the CTC has maintenance on.
        """
        controller = self._controller
        if controller is None:
            raise KeyError("no track is loaded")
        if not controller.maintenance:
            raise RuntimeError(
                "switches can only be set by hand while the CTC Office has "
                "the system in maintenance mode"
            )
        if switch_id not in controller.config.switches:
            raise KeyError(f"unknown switch: {switch_id}")

        controller.manual_switches[switch_id] = reverse
        self._system.rescan(controller.config.controller_id)
        note = ""
        if switch_id in controller.ctc_switch_commands:
            note = "; the CTC Office's command for it takes precedence"
        self._log(
            f"[{self._stamp()}] {switch_id} set to "
            f"{'REVERSE' if reverse else 'NORMAL'} by hand{note}"
        )
        self.maintenanceChanged.emit()
        self.controllerChanged.emit()
        self.terminalChanged.emit()

    @Slot(str)
    # pylint: disable-next=invalid-name
    def releaseSwitch(self, switch_id: str) -> None:  # noqa: N802
        """Give one switch back to the program."""
        controller = self._controller
        if controller is None:
            return
        if controller.manual_switches.pop(switch_id, None) is None:
            return
        self._system.rescan(controller.config.controller_id)
        self._log(
            f"[{self._stamp()}] {switch_id} released back to the program"
        )
        self.maintenanceChanged.emit()
        self.controllerChanged.emit()
        self.terminalChanged.emit()

    # --- tabs, test link and remote stimulus --------------------------

    @property
    def system(self) -> SwTrackController:
        """The wayside network, for the stimulus layer (not QML)."""
        return self._system

    @Property(int, notify=tabChanged)
    # pylint: disable-next=invalid-name
    def activeTab(self) -> int:  # noqa: N802
        """Which tab is showing: 0 Program, 1 View."""
        return self._active_tab

    @Slot(int)
    # pylint: disable-next=invalid-name
    def setActiveTab(self, index: int) -> None:  # noqa: N802
        """Show the Program (0) or View (1) tab."""
        if index not in (0, 1):
            raise ValueError(f"no such tab: {index}")
        if index == self._active_tab:
            return
        self._active_tab = index
        self.tabChanged.emit()

    @Property(bool, notify=externalChanged)
    # pylint: disable-next=invalid-name
    def externalControl(self) -> bool:  # noqa: N802
        """Whether a test UI or harness is connected and driving ticks.
        """
        return self._driven

    def set_external_control(self, active: bool) -> None:
        """Note that a test UI has connected or left."""
        if self._driven == active:
            return
        self._driven = active
        note = (
            "test UI connected: it supplies the clock and the world"
            if active else "test UI disconnected: the controller idles"
        )
        self._log(f"[{self._stamp()}] {note}")
        self.externalChanged.emit()
        self.terminalChanged.emit()

    def notify_external_change(self, log_line: str | None = None) -> None:
        """Tell the views that inputs changed from outside the UI."""
        if log_line is not None:
            self._log(f"[{self._stamp()}] {log_line}")
            self.terminalChanged.emit()
        self.controllerChanged.emit()
        self.selectionChanged.emit()
        self.maintenanceChanged.emit()

    # --- track configuration ------------------------------------------

    def inspect_track_config(self, file_path: str) -> dict[str, Any]:
        """Read a layout file and report what loading it would do.

        Nothing is changed. The dialog uses this to show the user which
        line the file is, how big it is and what it would replace
        before they commit to it.
        """
        try:
            parsed = load_layout_file(file_path)
        except LayoutError as error:
            return {"ok": False, "error": str(error)}
        existing = self._system.controllers_for(parsed.name)
        return {
            "ok": True,
            "error": "",
            "file": Path(file_path).name,
            "line": parsed.name,
            "blocks": len(parsed.blocks),
            "switches": len(parsed.switches),
            "crossings": len(parsed.crossings),
            # Fixed by the track: the user does not choose it.
            "controllers": parsed.default_controllers,
            "replaces": len(existing),
        }

    def load_track_config(self, file_path: str) -> str:
        """Load a track layout onto the waysides it is built with.

        The number of waysides is fixed by the track, not chosen here.

        Replaces the line of the same name if there is one, and with it
        every controller on that line and the programs they hold: the
        territories they governed no longer exist. Returns an empty
        string on success, otherwise a message saying why nothing was
        changed.
        """
        try:
            parsed = load_layout_file(file_path)
            line = parsed.divide()
        except LayoutError as error:
            self._log(
                f"[{self._stamp()}] track configuration refused: {error}")
            self.terminalChanged.emit()
            return str(error)

        replacing = self._system.controllers_for(line.name)
        removed = self._system.load_track(line)
        # The programmer is looking at what they just loaded.
        self._line_name = line.name
        self._controller_id = line.controllers[0].controller_id
        self._load_buffer_from_controller()

        self._log(
            f"[{self._stamp()}] loaded {Path(file_path).name}: {line.name}, "
            f"{len(line.blocks)} blocks, {line.switch_count} switches, "
            f"{line.crossing_count} crossings, divided among "
            f"{len(line.controllers)} controllers"
            + (
                f"; replaced {len(replacing)} controller(s) and their "
                "programs" if removed else ""
            )
        )
        self.selectionChanged.emit()
        self.bufferChanged.emit()
        self.terminalChanged.emit()
        self.controllerChanged.emit()
        self.maintenanceChanged.emit()
        return ""

    @Slot(QUrl, result="QVariantMap")
    # pylint: disable-next=invalid-name
    def inspectTrackConfig(self, url: QUrl) -> dict[str, Any]:  # noqa: N802
        """Preview a layout file chosen in the file dialog."""
        return self.inspect_track_config(url.toLocalFile())

    @Slot(QUrl, result=str)
    # pylint: disable-next=invalid-name
    def loadTrackConfig(self, url: QUrl) -> str:  # noqa: N802
        """Load a layout file chosen in the file dialog."""
        return self.load_track_config(url.toLocalFile())
