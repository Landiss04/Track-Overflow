"""A program uploaded to the Pi is installed only as it was sent.

The host sends each program's SHA-256 with it; the Pi's core recomputes
it over what arrived and refuses a program that differs, and the
checksum it reports back must be the one sent. Here the relay hands the
action straight to a real ``TrackCore``, through the same packing as the
link, and can damage the program on the way.

Run from the repository root::

    python -m unittest common.hw_link.tests.test_program_checksum -v
"""

from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT / "TrackCtrlHw") not in sys.path:
    sys.path.insert(0, str(ROOT / "TrackCtrlHw"))

from common.hw_link.codec import unpack  # noqa: E402
from common.hw_link.cores import TrackCore  # noqa: E402
from common.hw_link.remote_track import RemoteTrackController  # noqa: E402
from track_ctrl_hw.errors import PlcError  # noqa: E402
from track_ctrl_hw.territory import load_territory_file  # noqa: E402
from utils.starter_programs import (  # noqa: E402
    approved_checksum,
    starter_program,
)

WAYSIDE = "Red-1"


def _sha(source: str) -> str:
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


class Relay:
    """The link, reduced to its action call, into a real Pi core."""

    def __init__(self, core: TrackCore) -> None:
        self.core = core
        # pylint: disable-next=invalid-name
        self.viewChanged = self
        self.sent: list[dict[str, Any]] = []
        #: Changes the arguments on the way, as a fault could.
        self.damage: Callable[[dict[str, Any]], dict[str, Any]] = dict
        #: Changes the reply on the way back.
        self.reply: Callable[[Any], Any] = lambda value: value

    def connect(self, listener: Any) -> None:
        """Establish the test connection."""
        pass

    def call_action(self, name: str, args: dict[str, Any]) -> Any:
        """Send the test action to the agent and return its result."""
        self.sent.append(args)
        try:
            return self.reply(self.core.action(name, self.damage(dict(args))))
        except PlcError as error:
            # The link carries a refusal back as a ValueError.
            raise ValueError(str(error)) from error


def _pi() -> tuple[RemoteTrackController, Relay, str, str]:
    core = TrackCore()
    core.controller.load_territory(
        load_territory_file(
            ROOT
            / "TrackCtrlHw/data/waysides/red_wayside_1_integration_test.json"
        )
    )
    relay = Relay(core)
    source, name = starter_program("Red", 1)
    return RemoteTrackController(relay), relay, source, name


class Upload(unittest.TestCase):
    """Exercise upload."""
    def test_every_upload_carries_its_checksum(self) -> None:
        """Check every upload carries its checksum."""
        remote, relay, source, name = _pi()
        info = remote.load_program(WAYSIDE, source, name)
        self.assertEqual(relay.sent[-1]["checksum"], _sha(source))
        self.assertEqual(info.checksum, _sha(source)[:12])

    def test_the_approved_program_goes_with_its_approved_checksum(
        self,
    ) -> None:
        """Check the approved program goes with its approved checksum.
        """
        remote, relay, source, name = _pi()
        info = remote.load_program(
            WAYSIDE, source, name, approved_checksum("Red", 1))
        self.assertEqual(info.checksum, approved_checksum("Red", 1)[:12])

    def test_a_program_damaged_on_the_way_is_refused_and_the_old_runs(
        self,
    ) -> None:
        """Check a program damaged on the way is refused and the old
        runs.
        """
        remote, relay, source, name = _pi()
        remote.load_program(WAYSIDE, source, name)
        wayside = relay.core.controller._waysides[WAYSIDE]
        running = wayside._program
        relay.damage = lambda args: {
            **args, "source": args["source"].replace("OCC_1", "OCC_2", 1)}
        with self.assertRaisesRegex(PlcError, "checksum mismatch"):
            remote.load_program(WAYSIDE, source, name)
        self.assertIs(wayside._program, running)

    def test_a_program_that_is_not_the_approved_one_is_not_sent(self) -> None:
        """Check a program that is not the approved one is not sent."""
        remote, relay, source, name = _pi()
        with self.assertRaisesRegex(PlcError, "was not sent"):
            remote.load_program(
                WAYSIDE, source + "\n", name, approved_checksum("Red", 1))
        self.assertEqual(relay.sent, [])

    def test_a_pi_that_reports_another_checksum_is_an_error(self) -> None:
        """Check a Pi that reports another checksum is an error."""
        remote, relay, source, name = _pi()

        def other(value: Any) -> Any:
            value["fields"]["checksum"] = "0" * 12
            return value

        relay.reply = other
        with self.assertRaisesRegex(PlcError, "load it again"):
            remote.load_program(WAYSIDE, source, name)

    def test_a_core_still_takes_an_upload_with_no_checksum(self) -> None:
        # A host from before the checksum: the Pi installs it unchecked.
        """Check a core still takes an upload with no checksum."""
        _, relay, source, name = _pi()
        info = unpack(relay.core.action("load_program", {
            "wayside_id": WAYSIDE, "source": source, "file_name": name}))
        self.assertEqual(info.checksum, _sha(source)[:12])


if __name__ == "__main__":
    unittest.main()
