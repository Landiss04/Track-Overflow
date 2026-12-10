# Install and Run the Train Controller SW on Windows

**Module:** Train Controller SW · **Owner:** Jonathan Tsang · **Updated:** 2026-12-10 ·
**Build:** `hw_pi_test`

The Train Controller SW is the software train controller: its controller and its
console both run on the PC. It runs three ways:

- **A.** In the whole system, from the release package (no Python needed).
- **B.** On its own, from the source, with its test bench standing in for the rest
  of the system.
- **C.** In the whole system, from the source, with no Raspberry Pi connected.

The Train Controller HW module, which runs on a Raspberry Pi, has its own guide:
[train-controller-hw-installation-guide.md](train-controller-hw-installation-guide.md).

## What you need

| Item | For | Version |
|---|---|---|
| A 64-bit Windows 10 or 11 PC | A, B, C | — |
| The Track Overflow release ZIP | A | the build you are demonstrating |
| Git | B, C | any recent version |
| Python, from [python.org](https://www.python.org/downloads/windows/) or the Python install manager | B, C | 3.10 or later (tested with 3.14.3) |
| PySide6, installed by step B3 | B, C | 6.11 or later (tested with 6.11.2) |

Python packages go in a virtual environment in the repository, never in the system
Python (project rule, truth `conventions/toolchain.md`).

## A. In the whole system, from the release package

1. Follow [installation-guide.md](installation-guide.md) to extract the release and
   start `track-overflow.exe`. Wait for **7 / 7 READY**.
2. Dispatch a train from the CTC Office. The **first** train released is driven by
   the HW Train Controller; **every later train, on either line, opens in the
   SW Train Controller** window. When the HW train is retired at the yard, the next
   train released is HW again.
3. In the **SW Train Controller** window, select the train. A new train has no
   operating mode yet and nobody can drive it until its gains are set:
   - Pick **Automatic** to set the default gains (Kp 400,000, Ki 8,000) and hand
     the console to the driver; or
   - Pick **Manual** (or sign in as **Engineer**), enter Kp and Ki, and press
     **Set gains**. Negative or non-number values are refused.
4. Check: the header shows **GAINS SET**, and the train moves once the wayside
   gives it speed and authority.

To skip step 3 for every train, start the release with
`.\track-overflow.exe --engineer-gains 400000 8000`.

## B. On its own, from the source, with the test bench

### B1. Get the code (once)

```powershell
git clone https://github.com/Landiss04/Track-Overflow.git trains
cd trains
git switch hw_pi_test
```

### B2. Create the virtual environment (once)

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe --version
```

The version must be 3.10 or later. If `py` is not found, use the full path of the
Python you installed instead of `py -3`.

### B3. Install the packages (once)

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -c "import PySide6; print(PySide6.__version__)"
```

The second command must print 6.11 or later.

### B4. Check the install

```powershell
cd Train-Ctrl_HW
..\.venv\Scripts\python.exe main.py --check
```

It runs for about a minute with no window and must end with
`0 QML warnings, 0 behaviour problems`.

### B5. Start the test bench

```powershell
..\.venv\Scripts\python.exe main.py --test
```

The **Train Controller test bench** window opens. It stands in for the Track Model and Train Model
and injects failures; it has no cab controls.

### B6. Spawn a train on the SW console

1. On the bench, press **Spawn train** once (pick a **Line** first if you like). That train opens the **HW Train
   Controller** console (the first train is always HW).
2. Press **Spawn train** again. The second train opens the **SW Train Controller**
   console. Every further train also goes to the SW console.
3. In the SW console, select the second train and set its gains as in A3.
4. On the bench, pick the same train under **Editing train**, enter a
   **commanded_speed** (mph) and an **authority_blocks** above 0, and press
   **Send to controller**.
5. In the SW console, as the driver, turn the dial to a target speed in Manual,
   or pick Automatic. The **Your speed** tile rises.

`main.py --test --auto-gain` starts every spawned train in Automatic with the
default gains. The program ends when its last window is closed.

## C. In the whole system, from the source, with no Pi

From the repository root, with the virtual environment from B2 and B3:

```powershell
.\.venv\Scripts\python.exe track_overflow.py --test-pi process --load-starters --engineer-gains 400000 8000
```

`--test-pi process` runs both Raspberry Pi agents as local processes, so no board is
needed. Dispatch trains from the CTC Office; the second and later trains appear in
the SW Train Controller window, as in A2.

## Run the tests

From `Train-Ctrl_HW`:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
..\.venv\Scripts\python.exe -m pip install pytest
..\.venv\Scripts\python.exe -m pytest -q tests\test_engine_detection.py tests\test_harness_driven.py tests\test_window_scaling.py
```

Expect `73 passed`. The full procedure and results are in the
[SW test plan](test_plan_train_controller_sw.md).

## Troubleshooting

| What you see | What it means | What to do |
|---|---|---|
| `Python was not found; run without arguments to install from the Microsoft Store` | Windows' store alias answered, not Python | Install Python from python.org and use `py -3`, or turn off the alias in Settings > Apps > Advanced app settings > App execution aliases |
| `No module named PySide6` | The packages are not in the interpreter you ran | Use `.venv\Scripts\python.exe`, not `python`; redo B3 |
| The SW console is greyed and shows "Waiting for the engineer to set the control gains" | The train's gains are not set | Pick Automatic or Manual for that train (A3) |
| Only the HW console opens | Only one train is running; the first train is always HW | Spawn or dispatch a second train |
| The train does not move after the gains are set | No speed or authority from the wayside or the bench | Under the system, wait for the wayside; on the bench, send commanded_speed and authority_blocks above 0 with **Send to controller** (B6.4) |
| `--check` reports a behaviour problem | A rule is broken in this build | Report it with the line it printed; do not demonstrate this build |

## See also

- [Train-Ctrl_HW/README.md](../Train-Ctrl_HW/README.md): what each file does
- [Train-Ctrl_HW/REQUIREMENTS.md](../Train-Ctrl_HW/REQUIREMENTS.md): the rules
