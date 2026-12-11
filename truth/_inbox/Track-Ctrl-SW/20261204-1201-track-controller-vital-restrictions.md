**Target:** truth/arbitration/track-controller-vital-restrictions.md
**Action:** create
**Proposed by:** Claude Code on Track-Ctrl-SW
**Provenance:** asserted by Harry Tye 2026-12-04 in chat: take the stricter of the two variants' rules, and the CTC Office's maintenance command always wins. Supersedes the unpromoted proposal `20261014-0950-track-controller-vital-restrictions.md`, and the sentence "the two variants' vital blocks may differ in detail" in the unpromoted `claude/quirky-fermi-sickg4/20261027-1836-track-controller-vital-plc-block.md`. Braden Bosilovich has not confirmed it for the hardware variant.

---

# track-controller-vital-restrictions

**Status:** current
**Owner:** Harry Tye
**Provenance:** asserted by Harry Tye 2026-12-04
**Aliases:** vital block, vital layer, vital code, vital supervisor
**Last updated:** 2026-12-04

## Rule

The software and hardware Track Controllers apply the same restrictions after the
user's PLC program. They only make an output more restrictive, except that a
maintenance command replaces the program's switch output.

- **Authority.** A block gets speed 0 and authority 0 while it is closed; while a train
  is in it and a block that train could move into is occupied (at points, only the leg
  the switch reports set counts); and while a switch listed on it, or with its points
  in it, is not where it is commanded.
- **Speed.** Never above the block's limit, rounded down to whole m/s.
- **Switches.** The CTC Office's maintenance command wins over the program. A train on
  the switch's points block holds the switch where it is.
- **Signals.** Red unless exactly one aspect is lit; and red while the block the switch
  is listed on, or its points block, is occupied or closed, or the switch is moving.
- **Crossings.** Active while a train is on the crossing or in a block beside it, a
  neighbouring wayside's block included.

## Not settled

- Whether a yellow signal halves its block's speed.
- Whether a train held at speed 0 on a switch's listed block, off the points, holds the
  switch (see the pending `track-controller-zero-command-switch`).
- Hand-set switch positions.
