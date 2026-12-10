"""Track Overflow: the one executable for the whole system.

Run with no arguments, it starts the central harness. The harness
starts every module by running this same program again with
``--module <name>`` (``conventions/files-and-paths``; G-RUN-2 in
``documents/system-integration-design.md``).

``stub`` stands in for any of the seven modules. The real modules are
wired in one phase at a time: Phase 1 adds the Train Model and the
Train Controller SW, Phase 2 the Track Model, Phase 3 the Track
Controller SW, and Phase 4 the CTC Office.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

EXIT_USAGE = 2


def _add_qt_dll_directory() -> None:
    """Let Qt's QML plugins find Qt's own DLLs on Windows.

    Qt loads QML plugins with LoadLibrary, and Python 3.8+ no longer
    searches PATH for the DLLs they depend on, so every module window
    fails with "Cannot load library ...plugin.dll: The specified module
    could not be found". Done once here, it covers the harness window
    and every module this program starts.
    """
    if sys.platform != "win32":
        return
    try:
        import PySide6
    except ImportError:
        return
    os.add_dll_directory(str(Path(PySide6.__file__).resolve().parent))


_add_qt_dll_directory()

# The repository root, or a built executable's bundle root, where the
# module folders sit as they do in the source.
_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def main(argv: Sequence[str] | None = None) -> int:
    """Start the harness, or one module with ``--module <name>``.

    Args:
        argv: The command line after the program name; defaults to
            ``sys.argv[1:]``.

    Returns:
        The exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    from utils.process_speed import keep_full_speed

    # The harness, every module and a frozen build's Pi agents start
    # here.
    keep_full_speed()
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--module")
    parser.add_argument("--pi-agent", action="store_true")
    known, rest = parser.parse_known_args(args)
    if known.pi_agent:
        from common.hw_link import agent

        # The agent owns --module too; preserve it after internal
        # routing.
        return agent.main(["--module", known.module, *rest])
    # Every window draws without waiting for the display's refresh. With
    # vsync, resizing a window blocks its thread, which also answers the
    # harness, for each frame, and a long resize slips the clock.
    os.environ.setdefault("QSG_NO_VSYNC", "1")
    if known.module is None:
        from utils.process_cores import pin_system

        # Children inherit this, and the Pi links then take the rest.
        pin_system()
        # Imported here, so a module process loads only its own code.
        from common.harness import app

        return app.main(rest)
    run_module = _MODULES.get(known.module)
    if run_module is None:
        print(
            f"track_overflow: no module {known.module!r} yet; "
            f"modules: {', '.join(sorted(_MODULES))}",
            file=sys.stderr,
        )
        return EXIT_USAGE
    return run_module(rest)


def _run_stub(args: list[str]) -> int:
    # Imported on use, which also lets a frozen build find it.
    from common.harness import stub_module

    return stub_module.main(args)


def _run_ctc_office(args: list[str]) -> int:
    # The CTC Office's packages, the module and its window, sit in its
    # own folder; its layouts are the Track Model's files.
    _import_from("CTC-Office")
    from ctc import module_process

    return module_process.main(args)


def _run_track_controller_sw(args: list[str]) -> int:
    # The Track Controller's package sits in its own folder, beside its
    # window's QML; its layouts are the Track Model's files.
    _import_from("TrackCtrlSW")
    from track_ctrl import module_process

    return module_process.main(args)


def _run_track_model(args: list[str]) -> int:
    # The Track Model's package sits in its own folder, beside its
    # layout files and its window's QML.
    _import_from("TrackModel")
    from track_model import module_process

    return module_process.main(args)


def _run_train_model(args: list[str]) -> int:
    # The Train Model's package sits in its own folder.
    _import_from("TrainModel")
    from train_model import module_process

    return module_process.main(args)


def _run_train_controller_sw(args: list[str]) -> int:
    # The Train Controller's package and its check.py sit in its own
    # folder; the hyphen keeps that folder from being a package.
    _import_from("Train-Ctrl_HW")
    from train_ctrl import module_process

    return module_process.main(["--as", "train-controller-sw", *args])


def _run_track_controller_hw(args: list[str]) -> int:
    from common.hw_link import host
    from utils.process_cores import pin_links

    pin_links()

    return host.main(["--as", "track-controller-hw", *args])


def _run_train_controller_hw(args: list[str]) -> int:
    from common.hw_link import host
    from utils.process_cores import pin_links

    pin_links()

    return host.main(["--as", "train-controller-hw", *args])


def _import_from(folder: str) -> None:
    # Put one module's folder first on the import path.
    sys.path.insert(0, str(_ROOT / folder))


# Every module this executable can run, by its --module name.
_MODULES: dict[str, Callable[[list[str]], int]] = {
    "stub": _run_stub,
    "ctc-office": _run_ctc_office,
    "track-controller-sw": _run_track_controller_sw,
    "track-controller-hw": _run_track_controller_hw,
    "track-model": _run_track_model,
    "train-model": _run_train_model,
    "train-controller-sw": _run_train_controller_sw,
    "train-controller-hw": _run_train_controller_hw,
}


if __name__ == "__main__":
    sys.exit(main())
