"""The hardware Track Controller loads only the waysides it is told it
drives.
"""

import pytest

from common.hw_link.host import _starters


def test_without_a_list_every_wayside_is_loaded():
    """Check without a list every wayside is loaded."""
    assert _starters(None) == [
        ("Green", 1), ("Green", 2), ("Green", 3),
        ("Red", 1), ("Red", 2), ("Red", 3),
    ]


def test_only_the_named_waysides_are_loaded_in_report_order():
    """Check only the named waysides are loaded in report order."""
    assert _starters("Red-3,Green-2") == [("Green", 2), ("Red", 3)]


def test_an_empty_list_loads_none():
    """Check an empty list loads none."""
    assert _starters("") == []


@pytest.mark.parametrize("text", ["Blue-1", "Red-4", "Red", "Red-1,Nope"])
def test_a_name_that_is_not_a_wayside_is_refused(text):
    """Check a name that is not a wayside is refused."""
    with pytest.raises(ValueError):
        _starters(text)
