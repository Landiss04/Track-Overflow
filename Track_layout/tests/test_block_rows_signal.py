"""The block table is rebuilt only when its rows change.

The window refreshes ten times a second while steps arrive. Telling the
QML table about every refresh re-binds all of its rows on the GUI
thread, which also answers the harness's steps; most refreshes change
nothing in the table.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from tests.helpers import DT_S, make_inputs, make_model, report
from tests.qt_helpers import dispose, qt_app
from track_model.state import TrackModelState


@pytest.fixture
def state() -> Iterator[TrackModelState]:
    """A state over a fresh model, with no window."""
    qt_app()
    model = make_model()
    state = TrackModelState(model)
    yield state
    dispose(state)


def count_signals(state: TrackModelState) -> list[int]:
    """Count the block table's change signals; a one-item list."""
    count = [0]

    def bump() -> None:
        count[0] += 1

    state.blockRowsChanged.connect(bump)
    return count


def test_a_refresh_that_changes_no_row_stays_quiet(
    state: TrackModelState,
) -> None:
    """Check an unchanged snapshot does not signal the table."""
    count = count_signals(state)
    state.refresh()
    state.refresh()
    assert count[0] == 0


def test_a_changed_row_signals_the_table_once(
    state: TrackModelState,
) -> None:
    """Check a train entering a block changes the table and says so."""
    model = state._model
    before = state.blockRows
    count = count_signals(state)
    model.step(DT_S, make_inputs({"T1": report("GREEN K-63", 1.0)}))
    state.refresh()
    assert count[0] == 1
    assert state.blockRows != before
    state.refresh()
    assert count[0] == 1


def test_the_filter_and_the_line_signal_the_table(
    state: TrackModelState,
) -> None:
    """Check a new filter or line is a new table."""
    count = count_signals(state)
    state.setFilter("K-6")
    assert count[0] == 1
    assert all("K-6" in row["name"] or "K-6" in row["id"]
               for row in state.blockRows)
    state.setFilter("")
    other = next(line for line in state.lines if line != state.line)
    state.setLine(other)
    assert count[0] == 3
    assert state.blockRows
