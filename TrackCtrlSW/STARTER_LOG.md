# Starter program log

The starter program is the PLC code a wayside opens with. It is generated from the wayside's own
layout by `default_program_source` and `_switch_rule` in `track_ctrl/controller.py`. Two versions
exist in the repo. **This branch keeps the new one.** Read this file before merging `development`
(or any branch that touches `controller.py`) into `Track-Ctrl-SW`.

Decided by Harry, 2026-10-30: keep the new starter. This log exists so a merge cannot overwrite it
silently.

## The two versions

| | Original starter | Current starter (keep) |
|---|---|---|
| Where | `origin/development`, `controller.py` as of commit `3b0e170` ("match language to hw", 2026-10-20) | `Track-Ctrl-SW`, from `234c353` (2026-10-21, "set each switch for the train coming (Q7)"), carried on through `e5e51d4` and the work after it |
| Switch rule | One line: `SW_s := OCC_leg AND NOT OCC_point AND NOT OCC_normal AND NOT MAINT`, so the switch is reverse only while a train waits on the reverse leg and the main line is clear, else normal. Reverse end not on this wayside: `SW_s := 0`. | `_switch_rule`: set the switch for the train coming. Works out the fixed side of the points from `next_blocks`, then `WANT_N_s`, `WANT_R_s`, `HOLD_s := OCC_point OR (WANT_N_s AND WANT_R_s)`, `SW_s := (HOLD_s AND SWREV_s) OR (NOT HOLD_s AND NOT MAINT AND move)`. Held where it stands (`SW_s := SWREV_s`) if the points or the way in belong to another wayside, or the layout gives no direction. |
| Follower case | Commands normal. | Held while the points are occupied; a train coming for each position holds it where it stands. |
| Inputs it reads | `OCC`, `CLOSED`, `MAINT` | the same, plus, when the wayside has a switch, `SWREV_s` (the read-back) and `CTCSW_s`, `CTCREV_s` (the CTC Office's command, obeyed first) and `REQSW_s`, `REQREV_s` (its route request, obeyed next) |
| Signals, crossings | `AHEAD` = blocks `point+1`, `point+2`; crossing = its block and `number ± 1` | **Not the same code any more:** since 2026-10-30 these and the separation rule use the layout's physical neighbours (`config.neighbours`, `config.within`), not block numbers. Block 101 joins block 77. |
| Separation | `AUTH_n := NOT neighbour` for neighbours `n ± 1`, so an empty block beside a train is held | `AUTH_n := NOT (OCC_n AND next block)`: only a block with a train in it is held, and only for the block ahead of it (from the layout's `next_blocks`). An empty block passes the CTC Office's preloaded suggestion. |

The original starter's separation and neighbour rules were already replaced on this branch before
today; the switch rule is the one most at risk in a merge.

## Fingerprints of the current starter

SHA-256 (first 12 hex digits) of the generated starter source for the default Green and Red
layouts, as of 2026-12-04. Regenerate and update this table whenever the starter is changed on
purpose.

| Wayside | Fingerprint | Lines | Switches |
|---|---|---|---|
| GTC-01 | bcd0e81ca8db | 422 | 12, 28 |
| GTC-02 | 1d7cbc190aca | 536 | 58, 62, 76, 85 |
| GTC-03 | fb98a2439d40 | 294 | none |
| RTC-01 | 2f77df3efce8 | 242 | 9, 15 |
| RTC-02 | c9a236cfdb5e | 269 | 27, 32, 38, 43 |
| RTC-03 | 941f238fca79 | 176 | 52 |

Regenerate them from `TrackCtrlSW` with a script that builds the default module without programs
(`tests/rig.py`, `default_module(programs=False)`) and hashes `default_program_source(controller)`
for each controller.

## Before merging

1. See whether the merge touches the starter:

   ```bash
   git diff HEAD...origin/development -- TrackCtrlSW/track_ctrl/controller.py
   ```

2. Look at `default_program_source`, `_switch_rule` and `_coming_off` in that diff. If the incoming
   side shows the original one-line switch rule (`OCC_leg AND NOT OCC_point ...`), keep this
   branch's version when resolving the conflict.
3. After the merge, regenerate the fingerprints. Every row should be unchanged. Run
   `tests/test_starter_switches.py`, which pins the switch behaviour (follower case included).
4. If the starter is meant to change, change it on purpose, then update the table and add a line
   here saying what changed and why.

## History

- 2026-12-04: the starter drives the speed: `CMD_n_b := SPD_n_b` for every block, with the `SPD` and
  `CMD` declarations. It sends the CTC Office's own speed, as before; the vital code caps and halves it.
  Nothing else changed. Every output must now be driven, so a program without these lines is refused.
  Every fingerprint is new, and the starters now also fit the HW variant's waysides.
- 2026-12-04: merged with the hardware variant. The lines are cut as HW cuts them (Green 1..50 and
  145..150, 51..101, 102..144; Red as in HW's databases), so there are three Green and three Red
  starters. The loop guard and the crowding guard (`FULL_N`: more than 5 of 76..100 occupied holds 75)
  each lie in one wayside and read ordinary `OCC_n`; the count is written out in Boolean code
  (`CNT_n_k`). `PEER_OCC_n` and `PEER_CNT_*` are gone. A signal is red for its points block and a
  moving switch too, and a train is held for one over the wayside edge. Switch 28 rests normal and goes
  reverse for a train on 150, which its wayside now sees. Every fingerprint is new.
- 2026-12-04: the test ranking was found back in the code. The merges of 2026-12-04 had undone its
  removal (`242d500`), with its regression test, the line-number fix in `CodeEditor.qml` and this log's
  entry for it. All restored.
- 2026-11-13: the test ranking is removed for good. With a train on 76, the starter's own rule
  overrode the CTC Office's reverse request for a train on 78 routed to 101; that train reached 77
  with the switch normal, locked it there and deadlocked the train on 76. The CTC Office's route
  request again ranks above the starter's own rule. The 8 waysides with switches have new
  fingerprints.
- 2026-11-13: loop guard N replaced by a count guard. GTC-04 tells GTC-03 how many of its blocks are
  occupied (`PEER_CNT_GTC04_0..4`); over 5, GTC-03 holds the train on 75 (`AUTH_75 := NOT FULL_GTC04`).
  Switches 76 and 85 are no longer forced, and GTC-04 is no longer told 71..75 (so the test ranking no
  longer sees a train on 75 for switch 76). The top-loop guard is unchanged. GTC-03 and GTC-04 have new
  fingerprints.
- 2026-11-13: loop guard N watches 82..87 (was 86..91) and acts only while 99 is occupied too:
  `DRAIN_N := (82..87) AND OCC_99 AND (71..75)`. GTC-03 is told 82..87 and 99. GTC-03 and GTC-04 have
  new fingerprints.
- 2026-11-13 (latest): the test ranking is back, alongside the relaxed vital lock: the starter's own
  rule, while it sees a train (`ACT_s`), outranks the CTC Office's route request, and a leg's approach
  block is read over the peer link (GTC-04 sees 75 for switch 76). Fingerprints as in the first test.
- 2026-11-13 (later): the test ranking is undone. The CTC Office's route request ranks above the
  starter's own rule again, and the starter no longer reads a leg's approach block over the peer
  link. The 8 waysides with switches are back to their loop-guard fingerprints.
- 2026-11-13 (test): the CTC Office's route request ranks below the starter's own rule while that rule
  sees a train it sets the switch for, or holds it (`ACT_s := HOLD_s OR WANT_N_s OR WANT_R_s`); with
  no train seen, the request still sets the switch. A trailing train's approach block is also read
  over the peer link where the wayside is told it (GTC-04: `PEER_OCC_75` for switch 76). Order now:
  points lock (vital), maintenance command, loop guard, own rule while active, route request, own
  rule at rest. The 8 waysides with switches have new fingerprints.
- 2026-11-13: loop guards (`DRAIN_N`, `DRAIN_DEF`), over a reopened peer link (`PEER_OCC_n`). While a
  train is in 86..91 and another on 71..76, 71..76 are held and switches 85 and 76 set reverse; while a
  train is in 12..7 and another on 145..150, 145..150 are held, switch 12 set reverse and 28 normal.
  The guard ranks below a maintenance command and above a route request. Revised the same day: the N
  approach is 71..75 (a train on 76 locks switch 76, the way out, so it goes on), and the switches
  are set only while the two-way section is clear (`SET_g`; 76..85 for N, 13..28 for the top loop),
  so a train already in it finishes first. GTC-01, -02, -03, -04 and -06 have new fingerprints.
- 2026-11-13: S1 of the Schedule v4 findings. The switch rule no longer sets a switch for a train on
  its fixed side where the layout runs that block both ways into the points (Green 76 from 78, 28 from
  27, 12 from 14, 85 from 84, and Red 9/15 where the same holds). A train there may be heading away,
  and the starter threw switch 76 reverse behind outbound trains. The CTC Office's route request sets
  those switches now. GTC-01, GTC-02, GTC-04 and RTC-01 have new fingerprints.
- 2026-11-12 (later): the section N priority rules are taken out of the starter again. They fought the
  CTC Office's own routing and deadlocked G1 on 99 against G6 on 75. Which train goes first is the
  CTC Office's. The peer occupancy inputs (`PEER_OCC_n`) stay available to programs; the starter does
  not read them. GTC-03 and GTC-04 are back to their 2026-11-10 fingerprints. The peer link itself
  was removed afterwards (see the CHANGELOG): `PEER_OCC_n` no longer exists.
- 2026-11-12: contested section N (Green 77..85, single track used both ways). GTC-03 is told the
  occupancy of 98, 99, 100 and 76 and GTC-04 of 75 (`PEER_OCC_n`, over the link between track
  controllers). A train on 99 or 100 goes first; one on 98 goes unless one is on 76; otherwise one on
  75/76 goes. While side 98..100 goes, `AUTH_75` and `AUTH_76` are 0 and switches 76 and 85 are set
  reverse; while 75/76 goes they are set normal. GTC-03 and GTC-04 have new fingerprints; the other
  nine are unchanged.
- 2026-11-10: the switch rule reads the CTC Office's route request (`REQSW_s`, `REQREV_s`) after the
  maintenance command and before its own rule, and skips a request whose target leg is `CLOSED_n`.
  The 8 waysides with switches have new fingerprints (GTC-05, GTC-06 and RTC-05 are unchanged).
- 2026-11-03: separation is direction-aware. `AUTH_n := NOT (OCC_n AND <next blocks of n>)`, with the
  next blocks from the layout's `next_blocks`, so a train is held only for the block ahead of it.
  Before, it was held for either neighbour, and a convoy of adjacent trains (Green 62, 63, 64) held
  each other for good. Where the layout joins two blocks both ways (Green 13..28 and 77..85) the
  program cannot tell the direction, so each block still holds for the other there. All 11
  fingerprints regenerated.
- 2026-11-03: the CTC-command wrapper in the switch rule now parenthesises the starter's own
  expression: `(CTCSW AND CTCREV) OR (NOT CTCSW AND (own))`. Without the brackets the second half of
  `own` applied even while the CTC was commanding. Fingerprints of the 8 waysides with switches
  regenerated.
- 2026-10-30: the starter reads the CTC Office's switch command (`CTCSW_s`, `CTCREV_s`) and obeys it
  first, whatever else it would do; the vital code no longer applies the command itself. Every
  wayside with a switch has new fingerprints (GTC-05, GTC-06 and RTC-05 have no switch and are
  unchanged).
- 2026-10-30: neighbours in the starter (signal look-ahead, crossing approach, separation) follow the
  layout, not block numbers. Fingerprints regenerated.
- 2026-10-21: `234c353`, the original one-line switch rule replaced by `_switch_rule`.
- 2026-10-20: `3b0e170`, the original starter (on `development`).

## Saved program files

The Green starters are also saved, under a short header, as `programs/green/green-N.plc` at the repository root (the one set both Track Controllers load, `programs/README.md`), to load
in the Track Controller window at start-up. `tests/test_program_files.py` fails when a file no
longer matches the generated starter: whenever the starter changes on purpose, regenerate the
files (write `default_program_source(controller)` for each Green wayside) and update the table above.
