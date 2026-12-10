"""Tests for the harness wire protocol in ``utils.harness_protocol``.

Run from the repository root with ``python -m unittest discover utils``.
"""

from __future__ import annotations

import json
import unittest

from utils.harness_protocol import (
    CLOCK_STATE,
    OUTPUTS,
    PROTOCOL_VERSION,
    QUIT,
    READY,
    REJECTED,
    STATE,
    SHOW,
    STEP,
    LineBuffer,
    ProtocolError,
    decode,
    encode,
    outputs_message,
    quit_message,
    ready_message,
    rejected_message,
    state_message,
    show_message,
    step_message,
)


class RoundTripTest(unittest.TestCase):
    """Every message survives encode then decode unchanged."""

    def test_every_message_round_trips(self) -> None:
        """Check every message round trips."""
        messages = [
            step_message(41, 12, 0.1, 18001.2, {"ctc-office": {"tick": 11}}),
            quit_message(12),
            show_message(12),
            ready_message("track-model"),
            outputs_message(41, 12, {"clock_paused": False}),
            rejected_message(41, 12, "grade out of range"),
            state_message(12, {"clock_paused": True}),
            {"op": CLOCK_STATE, "id": 0, "tick": 12,
             "state": {"clock_paused": True, "clock_speedup": False}},
        ]
        for message in messages:
            with self.subTest(op=message["op"]):
                self.assertEqual(decode(encode(message)), message)

    def test_a_message_is_one_line(self) -> None:
        """Check a message is one line."""
        line = encode(rejected_message(1, 1, "two\nlines"))
        self.assertTrue(line.endswith(b"\n"))
        self.assertEqual(line.count(b"\n"), 1)

    def test_ops_are_capitals(self) -> None:
        """Check ops are capitals."""
        for op in (STEP, QUIT, SHOW, READY, OUTPUTS, REJECTED, STATE):
            self.assertEqual(op, op.upper())

    def test_ready_carries_the_protocol_version(self) -> None:
        """Check ready carries the protocol version."""
        message = ready_message("ctc-office")
        self.assertEqual(message["protocol"], PROTOCOL_VERSION)
        self.assertEqual((message["id"], message["tick"]), (0, 0))


class ClockStateTest(unittest.TestCase):
    """Exercise clock state."""
    def test_clock_state_requires_both_booleans_and_unsolicited_id(self):
        """Check clock state requires both booleans and unsolicited ID.
        """
        for state in ({}, {"clock_paused": True},
                      {"clock_paused": 1, "clock_speedup": False},
                      {"clock_paused": False, "clock_speedup": "false"},
                      {"clock_paused": True, "clock_speedup": False,
                       "extra": True}):
            with self.subTest(state=state), self.assertRaises(ProtocolError):
                encode({"op": CLOCK_STATE, "id": 0, "tick": 1,
                        "state": state})
        with self.assertRaises(ProtocolError):
            encode({"op": CLOCK_STATE, "id": 9, "tick": 1,
                    "state": {"clock_paused": True,
                              "clock_speedup": False}})


class ValidationTest(unittest.TestCase):
    """Malformed lines and messages are refused with a reason."""

    def assert_refused(self, line: bytes) -> None:
        """Check that the protocol rejects the supplied message."""
        with self.assertRaises(ProtocolError):
            decode(line)

    def test_not_json(self) -> None:
        """Check not JSON."""
        self.assert_refused(b"{not json")

    def test_not_utf8(self) -> None:
        """Check not UTF-8."""
        self.assert_refused(b'{"op": "\xff"}')

    def test_not_an_object(self) -> None:
        """Check not an object."""
        self.assert_refused(b"[1, 2]")

    def test_unknown_op(self) -> None:
        """Check unknown op."""
        self.assert_refused(b'{"op": "step", "id": 1, "tick": 1}')

    def test_non_string_ops_raise_protocol_error_both_paths(self) -> None:
        """Malformed operations use the error type handled by socket
        readers.
        """
        for bad in (None, True, 0, 42, ["STEP"], {"op": "STEP"}):
            message = {"op": bad, "id": 1, "tick": 1}
            with self.subTest(op=bad):
                with self.assertRaises(ProtocolError):
                    encode(message)
                self.assert_refused(json.dumps(message).encode())

    def test_id_and_tick_must_be_non_negative_integers(self) -> None:
        """Check ID and tick must be non negative integers."""
        for bad in ('"1"', "-1", "1.5", "true", "null"):
            with self.subTest(value=bad):
                self.assert_refused(
                    f'{{"op": "QUIT", "id": {bad}, "tick": 0}}'.encode()
                )
                self.assert_refused(
                    f'{{"op": "QUIT", "id": 0, "tick": {bad}}}'.encode()
                )

    def test_step_needs_a_positive_finite_dt(self) -> None:
        """Check step needs a positive finite dt."""
        good = step_message(1, 1, 0.1, 18000.1, {})
        for bad in (0, -0.1, "0.1", True):
            with self.subTest(dt=bad):
                line = json.dumps({**good, "dt": bad}).encode()
                self.assert_refused(line)

    def test_nan_and_infinity_are_refused(self) -> None:
        """Check nan and infinity are refused."""
        self.assert_refused(
            b'{"op": "STEP", "id": 1, "tick": 1, "dt": NaN,'
            b' "sim_time_s": 1, "inputs": {}}'
        )
        self.assert_refused(
            b'{"op": "STEP", "id": 1, "tick": 1, "dt": 0.1,'
            b' "sim_time_s": Infinity, "inputs": {}}'
        )
        with self.assertRaises(ProtocolError):
            encode(step_message(1, 1, 0.1, float("nan"), {}))

    def test_missing_field(self) -> None:
        """Check missing field."""
        self.assert_refused(b'{"op": "OUTPUTS", "id": 1, "tick": 1}')

    def test_reason_must_not_be_empty(self) -> None:
        """Check reason must not be empty."""
        with self.assertRaises(ProtocolError):
            encode(rejected_message(1, 1, ""))

    def test_unencodable_value(self) -> None:
        """Check unencodable value."""
        with self.assertRaises(ProtocolError):
            encode(outputs_message(1, 1, {"value": object()}))


class LineBufferTest(unittest.TestCase):
    """Bytes arriving in pieces come out as whole lines."""

    def test_split_and_joined_lines(self) -> None:
        """Check split and joined lines."""
        buffer = LineBuffer()
        self.assertEqual(buffer.feed(b'{"a":'), [])
        self.assertEqual(buffer.feed(b' 1}\n{"b": 2}\n{"c"'), [
            b'{"a": 1}',
            b'{"b": 2}',
        ])
        self.assertEqual(buffer.feed(b": 3}\n"), [b'{"c": 3}'])

    def test_blank_lines_are_skipped(self) -> None:
        """Check blank lines are skipped."""
        self.assertEqual(LineBuffer().feed(b"\n\r\n  \n{}\n"), [b"{}"])

    def test_overlong_line_is_refused_and_cleared(self) -> None:
        # Reported once, and dropped up to its newline.
        """Check overlong line is refused and cleared."""
        buffer = LineBuffer(max_line_bytes=8)
        (error,) = buffer.feed(b"0123456789")
        self.assertIsInstance(error, ProtocolError)
        self.assertEqual(buffer.feed(b"rest\n{}\n"), [b"{}"])

    def test_overlong_complete_line_is_refused(self) -> None:
        """Check overlong complete line is refused."""
        (error,) = LineBuffer(max_line_bytes=4).feed(b"0123456789\n")
        self.assertIsInstance(error, ProtocolError)


if __name__ == "__main__":
    unittest.main()
