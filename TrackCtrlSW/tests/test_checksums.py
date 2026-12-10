"""A program reaches a wayside only with the checksum it was checked
with.

Run from ``TrackCtrlSW``::

    .venv/Scripts/python -m unittest tests.test_checksums -v

The sender gives the SHA-256 of the program it ran, approved or sent;
the wayside recomputes it over what it is about to install and refuses a
program that differs, keeping the one already running.
"""

from __future__ import annotations

import hashlib
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from track_ctrl.qtenv import add_qt_dll_directory  # noqa: E402

add_qt_dll_directory()

from PySide6.QtCore import QCoreApplication  # noqa: E402

from track_ctrl.controller import default_program_source  # noqa: E402
from track_ctrl.errors import InvalidProgramError  # noqa: E402
from track_ctrl.layout import build_default_system  # noqa: E402
from track_ctrl.module import SwTrackController  # noqa: E402
from track_ctrl.plc import checksum_problem, source_checksum  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rig import loaded_state  # noqa: E402

WAYSIDE = "GTC-01"


def _sha(source: str) -> str:
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def _module() -> tuple[SwTrackController, str]:
    module = SwTrackController()
    for line in build_default_system():
        module.load_track(line)
    return module, default_program_source(module.controller(WAYSIDE))


class Checksums(unittest.TestCase):
    """Exercise checksums."""
    def test_the_checksum_is_the_sha256_of_the_text(self) -> None:
        """Check the checksum is the sha256 of the text."""
        self.assertEqual(source_checksum("X := 1\n"), _sha("X := 1\n"))
        self.assertEqual(checksum_problem("X := 1\n", _sha("X := 1\n")), "")
        # The first 12 digits, as every window shows, are enough.
        self.assertEqual(
            checksum_problem("X := 1\n", _sha("X := 1\n")[:12].upper()), "")

    def test_a_checksum_must_be_12_to_64_hex_digits(self) -> None:
        """Check a checksum must be 12 to 64 hex digits."""
        for bad in ("", "abc", _sha("x")[:11], "z" * 12, _sha("x") + "0"):
            with self.subTest(checksum=bad):
                self.assertIn("not 12 to 64 hex digits",
                              checksum_problem("x", bad))


class Commit(unittest.TestCase):
    """Exercise commit."""
    def test_a_program_with_its_checksum_is_committed(self) -> None:
        """Check a program with its checksum is committed."""
        module, source = _module()
        for checksum in (_sha(source), _sha(source)[:12]):
            info = module.load_program(WAYSIDE, source, "g1.plc", checksum)
            self.assertEqual(info.checksum, _sha(source)[:12])

    def test_a_program_that_changed_is_refused_and_the_old_one_runs(
        self,
    ) -> None:
        """Check a program that changed is refused and the old one runs.
        """
        module, source = _module()
        module.load_program(WAYSIDE, source, "g1.plc", _sha(source))
        controller = module.controller(WAYSIDE)
        running, iteration = controller.program, controller.iteration
        # One character lost on the way: still a valid program.
        changed = source.replace("// ", "//", 1)
        with self.assertRaisesRegex(InvalidProgramError, "checksum mismatch"):
            module.load_program(WAYSIDE, changed, "g1.plc", _sha(source))
        self.assertIs(controller.program, running)
        self.assertEqual(controller.iteration, iteration)
        self.assertEqual(controller.checksum, _sha(source)[:12])

    def test_a_malformed_checksum_is_refused(self) -> None:
        """Check a malformed checksum is refused."""
        module, source = _module()
        with self.assertRaises(InvalidProgramError):
            module.load_program(WAYSIDE, source, "g1.plc", "not-a-checksum")
        self.assertIsNone(module.controller(WAYSIDE).program)

    def test_without_a_checksum_nothing_changes(self) -> None:
        """Check without a checksum nothing changes."""
        module, source = _module()
        info = module.load_program(WAYSIDE, source, "g1.plc")
        self.assertEqual(info.checksum, _sha(source)[:12])


class Window(unittest.TestCase):
    """RUN then COMMIT in the window: the run's checksum goes with it.
    """

    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def test_commit_carries_the_checksum_of_what_was_run(self) -> None:
        """Check commit carries the checksum of what was run."""
        state = loaded_state(programs=False)
        controller = state.system.controller(WAYSIDE)
        source = default_program_source(controller)
        state.loadProgramFile("g1.plc", source)
        state.run()
        sent: list[str | None] = []
        original = controller.commit

        def commit(text: str, name: str, checksum: str | None = None):
            sent.append(checksum)
            return original(text, name, checksum)

        controller.commit = commit  # type: ignore[method-assign]
        state.commit()
        self.assertEqual(sent, [_sha(source)])
        self.assertEqual(controller.checksum, _sha(source)[:12])
        self.assertIn(f"checksum {_sha(source)[:12]} verified",
                      state._terminal[-1])

    def test_a_refused_commit_is_logged_and_needs_a_new_run(self) -> None:
        """Check a refused commit is logged and needs a new run."""
        state = loaded_state(programs=False)
        controller = state.system.controller(WAYSIDE)
        source = default_program_source(controller)
        state.loadProgramFile("g1.plc", source)
        state.run()
        # As if the text were damaged between the run and the wayside.
        original = controller.commit
        controller.commit = (  # type: ignore[method-assign]
            lambda text, name, checksum=None:
            original(text + "\n", name, checksum))
        state.commit()
        self.assertIsNone(controller.program)
        self.assertIn("commit refused", state._terminal[-1])
        self.assertIn("checksum mismatch", state._terminal[-1])
        self.assertFalse(state.canCommit)


if __name__ == "__main__":
    unittest.main()
