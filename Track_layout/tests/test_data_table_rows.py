"""Runs ``qml_data_table_rows.py``, the DataTable row-keeping checks.

They need a ``QGuiApplication``, and the rest of the suite has already
started a ``QCoreApplication`` in this process, so they run in their own.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

CHECKS = Path(__file__).with_name("qml_data_table_rows.py")


def test_the_data_table_keeps_its_rows() -> None:
    """Check the DataTable's checks pass in a process of their own."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         str(CHECKS)],
        capture_output=True, text=True, timeout=120,
        cwd=CHECKS.parents[1],
    )
    assert result.returncode == 0, result.stdout + result.stderr
