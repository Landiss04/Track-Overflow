#!/bin/sh
# Install a Track Overflow Pi bundle and reboot: the steps of
# pi_hw_results/pi_setup_how_to.md section 2, in one command. Run on the Pi.
#
#   ./pi_install.sh [BUNDLE] [EXPECTED_SHA256]
#
# BUNDLE defaults to the newest *-pi.tar.gz in ~/Downloads. With
# EXPECTED_SHA256 (the sha256 that provision printed) a different bundle stops
# the install before anything changes. NO_REBOOT=1 skips the reboot.
set -eu

DOWNLOADS="$HOME/Downloads"
WORK="$HOME/Documents/track-overflow-install"

bundle="${1:-}"
if [ -z "$bundle" ]; then
    bundle="$(ls -t "$DOWNLOADS"/*-pi.tar.gz 2>/dev/null | head -n 1 || true)"
fi
[ -n "$bundle" ] && [ -f "$bundle" ] || {
    echo "No bundle: pass its path, or put *-pi.tar.gz in $DOWNLOADS" >&2
    exit 1
}

actual="$(sha256sum "$bundle" | cut -d' ' -f1)"
echo "Bundle: $bundle"
echo "sha256: $actual"
if [ -n "${2:-}" ] && [ "$2" != "$actual" ]; then
    echo "sha256 does not match the expected $2; copy the bundle again." >&2
    exit 1
fi

mkdir -p "$WORK"
# $WORK is set above and never empty, so this only clears the install folder.
rm -rf "$WORK"/*
tar -xzf "$bundle" -C "$WORK"
# A cut-off copy leaves empty files, which systemd then treats as masked.
[ -s "$WORK/install.sh" ] || {
    echo "install.sh is empty; the bundle copy was cut off. Copy it again." >&2
    exit 1
}

(cd "$WORK" && sudo ./install.sh)
# Unplugging soon after an install can leave empty unit files without this.
sync

if [ "${NO_REBOOT:-0}" = "1" ]; then
    echo "Installed. Reboot when ready: sudo reboot"
    exit 0
fi
echo "Installed. Rebooting in 5 s (Ctrl+C to cancel)..."
sleep 5
sudo reboot
