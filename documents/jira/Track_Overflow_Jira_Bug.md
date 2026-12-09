# Track Overflow Jira Bug Reports

Exported December 9, 2026 from the [Track Overflow Jira project](https://trackoverflow.atlassian.net/browse/SCRUM).

**28 reports** · 1 In Progress · 22 To Do · 5 Done

Jira records these reports as Tasks. The export includes every visible project issue across all statuses with the `bug` label or a title beginning with `Bug` (case-insensitive). Jira priority appears in the index. Severity, where reported, appears in the issue description.

## Issue index

| Issue | Summary | Status | Jira priority | Assignee |
| --- | --- | --- | --- | --- |
| [SCRUM-82](#scrum-82) | Bug:Holding Space can apply the emergency brake | In Progress | High | Kevin Schillinger |
| [SCRUM-129](#scrum-129) | BUG:Harness Route requests never reach a Track Controller | To Do | Highest | Kevin Schillinger |
| [SCRUM-130](#scrum-130) | BUG:Harness Test assumes POSIX paths | To Do | Low | Kevin Schillinger |
| [SCRUM-131](#scrum-131) | BUG:TrackCtrlSW Starter throws switch 76 reverse behind an outbound train | To Do | Highest | Harry Tye |
| [SCRUM-132](#scrum-132) | BUG:TrackCtrlSW Vital lock sits on the listed block, not the points | To Do | Highest | Harry Tye |
| [SCRUM-133](#scrum-133) | BUG:TrackCtrlSW No route-request input in the module or PLC | To Do | High | Harry Tye |
| [SCRUM-134](#scrum-134) | BUG:TrackCtrlSW Starter sets switches only once the train is on the approach block | To Do | High | Harry Tye |
| [SCRUM-135](#scrum-135) | BUG:TrackCtrlSW HW programs no longer run on SW | To Do | High | Harry Tye |
| [SCRUM-136](#scrum-136) | BUG:TrackCtrlSW Lights show RED to a train with authority | To Do | Low | Harry Tye |
| [SCRUM-137](#scrum-137) | BUG:TrackCtrlHw Red 15 can never be set for 16 to 1 | To Do | Highest | Braden Bosilovich |
| [SCRUM-138](#scrum-138) | BUG:TrackCtrlHw Other Red switches have the same late rule | To Do | High | Braden Bosilovich |
| [SCRUM-139](#scrum-139) | BUG:CTC A train that overruns onto a switch's points block is lost | To Do | Highest | Landis Strohecker |
| [SCRUM-140](#scrum-140) | BUG:CTC Authority can end on the block that locks the switch it waits for | To Do | Highest | Landis Strohecker |
| [SCRUM-141](#scrum-141) | BUG:CTC Trains enter lower-limit blocks well over the limit | To Do | High | Landis Strohecker |
| [SCRUM-142](#scrum-142) | BUG:CTC Zero stopping margin still overruns by 1 to 2 m | To Do | High | Landis Strohecker |
| [SCRUM-143](#scrum-143) | BUG:CTC Schedule stop order forces extra laps | To Do | High | Landis Strohecker |
| [SCRUM-144](#scrum-144) | BUG:CTC Yard releases bunch after a hold | To Do | High | Landis Strohecker |
| [SCRUM-145](#scrum-145) | BUG:CTC Intermittent timing failure in test_ten_x_runs_faster | To Do | Low | Landis Strohecker |
| [SCRUM-146](#scrum-146) | BUG:CTC Red release test fails, predating integration changes | To Do | High | Landis Strohecker |
| [SCRUM-147](#scrum-147) | BUG:Train-Ctrl_HW Doors open at any stand on a station block | To Do | High | Ivan Zheng |
| [SCRUM-148](#scrum-148) | BUG:Train-Ctrl_HW Signal aspect is display only | To Do | Low | Ivan Zheng |
| [SCRUM-149](#scrum-149) | BUG:TrackModel Temperature stays 0.0 and heaters off in a headless run | To Do | Low | Deni Ephraim |
| [SCRUM-150](#scrum-150) | BUG:TrackModel A full train boards in one tick | To Do | Low | Deni Ephraim |
| [SCRUM-81](#scrum-81) | BUG ValueField.qml | Done | High | Kevin Schillinger |
| [SCRUM-87](#scrum-87) | BUG:Train-Ctrl_HW UI | Done | Low | Ivan Zheng |
| [SCRUM-88](#scrum-88) | BUG:Train-Ctrl_HW UI | Done | High | Ivan Zheng |
| [SCRUM-93](#scrum-93) | BUG:Train-Ctrl_HW Desync between targeted speed and actual speed (actual is +1 faster) | Done | Medium | Jonathan Tsang |
| [SCRUM-151](#scrum-151) | BUG: Train Model windows extend below the Windows work area at 720 × 450 (TM-17) | Done | Medium | Kevin Schillinger |

## In Progress (1)

### SCRUM-82

**Bug:Holding Space can apply the emergency brake**

- **Jira issue** [SCRUM-82](https://trackoverflow.atlassian.net/browse/SCRUM-82)
- **Status** In Progress
- **Jira priority** High
- **Assignee** Kevin Schillinger
- **Reporter** Kevin Schillinger
- **Created** 2026-10-03
- **Updated** 2026-12-04

**(SafetyButton).** Pressing apply moves focus to CONFIRM. If the OS sends a held key as repeated release+press pairs, the repeats arm and confirm in a loop: six confirmations in my test. If it sends only repeated presses, the button just arms. I  haven't checked which one Windows 11 does.

## To Do (22)

### SCRUM-129

**BUG:Harness Route requests never reach a Track Controller**

- **Jira issue** [SCRUM-129](https://trackoverflow.atlassian.net/browse/SCRUM-129)
- **Status** To Do
- **Jira priority** Highest
- **Assignee** Kevin Schillinger
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding H1 · Severity: Critical**

**Where:** `common/harness/wayside_edges.py:135-139` maps only `sent["switch_commands"]`. `route_requests`, sent by `CTC-Office/ctc/model.py:1426`, is dropped.

**Observed:** Run A: CTC requests Red 15 reverse for 14,644 s while the wayside commands normal. CTC requests Green 76 normal for 13,756 s while the wayside commands reverse.

**Expected:** Delivered every step, per the proposal `truth/_inbox/.../20261104-1038-switch-route-request.md` ("not yet wired").

**Proof:** Run B carries them and Green completes. The test merged them into `switch_commands`. Do not ship it that way: `TrackCtrlSW/track_ctrl/module.py:16-18` treats any CTC switch command as maintenance mode. It needs its own field.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-130

**BUG:Harness Test assumes POSIX paths**

- **Jira issue** [SCRUM-130](https://trackoverflow.atlassian.net/browse/SCRUM-130)
- **Status** To Do
- **Jira priority** Low
- **Assignee** Kevin Schillinger
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding H2 · Severity: Low**

**Where:** `common/harness/tests/test_review_scenarios.py:334`

**Observed:** On Windows: `'\\tmp\\review.json' != '/tmp/review.json'`. 225 others in that suite passed; two more failures are under C8.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-131

**BUG:TrackCtrlSW Starter throws switch 76 reverse behind an outbound train**

- **Jira issue** [SCRUM-131](https://trackoverflow.atlassian.net/browse/SCRUM-131)
- **Status** To Do
- **Jira priority** Highest
- **Assignee** Harry Tye
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding S1 · Severity: Critical · Track Controller SW, Green**

**Where:** `TrackCtrlSW/track_ctrl/controller.py:754` generates `NOT OCC_77 AND OCC_78`. It reads any train on 78 as heading to 77, but outbound trains run 77 to 78.

**Observed:** Moved reverse at t=163, 343, 523 and 1200 s with only an outbound train on 78. The move at 1200 s started the Green lockup (G5 stuck on 76 from t=1216; G6–G9 and later G1–G3 queued behind it).

**Expected:** Reverse only for a train actually returning 78 to 77 to 101. The program has no direction information, so this needs route requests (see S3).

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-132

**BUG:TrackCtrlSW Vital lock sits on the listed block, not the points**

- **Jira issue** [SCRUM-132](https://trackoverflow.atlassian.net/browse/SCRUM-132)
- **Status** To Do
- **Jira priority** Highest
- **Assignee** Harry Tye
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding S2 · Severity: Critical · Track Controller SW, Green**

**Where:** `TrackCtrlSW/track_ctrl/vital.py:229`, `terms = [f"OCC_{switch}"]`. Already open as E7 in `TrackCtrlSW/INTEGRATION_DISCREPANCIES.md`. Applies where listed block and points differ: 12, 58, 62, 76.

**Observed:** G5 on 76 locks switch 76 reverse, with its points at 77 clear, for 13,740 s. Run B: a train standing on 12 held switch 12 normal for 83 s (t=6083 to 6165) while another train on 1 needed reverse; it moved the second 12 cleared.

**Decision needed:** E7 notes that dropping the listed-block lock is less restrictive, so this is the owner's call.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-133

**BUG:TrackCtrlSW No route-request input in the module or PLC**

- **Jira issue** [SCRUM-133](https://trackoverflow.atlassian.net/browse/SCRUM-133)
- **Status** To Do
- **Jira priority** High
- **Assignee** Harry Tye
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding S3 · Severity: High · Track Controller SW, Green**

**Where:** `REQSW`/`REQREV` appear nowhere in `TrackCtrlSW`, `TrackCtrlHw` or `common`.

**Expected:** Precedence from the proposal: train on points, then maintenance command, then request, then the program's own rule.

Related: H1 (harness drops route requests), S1, B1, B2.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-134

**BUG:TrackCtrlSW Starter sets switches only once the train is on the approach block**

- **Jira issue** [SCRUM-134](https://trackoverflow.atlassian.net/browse/SCRUM-134)
- **Status** To Do
- **Jira priority** High
- **Assignee** Harry Tye
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding S4 · Severity: High · Track Controller SW, Green**

**Observed:** Run A, CTC request against wayside command: Green 76 138 s (t=673-810) and 99 s; Green 28 171 s (t=1932-2102) and 71 s twice; Green 85 15-17 s; Green 12 16-20 s. The CTC cuts authority at each, so trains slow down.

**Proof:** With route requests, in Run B, only Green 12 still shows a mismatch.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-135

**BUG:TrackCtrlSW HW programs no longer run on SW**

- **Jira issue** [SCRUM-135](https://trackoverflow.atlassian.net/browse/SCRUM-135)
- **Status** To Do
- **Jira priority** High
- **Assignee** Harry Tye
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding S5 · Severity: High · Track Controller SW, Green**

**Where:** `TrackCtrlSW/tests/test_hw_language.py`: 3 failures out of 226.

**Observed:** `SPD_1_0 is not an input of GTC-01`, 200 diagnostics on `green_wayside_1.plc`. The name-match test also lists `MAINT` and `FAIL_n` as differing.

**Expected:** One program runs on either variant (REQ-INTF-009, item A5 in the discrepancies file).

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-136

**BUG:TrackCtrlSW Lights show RED to a train with authority**

- **Jira issue** [SCRUM-136](https://trackoverflow.atlassian.net/browse/SCRUM-136)
- **Status** To Do
- **Jira priority** Low
- **Assignee** Harry Tye
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding S6 · Severity: Low · Track Controller SW, Green (also applies to HW)**

**Observed:** Run A: 12 entries into a light's block on RED at up to 18 m/s with positive authority. Examples: G1 76 to 77 (t=144), R1 32 to 33 (t=181), G1 62 to 63 (t=2358). G4 saw RED for 14 block entries in a row, 85 to 99. Also applies to HW (`BLOCKED_15`).

**Question:** Should a train see RED from its own protection? See T2.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-137

**BUG:TrackCtrlHw Red 15 can never be set for 16 to 1**

- **Jira issue** [SCRUM-137](https://trackoverflow.atlassian.net/browse/SCRUM-137)
- **Status** To Do
- **Jira priority** Highest
- **Assignee** Braden Bosilovich
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding B1 · Severity: Critical · Track Controller HW, Red (Braden Bosilovich, Harry Tye)**

**Where:** `TrackCtrlHw/data/plc/red_wayside_1_integration_test.plc:43`, `AUTO_15 := (OCC_1 OR CLOSED_15) AND NOT OCC_15 AND NOT CLOSED_1`, and line 47, `LOCK_15 := OCC_15 OR OCC_16`.

**Observed:** R1 stops on 16 at t=509 needing 16 to 1. The rule only sees a train already on 1, and R1 standing on 16 locks the switch. Stuck 14,447 s; the scheduler holds R2 to R10 behind it.

**Expected:** Set from the route request before the train reaches 16. These test programs are marked as not Braden's and need replacing or approving (`TrackCtrlHw/INTEGRATION.md`).

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-138

**BUG:TrackCtrlHw Other Red switches have the same late rule**

- **Jira issue** [SCRUM-138](https://trackoverflow.atlassian.net/browse/SCRUM-138)
- **Status** To Do
- **Jira priority** High
- **Assignee** Braden Bosilovich
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding B2 · Severity: High · Track Controller HW, Red (Braden Bosilovich, Harry Tye)**

**Where:** `AUTO_27`, `AUTO_32`, `AUTO_38`, `AUTO_43` (wayside 2, lines 33-69) and `AUTO_52` (wayside 3, line 28).

**Observed:** Red 52: CTC requested reverse for 67 s (t=244-310) before the program moved it at OCC_66. Route requests also need adding here (S3).

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-139

**BUG:CTC A train that overruns onto a switch's points block is lost**

- **Jira issue** [SCRUM-139](https://trackoverflow.atlassian.net/browse/SCRUM-139)
- **Status** To Do
- **Jira priority** Highest
- **Assignee** Landis Strohecker
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding C1 · Severity: Critical · CTC Office**

**Where:** `CTC-Office/ctc/model.py:958-963`, `_straight_on`, added in commit `800b3f5`. It requires exactly one neighbour besides the block the train came from.

**Observed:** Run B, t=4143: R3 came 15 to 16 and rolled onto 17. Block 16's other neighbours are 1 and 17, so it returns None and R3 goes to `lost_trains`. It gets no suggestion for the remaining 10,816 s, and Red stops there.

**Expected:** Follow the train using the reported switch position (Red 15 normal, so 17).

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-140

**BUG:CTC Authority can end on the block that locks the switch it waits for**

- **Jira issue** [SCRUM-140](https://trackoverflow.atlassian.net/browse/SCRUM-140)
- **Status** To Do
- **Jira priority** Highest
- **Assignee** Landis Strohecker
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding C2 · Severity: Critical · CTC Office**

**Where:** `CTC-Office/ctc/routing.py:366-368`. `keep_gap` only looks at neighbours of the end block, so G4 on 78 did not count.

**Observed:** G5 authorized into 76 and R1 stopped on 16, each with its own switch set against it. Neither switch can then move.

**Expected:** End authority one block earlier when the switch is wrong and the end block is its listed or points block.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-141

**BUG:CTC Trains enter lower-limit blocks well over the limit**

- **Jira issue** [SCRUM-141](https://trackoverflow.atlassian.net/browse/SCRUM-141)
- **Status** To Do
- **Jira priority** High
- **Assignee** Landis Strohecker
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding C3 · Severity: High · CTC Office**

**Where:** `CTC-Office/ctc/model.py:1146-1152` uses only the train's own block limit. That matches truth `suggested-speed-under-block-limit`, so changing it needs a decision.

**Observed:** Run B: 1,190 train-seconds over the limit across 25 blocks. Peaks in m/s: Green 86 18.0 against 6.94, 101 18.0 against 7.22, 27 18.0 against 8.33, 102 15.8 against 7.78, 117 7.1 against 4.17, 67 18.0 against 11.11.

**Expected:** A train reaches each block at or under its limit. It only learns the new limit on entry, so slowing must start one block sooner.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-142

**BUG:CTC Zero stopping margin still overruns by 1 to 2 m**

- **Jira issue** [SCRUM-142](https://trackoverflow.atlassian.net/browse/SCRUM-142)
- **Status** To Do
- **Jira priority** High
- **Assignee** Landis Strohecker
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding C4 · Severity: High · CTC Office**

**Observed:** R3 entered 50 m block 16 at 10.0 m/s and stopped 1.0 m into 17. G10 stopped 1.7 m into block 9, next to G9 on 8.

**Cause:** Braking needs about 49 m from 10 m/s. The brake starts roughly 2 m after the boundary (estimated from 1 Hz data), because the new authority passes through the modules one tick per hop.

**Decision needed:** No margin was chosen. Allowing for that reaction distance (speed times about 0.2 to 0.3 s) is a different thing from a safety margin, but it is the owner's call. Not changed.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-143

**BUG:CTC Schedule stop order forces extra laps**

- **Jira issue** [SCRUM-143](https://trackoverflow.atlassian.net/browse/SCRUM-143)
- **Status** To Do
- **Jira priority** High
- **Assignee** Landis Strohecker
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding C5 · Severity: High · CTC Office**

**Where:** `utils/schedule_v4.json` lists stops by ascending block number; `CTC-Office/ctc/scheduler.py` visits them in that order.

**Observed:** Green runs one way, 12 down to 1 then 13 up, so 2 then 9 needs another lap. G1's path is 520 blocks. PIONEER is due at 60 s in the file, planned for 1,342 s, reached at 1,818 s. R1's path is 205 blocks and goes round by 66 before SHADYSIDE. Median lateness against the file in Run B: 5,300 s.

**Decision needed:** Is the file's order meant to be the visiting order?

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-144

**BUG:CTC Yard releases bunch after a hold**

- **Jira issue** [SCRUM-144](https://trackoverflow.atlassian.net/browse/SCRUM-144)
- **Status** To Do
- **Jira priority** High
- **Assignee** Landis Strohecker
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding C6 · Severity: High · CTC Office**

**Where:** `_scheduler_holds` and `_release` in `CTC-Office/ctc/model.py`. Space is enforced, but not headway after a hold.

**Observed:** G3 leaves at 360 s. G4, due 540 s, waits until 1,038 s. Then G4 to G7 leave at 1,038, 1,061, 1,095 and 1,129 s, against a 180 s headway. G4 and G5 were 23 s apart when the lockup began.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-145

**BUG:CTC Intermittent timing failure in test_ten_x_runs_faster**

- **Jira issue** [SCRUM-145](https://trackoverflow.atlassian.net/browse/SCRUM-145)
- **Status** To Do
- **Jira priority** Low
- **Assignee** Landis Strohecker
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding C7 · Severity: Low · CTC Office**

**Observed:** CTC test suite: 292 of 293 pass. `test_ten_x_runs_faster` is an intermittent timing failure.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-146

**BUG:CTC Red release test fails, predating integration changes**

- **Jira issue** [SCRUM-146](https://trackoverflow.atlassian.net/browse/SCRUM-146)
- **Status** To Do
- **Jira priority** High
- **Assignee** Landis Strohecker
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding C8 · Severity: High · CTC Office**

**Where:** `common/harness/tests/test_red_owner_diagnostics.py:147`, `test_review_red_trains_go_out_together[2]` and `[3]`.

**Observed:** `('to yard', 1, 7, 56)` where `('held', 1, 7, 56)` is expected. Same failure on `78baaab`. Either the test is stale or `CTC-Office/ctc/scheduler.py` regressed; not yet determined which.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-147

**BUG:Train-Ctrl_HW Doors open at any stand on a station block**

- **Jira issue** [SCRUM-147](https://trackoverflow.atlassian.net/browse/SCRUM-147)
- **Status** To Do
- **Jira priority** High
- **Assignee** Ivan Zheng
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding T1 · Severity: High · Train Controller (owner unassigned in truth)**

**Where:** `Train-Ctrl_HW/train_ctrl/control.py:720`: beacon, authority 0, speed command 0 and at a stand. Both lines run this code.

**Observed:** Run B: 19 door openings that were not the CTC's next stop. G7 at DORMONT (t=1263), G6 at MT LEBANON (1289), G8 at DORMONT (1370), G10 at CENTRAL (3451) and EDGEBROOK (3950), G1 at PIONEER (5187). Eight are at OVERBROOK as trains retire. Run A: R1 at HERRON AVE, t=509.

**Expected:** D020: trains stop at scheduled stations only. The controller cannot see the schedule, so the fix needs agreeing with the CTC.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-148

**BUG:Train-Ctrl_HW Signal aspect is display only**

- **Jira issue** [SCRUM-148](https://trackoverflow.atlassian.net/browse/SCRUM-148)
- **Status** To Do
- **Jira priority** Low
- **Assignee** Ivan Zheng
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding T2 · Severity: Low · Train Controller (owner unassigned in truth)**

**Where:** `next_signal` is only read for display in `Train-Ctrl_HW/train_ctrl/backend.py:450-452`.

**Question:** Is RED meant to have any effect in automatic mode? Related: S6.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-149

**BUG:TrackModel Temperature stays 0.0 and heaters off in a headless run**

- **Jira issue** [SCRUM-149](https://trackoverflow.atlassian.net/browse/SCRUM-149)
- **Status** To Do
- **Jira priority** Low
- **Assignee** Deni Ephraim
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding M1 · Severity: Low · Track Model (owner unassigned in truth)**

**Where:** `TrackModel/track_model/model.py:334` keeps the last heater state when no ambient arrives; `common/harness/edges.py:351` sends none.

**Observed:** `track_temp_c` is 0.0 for every section all run, and no heater ever comes on, although the on-threshold is 0.0 C. The test did not touch the window, which may be the intended source.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

### SCRUM-150

**BUG:TrackModel A full train boards in one tick**

- **Jira issue** [SCRUM-150](https://trackoverflow.atlassian.net/browse/SCRUM-150)
- **Status** To Do
- **Jira priority** Low
- **Assignee** Deni Ephraim
- **Reporter** Landis Strohecker
- **Created** 2026-11-10
- **Updated** 2026-12-04

**Finding M2 · Severity: Low · Track Model (owner unassigned in truth)**

**Where:** `TrackModel/track_model/model.py:479`, `min(waiting, capacity)`.

**Observed:** G1 boards 222 at PIONEER in a single tick at t=1818. Confirm this is intended.

---

Source: Schedule v4 Integration Findings, commit `f42a928`, branch `integrate/harness-into-development`, run 2026-11-09.

## Done (5)

### SCRUM-81

**BUG ValueField.qml**

- **Jira issue** [SCRUM-81](https://trackoverflow.atlassian.net/browse/SCRUM-81)
- **Status** Done
- **Jira priority** High
- **Assignee** Kevin Schillinger
- **Reporter** Kevin Schillinger
- **Created** 2026-10-03
- **Updated** 2026-12-04
- **Resolution** Done (2026-10-06)

Two issues 

#### Decimal Point

The field silently drops the . due to the validator 

Reproduce: Decimal value entry 

#### No negative value check

The field allows for a negative value to be entered. Not a bug necessarily but a known issue for the train model. Waiting on group feedback to check if negatives can be disallowed across the board. 

Reproduce: Negative value entry

### SCRUM-87

**BUG:Train-Ctrl_HW UI**

- **Jira issue** [SCRUM-87](https://trackoverflow.atlassian.net/browse/SCRUM-87)
- **Status** Done
- **Jira priority** Low
- **Assignee** Ivan Zheng
- **Reporter** Ivan Zheng
- **Created** 2026-10-05
- **Updated** 2026-12-04
- **Resolution** Done (2026-10-09)

E-brake gets pulled when any of the failure modes are set to true

### SCRUM-88

**BUG:Train-Ctrl_HW UI**

- **Jira issue** [SCRUM-88](https://trackoverflow.atlassian.net/browse/SCRUM-88)
- **Status** Done
- **Jira priority** High
- **Assignee** Ivan Zheng
- **Reporter** Ivan Zheng
- **Created** 2026-10-05
- **Updated** 2026-12-04
- **Resolution** Done (2026-10-09)

E-brake state from the train model section in the test ui doesn’t update the actual state of the e-brake in the main ui

### SCRUM-93

**BUG:Train-Ctrl_HW Desync between targeted speed and actual speed (actual is +1 faster)**

- **Jira issue** [SCRUM-93](https://trackoverflow.atlassian.net/browse/SCRUM-93)
- **Status** Done
- **Jira priority** Medium
- **Assignee** Jonathan Tsang
- **Reporter** Jonathan Tsang
- **Created** 2026-10-06
- **Updated** 2026-12-04
- **Resolution** Done (2026-10-09)

_No description was entered in Jira._

### SCRUM-151

**BUG: Train Model windows extend below the Windows work area at 720 × 450 (TM-17)**

- **Jira issue** [SCRUM-151](https://trackoverflow.atlassian.net/browse/SCRUM-151)
- **Status** Done
- **Jira priority** Medium
- **Assignee** Kevin Schillinger
- **Reporter** Kevin Schillinger
- **Created** 2026-12-04
- **Updated** 2026-12-04
- **Resolution** Done (2026-12-04)

Environment: Windows 11 build 26300.9974 at 100% display scaling. Reproduced on Train Model source d5ae2d1, including with the VM viewer fullscreen.

Steps to reproduce

1. Set the Windows desktop to 720 × 450 with the taskbar visible.
2. Launch Train Model and Train Model Test UI in their normal windows.
3. Run TrainModel/tests/windows_startup_check.py and compare each outer frame with the usable Windows desktop.

Expected: Both window frames fit within the work area, and both launchers report PASS.  
Actual before the fix: Each outer frame measured 720 × 481 against a 720 × 402 work area, extending 79 px below the usable desktop. Both launcher checks failed, and controls near the bottom could be obscured. A 1440 × 960 desktop passed.

Cause and fix: The 720 × 450 client minimum prevented the window from shrinking to account for the taskbar and native window frame. The shared Windows startup code now lowers the client minimum when needed to fit the work area. The fix was pushed to hw_pi_test in commit 2a161d3. The original TM-17 checks passed at 720 × 450 and 1440 × 960, including icon presence, mouse confirmation of the passenger emergency brake, and keyboard submission of 10 kW.

Fix: https://github.com/Landiss04/Track-Overflow/commit/2a161d3160f7531a37bcf947036b9c78bdd27978   
Test plan: https://github.com/Landiss04/Track-Overflow/blob/2a161d3160f7531a37bcf947036b9c78bdd27978/documents/test_plan_train_model.md#L125

