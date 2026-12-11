**Target:** truth/arbitration/track-controller-vital-restrictions.md
**Action:** create
**Proposed by:** Claude Code on Track-Ctrl-SW
**Provenance:** asserted by Harry Tye 2026-12-04 in chat, for both variants, with Braden Bosilovich's go-ahead to decide the conflicts between them (relayed by Harry Tye). Supersedes the unpromoted proposal `20261204-1201-track-controller-vital-restrictions.md` and settles what it left open. It also covers the unpromoted `feat/windowed-view/20261112-1619-track-controller-zero-command-switch.md`.

---

# track-controller-vital-restrictions

**Status:** current
**Owner:** Harry Tye
**Provenance:** asserted by Harry Tye 2026-12-04, with Braden Bosilovich's go-ahead for the hardware variant (relayed by Harry Tye)
**Aliases:** vital block, vital layer, vital code, vital supervisor
**Last updated:** 2026-12-04

## Rule

The software and hardware Track Controllers apply the same restrictions after the
user's PLC program. They only make an output more restrictive, except that a
maintenance command or a hand-set position replaces the program's switch output.

- **Authority.** A block gets speed 0 and authority 0 while it is closed; while a train
  is in it and a block that train could move into is occupied (at points, only the leg
  the switch reports set counts); and while a switch listed on it, or with its points
  in it, is not where it is commanded.
- **Speed.** The program sets the speed. It is never sent above the block's limit,
  rounded down to whole m/s. While the block's signal is yellow, the result is halved,
  rounded down to whole m/s.
- **Switches.** Highest first:
  1. A train on the switch's points block holds the switch where it is. So does a train
     on the block the switch is listed on, unless that train is commanded speed 0.
  2. The CTC Office's maintenance command.
  3. A position set by hand at the Track Controller. It can be set only while the CTC
     Office has maintenance in effect, and is released when maintenance ends.
  4. The program.
- **Signals.** Red unless exactly one aspect is lit; and red while the block the switch
  is listed on, or its points block, is occupied or closed, or the switch is moving.
- **Crossings.** Active while a train is on the crossing or in a block beside it, a
  neighbouring wayside's block included.
