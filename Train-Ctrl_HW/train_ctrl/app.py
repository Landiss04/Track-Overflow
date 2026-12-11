"""Open the console and the bench.

main.py decides which windows; this builds the Qt application, the
backend QML reads as `controller`, and the windows themselves. The
bench on its own (run_bench) opens the HW or the SW console as trains
are spawned on it. Given a central harness's fleet, the harness spawns
and steps the trains and the console shows them. The self-check runs
one console and the bench on one backend (run).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QUrl, qInstallMessageHandler
from PySide6.QtGui import QFont, QGuiApplication, QWindow
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent, QQmlContext
# Imported for its side effect: it registers QQuickWindow, so the
# windows QML creates expose grabWindow() to the self-check.
from PySide6.QtQuick import QQuickWindow  # noqa: F401
import shiboken6

from ui.app_icon import install_app_icon, module_icon
from ui.aspect_lock import install_window_scaling

from .fleet import TrainControllerFleet
from .backend import ConsoleBackend
from .bench import BenchBackend
from .console_theme import build_console_theme, check_shared_library

# train_ctrl/app.py -> Train-Ctrl_HW/ui_parts
_UI_DIR = Path(__file__).resolve().parents[1] / "ui_parts"
_CONSOLE_QML = _UI_DIR / "ConsoleWindow.qml"
_TEST_QML = _UI_DIR / "TestWindow.qml"


def _start_app(
    variant: str | None = None,
) -> tuple[QGuiApplication, dict[str, Any]]:
    # The application and the console theme, set up the same way for
    # every set of windows.
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    app.setApplicationName(
        f"{variant} Train Controller" if variant else "Train Controller"
    )
    install_app_icon(
        app, f"train-controller-{variant.lower()}" if variant else None
    )
    theme = build_console_theme()
    base_font = QFont()
    base_font.setFamily(theme["ui_family"])
    base_font.setPixelSize(theme["size_body"])
    app.setFont(base_font)
    return app, theme


def run_bench(auto_gain: bool = False) -> int:
    """Open the bench alone; spawning a train opens its console.

    As under the harness, one train at a time is HW: a train spawned
    while no HW train is running opens the HW Train Controller, on
    either line, and every other train the SW one, each on its own
    backend (REQUIREMENTS.md M13, OPEN_ISSUES.md #45). Closing a
    console hides it; the next spawn on it shows it again. With
    ``auto_gain`` every train spawned starts in Automatic with the
    default gains.
    """
    app, theme = _start_app()
    if not check_shared_library():
        return 1
    engine = QQmlApplicationEngine()
    root = engine.rootContext()
    root.setContextProperty("theme", theme)
    # Per backend: its context, its window's object name and the
    # window's scaling, kept so none is collected while the window is
    # open. The window is looked up by name each time: the handle
    # create() returns goes stale once its component is collected, and
    # the next spawn on that console raised on it, so the bench never
    # listed that train.
    consoles: dict[int, tuple[QQmlContext, str, Any]] = {}

    def console_window(name: str) -> QWindow:
        """Find an open console window by its object name."""
        return next(w for w in app.topLevelWindows()
                    if w.objectName() == name)

    def open_console(backend: ConsoleBackend) -> None:
        """Show the console for one backend, creating it the first time.

        Each variant (HW, SW) has one console window, named
        ``console-HW`` or ``console-SW``, kept for the rest of the run.
        """
        if id(backend) not in consoles:
            context = QQmlContext(root, root)
            context.setContextProperty("controller", backend)
            component = QQmlComponent(
                engine, QUrl.fromLocalFile(str(_CONSOLE_QML)))
            window = component.create(context)
            if not isinstance(window, QWindow):
                print(component.errorString(), file=sys.stderr)
                return
            name = f"console-{backend.variant}"
            window.setObjectName(name)
            window.setIcon(
                module_icon(f"train-controller-{backend.variant.lower()}")
            )
            consoles[id(backend)] = (
                context, name, install_window_scaling(window))
        window = console_window(consoles[id(backend)][1])
        window.show()
        window.raise_()

    bench = BenchBackend(open_console, auto_gain=auto_gain)
    root.setContextProperty("controller", bench)
    engine.load(QUrl.fromLocalFile(str(_TEST_QML)))
    windows = engine.rootObjects()
    if len(windows) != 1 or not isinstance(windows[0], QWindow):
        print(f"Failed to load {_TEST_QML}", file=sys.stderr)
        return 1
    lock = install_window_scaling(windows[0])  # noqa: F841
    exit_code = app.exec()
    # The windows go first, then the engine, while the backends they
    # read as `controller` still exist: freed the other way round, every
    # binding reads a null controller on its way out.
    for _context, name, _lock in consoles.values():
        shiboken6.delete(console_window(name))
    shiboken6.delete(engine)
    consoles.clear()
    return exit_code


def run(console: bool, bench: bool, check: bool = False,
        shots: Path | None = None,
        fleet: TrainControllerFleet | None = None,
        variant: str = "HW", auto_gain: bool = False) -> int:
    """Open the requested windows and run until they close.

    ``fleet`` is a central harness's TrainControllerFleet; without
    one the console owns its own. ``variant`` is "SW" or "HW": the
    console is titled for it and lists every train in its fleet.
    With ``check`` it runs offscreen instead, drives a session through
    both windows, and returns non-zero on any problem. With
    ``auto_gain`` every train the console spawns starts in Automatic
    with the default gains.
    """
    if check:
        # Must be set before QGuiApplication is constructed.
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        # The offscreen plugin has no font directory of its own on
        # Windows; without one text is measured with no font and the
        # cut-off scan fails on every label.
        if sys.platform == "win32":
            os.environ.setdefault("QT_QPA_FONTDIR", str(
                Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"))

    warnings: list[str] = []
    if check:
        qInstallMessageHandler(
            lambda kind, context, message: warnings.append(message))

    app, theme = _start_app(variant)

    # Keep a Python reference so it is not garbage collected while
    # QML holds only a C++ pointer to it.
    backend = ConsoleBackend(
        fleet=fleet, variant=variant, auto_gain=auto_gain)

    if not check_shared_library():
        return 1
    # check.py is a development self-check and does not ship with the
    # integration, so the console imports it only when asked to run it.
    contract_ok = True
    if check:
        from check import check_snapshot_contract, run_check
        contract_ok = check_snapshot_contract(backend, _UI_DIR)

    engine = QQmlApplicationEngine()
    # Keep our own copy of QML errors so a failed load explains
    # itself on stderr even when a debugger swallows Qt's log.
    qml_errors: list[str] = []
    engine.warnings.connect(
        lambda issues: qml_errors.extend(i.toString() for i in issues))
    context = engine.rootContext()
    if context is None:
        print("Failed to obtain the QML root context.", file=sys.stderr)
        return 1
    context.setContextProperty("theme", theme)
    context.setContextProperty("controller", backend)

    wanted = [qml for qml, on in ((_CONSOLE_QML, console),
                                  (_TEST_QML, bench)) if on]
    for qml in wanted:
        engine.load(QUrl.fromLocalFile(str(qml)))
    if len(engine.rootObjects()) != len(wanted):
        print("Failed to load "
              + ", ".join(str(q) for q in wanted), file=sys.stderr)
        for issue in qml_errors:
            print(f"  {issue}", file=sys.stderr)
        return 1

    roots: list[QWindow] = []
    for w in engine.rootObjects():
        if not isinstance(w, QWindow):
            print(f"QML root {w!r} is not a Window.", file=sys.stderr)
            return 1
        roots.append(w)

    # Each window scales on its own; the locks stay alive with them.
    locks = [install_window_scaling(w) for w in roots]  # noqa: F841
    windows = {qml.stem: w for qml, w in zip(wanted, roots)}

    if check:
        code = run_check(
            app, windows["ConsoleWindow"], windows["TestWindow"],
            backend, warnings, shots,
        )
        code = code or (0 if contract_ok else 1)
        qInstallMessageHandler(None)
        del engine
        return code

    exit_code = app.exec()
    # Tear down QML before the objects it binds to, so bindings do not
    # re-evaluate against deleted objects during shutdown.
    del engine
    return exit_code
