# Train Controller SW and Train Controller HW

This folder holds two modules that share one controller core:

| Module | Owner | Where the controller runs | Where the console runs |
|---|---|---|---|
| **Train Controller SW** | Jonathan Tsang | The PC | The PC |
| **Train Controller HW** | Ivan Zheng | A Raspberry Pi 5, linked to the PC by USB | The PC |

They take the same inputs and send the same outputs (truth D021). Their consoles
look the same; the title says "SW Train Controller" or "HW Train Controller".
**One train at a time is HW, on either line:** the first train released is HW,
every other train is SW, and when the HW train retires the next one released is HW
([REQUIREMENTS.md](REQUIREMENTS.md) M13).

## Work Package 3 deliverables

Each module has its own copy of each individual deliverable.

| Rubric item | Train Controller SW (Jonathan) | Train Controller HW (Ivan) |
|---|---|---|
| Test plan (IEEE 829), executed | [test_plan_train_controller_sw.md](../documents/test_plan_train_controller_sw.md) | [test_plan_train_controller_hw.md](../documents/test_plan_train_controller_hw.md) |
| Installation manual | [train-controller-sw-installation-guide.md](../documents/train-controller-sw-installation-guide.md) | [train-controller-hw-installation-guide.md](../documents/train-controller-hw-installation-guide.md) |
| Code base | This folder, the files marked SW or Core below | This folder (Core), plus `common/hw_link/` |
| Did the sub-system work? | Requirements and status: [REQUIREMENTS.md](REQUIREMENTS.md) §2; results: the SW test plan | Same requirements; results: the HW test plan, including the real-Pi runs |
| Defects | Jira SCRUM-93, 177, 228 to 244 | Jira SCRUM-87, 88, 147, 148, 185, 187, 188, 200, 203, 245 to 254 |

## Files

| Path | Module | What it is |
|---|---|---|
| `train_ctrl/control.py` | Core | The PI speed law and the safety path, per train |
| `train_ctrl/vital.py` | Core | The vital power command: three calculations, voted 2 out of 3 |
| `train_ctrl/fleet.py` | Core | One controller per running train, by train ID |
| `train_ctrl/state.py` | Core | Per-train state, and the commands sent to the Train Model |
| `train_ctrl/inputs.py` | Core | Reads and checks the Train Model's signals before any state changes |
| `train_ctrl/constants.py`, `units.py`, `errors.py` | Core | Rates and thresholds; unit conversions; errors |
| `train_ctrl/bench.py`, `bench_sim.py` | Core | The test bench and what it simulates |
| `train_ctrl/console_theme.py` | Core | The console's design tokens |
| `train_ctrl/backend.py` | SW and HW, on the PC | The Qt bridge: one snapshot to the console, one slot per action |
| `train_ctrl/app.py` | SW and HW, on the PC | Opens the console, or the bench and its consoles |
| `train_ctrl/module_process.py` | SW and HW, on the PC | The process the central harness starts |
| `ui_parts/` | SW and HW, on the PC | The console and bench windows (QML) |
| `main.py` | SW and HW | Start-up: `--test` (bench), `--check` (self-check), `--auto-gain` |
| `check.py` | SW and HW | The self-check: every rule in REQUIREMENTS.md, offscreen |
| `tests/test_engine_detection.py`, `test_harness_driven.py`, `test_window_scaling.py` | SW and HW | The module's unit tests (73) |
| `../common/hw_link/` | HW only | The Pi link: `agent.py` on the Pi; `host.py`, `relay.py`, `remote_train.py`, `transport.py` on the PC; `provision.py` builds the Pi bundle |

"Core" files run on the PC for SW and on the Pi for HW; they go into the Pi bundle,
so changing any of them changes the Pi's agent hash and needs a new bundle.

Not part of either module: `test_ui.py`, `ui/TestMain.qml`, `pytest.ini`, the other
files in `tests/`, the Markdown files in `docs/`, and `pics/` are copies of Train Model files from
the Release 1.0 merge (2026-11-13).

## Run

From this folder, with the repository's virtual environment (see the installation
guides):

```powershell
..\.venv\Scripts\python.exe main.py --test     # the test bench; the first train opens HW, the rest SW
..\.venv\Scripts\python.exe main.py --check    # the self-check: must end "0 behaviour problems"
..\.venv\Scripts\python.exe main.py            # one console on its own
```

In the whole system the central harness starts both modules: see
[documents/installation-guide.md](../documents/installation-guide.md).

## Code standard

The team's [Python style guide](../documents/PYTHON_STYLE_GUIDE.md) (PEP 8, code lines
at most 79 characters, docstrings and comments at most 72).

- `python -m flake8 --max-line-length 79 --max-doc-length 72 train_ctrl main.py check.py`,
  2026-12-10: 2 findings, both W505 (docstring line 73 and 76 characters) in
  `train_ctrl/bench.py`. Left on purpose: `bench.py` is in the Pi bundle, and
  rewrapping them would change the agent hash recorded in the HW test plan.
- Every public class and function in `train_ctrl/` has a docstring (checked
  2026-12-10).
- Each rule's reason is in [REQUIREMENTS.md](REQUIREMENTS.md); each change is in
  [CHANGELOG.md](CHANGELOG.md); fixed bugs are in [BUGS.md](BUGS.md).
