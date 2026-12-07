# Install the Train Model on Windows 11

Use a 64-bit Windows 11 PC and the standalone `TrainModel.exe`. The
executable includes Python, Qt, the Train Model, the test UI, and the track
layouts. You can run it as a standard Windows user with the PC offline.

1. Get [TrainModel.exe](../exes/TrainModel.exe) from the `exes` folder on the
   `hw_pi_test` branch. If you obtained the repository with Git, run
   `git lfs pull --include="exes/TrainModel.exe"` from the repository root
   with Git LFS installed. The executable is about 156 MiB.
2. Copy the executable to a local folder such as **Documents\Train Model**.
3. Double-click `TrainModel.exe`. Wait for **Train Model** and **Train Model
   Test UI** to open. The test UI connects automatically and starts paused
   on the Blue Line.
4. In the test UI, click **Advance one tick** and check that **Tick** changes
   from 0 to 1. To advance continuously, set **Clock** to **Run**. Set it
   back to **Hold** to pause.
5. Close the **Train Model** window to exit both windows.

## Choose a track layout

To use a different layout, open PowerShell in the folder containing the
executable and run one of these commands.

```powershell
.\TrainModel.exe --line green
.\TrainModel.exe --line red
```

## Troubleshoot startup

| Symptom | What to check |
| --- | --- |
| The download is a small text file that starts with `version https://git-lfs.github.com/spec/v1`. | Retrieve the executable with Git LFS as described in step 1. |
| The test UI stays disconnected. | Close the Train Model window and launch the executable again. Wait for both windows before advancing the clock. |
| The simulation clock stays paused. | Click **Advance one tick** or select **Run** under **Clock** in the test UI. |

See the [Train Model README](../TrainModel/README.md) for the test UI controls
and the [Train Model test plan](test_plan_train_model.md) for verification
procedures.
