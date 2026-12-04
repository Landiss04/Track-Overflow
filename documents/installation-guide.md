# Install Track Overflow on Windows 11

Have the Track Overflow release ZIP and the two prepared Raspberry Pis for the
Track Controller and Train Controller. The Windows package includes Python and
the application dependencies.

1. Copy the release ZIP to the Windows PC.
2. In File Explorer, right-click the ZIP, select **Extract All**, and choose a
   location such as **Documents**.
3. Open the extracted `track-overflow` folder. Keep `track-overflow.exe` and
   the `_internal` folder together.
4. Connect both prepared Raspberry Pis to the PC using their USB data cables.
   If either board still needs setup, see [Prepare the Raspberry Pis](#prepare-the-raspberry-pis)
   below, then return to this step.
5. Choose a launch configuration below. Both use the same `track-overflow.exe`
   and the two connected Pis.

## Run 1 — Manual Setup

1. Double-click `track-overflow.exe`. Wait for **7 / 7 READY** in the main
   Track Overflow window. The simulation starts paused.
2. In Track Model, select **Load track…** and open the layout JSON you want to
   demonstrate. Do this before dispatching a train. In the Track Controller
   windows, load and commit the PLC programs for the line you’ll use.
3. In CTC Office, click **Run** and dispatch a train in Manual mode. Once the
   train appears in Train Controller, open the engineer controls and apply
   **Kp** and **Ki**. Show the train moving once it has permission to proceed.
4. In CTC Office, switch to **Automatic** and use **Load schedule** to show
   how the dispatcher loads a schedule file.
5. Close the main Track Overflow window and confirm shutdown. Wait for the
   run to exit before launching Demo Mode.

## Run 2 — Demo Mode

1. Copy [station-review.json](../common/harness/scenarios/station-review.json)
   into the extracted folder beside `track-overflow.exe`. You can use another
   schedule JSON by changing the filename in the command below.
2. Open PowerShell in that folder and run:

   ```powershell
   .\track-overflow.exe --load-starters --engineer-gains 400000 8000 --schedule ".\station-review.json"
   ```

   Track Model loads the bundled Green and Red layouts at startup. The startup
   options load the starter PLC programs, put CTC Office in Automatic with the
   selected schedule, and apply the preset Kp and Ki to each newly released train.
3. Wait for **7 / 7 READY** and verify that the schedule is visible in CTC Office.
   Click **Run** when you’re ready to start the simulation clock and show
   automatic dispatch.

## Prepare the Raspberry Pis

Use the Pi setup archives that match your Windows release. Label the two
Raspberry Pi 5 boards so you can tell them apart.

| Board | Setup archive |
| --- | --- |
| Track Controller | `track-pi.tar.gz` |
| Train Controller | `train-pi.tar.gz` |

Repeat these steps for each board that needs setup.

1. If the board has no operating system, use Raspberry Pi Imager to install
   Raspberry Pi OS on its boot media. Leave the USB networking gadget disabled
   in Imager. Boot the board and sign in. Run `/usr/bin/python3 --version` and
   confirm it reports Python 3.10 or later.
   [Raspberry Pi Imager instructions](https://www.raspberrypi.com/documentation/computers/imager.html).
2. If Raspberry Pi OS USB networking is already enabled, use the Pi's local
   console to run `sudo rpi-usb-gadget off`. Open `/boot/firmware/config.txt`
   with `sudo nano /boot/firmware/config.txt`. Under `[all]`, add this line
   or update the existing `dwc2` entry. Save the file.

   ```ini
   dtoverlay=dwc2,dr_mode=peripheral
   ```

3. Copy the matching setup archive to your home folder on the Pi. Run these
   commands on the board. On the Train Controller Pi, use
   `archive=train-pi.tar.gz` on the first line.

   ```sh
   archive=track-pi.tar.gz
   install_dir=$(mktemp -d)
   tar -xzf "$HOME/$archive" -C "$install_dir" &&
       (cd "$install_dir" && sudo ./install.sh)
   ```

4. Once the installer finishes successfully, run `sudo reboot`. After the
   board restarts, run the following command and confirm both services
   report `active`.

   ```sh
   systemctl is-active track-overflow-gadget.service track-overflow-agent.service
   ```

5. When both boards are ready, return to step 4 above. Connect each Pi to
   the Windows PC through its onboard USB-C port using a USB data cable.
