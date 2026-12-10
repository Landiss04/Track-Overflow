# Install Track Overflow on Windows 11

Have the Track Overflow release ZIP and the two prepared Raspberry Pis for the
Track Controller and Train Controller. The Windows package includes Python and
the application dependencies.

1. Copy the release ZIP to the Windows PC.
2. In File Explorer, right-click the ZIP, select **Extract All**, and choose a
   location such as **Documents**.
3. Open the extracted `track-overflow` folder. Keep `track-overflow.exe`,
   `_internal`, and `data` together. The `data` folder contains the Green and
   Red layout JSONs, the PLC files, and the presentation schedule.
4. Connect both prepared Raspberry Pis to the PC using their USB data cables.
   If either board still needs setup, see [Prepare the Raspberry Pis](#prepare-the-raspberry-pis)
   below, then return to this step.
5. Choose a launch configuration below. Both use the same `track-overflow.exe`
   and the two connected Pis.

## Run 1 — Manual Setup

1. Double-click `track-overflow.exe`. Wait for **7 / 7 READY** in the main
   Track Overflow window. The simulation starts paused.
2. In Track Model, select **Load track…** and open the layout JSONs from
   the release's `data` folder before dispatching a train. In the Track
   Controller windows, load the matching PLC files from `data` and commit
   them where required.
3. In CTC Office, click **Run** and dispatch a train in Manual mode. The first
   train released appears in the **HW Train Controller**; every later train, on
   either line, in the **SW Train Controller**. Select the train and pick its
   operating mode: **Automatic** applies the default gains (Kp 400,000, Ki 8,000),
   or **Manual** opens the engineer's pop-up to enter **Kp** and **Ki** and press
   **Set gains**. Show the train moving once it has permission to proceed.
4. In CTC Office, switch to **Automatic** and use **Load schedule** to
   open `presentation-demo.json` from the release's `data` folder.
5. Close the main Track Overflow window and confirm shutdown. Wait for the
   run to exit before launching Demo Mode.

## Run 2 — Demo Mode

1. Open PowerShell in the extracted release folder beside `track-overflow.exe`
   and run the following command.

   ```powershell
   .\track-overflow.exe --load-starters --engineer-gains 400000 8000 --schedule ".\data\presentation-demo.json"
   ```

   Track Model loads the bundled Green and Red layouts at startup. The startup
   options load the starter PLC programs, put CTC Office in Automatic with the
   selected schedule, and apply the preset Kp and Ki to each newly released train.
2. Wait for **7 / 7 READY** and verify that the schedule is visible in CTC Office.
   Click **Run** when you’re ready to start the simulation clock and show
   automatic dispatch.

## Prepare the Raspberry Pis

Use the Pi setup archives that match your Windows release. Label the two
Raspberry Pi 5 boards so you can tell them apart. Both archives must come from
the same build as `track-overflow.exe`.

| Board | Setup archive |
| --- | --- |
| Track Controller | `track-pi.tar.gz` |
| Train Controller | `train-pi.tar.gz` |

Do part A once for each board, and part B whenever a board gets a new archive.

### A. Set up the board (once)

1. If the board has no operating system, use Raspberry Pi Imager to install
   Raspberry Pi OS on its boot media. Leave the USB networking gadget disabled
   in Imager. Boot the board and sign in.
   [Raspberry Pi Imager instructions](https://www.raspberrypi.com/documentation/computers/imager.html).
2. Run `/usr/bin/python3 --version` and confirm it reports Python 3.10 or
   later.
3. If Raspberry Pi OS USB networking is enabled, run `sudo rpi-usb-gadget off`.
4. Run `sudo nano /boot/firmware/config.txt`. Under `[all]`, add this line, or
   update the existing `dwc2` line. Save the file.

   ```ini
   dtoverlay=dwc2,dr_mode=peripheral
   ```

5. The kernel must not load the USB gadget on its own, or it takes the USB port
   before the Track Overflow service can. Remove any `modules-load=dwc2...`
   from the kernel command line. This does nothing if there is none.

   ```sh
   sudo cp /boot/firmware/cmdline.txt /boot/firmware/cmdline.txt.bak
   sudo sed -i -E -e 's/ ?modules-load=dwc2[^ ]*//' -e 's/^ //' /boot/firmware/cmdline.txt
   cat /boot/firmware/cmdline.txt
   ```

   `cmdline.txt` must stay one line. The last command shows it.

6. Give the board a name that tells it apart from the other one, so the
   prompt and the logs show which Pi you are on. Run this on the Track
   Controller Pi. On the Train Controller Pi, use `train-pi`. The new name
   shows the next time you sign in.

   ```sh
   sudo hostnamectl set-hostname track-pi
   ```

### B. Install an archive (each time)

1. On the Windows PC, get the archive's checksum. In PowerShell, in the folder
   that holds the archive:

   ```powershell
   (Get-FileHash .\track-pi.tar.gz -Algorithm SHA256).Hash.ToLower()
   ```

   Do the same for `train-pi.tar.gz`. Keep both values.
2. Copy each archive to the `Downloads` folder on its own Pi: the Track
   Controller archive to the Track Controller Pi, the Train Controller archive
   to the Train Controller Pi.
3. On the Pi, check the copy. The value must be identical to the one from
   Windows. If it is not, copy the archive again.

   ```sh
   sha256sum ~/Downloads/track-pi.tar.gz
   ```

   On the Train Controller Pi, use `train-pi.tar.gz`.
4. On the Pi, install it from the same folder the archive is in. On the Train
   Controller Pi, use `train-pi.tar.gz` in the third line.

   ```sh
   cd ~/Downloads
   rm -rf track-overflow-install && mkdir track-overflow-install
   tar -xzf track-pi.tar.gz -C track-overflow-install
   cd track-overflow-install && sudo ./install.sh
   ```

   The installer checks every file against its checksums and stops with an
   error if anything is wrong. If it finishes, run `sudo reboot`.
5. After the board restarts, run this and confirm both services report
   `active`.

   ```sh
   systemctl is-active track-overflow-gadget.service track-overflow-agent.service
   ```

6. Check which build is installed. The revision and agent hash are the same on
   both boards and must match the Windows release.

   ```sh
   grep -E 'revision|agent_hash' ~/Downloads/track-overflow-install/manifest.json
   ```

7. When both boards are ready, return to step 4 above. Connect each Pi to the
   Windows PC through its onboard USB-C port using a USB data cable.

### If something goes wrong

| What you see | What it means | What to do |
| --- | --- | --- |
| `track-overflow-gadget.service` is `failed`, and `journalctl -u track-overflow-gadget.service` shows `printf: I/O error` | The kernel loaded the USB gadget before the service did | Do A5, then `sudo reboot` |
| Windows says "USB device not recognized" | The gadget service is not running | Run `systemctl status track-overflow-gadget.service` on the Pi |
| The checksums differ in B3 | The copy was cut off or is the wrong file | Copy the archive again |
| The Track Overflow window never reaches 7 / 7 READY, or reports that the modules never started ticking | A Pi has an archive from a different build than `track-overflow.exe` | Copy the matching archives to both Pis, repeat B, and check B6 |

## Module guides

Each module's own guide covers running it alone, from the source, and its checks.

| Module | Guide |
| --- | --- |
| CTC Office | [CTC_Office_Installation_Guide.md](../CTC-Office/wp3/CTC_Office_Installation_Guide.md) |
| Train Model | [train-model-installation-guide.md](train-model-installation-guide.md) |
| Train Controller SW | [train-controller-sw-installation-guide.md](train-controller-sw-installation-guide.md) |
| Train Controller HW | [train-controller-hw-installation-guide.md](train-controller-hw-installation-guide.md) |
