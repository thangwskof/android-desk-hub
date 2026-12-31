#!/usr/bin/env zsh
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
PORT="${PORT:-8787}"
PYTHON_BIN="$(command -v python3)"
LABEL="com.local.android-desk-hub"
PLIST_DIR="${HOME}/Library/LaunchAgents"
PLIST_PATH="${PLIST_DIR}/${LABEL}.plist"
LEGACY_PLIST="${PLIST_DIR}/com.local.ai-token-dashboard.plist"
LOG_PATH="${HOME}/Library/Logs/android-desk-hub.log"
UID_NUM="$(id -u)"

if [[ -z "${PYTHON_BIN}" ]]; then
  echo "Error: python3 not found in PATH."
  exit 1
fi

mkdir -p "${PLIST_DIR}" "${HOME}/Library/Logs"

cat > "${PLIST_PATH}" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>

  <key>ProgramArguments</key>
  <array>
    <string>${PYTHON_BIN}</string>
    <string>${DIR}/server.py</string>
  </array>

  <key>WorkingDirectory</key>
  <string>${DIR}</string>

  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>PORT</key>
    <string>${PORT}</string>
    <key>HOST</key>
    <string>0.0.0.0</string>
    <key>AUTO_WAKE</key>
    <string>1</string>
  </dict>

  <key>RunAtLoad</key>
  <true/>

  <key>KeepAlive</key>
  <true/>

  <key>StandardOutPath</key>
  <string>${LOG_PATH}</string>

  <key>StandardErrorPath</key>
  <string>${LOG_PATH}</string>
</dict>
</plist>
EOF

# Clean up legacy LaunchAgent if upgrading
if [[ -f "${LEGACY_PLIST}" ]]; then
  launchctl bootout "gui/${UID_NUM}" "${LEGACY_PLIST}" 2>/dev/null || true
  rm -f "${LEGACY_PLIST}"
fi

# Reload cleanly if already installed
launchctl bootout "gui/${UID_NUM}" "${PLIST_PATH}" 2>/dev/null || true
launchctl bootstrap "gui/${UID_NUM}" "${PLIST_PATH}"
launchctl kickstart -k "gui/${UID_NUM}/${LABEL}" 2>/dev/null || true

LAN_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)"
echo "Installed & started LaunchAgent: ${LABEL}"
echo "  Plist   : ${PLIST_PATH}"
echo "  Log     : ${LOG_PATH}"
echo "  Local   : http://127.0.0.1:${PORT}"
if [[ -n "${LAN_IP}" ]]; then
  echo "  Wi-Fi   : http://${LAN_IP}:${PORT}"
fi
