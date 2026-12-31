#!/usr/bin/env zsh
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/../../../.." && pwd)"
HTML_FILE="${PROJECT_ROOT}/index.html"
OUT_IMG="${1:-${PROJECT_ROOT}/qa_screenshot.png}"
PORT="${PORT:-8787}"

echo "=== 1. Static Design Token Audit ==="
python3 - "${HTML_FILE}" <<'PY'
import re, sys
html = open(sys.argv[1], encoding="utf-8").read()
errors = []

if re.search(r"backdrop-filter\s*:", html):
    errors.append("Forbidden GPU-heavy property found: backdrop-filter")
urls = re.findall(r"https?://[^\s\"'<>)]+", html)
bad_urls = [
    u for u in urls
    if not (u.startswith("https://api.open-meteo.com/") or u.startswith("https://air-quality-api.open-meteo.com/"))
]
if bad_urls:
    errors.append(f"External CDN/URL reference found inside index.html: {sorted(set(bad_urls))}")

# Check CSS outside :root for raw hex colors (allow inside SVG stroke/fill or :root)
style_m = re.search(r"<style>(.*?)</style>", html, re.S)
if style_m:
    css = style_m.group(1)
    css_no_root = re.sub(r":root\s*\{.*?\}", "", css, flags=re.S)
    raw_hex = re.findall(r"#[0-9a-fA-F]{3,8}\b", css_no_root)
    if raw_hex:
        errors.append(f"Raw hex colors outside :root tokens: {sorted(set(raw_hex))}")

if errors:
    for e in errors:
        print("FAIL:", e)
    sys.exit(1)
print("PASS: Zero forbidden patterns, 100% CSS token compliance.")
PY

echo "=== 2. Health Check ==="
curl -sf "http://127.0.0.1:${PORT}/api/health" >/dev/null && echo "PASS: Server healthy on :${PORT}"

if command -v adb >/dev/null 2>&1 && adb get-state >/dev/null 2>&1; then
  echo "=== 3. Reloading & Capturing Android Render ==="
  adb reverse "tcp:${PORT}" "tcp:${PORT}" >/dev/null 2>&1 || true
  adb shell "svc power stayon usb && input keyevent KEYCODE_WAKEUP && am force-stop acr.browser.lightning && am start -a android.intent.action.VIEW -d http://127.0.0.1:${PORT}" >/dev/null
  sleep 1.5
  adb shell "input swipe 700 450 700 220 200" >/dev/null
  sleep 0.6
  adb exec-out screencap -p > "${OUT_IMG}"
  echo "PASS: Captured real device screenshot -> ${OUT_IMG}"
else
  echo "SKIP: No ADB device attached."
fi
