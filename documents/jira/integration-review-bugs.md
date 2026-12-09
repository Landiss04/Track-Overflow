# Integration review bugs, for JIRA

Compiled 2026-12-09 by Braden for Kevin. Every bug found in Kevin's two
integration reviews, framed as JIRA bug reports. The same list feeds slide 9
of the final presentation.

- **Sources:** the Windows GUI walkthrough,
  [central-harness-windows-gui-2026-10-28.md](../central-harness-windows-gui-2026-10-28.md)
  (F-numbers, filed Oct 29), and the module owner review,
  [module-owner-review.md](../module-owner-review.md) (filed Oct 24, answers
  through Nov 2).
- **Dates:** *Reported* is when the review filed it. *Resolved* is the fixing
  commit's date. Every fix commit listed is on `development` unless marked.
- **Summaries** follow the existing JIRA style (`BUG:<Module> ...`). Use label
  `bug` and, to tell these apart, `integration-review`.
- **Priority** is left for the assignee or Kevin to set.
- [`integration-review-bugs.csv`](integration-review-bugs.csv) holds sections
  1 and 2 for JIRA's CSV import: 52 rows, leaving out the two already in JIRA
  (SCRUM-135 and SCRUM-141). Map *Created* and *Resolved* with the date format
  `yyyy-MM-dd`.

**Totals:** 54 bugs: 34 fixed (two of them not confirmed), 20 open or with no
fix found. Section 3 lists 7 items that are not bugs. Section 4 lists JIRA
issues that look fixed but still say To Do.

## 1. Fixed (34)

| ID | Summary | Assignee | Status | Reported | Resolved | Fix | Description |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F1/F38 | BUG:TrackCtrlSW Window opens taller than the screen, with no aspect lock | Harry Tye | Done | 2026-10-29 | 2026-10-30 | `829c842` (Harry) | Opened at 1300×820 (1802×1197 on a 1140 px tall screen) and reflowed instead of scaling. Shrinking changed only the width, so *Set switch manually* sat under the taskbar. Fixed: the window is the shared ScaledWindow with the 16:10 aspect lock. |
| F2 | BUG:Train-Ctrl_HW SW console titled "HW Train Controller" | Jonathan Tsang | Done | 2026-10-29 | 2026-10-30 | `5fd4874` (Jonathan) | Both Train Controller consoles had the HW title. Fixed: "SW Train Controller — Green Line" and "HW Train Controller — Red Line", each listing only its line's trains. |
| F20 | BUG:CTC Suggested speed and authority appear only after Dispatch | Landis Strohecker | Done | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | The hint says choosing line, train and destination computes both, but they stayed blank until Dispatch. Fixed: `preview_dispatch()` shows them as soon as all three are picked. |
| F21 | BUG:CTC Invalid-time error stays after the field is corrected | Landis Strohecker | Done | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | "'99:99' is not a valid time of day" stayed until Dispatch. Fixed: the error clears when any field changes. |
| F22 | BUG:CTC Throughput tiles cut their values | Landis Strohecker | Done | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | Tiles read "56…" and "96…" /hr. Fixed: the always-empty Trains /hr tile is dropped, so the ticket tiles show six digits. |
| F31 | BUG:CTC Minimized occupancy pill covers the track-view legend | Landis Strohecker | Done | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | Fixed: the pill sits in the track view's bottom row. |
| F32 | BUG:CTC Closing an occupied block says "closed" while the list says "Closing" | Landis Strohecker | Done | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | The "closed" line also stayed after reopening. Fixed: a block closes at once, even with a train in it; the pending state is gone. |
| F32b | BUG:CTC Close-block confirm button reads "YES, CLOSE BL…" | Landis Strohecker | Done | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | Fixed: the panel is wider. |
| — | BUG:CTC Maintenance block picker needs about 90 scroll clicks | Landis Strohecker | Done | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | A plain 150-row list with no typing; about 0.75 rows per wheel click. Fixed: `BlockField.qml` takes a typed block number. |
| — | BUG:CTC Red switch 9 labelled with raw layout text "(75-yard)" | Landis Strohecker | Done | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | Fixed: every switch reads "normal; reverse"; Red 9, Green 58 and Green 62 get their main-line leg. |
| F23 | BUG:Train-Ctrl_HW Gains accept invalid input and save 0 | Ivan Zheng | Done | 2026-10-29 | 2026-10-31 | `58fad8f` (Ivan) | Typing `abc-5` into Kp saved Kp = 0 with no error, and the gains could not be changed afterwards. Fixed: a negative Kp or Ki is refused with the reason (R41). The dialog was reworked again in `59269fc` (Jonathan, Nov 12). |
| F37 | BUG:Train-Ctrl_HW Signal pickup failure can't be recovered under the harness | Ivan Zheng | Done | 2026-10-29 | 2026-10-31 | `58fad8f` (Ivan) | The failure latched "until cleared on the test bench", and the harness has no bench, so the train never drove in Automatic again. Fixed: it resolves when commanded speed and authority arrive non-null again (R40). |
| F25 | BUG:Train-Ctrl_HW Badge shows BRAKING while both brakes read Released | Ivan Zheng | Done | 2026-10-29 | 2026-11-01 | `696d4df` (Ivan) | Seen holding a target and stopped at a station. Fixed: the badge says BRAKING while slowing, HOLDING when stopped at a target of 0, DRIVER BRAKE for the driver's press. |
| F35 | BUG:Harness 10x runs at about 5x | Kevin Schillinger | Done | 2026-10-29 | 2026-11-10 | `cede5cb`, `0345b24` (Kevin), `61e7796` (Landis), `e139fa0`, `3f1cb31` (Kevin) | On a 4-CPU VM: mean round trip 31.7 ms against a 10 ms budget, 2,645 ticks slipped. Fixed over Nov 3–10: no per-tick fsync, one-pass Pi codec, cheaper PLC scans and redraws, graceful load shedding, and the pacer rests only after a tick that overruns. |
| F4 | BUG:Harness Last outputs hint text runs through the box's border | Kevin Schillinger | Done | 2026-10-29 | 2026-11-11 | `361de19` (Kevin) | Fixed: the empty state is centred at its own size and the panel keeps room for it. |
| F7 | BUG:Harness Show window doesn't raise the module window on Windows | Kevin Schillinger | Done | 2026-10-29 | 2026-11-11 | `361de19` (Kevin) | Windows' foreground lock only flashed the taskbar icon. Fixed: the harness allows the module to take the foreground before sending SHOW. |
| F11 | BUG:TrackCtrlSW Clock reads --:--:-- while paused | Harry Tye | Done | 2026-10-29 | 2026-11-11 | `5c9aeca` (Kevin) | Every other window showed 05:00:00. Fixed: every module shows the clock as the harness does. |
| F3 | BUG:CTC Window's bottom edge is under the taskbar at its default size | Landis Strohecker | Done | 2026-10-29 | 2026-12-04 | `2a161d3` (Kevin), on `hw_pi_test` only | The lower panels needed scrolling even maximized. **Confirm:** the fix is to the shared `ui/aspect_lock.py` and was tested only on the Train Model (TM-17). Not yet on `development`. |
| LAYOUT-1 | BUG:CTC Red yard departure direction differs from the Track Model | Landis Strohecker | Done | 2026-10-24 | 2026-10-25 | `31ed67c` (Kevin) | Landis ruled the Track Model's `layout.py` the master layout. CTC adjacency matched it; the yard departure direction did not. Fixed: the CTC leaves the yard as the Track Model does. |
| CTC-1 | BUG:CTC Red trains deadlock when several run at once | Landis Strohecker | Done | 2026-10-24 | 2026-10-28 | `31ed67c`, `57614d2` (Kevin) | Mixed-count Red runs failed. Fixed: two-way zones are reserved by direction, and no authority ends next to another train. A 3,000 s probe had three Red trains out and all back in the yard by 1,090 s. |
| SW-1 | BUG:TrackCtrlSW Generated authority rule stops a train for good at Green 64 | Harry Tye | Done | 2026-10-24 | 2026-10-27 | `7120fee` (Kevin, approved by Harry) | `AUTH_n := NOT (OCC_n-1 OR OCC_n+1)` held the block a train was entering, so it read 0/0 for a tick and latched a pickup failure. Fixed: `AUTH_n := NOT (OCC_n AND (OCC_n-1 OR OCC_n+1))`. |
| TM-1 | BUG:TrackModel Ticket sales roll once per tick, not per unit time | Deni Ephraim | Done | 2026-10-24 | 2026-10-27 | `ef1dc26` (Kevin) | The rate changed with the tick length. Fixed: `tickets_per_minute` (default 12); each tick's chance is `min(1, rate × dt / 60)`. |
| TM-2 | BUG:TrackModel Train sees a light only on entering a block, and the wrong direction's | Deni Ephraim | Done | 2026-10-24 | 2026-10-27 | `86f4658` (Kevin) | Track Model B1: Green 63→64 got the light guarding 64→63. Fixed: signals sit at switches, and every tick each train gets the light ahead facing it. |
| TM-3 | BUG:TrackModel Heaters never switch on automatically | Deni Ephraim | Done | 2026-10-24 | 2026-10-27 | `ef1dc26` (Kevin) | Heaters needed a command no module sends (D026). Fixed: on at or below 0 °C ambient, off above, last state kept when no ambient arrives. |
| CTC-3 | BUG:CTC Following Green train stuck at 75/76 | Landis Strohecker | Done | 2026-10-24 | 2026-10-28 | `d55239a` (Kevin) | Fixed: an authority that stops at a switch keeps the gap, whatever position the switch reports (Landis and Harry agreed). |
| — | BUG:Train-Ctrl_HW A valid stop trips a signal pickup failure | Ivan Zheng | Done | 2026-10-26 | 2026-10-28 | `a6c1eb3` (Kevin) | Braden's request 9: speed 0 and authority 0 latched a pickup failure and the e-brake. Fixed: the Train Model sends null on a pickup failure, and the controller flags only a null. |
| — | BUG:TrainModel Passenger brake pull not released by the controller | Kevin Schillinger | Done | 2026-10-27 | 2026-10-28 | `bd72876` (Kevin) | Train Controller #25. Fixed: a pull holds until the controller's emergency brake goes from true to false. |
| — | BUG:TrainModel Reports the next block's beacon, not the current block's | Kevin Schillinger | Done | 2026-10-28 | 2026-10-28 | `9105f6e` (Kevin) | Fixed: the Train Model reports the beacon of the block it is on; the harness bridge is removed. |
| — | BUG:TrackCtrlSW A wayside that isn't ready sends nothing, so crossings keep their last state | Harry Tye | Done | 2026-10-27 | 2026-10-28 | `e5e51d4` (Harry), taken in `02aeafa` | The harness crossing test was an expected failure. Fixed: a wayside with no program, or not ready, commands every crossing active. |
| — | BUG:TrackCtrlSW Vital code doesn't cap speed at the block limit | Harry Tye | Done | 2026-10-28 | 2026-10-28 | `e5e51d4` (Harry) | It sent CTC speed, half speed or nothing. Fixed: a suggestion is clamped to the block's posted limit, as on HW. |
| — | BUG:Train-Ctrl_HW Engine failure latches while holding speed on a grade over 1% | Ivan Zheng | Done | 2026-10-27 | 2026-11-03 | `b1cffb1` (Kevin); `35ce5d8` (Jonathan, Nov 11) | `OPEN_ISSUES.md` #23: G1 holding 5 m/s up Green 93's 2% grade latched an engine failure. **Confirm:** detection was reworked, but not checked against this case. |
| — | BUG:Harness Output view resets its scroll and selection on every update | Kevin Schillinger | Done | 2026-11-01 | 2026-11-01 | `f816f89` (Kevin) | Fixed: a new snapshot from the same module keeps the reader's place. |
| — | BUG:Harness Non-string protocol op raises an unhandled TypeError | Kevin Schillinger | Done | 2026-11-01 | 2026-11-01 | `f816f89` (Kevin) | A list or dict op raised TypeError, which socket readers don't handle. Fixed: `validate` raises ProtocolError. |
| — | BUG:CTC Leaving maintenance mode clears the switch commands | Landis Strohecker | Done | 2026-11-02 | 2026-11-02 | `bf6412a` (Landis) | Kevin ruled (Nov 2) that maintenance switches hold until the CTC releases them. Fixed in `set_maintenance_mode()`. |

## 2. Open, or no fix found (20)

Owners are asked to confirm these in
[integration-open-bugs-2026-12-09.md](../integration-open-bugs-2026-12-09.md).

| ID | Summary | Assignee | Status | Reported | Resolved | Fix | Description |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F8 | BUG:TrackCtrlSW No way to load starter programs for a whole line from the UI | Harry Tye | To Do | 2026-10-29 | | | Only GTC-01 has a sample `.plc`, so a grader must write five Green programs by hand before the CTC can dispatch on Green. A `loadStarterPrograms` slot was added (`829c842`) but nothing calls it; the README still describes *Load starters*. |
| F9 | BUG:TrackCtrlSW New's tooltip promises the layout but makes an empty buffer | Harry Tye | To Do | 2026-10-29 | | | Tooltip: "Start from this controller's layout". Still in `ProgramView.qml` on `development`. |
| F10 | BUG:TrackCtrlSW Title, program name and vital file name cut off | Harry Tye | To Do | 2026-10-29 | | | "Track Cont…", "PLC program —…" and "vi…lc"; the vital file name stays cut after commit. No fix found. |
| F12 | BUG:TrackCtrlSW Line number drawn below the editor | Harry Tye | To Do | 2026-10-29 | | | A gutter number ("25") is outside the editor's panel. No fix found. |
| F13/F14 | BUG:TrackCtrlSW Pickers cut their text | Harry Tye | To Do | 2026-10-29 | | | "Crossing :", "Block 1 (", "GTC-05 · R101 – W", "Set switch manually (CTC mainte…". Possibly the VM's small screen. No fix found. |
| test_hw_language | BUG:TrackCtrlSW HW programs fail on the SW controller | Harry Tye | To Do | 2026-10-27 | | | 3 tests fail: `SPD_n_b`, `MAINT` and `FAIL_n` aren't SW inputs. **Already JIRA SCRUM-135; don't duplicate.** |
| F15 | BUG:TrackCtrlHw Window titled "CTC / Train System — Track Controller" | Braden Bosilovich | To Do | 2026-10-29 | | | From `TrackCtrlHw/ui/Main.qml`; still there on `development`. |
| F16/F17 | BUG:TrackCtrlHw Heading runs into NOT READY badge; Wayside picker shows "Re…" | Braden Bosilovich | To Do | 2026-10-29 | | | F16 didn't happen at 1920 px wide. No fix found. |
| F18 | BUG:TrackCtrlHw XING-11 label drawn over signal 9's label | Braden Bosilovich | To Do | 2026-10-29 | | | In the territory diagram. No fix found. |
| F19 | BUG:TrackCtrlHw Dashed switch legs run into the legend | Braden Bosilovich | To Do | 2026-10-29 | | | Red-2 and Red-3. No fix found. |
| INPUT-1 | BUG:TrackCtrlHw Block missing from the occupancy report counts as clear | Braden Bosilovich | To Do | 2026-10-24 | | | Fail-unsafe if a producer drops a block. The HW fix is on `feature/input1-reported-blocks` (`e377692`, Oct 31), never merged; SW was left to Harry. |
| F30 | BUG:CTC Train at its destination still reads En route | Landis Strohecker | To Do | 2026-10-29 | | | Even under "At its destination, block 88". "En route" is set for any train with an order and a known position (`ctc_host.py`). |
| F33 | BUG:CTC Notices push the layout down mid-interaction | Landis Strohecker | To Do | 2026-10-29 | | | About 56 px (86 px on native Windows); clicks land on the wrong control. No fix found. |
| F34 | BUG:CTC Held switch shows no reason | Landis Strohecker | To Do | 2026-10-29 | | | Red 15 with a train on 16: commanded reverse, reported normal, no reason given. The hold itself is correct. No fix found. |
| CTC-2 | BUG:CTC Three Green trains stall | Landis Strohecker | To Do | 2026-10-24 | | | Joint with Harry (CTC admission and SW starter separation). The gap rule (Oct 27–28) helped, but the three-train tests then failed on the engine-failure false alarm. Not re-checked. |
| F5 | BUG:Harness Last outputs picker has no placeholder | Kevin Schillinger | To Do | 2026-10-29 | | | Its popup is also monospace and wider than the field. No `placeholderText` on `development`. |
| F6 | BUG:Harness Last outputs says "No outputs selected" with a module selected | Kevin Schillinger | To Do | 2026-10-29 | | | With CTC Office selected before the first tick. The text is still there; the case wasn't re-checked. |
| F36 | BUG:Harness Last outputs shows only about three lines of JSON | Kevin Schillinger | To Do | 2026-10-29 | | | No fix found. |
| F29 | BUG:TrackModel Station and Beacon columns cut their text | Deni Ephraim | To Do | 2026-10-29 | | | "EDGEBR…". Probably the VM's small screen. No fix found. |
| TC-1 | BUG:TrainController Green train over its limit after dispatch | Jonathan Tsang | To Do | 2026-10-30 | | | 34.9 mph in a 24.9 mph block about 50 s after dispatch (block 67, after the 43.5 mph yard blocks). **Already JIRA SCRUM-141; don't duplicate.** |

## 3. Not bugs (not for JIRA as bugs)

| ID | What it was | Outcome |
| --- | --- | --- |
| F24 | Train Controller authority readout says GREEN for both lines | Not a bug: it's in the debugging numbers drawer (`Train-Ctrl_HW/BUGS.md`, Oct 31) |
| F26 | Train Controller acceleration reads 0.00 while speeding up | Not a bug: same drawer |
| F27 | Train Model header rotates real company logos | Intended (Kevin, Oct 31) |
| HW-1 | Red PLC programs were integration copies, not Braden's | Request; Braden's programs delivered in `a5bd465` (Oct 26) |
| SW-2 | Green starter decisions (extra inputs, rest positions, locks) | Decisions for Harry and Landis |
| PI-1 | Physical Pi prerequisites | Setup and measurement work |
| — | SW and HW handle a CTC maintenance switch command differently | Design question (Oct 30), not answered in the review |

## 4. Existing JIRA issues that look fixed

These are To Do in the Dec 9 export, but a commit claims to fix them. Each
fix is on `development`; none was re-run here.

| JIRA | Finding | Fix | How sure |
| --- | --- | --- | --- |
| SCRUM-129 | H1: route requests never reach a Track Controller | Release 1.0 (Nov 13) | Sure: `common/harness/wayside_edges.py` carries `route_requests` |
| SCRUM-139 | C1: a train overrunning onto a points block is lost | `be27860` (Landis, Nov 10) | Commit message names C1 |
| SCRUM-140 | C2: authority can end on the block that locks its switch | `be27860` | Commit message names C2 |
| SCRUM-144 | C6: yard releases bunch after a hold | `be27860` | Commit message names C6 |
| SCRUM-145 | C7: intermittent `test_ten_x_runs_faster` | `be27860` | Commit message names C7 |
| SCRUM-133 | S3: no route-request input in the SW module or PLC | `746b2ce` (Harry, Nov 10, "route request + merge") | Harry to confirm |
| SCRUM-137, SCRUM-138 | B1, B2: Red switches set too late | `7563ff6` (Braden, Nov 11), `e2a1fd7` (Nov 5) | Braden to confirm |
