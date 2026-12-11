"""Both Track Controllers run every wayside; each wayside's output is
one's.

The Track Controller SW and HW each run the whole Green and Red Lines,
on the same programs and the same inputs, and never talk to each other.
An
assignment fixed for the run says which of the two drives each wayside:

- ``combine`` keeps, for each wayside, the assigned variant's commands
  and its report to the CTC Office, and drops the other's.
- ``SyncCheck`` compares everything the two sent, before the mask, and
  says where they differ. It corrects neither: the assigned variant's
  output stands, and a person finds out why the other differs.

Both take the outputs in the SW variant's JSON form
(``hw_wayside_edges.sw_outputs`` converts the HW's).

The assignment is a JSON object naming every wayside of both lines once,
``{"Green-1": "SW", "Green-2": "HW", ...}`` (``config/waysides.json``).
"""

from __future__ import annotations

__all__ = [
    "DEFAULT_ASSIGNMENT", "SyncCheck", "VARIANTS", "WAYSIDES", "driven_by",
    "assignment_text", "combine", "load_assignment", "validate_assignment",
]

import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from common.harness.modules import TRACK_CONTROLLER_HW, TRACK_CONTROLLER_SW

#: The module behind each name a configuration file may use.
VARIANTS: Mapping[str, str] = {
    "SW": TRACK_CONTROLLER_SW,
    "HW": TRACK_CONTROLLER_HW,
}
_LABELS = {module: label for label, module in VARIANTS.items()}

#: Every wayside, in report order: its line, and its ID in each variant.
#: The two cut the lines the same; they only name the waysides
#: differently.
WAYSIDES: Mapping[str, tuple[str, Mapping[str, str]]] = {
    f"{line}-{number}": (line, {
        TRACK_CONTROLLER_SW: f"{prefix}-0{number}",
        TRACK_CONTROLLER_HW: f"{line}-{number}",
    })
    for line, prefix in (("Green", "GTC"), ("Red", "RTC"))
    for number in (1, 2, 3)
}
_WAYSIDE_OF = {
    module: {ids[module]: name for name, (_, ids) in WAYSIDES.items()}
    for module in VARIANTS.values()
}

#: Who drives each wayside when no file says otherwise: the assignment
#: by
#: line the system had before (D021).
DEFAULT_ASSIGNMENT: Mapping[str, str] = {
    name: TRACK_CONTROLLER_SW if line == "Green" else TRACK_CONTROLLER_HW
    for name, (line, _) in WAYSIDES.items()
}


def driven_by(assignment: Mapping[str, str], module: str) -> list[str]:
    """Return the waysides ``module`` drives, in report order."""
    return [name for name in WAYSIDES if assignment[name] == module]


_COMMANDS = {
    "track_circuits": "speed and authority",
    "switch_commands": "switch",
    "crossing_commands": "crossing",
    "signal_commands": "signal",
}

#: Ticks the two must agree before a wayside's mismatch is over. Below
#: it,
#: one that comes and goes stays a single event.
AGREED_TICKS = 10
#: Most differences one event spells out.
MAX_SHOWN = 4

Event = tuple[str, str, str]
_HARNESS = "harness"
_NONE = "nothing"


# -- the configuration ------------------------------------------------


def validate_assignment(value: object, source: str) -> dict[str, str]:
    """Return the module that drives each wayside.

    Args:
        value: The decoded file: ``SW`` or ``HW`` for every wayside.
        source: What to call it in an error.

    Raises:
        ValueError: If it is not exactly one variant for each wayside.
    """
    if not isinstance(value, dict):
        raise ValueError(f"{source}: expected a JSON object of waysides")
    unknown = [name for name in value if name not in WAYSIDES]
    if unknown:
        raise ValueError(
            f"{source}: no such wayside: {', '.join(unknown)}; expected "
            f"{', '.join(WAYSIDES)}"
        )
    missing = [name for name in WAYSIDES if name not in value]
    if missing:
        raise ValueError(f"{source}: not assigned: {', '.join(missing)}")
    for name, variant in value.items():
        if not isinstance(variant, str) or variant not in VARIANTS:
            raise ValueError(
                f"{source}: {name} must be \"SW\" or \"HW\", got {variant!r}"
            )
    return {name: VARIANTS[value[name]] for name in WAYSIDES}


def load_assignment(path: Path) -> dict[str, str]:
    """Read a wayside configuration file.

    Raises:
        ValueError: If it cannot be read, or does not assign every
        wayside
            of both lines exactly once.
    """
    source = f"wayside config {path}"

    def once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        # JSON would let the last of two entries win in silence.
        names = [name for name, _ in pairs]
        twice = sorted({name for name in names if names.count(name) > 1})
        if twice:
            raise ValueError(
                f"{source}: assigned more than once: {', '.join(twice)}"
            )
        return dict(pairs)

    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise ValueError(f"cannot read {source}: {error}") from error
    try:
        value = json.loads(text, object_pairs_hook=once)
    except json.JSONDecodeError as error:
        raise ValueError(f"cannot read {source}: {error}") from error
    return validate_assignment(value, source)


def assignment_text(assignment: Mapping[str, str]) -> str:
    """Say who drives what: ``SW: Green-1, Green-2; HW: Red-1``."""
    return "; ".join(
        f"{label}: " + (", ".join(
            name for name in WAYSIDES if assignment[name] == module
        ) or "none")
        for label, module in VARIANTS.items()
    )


# -- the mask
# -----------------------------------------------------------


def _reports(
    module: str, outputs: Mapping[str, Any]
) -> dict[str, Mapping[str, Any]]:
    # One variant's reports by wayside. A wayside loaded under an ID of
    # its
    # own has no place in the assignment, and drives nothing.
    names = _WAYSIDE_OF[module]
    return {
        names[report["wayside_id"]]: report
        for report in outputs["ctc_reports"]
        if report["wayside_id"] in names
    }


def _key(block: Mapping[str, Any]) -> tuple[str, str]:
    return block["line"], block["block_id"]


def combine(
    outputs: Mapping[str, Mapping[str, Any]], assignment: Mapping[str, str]
) -> dict[str, Any]:
    """Return one Track Controller's outputs out of the two's.

    For each wayside, the commands for its blocks and its report are
    those of the variant assigned to it.

    A variant holds a whole line fail-safe while any of its waysides
    there is not ready, also one the other variant drives. So such a
    wayside is reported not ready too, or the CTC Office would send
    trains into a line that is half held. A wayside its variant has not
    loaded at all is reported not ready as well, with no blocks.

    Args:
        outputs: What each wired variant last sent, by module name.
        assignment: The module that drives each wayside.

    Raises:
        KeyError: If an output is missing.
    """
    reports = {
        module: _reports(module, sent) for module, sent in outputs.items()
    }
    kept = {
        name: reports[module][name] for name, module in assignment.items()
        if name in reports.get(module, {})
    }
    lines = {WAYSIDES[name][0] for name in kept}
    owner: dict[tuple[str, str], str] = {}
    combined = []
    for name, (line, ids) in WAYSIDES.items():
        # A line nobody reports is not ready by itself; one reported in
        # part would pass for ready without the rest.
        if line not in lines:
            continue
        module = assignment[name]
        report = kept.get(name) or {
            "wayside_id": ids[module], "line": line, "sent_at_s": 0.0,
            "ready": False, "blocks": [],
            "reason": f"not loaded on the {_LABELS[module]} Track Controller",
        }
        for entry in report["blocks"]:
            owner[_key(entry["block"])] = module
        if report["ready"]:
            reason = _held_elsewhere(name, reports, assignment)
            if reason:
                report = {**report, "ready": False, "reason": reason}
        combined.append(report)
    return {
        "track_model": {
            field: [
                entry
                for module, sent in outputs.items()
                for entry in sent["track_model"][field]
                if owner.get(_key(entry["block"])) == module
            ]
            for field in _COMMANDS
        },
        "ctc_reports": combined,
    }


def _held_elsewhere(
    name: str,
    reports: Mapping[str, Mapping[str, Mapping[str, Any]]],
    assignment: Mapping[str, str],
) -> str:
    # Why a variant that drives part of this wayside's line holds it,
    # told
    # at the wayside that variant is not ready on but does not drive.
    line = WAYSIDES[name][0]
    for module, mine in reports.items():
        drives = any(
            assignment[each] == module and WAYSIDES[each][0] == line
            for each in WAYSIDES
        )
        report = mine.get(name)
        if (drives and assignment[name] != module and report is not None
                and not report["ready"]):
            return (
                f"{report['reason'] or 'not ready'} on the "
                f"{_LABELS[module]} Track Controller, which drives "
                "another wayside of the line"
            )
    return ""


# -- the check
# ------------------------------------------------------------


class SyncCheck:
    """Compare the two variants' full outputs, tick by tick."""

    def __init__(self, assignment: Mapping[str, str]) -> None:
        """Start with nothing compared.

        Args:
            assignment: The module that drives each wayside.
        """
        self._assignment = assignment
        # What each wayside's mismatch has shown so far, and the ticks
        # in
        # a row it has agreed since.
        self._seen: dict[str, set[str]] = {}
        self._agreed: dict[str, int] = {}
        self._compared = False

    @property
    def compared(self) -> bool:
        """Whether both variants have ever replied to the same tick."""
        return self._compared

    @property
    def mismatched(self) -> tuple[str, ...]:
        """The waysides the two differ on now, in line order."""
        return tuple(name for name in WAYSIDES if name in self._seen)

    def compare(
        self, sw: Mapping[str, Any], hw: Mapping[str, Any]
    ) -> list[Event]:
        """Compare one tick's outputs.

        Args:
            sw: The SW variant's outputs.
            hw: The HW variant's, for the same tick.

        Returns:
            An event for each wayside where something new differs, and
            one
            for each that agrees again.
        """
        self._compared = True
        ours = _by_wayside(TRACK_CONTROLLER_SW, sw)
        theirs = _by_wayside(TRACK_CONTROLLER_HW, hw)
        # The hardware controller loads only the waysides it drives, so
        # one
        # it neither drives nor reports is not "not loaded": it is not
        # run.
        run = {
            name: (line, ids) for name, (line, ids) in WAYSIDES.items()
            if name in theirs
            or self._assignment[name] == TRACK_CONTROLLER_HW
        }
        if {n: ours.get(n) for n in run} == theirs and not self._seen:
            return []
        # While only one of them has started a line up, the other holds
        # it
        # fail-safe: that is the mismatch, and every block's follows
        # from it.
        starting = {
            line for name, (line, _) in run.items()
            if _ready(ours, name) != _ready(theirs, name)
        }
        events: list[Event] = []
        for name, (line, ids) in run.items():
            differ = _differences(
                ours.get(name), theirs.get(name), line in starting
            )
            if not differ:
                events += self._agree(name)
                continue
            self._agreed[name] = 0
            seen = self._seen.setdefault(name, set())
            new = [what for what in differ if what not in seen]
            if not new:
                continue
            seen.update(new)
            shown = "; ".join(
                f"{what}: SW {differ[what][0]}, HW {differ[what][1]}"
                for what in new[:MAX_SHOWN]
            )
            more = len(new) - MAX_SHOWN
            if more > 0:
                shown += f"; and {more} more"
            events.append((
                _HARNESS, "TRACK_CONTROLLERS_DIFFER",
                f"{line} Line, {name} ({ids[TRACK_CONTROLLER_SW]}), "
                f"{_LABELS[self._assignment[name]]} drives it: {shown}",
            ))
        return events

    def _agree(self, name: str) -> list[Event]:
        if name not in self._seen:
            return []
        self._agreed[name] += 1
        if self._agreed[name] < AGREED_TICKS:
            return []
        del self._seen[name], self._agreed[name]
        return [(_HARNESS, "TRACK_CONTROLLERS_AGREE", name)]


def _by_wayside(
    module: str, outputs: Mapping[str, Any]
) -> dict[str, dict[str, Any]]:
    # Each wayside's whole output, in a form that compares directly: the
    # commands and the report by block, with neither IDs nor sections.
    result = {}
    owner = {}
    for name, report in _reports(module, outputs).items():
        blocks = {}
        for entry in report["blocks"]:
            key = _key(entry["block"])
            blocks[key] = entry["value"]
            owner[key] = name
        result[name] = {
            "ready": report["ready"],
            "program": report.get("program", ""),
            "report": blocks,
            **{field: {} for field in _COMMANDS},
        }
    for field in _COMMANDS:
        for entry in outputs["track_model"][field]:
            key = _key(entry["block"])
            name = owner.get(key)
            if name is not None:
                result[name][field][key] = entry["value"]
    return result


def _ready(waysides: Mapping[str, Mapping[str, Any]], name: str) -> bool:
    return bool(waysides.get(name, {}).get("ready"))


def _differences(
    sw: Mapping[str, Any] | None, hw: Mapping[str, Any] | None,
    starting: bool,
) -> dict[str, tuple[str, str]]:
    # What differs on one wayside, and both values.
    if sw == hw:
        return {}
    if sw is None or hw is None:
        return {"database": (
            "loaded" if sw is not None else "not loaded",
            "loaded" if hw is not None else "not loaded",
        )}
    found: dict[str, tuple[str, str]] = {}
    if sw["program"] != hw["program"]:
        found["PLC program"] = (sw["program"] or "none",
                                hw["program"] or "none")
    if sw["ready"] != hw["ready"]:
        found["state"] = tuple(  # type: ignore[assignment]
            "ready" if each["ready"] else "not ready" for each in (sw, hw)
        )
    if starting:
        return found
    for field, what in (*_COMMANDS.items(), ("report", "report")):
        ours, theirs = sw[field], hw[field]
        if ours == theirs:
            continue
        for key in _in_order({*ours, *theirs}):
            mine, other = ours.get(key), theirs.get(key)
            if mine != other:
                found[f"block {key[1]} {what}"] = (_text(mine), _text(other))
    return found


def _in_order(keys: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    return sorted(keys, key=lambda key: (len(key[1]), key[1]))


def _text(value: Any) -> str:
    # One value as an event shows it.
    if value is None:
        return _NONE
    if isinstance(value, bool):
        return "active" if value else "inactive"
    if not isinstance(value, Mapping):
        return str(value)
    if "speed_mps" in value:
        return (f"{value['speed_mps']} m/s and "
                f"{value['authority_blocks']} block(s)")
    return ", ".join(f"{name} {each}" for name, each in value.items()
                     if each is not None)
