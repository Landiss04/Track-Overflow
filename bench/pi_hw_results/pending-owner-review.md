# Changes in other people's modules, waiting for an issue

**Status:** a running list for branch `hw_pi_test`. Nothing here has been posted. Pi-link code (`common/hw_link`) is the Pi-link owner's to decide and is not listed. When the branch is in a state that works well, open one issue per owner for each entry that is still wanted, in the style of `owner-issues.md`.

| # | Module and files | Commit | Owner (truth index) | Wanted? |
| --- | --- | --- | --- | --- |
| 1 | Track Controller window: `TrackCtrlHw/ui/TrackController.qml` | `1c66aea` | Harry Tye | Yes. Draft is Issue 5 in `owner-issues.md`. The redraw fell from 7.5 ms to 1.3 ms; the speed gain alone is not resolved by one run |
| 2 | Track Controller module: `TrackCtrlHw/track_ctrl_hw/controller.py` (`snapshot_part`) | `7ee74a1` | Harry Tye | Ignored (decided 7 Dec): left in, no revert, no further issue. Posted as #68 and closed with the owner's "NO"; see section 2 |
| 3 | Shared harness window: `common/harness/window.py`, `common/harness/measure.py` | `10fc13a`, `52d88b2` | unassigned | Measurement tool only; `app.py` is no longer touched. Strip before the merge, or add to Issue 4 |
| 4 | The hardware Track Controller loads only the waysides it drives: `common/harness/wayside_mask.py` (`driven_by`, `SyncCheck.compare`), `common/harness/app.py`, `common/harness/measure.py` | this branch, see `git log` | Harry Tye (the owner's own request in #69) | Yes if it measures well; see section 4 |

## 1. The closed PLC details dialog is rebuilt on every refresh

`TrackController.qml` bound the dialog's `program` to `tc.program` all the time. The dialog's Repeaters take a fresh array on every change, and `program` changes every tick (`scanTime`, `lastScan`), so the closed dialog rebuilt its rows on every window refresh. Now: `program: visible ? tc.program : ({})`, so it follows the module only while open.

Evidence (offscreen, software renderer, real QML window, Red waysides): `state.refresh()` 4.4 to 5.6 ms mean before, 0.7 to 1.1 ms after with the dialog closed; with the dialog open it is unchanged at about 5.6 ms. On the Pi system the same call cost 7.5 ms on the thread that answers the Pi's STEPs (host-side `HOST_VIEW_COST redraw_ms`), about 85% of the host's time per VIEW. Behaviour change: none visible; the dialog fills in when it opens. Undo: `git revert` the commit.

## 2. Track VIEW sent a wayside at a time

Adds `HwTrackController.snapshot_part(index)`, used by the Pi agent to send the Track VIEW as one wayside per reply (3 parts of about 14 KB, each about 1.4 ms on the Pi, instead of one 41 KB VIEW of about 4 ms).

**Decision (7 Dec): ignore it.** From testing it has no real benefit and no downside, so it stays in and is not reverted. It was posted as #68 (the Issue 6 draft in `owner-issues.md`), where the owner answered "NO. VERY VERY BAD DID NOT LIKE" (4 Dec, no reason given) and it was closed on 7 Dec. The branch `Track-Ctrl-SW` also carries `snapshot_part`, through its merge of `hw_pi_test`.

**Measured:** no gain: 9.42x against 9.43x for the full VIEW, with run-to-run spread on identical code of about 8.77x to 9.68x. No clean A/B (the same run with the spread reverted, repeated) was done. Nothing was seen to hurt.

**What keeping it means:** a change in the Track Controller owner's `controller.py` (reviewed in #68, answer "NO", closed); extra part-assembly code in `common/hw_link/remote_track.py`; and a lost part leaves that wayside one VIEW old (tested in `common/hw_link/tests/test_view_parts.py`).

## 3. Harness window raised during the run

`HarnessWindow.raise_when_ready` raises the harness window every second for 30 s after ALL_READY, so the ticks and slips stay visible. Only `common/harness/measure.py` (the measurement tool) calls it.

## Measurement code still on the branch

Pi-link side, yours to keep or strip before the merge: `VIEW_COST` and `STEP_COST` in `common/hw_link/agent.py` (they change the agent hash, so the Pis need a reinstall to drop them), `HOST_VIEW_COST` in `common/hw_link/relay.py`, `common/hw_link/remote_track.py` and `common/hw_link/host.py`. `VIEW_INTERVAL_S` is back at 0.2 s.

## 4. The hardware Track Controller loads only the waysides it drives

Asked for by the owner in #69 ("Only step the waysides HW is assigned to"). The harness gives the HW host process `--waysides` with the names it drives, from the assignment (`driven_by` in `wayside_mask.py`), in `app.py` and `measure.py`. The host (`common/hw_link/host.py`, Pi-link) loads only those starters. `SyncCheck.compare` skips a wayside the HW neither drives nor reports, so no "not loaded" mismatch is raised for it; one the HW drives and has not loaded is still reported.

**What it costs:** the SW and HW comparison covers only the waysides HW drives (the SW controller's own waysides are no longer cross-checked), and the Track HW window lists only those waysides. **Why:** six waysides on the Pi cost 7.7 ms a STEP against about 4.8 ms for three, and the run was 6.4x against 9.7x. Estimate before it was built: about 9.9x, range 8.8x to 10x. Undo: `git revert` the commit.


## 5. CTC Office: map hover test skips blocks the pointer is not near

`TrackMapModel.blockAt` (`CTC-Office/ctc_ui/track_map.py`) runs on every mouse event over the track map (`TrackMap.qml`, `updateHover`), on the GUI thread, and measured the distance to all 226 drawn blocks each time. It now keeps each block's bounding box (built once in `__init__`) and skips a block whose box, widened by the tolerance, does not contain the point. The answer is the same: `test_block_at_matches_a_full_scan` compares it with a full scan over a grid at two tolerances, and `test_block_at_measures_only_nearby_pieces` (fails on the old code: 226 distance calls, limit 56) checks the work done.

**Measured** (a Linux container, random points, 2,000 calls): 0.184 ms per call before, 0.023 ms after; at 2 kHz that is about 37% of one core before and 5% after. Not measured: on Windows, or the effect on the system run's speed with a moving mouse. The cause of the speed drop is a hypothesis from reading code (CTC Office stalls of 52 to 66 ms in the mouse run).

**Status:** committed on `hw_pi_test` (a test branch). **To do: post a review issue to the CTC Office owner (`Landiss04`, as in `owner-issues.md`) later; the user decides when.** Not posted. Undo: `git revert` the commit.

## 6. Track Model: the block table is rebuilt only when its rows change

`TrackModelState` (`Track_layout/track_model/state.py`) emitted `changed` on every window refresh (every 100 ms while steps arrive), which re-bound all 150 block rows of the table (13 cells each) on the GUI thread, the one that answers the harness's steps. It now builds the rows on each refresh, keeps the last list, and emits a new `blockRowsChanged` only when the list differs; `blockRows` notifies on that. Nothing else changed: `changed` still fires as before for everything else, and the filter, line and selection changes still signal the table. The QML is unchanged.

**Tests** (`Track_layout/tests/test_block_rows_signal.py`, written first, all three failed on the old code with no `blockRowsChanged`): an unchanged refresh stays quiet, a train entering a block signals once, the filter and the line signal. The Track Model suite: 319 passed.

**Measured** (Linux container, software rendering, a refresh with no train moving, 40 refreshes): 8.6 ms before, 1.2 ms after. The table was about 7.5 of the 8.6 ms (with the table emptied by a filter: 1.1 ms). Not measured: Windows; how often the rows really change in the stress run (a refresh that changes a row still costs about the old 8 ms); any effect on the system run's speed.

**Status:** committed on `hw_pi_test` (a test branch), not posted. To do later: a review issue to the Track Model owner. Undo: `git revert` the commit.

## 7. Shared DataTable: rows are hidden, not dropped, when the row count falls

`ui/DataTable.qml` (shared by the CTC Office, both Track Controllers, the harness window and the Track Model) built its rows with a `Repeater` over the row count. A `Repeater` over a plain count rebuilds every row whenever the count changes, in either direction. Switching the Track Model between Green (150 rows) and Red (76) therefore re-created every row (a button with 13 text cells each) on the GUI thread, the thread that also answers the harness's steps. The table now keeps a `capacity`, the most rows it has had, as the Repeater's count; a row past the current length is `visible: false`, not destroyed. A table whose count only grows behaves as before (it rebuilds when it grows). **A table that shrinks keeps the extra rows in memory** (hidden); the first time it reaches a new maximum it still pays the full build.

**Tests** (`Track_layout/tests/qml_data_table_rows.py`, run in a process of their own by `test_data_table_rows.py`, because the other tests start a `QCoreApplication`): the visible rows match the rows given; a shorter table keeps the same row widgets and a longer one brings them back; growth past the old maximum shows every row. The wrapper test fails against the old `DataTable.qml` and passes with the change. Suites run: Track Model 320 passed; Track Controller HW 128 passed; CTC Office 353 run, 1 failed (`test_sim_clock.test_runs_in_real_time`, a timing test that passes 3 of 3 when run alone). A harness test (`test_bench_tools::test_per_module_writes_one_aligned_row_per_tick`) fails the same way with the old DataTable. **Not run:** the rest of `common/harness/tests` and the other modules' suites.

**Measured** (`bench/tools/uicost_trackmodel.py`, Linux container, software rendering, median per switch over 30): a Track Model line switch 512 ms before, 26 ms after (about 20x); the same with the window never shown. Windows timings, and the effect on the system run's speed, are not measured. The cause of the Track Model's 338 ms and 402 ms stalls in the mouse runs is a hypothesis; they were seen while you switched tabs and lines.

**Status:** committed on `hw_pi_test` (a test branch), not posted. To do later: a review issue to the owners of the shared UI components. Undo: `git revert` the commit.

## 8. Track Controller window titles say which controller it is

`TrackCtrlHw/ui/Main.qml:12` was titled "CTC / Train System — Track Controller" and `TrackCtrlSW/ui/Main.qml:18` "Track Controller — " plus the selected controller (for example "Track Controller — GTC-01"). With both Track Controllers on both lines, the taskbar could not tell them apart. They are now "HW Track Controller" and "SW Track Controller". **The software title no longer shows the selected controller (GTC-01 and so on).** The change was asked for by the user on 8 Dec and made on this branch; it is also in the owners' issues #70 (HW, `brabosil3`) and #73 (SW, `h-tye`), which asked the owners to make it and can be closed or updated to point at the commit.

**Tests** (`TrackCtrlHw/tests/test_window_title.py`, `TrackCtrlSW/tests/test_window_title.py`; written first, both failed on the old titles): each reads its `ui/Main.qml` and checks the first `title:` line. They test the source text, not the opened window. Suites: Track Controller HW 129 passed; Track Controller SW 269 passed.

**Status:** committed on `hw_pi_test` (a test branch). Undo: `git revert` the commit.
