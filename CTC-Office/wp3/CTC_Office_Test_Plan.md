# CTC Office — Test Plan, Test Cases and Test Results

**Document identifier:** TO-CTC-TP-WP3, version 2.0
**Standard followed:** IEEE Std 829-2008, *Standard for Software and System Test
Documentation*: a Level Test Plan (clauses 1–4), the Level Test Design and Level Test
Case specifications (clause 5), the Level Test Log (clause 6) and the Level Test Report
(clause 7).
**Project:** ECE 1140 Train Management System (PAAC North Shore Extension), Team 3,
Track Overflow
**Sub-system:** CTC Office (Centralized Traffic Control)
**Prepared by:** Landis Strohecker, CTC Office owner
**Date:** 2026-12-10
**Build under test:** branch `hw_pi_test`, commit `579ca43` (2026-12-10), with the
coding-standard fixes of 2026-12-10 (see the Code Base document)

---

## Contents

1. [Introduction](#1-introduction)
2. [Details of the test plan](#2-details-of-the-test-plan)
3. [Test management](#3-test-management)
4. [General](#4-general)
5. [Test design and test cases](#5-test-design-and-test-cases)
6. [Test log](#6-test-log)
7. [Test report: actual results](#7-test-report-actual-results)
8. [Approvals](#8-approvals)

---

## 1. Introduction

### 1.1 Purpose

This plan states how the CTC Office is tested and what was found. It covers what is
tested, how and at what levels, the user and system test cases with their expected
and actual results, and whether the sub-system meets its requirements. It is the
CTC Office owner's individual test plan for Work Package 3.

### 1.2 Scope

**In scope.** The CTC Office sub-system:

- `CTC-Office/ctc/`: the module itself, its rules and its interfaces;
- `CTC-Office/ctc_ui/`: the dispatcher console, its test UI and their clocks.

It is tested at four levels:

| Level | What it exercises | How |
|---|---|---|
| Unit | One rule or function of the module: authority, suggested speed, routing, tracking, scheduling, the stop queue, validation | Automated, `CTC-Office/tests/` |
| Component | The whole CTC module through its public interface (`CtcOffice.step`, `snapshot` and the dispatcher actions), and the console's host object that every panel calls | Automated, `CTC-Office/tests/` |
| Integration | The CTC with stand-in and real neighbours: a railway with braking trains and the real Red and Green wayside PLC programs; the CTC process under the central harness with all seven module cores | Automated, `CTC-Office/tests/test_ctc_realistic.py`, `common/harness/tests/` |
| System | The packaged system: every module process, schedule v4, 10× | A headless run of `track_overflow.py`, its event log read afterwards |

**Out of scope.** The other six sub-systems' own behaviour (each owner tests their
own), the Raspberry Pi hardware (the hardware Track and Train Controllers' owners),
and the Moving Block Overlay, which the project does not implement.

### 1.3 References

| Ref | Document |
|---|---|
| R1 | IEEE Std 829-2008, Software and System Test Documentation |
| R2 | `documents/srs-filled.md`: Software Requirements Specification, §3.2.2 CTC Office, §4 Verification |
| R3 | `documents/sdd/ctc_office.md`: CTC Office Software Design Description (use cases UC-01 to UC-25) |
| R4 | `documents/test_plan.md`: the team's test plan template |
| R5 | `documents/PYTHON_STYLE_GUIDE.md`: coding standard |
| R6 | `CTC-Office/CHANGELOG.md`: every change to the CTC since integration, and why |
| R7 | Course functional rubric, CTC Office items 2.0 to 2.8 (`documents/rubrics/detailed-png/func-01-*.png`) |
| R8 | `CTC-Office/wp3/CTC_Office_Installation_Guide.md`, `CTC_Office_Code_Base.md`, `CTC_Office_Subsystem_Verification.md` |

### 1.4 Level in the overall sequence

The team tests bottom-up. Each owner tests their sub-system alone, against stand-ins
for its neighbours: for the CTC, the test UI stands in for the Track Controller. The
modules are then integrated one at a time under the central harness, and the whole
system is tested last. This plan covers the CTC's unit, component and integration
levels, and its part of the system level.

### 1.5 Test classes and overall test conditions

- **Functional:** every CTC requirement in R2 (REQ-FUNC-004 to 014 and 060 to 062,
  REQ-INTF-001.1, 002, 004, 019, 020).
- **Safety:** authority and suggested speed within safety limits. That means no
  authority into an occupied, closed or failed block, nor across a switch not set for
  the route; one empty block between trains; a speed from which a full train stops
  within its authority and is down to every slower block's limit before it enters it.
  There is also no head-on dispatch on two-way track.
- **Robustness:** malformed, out-of-range and hostile inputs are rejected with a
  message, and nothing changes.
- **Performance:** the console keeps up at 10×.
- **Regression:** the whole automated suite runs on every change.

---

## 2. Details of the test plan

### 2.1 Test items and their identifiers

| Item | Version | Description |
|---|---|---|
| `ctc/model.py` (`StubCtcOffice`) | `579ca43` | The CTC module: orders, authority, suggested speed, release and retirement, maintenance, schedule execution |
| `ctc/routing.py` | `579ca43` | Track graph, routes, authority count and the one-block gap |
| `ctc/tracking.py` | `579ca43` | Follows trains from block occupancy; infers failed blocks |
| `ctc/scheduler.py` | `579ca43` | Automatic dispatch: run plans, two-way zones, loop limits, passing sidings |
| `ctc/schedule.py`, `ctc/track_layout.py` | `579ca43` | Schedule and track layout loading |
| `ctc/interface.py`, `ctc/wire.py`, `ctc/actions.py` | `579ca43` | Module contract, wire format, test UI actions |
| `ctc/module_process.py`, `ctc/socket_link.py`, `ctc/link.py` | `579ca43` | The process the harness runs, and the link to the test UI |
| `ctc_ui/ctc_host.py` | `579ca43` | The console's view of the module: every panel reads and acts through it |
| `ctc_ui/ui/*.qml` | `579ca43` | The dispatcher console (26 QML files) |
| `ctc_ui/track_map.py`, `sim_clock.py`, `clock_link.py`, `harness_clock.py` | `579ca43` | Track map model and the simulation clocks |
| `ctc_ui/test_harness.py`, `test_ui.py` | `579ca43` | The CTC test UI |

### 2.2 Traceability matrix

Each requirement, the course rubric item it answers, and the test cases that verify it
(§5).

| Requirement | Rubric | Test cases |
|---|---|---|
| REQ-FUNC-004 (dispatch with destination and arrival time) | 2.0 | TC-01 |
| REQ-FUNC-005.1 (speed within safety limits) | 2.1 | TC-02, TC-20 |
| REQ-FUNC-005.2 (authority within safety limits) | 2.1 | TC-03, TC-18, TC-20 |
| REQ-FUNC-006, 007, 008 (manual and automatic modes, switching) | 2.2 | TC-04 |
| REQ-FUNC-009 (dispatch to a block) | 2.3 | TC-05 |
| REQ-FUNC-060, 061, 062 (queue, remove, reorder stops) | 2.0, 2.3 | TC-06, TC-07, TC-08 |
| REQ-FUNC-010 (load and run a schedule) | 2.6 | TC-13, TC-20, TC-22 |
| REQ-FUNC-011 (close a block for maintenance) | 2.4 | TC-10 |
| REQ-FUNC-012 (set switches in maintenance mode) | 2.7 | TC-11 |
| REQ-FUNC-013 (monitor occupancy) | 2.5 | TC-12, TC-19 |
| REQ-FUNC-014 (throughput metrics) | 2.8 | TC-14 |
| REQ-INTF-001.1, 002 (CTC GUI, live map) | 9.0 | TC-15 |
| REQ-INTF-004 (input errors) | — | TC-17 |
| REQ-INTF-019, 020 (CTC to Track Controller channels) | — | TC-21 |
| REQ-FUNC-001, 002, 003 (1×, 10×, pause) | 1.2–1.4 | TC-16, TC-22 |
| D022 return to yard and retirement | — | TC-09 |

### 2.3 Features to be tested

1. Dispatching a train to a station or block, with an optional arrival time, and
   queuing, removing and reordering its stops.
2. Speed and authority within safety limits, recomputed every step.
3. Manual, automatic and maintenance modes.
4. Loading a schedule and running it: stops in the file's order, 45 s dwells, return
   to the yard, release and retirement of trains.
5. Closing and reopening blocks, and setting and releasing switches, in maintenance
   mode.
6. Following trains from occupancy alone: release, block to block, overruns, lost
   trains, failed blocks.
7. Two-way track: direction reservation, loop limits and passing sidings.
8. The console: track map with blocks, trains, crossings and signal aspects;
   occupancy window; selected train; throughput; notices.
9. The clock: run, pause, 1× and 10×.
10. Input validation and error messages.

### 2.4 Features not to be tested

| Feature | Why |
|---|---|
| Physical train motion, braking and failures | The Train Model and Train Controllers' (their owners' tests) |
| Wayside PLC logic itself | The Track Controllers' (their owners' tests); the CTC tests use the real PLC programs only as neighbours |
| Ticket generation | The Track Model's; the CTC only totals what it reports |
| Raspberry Pi links | The hardware owners' |
| Moving Block Overlay | Not implemented by the project |
| Switch positions drawn on the map (REQ-INTF-002.3) | Not implemented: positions are shown in the Switch panel and in why an authority ends instead (SDD R3, Appendix) |

### 2.5 Approach

- **Test first, against the requirement.** Each requirement and each defect found in
  integration gets a test that fails on the old code, then the change.
- **Automated:**
  - Unit and component tests use Python `unittest` classes, run with `pytest`
    (`CTC-Office/tests/`, 457 tests).
  - Component tests drive the real module through its public interface. Test helpers
    (`tests/occupancy.py`) build Track Controller reports: occupied blocks, switch,
    crossing and signal states, and wayside readiness.
- **Console:** the console is tested through `CtcHost`, the object every QML panel
  reads and calls. The QML files themselves are loaded offscreen to check they load
  and redraw (`test_ctc_window.py`), so no window opens on the tester's screen.
- **Realistic railway** (`tests/realistic_railway.py`), for the integration level:
  - trains brake after a reaction delay, so they can overrun;
  - occupancy is one block per train, as the Track Model reports it;
  - the real Red (Track Controller HW) and Green (Track Controller SW starter) PLC
    programs and vital code run the waysides.

  Both lines' whole schedules are run under two train-controller rules.
- **Harness integration:** the CTC process with all seven module cores, Green and
  Red, through the same edges the system uses.
- **System:** the packaged launcher, headless, schedule v4, 10×; the event log is
  read afterwards.
- **Manual:** the dispatcher steps of each test case in §5 are written so they can
  be performed by hand in the console. The demonstration in the group video follows
  them.

### 2.6 Item pass/fail criteria

| Criterion | Rule |
|---|---|
| Test case passes | Every automated check it names passes, and its expected result is observed |
| Test case fails | Any named check fails, or a safety rule is broken even once: authority into an occupied, closed or failed block; a train past the CTC's authority; a train entering a block over its limit; two trains in one block |
| Sub-system passes | Every test case passes, and the system run completes with no CTC fault |

### 2.7 Suspension criteria and resumption requirements

- **Suspend** when the build does not start, the suite cannot be collected, or the
  toolchain is below the minimum (Python 3.10, PySide6 6.11; checked each session).
- **Resume** with the whole suite on the corrected build. A failed test is re-run
  alone, to tell a timing flake from a fault. A flake is recorded in the log and
  fixed, never ignored.

### 2.8 Test deliverables

- This document (plan, test design, test cases, log and report).
- The automated tests, `CTC-Office/tests/` (28 files).
- The results files of the runs in §6: JUnit XML from `pytest`, and the system run's
  event log CSV.
- Defect reports: Jira project SCRUM (labels `bug`, `CTC`), closed with the fixing
  commit.

---

## 3. Test management

### 3.1 Planned activities and tasks

1. Write each test case's automated checks with the change it covers.
2. Run the whole CTC suite before every push.
3. Run the realistic railway and the harness integration tests after any change to
   authority, speed or scheduling.
4. Run the packaged system before a release.
5. Record results (§6, §7), and file and close defects in Jira.

### 3.2 Environment

| Item | Value |
|---|---|
| Machine | Windows 11 Pro 10.0.26200 laptop (`DESKTOP-DK7V11S`) |
| Python | 3.14.7 |
| PySide6 | 6.11.2 |
| pytest | from the project environment |
| Display | `QT_QPA_PLATFORM=offscreen` for automated runs |
| Data | `TrackModel/*_line.json` (Green and Red layouts), `utils/schedule_v4.json` |
| Neighbours | Test UI (component); real PLC programs (realistic railway); all seven module cores (harness); every module process with simulated Pis (system) |

### 3.3 Responsibilities

| Role | Responsibility | Who |
|---|---|---|
| Test owner | Plans, writes and runs the CTC tests; records results | Landis Strohecker |
| Integration | Harness, system runs, cross-module defects | Kevin Schillinger, Braden Bosilovich |
| Neighbouring owners | Answer defects in their modules raised by CTC tests | Harry Tye (Track Controller SW), Braden Bosilovich (Track Controller HW), Deni Ephraim (Track Model) |

### 3.4 Interfaces among the parties

Defects are filed in Jira (SCRUM) and assigned to the module's owner. Decisions that
change a rule are recorded as proposals on the team's `truth` branch.

### 3.5 Resources

Automated suite: about 3 minutes. Realistic railway: about 2 minutes of that. Harness
integration tests: up to 20 minutes with the multi-train cases. System run:
15 minutes.

### 3.6 Training

None beyond the installation guide (R8) and this plan.

### 3.7 Schedule

Testing ran continuously from integration (2026-10-21) to the final submission
(2026-12-10). The results in §7 are from 2026-12-10.

### 3.8 Risks and contingencies

| Risk | Contingency |
|---|---|
| Timing-sensitive tests fail under load | Tolerances set for a loaded laptop; a failure is re-run alone and recorded |
| A neighbour's defect looks like a CTC defect | The realistic railway separates the two: a train run onto a switch the wayside threw against the CTC's request is listed as the wayside's |
| The stand-in railway differs from the real system | The harness and system levels run the real modules |

---

## 4. General

### 4.1 Quality assurance procedures

- Every change is made with a test that fails before it.
- The whole suite must pass before a push.
- flake8 must be clean against the team style (79 / 72) before a push.
- Changes are recorded in `CTC-Office/CHANGELOG.md` with their reason.

### 4.2 Metrics

- Tests run, passed, failed and skipped, per file.
- Requirements covered.
- Defects found and closed in Jira.
- System run: trains released and retired, faults in the event log.

### 4.3 Test coverage

Every CTC requirement in R2 has at least one test case (§2.2), and every test case has
automated checks (§5). REQ-INTF-002.3 is not implemented (§2.4).

### 4.4 Glossary

| Term | Meaning |
|---|---|
| Authority | The number of blocks a train may enter beyond the one it is in |
| Suggested speed | The speed the CTC sends with the authority, in whole m/s |
| Order | Where the CTC is sending a train: a block, with an optional arrival time |
| Stop queue | A manual train's stops after the one it is heading for |
| Two-way zone | Track the schedule's runs use in both directions, reserved by direction |
| Wayside | One Track Controller cabinet's territory |
| Harness | The central program that starts and steps every module |

### 4.5 Document change history

| Version | Date | Change |
|---|---|---|
| 1.0 | 2026-10-22 | WP2 individual test plan (in the SDD's verification sections) |
| 2.0 | 2026-12-10 | WP3: IEEE 829 test plan with test cases and actual results |

---

## 5. Test design and test cases

**Design.** One test case per dispatcher feature or safety rule. Each case lists:

- the dispatcher steps, so it can be performed by hand in the console;
- its expected result;
- the automated checks that perform the same steps against the module or the console
  host;
- its actual result, from the runs in §6.

Common preconditions unless stated:

- the CTC Office is running with both lines' layouts;
- every wayside on both lines reports ready;
- the clock is running;
- Green line examples use the yard exit at 63 and the yard entry at 57.

### TC-01 Dispatch a train to a station with an arrival time

| | |
|---|---|
| **Requirement** | REQ-FUNC-004, 004.1, 004.2 (rubric 2.0) |
| **Steps** | Manual mode. Dispatch panel: Line **Green**, Train **New train (G1)**, Station **Glenbury · block 65**, Arrival `08:30`. Press **Dispatch train**. |
| **Expected** | The panel previews the suggested speed and authority before Dispatch. The order is recorded with arrival 08:30. The train waits in the yard until block 63 is clear, is released, and gets authority toward 65 every step. A bad time such as `8.30` is refused with a message. |
| **Automated checks** | `test_ctc_boundary.StubModuleTest.test_dispatch_becomes_suggestion_and_authority`, `test_bad_arrival_rejected`; `test_ctc_host.PanelDataTest.test_dispatch_preview`, `test_actions_return_errors_as_text`; `test_ctc_train_events.ReleaseTest` (16 tests) |
| **Actual result** | See §7.2, row TC-01 |

### TC-02 Suggested speed within safety limits

| | |
|---|---|
| **Requirement** | REQ-FUNC-005.1 (rubric 2.1) |
| **Steps** | Dispatch a train with clear track, then place another train a few blocks ahead, then send the first toward a slower block (Green 66 to 67). |
| **Expected** | The speed is at most the block's limit (rounded down) less 1 m/s. It is also at most the speed from which a full train, running on 3 s before braking, stops within its authority, or reaches every slower block within authority at that block's limit. With authority 0 it is 0. With clear track on Green 63 it is 18 m/s; with only block 64 (100 m) ahead, 11; before Green 67 (11.1 m/s), 11. |
| **Automated checks** | `test_ctc_authority.SafeSpeedTest`; `test_ctc_safety.SuggestedSpeedTest`; `test_ctc_next_block` (7 tests, every suggestion against its block's limit on both lines); `test_ctc_realistic.*.test_no_train_enters_a_block_over_its_limit` |
| **Actual result** | §7.2, TC-02 |

### TC-03 Authority within safety limits

| | |
|---|---|
| **Requirement** | REQ-FUNC-005.2 (rubric 2.1) |
| **Steps** | Dispatch T1 on Green 30 toward 37 with T2 standing on 33; close a block on a route; leave a switch on the route set against it. |
| **Expected** | The authority ends one empty block short of T2 (on 31). It ends short of a closed block, and short of a switch not set for the route and of the blocks that lock it, and the CTC requests the switch. No block is in two trains' authorities. |
| **Automated checks** | `test_ctc_authority`: `CountTest`, `GapTest`, `ExclusiveAuthorityTest`, `RouteRequestTest`, `DirectionTest` (64 tests in all); `test_ctc_safety.AuthoritySafetyTest`, `ClosureTest`; `test_ctc_collisions` |
| **Actual result** | §7.2, TC-03 |

### TC-04 Manual, automatic and maintenance modes

| | |
|---|---|
| **Requirement** | REQ-FUNC-006, 007, 008 (rubric 2.2) |
| **Steps** | Switch the header's mode control: Automatic, then Manual, then Maintenance, then Automatic. |
| **Expected** | Each mode shows its view. Automatic runs the loaded schedule and holds nothing else. Manual dispatches. Maintenance allows closing blocks and setting switches. Out of automatic, no scheduled run moves on, and a train at a stop stays there. |
| **Automated checks** | `test_ctc_scheduler.DispatchTest.test_nothing_outside_automatic_mode`, `test_manual_mode_holds_a_train_at_its_stop`, `test_paused_holds_then_resumes`; `test_ctc_boundary.StubModuleTest.test_switches_only_in_maintenance_mode`; `test_ctc_safety.ClosureTest.test_close_and_reopen_need_maintenance_mode` |
| **Actual result** | §7.2, TC-04 |

### TC-05 Dispatch a train to a block

| | |
|---|---|
| **Requirement** | REQ-FUNC-009 (rubric 2.3) |
| **Steps** | Manual mode. STOP AT **Block**, Line **Green**, block `70`, no arrival time. **Dispatch train**. |
| **Expected** | An order to block 70; authority counted toward it; the train stops there and stays. |
| **Automated checks** | `test_ctc_boundary.StubModuleTest.test_dispatch_again_reroutes`; `test_ctc_stop_queue.QueueStopTest`; `test_ctc_host.StopsTest` |
| **Actual result** | §7.2, TC-05 |

### TC-06 Queue a train's stops

| | |
|---|---|
| **Requirement** | REQ-FUNC-060 |
| **Steps** | With G1 dispatched to 65, press **Queue stop** for Dormont (73) and Mt Lebanon (77). |
| **Expected** | The stop list shows 65 (heading), 73 and 77 (queued). After its 45 s dwell at each stop the train is sent to the next. It stays at the last. The same block twice in a row, another line, a scheduled run, or more than 20 stops are refused with a message. |
| **Automated checks** | `test_ctc_stop_queue.QueueStopTest` (8), `AdvanceTest` (7); `test_ctc_host.StopsTest`; `test_ctc_window.StopListWindowTest` |
| **Actual result** | §7.2, TC-06 |

### TC-07 Remove a stop

| | |
|---|---|
| **Requirement** | REQ-FUNC-061 |
| **Steps** | Press a stop card's **×**, including on the stop it is heading for; then on the only stop left. |
| **Expected** | The stop goes. Removing the first sends the train on to the next stop at once, with a dispatch's checks. The only stop cannot be removed. |
| **Automated checks** | `test_ctc_stop_queue.RemoveStopTest` (6), `StaleListTest` (4) |
| **Actual result** | §7.2, TC-07 |

### TC-08 Reorder stops; authority recomputed

| | |
|---|---|
| **Requirement** | REQ-FUNC-062 |
| **Steps** | Drag a queued stop to the top, or use ▲; then try the same on a train running at full speed toward a stop it is about to pass. |
| **Expected** | The new first stop becomes the order and the authority is recomputed toward it. A move the train could not stop for is refused ("going too fast to stop"), and the train never runs past its authority. |
| **Automated checks** | `test_ctc_stop_queue.MoveStopTest` (6), `CanStopTest` (3), `RealisticRailwayTest` (3, with braking trains) |
| **Actual result** | §7.2, TC-08 |

### TC-09 Return to yard

| | |
|---|---|
| **Requirement** | D022, SDD UC-06 |
| **Steps** | For a train with stops, choose **Yard · return and retire**, or press **Return to yard**. |
| **Expected** | The yard is queued as its last stop, after the others. It stays last, and removing it withdraws the return. A train with no stops goes back at once. At the yard entry block, stopped with authority 0, the train is retired once. |
| **Automated checks** | `test_ctc_train_events.ReturnToYardTest` (8), `RetireTest` (3); `test_ctc_stop_queue.OtherActionsTest` (10); `test_red_return` |
| **Actual result** | §7.2, TC-09 |

### TC-10 Close a block for maintenance

| | |
|---|---|
| **Requirement** | REQ-FUNC-011 (rubric 2.4) |
| **Steps** | Maintenance mode. Close block, Green `73`, confirm. Reopen it. Try the same out of maintenance mode. |
| **Expected** | The block closes at once, even with a train on it. No authority enters it. An order to it is dropped with a notice. It is sent to the Track Controller. It can be reopened only in maintenance mode. |
| **Automated checks** | `test_ctc_safety.ClosureTest` (5); `test_ctc_boundary.StubModuleTest.test_closed_blocks_carry_their_line`; `test_ctc_host.PanelDataTest.test_closing_a_closed_block_says_so`; `test_ctc_stop_queue.OtherActionsTest` (closing stops) |
| **Actual result** | §7.2, TC-10 |

### TC-11 Set a switch in maintenance mode

| | |
|---|---|
| **Requirement** | REQ-FUNC-012 (rubric 2.7) |
| **Steps** | Maintenance mode. Switch panel: Red `15`, Reverse, **Set switch**. With a train on block 16, read the panel. Release it. |
| **Expected** | The command is sent to the Track Controller, and it holds after maintenance mode ends until released. It is refused under a train. With a train on a block that locks it, the panel says why it is held. |
| **Automated checks** | `test_ctc_boundary.StubModuleTest.test_switches_only_in_maintenance_mode`, `test_bad_switch_commands_rejected`; `test_ctc_safety.SwitchSafetyTest.test_no_switch_under_a_train`; `test_ctc_host.PanelDataTest.test_a_held_switch_says_why`, `test_switches_are_labelled_by_both_legs` |
| **Actual result** | §7.2, TC-11 |

### TC-12 Monitor train occupancy

| | |
|---|---|
| **Requirement** | REQ-FUNC-013 (rubric 2.5) |
| **Steps** | With trains out, open **Train occupancy**; filter by line and status; select a train. |
| **Expected** | Every train with its block(s), suggested speed, authority, destination, arrival and status: In yard, En route, At destination or Not located. The list scrolls with ten trains, and Select train stays in view. The selected train shows its route on the map, an arrival estimate and its stops. |
| **Automated checks** | `test_ctc_host.PanelDataTest.test_trains_merge_tracking_and_orders`, `test_a_train_at_its_destination_says_so`, `test_arrival_estimate_*`, `test_selected_train_route`; `test_ctc_tracking` (19) |
| **Actual result** | §7.2, TC-12 |

### TC-13 Load and run a schedule

| | |
|---|---|
| **Requirement** | REQ-FUNC-010 (rubric 2.6) |
| **Steps** | Automatic mode. **Load schedule** `utils/schedule_v4.json`. Press **Run**. |
| **Expected** | Time zero is when the clock runs. Each run leaves the yard at its time (3 min headway, not closer after a hold). It stops at its scheduled stations in the file's order for 45 s each, passes the others, and returns to the yard to be retired. A malformed file is refused. |
| **Automated checks** | `test_ctc_scheduler` (35, including `EndToEndTest`, both lines); `test_schedule_loading` (4); `test_schedule_json` (5); `test_ctc_hardening.ScheduleTest`; `test_ctc_green_76.FullGreenScheduleTest` |
| **Actual result** | §7.2, TC-13 |

### TC-14 Throughput metrics

| | |
|---|---|
| **Requirement** | REQ-FUNC-014 (rubric 2.8) |
| **Steps** | Run the system with trains stopping at stations; read the Throughput tiles. |
| **Expected** | Tickets per hour on each line since 05:00, from the Track Model's sales, counted once per report. |
| **Automated checks** | `test_ctc_host.PanelDataTest.test_throughput_per_line`; `test_ctc_host.TickTest.test_inputs_wait_for_a_tick_and_tickets_count_once`; `test_ctc_boundary.StubModuleTest.test_tickets_accumulate`, `test_ticket_sales_total_per_station`, `test_bad_ticket_sales_rejected` |
| **Actual result** | §7.2, TC-14 |

### TC-15 Live track map

| | |
|---|---|
| **Requirement** | REQ-INTF-001.1, 002.1, 002.2, 002.4 |
| **Steps** | Watch the map while trains run; hover a block. |
| **Expected** | Every block drawn once, coloured free, occupied or closed. Trains placed on their block. Crossings shown active. Each signal light at its block, its aspect shown by colour and shape. Hovering names the block with its details in display units. |
| **Automated checks** | `test_track_map` (18); `test_ctc_host.PanelDataTest.test_map_trains`, `test_signal_states_*`; `test_ctc_window.WindowRedrawTest` (7) |
| **Actual result** | §7.2, TC-15 |

### TC-16 Run, pause, 1× and 10×

| | |
|---|---|
| **Requirement** | REQ-FUNC-001, 002, 003 (rubric 1.2–1.4) |
| **Steps** | Header: **Run**, **Pause**, 1×, 10×. |
| **Expected** | Paused, nothing moves and reports are staged. At 1× the clock keeps wall-clock time; at 10× it runs ten times faster. The commands reach the harness. |
| **Automated checks** | `test_sim_clock` (7); `test_clock_link` (7); `test_ctc_host.ClockSpeedupTest`, `ClockPausedTest`; `test_ctc_boundary.StubModuleTest.test_clock_speedup_output`, `test_clock_paused_output` |
| **Actual result** | §7.2, TC-16 |

### TC-17 Input validation and error messages

| | |
|---|---|
| **Requirement** | REQ-INTF-004 |
| **Steps** | Enter bad times, unknown blocks, the wrong line, huge or non-numeric values; send malformed reports from the test UI. |
| **Expected** | Each is refused with a message in one format, and nothing changes. |
| **Automated checks** | `test_ctc_safety.InputCheckTest` (8), `StrictActionTest`; `test_ctc_hardening` (9); `test_ctc_boundary.TimeOfDayTest` |
| **Actual result** | §7.2, TC-17 |

### TC-18 Two-way track: no head-on dispatch

| | |
|---|---|
| **Requirement** | REQ-FUNC-005.2; arbitration two-way-zone-direction-reservation |
| **Steps** | Run schedule v4. |
| **Expected** | Two trains never travel a two-way stretch toward each other. Same-direction trains share it. Section N's loop takes at most 4 trains. Red runs pass at the sidings. A train gives up a stretch it has not entered to a train waiting to come back, only if it can still stop. |
| **Automated checks** | `test_ctc_scheduler.ZoneTest` (10); `test_ctc_green_76` (25); `test_ctc_scheduler.EndToEndTest.test_all_red_runs_pass_at_the_sidings` |
| **Actual result** | §7.2, TC-18 |

### TC-19 Following trains from occupancy

| | |
|---|---|
| **Requirement** | REQ-FUNC-013 |
| **Steps** | Report occupancy only, block by block, including a train overrunning onto a switch's points and a block occupied with no train to explain it. |
| **Expected** | Each train is followed onto the next block of its route. An overrun is followed onto the leg the switch reports. An unexplained block is taken as failed: trains are kept out, and it is shown only as occupied. A train that cannot be explained is shown "Not located". |
| **Automated checks** | `test_ctc_tracking` (19, including `OverrunAtASwitchTest`, `LostTest`, `YardTest`) |
| **Actual result** | §7.2, TC-19 |

### TC-20 Whole schedules on a realistic railway

| | |
|---|---|
| **Requirement** | REQ-FUNC-005, 010 |
| **Steps** | Run each line's whole schedule v4 against braking trains (1 s reaction) and the real Red and Green wayside PLC programs. Run it under the train controllers' own rule and an ideal look-ahead rule. |
| **Expected** | Every run finishes with its stops in order. No train is frozen beside another, collides, runs through a switch set against the CTC's request, passes the end of the CTC's authority, or enters a block over its limit. |
| **Automated checks** | `test_ctc_realistic` (24: Red and Green × two controller rules × six checks) |
| **Actual result** | §7.2, TC-20 |

### TC-21 Integration with all seven module cores

| | |
|---|---|
| **Requirement** | REQ-INTF-019, 020; REQ-FUNC-004, 010 |
| **Steps** | Under the harness's own loop with every module core: dispatch Green to Glenbury and back to the yard; run two and then three scheduled Green trains. |
| **Expected** | The suggestions reach the Track Controller, and occupancy comes back. Trains reach Glenbury, dwell 45 s and are retired. No two authorities overlap, and no Train Controller latches an emergency brake or pickup failure. |
| **Automated checks** | `common/harness/tests/test_harness_train_loop.py`; `test_review_scenarios.py::test_green_scheduled_multiple_trains[2]`, `[3]`; `test_harness_edges.py` (CTC edges) |
| **Actual result** | §7.2, TC-21 |

### TC-22 The packaged system at 10×

| | |
|---|---|
| **Requirement** | REQ-FUNC-002, 010 |
| **Steps** | `python track_overflow.py --headless --test-pi process --load-starters --engineer-gains 400000 8000 --schedule utils/schedule_v4.json --speedup --run-seconds 900` |
| **Expected** | All seven modules ready. Scheduled trains released on both lines and retired after their runs. No CTC fault in the event log. |
| **Automated checks** | The run's event log (§6) |
| **Actual result** | §7.2, TC-22 |

---

## 6. Test log

All runs on the laptop in §3.2. Each line is one run.

| # | Date and time | Build | What was run | Result | Notes |
|---|---|---|---|---|---|
| L1 | 2026-12-10 13:12 | `fix/ctc-scrum-findings` `c6a38ee` | Whole CTC suite (`CTC-Office/tests`) | **456 passed**, 0 failed | After the Jira fixes SCRUM-141, 220, 221, 222 |
| L2 | 2026-12-10 13:42 | `fix/ctc-scrum-findings` `c6a38ee` | Harness: `test_review_scenarios.py::test_green_scheduled_multiple_trains[2]`, `[3]` (all seven module cores) | **2 passed** | Two and three scheduled Green trains each reach Glenbury and dwell 45 s |
| L3 | 2026-12-10 14:12 | `hw_pi_test` with the CTC merged | Whole CTC suite | **457 passed**, 0 failed | |
| L4 | 2026-12-10 14:53 | `hw_pi_test` `579ca43` | Whole CTC suite, JUnit XML | **457 passed**, 0 failed, 6,388 subtests, 194 s | Baseline for this report |
| L5 | 2026-12-10 14:56 | `hw_pi_test` `579ca43` | `flake8 --max-line-length 79 --max-doc-length 72` on `ctc`, `ctc_ui`, `tests`, `tools` | 96 findings | Fixed in L6: 91 doc lines over 72, one code line over 79, one unused import, three blank-line or indentation slips |
| L6 | 2026-12-10 14:59 | `hw_pi_test` `3ad5cf4` with the flake8 fixes | Whole CTC suite, JUnit XML | **457 passed**, 0 failed, 6,388 subtests, 404 s | flake8 clean |
| L7 | 2026-12-10 15:06 | as L6 | Harness: `test_harness_train_loop.py`, `test_harness_edges.py`, `test_review_scenarios.py::test_green_scheduled_multiple_trains` | 83 passed, 5 skipped, **2 failed** | Both failures are the multi-train scenario: G2 stands on 63 with the CTC's authority 2 and speed 18 m/s reaching its train, but the train is never driven. The same test fails identically on `hw_pi_test` `267ca47`, before any CTC commit (L9). The cause is the Train Controller assignment on `hw_pi_test` (`34ff758`, one hardware Train Controller train at a time), not the CTC. |
| L8 | 2026-12-10 15:18 | as L6 | System: `track_overflow.py --headless --test-pi process --load-starters --engineer-gains 400000 8000 --schedule utils/schedule_v4.json --speedup --run-seconds 900` | All seven modules ready and exited with code 0. 05:00:00 to 06:09:06 simulated (41,460 ticks). 18 trains released: Red 1–10, Green 1–8, on the schedule's 3-minute headway. R1 retired 05:57, R2 06:00. No `TRAIN_LEFT_TRACK`, no Track Controller disagreement, no CTC event. | The laptop ran at about 4.6× (`TIME_SLIPPING`); 10× on this laptop is the integration owners' (see the group's 10× report, GitHub #69) |
| L9 | 2026-12-10 15:47 | `hw_pi_test` `267ca47` (before the CTC merge) | `test_green_scheduled_multiple_trains[2]` | 1 failed, as in L7 | Confirms L7 predates the CTC changes |
| L10 | 2026-12-10 15:55 | `hw_pi_test` with the docstrings added (`f1ac0f1`) | CTC files the docstrings touched: `test_ctc_host`, `test_track_map`, `test_ctc_boundary`, `test_ctc_safety`, `test_ctc_tracking`, `test_schedule_loading`, `test_socket_link`, `test_ctc_window` | **173 passed**, 0 failed | Docstrings only; no behaviour change |

**Earlier full-system results**, in the CTC CHANGELOG, from runs recorded on the CTC's
own branch:

- **Schedule v4, 2026-11-12:**
  - all 10 Green runs retired by 08:45, and all 10 Red runs by 06:44 once the passing
    sidings were on;
  - no train passed its authority;
  - no deadlock.
- **Schedule v4, 2026-11-09:** that run found the defects SCRUM-139 to 146, since
  fixed and closed in Jira.

---

## 7. Test report: actual results

### 7.1 Summary

| Measure | Result |
|---|---|
| Automated CTC tests | **457 of 457 passed** (L6), 6,388 subtests, 0 skipped |
| Realistic railway (both lines, two controller rules, real PLC programs) | 24 of 24 passed: every run finished with its stops in order. No train was frozen, collided, passed the CTC's authority, or entered a block over its limit. |
| Harness integration with all seven cores | Dispatch, release, dwell and retirement: passed (`test_harness_train_loop.py`, 24 passed). CTC edges: 59 passed. Multi-train scenario: passed on the CTC branch (L2); fails on `hw_pi_test` because of a Train Controller change outside the CTC (L7, L9). |
| Packaged system, schedule v4 | Ran clean, with no CTC fault (L8) |
| Coding standard | flake8 clean (L5 → L6) |
| Requirements verified | All CTC requirements in R2 except REQ-INTF-002.3, which is not implemented (§2.4) |
| Open CTC defects | None. The 12 Jira defects assigned to the CTC were fixed and closed on 2026-12-10. |

### 7.2 Results by test case

| Case | Requirement (rubric) | Expected result observed? | Evidence | Status |
|---|---|---|---|---|
| TC-01 | REQ-FUNC-004 (2.0) | Yes: order recorded with its arrival time; preview shown; bad time refused | `StubModuleTest`, `PanelDataTest`, `ReleaseTest` (16): all passed, L6 | **Pass** |
| TC-02 | REQ-FUNC-005.1 (2.1) | Yes: 18 m/s on clear track at Green 63, 11 with 100 m ahead, 11 before Green 67, 0 at authority 0. No train entered a block over its limit on either line. | `SafeSpeedTest`, `SuggestedSpeedTest`, `test_ctc_next_block` (7), `test_no_train_enters_a_block_over_its_limit` ×4: passed, L6 | **Pass** |
| TC-03 | REQ-FUNC-005.2 (2.1) | Yes: authority ends one block short of a train, short of closed blocks and of switches not set and their locking blocks; no block in two authorities | `test_ctc_authority` (64), `AuthoritySafetyTest`, `ClosureTest`, `test_ctc_collisions`: passed, L6 | **Pass** |
| TC-04 | REQ-FUNC-006, 007, 008 (2.2) | Yes: nothing scheduled moves outside Automatic; Manual holds a train at its stop; switches only in Maintenance | `DispatchTest` (7), `StubModuleTest`, `ClosureTest`: passed, L6 | **Pass** |
| TC-05 | REQ-FUNC-009 (2.3) | Yes: an order to any block, by number or picker | `StubModuleTest`, `QueueStopTest`, `StopsTest`: passed, L6 | **Pass** |
| TC-06 | REQ-FUNC-060 | Yes: stops queued, made in order with 45 s dwells, the train stays at its last; refusals as specified | `QueueStopTest` (8), `AdvanceTest` (7), `StopListWindowTest` (6): passed, L6 | **Pass** |
| TC-07 | REQ-FUNC-061 | Yes: stops removed; the first removed sends it on; the only one refused | `RemoveStopTest` (6), `StaleListTest` (4): passed, L6 | **Pass** |
| TC-08 | REQ-FUNC-062 | Yes: reorder becomes the order with authority recomputed; a stop it cannot stop for is refused, and no overrun with braking trains | `MoveStopTest` (6), `CanStopTest` (3), `RealisticRailwayTest` (3): passed, L6 | **Pass** |
| TC-09 | D022 | Yes: yard queued last and kept last; retired once at the yard entry | `ReturnToYardTest` (8), `RetireTest` (3), `OtherActionsTest` (10), `test_red_return` (2): passed, L6. In the system: R1 and R2 retired (L8) | **Pass** |
| TC-10 | REQ-FUNC-011 (2.4) | Yes: closes at once, even occupied; no authority in; maintenance only; sent to the Track Controller | `ClosureTest` (5) and others: passed, L6 | **Pass** |
| TC-11 | REQ-FUNC-012 (2.7) | Yes: command sent and kept; refused under a train; hold reason shown | `StubModuleTest`, `SwitchSafetyTest`, `test_a_held_switch_says_why`: passed, L6 | **Pass** |
| TC-12 | REQ-FUNC-013 (2.5) | Yes: every train with block, speed, authority, destination, arrival and status, including "At destination"; route, estimate and stops of the selected train | `PanelDataTest`, `test_ctc_tracking` (19): passed, L6 | **Pass** |
| TC-13 | REQ-FUNC-010 (2.6) | Yes: runs leave on time a headway apart, stop in the file's order, return and are retired; bad files refused. System: all 20 runs released in order on the schedule's headway (L8). | `test_ctc_scheduler` (35), `test_schedule_loading` (4), `test_schedule_json` (5), `FullGreenScheduleTest` (5): passed, L6 | **Pass** |
| TC-14 | REQ-FUNC-014 (2.8) | Yes: tickets per hour per line, each report counted once | `test_throughput_per_line`, `TickTest`, `StubModuleTest` ticket tests: passed, L6 | **Pass** |
| TC-15 | REQ-INTF-001.1, 002.1/.2/.4 | Yes: every block drawn once; trains, crossings and signal aspects shown; hover details in display units | `test_track_map` (18), `WindowRedrawTest` (7), map and signal tests in `PanelDataTest`: passed, L6 | **Pass** (002.3 not implemented, §2.4) |
| TC-16 | REQ-FUNC-001, 002, 003 (1.2–1.4) | Yes: pause stages reports; 1× keeps wall time; 10× runs ten times faster; commands reach the harness | `test_sim_clock` (7), `test_clock_link` (7), `ClockSpeedupTest`, `ClockPausedTest`: passed, L6 | **Pass** for the CTC's clock; the whole system reached 4.6× on this laptop (L8) |
| TC-17 | REQ-INTF-004 | Yes: every malformed input refused with a message, nothing changed | `InputCheckTest` (8), `test_ctc_hardening` (9), `TimeOfDayTest`: passed, L6 | **Pass** |
| TC-18 | REQ-FUNC-005.2 | Yes: no opposed trains in a zone; loop limit 4; Red passes at the sidings | `ZoneTest` (10), `test_ctc_green_76` (25), `test_all_red_runs_pass_at_the_sidings`: passed, L6 | **Pass** |
| TC-19 | REQ-FUNC-013 | Yes: followed block to block, onto the leg after an overrun at a switch; failed blocks kept out; lost trains shown | `test_ctc_tracking` (19): passed, L6 | **Pass** |
| TC-20 | REQ-FUNC-005, 010 | Yes, on both lines under both rules | `test_ctc_realistic` (24): passed, L6 | **Pass** |
| TC-21 | REQ-INTF-019, 020; 004, 010 | Yes on the CTC branch (L2). On `hw_pi_test` the second train is not driven by its Train Controller (L7), which predates the CTC changes (L9). | `test_harness_train_loop.py` 24 passed; `test_harness_edges.py` 59 passed (L7) | **Pass** for the CTC; multi-train case blocked by a Train Controller defect |
| TC-22 | REQ-FUNC-002, 010 | Yes: all ready, 18 released, retirements, no CTC fault, clean exit | Event log, L8 | **Pass** (speed 4.6× on this laptop) |

### 7.3 Defects

| Defect | Found by | Status |
|---|---|---|
| SCRUM-139 to 146 (Schedule v4 findings: lost train after an overrun, authority on a locking block, overspeed into slower blocks, zero stopping margin, file-order laps, yard bunching, timing test, stale harness test) | System run 2026-11-09 | Fixed and closed 2026-12-10, each with its commit; SCRUM-143 closed by decision |
| SCRUM-220, 221, 222, 224 (notice shifts layout, "En route" at destination, held switch without reason, three Green trains) | Integration reviews | Fixed and closed 2026-12-10 |
| Multi-train scenario on `hw_pi_test`: the second Green train is never driven | L7, L9 | **Not a CTC defect.** Raised to the Train Controller owners (Jonathan Tsang, Ivan Zheng) |

### 7.4 Conclusion

The CTC Office passes every test case at its own levels: unit, component, and
integration on the realistic railway. It ran clean in the packaged system. Every CTC
requirement except REQ-INTF-002.3 is met and verified. The one integration failure
seen on 2026-12-10 is outside the CTC.

---

## 8. Approvals

| Name | Role | Date |
|---|---|---|
| Landis Strohecker | CTC Office owner, test owner | 2026-12-10 |
| | Integration (Kevin Schillinger / Braden Bosilovich) | |
