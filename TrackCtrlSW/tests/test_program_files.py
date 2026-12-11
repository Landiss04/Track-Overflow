"""The shared wayside programs (``programs/`` at the repository root).

Both Track Controllers commit the same file on each wayside, so they
must all load here, and the Green ones must still be the generated
starter under their header.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from track_ctrl.controller import default_program_source  # noqa: E402
from track_ctrl.layout import build_default_system  # noqa: E402
from track_ctrl.module import SwTrackController  # noqa: E402
from utils.starter_programs import program_path  # noqa: E402

#: The line that ends each file's shared header.
RULE = "// " + "-" * 70 + "\n"


def _both() -> SwTrackController:
    module = SwTrackController()
    for line in build_default_system():
        module.load_track(line)
    return module


def _places(module: SwTrackController) -> list[tuple[str, int, str]]:
    """(line, place on the line, wayside id) for every wayside."""
    return [
        (line.key, number, config.controller_id)
        for line in module.lines
        for number, config in enumerate(line.controllers, start=1)
    ]


class SharedPrograms(unittest.TestCase):
    """Exercise shared programs."""
    def test_every_wayside_has_a_file_naming_it(self) -> None:
        """Check every wayside has a file naming it."""
        module = _both()
        self.assertEqual(len(_places(module)), 6)
        for line, number, wayside_id in _places(module):
            path = program_path(line, number)
            self.assertTrue(path.exists(), path)
            head, rule, _ = path.read_text(encoding="utf-8").partition(RULE)
            self.assertTrue(rule, f"{path.name} has no shared header")
            self.assertIn(f"Wayside {line}-{number} ({wayside_id} ", head)

    def test_the_green_files_are_the_generated_starter(self) -> None:
        """Check the green files are the generated starter."""
        module = _both()
        for line, number, wayside_id in _places(module):
            if line != "Green":
                continue
            path = program_path(line, number)
            body = path.read_text(encoding="utf-8").partition(RULE)[2]
            self.assertEqual(
                body, default_program_source(module.controller(wayside_id)),
                f"{path.name} is out of date: regenerate it from the starter",
            )

    def test_loading_every_file_makes_both_lines_ready(self) -> None:
        """Check loading every file makes both lines ready."""
        module = _both()
        for line, number, wayside_id in _places(module):
            path = program_path(line, number)
            module.load_program(
                wayside_id, path.read_text(encoding="utf-8"), path.name)
        self.assertTrue(module.ready)


if __name__ == "__main__":
    unittest.main()
