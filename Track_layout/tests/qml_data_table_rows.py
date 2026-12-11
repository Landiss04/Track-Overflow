"""``ui/DataTable.qml`` keeps its row widgets when the row count drops.

Run by ``test_data_table_rows.py`` in a process of its own: the other
tests start a ``QCoreApplication``, and a GUI application cannot follow
it.

Switching the Track Model between lines changes the table from 150 rows
to 76 and back. Destroying and re-creating the dropped rows (a button
with 13 text cells each) took about half a second on the GUI thread, the
thread that also answers the harness's steps. Rows past the count are
hidden instead, and shown again when the count grows.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import (  # noqa: E402
    QCoreApplication,
    QUrl,
    qInstallMessageHandler,
)
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlComponent, QQmlEngine  # noqa: E402
from PySide6.QtQuick import QQuickItem  # noqa: E402
from PySide6.QtQuickControls2 import QQuickStyle  # noqa: E402

from ui.theme import build_theme  # noqa: E402

SHARED_UI = Path(__file__).resolve().parents[2] / "ui"

QML = f"""
import QtQuick
import "{QUrl.fromLocalFile(str(SHARED_UI)).toString()}"

DataTable {{
    width: 600
    columns: [{{ key: "a", label: "A", width: 100 }},
              {{ key: "b", label: "B", width: 100 }}]
}}
"""


@pytest.fixture
def table() -> Iterator[QQuickItem]:
    """A DataTable with two columns, no rows."""
    app = QGuiApplication.instance() or QGuiApplication([])
    QQuickStyle.setStyle("Basic")
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("theme", build_theme())
    component = QQmlComponent(engine)
    component.setData(QML.encode(), QUrl())
    item = component.create()
    assert item is not None, component.errors()
    yield item
    item.deleteLater()
    del engine, app


def set_rows(table: QQuickItem, count: int) -> None:
    """Give the table ``count`` rows and let QML catch up."""
    table.setProperty(
        "rows", [{"a": f"r{i}", "b": str(i)} for i in range(count)])
    for _ in range(10):
        QCoreApplication.processEvents()


def row_buttons(table: QQuickItem) -> list[QQuickItem]:
    """Every row widget the table currently holds, shown or hidden."""
    return [c for c in table.childItems() if c.property("hovered") is not None]


def test_rows_are_shown_for_the_count_and_no_more(
    table: QQuickItem,
) -> None:
    """Check the visible rows match the rows given."""
    set_rows(table, 5)
    assert sum(b.isVisible() for b in row_buttons(table)) == 5
    set_rows(table, 3)
    assert sum(b.isVisible() for b in row_buttons(table)) == 3
    set_rows(table, 0)
    assert sum(b.isVisible() for b in row_buttons(table)) == 0


def test_dropped_rows_are_kept_for_the_next_time(
    table: QQuickItem,
) -> None:
    """Check a shorter table does not destroy the rows it hides."""
    set_rows(table, 8)
    widgets = row_buttons(table)
    assert len(widgets) == 8
    set_rows(table, 3)
    assert row_buttons(table) == widgets
    set_rows(table, 8)
    assert row_buttons(table) == widgets
    assert all(b.isVisible() for b in row_buttons(table))


def test_a_longer_table_than_ever_shows_every_row(
    table: QQuickItem,
) -> None:
    """Check growth past the largest count so far shows all the rows."""
    set_rows(table, 4)
    set_rows(table, 6)
    shown = [b for b in row_buttons(table) if b.isVisible()]
    assert len(shown) == 6
    set_rows(table, 2)
    assert sum(b.isVisible() for b in row_buttons(table)) == 2


def test_rows_set_to_null_after_growing_hide_every_row(
    table: QQuickItem,
) -> None:
    """Check rows set to null, with row widgets kept, raise no error.

    Before the capacity change a null ``rows`` meant no delegates; now
    the kept ones still evaluate ``rows[index]``.
    """
    warnings: list[str] = []

    def collect(_mode, _context, message: str) -> None:
        warnings.append(message)

    set_rows(table, 4)
    previous = qInstallMessageHandler(collect)
    try:
        table.setProperty("rows", None)
        for _ in range(10):
            QCoreApplication.processEvents()
    finally:
        qInstallMessageHandler(previous)
    assert sum(b.isVisible() for b in row_buttons(table)) == 0
    assert not [w for w in warnings if "TypeError" in w], warnings
