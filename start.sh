#!/usr/bin/env zsh
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
PORT="${PORT:-8787}"
LAN_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)"

if command -v adb >/dev/null 2>&1 && adb get-state >/dev/null 2>&1; then
  adb reverse "tcp:${PORT}" "tcp:${PORT}" >/dev/null 2>&1 || true
  echo "ADB USB tunnel ready : http://127.0.0.1:${PORT}"
  if [[ "$1" == "--open" ]]; then
    adb shell "svc power stayon usb && input keyevent KEYCODE_WAKEUP && am start -a android.intent.action.VIEW -d http://127.0.0.1:${PORT}" >/dev/null 2>&1 || true
  fi
fi

if [[ -n "${LAN_IP}" ]]; then
  echo "Wi-Fi LAN URL        : http://${LAN_IP}:${PORT}"
fi

exec python3 "${DIR}/server.py"
