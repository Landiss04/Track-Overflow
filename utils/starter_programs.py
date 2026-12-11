"""The PLC programs ``--load-starters`` commits, the same on both
variants.

Both Track Controllers run every wayside, and agree only while they run
the same program on it. So in place of a programmer loading each by hand
(R44), tests and demonstrations take both variants' programs from the
one
shared set in ``programs/``: a file per wayside, for both lines
(``programs/README.md``). Which variant's outputs are used is set in
``config/waysides.json``, not by the program.

``programs/checksums.json`` holds the SHA-256 of each approved program.
A file that no longer matches it, changed by hand or damaged, is refused
here, and the approved checksum goes with the program to the wayside,
which recomputes it before installing (``load_program(..., checksum)``).
After a deliberate change, approve the new programs::

    python -m utils.starter_programs --approve

and ``--check`` reports any that differ.
"""

from __future__ import annotations

__all__ = [
    "MANIFEST",
    "ProgramChecksumError",
    "approve",
    "approved_checksum",
    "check",
    "program_path",
    "starter_program",
]

import argparse
import hashlib
import json
import sys
from pathlib import Path

# The repository, or a built executable's bundle, laid out the same.
_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
_LINES = ("Green", "Red")
_PLACES = (1, 2, 3)
#: The approved SHA-256 of each shared program, by wayside name.
MANIFEST = _ROOT / "programs" / "checksums.json"


class ProgramChecksumError(ValueError):
    """A shared program is not the approved one, or has no approval."""


def program_path(line: str, number: int) -> Path:
    """Return the path of one wayside's shared program.

    Args:
        line: ``Green`` or ``Red``.
        number: The wayside's place on its line, from 1.

    Raises:
        KeyError: If there is no such line.
    """
    if line not in _LINES:
        raise KeyError(line)
    return _ROOT / "programs" / line.lower() / f"{line.lower()}-{number}.plc"


def _checksum(source: str) -> str:
    # The same as both Track Controllers': the UTF-8 text's SHA-256.
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def _manifest() -> dict[str, dict[str, str]]:
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ProgramChecksumError(
            f"cannot read the approved checksums {MANIFEST.name}: {error}"
        ) from error
    if not isinstance(data, dict):
        raise ProgramChecksumError(f"{MANIFEST.name} is not a JSON object")
    return data


def approved_checksum(line: str, number: int) -> str:
    """Return the approved SHA-256 of one wayside's shared program.

    Raises:
        KeyError: If there is no such line.
        ProgramChecksumError: If the wayside has no approved checksum.
    """
    program_path(line, number)
    entry = _manifest().get(f"{line}-{number}")
    digest = entry.get("sha256") if isinstance(entry, dict) else None
    if not isinstance(digest, str) or len(digest) != 64:
        raise ProgramChecksumError(
            f"{line}-{number} has no approved checksum in {MANIFEST.name}"
        )
    return digest


def starter_program(line: str, number: int) -> tuple[str, str]:
    """Return the source and file name of one wayside's program.

    Only the approved program is returned: its SHA-256 must be the one
    in
    ``programs/checksums.json``.

    Args:
        line: ``Green`` or ``Red``.
        number: The wayside's place on its line, from 1.

    Raises:
        KeyError: If there is no such line.
        OSError: If the file cannot be read.
        ProgramChecksumError: If the file is not the approved program.
    """
    path = program_path(line, number)
    source = path.read_text(encoding="utf-8")
    expected = approved_checksum(line, number)
    found = _checksum(source)
    if found != expected:
        raise ProgramChecksumError(
            f"{path.name} is not the approved program for {line}-{number}: "
            f"its checksum is {found[:12]}, the approved one {expected[:12]}. "
            "If the change is intended, approve it with "
            "'python -m utils.starter_programs --approve'."
        )
    return source, path.name


def _places() -> list[tuple[str, int]]:
    return [(line, number) for line in _LINES for number in _PLACES]


def check() -> list[str]:
    """Every shared program that is not the approved one, as a message.
    """
    problems = []
    for line, number in _places():
        try:
            starter_program(line, number)
        except (OSError, ProgramChecksumError) as error:
            problems.append(str(error))
    return problems


def approve() -> dict[str, dict[str, str]]:
    """Record the current shared programs as the approved ones."""
    entries = {}
    for line, number in _places():
        path = program_path(line, number)
        entries[f"{line}-{number}"] = {
            "file": path.relative_to(MANIFEST.parent).as_posix(),
            "sha256": _checksum(path.read_text(encoding="utf-8")),
        }
    MANIFEST.write_text(
        json.dumps(entries, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return entries


def main(argv: list[str] | None = None) -> int:
    """Check, or approve, the shared programs' checksums."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--approve", action="store_true",
        help="record the current programs as the approved ones",
    )
    options = parser.parse_args(argv)
    if options.approve:
        for name, entry in approve().items():
            print(f"{name}  {entry['sha256'][:12]}  {entry['file']}")
        return 0
    problems = check()
    for problem in problems:
        print(problem)
    if not problems:
        print("All six programs are the approved ones.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
