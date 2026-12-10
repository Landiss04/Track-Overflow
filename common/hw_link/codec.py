"""Lossless display snapshots with a fixed dataclass allowlist; no
pickle.
"""

from __future__ import annotations

import base64
import binascii
import dataclasses
import functools
import itertools
import json
import operator
import zlib
from typing import Any


def pack(value: Any) -> Any:
    """Encode frozen Track boundary values, including dataclass map
    keys.
    """
    if dataclasses.is_dataclass(value):
        return {
            "$type": type(value).__name__,
            "fields": {
                f.name: pack(getattr(value, f.name))
                for f in dataclasses.fields(value)
            },
        }
    if isinstance(value, dict) or hasattr(value, "items"):
        return {"$map": [[pack(k), pack(v)] for k, v in value.items()]}
    if isinstance(value, (tuple, list, set, frozenset)):
        return {
            "$sequence": type(value).__name__,
            "items": [pack(v) for v in value],
        }
    return value


def unpack(value: Any) -> Any:
    """Decode only known Track boundary dataclasses."""
    if not isinstance(value, dict):
        return value
    if "$type" in value:
        cls = _allowed().get(value["$type"])
        if cls is None:
            raise ValueError("unknown display type")
        return cls(**{k: unpack(v) for k, v in value["fields"].items()})
    if "$map" in value:
        return {unpack(k): unpack(v) for k, v in value["$map"]}
    if "$sequence" in value:
        sequence_type = {
            "tuple": tuple,
            "list": list,
            "set": set,
            "frozenset": frozenset,
        }[value["$sequence"]]
        return sequence_type(unpack(v) for v in value["items"])
    return {k: unpack(v) for k, v in value.items()}


@functools.cache
def _allowed() -> dict[str, type]:
    # The allowlist, built once rather than for every node.
    from track_ctrl_hw import interface

    return {
        name: cls
        for name, cls in vars(interface).items()
        if isinstance(cls, type) and dataclasses.is_dataclass(cls)
    }


# -- CTC reports
# ---------------------------------------------------------
#
# A Track Controller step reports every block of every wayside to the
# CTC
# Office, each with its full identity, though almost nothing in it
# changes
# from one tick to the next: six waysides were 35 KB a tick, 93% of the
# reply, and cost the Pi's USB write and the host's decode a ms or more.
# On
# the link only, each wayside's block list is sent as columns, runs of
# equal
# values counted. Each reply stands alone, so the reply cache, the
# journal and
# a resend are not affected, and the harness gets back the same dicts.

_COLUMNS = "$columns"
_BLOCK = (
    "block",
    "occupied",
    "switch_position",
    "crossing_active",
    "signal_aspect",
)
_IDENTITY = ("line", "section", "block_id")
_BLOCK_SHAPE = {frozenset(_BLOCK)}
_IDENTITY_SHAPE = {frozenset(_IDENTITY)}
_RUN_COLUMNS = (
    "line",
    "section",
    "occupied",
    "switch_position",
    "crossing_active",
    "signal_aspect",
)
_RUN_GETTERS = tuple((name, operator.itemgetter(name))
                     for name in _RUN_COLUMNS)
_get_block = operator.itemgetter("block")
_get_block_id = operator.itemgetter("block_id")
_SCALARS = {str, bool, int, float, type(None)}
_NUMBERS = {bool, int, float}


def compact_reports(outputs: Any) -> Any:
    """Return ``outputs`` with each CTC report's blocks as columns.

    A wayside whose blocks are not in the usual shape is left as it is,
    so nothing is ever lost; ``expand_reports`` undoes this exactly.
    """
    reports = outputs.get("ctc_reports") if isinstance(outputs, dict) else None
    if not isinstance(reports, list):
        return outputs
    packed = []
    for report in reports:
        columns = (
            _to_columns(report.get("blocks"))
            if isinstance(report, dict)
            else None
        )
        packed.append(
            report if columns is None else {**report, "blocks": columns}
        )
    return {**outputs, "ctc_reports": packed}


def expand_reports(outputs: Any) -> Any:
    """Undo ``compact_reports``.

    Raises:
        ValueError: If a column list is damaged or does not add up.
    """
    reports = outputs.get("ctc_reports") if isinstance(outputs, dict) else None
    if not isinstance(reports, list):
        return outputs
    unpacked = []
    for report in reports:
        blocks = report.get("blocks") if isinstance(report, dict) else None
        if isinstance(blocks, dict) and blocks.get(_COLUMNS) == 1:
            report = {**report, "blocks": _from_columns(blocks)}
        unpacked.append(report)
    return {**outputs, "ctc_reports": unpacked}


def _to_columns(blocks: Any) -> dict[str, Any] | None:
    # Built from C-level passes over the list: this runs every tick on
    # the Pi.
    if not isinstance(blocks, list) or not blocks:
        return None
    try:
        if set(map(frozenset, blocks)) != _BLOCK_SHAPE:
            return None
        ids = list(map(_get_block, blocks))
        if set(map(frozenset, ids)) != _IDENTITY_SHAPE:
            return None
        columns: dict[str, Any] = {_COLUMNS: 1, "n": len(blocks)}
        for name, getter in _RUN_GETTERS:
            values = list(map(getter, ids if name in _IDENTITY else blocks))
            runs = _runs(values)
            if runs is None:
                return None
            columns[name] = runs
        columns["block_id"] = list(map(_get_block_id, ids))
    except (TypeError, KeyError):
        return None
    if not all(type(v) is str for v in columns["block_id"]):
        return None
    return columns


def _from_columns(columns: dict[str, Any]) -> list[dict[str, Any]]:
    count = columns["n"]
    expanded = {name: _unruns(columns[name], count) for name in _RUN_COLUMNS}
    ids = columns["block_id"]
    if not isinstance(ids, list) or len(ids) != count:
        raise ValueError("block id column does not match the block count")
    return [
        {
            "block": {
                "line": expanded["line"][i],
                "section": expanded["section"][i],
                "block_id": ids[i],
            },
            "occupied": expanded["occupied"][i],
            "switch_position": expanded["switch_position"][i],
            "crossing_active": expanded["crossing_active"][i],
            "signal_aspect": expanded["signal_aspect"][i],
        }
        for i in range(count)
    ]


def _runs(values: list[Any]) -> list[list[Any]] | None:
    """Count runs of equal values, or None if the values cannot be
    trusted.

    Equality is what joins a run, and a True equals a 1 and a 1 equals a
    1.0, so a column that mixes those types is not compacted. A value
    that is not a plain scalar is not either.
    """
    kinds = set(map(type, values))
    if not kinds <= _SCALARS or len(kinds & _NUMBERS) > 1:
        return None
    return [
        [key, len(list(group))] for key, group in itertools.groupby(values)
    ]


def _unruns(runs: Any, count: int) -> list[Any]:
    values: list[Any] = []
    for value, length in runs:
        if type(length) is not int or length < 1:
            raise ValueError("bad run length")
        values.extend([value] * length)
    if len(values) != count:
        raise ValueError("runs do not add up to the block count")
    return values


# -- Track VIEW
# ----------------------------------------------------------
#
# A VIEW part is a wayside's whole definition and report, 26 KB of text
# that
# is almost all repeats and is sent five times a second a wayside. On
# the
# link only, its snapshot goes as zlib-compressed JSON (13 times smaller
# for
# a few hundredths of a ms), which the relay opens before anything reads
# it.

_VIEW_LIMIT = 16_000_000  # bytes a compressed snapshot may open to


def compress_view(view: Any) -> Any:
    """Return ``view`` with its snapshot as compressed text."""
    if not isinstance(view, dict) or "snapshot" not in view:
        return view
    text = json.dumps(
        view["snapshot"],
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    packed = base64.b64encode(zlib.compress(text.encode("utf-8"), 1))
    return {
        ("snapshot_z" if key == "snapshot" else key): (
            packed.decode("ascii") if key == "snapshot" else value
        )
        for key, value in view.items()
    }


def expand_view(view: Any) -> Any:
    """Undo ``compress_view``.

    Raises:
        ValueError: If the text is damaged or opens to more than it
        should.
    """
    if not isinstance(view, dict) or "snapshot_z" not in view:
        return view
    try:
        opener = zlib.decompressobj()
        raw = opener.decompress(
            base64.b64decode(view["snapshot_z"], validate=True), _VIEW_LIMIT
        )
        if opener.unconsumed_tail or not opener.eof:
            raise ValueError("compressed snapshot is cut off or too large")
        snapshot = json.loads(raw)
    except (
        zlib.error,
        TypeError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        binascii.Error,
    ) as error:
        raise ValueError(f"damaged compressed snapshot: {error}") from error
    return {
        ("snapshot" if key == "snapshot_z" else key): (
            snapshot if key == "snapshot_z" else value
        )
        for key, value in view.items()
    }
