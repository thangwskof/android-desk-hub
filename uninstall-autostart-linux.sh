#!/usr/bin/env bash
set -euo pipefail

UNIT_PATH="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/android-desk-hub.service"

systemctl --user disable --now android-desk-hub.service 2>/dev/null || true
rm -f "${UNIT_PATH}"
systemctl --user daemon-reload

echo "Removed systemd user service: android-desk-hub.service"
