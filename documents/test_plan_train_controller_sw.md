# Train Controller SW Quality Assurance & Test Plan

- **Test plan identifier** TO-TCSW-LTP
- **Document version** 1.0
- **Plan written and executed** 2026-12-10
- **Project** Track Overflow — ECE1140 Train Management System
- **Module** Train Controller SW (software variant)
- **Module owner and tester of record** Jonathan Tsang
- **Execution** Automated unit and integration tests, the module self-check, and
  scripted console cases on the SW console, all run on 2026-12-10 by Claude Code at
  Jonathan's direction. Each case's result is the observed output of that run.
- **Build tested** `hw_pi_test` at `206d10e` (automated runs and console cases);
  the SCRUM-147 case at `3ad5cf4`, which changes only the Train Model test plan.

## 1. Introduction

This plan covers the **Train Controller SW** module: the software train controller
that runs on the PC, window and controller in one process. The Train Controller HW
module, the same controller core running on a Raspberry Pi, has its own plan,
[test_plan_train_controller_hw.md](test_plan_train_controller_hw.md), owned by
Ivan Zheng. The two modules share one code folder, `Train-Ctrl_HW/`, and one
controller core (`train_ctrl/control.py`, `train_ctrl/vital.py`), so this plan
tests the core through the SW console and the SW slot of the harness.

It follows the group's *Quality Assurance & Test Plan* (`documents/test_plan.md`,
QA lead Landis Strohecker) and the course's IEEE 829-2008 format. Requirement IDs
come from the [SRS](srs-filled.md) (FUNC-025 to FUNC-038, FUNC-047), the final
rubric (items 4.0 to 4.10), and the module rules M0 to M21 in
[Train-Ctrl_HW/REQUIREMENTS.md](../Train-Ctrl_HW/REQUIREMENTS.md).

| IEEE 829-2008 document element | Location |
|---|---|
| Level Test Plan (§9) | Sections 1 to 4 and 7: scope, responsibility, approach, environment, criteria, approvals. |
| Level Test Case (§11) and Level Test Procedure (§12) | Section 5: inputs, steps and expected outputs for each case. |
| Level Test Log (§13), Anomaly Report (§14), Level Test Report (§16) | Section 5 (actual results, tester, date), section 6 (defects and retests) and the run totals. |

## 2. Quality management

Jonathan owns the SW module's tests and their results; the QA lead, Landis
Strohecker, reviews requirement coverage and how failures are handled.

- **When to re-run:** the unit tests and `main.py --check` after any change under
  `Train-Ctrl_HW/train_ctrl/`; the integration cases after a change to the harness
  roster, the shared clock or the controller's inputs and outputs.
- **Pass:** every expected output is observed. **Fail:** an expected output is not
  observed; the case records the actual output and the Jira key. **S** marks a
  safety case; a failed **S** case blocks acceptance.
- **Defects** are filed in Jira (project SCRUM) as `BUG:Train-Ctrl_HW …`, labelled
  `bug`, following the team's defect workflow. A fixed defect gets a retest row.

## 3. Test approach and environment

Four levels, each from the controller's own boundary (it knows only what it
receives and sends, rule M0):

1. **Unit:** the controller core with scripted inputs and a stand-in train
   (`Train-Ctrl_HW/tests/`).
2. **Module self-check:** `main.py --check` drives the core and the console's QML
   through every rule and reports each broken one. It runs the console in its
   standalone window; the SW console uses the same core and QML.
3. **Console (demonstration):** a script drives the **SW console** on the test bench
   exactly as a driver and engineer would, through the console's own controls,
   reads what the console shows, and saves a screenshot.
4. **Integration:** the central harness runs the real modules together. The roster
   makes the first train HW and every later one SW (M13), so the SW slot is tested
   by the second and later trains.

**Test host:** `JT`, Windows 11 Home build 26300, Intel Core i7-1165G7, 16 GB.
Python 3.14.3, PySide6 6.11.2, pytest 9.2.0, in `Train-Ctrl_HW/.venv`. Qt ran
offscreen with the Windows fonts (`QT_QPA_FONTDIR`).

### Reproduce the run

From the repository root, in Git Bash:

```bash
export QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 QT_QPA_FONTDIR=C:/Windows/Fonts
PY=Train-Ctrl_HW/.venv/Scripts/python.exe
(cd Train-Ctrl_HW && ../$PY -m pytest -q tests/)              # unit
(cd Train-Ctrl_HW && ../$PY main.py --check)                  # self-check
(cd Train-Ctrl_HW && ../$PY ../documents/test-evidence/train-controller-sw/sw_console_cases.py out out/results.json)
(cd Train-Ctrl_HW && ../$PY ../documents/test-evidence/train-controller-sw/sw_scrum147_case.py out out/scrum147.json)
$PY -m pytest -q common/harness/tests/test_harness_edges.py
TRACK_OVERFLOW_ROUND_TRIP=1 $PY -m pytest -q common/harness/tests/test_harness_train_loop.py
$PY -m pytest -q common/harness/tests/test_harness_red_loop.py \
  "common/harness/tests/test_harness_hw_system.py::test_all_seven_real_modules_with_explicit_simulated_pis"
```

## 4. Scope

**Tested:** speed control in Manual and Automatic, the cabin setpoint, the
emergency and service brakes, the engineer's gains, the speed dial, lights, doors,
announcements, failure detection and resolution, the 2-of-3 vital vote, the
clock at 1× and 10× and pause, the SW/HW spawn rule, invalid input, and the
controller's part in whole-system runs.

**Not tested here, and why:**

| Item | Reason |
|---|---|
| The Raspberry Pi and its USB link | Belongs to the Train Controller HW module; tested in its plan. |
| Stopping at the right block (4.6, 4.9 station stop, 4.10 authority stop) beyond the controller's part | Where a train stops is set by the wayside's commanded speed and authority. The controller's part (target 0 and service brake at authority 0, arrival and dwell) is tested: TC-SW-37, TC-SW-56 to TC-SW-61. |
| A standalone executable (DSN-001/002) | Deferred by the team; the module runs from Python. |
| Physics (mass, grade, brake rates) | The Train Model's; the controller assumes perfect movement (M19). |

## 5. Test cases and execution record

All cases: **Tester** Jonathan Tsang (run by Claude Code), **Date** 2026-12-10,
unless the row says otherwise. Screenshots are in
[test-evidence/train-controller-sw/](test-evidence/train-controller-sw/).
A dash in **Failure description** is never used: a passing case says "None".

### 5.1 SW console cases (demonstration, script `sw_console_cases.py`)

Setup for every case: `main.py --test` opens the bench; the bench spawns G-1 (Green),
R-2 (Red) and G-3 (Green); the cases run on **R-2 in the SW console**. Bench Track
Signal from TC-SW-08 on: commanded speed 40 mph, authority 20 blocks, not at a station.
Simulated clock starts 05:00:00.

| ID | Requirement | Inputs and steps | Expected | Actual result and evidence | Pass/Fail | Failure description | Tester | Date |
|---|---|---|---|---|---|---|---|---|
| TC-SW-01 | M13 spawn rule | Spawn G-1, R-2, G-3 from the bench. | G-1 on the HW console; R-2 and G-3 on the SW console. | HW fleet `[G-1]`; SW fleet `[R-2, G-3]`. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-02 | M9 no driver before gains | Select R-2; nobody signed in. | Sign-in view; train not commissioned. | Operator empty, gains not set. [01-signed-out.png](test-evidence/train-controller-sw/01-signed-out.png) | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-03 **S** | M9 | Pick Driver before any gains. | Refused; stays signed out. | Operator stayed empty. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-04 | 4.4, FUNC-030 | Pick Engineer. | Engineer signed in; gains pop-up open; mode Manual. | Operator `engineer`, Manual. [02-gains-popup.png](test-evidence/train-controller-sw/02-gains-popup.png) | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-05 **S** | 4.4, NFR-003/004, ST-14 | Set gains Kp = −5, Ki = 8000. | Refused with a reason; nothing committed. | "Kp and Ki cannot be negative."; gains not set. [03-negative-kp-refused.png](test-evidence/train-controller-sw/03-negative-kp-refused.png) | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-06 | 4.4, FUNC-030 | Set gains Kp = 400000, Ki = 8000. | Committed exactly; console hands over to the driver. | Kp 400000, Ki 8000; note "Set to Kp 400000, Ki 8000. Fixed for this run."; operator `driver`. [04-gains-set.png](test-evidence/train-controller-sw/04-gains-set.png) | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-07 | M9 gains fixed | Pick Engineer again. | Refused; gains cannot change. | Operator stayed `driver`. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-08 | 4.0, FUNC-025 | Bench sends 40 mph / 20 blocks; driver picks Manual. | Manual mode. | Manual; commanded 40.0 mph, authority 20. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-09 | 4.1, FUNC-027 | Cabin setpoint 75 °F. | Setpoint 75 °F. | 75.0 °F. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-10 | 4.1 boundary | Cabin setpoint 90 °F (above range). | Held at the 80 °F maximum. | 80.0 °F. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-11 | 4.1 boundary | Cabin setpoint 50 °F (below range). | Held at the 60 °F minimum. | 60.0 °F. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-12 | 4.1 | Cabin setpoint 68 °F. | Setpoint 68 °F. | 68.0 °F. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-13 | 4.5, FUNC-031, M14 | Dial target 25.3 mph. | Target 25.3 mph (0.1 mph step). | 25.30 mph. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-14 **S** | 4.0, M1 | Dial target 55 mph with commanded 40 mph. | Target capped at 40 mph. | 40.00 mph. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-15 | 4.0, FUNC-025 | Dial target 30 mph; wait 8 s. | Power on; train accelerates toward 30 mph. | 12.18 mph after 8 s at 480 kW (the maximum, M10). [05-driving.png](test-evidence/train-controller-sw/05-driving.png) | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-16 **S** | 4.8, M6 | Press Open left while moving at 12.8 mph. | Refused; doors stay closed. | Left doors closed. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-17 | 4.7, M8 | Spawned at 05:00 (before 06:00), so the spawn rule turns the lights on. Press Interior on and Exterior on. | Both on. | Interior on, exterior on. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-18 | 4.7, FUNC-033 | Press Interior off. | Interior off; exterior unchanged. | Interior off, exterior on. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-19 | 4.3, FUNC-029 | Press Service brake at 13.65 mph; wait 1.5 s. | Service brake on; power 0; speed falls. | Service brake on, 0 kW, 9.62 mph. [06-service-brake.png](test-evidence/train-controller-sw/06-service-brake.png) | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-20 **S** | 4.2, FUNC-028, M2 | Release service brake; press Emergency brake at 10.6 mph; press it again to release. | E-brake on at once; release refused while moving, with a reason. | E-brake on; "Cannot release: the train is still moving." [07-ebrake.png](test-evidence/train-controller-sw/07-ebrake.png) | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-21 **S** | 4.2, 4.10 | Wait with the e-brake on. | Train stops. | 0.00 mph. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-22 | 4.2, M2 | Press Release emergency brake at a stand. | Released by the driver. | E-brake off. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-23 | 4.8, FUNC-034, M6 | Target 0; at a stand away from a station press Open right. | Right doors open. | Right doors open. [08-doors.png](test-evidence/train-controller-sw/08-doors.png) | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-24 | 4.8 | Press Close right. | Right doors close. | Right doors closed. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-25 | 4.9, M7 | Press Repeat announcement before any was sent. | Nothing sent; button reads "Nothing to repeat yet". | No announcement sent. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-26 **S** | FUNC-038, FUNC-037.2, ST-10 | Drive at 20 mph; bench injects an engine failure. | Engine failure detected; e-brake on; power 0. | Engine fault shown, e-brake on, 0 kW, slowing (2.73 mph). [09-fail-engine.png](test-evidence/train-controller-sw/09-fail-engine.png) | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-27 | M3 resolution | Stop; bench clears the engine failure; driver releases the e-brake (the engine test). | Still latched after the bench clears it; resolved only by the driver's test. | Latched after the bench cleared it; cleared after the release. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-28 **S** | FUNC-038, M4 | Drive at 20 mph; bench injects a brake failure; driver presses Service brake. | Brake failure detected; e-brake on. | Brake fault shown, e-brake on. [09-fail-brake.png](test-evidence/train-controller-sw/09-fail-brake.png) | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-29 | M4 resolution | Stop; bench clears it; driver presses Service brake. | Latched until the brake answers, then resolved. | Latched after the bench cleared it; cleared after the press. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-30 **S** | FUNC-038, ST-10 | Drive at 20 mph; bench injects a signal pickup failure. | Pickup failure detected; e-brake on; train stops. | Pickup fault shown, e-brake on, 0.00 mph. [09-fail-signal_pickup.png](test-evidence/train-controller-sw/09-fail-signal_pickup.png) | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-31 | M3 resolution | Bench clears it. | Resolves when the Track Signal arrives again (no driver test). | Cleared on the next Track Signal; commanded 40 mph and authority 20 shown again. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-32 | 4.0, FUNC-026 | Pick Automatic; wait 6 s. | Train follows the commanded 40 mph. | Target 40.00 mph; 8.64 mph and rising at 480 kW. [10-automatic.png](test-evidence/train-controller-sw/10-automatic.png) | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-33 | FUNC-002, M11 | Bench sets 10×. | Simulation rate 10. | Rate 10; clock 05:00:54 to 05:00:57. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-34 | FUNC-003, M11 | Pause; wait 1.5 s real time. | Clock held. | Clock stayed 05:00:57. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-35 | M13 | Remove G-1 (the HW train); spawn R-4. | The freed HW slot goes to R-4. | HW fleet `[R-4]`. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-36 | 4.8, M6, SCRUM-147 | Automatic, 20 mph, 5 blocks; bench puts R-2 on DORMONT's block, beacon platform **left**, not arrived; driver picks Manual, target 0; at a stand presses Open right. | Refused: on a station block only the platform side opens. | **Right doors opened** (commanded 20 mph, authority 5, at a stand). [11-scrum-147-right-door.png](test-evidence/train-controller-sw/11-scrum-147-right-door.png) | **Fail** | Doors open on the non-platform side at any stand on a station block before arrival. Open defect [SCRUM-147](https://trackoverflow.atlassian.net/browse/SCRUM-147). The current rule M6 allows either side away from the stop; the fix changes M6 and needs Jonathan's and Ivan's decision. | Jonathan Tsang (Claude Code) | 2026-12-10 |

### 5.2 Module self-check cases (`main.py --check`)

One run at `206d10e`: **0 QML warnings, 0 behaviour problems, exit 0.** Each row is
a section of `Train-Ctrl_HW/check.py`, which reports a problem for each expected
output it does not see; none were reported, so every row passed in that run.

| ID | Requirement | Inputs and steps (check.py section) | Expected | Actual result and evidence | Pass/Fail | Failure description | Tester | Date |
|---|---|---|---|---|---|---|---|---|
| TC-SW-37 **S** | 4.10, FUNC-037.1, M17 | Authority set to 0 while moving ("authority as given", line 1607). | Target 0; service brake while moving. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-38 **S** | M21 vital | Power calculated three times at 1× and 10×; one corrupted (lines 497, 1320–1340, 1751). | 2-of-3 vote used; a breach sends 0 W and latches the e-brake. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-39 | 4.0, M1 | Speed law at 1× and 10× (line 466); commanded speed is the cap (line 1645). | Same result at both rates; never above commanded. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-40 **S** | 4.2, M2 | E-brake latch, passenger pull, driver-only release (lines 273, 402, 433). | Latches; only the driver releases, at a stand. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-41 | 4.4, M9 | No mode on a new train; Automatic sets defaults; `--auto-gain`; negative and non-number gains (lines 235, 283, 711, 737, 764). | Each as M9. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-42 | 4.5, M14 | Dial dead zone and ends (line 526). | Bottom gap reads 0; drag holds the end. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-43 | 4.1, units | Unit conversion: 68 °F is 20 °C; SI on the interface (lines 599, 611). | Exact conversions. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-44 **S** | 4.8, M6 | Door interlock; open door closes on moving; either side away from a station (lines 658, 673, 685). | As M6. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-45 | 4.8, 4.9, M6 | Arrival, 45 s dwell, platform side, departure (lines 1202–1301, 1706). | Platform side opens on arrival; held 45 s; closes; dwell pill. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-46 | 4.9, FUNC-035, M7 | Announcements: arriving soon at 3 blocks, arrived, departing, Manual repeat (lines 1491, 1539, 1682). | Exact text and order in both modes. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-47 | 4.7, M8 | Lights: underground beacon, 18:00 on, 06:00 off, driver override (lines 810–832, 1554). | As M8. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-48 **S** | FUNC-038, M3, M4 | Each failure injected, detected, e-brake, released in either mode, resolved (lines 979, 1151, 1171). | As M3/M4. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-49 | M11 | Clock, typed time, pause, dt 0.1 s (lines 369, 771, 850, 1468, 1477). | As M11. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-50 | NFR-003/004, INTF-004 | Bad bench value; only edited rows sent; full set required (lines 931, 959, 1448). | All refused, nothing changed, one message. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-51 | M13 | Bench spawn rule HW then SW; harness console lists both lines (lines 900, 1782, 1818). | As M13. | No problem reported. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |

### 5.3 Unit cases (`Train-Ctrl_HW/tests/`, `common/harness/tests/test_harness_edges.py`)

| ID | Requirement | Inputs and steps | Expected | Actual result and evidence | Pass/Fail | Failure description | Tester | Date |
|---|---|---|---|---|---|---|---|---|
| TC-SW-52 **S** | FUNC-038, M3 | `test_engine_detection.py`: 29 cases of grades, loads, pulses, brakes and dead engines, under way and at a stand. | A dead engine latches; a healthy one on any grade never does; a repaired one clears on its test. | 29 passed. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-53 **S** | M2, M4, M1, FUNC-038 | `test_harness_driven.py`: e-brake echo, signal pickup, lower limit ahead, brake failure, Manual dip, module process (20 cases). | As each case's name. | 20 passed. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-54 | INTF-001.6 | `test_window_scaling.py`: console at each window size (24 cases). | Fits and scales. | 24 passed. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-55 | M13 | `RosterTest` (7 cases): first train HW, rest SW; two releases in one tick; next after the HW retires is HW; bad events refused. | As named. | 7 passed (59 passed in the file). | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |

Totals for TC-SW-52 to TC-SW-54: **73 passed, 97 subtests passed, 0 failed** in 3.72 s.

### 5.4 Integration cases (central harness, real modules)

| ID | Requirement | Inputs and steps | Expected | Actual result and evidence | Pass/Fail | Failure description | Tester | Date |
|---|---|---|---|---|---|---|---|---|
| TC-SW-56 | 4.6, 4.9, ST-02/03 | `test_harness_train_loop.py` StationStopTest: dispatch G1 to Glenbury. | Runs block by block; doors only at a stand on the platform side; 45 s dwell; no power with a door open; route ends at a stand with no authority. | 16 passed. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-57 | 4.9, 4.10 | ReturnToYardTest, `TRACK_OVERFLOW_ROUND_TRIP=1`: the whole line round to the yard. | Stops at its station, retired once at 57, no e-brake or pickup failure. | 5 passed (147.8 s). | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-58 **S** | FUNC-037.2, ST-09 | FailureTest: broken rail ahead. | Stops before it. | Passed. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-59 **S** | FUNC-038, ST-10 | SignalPickupTest: null Track Signal. | Train stops. | Passed. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-60 **S** | FUNC-047, ST-04 | EmergencyBrakeTest: passenger pull and driver release. | Latches; the driver's release is not undone. | 2 passed. | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-61 | M13, 4.9 | `test_harness_red_loop.py`: mixed Green and Red dispatch; the second train runs on the **SW** controller. | Each train only on its assigned controller; dwell held. | 2 passed (83.7 s, 17.7 s). | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-62 | M13, INTF-010 | `test_harness_hw_system.py` seven real modules with simulated Pis. | Every train on its assigned controller; at most one HW. | Passed (15.5 s). | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |

Totals: train loop **29 passed** (round trips on); red loop and seven-module run
**3 passed**; readiness and switch cases in the same files also passed.

## 6. Defects found and retests

| ID | Requirement | Inputs and steps | Expected | Actual result and evidence | Pass/Fail | Failure description | Tester | Date |
|---|---|---|---|---|---|---|---|---|
| TC-SW-63 | M13 | Commit `34ff758` (one HW train on either line). Ran the red loop and seven-module tests. | Pass under the new rule. | 2 red-loop tests and the seven-module test failed: `assert "R1" not in TRAIN_CONTROLLER_SW` ([test-run-2026-12-10.md](test-run-2026-12-10.md)). | Fail | The tests still asserted the old rule (Green SW, Red HW); under the new rule R1, released second, is SW. Test fault, not a controller fault. | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-64 | M13 | Retest after `601712a` (tests check each train only on its assigned controller). | Pass. | Same tests passed; passed again at `206d10e` (TC-SW-61, TC-SW-62). | Pass | None | Jonathan Tsang (Claude Code) | 2026-12-10 |
| TC-SW-65 | 4.8, SCRUM-147 | TC-SW-36. | Retest after the fix. | Not yet retestable: the fix waits on the M6 decision. Re-run `sw_scrum147_case.py` after it. | Fail (open) | SCRUM-147 open. | Jonathan Tsang (Claude Code) | 2026-12-10 |

Earlier defects in this module, found and fixed between 2026-10-04 and 2026-12-09, are
in Jira as SCRUM-228 to SCRUM-244 (Jonathan's) with their reported, verified and
resolved dates.

### Run totals

| Run (2026-12-10) | Result |
|---|---|
| SW console cases | **35 passed, 1 failed** (TC-SW-36, SCRUM-147) |
| Module self-check `main.py --check` | **0 QML warnings, 0 behaviour problems** |
| Unit tests | **73 passed, 97 subtests, 0 failed**; RosterTest **7 passed** |
| Integration | Train loop **29 passed**; red loop and seven-module **3 passed** |
| Open | SCRUM-147 (TC-SW-36, TC-SW-65) |

## 7. Approvals

| Name | Role | Approval |
|---|---|---|
| Jonathan Tsang | Train Controller SW owner and tester of record | Pending |
| Landis Strohecker | QA lead | Pending |
