"""A program is installed only if it has the checksum it was sent with.
"""

from __future__ import annotations

import hashlib
import unittest

from track_ctrl_hw.errors import PlcError
from track_ctrl_hw.plc import checksum_problem, source_checksum

from tests.support import loaded, program_source


def _sha(source: str) -> str:
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


class Checksums(unittest.TestCase):
    """Exercise checksums."""
    def setUp(self) -> None:
        self.controller = loaded(1, programs=False)
        self.source = program_source(1)

    def test_the_checksum_is_the_same_as_the_software_variants(self) -> None:
        """Check the checksum is the same as the software variants."""
        self.assertEqual(source_checksum(self.source), _sha(self.source))
        self.assertEqual(checksum_problem(self.source, _sha(self.source)), "")
        self.assertIn("not 12 to 64 hex digits",
                      checksum_problem(self.source, "12ab"))

    def test_a_program_with_its_checksum_is_loaded(self) -> None:
        """Check a program with its checksum is loaded."""
        for checksum in (_sha(self.source), _sha(self.source)[:12]):
            info = self.controller.load_program(
                "1", self.source, "w1.plc", checksum)
            self.assertEqual(info.checksum, _sha(self.source)[:12])

    def test_a_program_that_changed_is_refused_and_the_old_one_runs(
        self,
    ) -> None:
        """Check a program that changed is refused and the old one runs.
        """
        self.controller.load_program(
            "1", self.source, "w1.plc", _sha(self.source))
        before = self.controller.snapshot()
        changed = self.source.replace("//", "// ", 1)
        with self.assertRaisesRegex(PlcError, "checksum mismatch"):
            self.controller.load_program(
                "1", changed, "w1.plc", _sha(self.source))
        self.assertEqual(self.controller.snapshot(), before)

    def test_a_malformed_checksum_is_refused(self) -> None:
        """Check a malformed checksum is refused."""
        with self.assertRaises(PlcError):
            self.controller.load_program("1", self.source, "w1.plc", "xyz")


if __name__ == "__main__":
    unittest.main()
