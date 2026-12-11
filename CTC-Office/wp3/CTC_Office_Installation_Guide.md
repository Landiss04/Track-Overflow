# CTC Office — Installation and Start-up Guide

**Sub-system:** CTC Office · **Owner:** Landis Strohecker · **Date:** 2026-12-10
**Build:** branch `hw_pi_test`, commit `579ca43` or later

This guide installs and starts the CTC Office. There are three ways to run it:

| Option | When to use it | What you need |
|---|---|---|
| [A. As part of the whole system](#a-run-the-ctc-office-as-part-of-the-whole-system) | Normal use, demonstrations | The Track Overflow release ZIP (and the two Raspberry Pis, or simulated ones) |
| [B. On its own, with its test UI](#b-run-the-ctc-office-on-its-own-with-its-test-ui) | Trying the CTC alone, standing in for the Track Controller | The source code and Python |
| [C. Its automated tests](#c-run-the-ctc-office-tests) | Checking the build | The source code and Python |

---

## A. Run the CTC Office as part of the whole system

The CTC Office is one of the seven programs the Track Overflow executable starts. Its
window opens with the others.

1. **Install the release.**
   1. Copy the Track Overflow release ZIP to a Windows 10 or 11 PC.
   2. Right-click it, choose **Extract All**, and pick a folder such as **Documents**.
   3. Keep `track-overflow.exe`, `_internal` and `data` together in the extracted
      `track-overflow` folder. Nothing else needs installing: the release includes
      Python and its libraries.
2. **Connect the Raspberry Pis** for the hardware Track Controller and Train
   Controller, prepared as in the team's guide (`documents/installation-guide.md`,
   "Prepare the Raspberry Pis"). The CTC itself needs no Pi.
3. **Start the system.** Double-click `track-overflow.exe`, or for the demonstration
   start it from PowerShell in that folder:

   ```powershell
   .\track-overflow.exe --load-starters --engineer-gains 400000 8000 --schedule ".\data\presentation-demo.json"
   ```

   Wait until the main window shows **7 / 7 READY**. The CTC Office window is titled
   **CTC Office**, and its header reads **CTC Office — Dispatcher Console**. The
   simulation starts paused.
4. **Check the CTC is ready.** Its header shows the clock (05:00:00) and the mode:
   Automatic, Manual or Maintenance. If a line's waysides have no PLC program yet, a
   notice under the header names them; load the programs in the Track Controller
   windows. The CTC sends nothing to a line until every wayside on it is ready.
5. **Run it.**
   - **Automatic.** Choose **Automatic**, then **Load schedule** and open a schedule
     from `data` (for example `presentation-demo.json`), unless one was given at
     start. Press **Run**. Trains leave the yard at their times.
   - **Manual.**
     1. Choose **Manual**, then **Run**.
     2. In the Dispatch panel, pick the line, **New train**, and a station (or
        **Block** and a block number). Enter an arrival time in `HH:MM` if you want
        one.
     3. Press **Dispatch train**. Use **Queue stop** to add more stops to the same
        train.
   - **Maintenance.** Choose **Maintenance** to close or reopen blocks and to set
     switches.
   - **The clock.** **Run** / **Pause**, and **1×** / **10×**, are in the header.
6. **Stop.** Close the main Track Overflow window and confirm. Every module, the CTC
   included, shuts down with it.

---

## B. Run the CTC Office on its own, with its test UI

The CTC Office can run without the rest of the system. A second window, the **test
UI**, stands in for the Track Controller: it sends what the waysides would report,
such as their readiness, occupied blocks, switch, crossing and signal states.

### B.1 Install (once)

1. **Install Python 3.10 or later** (3.14 is what the team uses) from
   [python.org](https://www.python.org/downloads/). Tick **Add python.exe to PATH**.
   Check it in PowerShell:

   ```powershell
   python --version
   ```

2. **Get the code**, with Git:

   ```powershell
   git clone https://github.com/Landiss04/Track-Overflow.git
   cd Track-Overflow
   git checkout hw_pi_test
   ```

3. **Make a virtual environment and install the libraries** (PySide6 6.11.2):

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

   If PowerShell refuses to run `Activate.ps1`, run
   `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then try again.

### B.2 Start the CTC Office

From the `CTC-Office` folder, with the virtual environment active:

```powershell
cd CTC-Office
python -m ctc_ui
```

The dispatcher console opens. It loads both lines' layouts from
`TrackModel\green_line.json` and `TrackModel\red_line.json`.

### B.3 Start the test UI

In a **second** PowerShell window, also in `CTC-Office` with the environment active:

```powershell
python -m ctc_ui.test_ui
```

Its badge reads **Connected** once it finds the running CTC Office.

### B.4 Try it

1. **Report every wayside ready.** In the test UI, under **waysides**, add each
   wayside with **+ Add**, ready, and press **Send**. Until then the CTC refuses to
   dispatch on that line and names the waysides that are not ready.
2. **Run the clock and dispatch.** In the CTC window, press **Run**, choose
   **Manual**, and dispatch **New train** to a station. The Outputs panel of the test
   UI shows the suggested speed and authority the CTC sends.
3. **Move the train.** In the test UI, add the yard exit block as occupied (Green 63,
   Red 9) and **Send**: the CTC releases the train and shows it on the map. Add the
   next block on its route and **Send**, then remove the block behind and **Send**.
   The train moves on.
4. **Other things to try.**
   - **Close a block:** in **Maintenance**, close it.
   - **Set a switch:** in **Maintenance**, set it.
   - **Load a schedule:** in **Automatic**, load `..\utils\schedule_v4.json`.
   - **Report signals and crossings:** add signal aspects or crossing states in the
     test UI.
5. **Clock controls.** **Run** / **Pause** and **1×** / **10×** work from either
   window. Both show the one clock.

Only one CTC Office runs at a time; a second prints "A CTC Office is already running"
and exits. To check the module's input handling with no CTC window, run
`python ctc_ui/test_ui.py --standalone`.

---

## C. Run the CTC Office tests

From the repository root, with the virtual environment active:

```powershell
python -m pip install pytest
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest CTC-Office\tests -q
```

Expected: `457 passed` in about 3 minutes. No window opens.

To check the coding standard:

```powershell
python -m pip install flake8
cd CTC-Office
python -m flake8 --max-line-length 79 --max-doc-length 72 ctc ctc_ui tests tools
```

Expected: no output.

---

## Troubleshooting

| What you see | What it means | What to do |
|---|---|---|
| "A CTC Office is already running" | Another CTC Office window is open, possibly hidden | Close it, or end the other `python` process |
| The test UI says **Connecting…** or "not running" | No CTC Office is running, or it is still starting | Start the CTC Office first (B.2); the test UI retries by itself |
| Dispatch is refused: "Track Controller not ready" | A wayside on that line has not reported ready | Report it ready in the test UI (B.4), or load the PLC programs in the Track Controller windows (A) |
| A notice under the header says reports are staged | The clock is paused | Press **Run** |
| `ModuleNotFoundError: No module named 'PySide6'` | The virtual environment is not active, or the libraries are not installed | `.\.venv\Scripts\Activate.ps1`, then `python -m pip install -r requirements.txt` |
| The window is blank or very small | Display scaling on a high-DPI screen | The window scales itself; resize it, or set Windows display scaling to 100–150 % |
| The main window never reaches 7 / 7 READY (option A) | A Pi has an archive from another build | See "If something goes wrong" in `documents/installation-guide.md` |
