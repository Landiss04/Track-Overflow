# The wayside PLC programs

One program per wayside, for both lines. Both Track Controllers run every wayside of both
lines, and they agree only while they run the same program on it. So there is a single file
per wayside here, and both variants commit that file. Nothing is kept in either module's own
folder.

| File | Wayside (SW id, HW id) | Blocks | From |
|---|---|---|---|
| `green/green-1.plc` | GTC-01, Green-1 | 1..50, 145..150 | the Track Controller SW's generated starter |
| `green/green-2.plc` | GTC-02, Green-2 | 51..101 | the Track Controller SW's generated starter |
| `green/green-3.plc` | GTC-03, Green-3 | 102..144 | the Track Controller SW's generated starter |
| `red/red-1.plc` | RTC-01, Red-1 | 1..24, 73..76 | Braden's Red-1 program |
| `red/red-2.plc` | RTC-02, Red-2 | 25..45, 67..72 | Braden's Red-2 program |
| `red/red-3.plc` | RTC-03, Red-3 | 46..66 | Braden's Red-3 program |

## Who owns which wayside

Ownership is not set in these files. It is set in `config/waysides.json`, which the harness reads
at start (`--wayside-config`). The file in the repository gives each variant half of the six
waysides. Each line has three waysides, so it cannot be split evenly, and one variant takes
two on Green while the other takes two on Red:

| Line | SW | HW |
|---|---|---|
| Green | Green-1, Green-3 | Green-2 |
| Red | Red-2 | Red-1, Red-3 |

To change who owns a wayside, edit `config/waysides.json`, not a program.

## Checksums

`checksums.json` holds the approved SHA-256 of each of the six programs. A program is
installed only with the checksum it was checked with, on both variants:

- `--load-starters` refuses a file that does not match `checksums.json`, and sends the
  approved checksum with each program. The wayside recomputes it before installing.
- A commit in the SW window sends the checksum of the text that ran clean.
- An upload to a Pi sends the checksum of what is sent. The Pi recomputes it, and the
  checksum it reports back must be the same.

On a mismatch nothing is installed and the program already running stays.

Check the six programs, and approve them after a deliberate change:

```powershell
python -m utils.starter_programs
```

```powershell
python -m utils.starter_programs --approve
```

Approving rewrites `checksums.json`. Review that diff together with the program's.

## Loading them

- `--load-starters` on the harness commits all six on both variants at launch
  (`utils/starter_programs.py`).
- By hand, open the same file in both windows and run then commit it on the same wayside. A
  file committed on one variant only, or two different files, is reported as
  `TRACK_CONTROLLERS_DIFFER` with the two program fingerprints.

## Changing a program

Edit the file here, approve it (see Checksums), then run the checks below. Both variants
must still accept it and agree on its outputs.

```powershell
TrackCtrlSW\.venv\Scripts\python -m unittest common.harness.tests.test_wayside_mask
```

The Green files are the generated starters with a short header above them.
`TrackCtrlSW/tests/test_program_files.py` fails if the generator and the file drift apart. To
change a Green program by hand, change the generator in `TrackCtrlSW/track_ctrl/controller.py`
as well, or drop that test.
