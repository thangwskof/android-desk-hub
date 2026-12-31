#!/usr/bin/env zsh
set -e

LABEL="com.local.android-desk-hub"
PLIST_PATH="${HOME}/Library/LaunchAgents/${LABEL}.plist"
LEGACY_PLIST="${HOME}/Library/LaunchAgents/com.local.ai-token-dashboard.plist"
UID_NUM="$(id -u)"

launchctl bootout "gui/${UID_NUM}" "${PLIST_PATH}" 2>/dev/null || true
rm -f "${PLIST_PATH}"
if [[ -f "${LEGACY_PLIST}" ]]; then
  launchctl bootout "gui/${UID_NUM}" "${LEGACY_PLIST}" 2>/dev/null || true
  rm -f "${LEGACY_PLIST}"
fi

echo "Removed LaunchAgent: ${LABEL}"
