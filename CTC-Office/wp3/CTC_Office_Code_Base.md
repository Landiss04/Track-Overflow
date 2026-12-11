# CTC Office — Code Base

**Sub-system:** CTC Office · **Owner:** Landis Strohecker · **Date:** 2026-12-10

This document says where the CTC Office's code is, how it follows the team's coding
standard, and how it documents itself. It answers the WP3 individual Code Base items:
1.1 Follow Coding Standards, 1.2 Self Documenting, and 1.3 Turned In.

---

## 1. Turned in

| | |
|---|---|
| Repository | https://github.com/Landiss04/Track-Overflow |
| Branch | `hw_pi_test` (the team's working branch for the final submission) |
| Commit | `579ca43` (2026-12-10), plus the coding-standard changes of 2026-12-10 described in §2.3 |
| Folder | `CTC-Office/` |
| Release | The CTC is built into the team's single executable, `track-overflow.exe`, started with `--module ctc-office` by the harness (`track_overflow.py`) |

### 1.1 What is in it

| Path | Files | Lines | What it is |
|---|---|---|---|
| `ctc/` | 13 Python | 5,871 | The CTC module, with no GUI: orders and dispatch (`model.py`), routing and authority (`routing.py`), following trains from occupancy (`tracking.py`), automatic dispatch (`scheduler.py`), schedule and layout loading (`schedule.py`, `track_layout.py`), the module contract (`interface.py`), wire format (`wire.py`), the process the harness runs (`module_process.py`) and the links to the test UI (`link.py`, `socket_link.py`, `actions.py`) |
| `ctc_ui/` | 10 Python | 2,996 | The dispatcher console's back end: the host object every panel uses (`ctc_host.py`), the track map model (`track_map.py`), display units and formats (`display.py`), the clocks (`sim_clock.py`, `clock_link.py`, `harness_clock.py`), the test UI (`test_harness.py`, `test_ui.py`) and the entry point (`__main__.py`) |
| `ctc_ui/ui/` | 26 QML | 4,671 | The console: `Main.qml`, three views (Automatic, Manual, Maintenance), 14 panels and 5 components. Shared components come from the team library `ui/`. |
| `tests/` | 28 Python | 9,463 | 457 automated tests (see the Test Plan) |
| `tools/schedule_to_json.py` | 1 | — | Converts the course's schedule spreadsheet to the JSON the CTC loads |
| `CHANGELOG.md` | — | — | Every change since integration, with its reason and who decided it |
| `ctc_ui/README.md` | — | — | How to run the console and the test UI, and how each panel works |
| `wp3/` | — | — | These WP3 documents |

### 1.2 Design in one paragraph

The module (`ctc/`) knows nothing of Qt. Each simulation step it takes the Track
Controller's and Track Model's reports and returns its outputs: suggestions,
closures, switch commands and route requests, and trains to release and retire. The
dispatcher acts on it through the methods of the `CtcOffice` protocol
(`ctc/interface.py`). The console (`ctc_ui/`) holds the one live module. It shows it
through `CtcHost`, the object every QML panel binds to, and serves it to the test UI
over a local socket. Under the central harness the same module runs in its own
process (`ctc/module_process.py`), stepped once per tick.

---

## 2. Follows the coding standard

The standard is the team's `documents/PYTHON_STYLE_GUIDE.md` (PEP 8 adapted). The
CTC also follows the team's naming and unit conventions on the `truth` branch.

### 2.1 How each rule is met

| Rule (style guide section) | In the CTC |
|---|---|
| §1 Lines at most 79 characters; docstrings and comments at most 72 | Checked by flake8: `--max-line-length 79 --max-doc-length 72`; clean (§2.2) |
| §1 Imports grouped: standard library, third party, project; `__all__` after the module docstring | Throughout; e.g. `ctc/module_process.py` |
| §2 Triple-quoted docstrings use `"""` | Throughout |
| §4 A docstring for every public class, function and method | 285 of 328 public definitions (86.9 %). The other 43: 35 are `link.py` and `socket_link.py` methods implementing the `CtcOffice` protocol, documented once on the protocol in `interface.py`; 8 are small helpers nested in documented functions |
| §5 Naming: `CapWords` classes, `lower_case` functions, `UPPER_CASE` constants, leading `_` for internals, exceptions end in `Error` | e.g. `StubCtcOffice`, `TrackGraph`, `keep_gap()`, `STOP_REACTION_S`, `_suggested_speed_mps()`, `InvalidInputError`, `UnsafeActionError` |
| §5 Qt's own camelCase for QML-facing properties and slots | `CtcHost.dispatchTrain`, `stopQueues`: required by QML, marked `# noqa: N802` |
| §6 `is None`, specific exceptions, no bare `except`, `with` for files | Throughout; every dispatcher error is a `CtcError` subclass |
| §7 Type annotations on public functions; frozen dataclasses for data | Every public function is annotated (`from __future__ import annotations`). Interface records are `@dataclass(frozen=True, slots=True)`. |
| §8 Units in names | `suggested_speed_mps`, `length_m`, `arrival_s`, `speed_limit_kmh`, `FULL_TRAIN_MASS_KG`. Backend values are SI; mph and ft appear only in `ctc_ui/display.py` |
| §8 Tick functions take `dt` explicitly | `StubCtcOffice.step(dt, inputs, sim_time_s)` |
| §8 State as `Enum` or a closed set | Statuses are named constants (`ctc/scheduler.py`: `QUEUED`, `HELD`, `EN_ROUTE` and others); positions and aspects are `Literal` types |

### 2.2 Checked

```
cd CTC-Office
python -m flake8 --max-line-length 79 --max-doc-length 72 ctc ctc_ui tests tools
```

Result on 2026-12-10: no findings (flake8 7.4.1, pycodestyle 2.15.0, pyflakes 4.0.1).

### 2.3 What was corrected for WP3

Before the 2026-12-10 review, flake8 reported 96 findings:

- 91 comment or docstring lines over 72 characters;
- one code line over 79 characters;
- one unused import;
- three blank-line or indentation slips.

All were fixed, with no change in behaviour:

- **Long lines:** the paragraphs were re-flowed to 72 columns.
- **Docstrings:** 41 one-line docstrings were added to the console's Qt properties
  and slots and to four data classes.
- **Check:** the whole test suite passes before and after (457 tests, Test Plan §7).

---

## 3. Self-documenting

- **Every module starts with a docstring** that says what it does and the rules it
  follows: all 23 Python modules in `ctc/` and `ctc_ui/`. For example,
  `ctc/scheduler.py` opens with the schedule rules: stops in the file's order, two-way
  zones, passing sidings, and the yard.
- **Rules cite their source.** A rule that came from a decision says whose and when,
  for example "(Landis 2026-11-12)". The truth entry it implements is named too, for
  example ``(``suggested-speed``)``, ``exclusive-authority``. A reader can find why a
  rule exists without asking.
- **Names say what things are,** with units: `_too_soon_after`, `locking_blocks`,
  `_slowed_from(distance, weighted, target, own_braking)`, `WRONG_WAY_COST`.
- **Constants carry a `#:` comment** with their meaning and origin, for example
  `STOP_REACTION_S` and `LOOP_LIMITS` (`ctc/model.py`, `ctc/scheduler.py`).
- **Tests read as specifications.** A test name is a sentence about behaviour, and its
  comment gives the scenario, for example
  `test_a_stop_it_cannot_stop_for_is_refused_and_never_overrun` and
  `test_the_train_in_front_claims_first`.
- **Every change is recorded** in `CTC-Office/CHANGELOG.md`: what changed, why, who
  decided it, and the tests.
- **The console's README** (`ctc_ui/README.md`) describes every panel and what it does,
  the test UI, the clock link, and running under the harness.
- **Design:** `documents/sdd/ctc_office.md` (the SDD) has the use cases (UC-01 to
  UC-25), sequence and class diagrams, and the requirement traceability.
