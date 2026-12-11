"""What the harness window costs the GUI thread, per refresh and per
input.

The harness runs the tick clock on the same thread as its window (a Qt
timer), so what the window does on that thread delays every tick. This
loads the real window (``common/harness/ui/Main.qml``) and the real
``HarnessConsole`` over a stand-in harness that has the modules' state,
a
clock and some events, offscreen with software rendering, and times what
a refresh and synthetic mouse input cost. Absolute times differ from the
laptop's: use it to compare two versions of the window, or two actions.

    python bench/tools/uicost_harness.py [ROOT] [--repeat N] [--hidden]
        [--events N]

ROOT is a checkout of the repository (default: this one); give it a copy
of an older revision to compare. ``--events`` is how many events arrive
per refresh (the real rate in a stress run is not measured; the default
is a quiet run, and 40 is a noisy one).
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
    """Measure the harness UI update cost."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("root", nargs="?", type=Path,
                        default=Path(__file__).resolve().parents[2])
    parser.add_argument("--repeat", type=int, default=40)
    parser.add_argument("--events", type=int, default=2)
    parser.add_argument("--hidden", action="store_true",
                        help="never show the window: bindings and layout "
                        "run, nothing is drawn")
    args = parser.parse_args()
    root = args.root.resolve()
    sys.path.insert(0, str(root))

    from PySide6.QtCore import QCoreApplication, QObject, QPoint, Signal
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtTest import QTest

    app = QGuiApplication(sys.argv)
    QQuickStyle.setStyle("Basic")

    from common.harness.console import MODULE_LABELS, HarnessConsole
    from common.harness.window import HarnessWindow

    class Clock:
        """Provide the clock interface used by the benchmark UI."""
        tick_count = 0
        speed = 10
        is_paused = False

        def format_time_of_day(self) -> str:
            """Return the displayed simulation time."""
            seconds = self.tick_count // 10
            return f"{seconds // 3600:02d}:{seconds // 60 % 60:02d}" \
                   f":{seconds % 60:02d}"

    class FakeHarness(QObject):
        """Supply the harness state used by the benchmark UI."""
        eventLogged = Signal(str, str, str)  # noqa: N815
        tickCompleted = Signal(int, float)  # noqa: N815
        clock = Clock()
        actual_speed = 9.9
        lag_s = 0.0
        hold_reason = None
        track_controllers_text = "SW = HW"
        ready_modules = tuple(MODULE_LABELS)
        startup_timed_out_modules = ()
        dropped_ticks = 0
        log_path = "events.csv"
        names = list(MODULE_LABELS)
        outputs = {n: {f"block_{i}": {"occupied": bool(i % 3), "speed": i}
                       for i in range(400)} for n in names}

        @property
        def module_statuses(self) -> list[dict]:
            """Return the module status rows displayed by the benchmark.
            """
            return [{"name": n, "pid": 1000 + i, "exit": "",
                     "state": "READY"} for i, n in enumerate(self.names)]

        def show_window(self, module: str) -> bool:
            """Open a module window through the benchmark interface."""
            return True

    harness = FakeHarness()
    console = HarnessConsole(harness)
    window = HarnessWindow(app, console)
    if not args.hidden:
        window.root.show()

    def settle() -> None:
        for _ in range(10):
            QCoreApplication.processEvents()

    settle()
    console.select_module(harness.names[0])

    counter = [0]

    def refresh(output: bool = False) -> None:
        counter[0] += 1
        harness.clock.tick_count += 10
        for i in range(args.events):
            harness.eventLogged.emit("track-controller-hw", "REPLY_SLOW",
                                     f"tick {counter[0]} detail {i}")
        if output:
            harness.outputs[harness.names[0]]["n"] = counter[0]
            console._next_output_s = 0.0
        console.refresh()
        QCoreApplication.processEvents()

    width, height = int(window.root.width()), int(window.root.height())
    points = [QPoint(x, y)
              for y in range(20, height - 20, max(1, height // 12))
              for x in range(20, width - 20, max(1, width // 16))]

    def hovered_items() -> int:
        """Items under the pointer that report themselves hovered."""
        def walk(item) -> int:
            n = 1 if item.property("hovered") is True else 0
            return n + sum(walk(c) for c in item.childItems())
        return walk(window.root.contentItem())

    def hover_sweep() -> None:
        for point in points:
            QTest.mouseMove(window.root, point)
            QCoreApplication.processEvents()

    def select_other() -> None:
        console.select_module(harness.names[1])
        console.refresh()
        settle()
        console.select_module(harness.names[0])
        console.refresh()
        settle()

    for _ in range(3100):  # fill the event list to its cap
        harness.eventLogged.emit("x", "REPLY_SLOW", "fill")
    console.refresh()
    settle()

    seen = 0
    for point in points:
        QTest.mouseMove(window.root, point)
        QCoreApplication.processEvents()
        seen += hovered_items() > 0
    print(f"  (hover reached a widget at {seen} of {len(points)} points)")

    cases = [
        ("refresh (clock, events)", refresh, 1),
        ("refresh + output text replaced",
         lambda: refresh(output=True), 1),
        ("select another module (there and back)", select_other, 2),
        (f"hover sweep ({len(points)} moves)", hover_sweep, len(points)),
    ]
    print(f"{root}\nwindow {width}x{height}, {args.events} events per "
          f"refresh, {args.repeat} repeats, ms per action "
          "(median / max); per move for the sweep")
    for label, action, per in cases:
        action()
        samples = []
        for _ in range(args.repeat):
            start = time.perf_counter()
            action()
            samples.append((time.perf_counter() - start) * 1000 / per)
        print(f"  {label:42s} {statistics.median(samples):8.3f} / "
              f"{max(samples):8.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
