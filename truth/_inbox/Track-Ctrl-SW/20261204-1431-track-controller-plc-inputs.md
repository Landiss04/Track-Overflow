**Target:** truth/decisions/track-controller-plc-inputs.md
**Action:** create
**Proposed by:** Claude Code on Track-Ctrl-SW
**Provenance:** asserted by Harry Tye 2026-12-04 in chat, for both variants, with Braden Bosilovich's go-ahead to decide the conflicts between them (relayed by Harry Tye). Supersedes the unpromoted proposal `20261204-1201-track-controller-plc-inputs.md` and settles what it left open: a program drives the speed.

---

# track-controller-plc-inputs

**Status:** current
**Owner:** Harry Tye
**Provenance:** asserted by Harry Tye 2026-12-04, with Braden Bosilovich's go-ahead for the hardware variant (relayed by Harry Tye)
**Aliases:** PLC input list, PLC outputs, wayside inputs, PLC names, neighbour inputs
**Last updated:** 2026-12-04

## Decision

A wayside of either Track Controller variant gives its PLC program the same inputs and
takes the same outputs, so one program file runs on either.

| Input | 1 when |
|---|---|
| `OCC_n`, `CLOSED_n` | block *n* is occupied, or closed by the CTC Office |
| `SPD_n_0` to `SPD_n_4` | the CTC Office's speed for block *n*, whole m/s, has this bit, least significant first |
| `MAINT` | the CTC Office commands any switch of the controller |
| `SWREV_s` | switch *s* reports reverse |
| `CTCSW_s`, `CTCREV_s` | the CTC Office commands switch *s*; that command is reverse |
| `REQSW_s`, `REQREV_s` | the CTC Office requests a position for switch *s*; that request is reverse |

| Output | Meaning |
|---|---|
| `AUTH_n` | 1 sends the program's speed and the CTC Office's authority to block *n*; 0 sends speed 0 and authority 0 |
| `CMD_n_0` to `CMD_n_4` | the speed to send to block *n*, whole m/s, has this bit, least significant first |
| `SW_s` | switch *s* to reverse |
| `SIG_s_R`, `SIG_s_Y`, `SIG_s_G`, `SIG_s_SG` | one aspect of signal *s* |
| `XING_c` | crossing *c* active |

- `OCC_n` and `CLOSED_n` exist for the wayside's own blocks and for another wayside's
  blocks that a train here may move straight on to. Those are read only.
- A suggested speed above 31 m/s, the most five bits hold, is read as 31. It is not
  refused.
- There are no failure inputs and no separate names for another wayside's blocks. A
  program never reads or sets an authority number.
