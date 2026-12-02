# Changes in other people's modules, waiting for an issue

**Status:** a running list for branch `hw_pi_test`. Nothing here has been posted. Pi-link code (`common/hw_link`) is the Pi-link owner's to decide and is not listed. When the branch is in a state that works well, open one issue per owner for each entry that is still wanted, in the style of `owner-issues.md`.

| # | Module and files | Commit | Owner (truth index) | Wanted? |
| --- | --- | --- | --- | --- |
| 1 | Track Controller window: `TrackCtrlHw/ui/TrackController.qml` | `1c66aea` | Harry Tye | Yes. Draft is Issue 5 in `owner-issues.md`. The redraw fell from 7.5 ms to 1.3 ms; the speed gain alone is not resolved by one run |
| 2 | Track Controller module: `TrackCtrlHw/track_ctrl_hw/controller.py` (`snapshot_part`) | `7ee74a1` | Harry Tye | No: the VIEW spread did not move the speed. Revert it before the merge (needs the Pi-link side reverted with it), then no issue |
| 3 | Shared harness window: `common/harness/window.py`, `common/harness/measure.py` | `10fc13a`, `52d88b2` | unassigned | Measurement tool only; `app.py` is no longer touched. Strip before the merge, or add to Issue 4 |

## 1. The closed PLC details dialog is rebuilt on every refresh

`TrackController.qml` bound the dialog's `program` to `tc.program` all the time. The dialog's Repeaters take a fresh array on every change, and `program` changes every tick (`scanTime`, `lastScan`), so the closed dialog rebuilt its rows on every window refresh. Now: `program: visible ? tc.program : ({})`, so it follows the module only while open.

Evidence (offscreen, software renderer, real QML window, Red waysides): `state.refresh()` 4.4 to 5.6 ms mean before, 0.7 to 1.1 ms after with the dialog closed; with the dialog open it is unchanged at about 5.6 ms. On the Pi system the same call cost 7.5 ms on the thread that answers the Pi's STEPs (host-side `HOST_VIEW_COST redraw_ms`), about 85% of the host's time per VIEW. Behaviour change: none visible; the dialog fills in when it opens. Undo: `git revert` the commit.

## 2. Track VIEW sent a wayside at a time

Adds `HwTrackController.snapshot_part(index)`, used by the Pi agent to send the Track VIEW as one wayside per reply. It measured no gain at 10x, so it is probably not wanted.

## 3. Harness window raised during the run

`HarnessWindow.raise_when_ready` raises the harness window every second for 30 s after ALL_READY, so the ticks and slips stay visible. Only `common/harness/measure.py` (the measurement tool) calls it.

## Measurement code still on the branch

Pi-link side, yours to keep or strip before the merge: `VIEW_COST` and `STEP_COST` in `common/hw_link/agent.py` (they change the agent hash, so the Pis need a reinstall to drop them), `HOST_VIEW_COST` in `common/hw_link/relay.py`, `common/hw_link/remote_track.py` and `common/hw_link/host.py`. `VIEW_INTERVAL_S` is back at 0.2 s.
