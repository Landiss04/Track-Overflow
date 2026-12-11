"""The vital code attached to the end of every PLC program.

The PLC program is written by a programmer and is therefore not trusted
to be safe. Every decision the wayside makes is PLC code, so the vital
supervision is PLC code too: generated for each wayside from its own
territory and attached to the end of whatever program is committed. The
programmer's program runs first and writes its outputs (``AUTH_n``,
``CMD_n_b``, ``SW_s``, ``SIG_s_*``, ``XING_c``). The vital code then
reads those and
the inputs, and writes the final outputs, each prefixed ``OUT_``. Only
the final outputs leave the wayside.

The vital code can only make an output *more* restrictive: it drops an
``AUTH`` to 0, a signal to red and arms a crossing. It never does the
reverse, which is what "vital" means here, and why a wrong program
produces a stopped railway rather than a collision.

The rules, as PLC code:

- a block the CTC closed gets no authority (``OUT_AUTH_n = 0``);
- nor does a train with a block it could move into occupied; at points
  only the leg the switch reports set counts;
- a switch that is not where it was commanded stops its points block and
  its listed block;
- a switch follows the CTC Office's maintenance command if there is one,
  else the programmer's hand-set position, else the program;
- a switch with a train on its points block stays where it actually is;
  so does one with a train on its listed block, unless that train is
  commanded speed 0;
- a signal showing no aspect or several, or with its switch moving, or
  its listed or points block occupied or closed, is red;
- a train on a crossing or beside it arms it;
- a yellow signal halves its block's speed (``OUT_HALF_n = 1``);
- a speed over the block's posted limit is clamped to it.

A user program sets each block's speed: it reads the CTC Office's as
``SPD_n_b`` (whole m/s, least significant bit first) and writes its own
as ``CMD_n_b``. The vital code clamps that to the block's posted limit,
by a comparison written out in Boolean code for each block, and it
leaves as
``OUT_CMD_n_b``. A program never sets an authority, only whether the CTC
Office's passes (``AUTH_n``). The OS then sends that speed (halved
where ``OUT_HALF_n`` is set) and the CTC Office's authority, or 0.
Zero speed for zero authority is still the CTC Office's (truth
``suggested-speed-stops-within-authority``).

This module also turns a scan into the overrides the Program tab shows,
by comparing the program's outputs with the vital code's. That is for
display only and decides nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from track_ctrl.layout import Block, ControllerConfig

#: Aspect order, most restrictive first.
ASPECTS: tuple[str, ...] = ("RED", "YELLOW", "GREEN", "SUPER GREEN")

#: Prefix of the final outputs the vital code writes.
OUT = "OUT_"

#: Blocks named in one override message before the rest are counted.
_NAMED_BLOCKS = 6


#: Bits of a speed, as on the hardware variant: 0 to 31 m/s.
SPEED_BITS = 5


def speed_bit(block_id: str, bit: int) -> str:
    """Name of one bit of a block's suggested speed, least significant
    first."""
    return f"SPD_{block_id}_{bit}"


def command_bit(block_id: str, bit: int) -> str:
    """Name of one bit of the speed a program sets for a block, least
    significant first."""
    return f"CMD_{block_id}_{bit}"


def _greater_than(n: str, limit: int) -> str:
    """PLC expression: the speed set for block ``n`` exceeds ``limit``.
    """
    return greater_than_bits(
        [command_bit(n, i) for i in range(SPEED_BITS)], limit)


def greater_than_bits(bits: Sequence[str], limit: int) -> str:
    """PLC expression: the whole number in ``bits`` (least significant
    first) exceeds ``limit``.

    Compares from the most significant bit down: the number is greater
    at
    the first bit where it is 1 and the limit is 0, provided every bit
    above it matches.
    """
    width = len(bits)
    terms: list[str] = []
    for i in range(width - 1, -1, -1):
        if (limit >> i) & 1:
            continue
        factors = [bits[i]]
        for j in range(width - 1, i, -1):
            factors.append(bits[j] if (limit >> j) & 1 else f"NOT {bits[j]}")
        terms.append("(" + " AND ".join(factors) + ")")
    return " OR ".join(terms) if terms else "0"


@dataclass(frozen=True)
class VitalOverride:
    """One place the vital code changed the program's output."""

    rule: str
    signal: str
    message: str

    def format(self) -> str:
        """Render as a single terminal line."""
        return f"VITAL  {self.rule}  {self.signal}: {self.message}"


# --- the vital code ---------------------------------------------------

def _any(names: Sequence[str]) -> str:
    return " OR ".join(names) if names else "0"


def vital_source(config: ControllerConfig, blocks: Sequence[Block]) -> str:
    """Write the vital code for one wayside, from its own territory."""
    numbers = [block.block_id for block in blocks]
    shared = list(config.neighbour_blocks)
    lines = [
        f"// Vital code for {config.controller_id}: attached to the end of",
        "// every program. Reads the program's outputs, writes OUT_*.",
        "",
        "VAR_IN   " + " ".join(f"OCC_{n}" for n in numbers + shared),
        "VAR_IN   " + " ".join(f"CLOSED_{n}" for n in numbers + shared),
        "VAR_IN   " + " ".join(f"AUTH_{n}" for n in numbers),
        "VAR_OUT  " + " ".join(f"{OUT}AUTH_{n}" for n in numbers),
    ]
    for n in numbers:
        names = [command_bit(n, b) for b in range(SPEED_BITS)]
        lines.append("VAR_IN   " + " ".join(names))
        lines.append("VAR_OUT  " + " ".join(OUT + name for name in names))
    for s in config.switches:
        lines.append(
            f"VAR_IN   SW_{s} SWREV_{s} CTCSW_{s} CTCREV_{s} "
            f"HAND_{s} HANDREV_{s}"
        )
        lines.append(f"VAR_OUT  {OUT}SW_{s}")
    for s in config.signals:
        aspects = config.aspect_outputs(s)
        lines.append("VAR_IN   " + " ".join(aspects))
        lines.append("VAR_OUT  " + " ".join(OUT + name for name in aspects))
        lines.append(f"VAR_OUT  {OUT}HALF_{s}")
    for c in config.crossings:
        lines.append(f"VAR_IN   {config.crossing_output(c)}")
        lines.append(f"VAR_OUT  {OUT}{config.crossing_output(c)}")

    # A switch, its signal and a crossing are each named by the block
    # they stand on, so an id is also that block.
    moving: dict[str, list[str]] = {}
    for s in config.switches:
        lock = _lock_terms(config, s)
        lines += [
            "",
            f"// Switch {s}: the CTC Office's command, else the hand-set",
            "// position, else the program. Under a train on its points",
            "// block it stays where it is; under one on its listed block",
            "// too, unless that train is commanded speed 0 (no authority,",
            "// closed, or no speed).",
            f"V_LOCK_{s} := {' OR '.join(term for _, term in lock)}",
            f"V_REQ_{s} := (CTCSW_{s} AND CTCREV_{s}) OR "
            f"(NOT CTCSW_{s} AND HAND_{s} AND HANDREV_{s}) OR "
            f"(NOT CTCSW_{s} AND NOT HAND_{s} AND SW_{s})",
            f"{OUT}SW_{s} := (V_LOCK_{s} AND SWREV_{s}) OR "
            f"(NOT V_LOCK_{s} AND V_REQ_{s})",
            f"V_MOV_{s} := {OUT}SW_{s} XOR SWREV_{s}",
        ]
        for b in _switch_blocks(config, s):
            moving.setdefault(b, []).append(f"V_MOV_{s}")

    for s in config.signals:
        b = s
        r, y, g, sg = config.aspect_outputs(s)
        pairs = " OR ".join(
            f"({p} AND {q})"
            for i, p in enumerate((r, y, g, sg))
            for q in (r, y, g, sg)[i + 1:]
        )
        clear = " AND ".join(
            f"NOT {name}_{each}" for each in _switch_blocks(config, s)
            for name in ("OCC", "CLOSED")
        )
        lines += [
            "",
            f"// Signal {s}: exactly one aspect, and red while its switch",
            "// moves or its listed or points block is occupied or closed.",
            f"V_ONE_{s} := ({r} XOR {y} XOR {g} XOR {sg}) AND NOT ({pairs})",
            f"V_OK_{s} := V_ONE_{s} AND {clear} AND NOT V_MOV_{s}",
            f"{OUT}{r} := NOT V_OK_{s} OR {r}",
            f"{OUT}{y} := V_OK_{s} AND {y}",
            f"{OUT}{g} := V_OK_{s} AND {g}",
            f"{OUT}{sg} := V_OK_{s} AND {sg}",
            f"{OUT}HALF_{b} := {OUT}{y}",
        ]

    for c in config.crossings:
        near = config.crossing_approach(c)
        out = config.crossing_output(c)
        lines += [
            "",
            f"// Crossing {c}: armed while a train is on its approach.",
            f"{OUT}{out} := {out} OR "
            + _any([f"OCC_{n}" for n in near]),
        ]

    lines += [
        "",
        "// Authority: none into a closed block or over a moving switch, nor",
        "// for a train with a block it could move into occupied.",
    ]
    for n in numbers:
        held = [f"CLOSED_{n}"]
        ahead = _ahead_terms(config, n)
        if ahead:
            lines.append(f"V_NEXT_{n} := OCC_{n} AND ({_any(ahead)})")
            held.append(f"V_NEXT_{n}")
        held += moving.get(n, [])
        lines.append(f"{OUT}AUTH_{n} := AUTH_{n} AND NOT ({_any(held)})")

    lines += [
        "", "// Speed: the program's, clamped to the block's posted limit."]
    for block in blocks:
        n, limit = block.block_id, block.whole_speed_limit_mps
        lines.append(f"V_GT_{n} := {_greater_than(n, limit)}")
        for k in range(SPEED_BITS):
            bit = command_bit(n, k)
            if (limit >> k) & 1:
                lines.append(f"{OUT}{bit} := V_GT_{n} OR {bit}")
            else:
                lines.append(f"{OUT}{bit} := NOT V_GT_{n} AND {bit}")
    return "\n".join(lines) + "\n"


# --- what the vital code changed, for display -------------------------

def _switch_blocks(config: ControllerConfig, switch: str) -> tuple[str, ...]:
    """A switch's listed block and, where it is another one this wayside
    reads, its points block."""
    point = config.switches[switch][0]
    if point == switch or not config.reads(point):
        return (switch,)
    return (switch, point)


def _ahead_terms(config: ControllerConfig, block_id: str) -> list[str]:
    """What is occupied among the blocks a train in ``block_id`` could
    move into. At points, only the leg the switch reports set counts."""
    legs: dict[str, str] = {}
    for switch, (point, normal_end, reverse_end) in config.switches.items():
        if point == block_id:
            legs[normal_end] = f"NOT SWREV_{switch}"
            legs[reverse_end] = f"SWREV_{switch}"
    return [
        f"({legs[after]} AND OCC_{after})" if after in legs else f"OCC_{after}"
        for after in config.next_blocks(block_id) if config.reads(after)
    ]


def _lock_terms(
    config: ControllerConfig, switch: str
) -> list[tuple[str, str]]:
    """``(block, expression)`` for each block whose train locks a
    switch.

    A train on the points block always locks it. Where the switch is
    listed on a different block, a train there locks it too, unless it
    is
    commanded speed 0: the program withholds its authority, the block is
    closed, or the speed the program sets is 0. A train held there does
    not move onto the points, so the switch may be set for another
    train.
    """
    point = config.switches[switch][0]
    if len(_switch_blocks(config, switch)) == 1:
        return [(switch, f"OCC_{switch}")]
    speed = " OR ".join(command_bit(switch, b) for b in range(SPEED_BITS))
    stopped = f"NOT AUTH_{switch} OR CLOSED_{switch} OR NOT ({speed})"
    return [
        (point, f"OCC_{point}"),
        (switch, f"(OCC_{switch} AND NOT ({stopped}))"),
    ]


def _blocks_text(names: Sequence[str]) -> str:
    """Name a few and count the rest, for one-line messages."""
    shown = ", ".join(names[:_NAMED_BLOCKS])
    extra = len(names) - _NAMED_BLOCKS
    return f"{shown} and {extra} more" if extra > 0 else shown


def report_overrides(
    config: ControllerConfig,
    blocks: Sequence[Block],
    values: Mapping[str, bool],
    suggested: Sequence[str],
) -> tuple[VitalOverride, ...]:
    """Say where the vital code's outputs differ from the program's.

    ``values`` is everything the vital code's scan saw and wrote: the
    inputs, the program's outputs and the final ``OUT_`` values.
    ``suggested`` lists the blocks the CTC suggested something for.
    """
    def on(name: str) -> bool:
        return bool(values.get(name, False))

    found: list[VitalOverride] = []
    by_rule: dict[str, list[str]] = {}

    for s in config.switches:
        if on(f"CTCSW_{s}"):
            if on(f"CTCREV_{s}") != on(f"SW_{s}"):
                found.append(VitalOverride(
                    "ctc_switch_command", f"SW_{s}",
                    "maintenance mode: the CTC Office's command is obeyed, "
                    "the program's output ignored"))
        elif on(f"HAND_{s}"):
            found.append(VitalOverride(
                "manual_switch", f"SW_{s}",
                "held by the programmer in maintenance mode, program "
                "output ignored"))
        if on(f"V_LOCK_{s}") and on(f"V_REQ_{s}") != on(f"{OUT}SW_{s}"):
            held = _lock_terms(config, s)
            found.append(VitalOverride(
                "switch_locked_under_train", f"SW_{s}",
                f"block {' or '.join(b for b, _ in held)} is occupied; "
                "the switch is locked and will not move"))

    for s in config.signals:
        aspects = config.aspect_outputs(s)
        if not on(f"V_ONE_{s}"):
            lit = [a for a, name in zip(ASPECTS, aspects) if on(name)]
            found.append(VitalOverride(
                "signal_aspect", f"SIG_{s}",
                "no aspect lit; signal would be dark" if not lit
                else f"{len(lit)} aspects lit at once ({', '.join(lit)})"))
        elif not on(f"V_OK_{s}") and not on(aspects[0]):
            found.append(VitalOverride(
                "signal_protects_block", f"SIG_{s}",
                f"block {' or '.join(_switch_blocks(config, s))} is occupied "
                "or closed, or the switch is moving; dropped to RED"))

    for c in config.crossings:
        out = config.crossing_output(c)
        if on(f"{OUT}{out}") and not on(out):
            found.append(VitalOverride(
                "crossing_armed", f"XING_{c}",
                "a train is on the approach; gates forced down"))

    moving_blocks = {
        b for s in config.switches if on(f"V_MOV_{s}")
        for b in _switch_blocks(config, s)
    }
    for block in blocks:
        n = block.block_id
        if n not in suggested:
            continue
        if on(f"AUTH_{n}") and not on(f"{OUT}AUTH_{n}"):
            rule = (
                "closed_block" if on(f"CLOSED_{n}")
                else "switch_moving" if n in moving_blocks
                else "next_block_occupied"
            )
            by_rule.setdefault(rule, []).append(n)
        if on(f"{OUT}AUTH_{n}") and on(f"V_GT_{n}"):
            by_rule.setdefault("speed_clamped", []).append(n)
        if on(f"{OUT}AUTH_{n}") and on(f"{OUT}HALF_{n}"):
            by_rule.setdefault("aspect_speed_cap", []).append(n)

    text = {
        "closed_block": "closed by the CTC Office; speed and authority "
                        "zeroed",
        "switch_moving": "hold a switch that is not where it was "
                         "commanded; speed and authority zeroed",
        "next_block_occupied": "hold a train whose next block is occupied; "
                               "speed and authority zeroed",
        "aspect_speed_cap": "show yellow; speed halved (rounded down)",
        "speed_clamped": "set over the posted limit; speed clamped "
                         "to it",
    }
    for rule, names in by_rule.items():
        found.append(VitalOverride(
            rule, "TRACK_CIRCUIT",
            f"block(s) {_blocks_text(names)} {text[rule]}"))
    return tuple(found)
