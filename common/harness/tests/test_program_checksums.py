"""The shared programs are committed only as approved
(programs/checksums.json).
"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import utils.starter_programs as programs

ROOT = Path(__file__).resolve().parents[3]


class Approved(unittest.TestCase):
    """Exercise approved."""
    def test_the_six_in_the_repository_are_the_approved_ones(self) -> None:
        """Check the six in the repository are the approved ones."""
        self.assertEqual(programs.check(), [])
        names = json.loads(programs.MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(
            sorted(names),
            sorted(
                f"{line}-{n}" for line in ("Green", "Red") for n in (1, 2, 3)
            ),
        )


class Copy(unittest.TestCase):
    """A copy of programs/ to change, as a hand edit or a fault would.
    """

    def setUp(self) -> None:
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        shutil.copytree(ROOT / "programs", folder / "programs")
        for name, value in (
            ("_ROOT", folder),
            ("MANIFEST", folder / "programs" / "checksums.json"),
        ):
            patcher = mock.patch.object(programs, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.red_2 = folder / "programs" / "red" / "red-2.plc"

    def test_a_changed_program_is_refused_until_it_is_approved(self) -> None:
        """Check a changed program is refused until it is approved."""
        self.red_2.write_text(
            self.red_2.read_text(encoding="utf-8") + "// edited\n",
            encoding="utf-8")
        with self.assertRaisesRegex(
                programs.ProgramChecksumError,
                "red-2.plc is not the approved program for Red-2"):
            programs.starter_program("Red", 2)
        self.assertEqual(len(programs.check()), 1)
        programs.approve()
        source, _ = programs.starter_program("Red", 2)
        self.assertTrue(source.endswith("// edited\n"))
        self.assertEqual(programs.check(), [])

    def test_a_wayside_with_no_approval_is_refused(self) -> None:
        """Check a wayside with no approval is refused."""
        entries = json.loads(programs.MANIFEST.read_text(encoding="utf-8"))
        del entries["Green-3"]
        programs.MANIFEST.write_text(json.dumps(entries), encoding="utf-8")
        with self.assertRaisesRegex(
                programs.ProgramChecksumError, "Green-3 has no approved"):
            programs.starter_program("Green", 3)

    def test_an_unreadable_manifest_is_refused(self) -> None:
        """Check an unreadable manifest is refused."""
        programs.MANIFEST.write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(
                programs.ProgramChecksumError, "cannot read"):
            programs.approved_checksum("Green", 1)


if __name__ == "__main__":
    unittest.main()
