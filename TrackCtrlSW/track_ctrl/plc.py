"""The wayside PLC language: tokenize, parse, compile and scan.

Every value in the language is a single boolean, per REQ-FUNC-066. That
restriction is what makes the program checkable: there is no arithmetic
to overflow and no state to carry between scans except what the program
writes to its own outputs.

Grammar, one statement per line::

    // comment to end of line
    VAR_IN   NAME [NAME ...]
    VAR_OUT  NAME [NAME ...]
    NAME := expression

    expression := or_expr
    or_expr    := xor_expr (OR xor_expr)*
    xor_expr   := and_expr (XOR and_expr)*
    and_expr   := unary (AND unary)*
    unary      := NOT unary | primary
    primary    := '(' expression ')' | NAME | 0 | 1

A declaration may use a range shorthand, written either as a spaced
``OCC_A .. OCC_L`` or a tight ``SUG_SPEED_0..3``. Both expand over the
trailing letter or number run.

A scan evaluates assignments top to bottom, exactly once, like a real
PLC scan cycle. Reading a name that was never declared and has not yet
been assigned this scan yields ``False`` and raises a warning: an
undefined read must not be able to produce a permissive output.

Each statement is compiled twice, by different algorithms, as on the
hardware variant. Channel A (``Program.scan``) parses by recursive
descent into a tree. Channel B (``Program.scan_b``) parses with the
shunting-yard algorithm into postfix code and runs that on a stack. The
wayside runs both on every scan, and holds every output fail-safe when
they disagree.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any, Callable, Mapping

#: Severities a diagnostic can carry. An ``error`` blocks compilation.
SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"

_KEYWORDS = frozenset({"VAR_IN", "VAR_OUT", "AND", "OR", "NOT", "XOR"})

_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_TOKEN_RE = re.compile(r"\s*(\(|\)|:=|\.\.|[A-Za-z_][A-Za-z0-9_]*|[01])")


class PlcSyntaxError(Exception):
    """Raised for a malformed statement, with the source line number."""

    def __init__(self, line: int, message: str) -> None:
        super().__init__(f"line {line}: {message}")
        self.line = line
        self.message = message


@dataclass(frozen=True)
class Diagnostic:
    """One compiler message, shown in the editor's parser pane."""

    severity: str
    line: int
    message: str

    def format(self) -> str:
        """Render as a single terminal line."""
        return (
            f"{self.severity.upper():<7} line {self.line:>3}  {self.message}"
        )


# --- expression tree -------------------------------------------------

#: An expression compiled for scanning: called with the scan's values
#: and its list of undefined-read warnings, it returns the expression's
#: value. Compiling once means a scan does not dispatch on node types.
Evaluator = Callable[[dict[str, bool], list[Diagnostic]], bool]

_UNSET = object()


@dataclass(frozen=True)
class Literal:
    """A constant ``0`` or ``1``."""

    value: bool

    def compile(self) -> Evaluator:
        """Return an evaluator that gives the constant."""
        value = self.value
        return lambda values, undefined_reads: value

    def names(self) -> frozenset[str]:
        """Return the names this expression reads."""
        return frozenset()


@dataclass(frozen=True)
class Reference:
    """A read of a declared input, or of a name assigned earlier."""

    name: str
    line: int

    def compile(self) -> Evaluator:
        """Return an evaluator that reads the current value.

        An undefined read is ``False``. It is reported once per scan:
        the first sets the name to ``False``, so later reads find it.
        """
        name = self.name
        warning = Diagnostic(
            SEVERITY_WARNING,
            self.line,
            f"{name} was never declared or assigned; read as 0",
        )

        def read(
            values: dict[str, bool], undefined_reads: list[Diagnostic]
        ) -> bool:
            value = values.get(name, _UNSET)
            if value is _UNSET:
                undefined_reads.append(warning)
                values[name] = False
                return False
            return value

        return read

    def names(self) -> frozenset[str]:
        """Return the names this expression reads."""
        return frozenset({self.name})


@dataclass(frozen=True)
class Not:
    """Logical negation."""

    operand: "Expression"

    def compile(self) -> Evaluator:
        """Return an evaluator that inverts the operand."""
        operand = self.operand.compile()
        return lambda values, undefined_reads: not operand(
            values, undefined_reads
        )

    def names(self) -> frozenset[str]:
        """Return the names this expression reads."""
        return self.operand.names()


@dataclass(frozen=True)
class BinaryOp:
    """``AND``, ``OR`` or ``XOR`` over two operands."""

    operator: str
    left: "Expression"
    right: "Expression"

    def compile(self) -> Evaluator:
        """Return an evaluator that combines the operands.

        Both sides are evaluated even when the result is already
        decided, so an undefined-read warning is raised the same way on
        every scan regardless of input values.
        """
        left = self.left.compile()
        right = self.right.compile()
        # One evaluator per operator, so a scan does not compare names.
        if self.operator == "AND":
            def combine(
                values: dict[str, bool], undefined_reads: list[Diagnostic]
            ) -> bool:
                first = left(values, undefined_reads)
                second = right(values, undefined_reads)
                return first and second
        elif self.operator == "OR":
            def combine(
                values: dict[str, bool], undefined_reads: list[Diagnostic]
            ) -> bool:
                first = left(values, undefined_reads)
                second = right(values, undefined_reads)
                return first or second
        else:
            def combine(
                values: dict[str, bool], undefined_reads: list[Diagnostic]
            ) -> bool:
                first = left(values, undefined_reads)
                second = right(values, undefined_reads)
                return first != second
        return combine

    def names(self) -> frozenset[str]:
        """Return the names this expression reads."""
        return self.left.names() | self.right.names()


Expression = Literal | Reference | Not | BinaryOp


def _python(node: Expression) -> str:
    """The expression as Python text over locals named ``_NAME``.

    A run of one operator is written flat: Python limits how deep
    parentheses nest, and a long OR is a deep tree. XOR is ``!=``, which
    Python would chain, so its operands are always bracketed.
    """
    if isinstance(node, Literal):
        return repr(node.value)
    if isinstance(node, Reference):
        return f"_{node.name}"
    if isinstance(node, Not):
        return f"(not {_python(node.operand)})"
    if node.operator == "XOR":
        return f"({_python(node.left)} != {_python(node.right)})"
    terms: list[Expression] = []
    left: Expression = node
    while isinstance(left, BinaryOp) and left.operator == node.operator:
        terms.append(left.right)
        left = left.left
    terms.append(left)
    joiner = f" {node.operator.lower()} "
    return "(" + joiner.join(_python(each) for each in reversed(terms)) + ")"


# --- channel B: postfix code, run on a stack --------------------------

#: ``("push", "1")`` pushes a constant, ``("load", NAME)`` a value, and
#: ``("op", OPERATOR)`` applies an operator to the top of the stack.
Instruction = tuple[str, str]

_PRECEDENCE = {"OR": 1, "XOR": 2, "AND": 3, "NOT": 4}


def _postfix(text: str, line: int) -> tuple[Instruction, ...]:
    """Compile an expression for channel B, by the shunting-yard method.

    Raises:
        PlcSyntaxError: If the code would not leave exactly one value.
    """
    code: list[Instruction] = []
    pending: list[str] = []
    for token in _tokenize_expression(text, line):
        if token in ("0", "1"):
            code.append(("push", token))
        elif token == "NOT":
            pending.append(token)
        elif token in _PRECEDENCE:
            while (
                pending and pending[-1] != "("
                and _PRECEDENCE[pending[-1]] >= _PRECEDENCE[token]
            ):
                code.append(("op", pending.pop()))
            pending.append(token)
        elif token == "(":
            pending.append(token)
        elif token == ")":
            while pending and pending[-1] != "(":
                code.append(("op", pending.pop()))
            if not pending:
                raise PlcSyntaxError(line, "missing opening parenthesis")
            pending.pop()
        else:
            code.append(("load", token))
    while pending:
        operator = pending.pop()
        if operator == "(":
            raise PlcSyntaxError(line, "missing closing parenthesis")
        code.append(("op", operator))

    depth = 0
    for kind, value in code:
        if kind != "op":
            depth += 1
            continue
        needed = 1 if value == "NOT" else 2
        if depth < needed:
            raise PlcSyntaxError(line, f"{value} is missing an operand")
        depth -= needed - 1
    if depth != 1:
        raise PlcSyntaxError(line, "operands are missing an operator")
    return tuple(code)


def _stack_code(
    target: str, code: tuple[Instruction, ...], defined: set[str]
) -> list[str]:
    """One statement's postfix code as Python lines, one an instruction.

    The depth of the stack before each instruction is known when the
    program is compiled, so each place on it is a local: ``s0`` is the
    bottom. ``defined`` is what has a value by now; any other read is 0.
    """
    lines: list[str] = []
    depth = 0
    for kind, value in code:
        if kind == "load":
            source = f"values[{value!r}]" if value in defined else "False"
            lines.append(f"    s{depth} = {source}")
            depth += 1
        elif kind == "push":
            lines.append(f"    s{depth} = {value == '1'}")
            depth += 1
        elif value == "NOT":
            lines.append(f"    s{depth - 1} = not s{depth - 1}")
        else:
            depth -= 1
            operator = "!=" if value == "XOR" else value.lower()
            lines.append(
                f"    s{depth - 1} = s{depth - 1} {operator} s{depth}")
    lines.append(f"    values[{target!r}] = s0")
    return lines


@dataclass(frozen=True)
class Program:
    """A compiled, executable PLC program."""

    source: str
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    #: ``(target, expression, line)`` for each assignment, in source
    #: order.
    assignments: tuple[tuple[str, Expression, int], ...]
    diagnostics: tuple[Diagnostic, ...] = ()
    #: Line each name was declared on, so a check made against a
    #: controller's I/O can point at the declaration.
    declared_at: Mapping[str, int] = field(default_factory=dict)
    #: Set when the program is committed to a wayside: which commit it
    #: was (counting from 1), the file it came from, and when. A program
    #: that has not been committed has number 0.
    number: int = 0
    file_name: str = ""
    committed_at: str = ""
    #: Channel B's code for each assignment: ``(target, code)``, in
    #: order.
    postfix: tuple[tuple[str, tuple[Instruction, ...]], ...] = ()

    @property
    def boolean_count(self) -> int:
        """Total distinct booleans the program touches."""
        names: set[str] = set(self.inputs) | set(self.outputs)
        for target, expression, _ in self.assignments:
            names.add(target)
            names |= expression.names()
        return len(names)

    @property
    def line_count(self) -> int:
        """Source lines, as shown in the editor gutter."""
        return len(self.source.splitlines())

    def scan(
        self, inputs: Mapping[str, bool]
    ) -> tuple[dict[str, bool], list[Diagnostic]]:
        """Channel A: run one scan cycle over ``inputs``.

        Returns every value, and the warnings the scan raised.

        The program is pure: nothing in ``self`` is mutated, so the
        same compiled program can be scanned against live inputs and
        against a sandbox copy without the two interfering. (Its
        evaluators are made on the first scan and only cached.)
        """
        flat = self._flat
        if flat is not None and self._needs <= inputs.keys():
            return flat(inputs), []
        values: dict[str, bool] = dict(inputs)
        undefined_reads: list[Diagnostic] = []
        for target, evaluate in self._evaluators:
            values[target] = evaluate(values, undefined_reads)
        return values, undefined_reads

    def scan_b(self, inputs: Mapping[str, bool]) -> dict[str, bool]:
        """Channel B: the same scan on separately compiled code.

        Returns the declared outputs, which are what the wayside
        compares with channel A's.
        """
        values = {name: inputs.get(name, False) for name in self.inputs}
        self._stack_run(values)
        return {name: values.get(name, False) for name in self.outputs}

    @cached_property
    def _stack_run(self) -> Callable[..., None]:
        # Channel B's stack code, made on the first scan.
        lines = ["def run(values):", "    pass"]
        defined = set(self.inputs)
        for target, code in self.postfix:
            lines += _stack_code(target, code, defined)
            defined.add(target)
        scope: dict[str, Any] = {}
        exec("\n".join(lines), {}, scope)
        return scope["run"]

    def prepare(self) -> None:
        """Make both channels' code now, rather than on the first scan.
        """
        self._flat, self._stack_run

    @cached_property
    def _needs(self) -> frozenset[str]:
        return frozenset(self.inputs)

    @cached_property
    def _flat(
        self,
    ) -> Callable[[Mapping[str, bool]], dict[str, bool]] | None:
        # The whole program as one Python function, several times faster
        # than an evaluator per tree node. Only for a program with no
        # diagnostic: one that reads an undefined name has to say so on
        # every scan, which the evaluators do.
        if self.diagnostics:
            return None
        lines = ["def scan(v):"]
        lines += [f"    _{name} = v[{name!r}]" for name in self.inputs]
        lines += [
            f"    _{target} = {_python(expression)}"
            for target, expression, _ in self.assignments
        ]
        results = ", ".join(
            f"{target!r}: _{target}"
            for target in dict.fromkeys(t for t, _, _ in self.assignments)
        )
        lines.append("    return {**v, " + results + "}")
        scope: dict[str, Any] = {}
        try:
            exec("\n".join(lines), {}, scope)
        except (SyntaxError, RecursionError, MemoryError):
            return None
        return scope["scan"]

    @cached_property
    def _evaluators(self) -> tuple[tuple[str, Evaluator], ...]:
        # Each assignment's target and compiled expression, in order.
        return tuple(
            (target, expression.compile())
            for target, expression, _ in self.assignments
        )

    def __getstate__(self) -> dict[str, object]:
        # Evaluators are functions and do not copy or pickle; a copy
        # makes its own on its first scan.
        state = dict(self.__dict__)
        for name in ("_evaluators", "_flat", "_needs", "_stack_run"):
            state.pop(name, None)
        return state


# --- parsing ---------------------------------------------------------

class _ExpressionParser:
    """Recursive-descent parser for one expression on one line."""

    def __init__(self, text: str, line: int) -> None:
        self.tokens = _tokenize_expression(text, line)
        self.line = line
        self.position = 0

    def parse(self) -> Expression:
        """Parse the whole expression and require it to be consumed."""
        expression = self._parse_or()
        if self.position < len(self.tokens):
            raise PlcSyntaxError(
                self.line, f"unexpected {self.tokens[self.position]!r}"
            )
        return expression

    def _peek(self) -> str | None:
        if self.position < len(self.tokens):
            return self.tokens[self.position]
        return None

    def _take(self) -> str:
        token = self._peek()
        if token is None:
            raise PlcSyntaxError(self.line, "expression ended early")
        self.position += 1
        return token

    def _parse_or(self) -> Expression:
        left = self._parse_xor()
        while self._peek() == "OR":
            self._take()
            left = BinaryOp("OR", left, self._parse_xor())
        return left

    def _parse_xor(self) -> Expression:
        left = self._parse_and()
        while self._peek() == "XOR":
            self._take()
            left = BinaryOp("XOR", left, self._parse_and())
        return left

    def _parse_and(self) -> Expression:
        left = self._parse_unary()
        while self._peek() == "AND":
            self._take()
            left = BinaryOp("AND", left, self._parse_unary())
        return left

    def _parse_unary(self) -> Expression:
        if self._peek() == "NOT":
            self._take()
            return Not(self._parse_unary())
        return self._parse_primary()

    def _parse_primary(self) -> Expression:
        token = self._take()
        if token == "(":
            inner = self._parse_or()
            if self._peek() != ")":
                raise PlcSyntaxError(self.line, "missing closing parenthesis")
            self._take()
            return inner
        if token in ("0", "1"):
            return Literal(token == "1")
        if token in _KEYWORDS:
            raise PlcSyntaxError(
                self.line, f"{token} cannot be used as a value"
            )
        if _NAME_RE.fullmatch(token):
            return Reference(token, self.line)
        raise PlcSyntaxError(self.line, f"unexpected {token!r}")


def _tokenize_expression(text: str, line: int) -> list[str]:
    """Split an expression into tokens, upper-casing operators."""
    tokens: list[str] = []
    position = 0
    while position < len(text):
        if text[position].isspace():
            position += 1
            continue
        match = _TOKEN_RE.match(text, position)
        if match is None:
            raise PlcSyntaxError(line, f"cannot read {text[position]!r}")
        token = match.group(1)
        position = match.end()
        upper = token.upper()
        tokens.append(upper if upper in _KEYWORDS else token)
    return tokens


def _expand_declaration(parts: list[str], line: int) -> list[str]:
    """Expand ``A .. L`` and ``NAME_0..3`` ranges in a declaration."""
    joined = " ".join(parts)
    # Normalise the tight form so both spellings take the same path.
    joined = re.sub(r"\s*\.\.\s*", " .. ", joined)
    tokens = joined.split()

    names: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token == "..":
            if not names or index + 1 >= len(tokens):
                raise PlcSyntaxError(line, "range needs a start and an end")
            names.pop()
            start = tokens[index - 1]
            end = tokens[index + 1]
            names.extend(_expand_range(start, end, line))
            index += 2
            continue
        names.append(token)
        index += 1

    for name in names:
        if not _NAME_RE.fullmatch(name):
            raise PlcSyntaxError(line, f"{name!r} is not a valid name")
    return names


def _expand_range(start: str, end: str, line: int) -> list[str]:
    """Expand one ``start .. end`` pair over its trailing run.

    ``end`` may repeat the whole name (``OCC_A .. OCC_L``) or give only
    the differing tail (``SUG_SPEED_0 .. 3``).
    """
    match = re.fullmatch(r"(.*?)([A-Za-z]|\d+)", start)
    if match is None:
        raise PlcSyntaxError(line, f"{start!r} cannot start a range")
    prefix, first = match.group(1), match.group(2)

    tail = end[len(prefix):] if end.startswith(prefix) else end
    if not tail:
        raise PlcSyntaxError(line, f"{end!r} cannot end a range")

    if first.isdigit() and tail.isdigit():
        low, high = int(first), int(tail)
        if high < low:
            raise PlcSyntaxError(line, f"range {start}..{end} runs backwards")
        return [f"{prefix}{value}" for value in range(low, high + 1)]

    # Letters keep their case, and both ends must be the same case: the
    # language is shared with the HW variant, which reads it the same
    # way.
    if (
        len(first) == 1 and len(tail) == 1
        and first.isalpha() and tail.isalpha()
        and first.isupper() == tail.isupper()
    ):
        low, high = ord(first), ord(tail)
        if high < low:
            raise PlcSyntaxError(line, f"range {start}..{end} runs backwards")
        return [f"{prefix}{chr(value)}" for value in range(low, high + 1)]

    raise PlcSyntaxError(
        line, f"range {start}..{end} is not letters or digits")


def compile_program(source: str) -> Program:
    """Compile PLC source, collecting every diagnostic it produces.

    Parsing continues past a bad line so the programmer sees all the
    errors at once. Reading a name that is neither a declared input nor
    assigned on an earlier line is reported here, statically, so it is
    caught whatever the inputs happen to be. A program with any
    diagnostic, warning or error, must not be committed
    (``blocks_commit``); a program with any error-severity diagnostic
    must
    not be committed; ``has_errors`` reports that.
    """
    inputs: list[str] = []
    outputs: list[str] = []
    assignments: list[tuple[str, Expression, int]] = []
    postfix: list[tuple[str, tuple[Instruction, ...]]] = []
    diagnostics: list[Diagnostic] = []
    assigned: set[str] = set()
    read_unknown: set[str] = set()
    declared_at: dict[str, int] = {}

    for number, raw_line in enumerate(source.splitlines(), start=1):
        text = raw_line.split("//", 1)[0].strip()
        if not text:
            continue

        try:
            head, _, rest = text.partition(" ")
            keyword = head.upper()

            if keyword in ("VAR_IN", "VAR_OUT"):
                names = _expand_declaration(rest.split(), number)
                if not names:
                    raise PlcSyntaxError(number, f"{keyword} declares nothing")
                target = inputs if keyword == "VAR_IN" else outputs
                for name in names:
                    if name in inputs or name in outputs:
                        diagnostics.append(
                            Diagnostic(
                                SEVERITY_WARNING,
                                number,
                                f"{name} is declared more than once",
                            )
                        )
                        continue
                    target.append(name)
                    declared_at[name] = number
                continue

            target_name, separator, expression_text = text.partition(":=")
            if not separator:
                raise PlcSyntaxError(
                    number, "statement is not a declaration or an assignment"
                )

            target_name = target_name.strip()
            if not _NAME_RE.fullmatch(target_name):
                raise PlcSyntaxError(
                    number, f"{target_name!r} is not a valid assignment target"
                )
            if target_name in inputs:
                raise PlcSyntaxError(
                    number, f"{target_name} is an input and cannot be assigned"
                )
            if target_name in assigned:
                diagnostics.append(
                    Diagnostic(
                        SEVERITY_WARNING,
                        number,
                        f"{target_name} is assigned more than once; "
                        "the last assignment in the scan wins",
                    )
                )
            if not expression_text.strip():
                raise PlcSyntaxError(number, "assignment has no expression")

            expression = _ExpressionParser(expression_text, number).parse()
            code = _postfix(expression_text, number)
            if expression.names() != {
                value for kind, value in code if kind == "load"
            }:
                raise PlcSyntaxError(
                    number, "the two channels read this differently"
                )
            for name in sorted(expression.names()):
                if name in inputs or name in assigned or name in read_unknown:
                    continue
                read_unknown.add(name)
                diagnostics.append(
                    Diagnostic(
                        SEVERITY_WARNING,
                        number,
                        f"{name} is read before it is assigned and is not "
                        "a VAR_IN; it reads as 0",
                    )
                )
            assignments.append((target_name, expression, number))
            postfix.append((target_name, code))
            assigned.add(target_name)

        except PlcSyntaxError as error:
            diagnostics.append(
                Diagnostic(SEVERITY_ERROR, error.line, error.message)
            )

    # One message however many, so a program that forgets a whole range
    # of outputs gets one line in the parser pane, not one per name.
    unassigned = [name for name in outputs if name not in assigned]
    if len(unassigned) == 1:
        diagnostics.append(
            Diagnostic(
                SEVERITY_WARNING,
                declared_at.get(unassigned[0], 0),
                f"output {unassigned[0]} is declared but never assigned; "
                "it will hold at 0",
            )
        )
    elif unassigned:
        shown = ", ".join(unassigned[:6])
        more = len(unassigned) - 6
        diagnostics.append(
            Diagnostic(
                SEVERITY_WARNING,
                declared_at.get(unassigned[0], 0),
                f"{len(unassigned)} outputs are declared but never "
                f"assigned ({shown}"
                + (f" and {more} more" if more > 0 else "")
                + "); they will hold at 0",
            )
        )

    return Program(
        source=source,
        inputs=tuple(inputs),
        outputs=tuple(outputs),
        assignments=tuple(assignments),
        diagnostics=tuple(diagnostics),
        declared_at=declared_at,
        postfix=tuple(postfix),
    )


def blocks_commit(diagnostics: tuple[Diagnostic, ...]) -> bool:
    """Return whether any diagnostic, warning or error, blocks a commit.

    Every warning here describes a program that does something other
    than what it says: an output stuck at 0, an input read as 0, an
    assignment silently overridden. On a vital controller that is not
    a style issue, so none of them may reach the track.
    """
    return bool(diagnostics)


def has_errors(diagnostics: tuple[Diagnostic, ...]) -> bool:
    """Return whether any diagnostic blocks a commit."""
    return any(item.severity == SEVERITY_ERROR for item in diagnostics)


# --- program checksums ------------------------------------------------

#: The fewest hex digits of a SHA-256 an expected checksum may give: the
#: 12 of the fingerprint every report and window shows.
CHECKSUM_MIN_DIGITS = 12
_HEX = re.compile(r"[0-9a-f]{12,64}")


def source_checksum(source: str) -> str:
    """The SHA-256 of a program's source text, as 64 hex digits.

    Both Track Controllers compute it the same way, over the UTF-8 text,
    and show its first 12 digits as the program's fingerprint.
    """
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def checksum_problem(source: str, expected: str) -> str:
    """Why ``source`` does not have the checksum ``expected``, or "".

    ``expected`` is the sender's SHA-256 of the program, whole or its
    first
    12 or more hex digits. A program that arrives changed, by a fault on
    the way or an edit after it was run or approved, does not match, and
    must not be installed.
    """
    wanted = expected.strip().lower()
    if not _HEX.fullmatch(wanted):
        return (
            f"the expected checksum {expected!r} is not {CHECKSUM_MIN_DIGITS}"
            " to 64 hex digits of a SHA-256"
        )
    found = source_checksum(source)
    if not found.startswith(wanted):
        return (
            f"checksum mismatch: expected {wanted[:CHECKSUM_MIN_DIGITS]}, "
            f"received {found[:CHECKSUM_MIN_DIGITS]}; this is not the program "
            "that was checked"
        )
    return ""
