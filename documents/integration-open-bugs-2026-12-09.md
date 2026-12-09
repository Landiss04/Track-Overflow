# Integration bugs: still open, or fix not found

**For:** every module owner. **From:** Braden, 2026-12-09, for the final
presentation's bug count (rubric 10.1).

These come from Kevin's two integration reviews:

- the Windows GUI walkthrough,
  [central-harness-windows-gui-2026-10-28.md](central-harness-windows-gui-2026-10-28.md)
  (F-numbers, filed Oct 29), and
- the module owner review, [module-owner-review.md](module-owner-review.md)
  (filed Oct 24, answered through Nov 2).

Of the 53 items that count as bugs, 35 have a fixing commit. The 18 below do
not, as far as a search of the commit history and the current `development`
code could tell. Many may have been fixed without a commit that names them.

**Please reply for each item that is yours with one of:**

- **Fixed:** the commit (or roughly when), and the branch if not `development`.
- **Not fixed.**
- **Not a bug:** a line on why.

If you don't know, say so; that's fine too.

## Harry Tye: Track Controller SW

| ID | What's wrong | What was checked |
| --- | --- | --- |
| F8 | No button loads the starter programs for a whole line. Only GTC-01 has a sample `.plc`, so a grader must write five Green programs by hand. | A `loadStarterPrograms` slot was added Oct 30 (`829c842`), but nothing in the window calls it. The README and `module_process.py` still describe *Load starters*. |
| F9 | *New*'s tooltip says "Start from this controller's layout", but it makes an empty buffer. | The tooltip text is still in `TrackCtrlSW/ui/ProgramView.qml` on `development`. |
| F10 | "Track Cont…", "PLC program —…" and the vital file name "vi…lc" are cut off. | No fix found. The window was rebuilt on `Track-Ctrl-SW` Dec 4 (`5997285`), not checked. |
| F12 | A line number is drawn below the editor, outside its panel. | No fix found. Same note as F10. |
| F13/F14 | Pickers cut their text: "Crossing :", "Block 1 (", "GTC-05 · R101 – W", "Set switch manually (CTC mainte…". | No fix found. Kevin thought it may come from the VM's small screen. |
| test_hw_language | 3 tests fail: the HW programs don't run on the SW controller (`SPD_n_b`, `MAINT`, `FAIL_n` aren't SW inputs). | Still open as JIRA SCRUM-135. |

## Braden Bosilovich: Track Controller HW

| ID | What's wrong | What was checked |
| --- | --- | --- |
| F17 | The Wayside picker shows "Re…". | Rendered on `development`'s code, Red waysides, at 1440 × 900 and at the 736 × 460 minimum: the picker reads "Re…" at both. |
| F18 | In the territory diagram, "XING-11 · DOWN" is drawn over signal 9's label. | Still happens: Red-1's diagram reads "SIG-XING-11 · DOWN", the crossing label printed over "SIG-9 · R", at both sizes. |

Already settled: F15 (window title) was fixed Dec 8 by Ivan in `66c9f57` on
`hw_pi_test`. F16 (heading into the NOT READY badge) and F19 (switch legs into
the legend) didn't reproduce at either size and are no longer counted.

## Braden Bosilovich and Harry Tye: both Track Controllers

| ID | What's wrong | What was checked |
| --- | --- | --- |
| INPUT-1 | A block missing from the occupancy report counts as clear, so a dropped block reads as safe. | Fixed for HW on `feature/input1-reported-blocks` (`e377692`, Oct 31), which was never merged into `development`. SW was left for Harry to decide. |

## Landis Strohecker: CTC Office

| ID | What's wrong | What was checked |
| --- | --- | --- |
| F30 | A train at its destination still reads *En route*, even under "At its destination, block 88". | "En route" is still set in `CTC-Office/ctc_ui/ctc_host.py` on `development`. |
| F33 | A notice pushes the whole layout down about 56 px mid-interaction, so clicks land on the wrong control. | No fix found. |
| F34 | A switch command held by the vital layer (Red 15, train on 16) shows commanded reverse, reported normal, with no reason. The hold itself is correct. | No fix found. The CTC explains why an authority stops, but not why a switch is held. |
| CTC-2 | Three Green trains stall. (Landis and Harry) | The one-block gap rule (Oct 27–28) helped, but the three-train tests then failed on the Train Controller's engine-failure false alarm. Not re-checked since. |

## Kevin Schillinger: harness

| ID | What's wrong | What was checked |
| --- | --- | --- |
| F5 | The Last outputs picker has no placeholder, and its popup is monospace and wider than the field. | No `placeholderText` in `common/harness/ui/Main.qml` on `development`. |
| F6 | With CTC Office selected before the first tick, Last outputs still says "No outputs selected. Select a module…". | The text is still there; whether it still shows in that case wasn't checked. |
| F36 | Last outputs shows only about three lines of JSON. | No fix found. |

## Deni Ephraim: Track Model

| ID | What's wrong | What was checked |
| --- | --- | --- |
| F29 | The Station and Beacon columns cut "EDGEBR…". | No fix found. Probably the VM's small screen. |

## Jonathan Tsang: Train Controller SW

| ID | What's wrong | What was checked |
| --- | --- | --- |
| TC-1 | About 50 s after dispatch, a Green train did 34.9 mph in a 24.9 mph block (block 67, after the 43.5 mph yard blocks). | Still open as JIRA SCRUM-141 (CTC finding C3). |

## Please confirm: counted as fixed, but not certain

| ID | Owner | What's wrong | Why it's counted as fixed |
| --- | --- | --- | --- |
| F3 | Landis, Kevin | The CTC window's bottom edge is under the taskbar at its default size. | Kevin's Dec 4 fix to the shared window sizing (`2a161d3`, `ui/aspect_lock.py`) should cover it, but it was tested only on the Train Model, and it's on `hw_pi_test`, not `development`. |
| Engine failure on grades | Ivan, Jonathan | A train holding speed on a grade over about 1% latched an engine failure. | Engine-failure detection was reworked Nov 3 (`b1cffb1`) and Nov 11 (`35ce5d8`); not checked against this case. |
