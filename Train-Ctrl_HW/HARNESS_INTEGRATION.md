# Train Controller (SW and HW): Central Harness Integration

Oct 16, 2026 · @paperbird · updated Oct 24, 2026

## Overview

The central harness owns dispatch: it adds a Train Controller when a train enters service, removes it when it leaves, and steps every controller once per tick through `TrainControllerFleet`. The Train Controller owns the speed law and the safety path, and knows only what it receives and sends (M0). The Train Model owns the physics (D009); the controller has none of its own.

Either the harness drives the controllers or the test bench does, never both. The bench drives them the same way, through `step_all`, with its own simulation (`bench_sim.py`) standing in for the rest of the system. The harness never uses that simulation.

The rules the controller follows (commanded speed as the limit, doors, announcements, timing) are in [`REQUIREMENTS.md`](REQUIREMENTS.md), rules M0–M21, each marked with whether the code has it yet. Where this guide and that file disagree, `REQUIREMENTS.md` wins.

The console is optional. Given the harness's fleet, it shows those trains and takes operator actions, but it adds, removes and steps nothing.

Each tick:

1. The harness builds one input dict per train from the Train Model and Track Model signals, in SI.
2. `fleet.step_all(TICK_S, inputs_by_id, time_s)` reads every train's inputs, then steps every controller. `time_s` is the shared clock's time this tick.
3. It returns one `TrainModelCommands` per train, which the harness maps onto the Train Model's inputs (D005).

## The two variants

The Train Controller SW and HW are this one module, with the same console, differing only in how the controller core receives its inputs and sends its outputs (`REQUIREMENTS.md` M13; truth D021, D027):

- **SW**, every Green Line train: the core and the console run in one process on the PC.
- **HW**, every Red Line train: the core runs on a Raspberry Pi 5 connected to the PC by USB, and the console runs on the PC. On the PC the HW variant's host process owns the Pi's serial port. The harness drives that process like any other module, and it relays the harness's messages to the Pi and the replies back. The harness itself opens no port.

This guide describes the fleet API both variants are built on. The process that wraps it for the harness is in this folder but runs only on `claude/quirky-fermi-sickg4`, which has `utils/module_link`; the Pi link is on that branch alone:

- `train_ctrl/module_process.py` holds every train's controller in one fleet and steps it once per `STEP`. A train named in a tick's inputs for the first time joins the fleet, and one no longer named leaves it. Inputs: `{"trains": {"G1": {"line": "Green", "inputs": {"commanded_speed": 12.0, ...}}}}`; the reply holds each train's `TrainModelCommands`, field by field.
- `common/hw_link/` is the HW variant: the host process with the console and the serial relay, and the agent on the Pi that steps the core.

Each variant's console is titled for the variant and lists every train the harness gives it, from both lines: `module_process.py` runs `run(variant="SW")`, "SW Train Controller"; the HW host runs `run()`, "HW Train Controller". The harness's roster picks the variant: one HW train at a time, on either line (M13).

## Getting the code

The package is `Train-Ctrl_HW/train_ctrl/` on the `Train_Ctrl_integration` branch. This guide describes the code as of `94dfd42` (Oct 24, 2026); `CHANGELOG.md` §2 lists the commits.

| File | Imports Qt | Holds |
| --- | --- | --- |
| `fleet.py` | No | `TrainControllerFleet`: the spawner the harness calls |
| `control.py` | No | `ControllerCore`: one train's speed law and safety path |
| `vital.py` | No | `compute_power` and `vote_2oo3`: the power command calculated three times a tick and voted two out of three (M21) |
| `state.py` | No | `State`, `TrainModelCommands` |
| `inputs.py` | No | `read_inputs`: reads and checks one train's signals; `EVERY_TICK`: the keys required each tick |
| `errors.py` | No | The exceptions the fleet raises |
| `constants.py`, `units.py` | No | Rates (`TICK_S`, `CLOCK_START_S`), bench-simulation figures, thresholds, unit conversions |
| `bench_sim.py` | No | `SimTrain`: the test bench's stand-in for the Train Model and Track Model. Bench only; the harness ignores it, and `import train_ctrl` does not re-export it |
| `backend.py` | Yes | `ConsoleBackend`: the console's Qt bridge |
| `app.py` | Yes | `run()`: opens the console and bench windows |
| `console_theme.py` | No, but imports `ui.theme` | Console design tokens |

`import train_ctrl` imports no Qt and re-exports everything in the No rows except `bench_sim.py`. Import `train_ctrl.backend` and `train_ctrl.app` by name, and only when you want the console.

`Train-Ctrl_HW` is not a valid package name because of the hyphen, so the harness puts that folder on the import path itself:

```python
import sys
sys.path.insert(1, "<repo>/Train-Ctrl_HW")   # for train_ctrl
sys.path.insert(1, "<repo>")                 # only for the console: ui.*

from train_ctrl import TrainControllerFleet
```

## Lifecycle

One fleet holds every train's controller, keyed by train ID. IDs are opaque strings (identifiers.md); the fleet never parses them.

```python
from train_ctrl import ECHO_TICKS, TICK_S, TrainControllerFleet

# A command's report comes back two ticks later under the harness.
fleet = TrainControllerFleet(echo_ticks=ECHO_TICKS)
time_s = clock.sim_time_s               # utils/system_clock.py, this tick

# A train enters service.
core = fleet.add("G-114", "GREEN LINE")     # returns its ControllerCore

# Every tick: exactly one input dict per train in service, with every
# key in EVERY_TICK.
commands = fleet.step_all(TICK_S, {
    "G-114": {
        "commanded_speed": 12.0,        # m/s
        "authority_blocks": 10,
        "actual_speed": 0.0,            # m/s, from the Train Model
        "emergency_brake_state": False, # as engaged, not as commanded
        "service_brake_state": False,   # as engaged, not as commanded
        "door_state": [False, False],   # [left, right], as reported
        "light_state": [True, True],    # [interior, exterior], as reported
        "cabin_temperature": 21.0,      # °C, as reported
    },
}, time_s)
cmd = commands["G-114"]                 # TrainModelCommands

# A train leaves service.
fleet.remove("G-114")
```

Also available: `fleet.get(id)`, `fleet.ids()` in the order trains were added, `id in fleet`, `len(fleet)` for how many controllers exist, and iteration over the cores.

`dt` must be `TICK_S`, 0.1 s of simulation (truth D006 / D017). Any other value raises `InvalidInputError` and no train steps. Faster simulation means more ticks per second, never a longer tick. `dt` is still an argument so the call matches `TrainModelFleet.step_all`.

`time_s` is the system time this tick: seconds since midnight of the first simulated day, as `utils/system_clock.py` counts it (it starts at 05:00:00, 18,000 s, and keeps counting past midnight). All the controller's timing follows it (M11), and the console's clock shows it. Anything that is not a finite number of at least 0 (text, `True`, NaN, a negative) raises `InvalidInputError` and no train steps.

## Inputs

Each train's input dict uses the keys and shapes in truth `signals/`, in SI. These are every key `read_inputs` accepts.

**Required every tick** (`EVERY_TICK`):

| Key | Unit or shape | Notes |
| --- | --- | --- |
| `commanded_speed` | m/s, or null | Negative is clamped to 0. This is the speed limit: there is no separate one (M1). Null is a signal pickup failure |
| `authority_blocks` | int blocks, or null | Negative is clamped to 0. Null is a signal pickup failure |
| `actual_speed` | m/s, signed | Kept signed for rollback |
| `emergency_brake_state` | bool | Engaged, not commanded: true for the controller's command or a passenger pull. Train Model `ControllerOutputs.emergency_brake_active` |
| `service_brake_state` | bool | Engaged, not commanded: false under a brake failure, and false while the e-brake is engaged. Train Model `ControllerOutputs.service_brake_active` |
| `door_state` | `[left, right]` | Reported door state |
| `light_state` | `[interior, exterior]` | Reported light state |
| `cabin_temperature` | °C | Reported cabin temperature |

**Optional** (a key left out keeps its last value):

| Key | Unit or shape | Notes |
| --- | --- | --- |
| `beacon_station` | str | Station name |
| `beacon_side` | `"L"`, `"R"`, `"LR"` | Any other value is ignored |
| `beacon_underground` | bool | Turns the lights on when true, off when a later beacon says false (unless night; M8) |
| `signal_light_ahead` | `"RED"`, `"YELLOW"`, `"GREEN"`, `"SUPER_GREEN"` | Shown only; any other value is ignored. From the Track Model directly, unchanged (truth `signals/signal-aspect-ahead`; M20). This controller takes truth's `SUPER_GREEN` (Kevin 2026-10-28; `OPEN_ISSUES.md` #27) |

**Send the beacon keys every tick the train is on a station's block, and leave all three out otherwise** (M6). Arrival at a station is the beacon received with `authority_blocks` 0, `commanded_speed` 0 and the train at a stand, so a beacon sent only on the tick the train passes it would never coincide with the stop. The Train Model now sends it this way: the beacon heard on the block before a station, every tick the train is on that station's block (Kevin Schillinger 2026-10-28). Truth's `beacon.md` does not say what the Train Model sends between beacons; this is what the controller needs. The last values are kept between beacons, for the lights (M8).

Not an input: the speed limit the Train Model passes through (`ControllerOutputs.speed_limit_mps`); leave it out, or it is ignored like any unknown key (M1). The harness on `claude/quirky-fermi-sickg4` drops it (`OPEN_ISSUES.md` #24).

Rules:

- **One entry per train in service, every tick.** An unknown ID raises `UnknownTrainError`; a missing one raises `TrainControllerError`.
- **Every required key, every tick.** A train missing any `EVERY_TICK` key raises `InvalidInputError`, so a stale brake state can never read as a brake failure.
- **Unknown keys are ignored silently.** A misspelt optional key does nothing and raises nothing. `speed_limit_mps` is ignored the same way.
- **All or nothing.** Every train's inputs are read before any train steps. One bad value raises `InvalidInputError` and leaves the whole fleet unchanged.
- **There is no failure-status input.** The Train Model no longer reports failures; the controller infers them from what it sends back (see Known issues).

## Outputs

`step_all` returns `dict[str, TrainModelCommands]`, one frozen dataclass per train, with one field per truth signal. The harness maps these onto the Train Model's own input types (D005).

| Field | Unit or shape | Signal |
| --- | --- | --- |
| `power_w` | W, 0 to 480,000 | power-command |
| `service_brake` | bool | service-brake-command |
| `emergency_brake` | bool | emergency-brake-command |
| `power_verified` | bool | This module's own (M21): whether at least two of the power command's three calculations agreed this tick. False on a vitality breach, when `power_w` is 0 and `emergency_brake` is true |
| `door_command` | `(left, right)` | door-command |
| `light_command` | `(interior, exterior)` | light-command |
| `temperature_setpoint_c` | °C | temperature-setpoint |
| `announcement` | str | announcement: a command for the Train Model to play, otherwise empty |

No passenger brake release is sent: the Train Model holds a passenger pull until `emergency_brake` goes from true to false, which the driver's release does (Kevin Schillinger 2026-10-28; `OPEN_ISSUES.md` #25, closed).

- **Speed.** The commanded speed is the only cap (M1): Automatic targets it; in Manual it caps the driver's setpoint, also when it drops. There is no 70 km/h cap, since the controller cannot know the true limit; keeping under it is the wayside's, through the commanded speed.
- **Traction** is 0 while either brake is commanded, while a station stop holds the train, and while a door is commanded or reported open (M6). A train that is not commissioned commands 0 W (see Commissioning).
- **Power** (M21). The power command is calculated three times a tick from the same inputs and used only if at least two results agree. With no two equal, a vitality breach: 0 W, `emergency_brake` latched, `power_verified` false. It clears on the next tick that agrees; the emergency brake stays on until the driver releases it.
- **Doors and station boarding** (M6), in both modes. A door opens only when `actual_speed` reports the train stopped (under 0.1 m/s), and any door commanded open while it moves is closed. Arrival is the beacon received with `authority_blocks` 0, `commanded_speed` 0 and the train stopped: the controller opens the platform side the beacon gave. The dwell is the controller's: 45 s of `time_s` (truth D007) from `door_state` reporting the doors open, after which it closes them. A new Track Signal (commanded speed and authority both above 0) closes any door the Manual driver reopened, and the train moves off only once `door_state` reports both closed; one that arrives during the dwell waits for it to end.
- **Announcements** (M7). The controller only sends the command; the Train Model makes the announcement. In both modes it sends, each for 5 s of `time_s`: "The train *id* is arriving soon" when `authority_blocks` reaches 3, never at a station, and at a departure (from the yard, or from a station once "departing" has played) at once with 3 blocks or fewer; "The train *id* has arrived at *station*" on arrival; "The train *id* is departing from *station*" once, after the dwell, the Track Signal is back and `door_state` reports both closed. *id* is the ID the train was added with. A new announcement replaces one still playing. In Manual, the driver's press repeats the last of these, held 5 s of `time_s` the same way.
- **Lights** (M8). In both modes the controller turns `light_command` on with an underground beacon and at 18:00 of `time_s`, and off with a later not-underground beacon (unless it is 18:00–06:00) and at 06:00 (unless underground). In between, the driver's choice stands. On a train's first tick (its spawn at the yard) the controller sets `light_command` on if `time_s` is 18:00–06:00, off otherwise.

## Showing the console

Pass the harness's fleet in, and the console shows its trains without stepping them. Either build the backend yourself:

```python
from train_ctrl.backend import ConsoleBackend

console = ConsoleBackend(fleet=fleet)
```

or let `run()` open the window, which reuses a `QGuiApplication` the harness already made:

```python
from train_ctrl.app import run

run(console=True, bench=False, fleet=fleet)   # blocks until the window closes
```

How it behaves with a harness fleet:

- **No stepping.** The console's control timer (10 ticks a second at 1×, 100 at 10×, 0.1 s each) only runs when it owns its fleet, so no train is stepped twice per tick.
- **Roster follows the harness.** The console compares the fleet's IDs once per UI tick (10 Hz) and updates its train pickers. If the selected train is removed, selection moves to the first remaining train.
- **Count.** The snapshot's `train_count` is `len(fleet)`.
- **Clock.** The console shows the `time_s` the selected train last received from the harness.
- **Pause.** The bench's Pause holds only a fleet the console owns; it does not stop the harness.
- **Console only.** Open the console without the bench: the bench refuses edits to a harness's trains, but spawning from it still breaks the harness (see Known issues).
- **Path.** `run()` needs the repo root and `Train-Ctrl_HW` on the import path, for `ui.*`. `check.py` is a development self-check only and need not ship.

## Commissioning

Every train starts uncommissioned and commands 0 W until an engineer sets its gains. The brakes and the safety path run from the first tick regardless, so an uncommissioned train can still be stopped and still reports its brakes.

Decided (M9): every train, harness-dispatched or not, is commissioned once, at the very start, by picking its operating mode in the console. A new train has no mode selected. Until it is commissioned the train has no driver: with it selected, the console stays behind the sign-in view and the Driver role is refused. From the console:

1. Select the train in the console.
2. Pick **Automatic** to apply the default gains (Kp 400,000, Ki 8,000); the console goes to the driver at once. Or pick **Manual** (or sign in as Engineer) to set Kp and Ki in the engineer's pop-up.
3. The gains are fixed for that train's run. After the pop-up, the console hands back to the driver, in Manual, after 1.5 s, if the engineer is still signed in on that train.

Each train is commissioned once, separately. The Engineer role is refused on a train that is already commissioned.

So there is no harness-side way to commission a train yet. Setting `core.armed = True` directly skips the console and locks the role out, so the harness must not do it.

**`--auto-gain`, to add later.** `main.py --auto-gain` starts every train the standalone console or the bench spawns in Automatic with the default gains (`ConsoleBackend(auto_gain=True)`, applied in `add_train`). Harness-dispatched trains join through `TrainControllerProcess._follow_roster`, not `add_train`, so the flag does not reach them. To add it there: an `--auto-gain` option on `module_process.main()`, passed to `TrainControllerProcess` beside `engineer_gains`; on each train as it joins, set `core.state.manual = False` and commission it with `DEFAULT_KP` and `DEFAULT_KI` as `_play_engineer` does. The harness's launcher (`track_overflow.py`) would have to pass the option through.

## Errors

Every error derives from `TrainControllerError`, so one `except` catches them all. All are importable from `train_ctrl`.

| Exception | Raised by | When |
| --- | --- | --- |
| `DuplicateTrainError` | `add` | That ID already has a controller |
| `UnknownTrainError` | `get`, `remove`, `step_all` | No controller for that ID. Also a `KeyError` |
| `TrainControllerError` | `step_all` | A train in service has no inputs this tick |
| `InvalidInputError` | `step_all` | `dt` is not `TICK_S`; `time_s` is not a finite time of at least 0; a train is missing an `EVERY_TICK` key; or a value can't be read as its type, e.g. `authority_blocks: "abc"` or a `door_state` of the wrong length |

A failed `step_all` changes no train.

## Comparison with TrainModelFleet

The calls a harness makes look the same on both fleets, so one dispatch loop can drive both. Compared against `TrainModelFleet` on `development`.

| Member | `TrainModelFleet` | `TrainControllerFleet` |
| --- | --- | --- |
| `add` | `(train_id, line="", config=None, *, state=None)` | `(train_id, line="")` |
| `remove`, `get`, `ids`, `in`, `len`, iteration | Same | Same |
| `step_all` arguments | `(dt, Mapping[str, TrainModelInputs], *, override_passenger_brake=())` | `(dt, Mapping[str, dict], time_s)` |
| `step_all` returns | `dict[str, TrainModelOutputs]` | `dict[str, TrainModelCommands]` |
| Validates `dt` | Yes | Yes: must be `TICK_S` (0.1 s) |
| Missing-inputs error | `TrainModelFleetError` | `TrainControllerError` |
| `DuplicateTrainError`, `UnknownTrainError` | Its own module's classes | `train_ctrl.errors` |
| Selection and roster for a window | On the fleet, a `QObject` | On `ConsoleBackend`; the fleet is Qt-free |

The Train Model's exceptions are its own classes in `train_model/fleet.py` (`TrainModelFleetError`, derived from `TrainModelError`; its `UnknownTrainError` is also a `KeyError`), so the exception rows do differ. Not compared here: `TrainModelInputs` and `TrainModelOutputs`.

## Known issues

The controller infers failures from what the harness sends back, so three inputs must be faithful or it will stop a healthy train on the emergency brake.

| Failure inferred | Trigger | What the harness must send |
| --- | --- | --- |
| Brake | The command `echo_ticks` ago asked for the service brake, and this tick's `service_brake_state`, its report, is false (M4). The driver's unanswered press is dropped; they may press again, also under the e-brake | The service brake's real applied state, on the tick its report is due |
| Engine | A steady fall (R91, `REQUIREMENTS.md` §4): over 6 s, power commanded and no brake commanded or reported on every tick, and `actual_speed` falling by more than 0.05 m/s along a straight line, with the train not within 0.05 m/s of its target. From a stand, 2 s of power with no rise runs the differential test below, and a dead verdict latches it. Against the Train Model it flags a dead engine 5.2–5.9 s after it fails, and no healthy train with up to about 125 passengers on Green's grades (`BUGS.md` B3) | The real `actual_speed` every tick |
| Signal pickup | `commanded_speed` or `authority_blocks` arrives null: the Train Model could not read the Track Signal (Kevin Schillinger 2026-10-28). A valid 0 is never taken for one | Null only under a pickup failure |

The controller detects each resolution itself (M3, `REQUIREMENTS.md` §4); the harness has no call to clear a failure, and needs none. A brake failure resolves when a service brake the driver presses reads applied in its report; the press works under the e-brake, since the Train Model reports the service brake on its own. If the driver releases the e-brake with a brake failure latched and the train then moves 0.1 m/s either way, the controller engages the e-brake again ("rollback detected" or "runaway detected"). A signal pickup failure resolves on the first tick `commanded_speed` and `authority_blocks` both arrive non-null. An engine failure resolves by a differential test at a stand: with only an engine failure latched, releasing the e-brake starts it. With both brakes reported off, it sends full power, then 0 W, about 1 s each, and compares the acceleration `actual_speed` shows in the two halves; 0.2 m/s² more with power resolves it. The train may roll during it. A brake reported on abandons it, and the next release tests again; a dead engine is then held on the service brake, and tested again every 10 s while held. The failure latches the e-brake once, on detection; at a stand the driver may release it in either mode with the failure still latched, and `emergency_brake` then stays false.

`door_state` must be faithful too: an Automatic train leaves a station only once `door_state` reports both doors closed. If it never does, the train waits at the station.

Open issues:

- [x] **Two ticks between a command and its report.** Each module reads the others' outputs from the tick before (D017), so a command sent on one tick reaches the Train Model on the next and its report comes back the tick after. Fixed Oct 24: build the fleet with `echo_ticks=ECHO_TICKS` (2); the bench's default is 1. Without it, the brake-failure rule (M4) takes every service brake application for a failure, and the controller's own emergency brake coming back reads as a passenger pull.
- [x] **The passenger brake release.** Closed 2026-10-28: the Train Model holds a pull until `emergency_brake` goes from true to false (see Outputs; `OPEN_ISSUES.md` #25).
- [x] **Brake State on `claude/quirky-fermi-sickg4`.** That branch's harness edge sends `emergency_brake_state` and `service_brake_state` (M18; `common/harness/train_edges.py`, `51eca3b`).
- [x] **Emergency echo re-latched the brake.** Fixed Oct 21: a pull is an `emergency_brake_state` that turns on while the controller isn't commanding it, so last tick's brake echoed back, or a passenger latch still held, does not undo the driver's release (M2). The Train Model now clears its passenger latch when `emergency_brake` goes off (#25, closed). One consequence: a pull reported within a tick or two of a release, before the reported state has gone false, is not seen.
- [ ] **The bench breaks a harness fleet.** A train spawned from the bench is unknown to the harness, so the next `step_all` raises. The bench now refuses edits to a harness's trains, but not spawning. Open the console only.
- [x] **No harness commissioning.** Decided: by design (see Commissioning).
- [ ] **Exception classes differ from `TrainModelFleet`'s.** See the comparison above.
- [x] **Engine detection tripped on grades.** Fixed 2026-10-31: the steady-fall rule (R91) is ported (`OPEN_ISSUES.md` #28, `BUGS.md` B3). It still stops a train with more than about 125 passengers on Green's 5 % grade, which cannot climb it at all on the Train Model.

## Trying it

`Train-Ctrl_HW/harness_sim.py` is a stand-in central harness: it owns a fleet, spawns and removes trains on a schedule, and plays a minimal Train Model. Run it from `Train-Ctrl_HW`:

**It is for testing only.** The real central harness doesn't import or run it, and can ignore it entirely when integrating.

```
python harness_sim.py
```

The terminal prints the controller count at each change, and the console's train picker follows it.

| Time | Event | Controllers |
| --- | --- | --- |
| 0 s | `G-1` spawned | 1 |
| 5 s | `G-2` spawned | 2 |
| 10 s | `G-3` spawned | 3 |
| 30 s | `G-1` removed | 2 |

Every train gets the same inputs each tick, the full `EVERY_TICK` set at the 0.1 s step: 55 mph commanded, 20 blocks of authority, a 75 °F cabin, a GREEN signal ahead, and doors, lights and the service brake echoed from the last commands. It keeps its own clock, from 05:00:00, and passes it as `time_s`. Trains stay stopped until an engineer commissions each one from the console.

What the stand-in simplifies:

- Its physics is power into acceleration, its force capped at the traction cap (`MAX_FORCE_N`, 35.5 kN), and the two brake rates. There is no grade or resistance.
- It reports the emergency brake state as false always: it never makes a passenger pull, and does not echo the command.
- It answers every command on the next tick, not two ticks later as the real harness does.
- It reports the lights on before the first command, though a train spawns with them off (M8); doors, lights and the service brake echo the last commands after that.
- It sends no beacon, so no station stop happens under it.
- The cabin reads 75 °F whatever the thermostat says. The commanded speed is the only cap (M1), so trains settle at about 55.1 mph (since Oct 21; before, a 70 km/h cap held them at about 43.6 mph).
