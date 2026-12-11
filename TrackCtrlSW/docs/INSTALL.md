# Track Controller (Software): Installation and First Run

A short walk-through for running only the SW Track Controller on its own, with its test UI
standing in for the CTC Office, the Track Model and the clock. For the full detail see
`TrackCtrlSW/README.md`.

## What you need

- Windows 10 or 11 (the steps below use PowerShell).
- Python 3.12.
- The whole repository checkout, not just the `TrackCtrlSW` folder. The module reads the
  track layouts in `Track_layout/` and shares small helpers in `utils/` and `common/`.
- A display. For a machine with none, see "Check it without a screen".

## 1. Get the code

```powershell
git clone <repository URL> trains
cd trains
git checkout Track-Ctrl-SW
```

If you already have the repository, just `cd` into it.

## 2. Create the environment

The module needs only PySide6 (Qt for Python). Create a virtual environment inside
`TrackCtrlSW` and install it:

```powershell
cd TrackCtrlSW
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install PySide6
```

The version the module was tested with is 6.8.3 (`pip install PySide6==6.8.3`). The repository's
`requirements.txt` pins a newer one for the whole system. Either works to run, but the plan's
results are for 6.8.3.

To run the type checker as well, add `mypy`:

```powershell
.venv\Scripts\python -m pip install mypy
```

## 3. Run the module

Two separate programs, each in its own terminal, both from `TrackCtrlSW`.

Start the Track Controller window first:

```powershell
.venv\Scripts\python main.py
```

Then start the test UI, which connects to it by itself:

```powershell
.venv\Scripts\python test_main.py
```

The test UI plays the clock, the CTC Office and the Track Model. It waits and reconnects if
the controller is not up yet or restarts. To run the controller without listening for a test
UI, use `main.py --no-test-link`.

## 4. Get a line running

The module starts with both lines loaded (Green GTC-01 to 03 and Red RTC-01 to 03) and
**not ready**, so nothing is sent until every wayside has a program.

1. In the Track Controller window, pick a wayside on the **Program** tab.
2. Load the wayside's program from `programs/` at the repository root (for example
   `programs/green/green-1.plc` for GTC-01, `programs/red/red-1.plc` for RTC-01), press **RUN**,
   then **COMMIT**. There is no button to load all six at once. Under the harness,
   `--load-starters` does that (see "Under the full system").
3. Repeat for every wayside. The NOT READY header clears when the last one is committed.
4. In the test UI, occupy blocks, set suggestions, close a block or command a switch, and watch
   the signals, switches, crossings and track circuits change in the **View** tab.

## Check it without a screen

Run the automated suite, which needs no display:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.venv\Scripts\python -m unittest discover -s tests
```

It takes about four minutes and should end with `OK` (271 tests at the time of writing).
`main.py` also starts offscreen the same way, as a smoke test: no output means a clean start.

## Under the full system

To run the module with the others, use the central harness from the repository root instead
(`python track_overflow.py`). The harness starts this module itself, so do not also start
`main.py`. Add `--load-starters` to commit the six shared programs on both Track Controllers
at launch. See `common/harness/README.md` and `programs/README.md`.

## If something goes wrong

| Symptom | Likely cause and fix |
|---|---|
| The window never opens and Qt errors about a missing DLL or QML module | The venv's PySide6 is damaged. Delete `.venv` and redo step 2. The module adds the Qt DLL directory itself on Windows. |
| `ModuleNotFoundError: utils` (or `common`) | You are running from a copy of `TrackCtrlSW` alone. Use the full repository checkout. |
| Layout file not found | `Track_layout/green_line.json` and `red_line.json` are missing from the repository root. |
| The test UI says it is waiting | Start `main.py` first, and leave it running. Only one test UI can drive the controller at a time. |
| The window is cut off | The minimum window size is 1100 × 720. Make the screen or window larger. |
