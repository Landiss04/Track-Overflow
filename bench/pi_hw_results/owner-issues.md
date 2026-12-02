# Issue drafts for the module owners

**Status:** text to paste into GitHub issues, one per owner. Nothing has been posted. Branch `hw_pi_test`: https://github.com/Landiss04/Track-Overflow/tree/hw_pi_test. Every change here is its own commit and can be reverted alone. The fuller write-up, with the evidence, is `what-was-changed.md` (section 3) in this folder.

| Issue | Assignee | Commit |
| --- | --- | --- |
| 1. PLC channel A (TrackCtrlHw, the hardware Track Controller) | `brabosil3` | `1861469` |
| 2. Train Model redraw rate | Kevin Schillinger (pick him in the Assignees box; his GitHub login is not recorded here) | `7474cc4` |
| 3. CTC Office redraw interval | `Landiss04` | `b066cde` |
| 4. Shared harness and launcher code (optional) | whoever owns the harness; not assigned | `3929c46`, `bf21405` |
| 5. Track Controller window: PLC details dialog rebuilt while closed | `brabosil3` (as Issue 1; the truth index names Harry Tye as the Track Controller owner) | `1c66aea` |
| 6. Track Controller: `snapshot_part`, so the display VIEW can go a wayside at a time (only if kept) | `brabosil3` (as Issue 1) | `7ee74a1` |

The truth index names **Harry Tye** as the owner of the Track Controller module and leaves the CTC Office unassigned; the assignees above were chosen by the user. If Harry Tye should also be told about Issue 1, add him as a reviewer or mention him in the issue.

---

## Issue 1

**Title:** Review: PLC channel A as one expression per statement (TrackCtrlHw)

**Assignee:** `brabosil3`

**Body:**

Branch `hw_pi_test`, commit `1861469`. Files: `TrackCtrlHw/track_ctrl_hw/plc.py` and `TrackCtrlHw/tests/test_plc.py`. This is vital logic, so it needs the owner's decision before it goes near `development`.

**What changed.** Channel A's parse trees now run as one generated Python expression per statement, built with `eval`, instead of nested closures (one call per node):

```python
lambda v: ((v.get('A', False) and v.get('B', False)) or (not v.get('C', False)))
```

The logic is the same: AND and OR still stop early, XOR is `!=`, NOT is `not`, and an undefined name reads False. A tree too deep to compile falls back to the old nested form. Channel B, the compiler, the parser, the checksums and the checkpoint contents are unchanged. The agent hash changes (0a7cf856 to 8d1c457a) because it covers the core files.

**Why.** On the Track Pi at 10x the core step is 4.7 to 5.6 ms of a 10 ms slot and about 95% of it is the PLC interpreter. The Track Controller's reply was above the slot, so the system ran at 8.45x.

**Result.** Track Pi real, stress schedule, 600 s, 10x: 8.45x before, **9.94x, 9.49x (a run disturbed by host stalls) and 9.99x** after. Track Controller reply mean 10.2 ms to 8.6-8.9 ms.

**Evidence that the answers are the same.** 256,000 random-tree evaluations, 18,000 scans of the six real Red programs and 23,964 replayed scans differ in 0 cases. A new unit test covers 500 random trees and the fallback. All 118 tests in `TrackCtrlHw/tests` pass. **The Green programs are not covered.**

**Please decide**
1. Is `eval` of generated code allowed in vital logic? A version without `eval` is possible but gives up most of the saving.
2. Are channels A and B still diverse enough? A is still a recursive-descent tree with short-circuiting and B a postfix stack machine, but A is now compiled Python rather than closures. If the rule is that PLC programs are interpreted and never compiled to host code, this should be reverted.
3. Is the evidence enough, given it does not include the Green programs?

Details and the benchmark on the Pi: `bench/pi_hw_results/plc-channel-a-flat-proposal.md`. Undo: `git revert 1861469` and reinstall the Track bundle.

**Update, 2 Dec (both Pis real, stress schedule, 10x, 330 s).** With this change in the branch, the Track Pi's agent log now says where one STEP goes: 4.8 ms per STEP in total, of which the Track core step is 4.3 ms (about 90%); journal, checkpoint, request decode and the USB write together are about 0.15 ms. The core is steady (the slowest STEP in a group of 200 is 5.2 to 5.6 ms in most groups, about 8 ms in a few, and 55 ms in the first, at start-up), so the interpreter is still the biggest single part of the Pi's time. Best run so far: 9.68x. A further cut in the core step is the main thing left that is not harness overhead.

---

## Issue 2

**Title:** Review: Train Model redraw rate when the harness finds software rendering

**Assignee:** Kevin Schillinger

**Body:**

Branch `hw_pi_test`, commit `7474cc4`. Files: `TrainModel/train_model/module_process.py`, `TrainModel/tests/test_view_interval.py`, `TrainModel/CHANGELOG.md`.

**What changed.** When the harness finds Qt Quick rendering in software, it sets the environment variable `TRACK_OVERFLOW_LOW_FRAME_RATE` and the Train Model redraws 4 times a second (0.25 s) instead of 20. `VIEW_INTERVAL_S` is renamed `FULL_VIEW_INTERVAL_S` (still 0.05 s); new `LOW_VIEW_INTERVAL_S` and a function `view_interval_s()`. With hardware rendering nothing changes, and no step output changes.

**Why.** A 2026-11-04 run with software rendering at 20 redraws a second used every CPU core, which cannot hold a 10 ms tick at 10x.

**Please decide**
1. Is 0.25 s right? It is a placeholder and has not been measured on the target machine. At 10x a moving train changes about 100 times a second, so 4 a second may look jerky.
2. Is it acceptable for the module to read an environment variable set by the harness, or should it be an explicit option?
3. Is the rename fine? Nothing in the repository imported the old name; the changelog now records it.

Details: `bench/pi_hw_results/what-was-changed.md` section 3.3. Undo: `git revert 7474cc4` (the harness warning stays).

---

## Issue 3

**Title:** Review: CTC Office window redraw interval at 10x

**Assignee:** `Landiss04`

**Body:**

Branch `hw_pi_test`, commit `b066cde`. Files: `CTC-Office/ctc/module_process.py` and `CTC-Office/tests/test_module_process.py`.

**What changed.** A new constant `WINDOW_REFRESH_MS_AT_SPEEDUP = 1000`. While the clock is at 10x the window redraws at most once a second; at 1x it still redraws every 200 ms. Nothing else changed: the reply to a STEP, the outputs and the schedule logic are the same.

**Why.** At 10x with the stress schedule (14 Green trains, 4 Red) the CTC Office's reply to a STEP is 4.5 ms at the median but p99 25 to 48 ms, with hundreds of stalls of 50 to 190 ms in 600 s. The window refresh (about 27 ms each, five times a second) is 25% of the process's busy time and behind 95 of the 170 stalls longer than 30 ms.

**Result.** All simulated, 40 s, alternated: 9.78x and 9.86x became 10.00x and 10.00x; CTC reply p99 about 40 ms became 13-17 ms. With the Track Pi real the speed did not change (the Track Controller sets the pace there), but the CTC tail is smaller.

**Please decide**
1. Is a window that shows data up to 1 s old at 10x acceptable? (A UI decision.)
2. Larger fixes were measured but not applied; see `bench/pi_hw_results/ctc-office-tail.md`: make the refresh itself cheaper (the cost is in the slots behind `stateChanged` and `clockChanged`), refresh less when no one is looking, and cache the route search (about 40% of the busy time, the source of 90-125 ms step stalls).

Undo: `git revert b066cde`, or set the constant equal to `WINDOW_REFRESH_MS`.

---

## Issue 4 (optional)

**Title:** Review: launcher core pinning and the software-rendering warning

**Assignee:** none; whoever owns the harness and launcher.

**Body:**

Branch `hw_pi_test`, commits `3929c46` and `bf21405`.

- `3929c46`: `track_overflow.py` and `utils/process_cores.py`. Pins the harness off the last cores and each Pi link process onto them. `TRACK_OVERFLOW_NO_PIN=1` turns it off; with fewer than four cores nothing is pinned. The Windows path was tested only against a stub.
- `bf21405`: `common/harness/app.py` and `utils/render_check.py`. At startup, warns when Qt Quick renders in software and sets `TRACK_OVERFLOW_LOW_FRAME_RATE` for the modules it starts (the variable Issue 2 reads).

Neither has been run on the target machine. Please say whether the pinning should stay on by default. Details: `bench/pi_hw_results/what-was-changed.md` section 3.4.

---

## Issue 5

**Title:** Review: Track Controller PLC details dialog follows the module only while open (TrackCtrlHw window)

**Assignee:** `brabosil3` (as Issue 1). The truth index names Harry Tye as the Track Controller owner; add him as a reviewer if he should decide.

**Body:**

Branch `hw_pi_test`, commit `1c66aea`. File: `TrackCtrlHw/ui/TrackController.qml` (one binding).

**What changed.** The PLC details dialog was bound to the module's program details all the time:

```qml
program: tc.program                       // before
program: visible ? tc.program : ({})      // after
```

**Why.** `tc.program` changes on every tick (`scanTime` and `lastScan` are in it), and `PlcDetailsDialog.qml` builds its rows with `Repeater { model: [ ...array literal... ] }`, so QML made a fresh array and rebuilt the rows on every window refresh, even with the dialog closed. On the system with both Pis the window refresh runs on the thread that answers the Pi's STEPs, and at 10x a tick is 10 ms.

**Evidence**
- Offscreen, software renderer, the real window and the Red waysides: `state.refresh()` took 4.4 to 5.6 ms (mean) before and 0.7 to 1.1 ms after with the dialog closed. Holding the PLC details constant gave the same drop, and removing the tables or the diagram gave none. With the dialog open it is still about 5.6 ms.
- On the system with both Pis (timing `refresh()` in the Track Controller host process): 7.5 ms mean, 9 to 17 ms slowest, before; **1.3 ms mean, 1.4 to 4 ms slowest**, after. It runs once per Track VIEW (every 0.2 s of wall clock).
- Effect on the run: Track Controller reply p95 went from 15 to 16 ms to 11.5 ms, and the harness round trip p95 from 17.5 ms to 12.5 ms. The speed itself (9.20x) is inside the run-to-run spread of identical code (8.77x to 9.43x), so the gain in speed from this change alone is not shown.
- Opening the dialog shows the program (file name checked offscreen). All 117 tests in `TrackCtrlHw/tests` pass; none of them exercise this QML.

**Please check**
1. The dialog fills in when it opens, so for one frame it can show placeholders. Is that acceptable?
2. The Last report dialog binds `tc.report`, a model that updates in place, so I did not change it. I only read that binding and did not measure it.

Undo: `git revert 1c66aea`. No Pi bundle change is involved.

---

## Issue 6 (only if the change is kept at the merge)

**Title:** Review: Track Controller `snapshot_part`, so the display VIEW can go a wayside at a time (TrackCtrlHw)

**Assignee:** `brabosil3` (as Issue 1). The truth index names Harry Tye as the Track Controller owner; add him as a reviewer if he should decide.

**Body:**

Branch `hw_pi_test`, commit `7ee74a1`. The part in the Track Controller module is 16 lines in `TrackCtrlHw/track_ctrl_hw/controller.py`; the rest of the commit is Pi-link code (`common/hw_link/agent.py`, `cores.py`, `host.py`, `remote_track.py` and a new test file) and is not asked about here.

**What changed.** A new method, read-only and with no side effects:

```python
def snapshot_part(self, index: int) -> TrackControllerSnapshot:
    """``snapshot()`` holding only wayside ``index``."""
```

It returns the same snapshot as `snapshot()` (same line, time, ticks, ready and not-ready fields) but with only the wayside at `index`. Nothing in the controller's behaviour, state, scan or outputs changes.

**Why.** The Pi sends the Track Controller window a display snapshot (a VIEW) every 0.2 s. All three waysides in one VIEW are about 41 KB, which takes the Pi about 4 ms to build and pack. The Pi does that after a STEP reply, and the next STEP can arrive while it does, so one tick in 20 can be delayed. Sending one wayside per reply gives three parts of about 14 KB, each about 1.4 ms. Every wayside still refreshes every 0.2 s (K6); the window sees the new snapshot once the last part is in. A part lost on the link leaves that wayside one VIEW old, not missing.

**Evidence, and what is not shown.**
- Measured on the Track Pi with the spread in (both Pis real, stress schedule, 10x): one VIEW part takes 1.3 to 1.4 ms to build, pack and encode, and the USB write is 0.02 ms.
- **No speed gain has been measured.** 9.42x with the spread against 9.43x for the full VIEW, when run-to-run spread on identical code is about 8.77x to 9.68x. A small gain could be hidden in that; it has not been shown, and no clean A/B (the same run with the spread reverted, repeated) has been done.
- Pi-link tests: 4 new tests in `common/hw_link/tests/test_view_parts.py` (the parts cover the snapshot; one part per reply at the same rate; the host assembles the parts into the full snapshot; a lost part leaves that wayside one VIEW old). The `TrackCtrlHw` tests (117) are unaffected.

**Please decide**
1. Is a second way to snapshot the controller acceptable? `snapshot_part` copies the metadata construction of `snapshot()`, so a new field in `TrackControllerSnapshot` has to be added in both. If you would rather have one builder with an optional wayside index, say so.
2. If it is not wanted, say so: it has no measured gain, and the answer to this issue can simply be "revert".

Undo: `git revert 7ee74a1` removes the Track Controller method and the Pi-link side together. Later edits to the same lines in `host.py` and `agent.py` may need a manual merge; I have not tried it. Reinstall both Pi bundles afterwards.

