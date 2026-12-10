"""The hardware Track Controller's window is titled to tell it from the
software one: both Track Controllers run on both lines."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

MAIN_QML = Path(__file__).resolve().parents[1] / "ui" / "Main.qml"


class WindowTitleTest(unittest.TestCase):
    """Exercise window title."""
    def test_title_says_hw_track_controller(self) -> None:
        """Check title says hardware track controller."""
        text = MAIN_QML.read_text(encoding="utf-8")
        titles = re.findall(r"^\s*title:\s*(.+)$", text, re.MULTILINE)
        self.assertEqual(titles[:1], ['qsTr("HW Track Controller")'])


if __name__ == "__main__":
    unittest.main()
