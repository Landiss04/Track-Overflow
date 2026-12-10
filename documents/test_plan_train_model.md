# Train Model Quality Assurance & Test Plan

- **Test plan identifier** TO-TM-LTP
- **Document version** 1.5
- **Plan updated** 2026-12-10
- **Module and host test date** 2026-12-03
- **Project** Track Overflow — ECE1140 Train Management System
- **Tester of record and Train Model owner** Kevin Schillinger
- **Execution** Automated tests, offscreen checks, and native Windows launcher tests were run.
- **Module and host build tested** `hw_pi_test` at `380312b4cf0fb68b07599e5ea27adf6c7c816f62`

## 1. Introduction

This module plan follows Team 3's *Quality Assurance & Test Plan*, version 0.1
(2026-11-13). It combines the level test plan, case specifications, execution
procedures, and result record using the course's IEEE 829-2008 format.
It covers the Train Model's
physics, passengers, onboard systems, failure injection, operator window, and
interfaces to the Track Model, Train Controller, and shared clock. The standalone
test UI drives the component across its local socket. Host integration tests
exercise Green and Red Line routes with the real module cores.

The [SRS](srs-filled.md) supplies the requirement IDs. The
[Train Model SDD](Railway_Sim_SDD_Train_Model.md) and
[module README](../TrainModel/README.md) describe the design, test fixtures,
and launch procedures.

| IEEE 829-2008 document element | Location |
|---|---|
| Level Test Plan (§9) | Sections 1–4 and 7 cover scope, responsibility, schedule, resources, risks, criteria, and approvals. |
| Level Test Case (§11) and Level Test Procedure (§12) | Section 5 specifies module and host inputs, steps, and expected outputs. |
| Level Test Log (§13), Anomaly Report (§14), and Level Test Report (§16) | Section 5 records module and host results. Section 6 records the native Windows launcher results and supporting evidence. |

Standard reference [IEEE 829-2008](https://standards.ieee.org/ieee/829/3787/).

## 2. Quality management

Kevin owns the module tests and result record. The QA lead, Landis Strohecker,
reviews requirement coverage and disposition of failures. Re-run the module suite
after a Train Model change. Re-run the host integration cases after a change to
the shared clock, train routing, controller boundary, or message mapping.
The group plan covers system acceptance at the final demonstration on 2026-12-10.

Record the tested build, tester, date, expected behavior, observed behavior, and
defect reference. Use the group plan's GitHub Issue procedure for
confirmed defects. Mark a case **Pass** when each expected output is observed
within the stated tolerance. Enter **Fail**, the actual output, and the issue
reference when a case misses its expected result. A failed safety case marked **S** fails the
applicable acceptance gate. Mark a case **Blocked** when a prerequisite prevents
execution. If setup fails or a safety case fails, stop dependent cases and resume
them from the specified initial state after recovery. Approval requires review of
the open findings.

## 3. Test strategy and environment

Unit tests use deterministic inputs and seeded passenger draws. Component tests
exercise model steps, snapshots, the fleet, wire formats, the Qt Quick windows,
and the standalone socket link. Integration uses the host harness and hardware
controller cores on the host. Stress testing compares equal tick sequences at
1× and 10× and times a 20-train fleet.

The execution host was `kevin-Server`, Ubuntu 26.04.1 LTS, with an AMD Ryzen 7
5700X and 30 GiB of memory. The Train Model virtual environment had Python
3.14.4, PySide6 6.11.2, and pytest 9.2.0. Qt ran offscreen
with the software renderer. The two-process cases used local sockets. The Red
and Green layout files were available.

### Reproduce the automated run

Run from the repository root using the existing `TrainModel/.venv`.

```bash
export PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software
(
  cd TrainModel
  .venv/bin/python -m pytest -ra --junitxml=/tmp/train-model.xml
  .venv/bin/python -m mypy main.py test_ui.py train_model/
)

TRACK_OVERFLOW_ROUND_TRIP=1 TrainModel/.venv/bin/python -m pytest -ra \
  --junitxml=/tmp/train-model-host.xml \
  common/harness/tests/test_harness_train_loop.py \
  common/harness/tests/test_harness_edges.py \
  common/harness/tests/test_harness_modules.py \
  common/hw_link/tests/test_train_step_rollback.py

TrainModel/.venv/bin/python -m pytest -s common/harness/tests/test_harness_red_loop.py
TrainModel/.venv/bin/python TrainModel/tests/ad_banner_check.py
TrainModel/.venv/bin/python TrainModel/tests/train_selector_check.py
```

## 4. Scope boundaries

The Train Controller owns speed enforcement, door interlocking, stop selection,
and failure detection. This plan checks Train Model inputs and outputs at those
boundaries and exercises the controller behavior in the host integration cases.
Whole-system Windows startup timing, physical Raspberry Pi USB communication,
and instructor acceptance belong to the group plan. The Blue Line layout is a
standalone test fixture under D010. The final route scenarios use Green and Red.

## 5. Test procedure and execution record

Kevin Schillinger is the tester of record for the run dated 2026-12-03. Bare test
filenames refer to `TrainModel/tests/`. Use the listed fixtures and commands in
section 3 for the full parameter sets.

| ID | Test and trace | Inputs and steps | Expected outputs and pass criteria | Result and evidence |
|---|---|---|---|---|
| TM-01 | Longitudinal physics and speed-control boundary — REQ-FUNC-039, D006, D009 | From rest on level track, use passenger loads of 0, 148, and 222. Send 480,000 W for one step at each of 0.01, 0.1, and 1.0 s. For stopping, reach 5 m/s, cut power, and apply each brake at −6%, 0%, and +6% grade. | At launch, acceleration equals net force divided by operating mass, speed equals a × dt, and offset equals ½ × a × dt². At a stop, distance equals v²/(2 × deceleration), speed is zero, and position holds on the following five ticks. The separate energy and speed-boundary assertions in the fixture must pass. | **Pass.** `test_physics.py`, `test_physics_extended.py`, `test_integration.py`, and `test_model_invariants.py`. |
| TM-02 | Passenger count, capacity, and mass — REQ-FUNC-040.4, REQ-FUNC-041, Train Model shard | At rest, send boarding counts of 0, 148, and 222 with the left door open. Separately send 40 with both doors shut. For the disembark check, start full and repeat with seeds 0–9. Open left, open both, close both, and open right before moving to a second stop. | Operating mass equals 40,900 kg + (5 + onboard) × 77.1107 kg. Remaining capacity is 222 minus onboard. Closed doors board zero. Door changes after the first draw leave the count fixed until the next stop, where the test observes a fresh draw. | **Pass.** Passenger and mass cases in `test_physics.py` and `test_physics_extended.py`. |
| TM-03 | Track signals, beacon, block, and position — REQ-FUNC-042, REQ-FUNC-046, D013, Train Model shard | Send 13.5 m/s and 12 blocks of authority. With a fresh model, use the 120-tick polarity script at 480,000 W and dt = 0.1 s. Send a valid left-platform beacon with underground false before a station, then exceed the encoded length boundary by one byte or send platform `Q`. | The controller reports 13.5 m/s and 12 blocks. The block-change flag is true only on polarity flips, and offset restarts with that tick's displacement. The valid beacon appears on the station tick. A 129-byte or malformed beacon is rejected, leaving the snapshot unchanged. | **Pass.** `test_beacon_codec.py` and track-signal, beacon, and polarity cases in `test_physics_extended.py`. |
| TM-04 | Cabin, lights, doors, and announcements — REQ-FUNC-035, REQ-FUNC-043–045 | Start with a 20 °C cabin. Step 0.1 s with a 30 °C setpoint. At rest, drive each light and door through its two Boolean states, including left-only and right-only. Submit `Next stop: Station B` in the Qt test. | After one tick, temperature equals 30 + (20 − 30) × exp(−0.1/300) °C within 10⁻¹² °C. It converges to 30 °C without overshoot. Light and door outputs match their individual commands. The popup displays exactly `Next stop: Station B`. | **Pass.** `test_physics_extended.py`, `test_ui_sync.py`, and its `announcement_check.py` helper. |
| TM-05 **S** | Passenger emergency brake application — REQ-FUNC-047, D011 | Reach 10 m/s, pull the passenger emergency brake, and set power to 0 W. After stopping, request 480,000 W for 50 ticks without releasing the latch. Repeat the initial braking step with brake failure set. In the operator UI, click Apply emergency brake, then Confirm. | The emergency brake output is true, speed reaches 0 m/s, and it stays there during the 50 ticks. With brake failure set, the emergency brake still applies full emergency deceleration. The UI offers no release action. | **Pass.** Physics and real-window brake checks in `test_physics_extended.py` and `test_ui_sync.py`. The controller release protocol is checked in TM-14. |
| TM-06 **S** | Engine, signal pickup, and brake failures — REQ-FUNC-048, Train Model shard | At 5 m/s, inject engine failure and send 480,000 W. At block C3, inject pickup failure with speed command 13.5 m/s, authority 12 and limit 12.0 m/s. At 10 m/s with brake failure, separately request service brake and emergency brake, then repeat using a passenger pull. | Engine failure produces a coasting step equivalent to 0 W. Pickup failure yields null speed command and authority while block C3 and the 12.0 m/s limit remain. Service brake output is false under brake failure, and either emergency path produces full emergency braking. Active failure buttons are red. | **Pass.** Physics, UI synchronization, and announcement/failure color checks. Host integration also checked that the controller stopped the train after pickup loss. |
| TM-07 **S** | Invalid input and isolation — REQ-NFR-003–004, REQ-INTF-004, Train Model shard | On separate steps send power −1 W, dt 0 s, speed limit −0.1 m/s, grade +90°, authority 2³¹, and a float NaN in a numeric field. Submit negative power from the test UI. In the integrated fixture send G1 a valid command and G2 power −1 W on the same tick. | Each invalid step returns a field or time-step error and preserves the affected snapshot. The UI displays the reason and retains the pending draft. The integrated reply names G2 as rejected, preserves G2 output, and reports G1 advancing. | **Pass.** `test_input_submission.py`, `test_harness_extended.py`, `test_integration.py`, `test_model_invariants.py`, and `test_module_process.py`. The Qt test confirmed the error is visible and the invalid draft remains pending. |
| TM-08 | Fleet, transport, and standalone test UI — REQ-INTF-001.3, D005, D010 | Launch `main.py` and `test_ui.py` using a shared local socket name. Step T-1, then use Add train to create T-2 and select it. Send 200 kW to T-2 with T-1 at 0 kW. Open a second client, disconnect the first, and reconnect. | The launchers connect. The selected roster is T-1 and T-2, and only T-2 receives the edited power and moves. The second client receives `busy` while the first owns the socket. After takeover the new client sees a fresh train at 0 m/s and 05:00:00. | **Pass.** `test_contract.py`, `test_fleet.py`, `test_harness_trains.py`, `test_link.py`, `test_link_malformed.py`, `test_module_process.py`, and `train_selector_check.py`. Both launcher processes connected successfully offscreen. |
| TM-09 | Train telemetry display — REQ-INTF-001.3, REQ-FUNC-040–041, D002 | Start G1 and R1 at rest. Board 10 on G1 with its right door open and power 0 W. Close its door, apply 10 kW on a 0.5° grade for twenty 0.1 s ticks, then select G1 followed by the unstepped R1. | G1 shows 105.6 × 8.7 × 11.2 ft, 46.4 short tons loaded, 1.8 mph, 0.63 ft/s², 5 crew, 10/222 passengers, and 10/480 kW. R1 shows 0.0 mph and 0/222 passengers. | **Pass.** G1 displayed 105.6 × 8.7 × 11.2 ft, 46.4 short tons loaded, 1.8 mph, 0.63 ft/s², five crew, and 10/222 passengers. The power command showed 10/480 kW. R1 showed 0.0 mph and 0/222 passengers. Existing GUI regressions and `ad_banner_check.py` also passed. |
| TM-10 | Shared clock, fast-forward, and load — REQ-INTF-013, REQ-NFR-001.2, REQ-NFR-002, D006, D017 | From a fresh state at each of 1× and 10×, submit 100,000 W and advance to exactly 50 ticks. Pause and resume the clock, then drop the link. Inject a one-tick drift. In a separate load run step 20 trains for 100 ticks. | At tick 50, both clocks show 05:00:05 and snapshots match. Each dt is 0.1 s. Pause and link loss hold the clock. A one-tick warning shows 0.1 s of drift. The fleet's mean processing time is under 10 ms per tick. | **Pass.** `test_elapsed_clock.py`, `test_harness_clock.py`, `test_integrated_clock.py`, `test_view_interval.py`, and `test_fleet.py`. The separate 10 Green / 10 Red timing sample averaged **0.571 ms per tick** on this host. |
| TM-11 | Standalone track, limiter, and dwell — D005, D007, D009, D010 | In the stand-in track fixture advance across the first 50 m block. In the limiter fixture enter 480 kW at 0.6 m/s above the 50 km/h cap. In the dwell fixture apply 480 kW for 21 ticks, brake to rest at Station B, open the left door, then request closed doors and 480 kW immediately. | The track moves to the next block and flips polarity. The limiter cuts power to 0 W and applies the service brake. For 45 simulated seconds, the dwell holds speed at 0 m/s, keeps the left door open, and keeps power at 0 W. The door closes and the train can move after expiry. | **Pass.** `test_harness.py`, `test_track_stub.py`, `test_speed_limiter.py`, and `test_station_dwell.py`. |
| TM-12 **S** | Green Line station, safety, and yard return — REQ-FUNC-036–037, REQ-FUNC-047, D007, D011, D022 | With the host clock starting at 05:00:00 and controller fixture gains Kp = 400,000 and Ki = 8,000, dispatch G1 from the Green yard to Glenbury 65, then Dormont 73. Run the automatic Dormont-and-return fixture and the separate pickup-loss, broken-rail, and passenger-brake scenarios. | G1 leaves at block 63, stops at 65 and 73 with right-side doors only, and dwells at least 45 simulated seconds at 65. The return retires G1 at 57 once. Pickup loss and passenger pull stop the train. A broken rail in 68 appears occupied and G1 stops in 66. | **Pass.** `common/harness/tests/test_harness_train_loop.py`, including the enabled `ReturnToYardTest`, `SignalPickupTest`, and `EmergencyBrakeTest`. |
| TM-13 | Mixed Green/Red dispatch and dwell — REQ-INTF-006–007, REQ-FUNC-036, D007, D021 | In the seven-core host fixture dispatch G1 to Green 65 and R1 to Red 16. When R1 is at rest with its platform doors open, dispatch it to Red 21 immediately. | R1 traverses blocks 9 through 16 in ascending order, stops in block 16, and holds its doors open for ≥45 simulated seconds. No tick is rejected and no train leaves the track. | **Pass on host.** `common/harness/tests/test_harness_red_loop.py`. R1's observed door-open interval was **45.1 sim s**. |
| TM-14 **S** | Controller release of the passenger emergency brake — REQ-FUNC-047, D011 | Initialize G1 through the module harness and pull the passenger emergency brake. At dt = 0.1 s, send three consecutive steps with controller `emergency_brake` set to false, true, and false. | The reported emergency brake stays active on the first two steps. The true-to-false transition clears the passenger latch and the reported emergency brake on the third step. | **Pass.** `test_module_process.py::test_controller_brake_going_off_clears_a_passenger_pull`, `test_physics_extended.py::test_pull_holds_until_the_controller_brake_goes_off`, and `EmergencyBrakeTest::test_passenger_pull_and_release` in the host harness. |
| TM-16 | Harness edge and hardware-link boundary regression — D005, D021 | Send a hardware-link STEP changing the roster from R1/R2/R3 to R2/R4/R1 with malformed R2 light state `[false]`. In the separate sales fixture, set 600 tickets/min, place G1 in Green block 63 and R1 in Red block 9, and step 0.1 s with an empty controller input. Pass the generated sales through the harness edge. | The malformed STEP is refused and the previous roster order and all train states are unchanged. The sales fixture yields more than 10 station records and the CTC validates the records. | **Pass after retest.** The Train Model edge and rollback checks passed on 2026-12-03. The targeted ticket-sales case passed on 2026-12-04 at `5a322cc`, confirming that the corrected fixture produced more than 10 records and CTC accepted them. |
| TM-17 | Native Windows window and minimum display — REQ-INTF-001.3, REQ-INTF-008, REQ-INTF-011 | Set the Windows 11 test desktop to 720 × 450. Run `TrainModel\.venv\Scripts\python TrainModel\tests\windows_startup_check.py`. Open both launchers, confirm an emergency-brake pull by mouse, and use the keyboard to enter 10 kW and submit it from the test UI. | Both launchers report PASS, the window frames fit the work area, and their icons are present. The brake state changes to applied after confirmation. The test UI accepts the keyboard input and shows the submitted 10 kW command. | **Pass after the sizing fix.** In the initial 2026-12-04 run, both launcher frames measured 720 × 481 in a 720 × 402 work area on the 720 × 450 Windows desktop. Each extended 79 px below the work area, and the startup check exited 1. Both icons were present. Mouse confirmation applied the passenger emergency brake, and the test UI displayed the keyboard-submitted 10 kW and accepted 10,000 W. The fixed build passed every check at 720 × 450. See §6 for both runs. |

### Run totals and follow-up

| Run | Result |
|---|---|
| Train Model pytest regression | **886 passed, 13 skipped, 0 failed** in 41.39 s. Twelve intentionally disabled historical Train Model door-interlock cases and one stub-only case were skipped. The controller interlock was exercised by the Green route test. |
| Shared host integration and mixed Red/Green run, 2026-12-03 | **104 passed, 1 failed** across 105 distinct pytest cases, plus 11 passing subtests. The original TM-16 ticket-sales fixture produced zero records. |
| TM-16 ticket-sales retest, 2026-12-04 | **1 passed** in 0.14 s at `5a322cc`. Ran `common/harness/tests/test_harness_edges.py::EdgeContractTest::test_the_ctc_office_takes_the_track_models_sales` only. |
| Static analysis | **Pass.** mypy reported no issues in 14 source files. |
| Additional GUI checks | **Pass.** Banner, fleet selector, and the G1/R1 telemetry probe. |
| Customer acceptance | Customer sign-off remains open and is recorded at the system demonstration. |
| TM-17 fullscreen retest, 2026-12-04 | **Pass at 1440 × 960.** Both launcher frames measured 1410 × 912 and fit inside a 1440 × 912 work area. **Fail at 720 × 450.** Both frames again extended 79 px below the work area. Icons, mouse brake confirmation, and keyboard submission of 10 kW passed at both resolutions. |
| TM-17 after sizing fix, 2026-12-04 | **Pass at both resolutions.** At 720 × 450, both launcher frames measured 594 × 402 and fit inside the 720 × 402 work area. At 1440 × 960, both frames still measured 1410 × 912 and fit. Both icons were present, and mouse brake confirmation and keyboard submission of 10 kW passed at both resolutions. |

### December 7 source and host follow-up

The module regression had 886 passes and 13 skips. The targeted host run had
106 passes, including TM-12 Green station, safety, and yard return, TM-13
mixed Red and Green operation, and TM-16 ticket sales and rollback. The Red
door-open interval was 45.1 simulated seconds.

| Scenario | Host observation |
|---|---|
| Manual speed | At an allowed 20 mph target, the last ten speed samples were 19.47–19.82 mph. |
| Closed block | After Green 68 was closed while G1 was moving in block 64 at 13.09 m/s, G1 stopped in 67 and stayed out of 68. |
| Invalid input | The host rejected Kp = −5 and a blank CTC destination. Gains and dispatch orders stayed unchanged. |
| Yard return | After a manual return from Glenbury, G1 stopped in Green 57, retired once, and cleared the block after the report propagated. |

A later targeted integration and Pi transport run had 131 passes. A
45-minute host replay of the schedule observed 32 door openings, all at
scheduled stops. The first Green stop was Pioneer at 05:30:18.2.

## 6. Native Windows execution record

These results use the Python launchers in TM-17. The team's
[test-case workbook](test-case-template.xlsx) can also record these results.

| Test ID | Actual output / measurements | Outcome | Performed by | Date and time (with time zone) | Evidence or issue reference |
|---|---|---|---|---|---|
| TM-17 | Windows 11 build 26300.9974 on `kevin-vm`, desktop 720 × 450, `hw_pi_test` at `d5ae2d1`, Python 3.14.4 and PySide6 6.11.2. Both frames were 720 × 481 against a 720 × 402 work area. Both icons were present. Mouse brake confirmation and keyboard submission of 10 kW passed. | Fail | Codex via SSH | 2026-12-04, 10:44 a.m. EST | `C:\Users\k\to-build\tm17-d5ae2d1\run-verified.log` and `720x450\startup.log` in the same run folder. |
| TM-17 (fullscreen retest) | Fullscreen VM viewer on the laptop's 2880 × 1920 panel with a 1440 × 960 logical viewport. Windows 11 build 26300.9974 on `kevin-vm` at 100% scale, Train Model source `d5ae2d1`. Both native startup checks passed at 1440 × 960 and failed on frame fit at 720 × 450. Both input checks passed at both resolutions. | Pass at 1440 × 960. Fail at 720 × 450. | Codex via SSH | 2026-12-04, 11:33 a.m. EST | `C:\Users\k\to-build\tm17-d5ae2d1\fullscreen-cases.log` and the startup logs and screenshots in the two fullscreen run folders. |
| TM-17 (sizing fix) | Same Windows VM and fullscreen viewer. Train Model source `d5ae2d1` with the local `ui/aspect_lock.py` fix. Both native startup checks and both input checks passed at 720 × 450 and 1440 × 960. | Pass | Codex via SSH | 2026-12-04, 11:48 a.m. EST | `C:\Users\k\to-build\tm17-minimum-fix-1\fullscreen-cases.log` and the startup logs and screenshots in the two fullscreen run folders. |

## 7. Approvals

| Name | Role | Approval |
|---|---|---|
| Kevin Schillinger | Train Model owner and tester of record | Approved 12/10 |
| Landis Strohecker | QA lead | Approved 12/10 |
