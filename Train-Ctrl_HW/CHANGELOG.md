# Train-Ctrl_HW — changes for review

Everything changed in the HW Train Controller module since Ivan's last commit
(`493f16e`, "update compiled Python bytecode for check.py"), up to the
vital power command (2026-10-24). Work by Jonathan Tsang, with Claude. Open, unfixed items are in
[`OPEN_ISSUES.md`](OPEN_ISSUES.md); rules and their status in
[`REQUIREMENTS.md`](REQUIREMENTS.md).

Base for every check below: `python main.py --check` (run with the module's
venv) — 0 QML warnings, 0 behaviour problems at `700d83d`, and again after
the 2026-10-21 changes.

---

## 1. Where things stand (net effect)

### Control and safety (`train_ctrl/`)

| Area | Behaviour now |
|---|---|
| Maximum power | 480 kW (truth `modules/train-model.md`: 4 × 120 kW, provisional). Before: 120 kW, which held the rated 0.5 m/s² only to about 10 mph; now to about 67 km/h (0 → 70 km/h in 43 s). |
| Traction under braking | Power is 0 W whenever the service brake is applied, and the PI integrator holds (truth `arbitration/traction-cut-under-braking`). Before: up to 120 kW against the brake. |
| Stopping on a zero target | A target of 0 brakes the train to a stand instead of leaving it creeping inside the service band. |
| Service band | 0.05 m/s. Ivan's 0.5 m/s left slow-downs about 1.1 mph over target, since nothing slows the train once the brake lets go; 35 → 30 mph now settles at 30.08 mph (480 kW, 0.1 s step), with no brake chatter. |
| Authority | A count of blocks remaining, used as given (M16): it changes only when a new count arrives, and the control law stops the train when it reaches 0. Nothing counts blocks: integrated, the Track Model sends the next block's count after the Train Model reports a block change to it; on the bench, the **Block change** button sends one fewer. The 100 m countdown is gone (2026-10-21). |
| Failure detection | The Train Model no longer reports failures (truth), so the controller infers them from what it sends back (`detect_failures()`, REQ-FUNC-038): brake — service brake commanded (e-brake off) and the next tick's service brake state still off (before 2026-10-21: off for 0.5 s); engine — the engine test (one tick of full power and one of none, the brake off; a pull under 0.2 m/s² is dead), run at every departure from a stand, every 5 s under way when the speed law asks for power below the target, and when a steady fall asks for it (over 6 s, power on and no brake on every tick, and the speed falling more than 0.05 m/s along a straight line, away from the target); a dead verdict under way is tested once more before it latches, and rolling back 0.1 m/s under power latches it (2026-11-03, R52; until then the steady fall latched it alone, and from a stand 2 s of power with no rise ran the test, R49) (2026-10-31, R43; before: power that should pull ≥ 0.1 m/s² leaving the speed flat for 2 s, which tripped on grades); signal pickup — commanded speed or authority arrives null (2026-10-28; before: both dropping to 0 together from ≥ 2 blocks, which a valid stop could trip). The bench's failure rows inject into the bench's simulation (Murphy) and the controller has to find them. Rules are the team's own design (`REQUIREMENTS.md` §4). |
| Any detected failure | Emergency brake applied and latched, power 0, target 0; the driver's target refused. Manual/Automatic switching is allowed (refused until 2026-10-21), so the driver can try the train. A brake failure resolves when a service brake commanded with the e-brake off reads applied in its report (2026-10-24); a signal pickup failure when commanded speed and authority both arrive non-null again (2026-10-31); an engine failure when a differential test at a stand, started by the driver's release of the e-brake, shows the engine pulling (2026-11-01; 2026-10-31, the driver's try; before, only the test bench cleared it). The e-brake latches once, on detection: at a stand the driver may release it with the failure still latched, and it is not engaged again (M2, M3; Manual since 2026-10-21, Automatic too since 2026-10-31). |
| Engine failure | Traction is zero in the bench simulation, and rolling resistance acts (2026-10-31), so a dead engine slows as on the Train Model; detected as above. With only an engine failure latched, the driver's release of the e-brake at a stand runs the engine test, and a pull of 0.2 m/s² or more resolves it. Outside a test, the service brake holds the train, and while held at a stand the test runs again every 10 s (R48). The test frees the train for one tick of power and one without, then brakes again, so a train believed broken no longer rolls about 2 s with the brakes off (2026-11-03, R52; before, R46's full power then 0 W over two halves; 2026-10-31 to 11-01, a try under the speed law, R44). Rolling back 0.1 m/s or more with no brake asked for engages the emergency brake. Any other failure found during a test abandons it. The traction cap is the Train Model's, 35,459 N (was 25,717 N). |
| Signal pickup failure | The bench simulation sends zeros for commanded speed and authority, as the Train Model does; once detected they are treated as 0 until the bench clears it. The signal lights are unaffected. Once detected, the console shows "--" for commanded speed and "Stop in" (hero tiles and numbers drawer) rather than a 0 that reads like a real command. |
| Brake failure | Only the service brake fails (truth `modules/train-model.md`); the emergency brake still works. Once detected, the controller applies the emergency brake; the service brake is still commanded when asked for and its button stays live, so the driver can try it (M4, 2026-10-21; before, the request was dropped and the button greyed). Since 2026-11-01 a press the brake does not answer is dropped, a press works under the emergency brake, and the first answered press resolves the failure; with the failure latched and the emergency brake released, moving 0.1 m/s either way engages it again (R47). Detected 0.2 s after the press on the bench (one tick to command it, one for the answer; before: 0.6 s), in Manual and Automatic. In the bench simulation, rolling resistance (C_rr 0.002) acts under an injected brake failure only; the controller models none (M19). |
| Emergency brake release | Only by the driver, only at a stand, in either mode, failure latched or not (before 2026-10-21: never with a failure; until 2026-10-31: only in Manual with one). A Train Model report of "off" never releases it (D011). A passenger pull is an emergency brake state that turns on while the controller is not commanding it, so a state still reported on after the release (the last command echoed, or a held passenger latch) does not latch it again: the driver's release overrides it (M2, 2026-10-21). One exception since 2026-11-01: with a brake failure latched, the train moving 0.1 m/s either way after the release engages it again (R47). The console's note under *Stop the train* says "Emergency brake engaged.", with ": rollback detected" or ": runaway detected" when the controller engaged it again (`8cb89dc`). |
| Reported state | Received, never made up: emergency and service brake state as two signals (M18), Door State and Light State. On the bench the simulation reports them: service false while an injected brake failure blocks it; doors and lights follow their commands on each change, with no door interlock of its own (the Train Model's is commented out, so the controller is the interlock), and a state the bench publishes stands until the next command. |
| Speed limit | Commanded speed is the only cap, in both modes (`REQUIREMENTS.md` M1): the controller cannot know the true limit. Automatic targets it; the driver's target is capped at it when set and lowered with it when it drops. No 70 km/h cap since 2026-10-21 (before: the lower of the commanded speed and 43.5 mph); the dial's 70 km/h scale is display only (M14). The separate `speed_limit` input, row and readout are gone. |
| Doors | The controller's (M6), with station boarding in both modes (2026-10-24): on arrival (the beacon received, authority 0, commanded speed 0, at a stand) it opens the platform side, holds the 45 s dwell (truth D007) from Door State reporting it open, then closes the doors; after the dwell the Manual driver may work the platform side until a new Track Signal, which closes and locks the doors. No traction while a stop holds the train or a door is open; doors are closed while moving. Away from a station, Manual opens either side at a stand. Before 2026-10-24: the dwell was the Train Model's, Automatic only, ended by the Track Signal; a beacon heard while running through a station armed a stop that could open the doors off a platform. |
| Announcements | A command to the Train Model (M7), sent automatically in both modes: "The train *id* is arriving soon" at 3 blocks of authority, never at a station, and at a departure (from the yard, or from a station after "departing") at once with 3 blocks or fewer (2026-10-24); "The train *id* has arrived at *station*" on arrival; "The train *id* is departing from *station*" once the doors report closed for a new Track Signal, after the dwell. Each held 5 s of system time. In Manual the press repeats the last of them, held the same way. Before 2026-10-21: Automatic sent the station name on a new beacon; before 2026-10-24, the first authority a train received never announced. |
| Lights | Automatic in both modes (M8, 2026-10-21): on with an underground beacon and at 18:00; off with a later not-underground beacon (unless night) and at 06:00 (unless underground). Only those changes act; the driver's own choice stands in between. A train spawns with nothing on, lights included, and one spawned at the yard between 18:00 and 06:00 has its lights set on (2026-10-21; before, lights started on). |
| Operators and trains | No driver before a train's gains are set (M9, 2026-10-21): selecting an uncommissioned train signs the driver out, Driver is refused, and the sign-in view says the train is waiting for its gains. A new train has no mode selected; picking Automatic, signed in or not, applies the default gains and hands the console to the driver, and picking Manual opens the engineer's pop-up (2026-11-14, R53; before, a new train showed Automatic and only the engineer's Set gains commissioned it). `main.py --auto-gain` starts every spawned train in Automatic with the default gains. Spawning a train keeps the current selection. The gains hand-over signs a driver in only if the engineer is still signed in on the train just commissioned (2026-10-24; before, it signed one in unconditionally after 1.5 s). |
| Emergency brake access | The driver only, to engage or release, in either mode (M2); a passenger pull still latches it. |
| Time | A fixed 0.1 s step (truth D017); 10× runs 100 ticks a second instead of a longer step. The system time is an input (M11, 2026-10-21): `step_all` takes it each tick, in seconds since midnight as `utils/system_clock.py` counts it, from the harness clock or the bench's own (from 05:00:00, simulated time). The console's clock shows the time the controller received. Pause on the bench holds every train and the bench clock. The bench clock starts at the first commissioning and then always runs, whichever train is selected (2026-10-21; before, only while the selected train was commissioned). |
| Fleet input | `step_all(dt, inputs_by_id, time_s)` refuses a tick whose set is missing any signal sent every tick, so a stale brake state cannot read as a brake failure; any `dt` other than the fixed 0.1 s step; and a `time_s` that is not a finite time of at least 0. |
| Outputs to the Train Model | `ControllerCore.commands()` returns `TrainModelCommands` in SI, one field per truth signal (power, service/emergency brake, door bool[2], light bool[2] interior/exterior, temperature setpoint °C, announcement), plus this module's `power_verified` (M21, 2026-10-24); `commands_changed` emits on change for the central harness (D005). |
| Vital power command | Calculated three times a tick from the same inputs (`vital.py`) and used only if at least two results agree (M21, 2026-10-24). With no two equal, a vitality breach: 0 W, the emergency brake latched, `power_verified` false, and a "Vitality breach" pill until a tick agrees; the driver may release the brake only after that. Speed curves and every power command are unchanged (43 mph: 42.89 at 42.3 s; 60 mph: 60.11 at 120 s). |
| Train Model interface | One way in, `read_inputs` through `step_all`: SI in truth shapes (signed actual speed, `emergency_brake_state` and `service_brake_state`, `door_state` / `light_state` bool[2], beacon station + side + underground); `failure_status` is gone (truth withdrew it). The whole set is checked before any of it is applied. The console's `apply_inputs` slot, a second way in, is gone (2026-10-21). |
| Bench and controller | Separate (M0, 2026-10-21). `ControllerCore` holds only what it receives and sends: the toy plant, Murphy's injected failures and the plant's command edges moved to `train_ctrl/bench_sim.py` (`SimTrain`, no Qt). Standalone, the console steps the fleet the way the harness does: each train's signals from its `SimTrain`, one `step_all` with the bench clock, the commands back into the simulation. Speed curves are unchanged (0 → 43 mph reaches 42.9 mph at 42.3 s, and 11.18 / 22.37 / 33.55 mph at 10 / 20 / 30 s, before and after). |
| Bench interface | `apply_bench_inputs` converts the bench's mph / °F once, checks the set with `read_inputs`, and edits the bench's simulation; the controller gets it on the next tick, as it would a harness signal. A set it cannot read is refused whole and shown as a "Not sent" callout on the bench; so is any edit to a train a harness drives. Clearing an injected engine failure still clears it in the controller too, until the controller detects its resolution itself (`OPEN_ISSUES.md` #23); brake and signal pickup failures it resolves itself. Gains are commissioned only from the engineer's pop-up. The bench cannot set the service brake state. |
| Units on screen | Imperial throughout, conversion factors from truth `conventions/units.md`; acceleration in the numbers drawer is m/s², a debugging exception (M12). |
| Code conventions | snake_case verb slots, unit-suffixed constants, no magic numbers, docstrings, `TrainControllerError` / `InvalidInputError`, flake8 79/72 with pep8-naming clean (the whole folder since 2026-10-24). |

### Console UI (`ui_parts/`)

- Header names the train and shows Automatic / Manual only; an E-BRAKE badge
  for the emergency brake and one pill per reported failure, and a
  "Vitality breach" pill during a breach (M21, 2026-10-24).
- The **Cab controls** panel (was Doors & cabin): its badge reads "Doors
  free" or "Doors locked" in Manual, "Locked" in Automatic; greyed door
  tiles are the only cue for what the driver cannot do (2026-10-24).
- A **Station dwell** pill in both headers during the dwell: filled when
  it starts, emptying to white over the 45 s, at a fixed width so nothing
  beside it moves (`components/DwellPill.qml`, 2026-10-24).
- The numbers drawer's Motion card shows the three power calculations and
  the vote (2026-10-24). The drawer is to be removed in the final
  iteration (`OPEN_ISSUES.md`, Notes).
- Searchable **train picker** (`components/TrainPicker.qml`) on the console and
  the bench: type a number, ID or line; All / Green / Red chips; ↑ ↓ Enter
  Esc; "N of M trains". The roster refreshes only when a train is added or
  removed.
- **Failure banners removed** — failures show in the header pills, the Stop
  panel badge ("Brakes failed" / "Emergency" / "Braking"), the numbers drawer
  and the hint under the speed dial.
- **Traffic light**: Ivan's sizing; colours from style-guide tokens
  (`danger` / `warning` / `success`). Shows the real aspect during a signal
  pickup failure.
- **Sizes are Ivan's**: the four top readouts at 72 px (`size_hero`, a pending
  token), dial figures scaled to the dial, 52 px door/light tiles with small
  labels, emergency-brake text at 18 px (never changed).
- The temperature dial is keyboard-reachable (arrow keys, focus ring); the
  speed dial is not, by decision (M14). The speed dial keeps a fixed 70 km/h
  scale; a press in its bottom gap reads 0, and a drag past either end holds
  that end instead of wrapping.
  The gains dialog keeps keyboard focus inside it.
- Door tiles read "Open left" / "Close left" (and right), greyed when the
  driver cannot use them ("stop first" text removed 2026-10-21); the header
  shows a Paused pill.
- The train picker works while signed out, so a driver signed out by an
  uncommissioned train can pick their way back (2026-10-21).
- Light and door tiles always act when pressed: a state the bench
  published no longer locks them (2026-10-21).
- Nothing is cut off (2026-10-21): the announcement button wraps to two
  lines and reads "Sending automatically" in Automatic; the Stop panel's
  badge reads "Brake fault", leaving its title room.
- Style-guide fixes: signal-head, scrim and readout colours on tokens; bench bar
  on `radius_lg`. The service brake stays amber (`brake_service`, a pending
  token) by decision.
- Lights are named interior / exterior (truth).

### Test bench

- **Remove train**: red at all times, next to the train picker; the first press
  arms it ("Remove T-114" / Cancel).
- Bench bar in three groups: train (picker, remove) | spawn (number, line,
  stops at, spawn) | status line (train count · last note) and 1× / 10×.
- "Send to controller" sends only the rows edited, not the whole draft.
- The cab column is gone (2026-10-16): the cab is driven from the console
  only. The bench holds Train Model rows on the left, injected failures and
  the signal aspect on the right. Pause holds the whole simulation.
- Train Model rows follow truth shapes: beacon as three fields, failures in
  engine / pickup / brake order, interior / exterior lights, emergency-brake
  report only (no service-brake row). The emergency row is
  `emergency_brake_state` (was `brake_state_emergency`, 2026-10-21) and
  acts as a passenger pull.
- **Block change** button in the Inputs header (2026-10-21): sends the next
  block's authority, one fewer, as the Track Model does.
- **`at_station`** row (2026-10-21): at a station the beacon rows are heard
  every tick; otherwise once, when one of them is sent.
- Spawning a train no longer switches the bench or the console to it.
- `at_station` sits under `authority_blocks`; **Set time** beside the
  bench clock sets it to a time of day, typed as HH:MM or HH:MM:SS
  (2026-11-01; from 2026-10-21, three wheels, dragged or scrolled). The status line and
  the announcement output wrap instead of being cut off.
- Outputs panel adds the Announcement row; values at 18 px.

### Self-check (`check.py`)

New or changed checks cover: the traction cut, failure responses and the
release rule, removing a train, the door interlock and repeat presses, the SI
interface and bench conversion, bad input leaving nothing applied, the bench
sending only edited rows, the roster signalling only on change, and the train
picker's search. The 10× check waits on the speed gain instead of a 300 ms
stopwatch (it failed 4 of 4 runs on Windows before).

2026-10-21, in the order made:

- The check drives the controller only through the bench simulation or
  `step_all`, never by writing its state. New checks: stepping the
  controller moves nothing it receives (M0); a held emergency report does
  not undo the driver's release, a new turn on does latch (M2); a tick
  missing either brake state is refused (M18); the harness's time reaches
  the controller and a bad time is refused (M11); a bench block change
  spends one block and the controller receives it (M16). Each fails on the
  previous commit. Two waits that timed out unchecked (the 35 mph climb
  before the slow-down test, which then sped up to 30 mph instead of
  slowing to it, and the dial-scale test) now send and tick first, and the
  climb is an `expect`.
- New checks for a light tile answering after a bench light edit,
  underground lights from the bench, the beacon heard only at a station or
  once after a send, the three automatic announcements in each mode,
  automatic lights through 18:00 and 06:00, spawning keeping the
  selection, and no driver for an uncommissioned train. Each fails on
  `3dfdf09`.
- Every checkpoint scans both windows for text cut off (elided, or past
  the window edge) and fails on any; it found seven on `5b99075`. New
  checks for the bench time setter, including noon then 18:00 turning the
  lights on.
- The mode switches both ways during each failure; the time typed on the
  bench reaches the controller (2026-11-01; before, the time wheels' run,
  scroll and drag).
- The bench on its own opens the HW console for a Red Line train and the
  SW one for a Green Line train, titled for their line; its edits reach
  the train being edited and no other; both lines run on its one clock
  (2026-11-01).

2026-10-24: the vote's truth table; one faulty power channel outvoted with
no change to the run; two giving a breach (0 W, the e-brake, unverified),
the release refused during it and allowed after; the pill on both headers
and the drawer rows on screen, not cut off; the gains hand-over signing
nobody in after a sign-out or a pick of an uncommissioned train. The new
checks step the controller tick by tick. Each fails on the commit before.
`check.py` is a development self-check only: the integration does not
run or ship it. Later the same day: arrival opening only the platform
side, the 45 s dwell with a Track Signal waiting for it, the driver's
lock-outs, no power until the doors report closed, no boarding off a
station, the announcement sequence in both modes and from the yard, and
the Cab controls badge.

### Repository

- `Train-Ctrl_HW/.gitignore`: `__pycache__/`, `.venv/`, `venv/`; the committed
  `__pycache__/check.cpython-314.pyc` was untracked.
- Venv at `Train-Ctrl_HW/.venv` (PySide6 6.11.2, PyInstaller 6.22.2), per truth
  `conventions/toolchain.md`. Not committed.
- The console no longer needs `check.py` on the import path (2026-10-24).
- Root `.gitignore` ignores `__pycache__/` and `*.pyc`, and the two
  `ui/__pycache__` files are untracked; the root `requirements.txt` pins
  `PySide6==6.11.2` (#41). Both as on `development` (2026-11-11).
- `OPEN_ISSUES.md` and this file added; `REQUIREMENTS.md` and
  `HARNESS_INTEGRATION.md` (how the central harness drives the fleet)
  added 2026-10-16.
- Truth proposals in `truth/_inbox/Train-Ctrl_HW/`: one left, the 72 px
  hero size token (which also carries the service-brake colour token). The
  three authority proposals were settled by truth D013 and withdrawn with
  the separate brake-service one (2026-10-15).

---

## 2. Commit history

| Commit | Date | What |
|---|---|---|
| `4bdb3b7` | 10-06 | Truth compliance pass: traction cut, authority countdown removed, `TrainModelCommands` outputs, ft/s², style-guide token fixes, dial keyboard access, conventions, `--check` 10× fix. |
| `8283671` | 10-06 | Truth proposals: authority as blocks remaining (conflict ×3), service-brake token. |
| `98eccfd` | 10-06 | Failure modes (first version), remove train, brake/door/light reported state, SI interface + bench conversion, interior/exterior lights, 3-field beacon, dead slots removed, target-0 stop. |
| `278c158` | 10-06 | Rolling resistance everywhere, service band 0.1 m/s. **Reverted in `c06ba6c`.** |
| `caba05d` | 10-06 | Searchable train picker (console and bench). |
| `3fa0d16` | 10-06 | Module `.gitignore` covers the venv. |
| `c06ba6c` | 10-07 | Revert of `278c158` (by request). |
| `48c403d` | 10-07 | Traffic light resize beside the pickup notice. **Undone in `a69495c`.** |
| `7611dc9` | 10-07 | Review fixes: bench sends only edits, inputs validated first, door/light repeat presses, roster signal, (head sizing — later undone). `OPEN_ISSUES.md` added. |
| `a69495c` | 10-07 | Failure responses reworked (e-brake on engine/pickup, resistance only on brake failure); failure banners removed; Ivan's traffic-light sizing; pickup no longer hides the aspect; bench bar regrouped, Remove always red. |
| `2fa4b6d` | 10-07 | Bench service-brake input removed; Ivan's sizes restored (72 px readouts, dial figures, tiles, output rows). |
| `700d83d` | 10-07 | Truth proposal: `--size-hero` token. |
| `ee22c30` | 10-07 | Brakes locked out during a brake failure in both modes (**replaced** by the next row); service band 0.05 m/s; slow-down check added. |
| `55d66c3` | 10-08 | Authority countdown back in the toy plant as a stand-in for the Track Model: one block per 100 m, part-blocks carried. `check.py` gives the drives 200 blocks and checks 2.5 blocks of travel spends 2. Open issue 11 (block lengths unknown; overrun above 34.6 mph). |
| `962f823` | 10-15 | 480 kW; failures detected from returned signals, injected from the bench; brake failure = service brake only, e-brake applied; the bench clears failures; requirements gaps documented. |
| `3ffb11b` | 10-15 | Audit before push: 61 behaviour checks (no false detections in normal running at 1× and 10×, Manual and Automatic; each failure detected, latched, stopped, cleared from the bench; multi-train isolation). Engine failure at a steady cruise found undetectable on the toy plant (no resistance), documented with a check; how a failure clears once integrated logged as undecided (`OPEN_ISSUES.md` items 12–14). |
| `76e0926` | 10-15 | Signal pickup failure shows "--" for commanded speed and authority on the console (hero tiles and numbers drawer) instead of a 0 that reads like a real command; the controller still acts on 0. |
| `8ca396f` | 10-16 | Operator bar no longer shifts when the gains are set: the Gains badge sits in a slot as wide as "Gains missing", so its narrower "Gains set" label no longer hands 15 px to the toggles. Checked by comparing the bar's geometry before and after commissioning. |
| `37ec328` | 10-16 | Instance spawner: `TrainControllerFleet`, one controller per train ID, stepped together by `step_all`. Reverted on `Train-Ctrl_HW` (`515cc24`); kept in Ivan's split as `train_ctrl/fleet.py`. |
| `1bc21d1`, `d444312`, `b9e3f6a` | 10-16 | Ivan: `main.py` split into the `train_ctrl/` package; `harness_sim.py`, a stand-in central harness (55 mph, 20 blocks, 75 °F; trains no longer armed on spawn). |
| `4688cb4`, `d8b88ae` | 10-16 | Requirements review (`REQUIREMENTS.md`): commanded speed is the limit; e-brake for the driver only; dial on a fixed 70 km/h scale, gap press reads 0, drags past an end hold it, no dial keys; door logic and Automatic station stop in the controller; Automatic announcement command; 0.1 s step, 10× by tick rate, 05:00 clock; Pause holds the simulation; full input set per fleet tick; bench errors shown; bench cab column removed. Each rule has a check shown failing on the old code. |
| `5a62ca7` | 10-21 | Authority used as given: the 100 m countdown removed, bench Block change button. `REQUIREMENTS.md` rules M0–M20 from the 2026-10-21 review, each marked with whether the code has it; `OPEN_ISSUES.md` #11, #14, #17, #22 resolved, #23–#30 added. |
| `3dfdf09` | 10-21 | Bench simulation moved out of the controller (`bench_sim.py`); the bench steps the fleet like the harness; `apply_inputs` removed. Brake State split into two inputs. System time as a `step_all` input; the console shows it. A passenger pull is a turn on, so the driver's release overrides a held report. `harness_sim.py`, `HARNESS_INTEGRATION.md` and this file updated. |
| `5b99075` | 10-21 | Light tiles answer every press (fixes a lock after a bench light edit); door tiles back to Open/Close; automatic lights; automatic announcements in both modes and the bench `at_station` row; spawning keeps the selection; no driver before a train's gains. |
| `a6366c8` | 10-21 | No text cut off (scan in the self-check; seven fixed); "Sending automatically"; bench announcement wraps; `at_station` under `authority_blocks`; bench Set time. |
| `d8bd163` | 10-21 | Mode switching allowed during a failure; the bench's time on drag-and-scroll wheels. |
| `95e8fe6`, `7820732` | 10-21 | `REQUIREMENTS.md` checked against the code (R28) and the review's decisions recorded (R29); `OPEN_ISSUES.md` to match. |
| `0d0938a`, `33db86d` | 10-21 | M1: no 70 km/h cap; the Manual target follows a lowered commanded speed (R30), and the rule says so. |
| `56b6a5d`, `80c02a7` | 10-21 | M2, M3: the e-brake can be released in Manual at a stand under a failure (R31); open issue #34 (e-brake left off in Automatic under a failure). |
| `1aab718` | 10-21 | M4: brake failure on the next tick, service brake still commanded (R32). |
| `cb71ff6` | 10-21 | M6: Manual doors either side at a stand, platform side at a station (R33). |
| `ed63229` | 10-21 | M7: the Manual press repeats the last announcement on system time (R34). |
| `289bf28`, `da532ac` | 10-21 | M8: lights set from the time of day at spawn; trains spawn with nothing on (R35, R36). |
| `235fdc1` | 10-21 | M11: the bench clock runs from the first commissioning (R37). |
| `3714edc` | 10-21 | `OPEN_ISSUES.md` #28: the engine rule measured against the Train Model's grades. |
| `cfba866` | 10-22 | Ivan: `HARNESS_INTEGRATION.md` brought up to `3714edc`. |
| `fd584ed` | 10-24 | `REQUIREMENTS.md` restructured (M5 merged into M3, status and notes split, revision log moved here as §4) and, with `OPEN_ISSUES.md`, brought up to date. |
| `6d9e571` | 10-24 | The console starts without `check.py`: it is imported, and the snapshot contract checked, only under `--check`. |
| `c3fc32f`, `c29be48` | 10-24 | M21: the power command calculated three times a tick and voted two out of three; a vitality breach sends 0 W, latches the e-brake and shows a pill until a tick agrees. `power_verified` on the commands; the numbers drawer shows the vote. |
| `bf277b1` | 10-24 | The gains hand-over signs a driver in only on the train just commissioned, with the engineer still signed in (#16, M9). |
| `7a1f581` | 10-24 | flake8 clean, no behaviour change. |
| `619cdca` | 10-24 | M21 recorded in the documents; `OPEN_ISSUES.md` Notes. |
| `a462964` | 10-24 | M6, M7: station boarding with the controller's 45 s dwell, in both modes; "arriving soon" never at a station and at a departure with 3 blocks or fewer; the Cab controls panel and its door badge. |
| `40c1ee1` | 10-24 | M6, M7 recorded in the documents. |
| `94dfd42` | 10-24 | The Station dwell pill in both headers. |
| `d105cff`, `44f7d57`, `e9e8a89` | 10-24 | `REQUIREMENTS.md`: M13, the SW and HW variants are this one module; one GUI design for both; the CSV event log is not a requirement. |
| `2f2321f`, `f9f4976` | 10-24 | `OPEN_ISSUES.md` restructured and checked against `claude/quirky-fermi-sickg4` and truth; `REQUIREMENTS.md` §4 states the accepted engine-failure rule. |
| `83f7c7c` | 10-24 | `HARNESS_INTEGRATION.md` brought up to date; open issues #42–#44. |
| `6def698` | 10-24 | Reports judged against the command they answer: `echo_ticks` (2 under the harness, 1 on the bench) for the brake-failure rule and the passenger-pull test (#42). |
| (next) | 10-24 | The controller resolves a brake failure itself when the service brake answers again, and the bench clears only its own simulation's (#44); #25 deferred to the Train Model. |
| (integration) | 10-28 | On Kevin's word, on `claude/quirky-fermi-sickg4`: a signal pickup failure is a null `commanded_speed` or `authority_blocks` (`read_inputs` stages `signal_lost`); the rule "both fall to 0 from ≥ 2 blocks" is gone, so a valid 0/0 never trips it (Braden's request 9). The bench sends null on an injected pickup failure. #24 and #25 closed: the Train Model sends no speed limit, and holds a passenger pull until `emergency_brake` goes off. |
| (integration) | 10-28 | On Kevin's word ("SUPER_GREEN accepted by train model and train control"): the fourth aspect is `SUPER_GREEN`, as truth spells it, in `ASPECTS`, `ASPECT_TEXT` and the test inputs; the driver's signal panel still shows it as SUPER GREEN. The harness no longer converts it (#27). |
| `f05053b` | 10-30 | The module brought up to `claude/quirky-fermi-sickg4` `51eca3b`: the two rows above, `train_ctrl/module_process.py` and `tests/test_harness_driven.py`. |
| `5fd4874` | 10-30 | SW and HW consoles under the harness (M13, Kevin's F2): titled "SW Train Controller — Green Line" and "HW Train Controller — Red Line", each listing and picking only its line's trains (R38). |
| `2764230` | 10-30 | The dial sets the target in 0.1 mph steps; the target, your speed and the commanded speed read to one decimal place (M14, R39). |
| `58fad8f` | 10-31 | A signal pickup failure resolves when the Track Signal arrives non-null again (B1, F37, R40). Negative gains are refused with the reason, not saved as 0 (B2, F23, R41). The driver may release the e-brake at a stand during a failure in Automatic too (#34, R42). |
| `fdf5844` | 10-31 | The steady-fall engine rule Kevin accepted (R91) ported from `460579b`, with `tests/test_engine_detection.py` (B3, #28, R43). The driver's try resolves an engine failure; the bench no longer clears one in the controller (#23, R44). `--engineer-gains` refuses negative gains (R45). |
| `87cdc89` | 11-01 | A differential test at a stand resolves an engine failure, in place of the driver's try (#23, R46). |
| `d7836b5` | 11-01 | Brake failure: presses under the emergency brake, the unanswered press dropped, and the emergency brake engaged again on a rollback or runaway (R47). |
| `8cb89dc` | 11-01 | The emergency brake note reads "Emergency brake engaged.", or "Emergency brake engaged: rollback detected." (or runaway) when the controller engaged it again; "Release it from the same control." removed. |
| `b4d9dc4` | 11-01 | Readouts with a decimal ("Your speed", "Commanded speed", the dial's target) draw the point at its own width, from the UI face, so "20.0" is spaced like "72" (`components/DecimalText.qml`). |
| `3551163` | 11-01 | Held at a stand after the engine test found the engine dead, the test runs again every 10 s, so a repair is found without the driver (R48). |
| `b2f9762` | 11-01 | Start check: from a stand, 2 s of power with no rise runs the engine test, so an engine that fails while the train stands is found (R49). |
| `4ceba5f` | 11-01 | The bench spawns the console for the line: `main.py --test` opens the bench alone, Red Line trains open the HW console and Green Line trains the SW one, each on its own backend, on one bench clock; the time is typed; `--both` removed (#45, R50). |
| `284263f` | 11-01 | Closing `main.py --test` printed "Cannot read property 'snapshot' of null" from every window: the backends were freed before the windows reading them. The windows and the engine now go first. |
| `f6cd8c4` | 11-01 | The bench settling just above its target noted under #43 (no rolling resistance in the toy plant). |
| `872457f` | 11-01 | A target of 0 holds the train on the service brake at a stand with no power and the integrator cleared; it chattered every tick (R51). The start check tests at once on a rollback. |
| `696d4df` | 11-01 | The *Stop the train* badge says why the service brake is on: BRAKING while slowing, HOLDING stopped at a target of 0, DRIVER BRAKE for the driver's press (was BRAKING for all three). |
| (next) | 11-01 | Trains spawned on the Green Line are named G-# (was T-#); Red Line trains stay R-#. |
| `2b07d25` | 11-01 | `components/TimeWheels.qml` deleted; nothing used it after R50. |
| `28a0ca9` | 11-03 | Engine failure detection with no free roll: a two-tick engine test at every start, every 5 s under way and on the steady fall's request; rollback under power latches an engine failure; traction cap 35,459 N (R52). |
| (next) | 11-11 | Manual keeps the driver's setpoint through a dip in the commanded speed: the target is capped each tick and comes back with it (R53). |
| (next) | 11-11 | Under way the engine test runs none, full, none and passes only if the full tick beats both, so a grade step inside it cannot pass a dead engine (R54).
| (next) | 11-11 | `--check` gives the offscreen plugin the Windows font directory (`QT_QPA_FONTDIR`, unless set): with none, text was measured with no font and the scan reported 41 cut-off texts and a QML warning; now 0 and 0. `tests/test_harness_driven.py` skips only `ModuleProcessTest` when `utils.module_link` is missing (it is only on the harness branch); before, the import error stopped all 16 tests in the file, now 12 run. `ui/__pycache__` untracked; PySide6 pinned (#41). |
| (next) | 11-14 | A new train has no mode selected; Automatic applies the default gains, Manual opens the engineer's pop-up; `main.py --auto-gain` (R55).
| (next) | 12-09 | One HW train at a time, on either line; every other train SW (R56). The bench no longer raises on a second spawn onto a console, which left that train off its list. `--check` holds the control timer through the dwell checks, which missed by a tick. |

---

## 3. Superseded along the way

Kept here so a reviewer reading old commits is not misled.

- **Rolling resistance in normal running and a 0.1 m/s band** (`278c158`) —
  reverted; resistance now applies under a brake failure only.
- **Failure banners** on the Speed, Stop and Signal panels (`98eccfd`) —
  removed in `a69495c`.
- **Traffic-light resize** (`48c403d`, refined in `7611dc9`) — removed in
  `a69495c`; Ivan's sizing is back.
- **Signal pickup failure showing the aspect as UNKNOWN** (`98eccfd`) — removed
  in `a69495c`; pickup affects speed and authority only.
- **A brake failure disabling both brakes** (`a69495c`, `ee22c30`) — replaced
  on 10-15: only the service brake fails and the emergency brake stops the
  train.
- **Failure Status as a controller input** — removed on 10-15 (truth withdrew
  it); failures are now detected.
- **Failures stopping the train on the service brake** (`98eccfd`) — replaced
  in `a69495c` by the emergency brake for engine and pickup failures.
- **Authority countdown removed** (`4bdb3b7`) — a countdown was back from
  2026-10-08 to 2026-10-21, in the toy plant only and at 100 m per block;
  removed again in `5a62ca7` (authority is used as given, M16).
- **The toy plant inside `ControllerCore`** (`_plant()`, `step(plant=True)`,
  `State.injected`, `State.accel_mps2`) — moved to `bench_sim.py` on
  2026-10-21 (M0).
- **Brake State as one `brake_state` bool[2] input** — split into
  `emergency_brake_state` and `service_brake_state` on 2026-10-21 (M18).
- **Door tiles saying "Left: stop first"** while moving (`4688cb4`) — back
  to "Open left" / "Close left" on 2026-10-21.
- **Automatic announcing the station name on a new beacon** (R6) —
  replaced on 2026-10-21 by the arriving / arrived / departing
  announcements in both modes.
- **A new train selected on spawn**, with the driver kept signed in —
  replaced on 2026-10-21: spawning keeps the selection, and an
  uncommissioned train has no driver.
- **Style-guide sizes** (36 px readouts, 36 px dial figures, 44 px tiles,
  13 px bench outputs, from `4bdb3b7`) — reverted to Ivan's sizes in
  `2fa4b6d`.

---

## 4. Revisions R2–R53

Moved here from `REQUIREMENTS.md` §5 on 2026-10-24, which refers to
them by number.

### 2026-10-16

All done on `Train_Ctrl_integration` from `d444312`. Each rule change has
a `check.py` check, shown failing with the old rule and passing with the
new one.

| R | Change | Where |
|---|---|---|
| R2 | E-brake: the driver engages and releases; greyed, with the reason, for anyone else; a passenger pull still latches it | `backend.py` `can_ebrake`, `StopPanel.qml` |
| R3 | Commanded speed is the only cap (M1); the speed limit input, bench row and drawer row removed. With it, the bench's cab column (M15) | `control.py`, `inputs.py`, `state.py`, `TestInputsPanel.qml` |
| R4 | Dial: fixed 70 km/h scale (`dial_max_mph`); a press in the bottom gap reads 0, a drag past either end holds it; keyboard arrows and focus ring removed; whole mph | `SpeedDial.qml`, `SpeedPanel.qml`, `constants.py` `MAX_SPEED_MPS` |
| R5 | Door logic in the controller (M6); door tiles say "stop first" while moving | `control.py` `_station_stop`, `command_door`; `CabinPanel.qml` |
| R6 | Automatic announcement command on a new station beacon; labels say a command is sent | `control.py` `apply_staged`; `backend.py`; `AnnouncementPanel.qml` |
| R7 | `TICK_S` 0.1 s; 10× = 10 ms ticks; clock from 05:00:00 on simulated time. Curves unchanged from the 0.05 s step (0 → 43 mph in 42.4 s; 35 → 30 mph settles at 30.08) | `constants.py`, `control.py`, `backend.py`, `harness_sim.py` |
| R8 | Bench Pause holds every train and the clock; Paused pill in both headers | `backend.py` `set_paused`; `ConsoleHeader.qml`; `TestInputsPanel.qml` |
| R9 | `step_all` refuses a tick missing any `EVERY_TICK` signal, and any `dt` other than `TICK_S` (0.1 s); `harness_sim.py` sends the full set | `inputs.py`, `fleet.py`, `harness_sim.py` |
| R10 | A refused bench set shows a "Not sent" callout instead of raising from the slot | `backend.py` `apply_bench_inputs`; `TestInputsPanel.qml` |
| R11 | `OPEN_ISSUES.md`: stale mass and SW references removed; items 16–22 added | `OPEN_ISSUES.md` |
| R12 | Settle (30.08 mph) and detection delay (0.6 s = 0.5 s rule + one tick) agree across CHANGELOG, OPEN_ISSUES and code | `CHANGELOG.md`, `OPEN_ISSUES.md`, `constants.py` |

### 2026-10-21

From `c98393e`.

| R | Change | Where |
|---|---|---|
| R13 | Authority used as given (M16): the toy plant's 100 m countdown, `BLOCK_LENGTH_M` and `block_progress_m` removed; the bench's **Block change** button sends the next count, one fewer, never below 0. The `check.py` check fails on the old plant (3 blocks became 1 over 250 m) and passes now | `control.py` `_plant`, `constants.py`, `state.py`, `backend.py` `bench_block_change`, `TestInputsPanel.qml`, `check.py` |
| R14 | Rules M0–M20 and §3–§4 rewritten from the 2026-10-21 decisions; `OPEN_ISSUES.md` updated to match | `REQUIREMENTS.md`, `OPEN_ISSUES.md` |
| R15 | Bench simulation out of the controller (M0): the toy plant, injected failures and command edges moved to `bench_sim.py` (`SimTrain`); the bench steps the fleet through `step_all` like the harness; the console's `apply_inputs` slot removed; bench edits go to the simulation, and edits to a harness's trains are refused. Speed curves unchanged before and after (0 → 43 mph reaches 42.9 mph at 42.3 s) | `bench_sim.py`, `control.py`, `state.py`, `constants.py`, `backend.py`, `check.py` |
| R16 | Brake State split into `emergency_brake_state` and `service_brake_state` (M18); bench row renamed to match. A pull is a turn on of the emergency state while not commanded, so the driver's release overrides a held report (M2): without it, the bench driving through `step_all` re-latched the brake on its own echo | `inputs.py`, `control.py` `apply_staged`, `TestInputsPanel.qml`, `harness_sim.py` |
| R17 | System time as a `step_all` input (`time_s`, M11), validated; the console's clock shows what the selected train received, under the bench or a harness | `fleet.py`, `state.py`, `backend.py`, `harness_sim.py` |

From `3dfdf09`. Each item was shown failing on `3dfdf09` first.

| R | Change | Where |
|---|---|---|
| R18 | A light or door tile press is answered by the bench's train even when the command is unchanged. A light state published on the bench (in Automatic, say) no longer locks the tiles once the driver is in Manual: a regression from R15, which had dropped the old plant's equivalent | `bench_sim.py` `answer_next`, `backend.py` |
| R19 | Door tiles read "Open left" / "Close left" (and right) again, greyed when unavailable; the "stop first" text is gone (M6) | `CabinPanel.qml` |
| R20 | Automatic lights, both modes (M8) | `control.py` `_auto_lights`, `constants.py` |
| R21 | Automatic announcements, both modes: arriving soon at 3 blocks, arrived, departing (M7). A station is armed by a beacon turning up or naming a new station, not only by a new name; Automatic opens its doors on arrival. The old Automatic announcement of the station name on a new beacon is gone. Bench `at_station` row: the beacon is heard every tick at a station, once after a beacon row is sent (M15) | `control.py` `apply_staged`, `_station_stop`; `bench_sim.py`; `backend.py`; `TestInputsPanel.qml` |
| R22 | Spawning keeps the selection; an uncommissioned train has no driver: picking it signs the driver out, Driver is refused, the sign-in view says it is waiting for its gains; the train picker works signed out (M9) | `backend.py`, `SignInView.qml`, `OperatorBar.qml` |

From `5b99075`.

| R | Change | Where |
|---|---|---|
| R23 | No text is cut off. The self-check now scans both windows at each checkpoint for text Qt elides and text drawn past the window edge, and found seven: the bench status line (95 px short), "Send station announcement" (28 px), "Sent automatically on approach" (66 px), "Stop the train" beside "BRAKE FAILURE" (2 px), and the bench's announcement row running off the screen. Fixed: the status line wraps to two lines; the announcement button wraps to two lines in a fixed two-line height; the Automatic label reads "Sending automatically"; the Stop panel's badge reads "Brake fault", as the header pill does; the bench's announcement value wraps in its column | `check.py` `scan`, `BenchBar.qml`, `AnnouncementPanel.qml`, `backend.py`, `StopPanel.qml`, `SignalEditRow.qml` `wrapValue`, `TestOutputsPanel.qml` |
| R24 | Bench `at_station` row moved to the Train Model column, under `authority_blocks` (M15) | `TestInputsPanel.qml` |
| R25 | Bench time setter beside the bench clock: HH:MM or HH:MM:SS, on the current simulated day; a time that is not one is refused with a "Not sent" note. Noon then 18:00 turns the lights on (M8, M15) | `TestWindow.qml`, `ConsoleHeader.qml` `clockTools`, `backend.py` `set_bench_time` |

From `a6366c8`.

| R | Change | Where |
|---|---|---|
| R26 | Mode switching allowed while a failure is latched (M3), both ways; the target stays refused and the emergency brake on. Shown refused on `a6366c8` | `backend.py` `set_manual`, `check.py` |
| R27 | The bench's time is set on three wheels, hours 0–23, minutes and seconds 0–59, each wrapping; drag or scroll one number per notch; Set time applies them. Replaces the HH:MM text field | `components/TimeWheels.qml`, `TestWindow.qml`, `check.py` |

From `d8bd163`. `REQUIREMENTS.md` only; no code changed.

| R | Change | Where |
|---|---|---|
| R28 | Statuses checked line by line against the code. Recorded: M1's Manual setpoint is capped only when set; M7's "arriving soon" also fires on a rise to 3; M8's first tick also takes underground in; M11 is Partial (the bench clock runs only once the selected train is commissioned, #31; presses while paused act on resume); M15's first spawn is selected; M17's speed law also brakes at a target of 0; FUNC-037.2 met by M3, not M4; the console's "--" follows a detected pickup failure | `REQUIREMENTS.md` |
| R29 | Decisions from that review: M2/M3, the driver may release the emergency brake in Manual at a stand with a failure still latched; M7, a rise to 3 announces too, and in Manual the driver may repeat any announcement once its state is met, until the next one is sent; M14, the dial keeps its 70 km/h scale as display only (#29); M8, a train spawned at the yard between 18:00 and 06:00 has its lights set to on; M11, the bench clock runs from the first commissioning on, whichever train is selected, and Pause is as built; M17, the service brake at authority 0 is a fail safe (now Met) | `REQUIREMENTS.md` |

From `0f2e2d2`, one rule at a time.

| R | Change | Where |
|---|---|---|
| R30 | M1: the 70 km/h cap removed (`speed_cap_mps` gone); the commanded speed is the only cap, and in Manual it lowers the driver's target when it drops. Commanded 60 mph now settles at 60.1 mph (was held at 43.6). Below 70 km/h the curves are unchanged (43 mph: 33.55 at 30 s, 43.1 at 60 s, before and after). The `check.py` check fails three ways on the old code | `control.py`, `constants.py`, `check.py` |
| R31 | M2, M3: a failure latches the emergency brake once, on detection; at a stand the driver may release it in Manual with the failure still latched, and it is not engaged again; in Automatic the release is still refused ("Release it in Manual: …"). The dial hint no longer says brake release waits for the failure to clear. The `check.py` check fails on the old code for each failure ("could not release … in Manual", "engaged the emergency brake again") | `control.py` `respond_to_failures`, `release_emergency`; `backend.py`; `check.py` |
| R32 | M4: a brake failure is concluded when last tick commanded the service brake (with the e-brake off) and this tick's service brake state still reads off: 0.2 s after the press on the bench (was 0.6 s, `BRAKE_DETECT_S` removed). The service brake stays commanded when asked for, failure or not, and the Stop panel's service button stays live. The `check.py` checks fail three ways on the old code | `control.py` `detect_failures`, `respond_to_failures`, `enforce_safety`; `constants.py`; `backend.py` `toggle_service_brake`; `StopPanel.qml`; `check.py` |
| R33 | M6: in Manual either side opens at a stand, only the platform side at a station (arrived, until it departs); the door tiles grey from the same rule (`may_open_left` / `may_open_right` replace `platform_*` and `at_stand` in the snapshot). The `check.py` check fails on the old code ("Open left" at a stand, platform on the right) | `control.py` `may_open`, `command_door`; `backend.py`; `CabinPanel.qml`; `check.py` |
| R34 | M7: in Manual the press repeats the last automatic announcement, held 5 s on system time like the automatic ones (was: the beacon's station name on a 5 s wall-clock timer in the console). Greyed while one plays and before any was sent; labels "Repeat last announcement", "Nothing to repeat yet". The console's `announcing` set and timer removed. On the old code the press sent "DORMONT" where the check expects the repeat | `control.py` `last_announcement`, `can_repeat`, `repeat_announcement`; `backend.py`; `AnnouncementPanel.qml`; `check.py` |
| R35 | M8: a train's first tick (its spawn at the yard) sets its lights on between 18:00 and 06:00 and off by day (before: whatever it started with, on). The `check.py` check fails at 19:00, 05:00 and 12:00 on the old code | `control.py` `_auto_lights`; `check.py` |
| R36 | M8: a train spawns with nothing on: the lights' defaults are now off, as everything else already was. The `check.py` check fails on the old defaults | `state.py`; `check.py` |
| R37 | M11: the bench clock starts at the first commissioning and then always runs, whichever train is selected (was: only while the selected train was commissioned). The `check.py` check fails on the old code with an uncommissioned train selected | `backend.py` `_step_all`; `check.py` |
| R38 | M13: `run(variant=…)`, "HW" by default (the HW host calls it without one), "SW" from `module_process.py`. Under a harness the console's title and header name the variant and its line, its roster and selection hold only that line's trains, the line chips give way to a caption, and the empty state points at the CTC Office (was: both titled "HW Train Controller", every line listed). Standalone unchanged. The `check.py` check fails on the old code (no variant) | `constants.py` `VARIANT_LINES`; `app.py`; `backend.py` `same_line`, `_on_line`; `module_process.py`; `ConsoleWindow.qml`; `TrainPicker.qml`; `OperatorBar.qml`; `check.py` |
| R39 | M14: a dial press or drag asks for the nearest 0.1 mph (was: whole mph, the signal typed `int`); the dial's centre, "Your speed" and "Commanded speed" read one decimal place; the dial figure is sized for "43.5" so it fits the ring at any reading. The `check.py` press at 22.4 mph set 22.00 on the old code | `SpeedDial.qml`; `ConsoleView.qml`; `check.py` |
| R40 | M3, §4: a signal pickup failure resolves on the first tick commanded speed and authority both arrive non-null; the e-brake stays on until the driver releases it. The bench no longer clears it in the controller directly. Kevin's F37. The `check.py` check and `test_pickup_failure_resolves_when_the_signal_returns` fail on the old code | `control.py` `detect_failures`; `backend.py` `_apply_bench`; `check.py`; `tests/test_harness_driven.py` |
| R41 | M9: Set gains refuses a negative Kp or Ki with "Kp and Ki cannot be negative." in the dialog, and nothing is set (was: clamped to 0 and commissioned, for good). Kevin's F23. The `check.py` check fails on the old code | `backend.py` `commission_gains`; `check.py` |
| R42 | M2, M3: at a stand the driver may release the e-brake during a failure in Automatic as well as Manual; it stays off in Automatic (#34). The refusal "Release it in Manual" is gone. The `check.py` check fails on the old code for all three failures | `control.py` `release_emergency`; `backend.py` `toggle_emergency_brake`; `check.py` |
| R43 | §4, M19: engine failure is a steady fall (Kevin, R91), ported from `460579b`: 6 s window of half-second means, power on and no brake commanded or reported on every tick, a fall of more than 0.05 m/s within 10 % of a straight line, not within 0.05 m/s of the target (was: power that should pull ≥ 0.1 m/s² by `F = P/v` and speed not up 0.05 m/s in 2 s). The bench simulation applies rolling resistance under an engine failure, so a dead engine falls. Against the Train Model no healthy train with up to about 125 passengers is flagged on Green's grades; a dead engine is found 5.2–5.9 s after it fails (`REQUIREMENTS.md` §4). On the old code the `check.py` cruise check fails (the dead engine at cruise is never found), and so do 18 of `tests/test_engine_detection.py`'s detection cases | `control.py` `_detect_engine`; `constants.py`; `bench_sim.py`; `check.py`; `tests/test_engine_detection.py` |
| R44 | M3, §4: an engine failure resolves when the driver tries the train. With only an engine failure latched, the release of the e-brake at a stand opens a try; the speed rising more than 0.05 m/s under power resolves it; 3 s of power without that, a rollback of 0.1 m/s, or the e-brake engaged again ends the try. Outside a try, an engine failure with the e-brake released holds the train on the service brake. The bench no longer clears an engine failure in the controller (`clear_failure` removed). The `check.py` check and `EngineTryTest` fail on the old code | `control.py` `_try_engine`, `respond_to_failures`, `release_emergency`, `engage_emergency`, `set_target_mps`; `backend.py`; `check.py`; `tests/test_engine_detection.py` |
| R45 | M9: `module_process.py --engineer-gains` (tests only) refuses a negative Kp or Ki with an error, instead of setting 0 | `module_process.py` |
| R46 | M3, §4: an engine failure resolves by a differential test at a stand, in place of R44's try. The driver's release of the e-brake with only an engine failure latched starts it; with both brakes reported off it commands full power, then 0 W, no brake, reads 5 speeds in each half after the report delay, and resolves the failure when the acceleration with power exceeds that without by 0.2 m/s² or more. Abandoned without a verdict on a brake reported on, the e-brake engaged, or authority, doors, another failure or a vitality breach stopping the power. Against the Train Model, 30 of 30 cases right, grades −5 % to +5 %, crew to full load (`REQUIREMENTS.md` §4). On R44's code, 3 of `EngineTestTest`'s cases fail (a dead engine on −5 % resolved, a repaired one under a full load on +5 % not, no abandon) and so does the `check.py` re-test | `control.py` `_test_engine`, `_may_test_engine`, `respond_to_failures`, `release_emergency`, `engage_emergency`, `set_target_mps`; `constants.py`; `check.py`; `tests/test_engine_detection.py` |
| R47 | M3, M4: the driver's service brake press counts under the emergency brake too (the Train Model reports the service brake on its own, `57e8847`); a press the report does not answer is dropped, and the first answered press resolves a brake failure. With a brake failure latched and the emergency brake released, the train moving 0.1 m/s or more either way engages the emergency brake again, and the console says "rollback detected" or "runaway detected". Against the Train Model the train moves at most 5 cm (0.19 m/s on ±5 %) before it engages; before, −3.5 m/s after 20 s on +2 % and +9.4 m/s on −5 %. On the old code `BrakeFailureTest` fails four ways and so do two `check.py` checks | `control.py` `detect_failures`, `respond_to_failures`, `release_emergency`, `stop_reason`; `backend.py` `_tick`, `toggle_service_brake`; `check.py`; `tests/test_harness_driven.py` |
| R48 | M3, §4: held at a stand on the service brake after the engine test found the engine dead, the test starts again every 10 s (`ENGINE_RETEST_S`), so a repair is found without the driver engaging and releasing the e-brake. Each retest lets the train roll for about 2 s. On R46's code `test_a_repair_while_held_is_found_by_the_retest` fails | `control.py` `_test_engine`, `_start_engine_test`; `constants.py`; `tests/test_engine_detection.py` |
| R49 | §4: start check. From a stand (under 0.1 m/s), power with no brake for 2 s (`ENGINE_START_S`) and the speed not up 0.05 m/s runs the differential test; dead latches the engine failure. Once passed, not again until the train moves off forwards or the power stops. An e-brake release starts a test only with an engine failure latched. Against the Train Model: a dead engine at a stand on the flat found 3.9 s after power is asked for (before: never), on +2 % / +5 % found while standing; no healthy start flagged. On R48's code `test_a_dead_engine_at_a_stand_is_found_on_starting` fails | `control.py` `_check_start`, `_test_engine`, `_may_test_engine`, `respond_to_failures`, `release_emergency`; `constants.py`; `tests/test_engine_detection.py` |
| R50 | M13, M15: the test bench stands in for the central harness (#45). `main.py --test` opens it alone (`run_bench`); it holds an HW backend for the Red Line and an SW backend for the Green, each owning its fleet; spawning a train opens or shows its line's console, titled and filtered as under the harness. The bench (`BenchBackend`) edits any train while each console keeps its own selection, and steps both on one clock. The time is typed (HH:MM or HH:MM:SS); `TimeWheels.qml` and `main.py --both` removed. The self-check still runs one console and the bench on one backend, and checks the new bench headless | `train_ctrl/bench.py`; `app.py` `run_bench`; `backend.py` `step_fleet`, `viewing`, `parse_time_of_day`; `main.py`; `TestWindow.qml`; `check.py` |
| R51 | M17, §4: at a target of 0 the service brake holds the train at a stand too, with no power and the integrator cleared (was: brake only while moving, so the integrator from the run crept the train and the brake came on and off every tick: 300 switches in 30 s on the bench at 12.5 kW, 150 on the Train Model at 10.5 kW; now 0). Not at a stand under a brake failure. The start check now also tests at once when the train rolls back under power. Against the Train Model the engine test is still 30 of 30 right and the brake rules unchanged. On R50's code `StopHoldTest` fails | `control.py` `step`, `_check_start`; `constants.py`; `tests/test_engine_detection.py` |
| R52 | M3, §4: engine failure detection with no free roll. The engine test is one tick of full power and one of none with the brake off (it comes off as the power goes on); the speed's change with power less its change without is the engine's pull, and 0.2 m/s² passes (a working engine gives at least 0.61). It runs at every departure from a stand, and on a stall back to a stand under power after reaching 1 m/s (`ENGINE_UNDER_WAY_MPS`); on the driver's release of a latched engine failure, then every 10 s while held; every 5 s under way when the speed law asks for power with no brake, the train under its target and not slowing (`ENGINE_PULSE_S`), for down-grades the steady fall cannot see; and when the steady fall sees a straight 6 s fall under power. The fall only asks; with the test barred, it latches alone. A dead verdict under way is tested once more before it latches. Rolling back 0.1 m/s or more with no brake asked for engages the emergency brake, and under power latches an engine failure. Any other failure found during a test abandons it. The traction cap is the Train Model's, 35,459 N (was 25,717 N); at 25.7 kN the rollback rule would blame working engines on full trains on the Green Line's 4.5 % and 5 % climbs. `ENGINE_TEST_SAMPLES`, `ENGINE_START_S` and `ENGINE_RISE_MPS` removed. Against the resolved-branch Train Model on the CTC planner's Green and Red routes: 3,270 failure cases all found, 1,248 healthy runs with no false alarm | `control.py`; `constants.py`; `check.py`; `tests/test_engine_detection.py`; `REQUIREMENTS.md` M3, §4; `HARNESS_INTEGRATION.md` |
| R53 | M1: in Manual the driver's setpoint (`setpoint_mps`) is kept, and the target is the lower of it and the commanded speed each tick (was: the target lowered to the commanded speed and kept there, R30). Under the harness the SW wayside's starter sends a switch block's speed halved for a tick as a train approaches (Green 28: 4 m/s with the train on 27, 8 m/s once on 28, from the starter's yellow signal); with commanded 8, 8, 4, 8 m/s the target went 8, 8, 4, 4 and the train ran at half speed, and now goes 8, 8, 4, 8. A target of 0 at the end of a tick in Manual clears the setpoint, so every stop behaves as before. Entering Manual starts the setpoint from Automatic's target. On R52's code `ManualDipTest.test_the_target_comes_back_after_a_dip` fails | `control.py` `step`, `set_target_mps`; `state.py`; `tests/test_harness_driven.py`; `REQUIREMENTS.md` M1 |
| R54 | §4: under way the engine test runs 0 W, full power, 0 W and passes only if the full tick's speed change beats both 0 W ticks' by 0.2 m/s² (was one full tick and one 0 W tick). A grade step between two ticks reads g·Δgrade, 0.49 m/s² at Green 7–9's 5 %, so a dead engine running from −5 % onto flat, or flat onto +5 %, passed at 2 of 6 tick positions and was found 5.8–7.0 s later; now 0.3–0.8 s after the test starts at every position. A step falls in one gap at most (blocks of 35 m and up against a run under 6 m). At a stand the test and a latched failure's resolution are unchanged. Uses only the power command and the reported speed. A dead engine with no step is found 0.2 s later than before. On `b1cffb1` `test_a_grade_change_inside_a_pulse_does_not_pass_a_dead_engine` fails at 4 positions | `control.py` `_test_engine`, `_start_engine_test`; `tests/test_engine_detection.py` |
| R55 | M9: a new train has no mode selected (was: Automatic shown before anyone chose). The mode toggle is live on an uncommissioned train, signed in or not. Automatic sets Kp 400,000 and Ki 8,000, as the pop-up offers them, and signs the driver in at once; Manual, or signing in as Engineer, signs the engineer in to set them, and the hand-over leaves the train in Manual. `main.py --auto-gain` (console and `--test` bench) starts every spawned train commissioned in Automatic; the harness side is documented in `HARNESS_INTEGRATION.md`, not built. Departs from truth D024 by Jonathan's decision. On `35ce5d8` the six new `check.py` checks fail ("a new train came up with a mode picked", "Automatic did not commission a new train with the default gains", …) | `backend.py` `set_manual`, `select_operator`, `add_train`, `_arm`, snapshot `mode_index` / `mode_live`; `bench.py`; `app.py`; `main.py`; `OperatorBar.qml`; `SignInView.qml`; `check.py` |
| R56 | M13: one train at a time is driven by the HW Train Controller, on either line, and every other by the SW one (was: Green Line SW, Red Line HW). The harness roster assigns the variant at release (`common/harness/roster.py`, `TrainEntry.controller`) and routes each train's inputs and commands by it (`edges.py` `CONTROLLER_FOR_VARIANT`, was `CONTROLLER_FOR_LINE`); retiring the HW train frees it for the next release. Each console lists every train it drives, from both lines, titled for its variant alone ("HW Train Controller"); its empty state reads the harness from the fleet, not a line. The bench spawns by the same rule. `VARIANT_LINES`, `same_line`, `_on_line`, the header's line and the picker's "trains only" caption removed; the picker's line chips match the harness's "Green" as well as the bench's "GREEN LINE". The bench's console windows are looked up by name: the handle `create()` returned went stale once its component was collected, and the next spawn onto that console raised, so the bench never listed the train. On the previous code five of the new `check.py` checks fail, and the new roster tests fail to import (`HW`, `SW`) | `common/harness/roster.py`, `edges.py`, `tests/test_harness_edges.py`; `train_ctrl/app.py`, `backend.py`, `bench.py`, `constants.py`; `ConsoleWindow.qml`, `ConsoleHeader.qml`, `TrainPicker.qml`, `OperatorBar.qml`; `check.py`; `REQUIREMENTS.md` M13 |
