# Track Overflow presentation plan

Allow about **22 minutes** plus questions. Use Run 1 to show manual setup and operator controls. Shut down the harness, then use Run 2, **Demo Mode**, to show six scheduled trains operating with preset gains.

**Opening:** “We’ll follow a dispatch from the CTC Office through the Track Controller and track circuit to the train. Then we’ll watch occupancy come back to the dispatcher and see how the system responds to maintenance and faults.”

Show the [system architecture diagram](uml/system/system_architecture.png) at the start. Define **authority** as the number of blocks ahead the train may still enter. The CTC presenter hands off speed and authority to the wayside presenter, who follows the track circuit to Track Model. The train presenters show speed, station and brake responses, then hand back to CTC to show occupancy feedback. At each handoff, name the line, block, train, and value on screen. Give one teammate the rubric checklist below and have them mark each item as the audience sees it.

## Run 1 · Manual setup and operation · 9 minutes

On the presentation PC, extract the Windows release ZIP and keep `track-overflow.exe`, `_internal`, and `data` together. The release's `data` folder contains both layout JSONs, the PLC files, and `presentation-demo.json`. Browse to that folder in the file pickers for the manual demonstrations. Connect the two prepared Raspberry Pis over USB, double-click **track-overflow.exe**, wait for **7 / 7 READY**, and leave the clock paused. [Windows installation guide](installation-guide.md)

1. **Track Model.** Open [the Green Line layout](../TrackModel/green_line.json) and [the Red Line layout](../TrackModel/red_line.json) in turn with **Load track…**. In **Selected block**, show Green 64 for grade, elevation, length, speed limit, direction, beacon, and heater, then Red 47 for the crossing. Finish both loads before dispatch because loading restarts the Track Model.
2. **Track Controllers.** On **Green SW**, select **GTC-01**, use **Load .plc file** for [gtc01_valid.plc](../TrackCtrlSW/samples/gtc01_valid.plc), and press **RUN** and **COMMIT**. Repeat with the matching release PLCs on **GTC-02 through GTC-06**. On **Red HW**, select Wayside 3 and use **New PLC** to load [red_wayside_3_integration_test.plc](../TrackCtrlHw/data/plc/red_wayside_3_integration_test.plc). Load [Wayside 1](../TrackCtrlHw/data/plc/red_wayside_1_integration_test.plc) and [Wayside 2](../TrackCtrlHw/data/plc/red_wayside_2_integration_test.plc) into their matching waysides as well. Show a loaded filename and a Boolean rule in both controller windows. Confirm both lines are ready before dispatch.
3. **CTC and Train Controllers.** Press **Run** at 1×. In CTC Manual, enter **Green → Glenbury (65)** and **Red → Herron Ave (16)** with a requested arrival time in `HH:MM` for each, then dispatch one train per line. Show each accepted order and both trains waiting at their yard exits, Green 63 and Red 9. In the Green **SW** and Red **HW** Train Controllers, open **Engineer** and apply **Kp 400000** and **Ki 8000** to the respective train. Show each train applying power, moving, and updating CTC occupancy.
4. **Clock and manual controls.** With the trains moving, compare simulation time with a wall timer at 1×. Pause the shared clock and show time and positions holding, then resume. Put each **Train Controller** in Manual and use two targets below the current permitted speed, for example **10 → 15 → 10 mph** when the limit permits. Allow actual speed to respond in each direction. Apply the service brake and show the command, brake engagement, and deceleration in Train Model. Return each Train Controller to Auto for its station stop. In CTC Manual, use **Set authority** to send the same trains onward by block number after their first stops: Green to **73 (Dormont)** and Red to **21 (Swissville)**. For Green, show the boarding at Glenbury and use the two-stop exchange below at Dormont.
5. **CTC maintenance.** Close a clear block on each train's onward route while authority is still positive. For the Green run to Dormont, use **Green 68** while the train is still upstream. Show **Active closures**, shortened authority in CTC and the wayside input, and the CTC suggested speed alongside the posted limit. Reopen the blocks to let the trains continue. With points clear, command the opposite position for **Green switch 12** and **Red switch 52** from CTC and show actual feedback. For the separate local Green action, keep a CTC switch command active on clear **Green 28**, release the CTC command on **Green 12**, then use **Program → Set switch manually** on GTC-01 to move Green 12. Show position feedback and release the local override and the remaining CTC command.
6. **Schedule.** Pause the clock, switch CTC to Automatic, and use **Load schedule** to open [presentation-demo.json](../common/harness/scenarios/presentation-demo.json) from the release's `data` folder. Point out all six departure rows.

**Handoff:** “You’ve seen the setup and the engineer commissioning a train. We’ll restart in Demo Mode with that same schedule so we can follow every departure without entering gains for each train.”

Close the main **Track Overflow** window, confirm shutdown, and wait for it to exit before restarting. Closing an individual module window hides it. [Harness runbook](../common/harness/RUNBOOK.md)

## Run 2 · Demo Mode · 13 minutes

Open PowerShell in the **extracted Windows release folder** beside `track-overflow.exe`. Demo Mode uses the bundled layouts, starter PLCs, the presentation schedule in `data`, and preset gains for each new train.

```powershell
.\track-overflow.exe --load-starters --engineer-gains 400000 8000 --schedule ".\data\presentation-demo.json"
```

Wait for **7 / 7 READY**, show the preloaded departure list and ready waysides, then press **Run** at **1×**. Use the first simulated minute to open **Departures**, dock the CTC occupancy view, and bring up the controller windows.

| Wave | Due after Run | Green | Red |
| --- | --- | --- | --- |
| Short | 1:00 | G1 · Glenbury (65) | R1 · Herron Ave (16) |
| Long | 4:00 | G2 · Overbrook (57) | R2 · South Hills Junction (60) |
| Medium | 7:00 | G3 · Central (141) | R3 · Steel Plaza (35) |

1. **Automatic release and signal trace.** Show the first pair release and receive gains. Follow G1 on one occupied block. Match CTC's suggested speed and authority to the wayside's CTC input, then match the wayside's track-circuit output to Track Model's **Cmd mph** and **Auth** and the Train Model and Train Controller received values. Follow that block's presence back through the wayside report to the CTC occupancy view, then show the change when G1 enters the next block. Show actual speed approaching the CTC-derived target.
2. **Station stop at 1×.** Before G1 arrives, open Track Model's **Waiting at stations** and show the Glenbury queue. As G1 reaches **Green 64**, show Train Model's beacon-derived **Next station** and platform side. At Glenbury, show the Train Controller announcement, zero speed, and opening of the correct platform-side door. Use the 45 simulated seconds of dwell for the boarding count and **Cabin & Load** view. Point to crew, passengers, length, width, height, and mass, then show velocity and acceleration in the motion readouts. Toggle the lights on and off from the Train Controller and show Train Model feedback. Show the door closing in both windows before departure. Capture disembarking at Dormont in Run 1.
3. **Advance the schedule.** Demonstrate 10× against a wall timer after the first stop. Keep the schedule and occupancy views available to see the long pair release before the medium pair. Return to 1× as R1 approaches **Red 46** on its return trip for the wayside cues below. The earlier six-train rehearsal put the last arrival about 38 simulated minutes after Run, before the one-minute departure shift. Rehearse the timing on the presentation hardware.
4. **Operating evidence.** Run the Red wayside cues below. Between cues, show CTC throughput in **tickets per hour**. In Track Model **Conditions**, change ambient temperature from **40 °F to 25 °F** and point to a powered section's heater and track temperature. At the Train Controller, change cabin setpoint from **68 °F to 75 °F** and show the Train Model's actual cabin temperature moving toward it. Spend **30 seconds** showing the prepared physics result below. Use 10× between later station and wayside cues to recover presentation time.
5. **Brakes, faults, and safety architecture.** Once all six releases and the first station stop have been shown, reserve the final **four minutes** for these checks. Present the remaining arrivals as recorded rehearsal evidence if live travel is still underway. Show the driver's emergency brake and then the passenger emergency brake in separate passes. Follow the fault and safety cues below.

**Close:** “The dispatcher’s order became a speed and authority at the train, and occupancy came back to the dispatcher. The second run used that same path for all six scheduled trains.”

### Red HW wayside cues

Open **Red Wayside 3** and select **Red block 47** in Track Model. Keep CTC Automatic and clear any manual switch commands. Use R1 on its return from Herron Ave. R2 repeats the same device sequence after its run to South Hills Junction if a cue is missed. The times below are simulated offsets from Run observed in the in-process rehearsal. Follow occupancy for the live cue.

| Watch for | Show |
| --- | --- |
| R1 enters Red 46 at about 5:35 | Point to `XING_47 := OCC_46 OR OCC_47 OR OCC_48` in [the Wayside 3 PLC](../TrackCtrlHw/data/plc/red_wayside_3_integration_test.plc). Show the crossing lights on and gates down when the approach becomes occupied, and lights off and gates up once all three blocks clear. |
| R1 occupies the points at 52 at about 5:58 | Keep **SIG-52** visible in the wayside and Track Model. Show the signal go red when the points are occupied and show the aspect change again once the PLC's route conditions permit it. |
| R1 reaches 65 and the route requests the 66 leg at about 7:04 | Show **SW-52** go from the normal leg toward 53 to the reverse leg toward 66. Point to the `REQ_R_52` route request feeding `AUTO_52` and compare commanded and reported positions. |

### Passenger exchange evidence · Rubric 3.3

At Glenbury the first Green train starts with zero passengers. Keep that same train in service and send it on to **Dormont, Green 73**, for the second stop. Show **Waiting at stations** and **Cabin & Load → Passengers** before and after. The current integrated UI shows the queue and onboard total. Project the recorded counts below alongside those views to show boarding and disembarking separately. Label the numbers as an in-process rehearsal trace because the live counts can differ.

| Stop | Onboard before | Boarded | Disembarked | Onboard after |
| --- | --- | --- | --- | --- |
| Glenbury | 0 | 22 | 0 | 22 |
| Dormont | 22 | 88 | 14 | 96 |

At Dormont, the trace shows **22 → 8** onboard when the doors open, **8 → 84** on the first boarding event, and **84 → 96** by the end of the dwell. This shows **14 disembarking** and **88 boarding** at one stop. Confirm with the instructor before the presentation if the rubric requires the two separate counts to appear in the live product UI.

### Prepared Train Model physics sample · Rubric 5.0

Project this recorded single-tick model result and compare the predicted and measured velocity. The train starts at **10.00000 m/s** on level track, with five crew, no passengers, no brakes, and a **100 kW** power command. Operating mass is **41,285.55 kg**, calculated from the 40,900 kg empty train plus five crew at 77.1107 kg each.

| Quantity | Calculation or reading |
| --- | --- |
| Tractive force | \(P/v = 100{,}000/10.00 \approx 10{,}000\) N, below the traction cap |
| Rolling resistance | \(0.002 \times 41{,}285.55 \times 9.81 \approx 810\) N |
| Net force and acceleration | \(10{,}000 - 810 \approx 9{,}190\) N, giving \(a = F/m \approx 0.223\) m/s² |
| Predicted velocity after 0.1 s | \(10.00 + 0.223 \times 0.1 \approx 10.0223\) m/s |
| Model result | **10.02223 m/s**, with mean acceleration **0.22233 m/s²** over the tick. The model evaluates traction at the midpoint speed. |


### Trigger each fault individually

Set the clock to 1×. Clear each fault and verify the affected indication has recovered before the next cue. After the six scheduled releases, switch CTC to Manual and use a released Red train with a clear route for the brake and Train Model checks. If the Red line is clear and the scheduled trains have returned, dispatch a separate Red train to Herron Ave. Use a clear stretch with room to stop for the moving checks and stop the train before the brake-failure check.

| Module and fault | Operator action and visible result |
| --- | --- |
| Track Model · Broken rail | Select a clear **Green 64** and click **Rail** in **Failure (Murphy)**. Show the broken-rail indication and the occupied report at the Green wayside. Select **None**. |
| Track Model · Track circuit | On **Green 64**, click **Circuit**. Show the track-circuit failure and the block's unavailable track signal. Select **None**. |
| Track Model · Power | With **Red 47** clear and the crossing released, click **Power**. Show the power-failure indication and the crossing gates going down. Select **None** and show the crossing recover. |
| Train Model · Engine | Select the demonstration train and click **Induce Engine failure** under **Failure Modes** during a powered move. Show the fault and the loss of traction while a power command is present. Click **Clear Engine failure**. |
| Train Model · Signal pickup | Click **Induce Signal pickup failure** while the train has a valid speed and authority. Show those received fields becoming unavailable. Click **Clear Signal pickup failure** and wait for valid pickup and controller recovery. |
| Train Model · Brake | At a standstill, click **Induce Brake failure**, then apply the driver's service brake. Show the service command and Train Model's service brake remaining disengaged. Click **Clear Brake failure**. |

### Controller safety cues

The SW and HW Train Controllers have the same features: the authority interlock, the power vote and the emergency-brake override are in both. The HW controller runs on the Raspberry Pi. The cues are split between the two only to share the demonstration time.

| Module | Restrictive response to show |
| --- | --- |
| Green SW Track Controller | Close **Green 64** from CTC Maintenance and show its track-circuit output at **0 speed and 0 authority**. Point to the `closed_block` rule in the read-only `vital.plc`. Reopen the block afterward. |
| Red HW Track Controller | When R1 occupies **Red 52**, show the red signal and compare the commanded and reported switch positions. Open **PLC program details**, show the read-only vital block, and explain the occupied-points lock and the two-channel evaluation. If there is an opposing request at that moment, show it alongside the held output. |
| Green SW Train Controller | While stopped at Glenbury with **zero authority**, request a positive driver speed in Manual and show **zero target and zero traction power**. Point to the authority interlock. |
| Red HW Train Controller | While the Red demonstration train is moving under power, point to `vote_2oo3` in [vital.py](../Train-Ctrl_HW/train_ctrl/vital.py). Explain the two-out-of-three vote: the power command is calculated three times and used only when two agree; otherwise 0 W is sent and the emergency brake engages. Then open **Show all numbers**, press the **driver emergency brake**, and show **Power command** drop to zero and **Emergency brake** read **Engaged**. |

## Rubric checklist · 56 criteria, 92 points

### Presentation and clock · 17 points

| ID | Evidence |
| --- | --- |
| 1.0 | Open with the five modules, use handoffs that follow the same train and block, and close by tracing commands and feedback. |
| 1.1 | Explain each control in operator terms and tell the audience what to watch before taking the action. |
| 1.2 | Show about 5 simulated seconds passing in 5 wall seconds at 1×. |
| 1.3 | Pause the simulation and show the clock and train position holding. Resume. |
| 1.4 | Show measured 10× operation, about 50 simulated seconds in 5 wall seconds. |

### CTC Office · 15 points

| ID | Evidence |
| --- | --- |
| 2.0 | Enter destination station and requested arrival time, dispatch, and show the accepted order. |
| 2.1 | Show the CTC speed and authority at both ends of the wayside link. Compare the speed limit and show authority shortening for a closure or occupancy ahead. |
| 2.2 | Switch between Manual and Automatic and point out the mode and controls. |
| 2.3 | Use **Set authority** for a separate direct-to-block dispatch. |
| 2.4 | Close a block in Maintenance and show the active closure and map indication. |
| 2.5 | Track the same train across blocks in the occupancy view. Show the previous block clearing. |
| 2.6 | Load the presentation schedule in Run 1 and show a due train release automatically in Run 2. |
| 2.7 | Send a manual switch command from CTC Maintenance and show the wayside handling it and reporting the result. |
| 2.8 | Show throughput in tickets per hour for the active line. |

### Track Model · 15 points

| ID | Evidence |
| --- | --- |
| 3.0 | Load the track layout and show the populated model. |
| 3.1 | Point out grade, elevation, length, speed limit, direction of travel, crossing, heater, and beacon on appropriate blocks or sections. |
| 3.2 | Show ticket sales or people waiting at a station before arrival. |
| 3.3 | Show both boarding and disembarking counts. Choose a stop with people waiting and passengers already aboard for the disembarking cue. |
| 3.4 | Show the occupied track blocks changing as the train moves. |
| 3.5 | Show the wayside's track-circuit speed and authority received for an occupied block and the values sent to its train. |
| 3.6 | Set ambient temperature and show the changed reading. |
| 3.7 | Show heater activation and track temperature responding. |
| 3.8 | Show actual switch position and signal light state changing in Track Model. |
| 3.9 | Inject broken rail, track-circuit failure, and power failure individually. Show the indication and effect for each. |

### Train Controller · 15 points

| ID | Evidence |
| --- | --- |
| 4.0 | Show actual speed responding to the CTC-derived target in Auto and a lower driver-selected target in Manual. |
| 4.1 | Set a cabin temperature target in the driver console. |
| 4.2 | Apply the driver's emergency brake and show its indication and response. |
| 4.3 | Apply the driver's service brake with the emergency brake released and show deceleration. |
| 4.4 | Manually apply both Kp and Ki on a new train in Run 1. |
| 4.5 | Raise and lower the driver's speed command in Manual. Show the speed response in both directions. |
| 4.6 | Show incoming track-circuit speed and authority and the controller limiting the target or stopping as authority runs out. |
| 4.7 | Toggle lights on and off in the controller. |
| 4.8 | Open and close the permitted door side at a standstill. |
| 4.9 | Show or play the station announcement, then show the matching stop and platform-side doors. |
| 4.10 | Show the authority interlock on Green SW, and the two-out-of-three power vote in `vital.py` and the emergency-brake power override on Red HW. Both controllers have all three. |

### Train Model · 15 points

| ID | Evidence |
| --- | --- |
| 5.0 | Show the power command and measured acceleration or speed change. Compare with a prepared Newton's-law calculation using net force over mass and consistent units. |
| 5.1 | Show length, height, width, mass, acceleration, and velocity. |
| 5.2 | Show crew and passenger counts, with a before-and-after passenger count where available. |
| 5.3 | Show received track-circuit speed and authority for the same train and block traced upstream. |
| 5.4 | Show actual cabin temperature moving toward the commanded setpoint. |
| 5.5 | Show lights switching on and off in Train Model. |
| 5.6 | Show Train Model door states changing from closed to open and back. |
| 5.7 | Show the beacon received by Train Model, with station and platform side in the payload or diagnostics. |
| 5.8 | Apply the passenger emergency brake from Train Model and show its effect. |
| 5.9 | Show the controller-commanded service brake engaged in Train Model and the resulting deceleration. |
| 5.95 | Inject train engine failure, signal pickup failure, and brake failure individually. Show each indication and effect. |

### Track Controller · 15 points

| ID | Evidence |
| --- | --- |
| 6.0 | Show suggested speed and authority received from CTC at the wayside. |
| 6.1 | Trigger a PLC-driven switch movement in Automatic and show position feedback. |
| 6.2 | Show a traffic light change aspect under PLC control. |
| 6.3 | Match a wayside train-presence input to an occupied Track Model block. |
| 6.4 | Match the wayside occupancy report for that block to the update in CTC. |
| 6.5 | Show a crossing's lights on and gates down as a train approaches, then show it clearing. |
| 6.6 | Show a loaded PLC rule with Boolean inputs and outputs. Identify the input change and resulting output. |
| 6.7 | Load a PLC file and show the accepted program name and ready state. |
| 6.8 | Demonstrate manual switch control in Maintenance and show the wayside accepting the command and changing its output. Show the local action separately if the variant exposes one. |
| 6.9 | Show the wayside's safety logic and a restrictive result, such as holding a switch whose points are occupied. |

## Before presenting

- Verify the extracted release contains matching PLC files for **all six Green waysides and all three Red waysides**. Rehearse manual loading, switch commands, and the Green local override with the physical Pis.
- Measure **actual 1× and 10×** on the packaged Windows build with both physical Pis and the demo windows open. Compare at least 10 wall seconds against the displayed simulation clock. The setting alone is insufficient for 1.4. Record the achieved rate and check the [physical-Pi results](pi_hw_results/results.md).
- Rehearse the two-stop passenger sequence, beacon and announcement, and Red Wayside 3 cues. Stage the brake and fault cases after the scheduled evidence. Have one operator call out the next train and block while the presenter narrates.
- Keep the passenger trace and physics result ready to project. Keep backup clips of the crossing, station stop, and controller safety responses. Identify playback as recorded evidence.

For operational details, see the [integration review runbook](review-runbook.md), [CTC UI guide](../CTC-Office/ctc_ui/README.md), [Track Model guide](../TrackModel/README.md), and [Train Model guide](../TrainModel/README.md).
