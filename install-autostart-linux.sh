#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
PORT="${PORT:-8787}"
PYTHON_BIN="$(command -v python3 || true)"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
UNIT_PATH="${UNIT_DIR}/android-desk-hub.service"

if [[ -z "${PYTHON_BIN}" ]]; then
  echo "Error: python3 not found in PATH."
  exit 1
fi

mkdir -p "${UNIT_DIR}"

cat > "${UNIT_PATH}" <<EOF
[Unit]
Description=Android Desk Hub Server
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=${DIR}
ExecStart=${PYTHON_BIN} ${DIR}/server.py
Environment=PORT=${PORT}
Environment=HOST=0.0.0.0
Environment=AUTO_WAKE=1
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable --now android-desk-hub.service

LAN_IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
echo "Installed & started systemd user service: android-desk-hub.service"
echo "  Unit    : ${UNIT_PATH}"
echo "  Logs    : journalctl --user -u android-desk-hub -f"
echo "  Local   : http://127.0.0.1:${PORT}"
if [[ -n "${LAN_IP}" ]]; then
  echo "  Wi-Fi   : http://${LAN_IP}:${PORT}"
fi
