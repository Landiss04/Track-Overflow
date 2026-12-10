**Target:** truth/decisions/track-controller-program-checksum.md
**Action:** create
**Proposed by:** Claude Code on Track-Ctrl-SW
**Provenance:** asserted by Harry Tye 2026-12-10 in chat ("add a checksum feature for committing and uploading new PLC programs so vitality is retained"), for both variants, with Braden Bosilovich's go-ahead to decide the conflicts between them (relayed by Harry Tye 2026-12-04). The rules below for how a mismatch is handled and for the approved set were written by Claude Code to carry out that request, and Harry Tye must confirm them before promotion.

---

# track-controller-program-checksum

**Status:** current
**Owner:** Harry Tye
**Provenance:** asserted by Harry Tye 2026-12-10, with Braden Bosilovich's go-ahead for the hardware variant (relayed by Harry Tye)
**Aliases:** program checksum, program fingerprint, upload check, approved programs, checksums.json
**Last updated:** 2026-12-10

## Context

A PLC program is vital: it decides authority, switches, signals and crossings. A program
that changes between being checked and being installed, whether in the window after it is
run, on the link to a Raspberry Pi, or in the shared program files, must never reach the
track.

## Decision

On both Track Controller variants:

- **A program's checksum is the SHA-256 of its UTF-8 source text.** Its first 12 hex digits
  are the fingerprint every report (`CtcReport.program`) and window shows.
- **A program is installed with the checksum it was checked with.** The sender gives the
  checksum of the program it ran, approved or uploaded, either whole or as at least its first
  12 hex digits. The wayside recomputes it over what it is about to install.
- **A mismatch refuses the program.** Nothing is installed and the program already running
  stays. The refusal names both checksums.
- **Commit in the window** sends the checksum of the text that ran clean.
- **Upload to a Pi** sends the checksum of what is sent. The checksum the Pi reports back
  must be the same one, or the upload is an error.
- **The shared programs are approved.** `programs/checksums.json` holds the SHA-256 of each of
  the six shared programs. `--load-starters` commits only a file that matches it, and sends
  that approved checksum. Only a person approves a change, with
  `python -m utils.starter_programs --approve`.

## Consequences

- A program damaged or edited between its check and the wayside is caught before it runs,
  and the line keeps the verified program it had.
- The approved set changes only by a deliberate step, which the reviewer sees in the diff of
  `programs/checksums.json`.
- A program written by hand in a window still needs only RUN then COMMIT. It need not be in
  the approved set.
