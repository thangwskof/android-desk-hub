#!/usr/bin/env zsh
set -e

LABEL="com.local.ai-token-dashboard"
PLIST_PATH="${HOME}/Library/LaunchAgents/${LABEL}.plist"
UID_NUM="$(id -u)"

launchctl bootout "gui/${UID_NUM}" "${PLIST_PATH}" 2>/dev/null || true
rm -f "${PLIST_PATH}"

echo "Removed LaunchAgent: ${LABEL}"
