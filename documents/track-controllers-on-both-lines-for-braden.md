# Both Track Controllers on both lines: what changed in the HW code

For Braden. Written 2026-12-04 by Harry Tye's session. Status: proposal, not yet committed or agreed by Kevin and Landis.

## The idea

The SW and HW Track Controllers each run **every wayside of the Green and Red Lines**, with the same programs and the same inputs every tick. They never talk to each other. A static file, `config/waysides.json`, says which variant drives each wayside. The harness keeps the assigned variant's track commands and CTC report for that wayside and drops the other's. Every tick it also compares both full outputs. On a difference it logs `TRACK_CONTROLLERS_DIFFER` with the line, wayside, block and both values, and the harness window shows `SW ≠ HW`. It corrects nothing; the assigned variant's output stands.

Run it: `python track_overflow.py --wayside-config config/waysides.json --test-pi process --load-starters`. Without the option, SW drives Green and HW drives Red, as before. Details: `common/harness/README.md`.

## What changed in `TrackCtrlHw` and `common/hw_link`

| Change | Where | Why it matters to you |
|---|---|---|
| A controller takes waysides of both lines. The "one line only" refusal is gone. | `controller.py` | `test_one_line_only` became a test that Green and Red waysides run side by side. |
| A wayside that is not ready stops **its own line** only. Before, it stopped everything. | `controller.py` `step` | Matches SW. `MAINT` is still one flag across all waysides, as on SW. |
| `CtcReport` has a new `program` field: the loaded program's checksum, or `""`. | `interface.py`, `wire.py`, `wayside.py` | The harness compares it with SW's to catch a program committed on one side only. The CTC Office never sees it. **The wire format changed, so the Pi and the host must run the same version.** |
| The program checksum is now the first 12 hex digits of the source's SHA-256, not a CRC-32. | `plc.py`, `PlcDetailsDialog.qml`, presentation guide | It must equal SW's for the comparison to work. The same file now has the same checksum in both windows. |
| Each scan channel now runs as one generated Python function, built at load time. | `plc.py` (`_tree_run`, `_stack_run`, `prepare`), `wayside.py`, `hw_link/cores.py` | HW took about 13 ms per tick for 6 waysides; it now takes about 8 ms, close to SW. The channels still use separate parsers and evaluation orders, and tests check them against each other and against the old walkers. |
| `--load-starters` on the HW host loads all six waysides. | `hw_link/host.py`, new `utils/starter_programs.py` | All six come from one shared set in `programs/` at the repository root (`programs/README.md`), which both variants load. The Green files are SW's starters. The Red files are your `red_wayside_*_integration_test.plc` programs, copied unchanged under a short header. Your originals in `TrackCtrlHw/data/plc/` are untouched but no longer loaded by `--load-starters`. Edit the shared copy from now on. |
| The window shows the on-screen wayside's line. Banner and hand-switch text no longer say "the line". | `state.py`, `TrackController.qml`, `HandSwitchDialog.qml` | Wording only. |

**Not changed:** your Red programs, the vital block, the Pi protocol, the journal and checkpoint logic.

## Results

- **Full schedule run:** seven real processes with simulated Pis ran 11,840 ticks (about 20 simulated minutes), with SW and HW each driving part of both lines. There were no mismatches, and the trains entered the same blocks at the same simulated second as before.
- **HW tests:** 124 of 124 pass; one file needs `pytest`, which is not installed here, and I ran it with a stand-in and it passed.
- **Failures that are not new:** the Pi journal and checkpoint tests fail the same way on the old code on this Windows laptop, as does one SW link test (intermittent).
- **Not tested:** a real Pi. Its tick time with both lines and a full fleet is unmeasured.

## What I need from you

1. **Deploy and measure.** Build the Pi bundle from this code and measure the Pi's step time with six waysides and a full fleet. Only the hardware can answer this.
2. **Programs.** Both variants now load the six files in `programs/`. Each variant owns three waysides: SW has Green-1, Green-3 and Red-2, and HW has Green-2, Red-1 and Red-3 (`config/waysides.json`). Your `green_wayside_*.plc` samples use the old 1..20 cut and will not load on the current waysides. Keep them for the presentation guide or remove them, as you prefer. If you change a Red program, change `programs/red/red-N.plc`.
3. **Same actions on both sides.** A program committed, or a switch set by hand, in one window only will show as a difference. This is expected.
4. **Open policy questions** (Harry decides, with Braden's go-ahead): whether programs and hand-set switches go to both variants, whether a line is ready only when every variant that drives part of it is ready, and whose output wins on a mismatch near a boundary.

## Added 2026-12-10: program checksums

A program is now installed only with the checksum it was checked with, on both variants
(`TrackCtrlHw/CHANGELOG.md`, 2026-12-10). For you:

- `load_program(..., checksum=None)` on `HwTrackController` and `Wayside`. A mismatch
  raises `PlcError`, and the program already running stays.
- Your window sends the SHA-256 of the file it read. An upload to the Pi carries it, the Pi
  checks it before installing, and the host checks the checksum the Pi reports back. A Pi on
  older code ignores the field, so redeploy to get the check on the Pi.
- The six shared programs have approved checksums in `programs/checksums.json`.
  `--load-starters` refuses a changed file until someone runs
  `python -m utils.starter_programs --approve`.

Two truth proposals are in `truth/_inbox/Track-Ctrl-SW/`: a replacement for D021 and the config file format. Neither is promoted.
