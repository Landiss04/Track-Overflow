"""The PLC language: grammar, diagnostics, and both scan channels."""

from __future__ import annotations

import random
import unittest
import unittest.mock
from typing import Any
from unittest import mock

from track_ctrl_hw import plc
from track_ctrl_hw.plc import ERROR, WARNING, Program, compile_program

NAMES = ("A", "B", "C", "D")
# Binding strength: higher binds tighter.
_RANK = {"OR": 1, "XOR": 2, "AND": 3, "NOT": 4, "atom": 5}


def scan(source: str, **inputs: bool) -> dict[str, bool]:
    """Run one PLC scan and return the observed result."""
    program = compile_program(source)
    assert not program.errors, program.errors
    a = program.scan_a(inputs)
    b = program.scan_b(inputs)
    assert a == b, (a, b)
    return a


def messages(source: str, severity: str) -> list[str]:
    """Collect messages emitted by the PLC fixture."""
    return [d.message for d in compile_program(source).diagnostics
            if d.severity == severity]


class Grammar(unittest.TestCase):
    """Exercise grammar."""
    def test_precedence_not_and_xor_or(self) -> None:
        """Check precedence not and xor or."""
        src = "VAR_IN A B C\nVAR_OUT X Y Z\n"
        out = scan(src + "X := A OR B AND C\n", A=True, B=False, C=False)
        self.assertTrue(out["X"])          # A OR (B AND C)
        out = scan(src + "X := NOT A AND B\n", A=False, B=True, C=False)
        self.assertTrue(out["X"])          # (NOT A) AND B
        out = scan(src + "X := A XOR B AND C\n", A=True, B=True, C=False)
        self.assertTrue(out["X"])          # A XOR (B AND C)
        out = scan(src + "X := A OR B XOR C\n", A=True, B=True, C=True)
        self.assertTrue(out["X"])          # A OR (B XOR C)

    def test_parentheses_constants_and_case(self) -> None:
        """Check parentheses constants and case."""
        out = scan(
            "var_in A B\nvar_out X Y Z\n"
            "X := not (A or B)\nY := 1 and not 0\nZ := (A)\n",
            A=False, B=False,
        )
        self.assertEqual(out, {"X": True, "Y": True, "Z": False})

    def test_assignments_run_in_order_once(self) -> None:
        """Check assignments run in order once."""
        out = scan(
            "VAR_IN A\nVAR_OUT X Y\nT := NOT A\nX := T\nT := A\nY := T\n",
            A=True,
        )
        self.assertEqual(out, {"X": False, "Y": True})

    def test_ranges(self) -> None:
        """Check ranges."""
        program = compile_program(
            "VAR_IN OCC_1 .. OCC_3 SW_A..C\nVAR_OUT AUTH_9..11\n"
        )
        self.assertEqual(
            program.inputs,
            ("OCC_1", "OCC_2", "OCC_3", "SW_A", "SW_B", "SW_C"),
        )
        self.assertEqual(program.outputs, ("AUTH_9", "AUTH_10", "AUTH_11"))

    def test_undefined_read_is_zero(self) -> None:
        """Check undefined read is zero."""
        out = scan("VAR_IN A\nVAR_OUT X\nX := A OR GHOST\n", A=False)
        self.assertFalse(out["X"])

    def test_checksum_and_counts(self) -> None:
        """Check checksum and counts."""
        program = compile_program("VAR_IN A B\nVAR_OUT X\nX := A AND B\n")
        self.assertRegex(program.checksum, r"^[0-9a-f]{12}$")
        self.assertEqual(program.boolean_count, 3)
        self.assertEqual(len(program.statements), 1)


class Diagnostics(unittest.TestCase):
    """Exercise diagnostics."""
    def test_errors(self) -> None:
        """Check errors."""
        for source in (
            "VAR_IN A\nA := 1\n",                 # assign an input
            "X := A AND\n",                       # ends too soon
            "X := (A\n",                          # unclosed
            "X := A)\n",                          # unmatched
            "X := 2\n",                           # not a bit
            "X := A B\n",                         # missing operator
            "X := AND\n",                         # keyword as value
            "X = A\n",                            # not :=
            "X := A # B\n",                       # unknown character
            "VAR_IN 1A\n",                        # bad name
            "VAR_IN OCC_3 .. OCC_1\n",            # backwards range
            "X :=\n",                             # empty expression
        ):
            with self.subTest(source):
                self.assertTrue(
                    compile_program(source).errors, "expected an error"
                )

    def test_every_bad_line_is_reported(self) -> None:
        """Check every bad line is reported."""
        program = compile_program("X := (\nY := 1\nZ := ) \n")
        self.assertEqual([d.line for d in program.errors], [1, 3])

    def test_warnings(self) -> None:
        """Check warnings."""
        warnings = messages(
            "VAR_IN A\nVAR_IN A\nVAR_OUT X Y\nX := B\nX := A\n", WARNING
        )
        joined = " | ".join(warnings)
        self.assertIn("A is declared more than once", joined)
        self.assertIn("B is read before anything sets it", joined)
        self.assertIn("X is assigned again", joined)
        self.assertIn("output Y is never assigned", joined)
        self.assertEqual(
            messages("VAR_IN A\nVAR_OUT X\nX := A\n", ERROR), []
        )

    def test_comments_and_blank_lines(self) -> None:
        """Check comments and blank lines."""
        program = compile_program(
            "// header\n\nVAR_IN A // trailing\nVAR_OUT X\n  X := A\n"
        )
        self.assertFalse(program.diagnostics)


def _random_tree(rng: random.Random, depth: int) -> Any:
    if depth == 0 or rng.random() < 0.25:
        if rng.random() < 0.15:
            return ("bit", rng.choice("01"))
        return ("name", rng.choice(NAMES))
    if rng.random() < 0.25:
        return ("NOT", _random_tree(rng, depth - 1))
    return (
        rng.choice(("AND", "OR", "XOR")),
        _random_tree(rng, depth - 1),
        _random_tree(rng, depth - 1),
    )


def _rank(tree: Any) -> int:
    return _RANK["atom"] if tree[0] in ("bit", "name") else _RANK[tree[0]]


def _plc_text(tree: Any) -> str:
    # Write the tree with as few parentheses as precedence allows, so
    # the parsers' precedence and associativity are what is tested.
    kind = tree[0]
    if kind in ("bit", "name"):
        return tree[1]
    if kind == "NOT":
        inner = _plc_text(tree[1])
        if _rank(tree[1]) >= _RANK["NOT"]:
            return f"NOT {inner}"
        return f"NOT ({inner})"
    left, right = _plc_text(tree[1]), _plc_text(tree[2])
    if _rank(tree[1]) < _RANK[kind]:
        left = f"({left})"
    # Left-associative: an equal-rank right operand needs parentheses.
    if _rank(tree[2]) <= _RANK[kind]:
        right = f"({right})"
    return f"{left} {kind} {right}"


def _reference(tree: Any, values: dict[str, bool]) -> bool:
    kind = tree[0]
    if kind == "bit":
        return tree[1] == "1"
    if kind == "name":
        return values[tree[1]]
    if kind == "NOT":
        return not _reference(tree[1], values)
    left, right = _reference(tree[1], values), _reference(tree[2], values)
    return {"AND": left and right, "OR": left or right,
            "XOR": left != right}[kind]


class Channels(unittest.TestCase):
    """Exercise channels."""
    def test_random_expressions_match_a_reference(self) -> None:
        """Check random expressions match a reference."""
        rng = random.Random(1140)
        for case in range(3000):
            tree = _random_tree(rng, depth=5)
            text = _plc_text(tree)
            program = compile_program(
                f"VAR_IN {' '.join(NAMES)}\nVAR_OUT X\nX := {text}\n"
            )
            self.assertFalse(program.errors, text)
            for bits in range(16):
                values = {n: bool(bits >> i & 1) for i, n in enumerate(NAMES)}
                expected = _reference(tree, values)
                with self.subTest(case=case, text=text, values=values):
                    self.assertEqual(program.scan_a(values)["X"], expected)
                    self.assertEqual(program.scan_b(values)["X"], expected)
            # The walkers, which run a tree too deep for one function.
            with mock.patch.object(Program, "_tree_run", None):
                for bits in range(16):
                    values = {
                        n: bool(bits >> i & 1) for i, n in enumerate(NAMES)}
                    self.assertEqual(
                        program.scan_a(values), program.scan_b(values), text)


class FlatWalker(unittest.TestCase):
    """The one-expression form of channel A."""

    NAMES = ("A", "B", "C", "D")

    def tree(self, rng: random.Random, depth: int) -> plc.Node:
        """Build an expression tree for the PLC fixture."""
        if depth == 0 or rng.random() < 0.2:
            if rng.random() < 0.15:
                return plc.Constant(rng.random() < 0.5)
            return plc.Read(rng.choice(self.NAMES + ("UNDEFINED",)))
        if rng.random() < 0.2:
            return plc.Negate(self.tree(rng, depth - 1))
        return plc.Combine(
            rng.choice(("AND", "OR", "XOR")),
            self.tree(rng, depth - 1),
            self.tree(rng, depth - 1),
        )

    def test_flat_and_nested_walkers_agree(self) -> None:
        """Check flat and nested walkers agree."""
        rng = random.Random(7)
        for _ in range(500):
            node = self.tree(rng, 6)
            flat, nested = plc._flat_walker(node), plc._walker(node)
            for bits in range(16):
                values = {n: bool(bits >> i & 1)
                          for i, n in enumerate(self.NAMES)}
                self.assertEqual(flat(values), nested(values), node)

    def test_a_tree_too_deep_to_compile_still_evaluates(self) -> None:
        """Check a tree too deep to compile still evaluates."""
        node: plc.Node = plc.Read("A")
        for _ in range(5000):
            node = plc.Negate(node)
        with unittest.mock.patch.object(
            plc, "_expression", side_effect=RecursionError
        ):
            walker = plc._flat_walker(plc.Negate(plc.Read("A")))
        self.assertIs(walker({"A": True}), False)


if __name__ == "__main__":
    unittest.main()
