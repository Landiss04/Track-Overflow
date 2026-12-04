**Target:** truth/decisions/track-controller-wayside-cut.md
**Action:** create
**Proposed by:** Claude Code on Track-Ctrl-SW
**Provenance:** asserted by Harry Tye 2026-12-04 in chat: both variants use one cut, which keeps each switch's points and legs in one wayside where possible. The Red cut is the hardware variant's; the Green cut is from Kevin Schillinger's prototype of 2026-11-13.

---

# track-controller-wayside-cut

**Status:** current
**Owner:** Harry Tye
**Provenance:** asserted by Harry Tye 2026-12-04
**Aliases:** wayside territories, wayside cut, line division
**Last updated:** 2026-12-04

## Decision

Both Track Controller variants divide the lines into the same waysides:

| Line | Wayside 1 | Wayside 2 | Wayside 3 |
|---|---|---|---|
| Green | 1–50, 145–150 | 51–101 | 102–144 |
| Red | 1–24, 73–76 | 25–45, 67–72 | 46–66 |

## Why

A switch's points and legs lie in one wayside, so one PLC program sees every block that
matters to it. The exception is Red switch 27, whose reverse leg, 76, is in wayside 1.
