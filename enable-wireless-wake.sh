#!/usr/bin/env zsh
set -e

# Enable Wireless ADB so Mac keyboard/mouse activity can wake the phone screen
# even after unplugging the USB cable (plug USB in once for 2 seconds, run this script, then unplug).

if ! command -v adb >/dev/null 2>&1; then
  echo "Error: adb not found. Install via: brew install --cask android-platform-tools"
  exit 1
fi

SERIAL="$(adb devices | awk 'NR>1 && $2=="device" && $1 !~ /:/ {print $1; exit}')"
if [[ -z "${SERIAL}" ]]; then
  echo "Please plug in your Android phone via USB first (with USB Debugging enabled), then re-run this script."
  exit 1
fi

PHONE_IP="$(adb -s "${SERIAL}" shell "ip route | awk '/wlan0/ {print \$NF; exit}'" | tr -d '\r\n')"
if [[ -z "${PHONE_IP}" ]]; then
  PHONE_IP="$(adb -s "${SERIAL}" shell "ip addr show wlan0 | awk '/inet / {sub(/\/.*/, \"\", \$2); print \$2; exit}'" | tr -d '\r\n')"
fi

if [[ -z "${PHONE_IP}" ]]; then
  echo "Error: Could not detect Wi-Fi IP on phone (make sure phone Wi-Fi is connected)."
  exit 1
fi

echo "Found USB device ${SERIAL} with Wi-Fi IP ${PHONE_IP}"
adb -s "${SERIAL}" tcpip 5555
sleep 1.5
adb connect "${PHONE_IP}:5555"
echo "Done! You can now unplug the USB cable — Mac keyboard/mouse activity will wake the phone wirelessly over Wi-Fi."
