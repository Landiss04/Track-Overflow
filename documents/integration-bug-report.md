# Track Overflow: Integration Bug Report

**Project:** North Shore Extension train control system, ECE 1140
**Team:** Track Overflow
**Date:** 2026-12-09
**Prepared by:** Braden Bosilovich, from reviews by Kevin Schillinger

## 1. Purpose and scope

This report lists every bug found while integrating the five modules through
the central harness, and what became of each. It covers the period from the
first integration review (Oct 24) to Dec 9, 2026. Status is as of Dec 9.

The modules are the CTC Office, the Track Controller (software and hardware
variants), the Track Model, the Train Model and the Train Controller
(software and hardware variants), plus the central harness that connects them.

## 2. How the bugs were found

Kevin Schillinger ran two reviews during integration.

- **Module owner review**
  ([module-owner-review.md](module-owner-review.md)). Written Oct 24 from the
  integration runs and test results, then updated with each owner's answers
  through Nov 2. Each item is an integration fault traced to one module and
  sent to its owner. Items are named for their area: CTC-1, SW-1, TM-2 and
  so on. Owners' answers in the same document recorded further bugs, which
  are included here.
- **Windows GUI walkthrough**
  ([central-harness-windows-gui-2026-10-28.md](central-harness-windows-gui-2026-10-28.md)).
  A grader-style pass through every window of the full system on Windows,
  driven only through the real UI, filed Oct 29 and rechecked on a native
  Windows PC the same day. Findings are numbered F1 to F38.

## 3. How fixes were traced

For each bug, the fix was found from the commit history of every branch
(commit messages and the code each commit changed), the module changelogs and
bug logs, and the current code on `development`. The four Track Controller HW
display findings (F15 to F19) were also checked by rendering the window with
the Red waysides at 1440 × 900 and at the 736 × 460 minimum.

- **Reported** is the date the review recorded the bug.
- **Fixed** is the date of the fixing commit. Fixes made on the integration
  branch reached `development` with Release 1.0 on Nov 13.
- A fix judged only from the code change was sent to its owner to confirm.
  The answers of Dec 9 are recorded with each bug.
- A bug with **no fix found** may still have been fixed by a commit that
  doesn't name it. Module owners are confirming these.

## 4. Summary

**53 bugs: 37 fixed, 16 open.** A further 9 review items are not counted: 7
were not bugs and 2 could not be reproduced (section 7).

| Module | Reported | Fixed | Open |
| --- | ---: | ---: | ---: |
| CTC Office | 17 | 14 | 3 |
| Track Controller SW | 11 | 5 | 6 |
| Harness | 8 | 5 | 3 |
| Train Controller | 7 | 7 | 0 |
| Track Controller HW | 4 | 1 | 3 |
| Track Model | 4 | 3 | 1 |
| Train Model | 2 | 2 | 0 |
| **Total** | **53** | **37** | **16** |

By week (Sunday to Saturday; the Thanksgiving week of Nov 22–28 is left out).
F15's fix on Dec 8 falls after the last week shown.

| Week | Reported | Fixed | Open at week end |
| --- | ---: | ---: | ---: |
| Oct 18–24 | 9 | 0 | 9 |
| Oct 25–31 | 41 | 24 | 26 |
| Nov 1–7 | 3 | 5 | 24 |
| Nov 8–14 | 0 | 6 | 18 |
| Nov 15–21 | 0 | 0 | 18 |
| Nov 29–Dec 5 | 0 | 1 | 17 |

Most bugs were found and fixed in the last week of October, when the modules
first ran together. The fixes after that were mostly to timing at 10× and to
the harness window.

## 5. Fixed bugs (37)

| ID | Module | Bug | Owner | Reported | Fixed | Fix | Details |
| --- | --- | --- | --- | --- | --- | --- | --- |
| LAYOUT-1 | CTC Office | Red yard departure direction differs from the Track Model | Landis Strohecker | 2026-10-24 | 2026-10-25 | `31ed67c` (Kevin) | The Track Model's layout is the master layout. CTC adjacency matched it; the yard departure direction did not. Fixed: the CTC leaves the yard as the Track Model does. |
| CTC-1 | CTC Office | Red trains deadlock when several run at once | Landis Strohecker | 2026-10-24 | 2026-10-28 | `31ed67c`, `57614d2` (Kevin) | Mixed-count Red runs failed. Fixed: two-way zones are reserved by direction, and no authority ends next to another train. A 3,000 s run then had three Red trains out and all back in the yard by 1,090 s. |
| SW-1 | Track Controller SW | Generated authority rule stops a train for good at Green 64 | Harry Tye | 2026-10-24 | 2026-10-27 | `7120fee` (Kevin, approved by Harry) | `AUTH_n := NOT (OCC_n-1 OR OCC_n+1)` held the block a train was entering, so it read 0/0 for a tick and latched a pickup failure. Fixed: `AUTH_n := NOT (OCC_n AND (OCC_n-1 OR OCC_n+1))`. |
| TM-1 | Track Model | Ticket sales roll once per tick, not per unit time | Deni Ephraim | 2026-10-24 | 2026-10-27 | `ef1dc26` (Kevin) | The sales rate changed with the tick length. Fixed: `tickets_per_minute` (default 12); each tick's chance is `min(1, rate × dt / 60)`. |
| TM-2 | Track Model | A train sees a light only on entering a block, and the wrong direction's | Deni Ephraim | 2026-10-24 | 2026-10-27 | `86f4658` (Kevin) | Green 63→64 got the light guarding 64→63. Fixed: signals sit at switches, and every tick each train gets the light ahead facing it. |
| TM-3 | Track Model | Heaters never switch on automatically | Deni Ephraim | 2026-10-24 | 2026-10-27 | `ef1dc26` (Kevin) | The heaters waited for a command no module sends. Fixed: on at or below 0 °C ambient, off above, last state kept when no ambient arrives. |
| CTC-3 | CTC Office | The following Green train sticks at blocks 75/76 | Landis Strohecker | 2026-10-24 | 2026-10-28 | `d55239a` (Kevin) | Fixed: an authority that stops at a switch keeps the one-block gap, whatever position the switch reports (agreed by Landis and Harry). |
| — | Train Controller | A valid stop trips a signal pickup failure | Ivan Zheng | 2026-10-26 | 2026-10-28 | `a6c1eb3` (Kevin) | Speed 0 and authority 0 latched a pickup failure and the emergency brake. Fixed: the Train Model sends null on a pickup failure, and the controller flags only a null. |
| — | Train Model | Passenger brake pull is not released by the controller | Kevin Schillinger | 2026-10-27 | 2026-10-28 | `bd72876` (Kevin) | Fixed: a pull holds until the controller's emergency brake goes from true to false. |
| — | Train Model | Reports the next block's beacon, not the current block's | Kevin Schillinger | 2026-10-28 | 2026-10-28 | `9105f6e` (Kevin) | Fixed: the Train Model reports the beacon of the block it is on. |
| — | Track Controller SW | A wayside that isn't ready sends nothing, so its crossings keep their last state | Harry Tye | 2026-10-27 | 2026-10-28 | `e5e51d4` (Harry) | Fixed: a wayside with no program, or not ready, commands every crossing active. |
| — | Track Controller SW | Vital code doesn't cap speed at the block limit | Harry Tye | 2026-10-28 | 2026-10-28 | `e5e51d4` (Harry) | It sent the CTC's speed, half speed or nothing. Fixed: a suggestion is clamped to the block's posted limit, as on the HW variant. |
| F1/F38 | Track Controller SW | Window opens taller than the screen, with no aspect lock | Harry Tye | 2026-10-29 | 2026-10-30 | `829c842` (Harry) | Opened at 1300 × 820 and reflowed instead of scaling, so *Set switch manually* sat under the taskbar. Fixed: the window scales with the shared 16:10 aspect lock. |
| F2 | Train Controller | The SW console is titled "HW Train Controller" | Ivan Zheng | 2026-10-29 | 2026-10-30 | `5fd4874` (Jonathan) | Fixed: "SW Train Controller — Green Line" and "HW Train Controller — Red Line", each listing only its line's trains. |
| F20 | CTC Office | Suggested speed and authority appear only after Dispatch | Landis Strohecker | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | Fixed: they show as soon as line, train and destination are picked. |
| F21 | CTC Office | An invalid-time error stays after the field is corrected | Landis Strohecker | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | Fixed: the error clears when any field changes. |
| F22 | CTC Office | Throughput tiles cut off their values | Landis Strohecker | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | Tiles read "56…" and "96…". Fixed: the always-empty Trains /hr tile is dropped, so the ticket tiles show six digits. |
| F31 | CTC Office | The minimized occupancy pill covers the track-view legend | Landis Strohecker | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | Fixed: the pill sits in the track view's bottom row. |
| F32 | CTC Office | Closing an occupied block says "closed" while the list says "Closing" | Landis Strohecker | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | Fixed: a block closes at once, even with a train in it. |
| F32b | CTC Office | The close-block confirm button reads "YES, CLOSE BL…" | Landis Strohecker | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | Fixed: the panel is wider. |
| — | CTC Office | The maintenance block picker needs about 90 scroll clicks | Landis Strohecker | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | A 150-row list with no typing. Fixed: a block number can be typed. |
| — | CTC Office | Red switch 9 is labelled with raw layout text "(75-yard)" | Landis Strohecker | 2026-10-29 | 2026-10-30 | `3e5bfb8` (Landis) | Fixed: every switch reads "normal; reverse", with its main-line leg. |
| F23 | Train Controller | Gains accept invalid input and save 0 | Ivan Zheng | 2026-10-29 | 2026-10-31 | `58fad8f` (Ivan) | Typing `abc-5` saved Kp = 0 with no error, and the gains could not be changed afterwards. Fixed: a negative Kp or Ki is refused with the reason. |
| F37 | Train Controller | A signal pickup failure can't be recovered under the harness | Ivan Zheng | 2026-10-29 | 2026-10-31 | `58fad8f` (Ivan) | The failure latched until a test bench cleared it, and the harness has no bench. Fixed: it resolves when speed and authority arrive again. |
| F25 | Train Controller | The badge shows BRAKING while both brakes read Released | Ivan Zheng | 2026-10-29 | 2026-11-01 | `696d4df` (Ivan) | Fixed: the badge says BRAKING while slowing, HOLDING when stopped at a target of 0, DRIVER BRAKE for the driver's press. |
| — | Harness | The output view resets its scroll and selection on every update | Kevin Schillinger | 2026-11-01 | 2026-11-01 | `f816f89` (Kevin) | Fixed: a new snapshot from the same module keeps the reader's place. |
| — | Harness | A non-string protocol op raises an unhandled TypeError | Kevin Schillinger | 2026-11-01 | 2026-11-01 | `f816f89` (Kevin) | Socket readers didn't handle the TypeError. Fixed: the message is refused with a ProtocolError. |
| — | CTC Office | Leaving maintenance mode clears the switch commands | Landis Strohecker | 2026-11-02 | 2026-11-02 | `bf6412a` (Landis) | A maintenance switch must hold until the CTC releases it (Kevin, Nov 2). |
| — | Train Controller | An engine failure latches while holding speed on a grade over 1% | Ivan Zheng | 2026-10-27 | 2026-11-03 | `b1cffb1` (Kevin), `35ce5d8` (Jonathan) | A train holding 5 m/s up Green 93's 2% grade latched an engine failure. Detection was reworked Nov 3 and Nov 11. Confirmed fixed by Kevin, Dec 9. |
| F35 | Harness | 10× runs at about 5× | Kevin Schillinger | 2026-10-29 | 2026-11-10 | `cede5cb`, `0345b24`, `e139fa0`, `3f1cb31` (Kevin), `61e7796` (Landis) | On a 4-CPU VM, a tick's round trip averaged 31.7 ms against a 10 ms budget. Fixed over Nov 3–10: no per-tick disk sync, a faster Pi codec, cheaper PLC scans and redraws, load shedding, and better tick pacing. |
| F4 | Harness | The Last outputs hint text runs through its border | Kevin Schillinger | 2026-10-29 | 2026-11-11 | `361de19` (Kevin) | Fixed: the empty state is centred at its own size. |
| F7 | Harness | *Show window* doesn't raise the module window on Windows | Kevin Schillinger | 2026-10-29 | 2026-11-11 | `361de19` (Kevin) | Windows only flashed the taskbar icon. Fixed: the harness lets the module take the foreground first. |
| F11 | Track Controller SW | The clock reads `--:--:--` while paused | Harry Tye | 2026-10-29 | 2026-11-11 | `5c9aeca` (Kevin) | Fixed: every module shows the clock as the harness does. |
| TC-1 | Train Controller SW | A Green train runs over its speed limit after dispatch | Jonathan Tsang | 2026-10-30 | 2026-11-11 | `b1cffb1` (Kevin), `35ce5d8` (Jonathan) | 34.9 mph in a 24.9 mph block about 50 s after dispatch. Fixed by the engine-failure rework (Ivan, Dec 9). JIRA SCRUM-141 is still to be closed. |
| CTC-2 | CTC Office | Three Green trains stall | Landis Strohecker | 2026-10-24 | 2026-11-11 | `57614d2`, `d55239a` (Kevin); `b1cffb1` (Kevin), `35ce5d8` (Jonathan) | Joint with Harry. The gap rule (Oct 27–28) cleared the stall; the three-train tests then failed only on the engine-failure false alarm, since fixed. Re-checked Dec 9: the scheduled runs with two and three Green trains, alone and beside as many Red trains, all pass. |
| F3 | CTC Office | The window's bottom edge is under the taskbar at its default size | Landis Strohecker | 2026-10-29 | 2026-12-04 | `2a161d3` (Kevin), on `hw_pi_test` | The fix is to the shared window sizing. Confirmed for the CTC by Kevin and Ivan, Dec 9. Not yet on `development`. |
| F15 | Track Controller HW | The window is titled "CTC / Train System — Track Controller" | Braden Bosilovich | 2026-10-29 | 2026-12-08 | `66c9f57` (Ivan), on `hw_pi_test` | Fixed: titled "HW Track Controller". Not yet on `development`. |

## 6. Open bugs (16)

| ID | Module | Bug | Owner | Reported | Fixed | Fix | Details |
| --- | --- | --- | --- | --- | --- | --- | --- |
| INPUT-1 | Track Controller HW | A block missing from the occupancy report counts as clear | Braden Bosilovich | 2026-10-24 | | | Unsafe if a report drops a block. A HW fix is on `feature/input1-reported-blocks` (`e377692`, Oct 31) but was never merged. The SW variant was left to Harry. |
| test_hw_language | Track Controller SW | HW PLC programs fail on the SW controller | Harry Tye | 2026-10-27 | | | Three tests fail because `SPD_n_b`, `MAINT` and `FAIL_n` aren't SW inputs. Tracked in JIRA as SCRUM-135. |
| F5 | Harness | The Last outputs picker has no placeholder | Kevin Schillinger | 2026-10-29 | | | Its popup is also monospace and wider than the field. |
| F6 | Harness | Last outputs says "No outputs selected" with a module selected | Kevin Schillinger | 2026-10-29 | | | Seen with CTC Office selected before the first tick. |
| F36 | Harness | Last outputs shows only about three lines of output | Kevin Schillinger | 2026-10-29 | | | |
| F8 | Track Controller SW | No way to load starter programs for a whole line from the UI | Harry Tye | 2026-10-29 | | | Only GTC-01 has a sample program, so five Green programs must be written by hand before the CTC can dispatch on Green. A load function exists (`829c842`) but nothing in the window calls it. |
| F9 | Track Controller SW | *New*'s tooltip promises the layout but makes an empty buffer | Harry Tye | 2026-10-29 | | | The tooltip reads "Start from this controller's layout". |
| F10 | Track Controller SW | Title, program name and vital file name are cut off | Harry Tye | 2026-10-29 | | | "Track Cont…", "PLC program —…" and "vi…lc". |
| F12 | Track Controller SW | A line number is drawn below the editor | Harry Tye | 2026-10-29 | | | The gutter number sits outside the editor's panel. |
| F13/F14 | Track Controller SW | Pickers cut off their text | Harry Tye | 2026-10-29 | | | "Crossing :", "Block 1 (", "GTC-05 · R101 – W". Possibly the small test screen only. |
| F17 | Track Controller HW | The Wayside picker shows "Re…" | Braden Bosilovich | 2026-10-29 | | | Rendered Dec 9 at 1440 × 900 and 736 × 460: still cut off at both sizes. |
| F18 | Track Controller HW | The XING-11 label is drawn over signal 9's label | Braden Bosilovich | 2026-10-29 | | | Rendered Dec 9: Red-1's diagram reads "SIG-XING-11 · DOWN" at both sizes. |
| F29 | Track Model | The Station and Beacon columns cut off their text | Deni Ephraim | 2026-10-29 | | | "EDGEBR…". Possibly the small test screen only. |
| F30 | CTC Office | A train at its destination still reads *En route* | Landis Strohecker | 2026-10-29 | | | Shown even under "At its destination, block 88". |
| F33 | CTC Office | Notices push the layout down mid-interaction | Landis Strohecker | 2026-10-29 | | | By 56 to 86 px, so clicks land on the wrong control. |
| F34 | CTC Office | A held switch shows no reason | Landis Strohecker | 2026-10-29 | | | With a train on Red 16, switch 15 shows commanded reverse and reported normal with no explanation. The hold itself is correct. |

## 7. Review items not counted as bugs

| ID | Item | Why not counted |
| --- | --- | --- |
| F16 | Track Controller HW heading runs into the NOT READY badge | Not reproduced: rendered Dec 9 at 1440 × 900 and 736 × 460, and not seen on native Windows |
| F19 | Track Controller HW dashed switch legs run into the legend | Not reproduced: at both rendered sizes the legs stop above the legend |
| F24 | Train Controller authority readout says GREEN for both lines | Not a bug: the readout is in a debugging panel |
| F26 | Train Controller acceleration reads 0.00 while speeding up | Not a bug: the same debugging panel |
| F27 | Train Model header shows real company logos | Intended (Kevin, Oct 31) |
| HW-1 | Red PLC programs were integration copies | A request; Braden's own programs were delivered in `a5bd465` (Oct 26) |
| SW-2 | Green starter program decisions | Design decisions for Harry and Landis |
| PI-1 | Physical Raspberry Pi prerequisites | Setup and measurement work |
| — | SW and HW variants handle a CTC maintenance switch command differently | A design question (Oct 30), not yet answered |

## 8. Tracking in JIRA

The team tracks defects in JIRA. These bugs are being entered there with the
label `integration-review`;
[jira/integration-review-bugs.csv](jira/integration-review-bugs.csv) holds
them in JIRA's import format, leaving out the two already tracked
(SCRUM-135, SCRUM-141).

A separate JIRA export of Dec 9
([jira/Track_Overflow_Jira_Bug.md](jira/Track_Overflow_Jira_Bug.md)) holds 28
bug reports, 22 of them filed from a full-system run on Nov 9. Several of
those still say To Do but have a fixing commit on `development`:

| JIRA | Finding | Fix | Evidence |
| --- | --- | --- | --- |
| SCRUM-129 | Route requests never reach a Track Controller | Release 1.0 (Nov 13) | The harness now carries route requests to both controllers |
| SCRUM-139 | A train overrunning onto a points block is lost | `be27860` (Landis, Nov 10) | Commit message names the finding |
| SCRUM-140 | Authority can end on the block that locks its switch | `be27860` | Commit message names the finding |
| SCRUM-144 | Yard releases bunch after a hold | `be27860` | Commit message names the finding |
| SCRUM-145 | Intermittent 10× clock test failure | `be27860` | Commit message names the finding |
| SCRUM-133 | No route-request input in the SW controller | `746b2ce` (Harry, Nov 10) | To be confirmed by Harry |
| SCRUM-137, SCRUM-138 | Red switches set too late | `7563ff6` (Braden, Nov 11), `e2a1fd7` (Nov 5) | To be confirmed by Braden |
