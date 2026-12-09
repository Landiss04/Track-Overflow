# Train-Ctrl_HW — requirements

What the HW Train Controller must do, where each rule comes from, and how
far the module meets it. Reviewed by Jonathan 2026-10-16 against the SRS
(`documents/srs-filled.md` v1.0), the course rubric (4.0–4.10), the course
deck (`Final Project vF.pdf`), truth (`origin/truth` f7c52c1) and the code
at `d444312` (branch `Train_Ctrl_integration`). Rules updated 2026-10-21
from the review that separates the controller from the test bench, checked
against `development` `de7a98f` (`TrainModel/`, `TrackModel/`,
`utils/system_clock.py`); code status is as of the commit that carries
this file. Restructured 2026-10-24: M5 merged into M3, status and notes
in separate columns, and the revision log moved to `CHANGELOG.md` §4.

Status: **Met** · **Partial** · **Missing** · **Planned** (decided, not
yet in the code) · **Deferred** (later, by decision) · **Not ours**
(another module's).

## 1. Module rules (decided by the team)

Rules specific to this module. Truth records none of them yet; the
module documentation is to be updated later (see §6).

| # | Rule | Status | Notes |
|---|---|---|---|
| M0 | **The controller knows only what it receives and what it sends.** Either the test bench drives it or the central harness does, never both at once, and the controller cannot tell which. The bench feeds it through the same input path as the harness; the bench's own simulation (the toy plant, Murphy's injected failures, the bench clock) is not part of the controller. | Met | The bench's simulation is `bench_sim.py`, and the bench steps the fleet through `step_all` (2026-10-21). Clearing an injected failure on the bench clears it in the simulation only; the controller resolves every failure itself (brake 2026-10-24, signal pickup and engine 2026-10-31) |
| M1 | **The target is capped by the commanded speed only, in both modes.** Automatic: the target is the commanded speed. Manual: the target is the driver's dial setpoint, capped at the commanded speed each tick: the setpoint is kept, so when the commanded speed drops the target drops with it, and when it rises again the target comes back up to the setpoint, no higher. A one-tick dip (a wayside halving a switch block's speed as a train approaches) no longer holds the train at the dip. A stop clears the setpoint (authority 0, a commanded speed of 0, a station stop or a failure), and the driver sets a speed again. There is no separate speed limit and no 70 km/h cap, because the controller does not know the true limit; keeping the train under it is the wayside's, through the commanded speed. The speed limit the Train Model passes through is not used (#24). | Met | R30; the setpoint kept through a dip 2026-11-11 (R53) |
| M2 | **Emergency brake.** The driver engages it from the cab; a passenger can also engage it through the Train Model. It latches. **Only the driver releases it**, only at a stand (< 0.1 m/s), in either mode, with or without a failure still latched (M3). The driver's release overrides whatever the Train Model reports for the passenger brake. The engineer has no e-brake control. | Met | In the controller (R31): only a turn on of the reported state is a pull, and not one within `echo_ticks` of the controller's own command. No passenger-brake-release signal is sent, by decision: clearing the Train Model's passenger latch is deferred to the Train Model's own detection (#25) |
| M3 | **Failures are detected, and so is their resolution.** The driver can still switch between Manual and Automatic while a failure is latched, to try the train and see whether it has been resolved. A detected failure latches the emergency brake and keeps the target at 0, in either mode; once the train stands, the driver may release the emergency brake in either mode (M2), and the failure, still latched, does not engage it again; switching to Automatic does not engage it again either. One exception: with a brake failure latched and the emergency brake released, the train moving 0.1 m/s or more either way engages it again, and the console says why ("rollback detected" or "runaway detected"): the failed service brake cannot stop it. Likewise, failure or not, a train rolling back 0.1 m/s or more with no brake asked for engages it ("rollback detected"): one that cannot climb the grade even pulling. Not during an engine test's own ticks (§4). Nothing reports failures to the controller, and nothing tells it one has cleared: it infers both from the signals it gets back (§4), whether the bench or the harness is driving. The failure pills clear when the controller believes the failure is resolved; the driver then releases the emergency brake, if it is still on, and carries on. On the bench, clearing an injected failure removes it from the bench's simulation only; the controller has to see that it is resolved. There is no driver reset. | Met | Resolution is detected for the brake (2026-10-24), signal pickup (2026-10-31, R40) and engine (2026-10-31, R46: a differential test at a stand, §4). The release is built in Manual (R31) and in Automatic (2026-10-31, R42) |
| M4 | **Brake failure.** The service brake is commanded whenever it is asked for, failure or not, also under the emergency brake. When the Train Model's report of that command (the next tick on the bench, two ticks later under the harness) still reads the service brake off, the controller concludes a brake failure, latches the emergency brake and shows the failure, and drops the driver's press. The driver may press again, under the emergency brake, as often as they like; the first press the report reads applied resolves the failure. | Met | R32; the report due for each command since 2026-10-24 (`echo_ticks`); presses under the emergency brake and the dropped press 2026-11-01 (R47) |
| M6 | **Doors and station boarding**, in both modes unless marked. Doors open only at a stand (< 0.1 m/s); while the train moves they stay closed, and a door still commanded open is closed. Away from a station, in Manual, the driver may open either side at a stand. **Arrival** is the beacon received (only while the train is on the station's block), authority 0, commanded speed 0 and the train at a stand: the controller opens the platform side the beacon gave. The **dwell** runs 45 s of system time (truth D007) from Door State reporting the doors open; the train is held, and the driver cannot close them; a "Station dwell" pill in the header, with the failures, starts full and empties as it runs. At its end the controller closes the doors. After the dwell, until a new Track Signal (commanded speed and authority both above 0), the driver may open and close the platform side in Manual; in Automatic the console is locked and the doors stay closed. A **new Track Signal** closes any open door and locks the doors; one that arrives during the dwell waits for it to end. Switching to Automatic with the doors open after the dwell leaves them open until the new Track Signal closes them. No traction until Door State reports both doors closed; then Automatic departs, and in Manual the driver sets a speed. The Train Model's door interlock is commented out, so the controller is the only one. The console's door tiles read "Open left" / "Close left" (and right), greyed whenever the driver cannot use them; the Cab controls badge reads "Doors free" or "Doors locked" in Manual, "Locked" in Automatic. | Met | 2026-10-24: the dwell is the controller's, as truth D007 has it (was the Train Model's), and boarding runs in Manual too. |
| M7 | **Announcements are commands.** The controller sends an announcement command; the Train Model makes the announcement. Sent automatically, in both modes: "The train *id* is arriving soon" when the authority reaches 3 blocks (it normally comes down to 3; a rise to 3 announces too), never while at a station; at a departure (from the yard, or from a station once "departing" has played) it is sent at once if the authority is 3 or fewer. "The train *id* has arrived at *station*" on arrival (M6). "The train *id* is departing from *station*" once, after the dwell, a new Track Signal has arrived and the doors report closed. Each is held for 5 s of system time; a new one replaces one still playing. **In Manual the driver may send any of the three again once its state has been met**: after the automatic "arriving soon" at 3 blocks, say, again at 2 or 1. The automatic announcements are still sent in Manual; the driver's press only repeats one. Each stays available until the next announcement is sent. In Automatic the console's button reads "Sending automatically". | Met | R34: one button repeats the last automatic announcement, the only one available under this rule; greyed while one plays and before any was sent. 2026-10-24: none at a station; at a departure, 3 blocks or fewer at once |
| M8 | **Automatic lights, in both modes.** On when a beacon says underground; off when a later beacon says not underground. On at 18:00 system time and off at 06:00. Leaving underground between 18:00 and 06:00 keeps them on. The driver may switch them on or off at any time: the automatic rules act only on those transitions, and the driver's choice stands until the next one. A train spawns with nothing on (lights off, doors closed, brakes released, no announcement); one spawned at the yard between 18:00 and 06:00 has its lights set to on. | Met | R35, R36: a train's first tick is its spawn and sets the lights from the time of day. Underground is only taken in on that tick |
| M9 | **Kp/Ki** are set once per train, at the very start, by picking its operating mode. A new train has **no mode selected**; the mode toggle is live on it whether or not anyone is signed in. **Automatic** applies the default gains (400,000 and 8,000), as if the engineer had pressed **Set gains** on the pop-up's offered values, and hands the console to the driver at once. **Manual** signs the engineer in and opens the Engineer-only pop-up; signing in as Engineer on a new train is the same as picking Manual. In the pop-up, gains are applied only when the engineer presses **Set gains**, exactly as entered; a value that is not a number, or is negative, is refused, and the dialog says why; nothing is corrected to another value; the console then hands over to the driver, in Manual. Until a train is commissioned it commands 0 W. This holds for harness-dispatched trains too. **No driver before the gains:** while the selected train is uncommissioned, its console stays hidden behind the sign-in view, which says it is waiting for its gains; the Driver role is refused, and selecting such a train signs the driver out. `main.py --auto-gain` starts every train the console or bench spawns in Automatic with the default gains. | Met | No driver before the gains: 2026-10-21. Negative gains refused (2026-10-31, R41; before, saved as 0). Mode picks the gains, and `--auto-gain` (2026-11-14, R55; before, a new train showed Automatic and only Set gains applied gains). Departs from truth D024 ("never applies them by itself") by Jonathan's decision 2026-11-14; no truth proposal yet |
| M10 | **Max power 480 kW** (truth, provisional). | Met | — |
| M11 | **Time follows the harness.** Integrated, all timing comes from the central harness's clock (`utils/system_clock.py`: a fixed 0.1 s tick, time of day from 05:00:00). Driven by the bench, the bench keeps its own clock the same way: it starts when the first train is commissioned and from then on always advances, whichever train is selected. 10× runs more ticks, never a longer step. Pause holds every train and the clock; presses made while paused act on the first tick after resuming. | Met | R37: `step_all` takes `time_s` each tick and the console shows it; the automatic lights and the announcement lockout run on it, the Manual repeat's too (R34) |
| M12 | **Acceleration is shown in m/s²** in the numbers drawer only: a debugging exception to `units.md`'s ft/s². The drawer will be removed. | Met | — |
| M13 | **The SW and HW variants are this one module.** They are co-developed and look identical; they differ only in how the backend receives its inputs and sends its outputs. The **SW** variant runs on the PC, window and backend in one process. The **HW** variant's backend, the controller core, runs on a Raspberry Pi 5 connected to the PC by USB, and its window runs on the PC. **One train at a time is HW, on either line:** a train released while no train in service is HW is HW, every other train is SW, and the variant is fixed at release; when the HW train is retired at the yard, the very next train released, on any line, is HW (2026-12-09, Ivan's request; the professor left the assignment to the team; was: Green Line SW, Red Line HW). On the PC the HW variant's host process owns the Pi's serial port: the harness drives it like any other module, and it relays the harness's messages to the Pi and the replies back (truth D021, D027). Under the harness each variant's console names its variant, "SW Train Controller" or "HW Train Controller", and lists and lets the operator pick every train it drives, from both lines; the harness's roster assigns the variant (`common/harness/roster.py`). Standalone, the test bench stands in for the harness: `main.py --test` opens the bench alone, and a spawned train opens the HW console by the same rule, otherwise the SW one, each on its own backend, titled as under the harness (2026-11-01, `OPEN_ISSUES.md` #45; one HW train, 2026-12-09). `main.py` alone opens one HW console, which lists every line. | Partial | This branch has the shared core, the console and the harness process (`train_ctrl/module_process.py`, which runs only on `claude/quirky-fermi-sickg4`, where `utils/module_link` is). The Pi link (`common/hw_link`) is on that branch. The Pi 5 is the integration plan's choice (`documents/integration-handover.md#phase-5-prompt` K5), not yet in truth |
| M14 | **Driver speed changes are in 0.1 mph steps** on the dial, and the dial's target, your speed and the commanded speed read to one decimal place. Keyboard arrow keys are not required. The dial's scale is fixed at the car's 70 km/h (43.5 mph), whatever is commanded, by decision: it is display only, not a cap (M1), and a commanded speed above 43.5 mph cannot be set from the dial (#29); a press in the bottom gap reads 0, and a drag past either end holds that end rather than wrapping. | Met | — |
| M15 | **The test bench has no cab controls.** It feeds what the Train Model and Track Model send, and Murphy's failures; the cab is driven from the console only. Its `at_station` row (in the Train Model column, under `authority_blocks`) says whether the beacon is heard: every tick while at a station, otherwise once, when a beacon row is sent. A time typed beside its clock, HH:MM or HH:MM:SS, set with Return or **Set time**, sets the bench clock to a time of day for both lines (2026-11-01; before, three scroll wheels). Spawning a train from the bench does not switch the console or the bench to it (the first train spawned is selected, as nothing else is). The bench's input rows are for debugging and will be removed later. | Met | — |
| M16 | **Authority is used as given.** The controller never counts blocks: the count it receives is how far it may go, and it changes only when a new count arrives. Integrated, the Train Model reports a block change to the Track Model, which then sends the next block's count. On the bench, a **Block change** button stands in for that: the next count, one fewer, never below 0. | Met | 2026-10-21 |
| M17 | **Authority 0 sets the target to 0**, and the service brake is applied while the train moves, as a fail safe. Stopping at the right block or station is still the rest of the system's, which lowers the commanded speed in time. | Met | `enforce_safety`. The speed law also holds the service brake at any target of 0, below the 0.05 m/s band too, and at a stand with no power and the integrator cleared (`stopping`; at a stand since 2026-11-01, R51, except under a brake failure) |
| M18 | **Brake State arrives as two separate inputs:** emergency brake state and service brake state, each what is engaged, not what was commanded. | Met | 2026-10-21: `emergency_brake_state` and `service_brake_state` |
| M19 | **The controller assumes perfect movement.** It models no rolling resistance, grade, mass or brake rate; the speed error is what absorbs every outside force, and the physics is the Train Model's (or, on the bench, the bench's simulation). | Met | Since the steady-fall rule (2026-10-31, R43), engine-failure detection reads only power, brakes and speed (§4) |
| M20 | **Signal light ahead comes from the Track Model**, directly, on the tick the train enters a signal block. Display only. | Done | Read as `signal_light_ahead`, spelled as truth spells it (`SUPER_GREEN`; Kevin 2026-10-28); the harness maps it from the Track Model (#27) |
| M21 | **The power command is vital: three calculations, voted two out of three.** Each tick the power command (§3) is calculated three times, fresh, from the same inputs; nothing is kept per calculation. A result (the power and the integrator it carries to the next tick) that at least two agree on is used, and the command is marked verified. With no two equal it is a **vitality breach**: this tick's command is rejected and 0 W is sent, the emergency brake latches, the command is marked unverified, and a "Vitality breach" pill shows in the header with the failures. The breach clears on the next tick that agrees; the emergency brake stays on, and the driver may release it only after that (M2). The three calculations are identical, so the vote guards against a corrupted calculation or state, not against a design error common to all three. | Met | `vital.py` `compute_power`, `vote_2oo3`; `power_verified` on the commands (§3). The numbers drawer shows the three calculations and the vote. Shown failing only in `check.py`: the bench cannot reach inside the controller (M0) |

## 2. Course requirements (SRS §3.2.4 and rubric)

| SRS | Rubric | Requirement | Status | Notes |
|---|---|---|---|---|
| FUNC-025 | 4.0 (2) | Manual: regulate to the driver's setpoint | Met | M1 |
| FUNC-026 | 4.0 | Automatic: regulate to the commanded speed | Met | M1 |
| FUNC-027 | 4.1 (2) | Set the cabin temperature setpoint | Met | 60–80 °F, driver in Manual |
| FUNC-028 | 4.2 (1) | Driver emergency brake | Met | M2; clearing the Train Model's passenger latch is deferred to the Train Model (#25) |
| FUNC-029 | 4.3 (1) | Driver service brake | Met | Manual; live under a brake failure too (M4) |
| FUNC-030 | 4.4 (1) | Engineer sets Kp and Ki | Met | M9. Defaults 400,000 W per m/s and 8,000 W per m, applied by picking Automatic on a new train |
| FUNC-031 | 4.5 (2) | Driver increases and decreases speed | Met | M14; the dial's whole bottom gap reads 0 |
| FUNC-032 | 4.6 (2) | Use speed and authority from the track circuit | Partial | M16. Sent by the Track Controller over the track circuit and passed through the Train Model to us; wired at integration |
| FUNC-033 | 4.7 (1) | Lights on and off | Met | Driver toggles in Manual; automatic lights in both modes (M8) |
| FUNC-034 | 4.8 (1) | Doors open and close | Met | M6 |
| FUNC-035 | 4.9 (1) | Announce stations | Met | M7 |
| FUNC-036 | 4.9 | Stop correctly at each station | Partial | Stops where authority and commanded speed end, then serves the station (M6, M17); where that is depends on the wayside. The 45 s dwell is the controller's (M6) |
| FUNC-037.1 | 4.10 (1) | Stop when authority is exhausted | Partial | M17: target 0 and the service brake at a count of 0; stopping in time is the wayside's, through the commanded speed |
| FUNC-037.2 | 4.10 | Stop when a failure is detected | Met | M3: any detected failure latches the emergency brake and sets the target to 0 |
| FUNC-038 | — | Detect engine, signal pickup and brake failures | Met | Detection from returned signals (M3), and each failure's resolution (§4). The SRS wording "reported by the Train Model" is out of date (§6) |
| FUNC-047 | 5.8 | Passenger emergency brake | Met | A reported pull latches the controller's e-brake (M2) |
| FUNC-001 / 002 | 1.2 / 1.4 | Run at 1× and 10× | Met | Fixed 0.1 s step; 10× is 100 ticks a second (M11) |
| FUNC-003 | 1.3 | Pause | Met (bench) | Holds every train and the clock; the harness clock owns it when integrated |
| INTF-001.6 / 001.7 | 9.0 (5) | A GUI for the HW and the SW Train Controller | Met | One GUI design for both (M13): the same console and test bench, on the PC for either variant |
| — | — | Vital architecture for the Train Controller (course deck; `documents/requirements-matrix.md` §3) | Met | M21: the power command, the only vital calculation, is voted two out of three. The SRS has no requirement for it yet (§6) |
| INTF-004 | — | Consistent error messages | Met (bench) | Shared `Callout`, "Not sent"; the console cannot produce bad input |
| INTF-007 | — | Separate hardware variation | Partial | M13: the HW variant's I/O goes over USB to its Pi. The Pi link is on `claude/quirky-fermi-sickg4` only |
| INTF-010 | — | HW and SW interfaces equivalent | Met | One module for both, consuming and producing the same I/O (M13, truth D021) |
| INTF-013 / DSN-005 | — | One shared simulation clock | Met | M11: the harness passes `utils/system_clock.py`'s time to `step_all`; the bench passes its own |
| INTF-017 | — | Track circuit carries speed and authority to the TC | Partial | Via the Train Model; wired at integration |
| NFR-001.1 | — | Tick size | Met (truth) | Truth's 0.1 s, not the SRS's 1 ms (§6) |
| NFR-003 / 004 | — | Validate input; reject without changing state | Met | All or nothing |
| DSN-001 / 002 | — | Standalone executable | Deferred | |

Not taken up, by decision: the
deck's trapezoidal PI form (the code sums rectangles; to consider later)
and a stability analysis of Kp and Ki.

## 3. Interfaces

**In, from the Train Model** (SI; `development` `TrainModel/train_model/interface.py` `ControllerOutputs`):

| Signal | Shape | Note |
|---|---|---|
| Actual speed | m/s, signed | |
| Emergency brake state | bool | Engaged, not commanded; also true for a passenger pull (M2, M18) |
| Service brake state | bool | Engaged; false when the brake has failed. Reported independently of the e-brake since `claude/quirky-fermi-sickg4` `57e8847` (was: false while the e-brake is engaged) (M4, M18, #23) |
| Door State | bool[2] [left, right] | |
| Light State | bool[2] [interior, exterior] | Cabin and headlights |
| Cabin temperature | °C | |
| Track Signal | commanded speed m/s; authority int blocks (D013) | Passed through. Lost pickup arrives as null (Kevin Schillinger 2026-10-28); once a pickup failure is detected (§4) the console shows "--" |
| Beacon | station, side `L`/`R`/`LR`, underground | Every tick while the train is on a station's block, nothing otherwise (M6) |

Not used: the speed limit the Train Model also passes through (M1, #24).

**In, from the Track Model directly:** signal light ahead, on the tick the
train enters a signal block (`TrackModelOutputs.signal_seen`; M20).

**In, from the harness:** the tick (`dt`, fixed 0.1 s) and the system time (`time_s`, seconds since midnight of the first simulated day, as `utils/system_clock.py` counts it) (M11).

**Out, to the Train Model, every tick:** power (W, ≥ 0), service brake,
emergency brake, doors bool[2], lights bool[2], temperature setpoint
(°C), announcement (text); and power verified (bool, this module's own:
false on a vitality breach, M21).

**Power** is the controller's only power calculation, and its only vital
one (M21): velocity error
(commanded or setpoint minus actual) through Kp + Ki/s. Traction is cut to
0 while any brake is applied (truth
`arbitration/traction-cut-under-braking.md`); the Train Model does not cut
it itself.

## 4. Failure detection

Rules are this module's own design. Each one reads only what the
controller sends and receives (M0, M19).

| Failure | Detected when (decided) | Resolved when (decided) | Code today |
|---|---|---|---|
| Brake | The service brake was commanded, and the report of that command (`echo_ticks` later) still reads it off | The service brake state reads applied again when commanded: the driver's press, also under the emergency brake | Detection and resolution as decided, each on the report due for its command (R32; resolution 2026-10-24; under the emergency brake 2026-11-01, R47) |
| Engine | A steady fall (accepted by Kevin 2026-10-21, R91) starts the engine test (Resolved column), which decides: a healthy train sagging onto a grade can fall the same way. With the test barred (another failure, no authority, doors open, a vitality breach) the fall alone latches it. After a test answers, the steady fall waits for a fresh window, and for the speed to come back to where the test began. Never within 0.05 m/s of the target. Otherwise, over a 6 s window of system time: power above 0 on every tick; no service or emergency brake commanded or reported on any tick (a brake or 0 W starts the window again); and the half-second speed means fall by more than 0.05 m/s from the first to the last, each within 10 % of that fall of the straight line between them. Falling speed, not speed that fails to rise. **Under way:** the engine test (Resolved column) also runs every 5 s on a tick the speed law asks for power with no brake, the train at least 0.05 m/s under its target and its speed not down 0.05 m/s since the last test. On a down-grade gravity holds the speed, so the steady fall never sees a dead engine there; while the speed falls, the steady fall judges it alone. The test reads single-tick speed changes, so it needs exact speed reports: it stays quiet to ±1 cm/s of noise. Under way the test runs none, full, none, and passes only if the full tick beats both: a grade step between two of its ticks (Green 7–9, 5 %: 0.49 m/s²) would otherwise pass a dead engine, found 5.8–7.0 s later. A step falls in one gap at most, as blocks (35 m and up) are longer than the test's run, so the other gap reads the true pull; the controller is told no grade (2026-11-11, R54). **Start check:** every departure from a stand, and every return to a stand under power after reaching 1 m/s (a stall on a climb), runs the engine test (Resolved column) on the tick the speed law first asks for power with no brake; a verdict of dead latches the failure. A dead engine on a down-grade rolls forward under gravity as a working one would, so only the test tells them apart. Once a test passes, not again until the power stops | The engine pulls again, shown by the **engine test** at a stand. With only an engine failure latched, the driver's release of the emergency brake starts it, in either mode. The service brake comes off on the tick full power goes on, so nothing is left holding the train between them; one tick of full power, one of none, then the service brake (on a departure, the speed law) while the reports come back. The speed's change on each tick answers the command `echo_ticks` before it; grade, load and rolling resistance act the same on both, so the change with power less the change without is the engine's pull: at least 0.61 m/s² for a working engine (full traction, 35.5 kN, over a full train, 58.4 t), 0 for a dead one. 0.2 m/s² or more resolves the failure. The train has neither power nor a brake for one tick; a dead engine moves under 3 cm on any grade from −5 % to +5 % on the Train Model. It runs only with the engine the one failure, authority above 0, the doors closed and no vitality breach; the emergency brake, or a brake reported on under either test command, abandons it without a verdict. Its power is a fixed command, not the speed law's, so it is not voted (M21). Outside a test, an engine failure with the emergency brake released holds the train on the service brake, and while it is held at a stand the test runs again every 10 s, so a repair is found without the driver (2026-11-01, R48) | As decided: the detection ported from `460579b` (2026-10-31, R43), the test built (2026-10-31, R46; `OPEN_ISSUES.md` #23) |
| Signal pickup | Commanded speed or authority arrives null (Kevin Schillinger 2026-10-28; before: both falling to 0 together from ≥ 2 blocks, which a valid stop could trip) | Commanded speed and authority both arrive non-null again | Detection and resolution as decided (resolution 2026-10-31, R40). The emergency brake stays on until the driver releases it |

The straight-line check tells a sustained fall from the sag of a healthy
train running onto a grade, which the PI recovers (about 0.51 m/s, back in
about 3 s, at Green 7).

Measured 2026-10-31 against the Train Model on `claude/quirky-fermi-sickg4`
`57e8847`, with the harness's two-tick echo (Kp 400,000, Ki 8,000), the
train running onto the grade from a steady speed on the flat. Old rule:
"should pull ≥ 0.1 m/s² by `F = P/v`, speed not up 0.05 m/s in 2 s".

| Case | Old rule | Steady fall |
|---|---|---|
| Healthy, onto +2 %, full load, 15 m/s or 70 km/h | Latched 3.0–3.3 s in | Never |
| Healthy, onto +4 %, full load, 45 km/h | Latched 2.5 s in | Never |
| Healthy, onto +5 %, crew only, 15 m/s or 70 km/h | Latched 2.5–2.6 s in | Never |
| Healthy, onto +5 %, 100–125 passengers, 11 or 15 m/s | Latched 2.4–2.5 s in (measured at 111 and 125) | Never in 90 s |
| Healthy, onto +5 %, 130 or more passengers | Latched 2.4–2.5 s in | Latched 7.4–10.2 s in |
| Engine fails, flat, 5 or 15 m/s | Latched 2.0–4.8 s after | Latched 5.2–5.9 s after |
| Engine fails, +2 % or +5 % | Latched 2.4 s onto the grade, before the failure | Latched 5.4 s after |

A real failure is found 0.4–3.9 s later than by the old rule. Above about
125 passengers the train cannot climb a 5 % grade at all (§7): it slows
steadily, and the steady fall stops it on the emergency brake before it
stalls and rolls back.

The differential test, measured the same way (2026-11-01): the engine
fails at 10 m/s on the flat, the train stops on the emergency brake and
then stands on the grade, the engine is repaired or not, and the driver
releases the emergency brake. 30 cases, all right; each test took
1.9 s.

| Grade | Engine repaired (0 / 111 / 222 passengers) | Engine still dead (any load) | Moved during the test |
|---|---|---|---|
| Flat | Resolved; pull 0.62 / 0.52 / 0.44 m/s² | Stays latched; pull 0.00; held on the service brake | Repaired 0.3–0.5 m forward; dead none |
| +2 % | Resolved; same pull | Stays latched; held | Repaired up to 0.15 m; dead 0.30 m back (0.32 m/s) |
| +5 % | Resolved; same pull | Stays latched; held | Repaired up to 0.47 m back; dead 0.80 m back (0.85 m/s) |
| −2 % | Resolved; same pull | Stays latched; held | Repaired 0.6–0.8 m forward; dead 0.30 m forward |
| −5 % | Resolved; same pull | Stays latched; held | Repaired 1.1–1.3 m forward; dead 0.80 m forward |

With 222 passengers on +5 % the repaired engine is resolved, then the
steady fall finds it again 7.9 s after the release: the train cannot
climb that grade (§7). The steady fall itself cannot be replaced by the
same idea while running: simulated, a rule that compares acceleration
against the change in power raised false alarms 0.8–2.1 s onto every
up-grade, because the grade changes as the power does.

On a down-grade of 2 % or 5 % the dead engine was never detected: the
grade held the speed without power, so it never fell.

A vitality breach (M21) is not a Train Model failure: it is the
controller's own calculations disagreeing, and it clears on the next tick
they agree.

Known limits:
- A brake failure is only seen when the service brake is asked for.
- A dead engine on a downhill steep enough to hold the speed without power
  is not seen, at a stand or moving: its speed does not fall, and it rises
  without power.
- A dead engine on a standing train is found by the start check (R49), on
  a rollback at once (R51). Measured 2026-11-01 against the Train Model,
  engine failed at a stand held on the service brake, then 10 m/s
  commanded: flat, found 4.0 s after (before R49: never, 480 kW commanded
  indefinitely); +2 %, found 2.4 s after, having rolled back 0.39 m/s;
  +5 %, 2.3 s, 0.99 m/s; −2 %, not found. No healthy start, 0 to 222 passengers on −2 %
  to +5 %, was flagged; 111 passengers on +5 %, which climbs at about
  0.006 m/s², was tested once and passed.
- While held after a test found the engine dead, each retest (every 10 s)
  lets the train roll for about 2 s.
- A heavily loaded train that cannot hold its speed on Green 7's 5 % grade
  falls steadily and can be taken for an engine failure (more than about
  125 passengers; `BUGS.md` B3, and §7).
- Engine resolution cannot be seen while the emergency brake is on: both
  brakes are stronger than full traction. Resolved by the driver's release
  at a stand, which starts the engine test (R46, 2026-11-01). Brake
  resolution can: the Train Model reports the service brake whether or not
  the emergency brake is on (`57e8847`), so the driver presses it under the
  emergency brake (R47, 2026-11-01; before, they had to release the
  emergency brake first, #44).
- With a brake failure latched and the emergency brake released, the train
  moves up to 5 cm (0.19 m/s on ±5 %) before the emergency brake engages
  again (measured 2026-11-01; before, nothing stopped it: −3.5 m/s after
  20 s on +2 %, +9.4 m/s on −5 %).
- With several failures at once, one hides another: a signal pickup failure
  leaves no authority and so no power, and an engine failure is then only
  found once the pickup failure clears (`OPEN_ISSUES.md`, Notes).
- The engine test moves the train: up to 1.3 m forward on a down-grade,
  and with a dead engine up to 0.8 m back (0.85 m/s) on Green's 5 %
  before the service brake holds it.
- The engine test cannot run without authority, with another failure
  latched, with a door open or during a vitality breach.

## 5. Revisions made

The revisions R2–R37, each with what changed and where, are in
`CHANGELOG.md` §4. Later changes are recorded there by commit (§2).

## 6. Later

**Outside this folder (separate PR):**
- SRS: add a requirement for the Train Controller's vital architecture (M21).
- SRS: drop INTF-015 / NFR-008, the CSV event log, for this module: never made, and not a requirement.
- SRS: reword FUNC-038 to "detect, from the signals the Train Model returns, each failure and its resolution"; change NFR-001.1 to truth's 0.1 s tick.
- Fill in the Train Controller section of `documents/test_plan.md`.
- `development`: remove the stale `TrainController/` folder; update `TRAINS_PROJECT_CONTEXT.md` (gains are an Engineer pop-up).
- `common/interfaces.py` `ISwTrainController` and `TrainState` are stale (authority in metres, failure flags reported by the Train Model).

**In this module:** the Partial rules in §1, in chunks; open items are in
`OPEN_ISSUES.md`.

**Deviations from truth, by decision:**
- M1 has no separate speed limit. Truth D009 and `signals/track-info.md` pass one to the controller.
- M12 shows acceleration in m/s².
- M2 sends no passenger-brake-release (truth `signals/passenger-brake-release`): the Train Model is to detect the release itself (#25).

## 7. Notes for other modules

Questions and possible errors whose answer lies with another module.

**Train Model:**
- With more than about 125 passengers (of 222), the maximum traction
  (`f_max_n`, 25,717 N) is less than gravity and rolling resistance on
  Green's 5 % grade, so the train cannot climb it at all: it slows under
  full power, stalls and rolls back (measured 2026-10-31, `BUGS.md` B3).
  Intended for Green 7?
