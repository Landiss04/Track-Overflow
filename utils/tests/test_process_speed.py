"""Check process speed settings used by the simulation."""

import sys
import unittest

from utils.process_speed import keep_full_speed


class KeepFullSpeedTest(unittest.TestCase):
    """Exercise keep full speed."""
    def test_accepted_on_windows_and_a_no_op_elsewhere(self) -> None:
        """Check accepted on windows and a no op elsewhere."""
        self.assertEqual(keep_full_speed(), sys.platform == "win32")


if __name__ == "__main__":
    unittest.main()
