"""The PLC programs ``--load-starters`` commits, the same on both variants.

Both Track Controllers run every wayside, and agree only while they run
the same program on it. So in place of a programmer loading each by hand
(R44), tests and demonstrations take both variants' programs from here:
the Track Controller SW's starters for the Green Line, the Track
Controller HW's for the Red.
"""

from __future__ import annotations

__all__ = ["starter_program"]

import sys
from pathlib import Path

# The repository, or a built executable's bundle, laid out the same.
_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
_FILES = {
    "Green": "TrackCtrlSW/programs/green/gtc0{}_starter.plc",
    "Red": "TrackCtrlHw/data/plc/red_wayside_{}_integration_test.plc",
}


def starter_program(line: str, number: int) -> tuple[str, str]:
    """Return the source and file name of one wayside's program.

    Args:
        line: ``Green`` or ``Red``.
        number: The wayside's place on its line, from 1.

    Raises:
        KeyError: If there is no such line.
        OSError: If the file cannot be read.
    """
    path = _ROOT / _FILES[line].format(number)
    return path.read_text(encoding="utf-8"), path.name
