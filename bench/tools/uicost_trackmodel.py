"""What the Track Model window costs the GUI thread, per interaction.

Offscreen Qt, software rendering, no Pi and no harness: one process,
synthetic input, the same steps each time. It measures the work the GUI
thread does (bindings, layout, hover handling), the thread that also
answers the harness's STEP. Absolute times differ from the laptop's; use
it to compare two versions of the window, or two interactions.

    python bench/tools/uicost_trackmodel.py [MODULE_DIR] [--repeat N]

MODULE_DIR is a Track_layout folder (default: the repository's). Give it
a copy of an older revision to compare.
"""

from __future__ import annotations

import argparse
import os
import statistics
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")


def main() -> int:
    """Measure Track Model UI updates in the selected display mode."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("module_dir", nargs="?", type=Path,
                        default=Path(__file__).resolve().parents[2]
                        / "Track_layout")
    parser.add_argument("--repeat", type=int, default=30)
    parser.add_argument("--hidden", action="store_true",
                        help="never show the window: bindings, delegates "
                        "and layout run, nothing is drawn (the part that "
                        "stays on the GUI thread with a GPU)")
    args = parser.parse_args()
    root = args.module_dir.resolve()
    sys.path[:0] = [str(root), str(root.parent)]

    from PySide6.QtCore import QCoreApplication, QPoint, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtTest import QTest

    from tests.helpers import DT_S, make_inputs, make_model, report
    from track_model.state import TrackModelState
    from ui.theme import build_theme

    # Keep the Qt application alive while its windows are open.
    _ = QGuiApplication(sys.argv)
    QQuickStyle.setStyle("Basic")
    model = make_model()
    state = TrackModelState(model)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("theme", build_theme())
    engine.rootContext().setContextProperty("trackModel", state)
    engine.load(QUrl.fromLocalFile(str(root / "ui" / "Main.qml")))
    window = engine.rootObjects()[0]
    if not args.hidden:
        window.show()

    def settle() -> None:
        for _ in range(10):
            QCoreApplication.processEvents()

    settle()

    def find_view(item: QQuickItem) -> QQuickItem | None:
        if item.property("view") is not None:
            return item
        for child in item.childItems():
            found = find_view(child)
            if found is not None:
                return found
        return None

    main_view = find_view(window.contentItem())
    assert main_view is not None, "no item with a `view` property"
    other_line = next(x for x in state.lines if x != state.line)
    first_line = state.line
    width, height = int(window.width()), int(window.height())

    def refresh() -> None:
        state.refresh()
        QCoreApplication.processEvents()

    blocks = ("GREEN K-63", "GREEN K-64")
    flips = [0]

    def refresh_train_moving() -> None:
        # The train hops to the other block each time: an occupied cell
        # in the table changes on every refresh.
        flips[0] += 1
        model.step(DT_S, make_inputs({"T1": report(
            blocks[flips[0] % 2], 1.0)}))
        state.refresh()
        QCoreApplication.processEvents()

    def tab_switch() -> None:
        main_view.setProperty("view", 1)
        settle()
        main_view.setProperty("view", 0)
        settle()

    def line_switch() -> None:
        state.setLine(other_line)
        settle()
        state.setLine(first_line)
        settle()

    points = [QPoint(x, y)
              for y in range(20, height - 20, max(1, height // 12))
              for x in range(20, width - 20, max(1, width // 16))]

    def hover_sweep() -> None:
        for point in points:
            QTest.mouseMove(window, point)
            QCoreApplication.processEvents()

    cases = [
        ("refresh, rows unchanged", refresh, 1),
        ("refresh, a row changed", refresh_train_moving, 1),
        ("tab switch (there and back)", tab_switch, 2),
        ("line switch (there and back)", line_switch, 2),
        (f"hover sweep ({len(points)} moves)", hover_sweep, len(points)),
    ]
    print(f"{root}\nwindow {width}x{height}, {args.repeat} repeats, "
          "ms per action (median / max); per move for the sweep")
    for label, action, per in cases:
        action()  # warm up
        samples = []
        for _ in range(args.repeat):
            start = time.perf_counter()
            action()
            samples.append((time.perf_counter() - start) * 1000 / per)
        print(f"  {label:34s} {statistics.median(samples):8.3f} / "
              f"{max(samples):8.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
