**Target:** truth/decisions/track-controller-plc-inputs.md
**Action:** create
**Proposed by:** Claude Code on Track-Ctrl-SW
**Provenance:** asserted by Harry Tye 2026-12-04 in chat: one input list for both variants, including the hardware variant's neighbour inputs. Braden Bosilovich has not confirmed it for the hardware variant.

---

# track-controller-plc-inputs

**Status:** current
**Owner:** Harry Tye
**Provenance:** asserted by Harry Tye 2026-12-04
**Aliases:** PLC input list, wayside inputs, PLC names, neighbour inputs
**Last updated:** 2026-12-04

## Decision

A wayside of either Track Controller variant gives its PLC program the same inputs:

| Name | 1 when |
|---|---|
| `OCC_n`, `CLOSED_n` | block *n* is occupied, or closed by the CTC Office |
| `SPD_n_0` to `SPD_n_4` | the CTC Office's speed for block *n*, whole m/s, has this bit, least significant first |
| `MAINT` | the CTC Office commands any switch of the controller |
| `SWREV_s` | switch *s* reports reverse |
| `CTCSW_s`, `CTCREV_s` | the CTC Office commands switch *s*; that command is reverse |
| `REQSW_s`, `REQREV_s` | the CTC Office requests a position for switch *s*; that request is reverse |

`OCC_n` and `CLOSED_n` exist for the wayside's own blocks and for another wayside's
blocks that a train here may move straight on to. Those are read only.

There are no failure inputs and no separate names for another wayside's blocks.

## Not settled

Whether a program also drives the speed (`CMD_n_0` to `CMD_n_4`).
