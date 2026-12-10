# Train Controller HW Quality Assurance & Test Plan

- **Test plan identifier** TO-TCHW-LTP
- **Document version** 1.0 (draft for Ivan Zheng's review)
- **Plan written and executed** 2026-12-10
- **Project** Track Overflow — ECE1140 Train Management System
- **Module** Train Controller HW (hardware variant, Raspberry Pi 5)
- **Module owner and tester of record** Ivan Zheng
- **Execution** Runs dated 2026-12-10 were made on the Windows host by Claude Code in
  Jonathan Tsang's session, for Ivan, with the Pi simulated on the host. Runs on the
  real Pi are taken from the dated records already in the repository, each cited
  with its commit. Section 5.5 lists the Pi runs still to be made on this build.
- **Build tested** `hw_pi_test` at `2b3c58d` (Pi agent hash `d01bd06e…`); console
  cases at `206d10e`, which has the same controller code.

## 1. Introduction

This plan covers the **Train Controller HW** module: the train controller whose
controller core runs on a Raspberry Pi 5, connected to the PC by USB, with its
window on the PC. The PC's host process owns the Pi's serial port and relays the
harness's messages to the Pi and the replies back (truth D021, D027). The Train
Controller SW module, the same core running on the PC, has its own plan,
[test_plan_train_controller_sw.md](test_plan_train_controller_sw.md), owned by
Jonathan Tsang.

What is particular to HW, and tested only here: the Pi bundle and its install, the
HELLO handshake and agent hash, the USB link, Pi loss and recovery, timing with
the Pi in the loop, and the HW slot of the roster (one HW train at a time, rule M13).
The controller core's behaviour is re-tested through the **HW console**.

It follows the group's *Quality Assurance & Test Plan* (`documents/test_plan.md`,
QA lead Landis Strohecker) and IEEE 829-2008. Requirement IDs come from the
[SRS](srs-filled.md), the final rubric (items 4.0 to 4.10), and the module rules
M0 to M21 in [Train-Ctrl_HW/REQUIREMENTS.md](../Train-Ctrl_HW/REQUIREMENTS.md).

| IEEE 829-2008 document element | Location |
|---|---|
| Level Test Plan (§9) | Sections 1 to 4 and 7. |
| Level Test Case (§11) and Level Test Procedure (§12) | Section 5: inputs, steps, expected outputs. |
| Level Test Log (§13), Anomaly Report (§14), Level Test Report (§16) | Section 5 (results, tester, date), section 6 (defects) and run totals. |

## 2. Quality management

Ivan owns the HW module's tests and results; the QA lead reviews coverage and how
failures are handled.

- **When to re-run:** after any change to the Pi-side code (`Train-Ctrl_HW/train_ctrl/`,
  `common/hw_link/`, `TrackCtrlHw/track_ctrl_hw/`) rebuild the bundle, reinstall it
  and re-run TC-HW-01 to TC-HW-05 and section 5.5. The agent hash covers both Pis'
  code: a bundle built before such a change is rejected (TC-HW-04).
- **Pass / Fail / S** as in the group plan. A failed **S** case blocks acceptance.
- **Defects** go to Jira (SCRUM) as `BUG:Train-Ctrl_HW …`, labelled `bug`.

## 3. Test approach and environment

1. **Bundle and link:** build the bundle, check its hash, run the HELLO handshake
   against a current and a stale bundle, and run the link's own tests.
2. **HW console (demonstration):** a script drives the **HW console** on the bench as
   a driver and engineer would and saves screenshots. On the bench the HW console's
   controller core runs on the PC; under the harness it runs on the Pi.
3. **System with simulated Pis:** the harness runs all seven modules with the Pi
   agents as local processes (`--test-pi process`): the same agent code as on the Pi,
   over a pipe instead of USB.
4. **Real Pi:** the records in `documents/pi_hw_results/` and `bench/pi_hw_results/`.

**Host (2026-12-10):** `JT`, Windows 11 Home build 26300, Intel Core i7-1165G7, 16 GB,
Python 3.14.3, PySide6 6.11.2, pytest 9.2.0 (`Train-Ctrl_HW/.venv`), Qt offscreen.
**Pi (records):** Raspberry Pi 5, Raspberry Pi OS (Debian 13 "trixie"), Linux
6.18.50+rpt-rpi-2712, powered and linked by the laptop's USB-C port; `get_throttled` 0x0.

### Reproduce the 2026-12-10 runs

From the repository root, in Git Bash:

```bash
export QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 QT_QPA_FONTDIR=C:/Windows/Fonts
PY=Train-Ctrl_HW/.venv/Scripts/python.exe
E=documents/test-evidence/train-controller-hw
$PY -m common.hw_link.provision --module train-controller-hw --output out/train-pi.tar.gz
mkdir -p out/train && tar -xzf out/train-pi.tar.gz -C out/train
$PY -I $E/hello_check.py . out/train/source train-controller-hw
$PY -m pytest -q common/hw_link/tests
$PY -m pytest -q common/harness/tests/test_harness_hw_system.py
$PY -m common.harness.measure --system --test-pi process --seconds 30 --speed 1
$PY -m common.harness.measure --system --test-pi process --seconds 30 --speed 10
(cd Train-Ctrl_HW && ../$PY ../$E/hw_console_cases.py out out/results.json)
(cd Train-Ctrl_HW && ../$PY ../$E/hw_scrum147_case.py out out/scrum147.json)
```

## 4. Scope

**Tested:** the bundle, install and handshake; the USB link and its recovery; the HW
slot of the roster; timing at 1× and 10× with the Pi agents; and the controller's
behaviour through the HW console.

**Not tested here, and why:**

| Item | Reason |
|---|---|
| The controller core's full rule set (self-check, unit tests) | Same code on the PC and the Pi; run in the SW plan (TC-SW-37 to TC-SW-55). This plan re-runs the console cases on the HW console and the system cases with the Pi agent. |
| The Track Controller Pi | The Track Controller HW module's plan. |
| Stopping at the right block | Set by the wayside's commands, as in the SW plan. |

## 5. Test cases and execution record

### 5.1 Bundle, handshake and link

| ID | Requirement | Inputs and steps | Expected | Actual result and evidence | Pass/Fail | Failure description | Tester | Date |
|---|---|---|---|---|---|---|---|---|
| TC-HW-01 | INTF-007, M13 | `provision --module train-controller-hw` at `2b3c58d`. | Bundle built; manifest gives module, revision and SHA-256. | Built; SHA-256 `46b2e971f1c48076873c8eb7b68c4fd6d568ee90d01496e940df87d73f7792c2`; revision `2b3c58d`. | Pass | None | Ivan Zheng (run by Claude Code) | 2026-12-10 |
| TC-HW-02 **S** | D021 | HELLO from the current host to the agent from that bundle. | Accepted: agent hash equals the host's. | Host expects `d01bd06ebd29…`, agent reports `d01bd06ebd29…`: **ACCEPTED**. | Pass | None | Ivan Zheng (run by Claude Code) | 2026-12-10 |
| TC-HW-03 **S** | D021 | HELLO from the current host to the `train-pi.tar.gz` shared on 12-10 (built from `564f6fe`). | Rejected: stale code must never run. | Agent reports `a195995533d7…`: **PI_HELLO_REJECTED**. | Pass | None (the stale bundle must be rebuilt before the demo; see section 6) | Ivan Zheng (run by Claude Code) | 2026-12-10 |
| TC-HW-04 | D021 | Same, recorded on the real Pi at `1d53b5d` (warm connect). | Accepted; connect under 1 s. | Accepted, `hello_s` 0.044 s, hash `37fa5446…` ([results.md](pi_hw_results/results.md), committed `e3077ae` by Kevin Schillinger). | Pass | None | Recorded in results.md | 2026-11-04 |
| TC-HW-05 | NFR (start-up under 20 s) | Real Pi, cold boot: power the board, probe HELLO. | HELLO under 20 s. | 13.93 s and 16.99 s (results.md). | Pass | None | Recorded in results.md | 2026-11-04 |
| TC-HW-06 | 10 ms tick budget at 10× | Real Pi, link echo at 100 Hz, 1/10/20 KiB, 1000 samples each. | Every round trip under 10 ms. | RTT max 3.607 / 3.244 / 8.310 ms (results.md). | Pass | None | Recorded in results.md | 2026-11-04 |
| TC-HW-07 | 10 ms budget | Real Pi, recorded Red workload replayed 600 s at 100 Hz, lean build `2604414`. | No round trip over 10 ms. | mean 0.83, p99 2.55, max 5.21 ms; 0 of 60,001 over 10 ms ([10x-final-report.md](../bench/pi_hw_results/10x-final-report.md), `6e110f9`). | Pass | None | Recorded in 10x-final-report.md | 2026-11-15 |
| TC-HW-08 | Link code | `pytest common/hw_link/tests` on the Windows host. | All pass, or fail only where the test needs the Pi's Linux. | 261 passed, 16 failed, 4 skipped. All 16 also fail on `f0629fe`, before this month's Train Controller commits (18 failed there). They need Linux: file replace over an open file (WinError 5), `systemctl`, POSIX paths. | Pass (no new failure) | 16 Linux-only agent tests cannot pass on a Windows host; they are for the Pi. | Ivan Zheng (run by Claude Code) | 2026-12-10 |

### 5.2 HW console cases (demonstration, script `hw_console_cases.py`)

Setup: `main.py --test`; the bench spawns G-1 (Green), R-2 (Red), G-3 (Green). The
cases run on **G-1 in the HW console**. Bench Track Signal from TC-HW-16 on:
commanded 40 mph, authority 20, not at a station. Clock from 05:00:00. Tester for
every row: Ivan Zheng (run by Claude Code); date 2026-12-10. Screenshots in
[test-evidence/train-controller-hw/](test-evidence/train-controller-hw/).

| ID | Requirement | Inputs and steps | Expected | Actual result and evidence | Pass/Fail | Failure description | Tester | Date |
|---|---|---|---|---|---|---|---|---|
| TC-HW-09 | M13 | Spawn G-1, R-2, G-3. | G-1 HW; R-2 and G-3 SW. | HW `[G-1]`, SW `[R-2, G-3]`. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-10 | M9 | Select G-1; nobody signed in. | Sign-in view; not commissioned. | [01-signed-out.png](test-evidence/train-controller-hw/01-signed-out.png) | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-11 **S** | M9 | Pick Driver before gains. | Refused. | Operator stayed empty. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-12 | 4.4 | Pick Engineer. | Gains pop-up; Manual. | [02-gains-popup.png](test-evidence/train-controller-hw/02-gains-popup.png) | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-13 **S** | 4.4, NFR-003/004, ST-14 | Kp −5, Ki 8000. | Refused with a reason. | "Kp and Ki cannot be negative." [03-negative-kp-refused.png](test-evidence/train-controller-hw/03-negative-kp-refused.png) | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-14 | 4.4 | Kp 400000, Ki 8000. | Committed once; driver. | "Set to Kp 400000, Ki 8000. Fixed for this run." [04-gains-set.png](test-evidence/train-controller-hw/04-gains-set.png) | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-15 | M9 | Pick Engineer again. | Refused. | Operator stayed `driver`. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-16 | 4.0 | Bench 40 mph / 20 blocks; Manual. | Manual. | Manual; commanded 40.0, authority 20. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-17 | 4.1 | Setpoint 75, 90, 50, 68 °F. | 75, 80, 60, 68 °F. | 75.0, 80.0, 60.0, 68.0 °F. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-18 | 4.5, M14 | Dial 25.3 mph. | 25.3 mph. | 25.30 mph. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-19 **S** | 4.0, M1 | Dial 55 mph, commanded 40. | Capped at 40. | 40.00 mph. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-20 | 4.0 | Dial 30 mph; 8 s. | Accelerates. | 12.34 mph at 480 kW. [05-driving.png](test-evidence/train-controller-hw/05-driving.png) | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-21 **S** | 4.8, M6 | Open left while moving 12.8 mph. | Refused. | Doors closed. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-22 | 4.7, M8 | Lights at spawn (05:00); Interior off. | On at spawn; interior goes off. | Both on; then interior off, exterior on. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-23 | 4.3 | Service brake at 13.38 mph; 1.5 s. | Braking, 0 kW. | 9.36 mph, 0 kW. [06-service-brake.png](test-evidence/train-controller-hw/06-service-brake.png) | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-24 **S** | 4.2, M2 | E-brake at 10.96 mph; try to release. | On; release refused while moving. | "Cannot release: the train is still moving." [07-ebrake.png](test-evidence/train-controller-hw/07-ebrake.png) | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-25 **S** | 4.2, 4.10 | Wait; then release at a stand. | Stops; driver releases. | 0.00 mph; released. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-26 | 4.8 | At a stand away from a station: Open right, then Close right. | Opens, then closes. | Opened, then closed. [08-doors.png](test-evidence/train-controller-hw/08-doors.png) | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-27 | 4.9, M7 | Repeat announcement before any. | Nothing sent. | Nothing sent. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-28 **S** | FUNC-038, ST-10 | Engine failure injected at 20 mph; then cleared and the driver's test. | Detected, e-brake; latched until the test, then resolved. | Detected with e-brake ([09-fail-engine.png](test-evidence/train-controller-hw/09-fail-engine.png)); latched after the bench cleared it; resolved after the release. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-29 **S** | FUNC-038, M4 | Brake failure, Service brake pressed; then cleared and pressed again. | Detected, e-brake; resolved when the brake answers. | Detected with e-brake ([09-fail-brake.png](test-evidence/train-controller-hw/09-fail-brake.png)); resolved after the press. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-30 **S** | FUNC-038 | Signal pickup failure; then cleared. | Detected, stops; resolves on the next Track Signal. | Detected, 0.00 mph ([09-fail-signal_pickup.png](test-evidence/train-controller-hw/09-fail-signal_pickup.png)); resolved on the next Track Signal. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-31 | 4.0, FUNC-026 | Automatic; 6 s. | Follows 40 mph. | Target 40.00; 8.48 mph rising. [10-automatic.png](test-evidence/train-controller-hw/10-automatic.png) | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-32 | M11 | 10×; then pause 1.5 s. | Rate 10; clock held. | Rate 10; clock held at 05:00:58. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-33 | M13 | Spawn R-4 while G-1 runs; remove G-1; spawn G-5. | R-4 SW; G-5 takes the freed HW slot. | SW `[R-2, G-3, R-4]`; HW `[G-5]`. | Pass | None | Ivan Zheng (Claude Code) | 2026-12-10 |
| TC-HW-34 | 4.8, M6, SCRUM-147 | G-1 on DORMONT's block, beacon platform left, 20 mph, authority 5 (not arrived); Manual, target 0; at a stand, Open right. | Refused: only the platform side on a station block. | **Right doors opened.** [11-scrum-147-right-door.png](test-evidence/train-controller-hw/11-scrum-147-right-door.png) | **Fail** | Open defect [SCRUM-147](https://trackoverflow.atlassian.net/browse/SCRUM-147), assigned to Ivan. The fix changes rule M6; needs Ivan's and Jonathan's decision. | Ivan Zheng (Claude Code) | 2026-12-10 |

### 5.3 System with the Pi agents simulated on the host

| ID | Requirement | Inputs and steps | Expected | Actual result and evidence | Pass/Fail | Failure description | Tester | Date |
|---|---|---|---|---|---|---|---|---|
| TC-HW-35 | M13, INTF-010 | `test_harness_hw_system.py`: seven real modules, both Pi agents as processes. | Every train only on its assigned controller; one HW at most. | Passed in 3 of 3 runs. | Pass | None | Ivan Zheng (run by Claude Code) | 2026-12-10 |
| TC-HW-36 **S** | D021 recovery | Pi loss: agent dropped after a step; agent rebooted at a tick. | Harness holds the pending step and recovers; no step lost or repeated. | Both cases passed in 3 of 3 runs. (Before 12-10 one case failed about half the time on a missing cache-log line; not seen today.) | Pass | None | Ivan Zheng (run by Claude Code) | 2026-12-10 |
| TC-HW-37 | FUNC-001, M11 | `measure --system --test-pi process --seconds 30 --speed 1`, G1 dispatched to Green 73. | 1.00×, no slipped ticks. | 1.00×; 301 of 300 ticks; RTT mean 10.19, p99 17.83 ms against 100 ms; 0 slipped ([measure-2026-12-10.txt](test-evidence/train-controller-hw/measure-2026-12-10.txt)). | Pass | None | Ivan Zheng (run by Claude Code) | 2026-12-10 |
| TC-HW-38 | FUNC-002, M11 | Same at `--speed 10`. | 10.00×. | **6.68×**; 2012 of 3013 ticks; RTT mean 12.64, p99 19.88 ms against 10 ms; 950 ticks slipped. | **Fail** | On this laptop the whole system (seven modules plus two simulated Pis) misses the 10 ms slot. Host-bound, not the Pi: TC-HW-39 reached 10.00× with the real Train Pi on a quieter host. Re-run on the demo PC. | Ivan Zheng (run by Claude Code) | 2026-12-10 |

### 5.4 System with the real Train Pi (records)

| ID | Requirement | Inputs and steps | Expected | Actual result and evidence | Pass/Fail | Failure description | Tester | Date |
|---|---|---|---|---|---|---|---|---|
| TC-HW-39 | FUNC-002, 10× | Guide Test C: `per_module.py --system --track-controller-pi process --train-controller-pi physical --schedule utils/schedule_stress.json --seconds 600`, 10×, current code then. | 10.00×. | **10.00×**; RTT mean 8.12, p99 23.50 ms; Train Pi rarely the slowest module ([10x-final-report.md](../bench/pi_hw_results/10x-final-report.md), `6e110f9`). | Pass | None | Recorded in 10x-final-report.md | 2026-11-15 |
| TC-HW-40 | Same | Same at an earlier build on a noisier host. | 10.00×. | 7.60×; Train Pi reply 5.84 ms mean, slowest module in 3.4% of ticks; the tail was the CTC Office (same report). | Fail | Host and CTC Office tail, not the Train Pi; superseded by TC-HW-39. | Recorded in 10x-final-report.md | 2026-11-15 |

### 5.5 Real-Pi runs still to make on this build (agent hash `d01bd06e…`)

The records above are from earlier builds. Before the demo, on the real Pi, with the
bundle rebuilt at the demo commit (steps in
[guide-train-controller-pi.md](../bench/pi_hw_results/guide-train-controller-pi.md)):

| ID | Requirement | Inputs and steps | Expected | Actual result and evidence | Pass/Fail | Failure description | Tester | Date |
|---|---|---|---|---|---|---|---|---|
| TC-HW-41 **S** | D021 | Install the rebuilt bundle; HELLO. | Accepted, hash `d01bd06e…` (or the demo commit's). | Last recorded: accepted at `1d53b5d` (TC-HW-04). Not yet run on this build. | Pass (last record) | Not yet run on this build. | Ivan Zheng | 2026-11-04 (last record) |
| TC-HW-42 | 4.4 on the Pi | Harness with `--train-controller-pi physical`; set gains Kp 400000, Ki 8000 on the HW console. | Committed once; no double write; driver. | Last recorded: gains given to both controllers in the 600 s physical run (TC-HW-39). Not yet run on this build. | Pass (last record) | Not yet run on this build. | Ivan Zheng | 2026-11-15 (last record) |
| TC-HW-43 **S** | 4.2, 4.9, ST-02 | Same; dispatch the first train (HW) to a station; watch the stop, doors, dwell; e-brake once. | As TC-HW-24 to TC-HW-26 and TC-SW-56. | Last recorded: TC-HW-39 ran the stress schedule with the Train Pi for 600 s. Not yet run on this build. | Pass (last record) | Not yet run on this build. | Ivan Zheng | 2026-11-15 (last record) |
| TC-HW-44 | FUNC-002 | Guide Test C, 60 s, on the demo PC. | 10.00×. | Last recorded: 10.00× (TC-HW-39). Not yet run on this build. | Pass (last record) | Not yet run on this build. | Ivan Zheng | 2026-11-15 (last record) |

## 6. Defects and retests

| ID | Requirement | Inputs and steps | Expected | Actual result and evidence | Pass/Fail | Failure description | Tester | Date |
|---|---|---|---|---|---|---|---|---|
| TC-HW-45 | M13 | Red-loop and seven-module tests at `34ff758` (one HW train on either line). | Pass. | 3 failed, plus 2 Pi-loss cases ([test-run-2026-12-10.md](test-run-2026-12-10.md)). | Fail | Tests still asserted Green SW / Red HW. Test fault. | Ivan Zheng (run by Claude Code) | 2026-12-10 |
| TC-HW-46 | M13 | Retest after `601712a`. | Pass. | Passed; again today 3 of 3 (TC-HW-35, TC-HW-36). | Pass | None | Ivan Zheng (run by Claude Code) | 2026-12-10 |
| TC-HW-47 **S** | D021 | The 12-10 `train-pi.tar.gz` (TC-HW-03). | Rebuilt bundle installed before the demo. | Rebuilt at `2b3c58d` and accepted (TC-HW-01, TC-HW-02); not yet installed on the Pi. | Fail (open) | The shared bundle is stale; install the rebuilt one. | Ivan Zheng (run by Claude Code) | 2026-12-10 |
| TC-HW-48 | 4.8, SCRUM-147 | TC-HW-34 after the fix. | Refused. | Not yet retestable: the fix waits on the M6 decision. | Fail (open) | SCRUM-147 open. | Ivan Zheng (run by Claude Code) | 2026-12-10 |

Earlier HW defects, found and fixed between 2026-10-04 and 2026-12-09, are in Jira as
SCRUM-87, 88, 185, 187, 188, 200, 203 and SCRUM-245 to SCRUM-254, with their dates.

### Run totals

| Run | Result |
|---|---|
| Bundle and handshake, 2026-12-10 | Built; current accepted; stale rejected |
| Link tests, 2026-12-10 | 261 passed, 16 failed (all Linux-only, all also failing before), 4 skipped |
| HW console cases, 2026-12-10 | **35 passed, 1 failed** (TC-HW-34, SCRUM-147) |
| System with simulated Pis, 2026-12-10 | 3 of 3 passed, 3 times; 1.00× at 1×; **6.68× at 10×** on this laptop |
| Real Pi (records) | HELLO, cold boot, link echo, replay: pass; 10.00× system run (2026-11-15) |
| Open | SCRUM-147; stale bundle to replace; section 5.5 runs on this build |

## 7. Approvals

| Name | Role | Approval |
|---|---|---|
| Ivan Zheng | Train Controller HW owner and tester of record | Pending |
| Landis Strohecker | QA lead | Pending |
