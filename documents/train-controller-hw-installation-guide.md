# Install and Run the Train Controller HW (Raspberry Pi 5)

**Module:** Train Controller HW · **Owner:** Ivan Zheng · **Updated:** 2026-12-10 ·
**Build:** `hw_pi_test` (draft for Ivan's review)

The Train Controller HW runs its controller core on a Raspberry Pi 5 connected to the
Windows PC by USB; its console window runs on the PC. The PC's Track Overflow program
relays every tick to the Pi and the Pi's commands back. One train at a time is HW, on
either line: the first train released, and after it retires, the next one.

Install in this order: **A** prepare the board (once), **B** build the Pi bundle from
the same build as the PC, **C** install it on the Pi, **D** connect and check the link,
**E** run. The SW module has its own guide:
[train-controller-sw-installation-guide.md](train-controller-sw-installation-guide.md).

## What you need

| Item | Notes |
|---|---|
| Raspberry Pi 5 with Raspberry Pi OS (Debian 13 "trixie" tested), Python 3.10 or later | Reachable by keyboard and screen or SSH for setup |
| USB-C **data** cable | A charge-only cable shows nothing. The PC's port also powers the Pi |
| Windows 10 or 11 PC | Either the release ZIP, or the repository with its virtual environment (SW guide, B1 to B3) |
| `train-pi.tar.gz` | From the release, or built in B from the same commit as the PC |

**The PC and the Pi must run the same build.** The PC checks the Pi's agent hash at
connection and refuses a Pi built from other code ("bundle hash mismatch"). The hash
covers both Pis' code, so a change to the Track Controller's Pi code also needs a new
Train Pi bundle. A `train-pi.tar.gz` built from an older commit is refused.

## A. Prepare the board (once)

1. Install Raspberry Pi OS with
   [Raspberry Pi Imager](https://www.raspberrypi.com/documentation/computers/imager.html).
   Leave the USB networking gadget off in Imager. Boot and sign in.
2. Check Python: `/usr/bin/python3 --version` must report 3.10 or later.
3. If Raspberry Pi OS USB networking is on: `sudo rpi-usb-gadget off`.
4. `sudo nano /boot/firmware/config.txt`. Under `[all]` add, or correct, exactly this
   line, then save (Ctrl+O, Enter, Ctrl+X):

   ```ini
   dtoverlay=dwc2,dr_mode=peripheral
   ```

5. Stop the kernel loading the USB gadget itself (this does nothing if it does not):

   ```sh
   sudo cp /boot/firmware/cmdline.txt /boot/firmware/cmdline.txt.bak
   sudo sed -i -E -e 's/ ?modules-load=dwc2[^ ]*//' -e 's/^ //' /boot/firmware/cmdline.txt
   cat /boot/firmware/cmdline.txt
   ```

   The file must stay one line.
6. Name the board: `sudo hostnamectl set-hostname train-pi`.

## B. Build the Pi bundle (Windows, from the source)

Skip this if you use the release's `train-pi.tar.gz` with the release's
`track-overflow.exe`.

1. In PowerShell at the repository root, check the checkout is the build you will run
   and has no local changes: `git status` must say the working tree is clean.
2. Build, and note the `sha256` it prints:

   ```powershell
   .\.venv\Scripts\python.exe -m common.hw_link.provision --module train-controller-hw --output ..\train-pi.tar.gz
   ```

3. Check it has no Windows paths; this must print nothing:

   ```powershell
   tar -tzf ..\train-pi.tar.gz | Select-String '\\'
   ```

4. Note the agent hash the PC will expect:

   ```powershell
   .\.venv\Scripts\python.exe -c "from common.hw_link import agent; print(agent.AGENT_HASH[:8])"
   ```

Each build has a different `sha256` (the archive records times); the agent hash only
changes with the code.

## C. Install on the Pi (each new bundle)

1. On the PC, get the checksum: `(Get-FileHash ..\train-pi.tar.gz -Algorithm SHA256).Hash.ToLower()`.
2. Copy `train-pi.tar.gz` to `~/Downloads` on the Pi (USB stick, or
   `scp ..\train-pi.tar.gz <user>@<pi-address>:~/Downloads/`).
3. On the Pi, `sha256sum ~/Downloads/train-pi.tar.gz` must equal step 1. If not, copy again.
4. If this board last ran the **Track** Controller, stop it and move its journal aside,
   or the Train agent refuses it (`journal module mismatch`):

   ```sh
   sudo systemctl stop track-overflow-agent
   sudo mkdir -p /var/lib/track-overflow/old-track && sudo sh -c 'mv /var/lib/track-overflow/session.json* /var/lib/track-overflow/agent.log /var/lib/track-overflow/old-track/ 2>/dev/null'
   ```

5. Unpack into a fresh folder and install. Every checked file must end in `: OK`:

   ```sh
   cd ~/Downloads
   rm -rf track-overflow-install && mkdir track-overflow-install
   tar -xzf train-pi.tar.gz -C track-overflow-install
   cd track-overflow-install && sudo ./install.sh
   ```

6. Check the service runs the Train module:
   `grep -- "--module" /etc/systemd/system/track-overflow-agent.service` must show
   `--module train-controller-hw`.
7. `sync`, then `sudo reboot`. A reboot is needed after the first install and after
   switching from the Track Controller.
8. After it restarts:

   ```sh
   systemctl is-active track-overflow-gadget.service track-overflow-agent.service
   pgrep -af "hw_link.agent|agent.py"
   cd /opt/track-overflow && python3 -c "from common.hw_link import agent; print(agent.AGENT_HASH[:8])"
   ```

   Both services `active`; exactly one agent line, with `--module train-controller-hw`;
   and the hash equal to B4.

## D. Connect and check the link (Windows)

1. Connect the Pi's onboard USB-C port to the PC with the data cable.
2. From the repository root:

   ```powershell
   .\.venv\Scripts\python.exe -m common.hw_link.bringup --list
   .\.venv\Scripts\python.exe -m common.hw_link.bringup --module train-controller-hw --timeout 20
   ```

   The first must list the Train controller as `found` with a COM port. The second
   must end with `"error": null`: the Pi answered HELLO with the right hash.

## E. Run

**Whole system, release:** follow [installation-guide.md](installation-guide.md); both
Pis connected; `track-overflow.exe`. Wait for **7 / 7 READY**.

**Whole system, source, only the Train Pi connected:**

```powershell
.\.venv\Scripts\python.exe track_overflow.py --train-controller-pi physical --track-controller-pi process --load-starters
```

Always name the other Pi's mode; left out, the program waits for a second board and
the clock stays at 05:00:00.

**Then:** dispatch a train from the CTC Office. The first train released opens the
**HW Train Controller** window. Select it and pick **Automatic** (default gains
Kp 400,000, Ki 8,000) or **Manual** (the engineer enters Kp and Ki and presses
**Set gains**). The gains are sent to the Pi once. The header shows **GAINS SET** and
the train moves when the wayside gives it speed and authority.

**Without a Pi** (development only): `--test-pi process` runs the Pi agent as a local
process with the same code.

## Check the module

| Check | Command (repository root) | Expect |
|---|---|---|
| Handshake and hash | D2 | `"error": null` |
| Pi-path system tests | `.\.venv\Scripts\python.exe -m pytest -q common\harness\tests\test_harness_hw_system.py` | 3 passed |
| Timing at 10× | `.\.venv\Scripts\python.exe -m common.harness.measure --system --train-controller-pi physical --track-controller-pi process --seconds 60 --speed 10` | speed achieved near 10.00× |

Results and procedures are in the [HW test plan](test_plan_train_controller_hw.md).

## Troubleshooting

| What you see | Cause | Fix |
|---|---|---|
| `HELLO ... bundle hash mismatch`, or the system never reaches 7 / 7 READY | The Pi's bundle is from another build | Build B from the PC's checkout (or use the release's archive), install C |
| `bringup --list` shows `missing` | Charge-only cable, gadget not running, or the board still has the other module's identity | Data cable; `systemctl status track-overflow-gadget.service`; reboot after switching module |
| `track-overflow-gadget.service` failed with `printf: I/O error` | The kernel loaded the gadget first | Do A5, reboot |
| Windows says "USB device not recognized" | Gadget service not running | `systemctl status track-overflow-gadget.service` on the Pi |
| Agent restarts in a loop; `journal module mismatch` | The board last ran the Track Controller | C4, then `sudo systemctl reset-failed track-overflow-agent` and `sudo systemctl start track-overflow-agent` |
| Clock stays at 05:00:00 | The other Pi's mode was left out | Add `--track-controller-pi process` |
| `Waiting for the assigned USB Pi(s)` | A named Pi is not connected | Check D2, the cable, and `pgrep` on the Pi |
| The HW console never opens | Only SW trains are running, or the HW train has not been released | The first train released after start-up, or after the HW train retires, is HW |

More causes and history: [guide-train-controller-pi.md](../bench/pi_hw_results/guide-train-controller-pi.md),
`bench/pi_hw_results/pi_setup_how_to.md`, and [pi-owner-setup.md](pi-owner-setup.md).
