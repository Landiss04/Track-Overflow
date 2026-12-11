**Target:** truth/decisions/track-controller-program-lifecycle.md
**Action:** create
**Proposed by:** Claude Code on Track-Ctrl-SW
**Provenance:** asserted by Harry Tye 2026-12-04 in chat, for both variants, with Braden Bosilovich's go-ahead to decide the conflicts between them (relayed by Harry Tye).

---

# track-controller-program-lifecycle

**Status:** current
**Owner:** Harry Tye
**Provenance:** asserted by Harry Tye 2026-12-04, with Braden Bosilovich's go-ahead for the hardware variant (relayed by Harry Tye)
**Aliases:** PLC program loading, commit gate, channel fault, dual channel, line hold
**Last updated:** 2026-12-04

## Decision

On both Track Controller variants:

- **A warning blocks a program** as an error does. An output of the wayside that the
  program does not drive is a warning.
- **Two channels.** Each scan evaluates the PLC twice, by two different
  implementations. If they disagree the wayside has a channel fault, which stays until a
  program is loaded on it again.
- **One wayside stops its whole line.** While any wayside of a line has no program or
  has a channel fault, no wayside of that line runs its program. Each sends speed 0 and
  authority 0, shows red signals, keeps its crossings active and leaves its switches
  where they are.
- **A reset drops the programs.** A person loads them again.
