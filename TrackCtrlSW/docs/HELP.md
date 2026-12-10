# Track Controller (SW) — Help

Help file for the software Track Controller, written to the project's User Help Strategy
(reference-style help file for the Programmer, Murphy and Track Builder personas). It is for:

- **Programmers**, who write and commit the PLC program for each wayside (sections 1 to 7).
- **Testers**, who drive the module from the test UI (section 8).
- **Track builders**, who prepare the layout files the module reads (section 9).

The words in **bold** are the labels on screen.

---

## 1. What the module does

The Track Controller runs the waysides of the Green and Red Lines. A wayside owns a stretch of consecutive
blocks with their switches, signals and crossings. Every tick it reads what the Track Model and
the CTC Office tell it, runs its PLC program, and sends the results to the track.

- Each wayside runs its **own** PLC program. The Green Line has three: GTC-01
  (blocks 1–50 and 145–150), GTC-02 (51–101) and GTC-03 (102–144). The Red Line has RTC-01
  (1–24 and 73–76), RTC-02 (25–45 and 67–72) and RTC-03 (46–66).
- The hardware Track Controller runs the same waysides beside this one. Commit the same
  program, and set the same switch by hand, in both windows: the harness window shows
  `SW ≠ HW` while they differ.
- After your program, every wayside runs **vital code**. You cannot edit it. It can only make an
  output safer: stop a block, turn a signal red, arm a crossing, hold a switch. A wrong program
  stops trains; it cannot cause a collision.
- One wayside with no committed program stops its whole line: every block gets speed 0 and
  authority 0, every signal is red, every crossing is active and the switches stay put.

---

## 2. Starting the module

| To do this | Run, from the folder named |
|---|---|
| Run the whole system | `python track_overflow.py` from the repository root |
| Run the whole system with the starter programs already committed | `python track_overflow.py --load-starters` |
| Run only the Track Controller | `.venv/Scripts/python main.py` from `TrackCtrlSW` |
| Drive it by hand, as tester | `.venv/Scripts/python test_main.py` from `TrackCtrlSW`, in a second window |

Under the whole system both lines are loaded for you. Run on its own, the module starts
with no track and an empty editor.

---

## 3. Quick start: get the Green Line running

1. If no track is loaded, press **Load track…** and choose `green_line.json`. Check the summary
   and press **Load**.
2. Pick **GTC-01** in **Controller**, then open the **Program** tab.
3. Press **Load .plc file** and open `programs/green/green-1.plc` (in the repository root).
4. Press **Run**. The **Parser** pane shows no messages.
5. Press **Commit iteration**. The editor shows **Committed**.
6. Repeat steps 2 to 5 for GTC-02 and GTC-03 (`green-2.plc`, `green-3.plc`), and for the Red
   waysides RTC-01 to RTC-03 with `programs/red/red-1.plc` to `red-3.plc`. Commit the same file in
   the HW window too: both Track Controllers must run the same program on every wayside.

The header's **NOT READY** clears once all three waysides have a program. Each wayside starts
working as soon as its own program is committed.

---

## 4. Tasks

### Load a track layout
1. Press **Load track…** and choose the line's layout file.
2. Check the summary: blocks, switches, crossings and how many waysides the line is divided
   into. The number of waysides is fixed by the track.
3. Press **Load**.

Loading a line that is already loaded replaces its waysides **and every program they hold**.
The dialog says so before you confirm. This cannot be undone.

### Write or load a program
- **New** empties the editor so you can write a program from scratch.
- **Load .plc file** puts a file from disk in the editor. To start from a working program, load
  the wayside's program from `programs/green/` or `programs/red/` and edit it.

Nothing reaches the track until you commit.

### Check a program: Run
Press **Run**. It compiles the editor's text, checks it against this wayside's inputs and
outputs, and scans it once on a copy of the wayside's current state.

- The **Parser** pane lists every error and warning with its line number.
- The watch panes show what the program would output.
- **VITAL OVERRIDES** lists every place the vital code changed your output, and why.

Run changes nothing on the track.

### Put a program on the track: Commit iteration
**Commit iteration** is enabled only after a clean **Run** of exactly the text in the editor. A
warning blocks it as much as an error. If you edit after running, run again.

**Checksum.** Loading a file and a clean **Run** both log the program's checksum, the first 12
hex digits of its SHA-256. **Commit iteration** sends the checksum of the text that ran, and
the wayside recomputes it over what it installs. If they differ, the commit is refused and
the program already running stays. Compare the checksum with the one in
`programs/checksums.json` to confirm that a shared program is the approved one.

The wayside keeps its last five committed iterations. Open one from the **File explorer** to
read it; it opens read-only. The vital code can be read there too, as `vital.plc`.

### Watch a wayside: the View tab
Pick a wayside in **Track controllers**. The tab shows its block occupancy, the commands it is
sending (track circuits, switches, signals, crossings), the CTC Office's suggestions and any
vital overrides. **Open in Program tab** jumps to that wayside's program.

### Set a switch by hand
Only while the CTC Office has the system in maintenance mode.

1. In the **Program** tab press **Set switch manually**.
2. Pick the **Switch** and the **Position**, then press **Apply**.

The switch stays where you put it until you press **Release** or the CTC Office ends
maintenance mode. While the CTC Office itself commands that switch, its command wins.

---

## 5. Reading the screen

| On screen | Meaning |
|---|---|
| **NOT READY** in the header | A wayside has no committed program or a channel fault, or no track is loaded. Its whole line is held. Hover for what is missing. |
| **Maintenance · CTC** | The CTC Office has switched maintenance mode on. You cannot change it here. |
| **Test link** | A test UI is connected and driving the module. |
| **Paused**, **10×** | The shared clock is held, or running at ten times real speed. |
| **Running iteration #n** | The iteration executing on this wayside. The wayside runs the committed program, not the editor. |
| **Verified** | The editor's text ran clean and can be committed. |
| Block tiles: filled, hatched | Filled is occupied; hatched is closed by the CTC Office. |
| **READ ONLY** on the editor | You are looking at a committed iteration or `vital.plc`. |

---

## 6. PLC language reference

### Syntax

| Element | Rule |
|---|---|
| Comment | `//` to the end of the line |
| Statement | one per line |
| Declarations | `VAR_IN NAME ...` for bits you read, `VAR_OUT NAME ...` for bits you drive |
| Range | `OCC_1..25` declares `OCC_1` to `OCC_25`. Declarations only; it cannot run backwards. |
| Assignment | `TARGET := expression` |
| Values | `0` and `1` only |
| Operators | `NOT`, then `AND`, then `XOR`, then `OR`, from tightest to loosest; parentheses group |
| Names | case-sensitive; a letter or `_`, then letters, digits or `_`. Keywords may be any case. |

`A OR B AND C` means `A OR (B AND C)`. When in doubt, use parentheses.

### How a scan runs
- Once per tick the program runs top to bottom, exactly once.
- A name assigned on one line can be read on later lines only.
- A name you assign without declaring it is an intermediate. It lasts for the current scan only.
- Nothing is remembered between scans. To know where a switch is, read `SWREV_s`.
- Every output of the wayside must be declared and assigned, or the program cannot be committed.

### Inputs a program can read

The names carry the block number, or the switch or crossing ID. A switch, its signal and a
crossing are each named by the block they are listed on. A wayside accepts only the names
for its own blocks and devices.

| Name | 1 when | From |
|---|---|---|
| `OCC_n` | block *n* is occupied. A train and a track failure read the same. Also for the next wayside's block beside this one (read only). | Track Model |
| `CLOSED_n` | the CTC Office has closed block *n*; the same blocks as `OCC_n` | CTC Office |
| `SPD_n_0..4` | the CTC Office's speed for block *n* has this bit: whole m/s as five bits, least significant first | CTC Office |
| `MAINT` | the CTC Office has maintenance mode on | CTC Office |
| `SWREV_s` | switch *s* reports reverse | Track Model |
| `CTCSW_s` | the CTC Office is commanding switch *s* (maintenance) | CTC Office |
| `CTCREV_s` | that command is reverse | CTC Office |
| `REQSW_s` | the CTC Office requests a position for switch *s* for a routed train | CTC Office |
| `REQREV_s` | that request is reverse | CTC Office |

### Outputs a program drives

| Name | Meaning |
|---|---|
| `AUTH_n` | 1 sends your speed and the CTC Office's authority to the train in block *n*. 0 sends speed 0 and authority 0. |
| `CMD_n_0..4` | the speed to send in block *n*: whole m/s as five bits, least significant first. The vital code caps it at the posted limit. |
| `SW_s` | switch *s*: 1 reverse, 0 normal |
| `SIG_s_R`, `SIG_s_Y`, `SIG_s_G`, `SIG_s_SG` | the red, yellow, green and super green lights of signal *s*. Light exactly one. |
| `XING_c` | crossing *c*: 1 lights on and gates down |

To send the CTC Office's own speed, write `CMD_n_b := SPD_n_b` for each of the five bits, as the
starters do. A suggested speed over 31 m/s is read as 31. A program never sees an authority number:
it only decides whether a block passes the CTC Office's.

**Keep to the CTC Office's speed or below it.** Its speed is the one a train can stop from within
its authority. The vital code caps a speed at the limit, not at the suggestion.

### What the vital code does after your program

Each rule below shows in **VITAL OVERRIDES** by the name given when it changes an output.

| Override | What it does |
|---|---|
| `closed_block` | A block the CTC Office closed gets speed 0 and authority 0. |
| `next_block_occupied` | A train whose next block is occupied is stopped. At a switch, only the leg it is set for counts. |
| `switch_moving` | While a switch is not yet where it was commanded, the block it is listed on and its points block are stopped. |
| `ctc_switch_command` | In maintenance a switch follows the CTC Office's command, not the program or a hand-set position. |
| `manual_switch` | A switch set by hand follows the hand-set position, not the program. |
| `switch_locked_under_train` | A switch with a train on its points block does not move. Nor does one with a train on its listed block, unless that train is commanded speed 0. |
| `signal_aspect` | A signal lighting no aspect, or more than one, shows red. |
| `signal_protects_block` | A signal shows red while the block it is listed on or its points block is occupied or closed, or its switch is moving. |
| `crossing_armed` | A crossing with a train on it or beside it is armed, whatever the program says. |
| `aspect_speed_cap` | A yellow signal halves the speed in its block. |
| `speed_clamped` | A speed above the block's posted limit is cut to the limit, whether the program or the CTC Office set it. |

### The starter programs
The generated Green starters (under the header of each file in `programs/green/`) set each switch in this
order: the CTC Office's maintenance command, a loop guard, the CTC Office's route request, then
their own rule. They hold a train whose next block is occupied, and the train on 75 while more than
five of blocks 76–100 are. `TrackCtrlSW/STARTER_LOG.md`
records what they do and how they have changed.

---

## 7. Messages and how to fix them

### Parser messages

| Message | Fix |
|---|---|
| statement is not a declaration or an assignment | Use `:=` to assign, or start the line with `VAR_IN` or `VAR_OUT`. |
| *X* is an input and cannot be assigned | Assign to an output or a new name. Inputs come from the track. |
| missing closing parenthesis | Add the missing `)`. |
| *X* cannot be used as a value / unexpected *X* / cannot read *X* | Remove the stray word or character. Values are `0`, `1` or names. |
| VAR_IN declares nothing | List at least one name after `VAR_IN` or `VAR_OUT`. |
| range *a..b* runs backwards | Write the lower name first. |
| *X* is not an input of GTC-nn / is not an output of GTC-nn | Use only this wayside's own blocks and devices. Check the block range in the header. |
| *X* is declared more than once | Delete the second declaration. |
| *X* is assigned more than once; the last assignment in the scan wins | Combine the assignments into one. |
| *X* is read before it is assigned and is not a VAR_IN; it reads as 0 | Declare it as `VAR_IN`, or move the line that assigns it above the line that reads it. |
| output *X* is declared but never assigned; it will hold at 0 | Assign it, or remove it from `VAR_OUT`. |
| AUTH is not driven for block(s) … | Declare and assign `AUTH_n` for every block of the wayside. |
| CMD is not driven for block(s) … | Declare and assign `CMD_n_0` to `CMD_n_4` for every block. Programs written before 2026-12-04 need this added. |
| *X* is not driven by this program | Declare and assign every output the wayside owns. |

### Screen messages

| Message | What to do |
|---|---|
| COMMIT is blocked: *n* error(s), *m* warning(s) | Fix every message in the **Parser** pane, then press **Run** again. |
| Run this exact buffer first | You edited after the last run. Press **Run**. |
| no PLC program | Run, then commit a program on this wayside. |
| commit refused — … checksum mismatch: expected *a*, received *b* | What reached the wayside is not the text that ran. Nothing was installed. Press **Run** again, then **Commit iteration**. If it happens again, report it. |
| Wayside *X* is not ready: … | This wayside is fine, but *X* holds the line. Fix what it says about *X*. |
| Channels A and B disagree on … | The wayside evaluated its program two ways and got different answers. It stays stopped until you commit a program again. Report it. |
| No track is loaded | Press **Load track…** |
| Available while the CTC Office has maintenance mode on | Hand-setting a switch needs maintenance mode, which only the CTC Office can turn on. |

---

## 8. Testing with the test UI

Start the module, then `test_main.py`. The test UI connects over the **Test link** and plays the
CTC Office, the Track Model and the programmer. Only one test UI can connect at a time.

- **Target controller**: the wayside you are driving.
- **TRACK MODEL INPUTS**: set **Train present** on a block and the **Switch state** read-back.
- **CTC INPUTS**: **Close block**, the **Suggested speed** in MPH (sent as whole m/s, rounded
  down) and **Suggested authority** for a block, and **Maintenance mode**.
- **Controller outputs — live**: the commands the wayside sends, and its vital overrides.

A wayside sends a block a speed and authority only once every wayside of the line has a committed
program, and only while the program's `AUTH_n` for that block is 1.

---

## 9. Layout files: what the module reads

The module reads the same layout JSON as the Track Model (`green_line.json`, `red_line.json`).
From each line it uses `line` and `blocks`, and from each block:

| Field | Used for |
|---|---|
| `block_number` | the block ID in every PLC name |
| `section` | the section letter shown on the block tile |
| `length_m`, `grade_percent` | display |
| `speed_limit_kmh` | the posted limit the vital code clamps to |
| `next_blocks` | the direction of travel, used by the starters' separation and switch rules |
| `infrastructure.switch` | a switch listed on this block, written as its two connections, for example `"12-13; 1-13"` |
| `infrastructure.railway_crossing` | `true` for a crossing on this block |
| `infrastructure.station` | the station name, for display |

A file the module cannot read is refused with a message naming the file, the block and the
field.

---

## 10. Files

| Path | What it is |
|---|---|
| `programs/green/green-n.plc`, `programs/red/red-n.plc` | the program each wayside runs, the same on both Track Controllers (`programs/README.md`) |
| `TrackCtrlSW/samples/gtc01_valid.plc`, `gtc01_invalid.plc` | a valid and an invalid program for GTC-01, for demonstrations |
| `TrackCtrlSW/STARTER_LOG.md` | what the starters do and how they changed |
| `documents/sdd/track_ctrl_sw_plc_language.md` | the full language specification |
