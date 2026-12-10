# CTC Office — Did the Sub-System Work?

| | |
|---|---|
| Module | CTC Office |
| Owner | Landis Strohecker |
| Build | `hw_pi_test`, commit `f1ac0f1` and later |
| Date | 2026-12-10 |
| Test plan | [CTC_Office_Test_Plan.md](CTC_Office_Test_Plan.md) (results in §6–7) |

This document shows, item by item, that the CTC Office does what the rubric asks.
Each row gives the item, how to demonstrate it live, and the recorded evidence. The
log entries L1–L10 and the test cases TC-01 to TC-22 are in the test plan.

## 1. How to run the demonstration

Standalone, from `CTC-Office/` (see the
[installation guide](CTC_Office_Installation_Guide.md), Option B):

```
python -m ctc_ui            # the dispatcher console
python -m ctc_ui.test_ui    # second window: drives the CTC's inputs
```

Whole system, from the release folder (Option A):

```
.\track-overflow.exe --load-starters --engineer-gains 400000 8000 --schedule ".\data\presentation-demo.json"
```

## 2. Item by item

| Item | What the rubric asks | Demonstration | Evidence | Worked? |
|---|---|---|---|---|
| 1.2 | Clock: pause and resume | Press Pause in the header. The clock stops and the test UI's reports are held until Resume. | TC-16; `test_sim_clock`, `ClockPausedTest` (L6) | Yes |
| 1.3 | Clock: real time (1×) | Leave the speed at 1×. The clock keeps pace with the wall clock. | TC-16; `test_sim_clock` (L6) | Yes |
| 1.4 | Clock: 10× | Set the speed to 10×. The CTC's clock and its commands to the harness run ten times faster. | TC-16; `ClockSpeedupTest`, `test_clock_link` (L6). The whole system reached about 4.6× on this laptop (L8), which is a harness limit, not the CTC's. | Yes (CTC) |
| 2.0 | Dispatch a train with an arrival time | Choose a line, a destination station and an arrival time; press Dispatch. The preview shows the route and departure; the train appears in the trains table. A bad time is refused with a message. | TC-01; `StubModuleTest`, `PanelDataTest`, `ReleaseTest` (L6) | Yes |
| 2.1 | Suggested speed and authority | Select a dispatched train. Its suggested speed is the block limit less 1 m/s, lowered so it can stop within its authority, and its authority ends short of any train, closed block or unset switch. | TC-02, TC-03, TC-18; `test_ctc_authority` (64), `SuggestedSpeedTest`, `test_ctc_realistic` (24): no train passed its authority or entered a block over its limit (L6) | Yes |
| 2.2 | Automatic, Manual and Maintenance modes | Switch modes in the header. Scheduled trains move only in Automatic; Manual holds a train at its stop; switch and block controls are enabled only in Maintenance. | TC-04; `DispatchTest`, `ClosureTest` (L6) | Yes |
| 2.3 | Dispatch to a block | Dispatch to a block number, or pick one on the map. Queue more stops, remove or reorder them, and send the train back to the yard. | TC-05 to TC-09; `QueueStopTest`, `RemoveStopTest`, `MoveStopTest`, `ReturnToYardTest` (L6); R1 and R2 retired at the yard in the system run (L8) | Yes |
| 2.4 | Close a block for maintenance | In Maintenance, close a block. It is marked on the map, no authority is given into it, and the closure is sent to the Track Controller. Reopen it the same way. | TC-10; `ClosureTest` (L6) | Yes |
| 2.5 | Show occupancy and train positions | Mark blocks occupied in the test UI. The map shows them; each train is followed block to block with its speed, authority, destination, arrival and status. | TC-12, TC-15, TC-19; `test_ctc_tracking` (19), `test_track_map` (18) (L6) | Yes |
| 2.6 | Load and run a schedule | Load `presentation-demo.json` (or `schedule_v4.json`). Runs leave on time, a headway apart, make their stops in order, and return to the yard. A malformed file is refused. | TC-13; `test_ctc_scheduler` (35), `FullGreenScheduleTest` (L6). System run: 18 trains released on the 3-minute headway, no fault (L8) | Yes |
| 2.7 | Set a switch | In Maintenance, choose a switch and a position. The command is sent and kept; a switch under a train is refused, and the hover detail says which block holds it. | TC-11; `SwitchSafetyTest`, `test_a_held_switch_says_why` (L6) | Yes |
| 2.8 | Throughput | Send ticket counts from the test UI. The header shows tickets per hour for each line, each report counted once. | TC-14; `test_throughput_per_line`, `TickTest` (L6) | Yes |

## 3. Overall

- 457 of 457 automated CTC tests passed (L6), including the realistic railway on both
  lines with the real PLC programs.
- In the packaged system, all modules came up and exited cleanly. Trains were dispatched
  and retired on schedule, with no CTC fault (L8).
- Every item above works. One requirement is not implemented: showing switch positions
  on the map (REQ-INTF-002.3).
- One integration test fails on `hw_pi_test`: the second Green train in the multi-train
  scenario is never driven (L7). That failure is in the Train Controller assignment
  and predates the CTC changes (L9). The same scenario passes with the CTC's branch (L2).
