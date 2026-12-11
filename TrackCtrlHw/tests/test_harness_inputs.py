"""The test UI's stand-ins send the CTC Office's route requests."""

from __future__ import annotations

import unittest

from PySide6.QtCore import QCoreApplication, QObject, Signal

from track_ctrl_hw.harness import TestHarness
from track_ctrl_hw.interface import BlockRef

from tests.support import territory

APP = QCoreApplication.instance() or QCoreApplication([])


class StubLink(QObject):
    """A Track Controller that serves Green wayside 1 and steps nothing.
    """

    connectedChanged = Signal()  # noqa: N815
    territoriesChanged = Signal()  # noqa: N815
    outputsChanged = Signal()  # noqa: N815

    def __init__(self) -> None:
        super().__init__()
        self.territories = [territory(1)]
        self.connected = False
        self.refusal = ""
        self.line = "Green"
        self.outputs = None

    def close(self) -> None:
        """Close the test connection."""
        pass


def label(number: str) -> str:
    """Return the label used by the harness fixture."""
    (key,) = [k for k in territory(1).keys if k.block_id == number]
    return key.label


class RouteRequests(unittest.TestCase):
    """Exercise route requests."""
    def setUp(self) -> None:
        self.harness = TestHarness(StubLink())  # type: ignore[arg-type]
        self.addCleanup(self.harness.close)

    def rows(self) -> dict[str, dict]:
        """Return the rows published by the harness fixture."""
        model = self.harness._ctc_inputs
        return {row["name"]: row for row in model._rows}

    def test_a_route_request_is_sent_for_the_switch(self) -> None:
        """Check a route request is sent for the switch."""
        self.harness.selectBlock(label("12"))
        self.assertTrue(self.rows()["route_request"]["applies"])
        self.harness.setInput("ctc", "route_request", "REVERSE")
        sent = self.harness.build_inputs(0.0)
        self.assertEqual(sent.ctc.route_requests,
                         {BlockRef("Green", "12"): "reverse"})
        self.assertEqual(sent.ctc.switch_commands, {})
        self.assertEqual(self.harness.routeRequestsText, "Green:12=reverse")

    def test_none_sends_no_request(self) -> None:
        """Check none sends no request."""
        self.harness.selectBlock(label("12"))
        self.harness.setInput("ctc", "route_request", "REVERSE")
        self.harness.setInput("ctc", "route_request", "NONE")
        self.assertEqual(self.harness.build_inputs(0.0).ctc.route_requests,
                         {})
        self.assertEqual(self.harness.routeRequestsText, "")

    def test_a_block_without_a_switch_has_no_request(self) -> None:
        """Check a block without a switch has no request."""
        self.harness.selectBlock(label("3"))
        self.assertFalse(self.rows()["route_request"]["applies"])
