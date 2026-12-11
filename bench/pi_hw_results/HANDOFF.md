# Handoff: 10x with the real Pis (read this first)

State as of 2026-12-07. Branch `hw_pi_test` on GitHub (the durable copy; `git fetch origin hw_pi_test`). Everything below is pushed unless it says otherwise. Older detail: `10x-log.md` and `10x-final-report.md` (Nov), step guides `guide-track-controller-pi.md` and `guide-train-controller-pi.md`, issue drafts `owner-issues.md`, changes in other people's code `pending-owner-review.md`.

## Where it stands

Stress schedule `utils/schedule_stress.json`, 10x, 330 s, both Pis real, laptop plugged in:

| Run | Speed | Track HW reply median | Pi time per STEP |
| --- | --- | --- | --- |
| Start of 2 Dec | 8.96x | 9.24 ms | not known |
| Six waysides on the Pi (Dec 4 merge) | 6.04x | 13.26 ms | 8.46 ms |
| + compact reports, compressed VIEW | 6.40x | 12.54 ms | 7.67 ms |
| **+ HW loads only the waysides it drives** | **10.00x** | **7.07 ms** | **3.17 ms** |

The first 10x run: 32,998 of 33,001 ticks, 0 slips, 4.5% of ticks over 10 ms, Track HW p95 8.67 ms.

Repeat and mixed runs (8 Dec, same stress schedule, both Pis real, user's Windows machine; Pi reboot before the runs not confirmed):

| Run | Speed | Ticks | Slips | Over 10 ms | Track HW median / p95 / p99 |
| --- | --- | --- | --- | --- | --- |
| Repeat, default assignment | 10.00x | 33,001 / 33,001 | 0 | 4.5% | 7.01 / 8.49 / 13.74 ms |
| Mixed (`--wayside-config config\waysides.json`) | 10.00x | 33,001 / 33,001 | 0 | 6.3% | 7.67 / 9.59 / 23.86 ms |

The 10x repeats, and the mixed assignment holds it too, with less margin. Pi time per STEP on the mixed run: 3.77 to 3.84 ms (`core_ms` 3.12 to 3.17), against 3.17 ms in the first 10x run; `max_ms` 4.2 to 5.9, `over_7ms` 0 in every window. So the Pi does not cause the p99 rise to 23.9 ms; it is not traced (USB link or host). Not checked on the mixed run: the Track HW window listing only Red-1 to Red-3, mismatch events, the six-train demo schedule. CSVs: `..\hw-pi-runs-dec\tick-hw-own.csv`, `tick-hw-mixed.csv`.

## What is built, and where

- **HW loads only its own waysides** (`597276a`, the 10x): the harness gives the HW host process `--waysides` from the assignment (`wayside_mask.driven_by`, in `common/harness/app.py` and `measure.py`); `common/hw_link/host.py` loads only those starters; `SyncCheck.compare` skips a wayside the HW neither drives nor reports. Asked for by the owner in #69.
- **Pi link, compact** (`e515759`, `e7f4e5b`): the STEP reply's CTC block reports go as columns (`common/hw_link/codec.py`, 35 KB to 6 KB), the Track VIEW's snapshot as zlib text (110 KB to 13 KB). The relay (`relay.py`) opens both.
- **Logging on the Pi** (`/var/lib/track-overflow/agent.log`): `STEP_COST` every 200 STEPs (total, core, compact, journal, decode, USB write, `inputs_same`), `VIEW_COST` every 50 VIEWs. The core metric is `core_step_s`, and the compaction is `compact_s` (`f69656a`).
- **Host timing** (`HOST_VIEW_COST` in `relay.py`, `remote_track.py`, `host.py`; log in `%LOCALAPPDATA%\ECE1140 Team 3\Track Controller\logs\track-controller-hw-pi.log`): measurement code, can be stripped.
- **Window redraw fix** (`1c66aea`, `TrackCtrlHw/ui/TrackController.qml`): the closed PLC details dialog no longer rebuilds on every refresh (7.5 ms to 1.3 ms). Approved on #67.
- **Measurement tool** (`common/harness/measure.py`): `keep_full_speed()` (`a84326f`), `--pi-log-dir DIR` keeps a simulated Pi's agent log (`e1e26eb`).
- **From others:** Kevin's Train Model and docs commits are merged. The 7 `h_tye` commits of 4 Dec (both Track Controllers on both lines, `config/waysides.json`, SW/HW mux) were cherry-picked from `Track-Ctrl-SW`, not the whole branch.
- **Installation guide** (`documents/installation-guide.md`, Pi section rewritten: `4d9ad12`, `31d3815`).

## On the Pis now

Both Pis run bundle revision `564f6fe`, agent hash `a195995533d763f98aee5cd4098bcbe08b28b98ac9adfcb498bd521fa47b5d1d`. Nothing since then changes that hash (`host.py`, harness and window changes are host side), so no reinstall is needed for them. Install, as used all session:

1. `python -m common.hw_link.provision --module track-controller-hw --output ..\track-pi.tar.gz`, and the same with `train-controller-hw` and `train-pi.tar.gz`; the revision printed must be the head, and the host's `expected_hash()` must equal the Pi's manifest.
2. Copy each into the matching Pi's `~/Downloads`, check `sha256sum` against `Get-FileHash`, then `sh ~/Downloads/pi_install.sh ~/Downloads/<archive>` (the user's own copy of the script, not in the repo; it extracts to `~/Documents/track-overflow-install` and reboots).
3. Check `grep -E 'revision|agent_hash' ~/Documents/track-overflow-install/manifest.json` on each.

## Issues

- #64 (PLC channel A, `eval`) closed by the owner, "looks good". #67 (dialog) closed, approved. #65, #66 closed earlier.
- #68 (`snapshot_part`, the VIEW spread): the owner said NO; the user decided to ignore it and keep it in (no gain, no harm seen).
- **#69 open** (six waysides cost the Track Pi 3.7 ms a STEP). The owner replied: only step the waysides HW is assigned to (done, `597276a`), and report-on-change (`kschillinger`: too late, 10x is worth one point, not doing it). My two comments are posted. **The 10.00x result is not yet posted.**

## Open

- Done 8 Dec: the repeat run and the mixed assignment on the Pis, both 10.00x (see Where it stands). Still open: why the mixed run's Track HW p99 is 24 ms.
- Draft the #69 comment with the 10.00x result (what changed, the table, the cost, the harness files for Harry to review) and post it when the user says.
- Not checked: the mixed assignment on the Pis, the six-train demo schedule (`common/harness/scenarios/presentation-demo.json`), the Track HW window (should list only Red-1 to Red-3), and the harness's mismatch events on the real Pis.
- Failing tests unrelated to this work: 7 in `common/harness/tests` (`test_green_follower` also fails on `Track-Ctrl-SW`; the window-state focus probe; 5 in `test_red_owner_diagnostics`), and 2 `test_bringup` bundle-parse tests in the container.
- Not brought from `Track-Ctrl-SW`: its earlier work before 4 Dec (`TileWall.qml`, `wayside_edges.py` changes, 3 SW tests, SDD docs).
- `pending-owner-review.md` lists the changes in other people's code that still need a review issue (items 1 to 4).

## Decided, do not reopen

- The presentation needs "very close to 10x" (no number given).
- The vital checks are a requirement: no reusing a scan result when inputs repeat, on any channel. Savings must come from non-checking work only.
- No switch for HW-loads-only-its-own-waysides; the SW and HW comparison covers only HW's waysides.
- The VIEW spread (`snapshot_part`) stays in. The mouse-polling slips (2 kHz mouse) are ignored: the real run uses the trackpad.
- Co-author trailer `Co-authored-by: Claude Sonnet 5.5 <noreply@anthropic.com>` is fine.

## Rules in force

Author is `paperbird` (take the name and email from `git log -1 --author=paperbird` by command substitution; never type the email); no signing. **Ask before every push; "commit" is not "push".** A push rejected because the remote moved: `git fetch origin hw_pi_test`, merge, push. Changes in other people's code are recorded in `pending-owner-review.md` for a review issue. Tests first, shown failing. Never use `git stash` or `git reset --hard` here.

## Practical lessons

- Reboot both Pis before each run you will compare (the Track core slows with each new agent session). Plug the laptop in, Windows on Best performance, clipboard history off, nothing touched during the run (a 2 kHz mouse caused tick slips).
- The stress run: `python bench\per_module.py --system --window --schedule utils\schedule_stress.json --seconds 330 --per-tick-csv ..\hw-pi-runs-dec\<name>.csv`, then `python bench\tickstats.py <csv>`; on the Track Pi `grep STEP_COST /var/lib/track-overflow/agent.log | tail -20`. A no-Pi run adds `--test-pi process --pi-log-dir <dir>` (agent log in `<dir>\track-controller-hw.agent.log`).
- The container used for offline checks lacks a display; tests run with `QT_QPA_PLATFORM=offscreen` in a venv with PySide6 (the scratchpad may be gone).
