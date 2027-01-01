#!/usr/bin/env python3
"""
Android Desk Hub — Lightweight Desk Info Hub & AI Quota Server (Claude + Antigravity + Weather/AQI + Deck)
- Claude: Reads official server-synced 5h (fh) & 7-day weekly (sd) usage directly from
  Claude Desktop's plan-usage-history.json, enriched with local Claude Code JSONL stats.
- Antigravity: Reads real local transcript.jsonl logs with 5h rolling window & 7-day tracking.
Zero third-party dependencies — Python 3 stdlib only.
"""

from __future__ import annotations

import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")
IS_WINDOWS = sys.platform in ("win32", "cygwin")

HOME = Path.home()
CLAUDE_ROOT = HOME / ".claude" / "projects"


def _resolve_claude_desktop_usage() -> Path:
    if IS_MAC:
        return HOME / "Library" / "Application Support" / "Claude" / "plan-usage-history.json"
    if IS_WINDOWS:
        appdata = os.environ.get("APPDATA") or str(HOME / "AppData" / "Roaming")
        return Path(appdata) / "Claude" / "plan-usage-history.json"
    xdg = os.environ.get("XDG_CONFIG_HOME") or str(HOME / ".config")
    return Path(xdg) / "Claude" / "plan-usage-history.json"


CLAUDE_DESKTOP_USAGE = _resolve_claude_desktop_usage()
AGY_BRAIN_ROOT = HOME / ".gemini" / "antigravity" / "brain"
BASE_DIR = Path(__file__).resolve().parent
INDEX_HTML_PATH = BASE_DIR / "index.html"
CONFIG_PATH = BASE_DIR / "config.json"

LOCAL_TZ = datetime.now().astimezone().tzinfo

PLAN_PRESETS = {
    "claude": {
        "Pro": {"h5_eff": 3_000_000, "weekly_eff": 25_000_000},
        "Max 5x": {"h5_eff": 15_000_000, "weekly_eff": 120_000_000},
        "Max 20x": {"h5_eff": 60_000_000, "weekly_eff": 450_000_000},
    },
    "antigravity": {
        "Free": {"h5_eff": 2_000_000, "weekly_eff": 10_000_000},
        "AI Pro": {"h5_eff": 10_000_000, "weekly_eff": 70_000_000},
        "AI Ultra": {"h5_eff": 40_000_000, "weekly_eff": 280_000_000},
    },
}

DEFAULT_CONFIG = {
    "claude_plan": "Max 5x",
    "claude_5h_eff": 15_000_000,
    "claude_weekly_eff": 120_000_000,
    "agy_plan": "AI Pro",
    "agy_5h_eff": 10_000_000,
    "agy_weekly_eff": 70_000_000,
    "wireless_adb_targets": [],
    "wallpanel_ip": "",
    "wallpanel_port": 2971,
    "wallpanel_mac": "",
    "wallpanel_bright_awake": 220,
    "wallpanel_bright_standby": 70,
    "wallpanel_idle_sleep_sec": 90,
    "wallpanel_mode": "standby",
    "wallpanel_night_sleep": True,
    "wallpanel_night_start": "23:00",
    "wallpanel_night_end": "07:00",
    "weather_city": "",
}

WEATHER_CACHE_SEC = 900
_WEATHER_LOCK = threading.Lock()
_WEATHER_CACHE: dict[str, object] = {"ts": 0.0, "city_key": None, "data": None, "fetching": False}
_PHONE_BATT_LOCK = threading.Lock()
_PHONE_BATT: dict[str, object] = {
    "level": None,
    "charging": False,
    "ts": 0.0,
    "last_alert_state": "",
    "last_alert_ts": 0.0,
}


def _notify_mac(title: str, message: str) -> None:
    safe_t = str(title).replace("\\", "").replace('"', "'").replace("\n", " ")
    safe_m = str(message).replace("\\", "").replace('"', "'").replace("\n", " ")
    try:
        if IS_MAC:
            script = f'display notification "{safe_m}" with title "{safe_t}"'
            subprocess.run(
                ["/usr/bin/osascript", "-e", script],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2.0,
            )
            return
        if IS_LINUX:
            notify_bin = shutil.which("notify-send")
            if notify_bin:
                subprocess.run(
                    [notify_bin, "-a", "Android Desk Hub", safe_t, safe_m],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=2.0,
                )
            return
        if IS_WINDOWS:
            ps_script = (
                "Add-Type -AssemblyName System.Windows.Forms; "
                "Add-Type -AssemblyName System.Drawing; "
                "$n = New-Object System.Windows.Forms.NotifyIcon; "
                "$n.Icon = [System.Drawing.SystemIcons]::Information; "
                "$n.Visible = $true; "
                "$n.ShowBalloonTip(5000, $env:ADH_TITLE, $env:ADH_MSG, [System.Windows.Forms.ToolTipIcon]::Info); "
                "Start-Sleep -Milliseconds 500; "
                "$n.Dispose()"
            )
            env = os.environ.copy()
            env["ADH_TITLE"] = safe_t
            env["ADH_MSG"] = safe_m
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", ps_script],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5.0,
            )
    except Exception:
        pass


def record_phone_battery(level_raw: object, charging_raw: object) -> dict:
    level = max(0, min(100, int(round(float(level_raw)))))
    charging = bool(charging_raw)
    now = time.time()
    alert_title = ""
    alert_msg = ""

    with _PHONE_BATT_LOCK:
        _PHONE_BATT["level"] = level
        _PHONE_BATT["charging"] = charging
        _PHONE_BATT["ts"] = now

        new_state = ""
        if not charging and level <= 20:
            new_state = "low"
        elif charging and level >= 80:
            new_state = "high"

        prev_state = str(_PHONE_BATT["last_alert_state"] or "")
        last_ts = float(_PHONE_BATT["last_alert_ts"] or 0.0)
        if not new_state:
            _PHONE_BATT["last_alert_state"] = ""
        elif new_state != prev_state or (now - last_ts) >= 1800.0:
            _PHONE_BATT["last_alert_state"] = new_state
            _PHONE_BATT["last_alert_ts"] = now
            if new_state == "low":
                alert_title = "Điện thoại HUD sắp hết pin"
                alert_msg = f"Pin còn {level}% — Cắm sạc ngay để tránh sập nguồn."
            else:
                alert_title = "Điện thoại HUD đã sạc đủ pin"
                alert_msg = f"Pin đạt {level}% — Rút sạc để bảo vệ pin."

        snapshot = {
            "level": _PHONE_BATT["level"],
            "charging": _PHONE_BATT["charging"],
            "ts": _PHONE_BATT["ts"],
        }

    if alert_title:
        threading.Thread(target=_notify_mac, args=(alert_title, alert_msg), daemon=True).start()
    return snapshot


def get_phone_battery_snapshot() -> dict:
    with _PHONE_BATT_LOCK:
        return {
            "level": _PHONE_BATT["level"],
            "charging": _PHONE_BATT["charging"],
            "ts": _PHONE_BATT["ts"],
        }


def get_mac_volume() -> dict:
    try:
        if IS_MAC:
            out = subprocess.check_output(
                ["/usr/bin/osascript", "-e", "get volume settings"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=2.0,
            )
            m_v = re.search(r"output volume:(\d+)", out)
            m_m = re.search(r"output muted:(true|false)", out)
            return {
                "volume": int(m_v.group(1)) if m_v else None,
                "muted": bool(m_m and m_m.group(1) == "true"),
            }
        if IS_LINUX:
            if shutil.which("pactl"):
                v_out = subprocess.check_output(
                    ["pactl", "get-sink-volume", "@DEFAULT_SINK@"],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=2.0,
                )
                m_out = subprocess.check_output(
                    ["pactl", "get-sink-mute", "@DEFAULT_SINK@"],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=2.0,
                )
                m_v = re.search(r"(\d+)%", v_out)
                return {
                    "volume": int(m_v.group(1)) if m_v else None,
                    "muted": "yes" in m_out.lower(),
                }
            if shutil.which("amixer"):
                out = subprocess.check_output(
                    ["amixer", "get", "Master"],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=2.0,
                )
                m_v = re.search(r"\[(\d+)%\]", out)
                return {
                    "volume": int(m_v.group(1)) if m_v else None,
                    "muted": "[off]" in out.lower(),
                }
    except Exception:
        pass
    return {"volume": None, "muted": False}


def _launch_linux_app(cmds: list[str], desktop_name: str) -> None:
    for cmd in cmds:
        path = shutil.which(cmd)
        if path:
            subprocess.Popen(
                [path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return
    if shutil.which("gtk-launch"):
        subprocess.run(
            ["gtk-launch", desktop_name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3.0,
            check=True,
        )
        return
    raise RuntimeError(f"App not found: {desktop_name}")


def _launch_windows_app(bin_names: list[str], candidate_paths: list[Path]) -> None:
    for name in bin_names:
        found = shutil.which(name)
        if found:
            os.startfile(found)  # type: ignore[attr-defined]
            return
    for p in candidate_paths:
        if p.exists():
            os.startfile(str(p))  # type: ignore[attr-defined]
            return
    raise RuntimeError(f"App not found: {', '.join(bin_names)}")


def _windows_media_key(vk_code: int, count: int = 1) -> None:
    import ctypes

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    for _ in range(count):
        user32.keybd_event(vk_code, 0, 0, 0)
        user32.keybd_event(vk_code, 0, 2, 0)


_SYS_LOCK = threading.Lock()
_SYS_CACHE: dict[str, object] = {"ts": 0.0, "data": None}
_LINUX_CPU_PREV: tuple[int, int] | None = None
_WIN_CPU_PREV: tuple[int, int] | None = None
_MEDIA_LOCK = threading.Lock()
_MEDIA_CACHE: dict[str, object] = {"ts": 0.0, "data": None}


def _parse_mac_vm_stat(vm_out: str, total_bytes: int) -> tuple[int, float, float]:
    """Return (ram_pct, ram_used_gb, ram_total_gb) from macOS vm_stat output."""
    total_gb = round(total_bytes / (1024 ** 3), 1) if total_bytes > 0 else 0.0
    m_ps = re.search(r"page size of\s+(\d+)\s+bytes", vm_out or "")
    page_size = int(m_ps.group(1)) if m_ps else 4096

    def _pages(label: str) -> int:
        m = re.search(rf"{re.escape(label)}:\s+(\d+)", vm_out or "")
        return int(m.group(1)) if m else 0

    anon = _pages("Anonymous pages")
    purgeable = _pages("Pages purgeable")
    wired = _pages("Pages wired down")
    compressed = _pages("Pages occupied by compressor")
    active = _pages("Pages active")

    if anon > 0:
        used_pages = max(0, anon - purgeable) + wired + compressed
    else:
        used_pages = active + wired + compressed
    used_bytes = max(0, min(total_bytes, used_pages * page_size)) if total_bytes > 0 else used_pages * page_size
    used_gb = round(used_bytes / (1024 ** 3), 1)
    pct = max(0, min(100, round((used_bytes / total_bytes) * 100))) if total_bytes > 0 else 0
    return pct, used_gb, total_gb


def _parse_linux_meminfo(text: str) -> tuple[int, float, float]:
    """Return (ram_pct, ram_used_gb, ram_total_gb) from /proc/meminfo."""
    vals: dict[str, int] = {}
    for line in (text or "").splitlines():
        m = re.match(r"^(\w+):\s+(\d+)", line)
        if m:
            vals[m.group(1)] = int(m.group(2))
    total_kb = vals.get("MemTotal", 0)
    avail_kb = vals.get("MemAvailable", vals.get("MemFree", 0))
    used_kb = max(0, total_kb - avail_kb)
    total_gb = round(total_kb / (1024 ** 2), 1) if total_kb > 0 else 0.0
    used_gb = round(used_kb / (1024 ** 2), 1) if total_kb > 0 else 0.0
    pct = max(0, min(100, round((used_kb / total_kb) * 100))) if total_kb > 0 else 0
    return pct, used_gb, total_gb


def _get_host_label() -> str:
    if IS_MAC:
        try:
            out = subprocess.check_output(
                ["/usr/sbin/scutil", "--get", "LocalHostName"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=1.0,
            ).strip()
            if out and not out.isdigit():
                return out[:24]
        except Exception:
            pass
    raw = socket.gethostname().split(".")[0].strip()
    if raw and not raw.isdigit():
        return raw[:24]
    return "macOS" if IS_MAC else ("Windows" if IS_WINDOWS else "Linux")


def get_system_stats() -> dict:
    """Return lightweight cross-platform CPU/RAM/Disk/Battery/Uptime snapshot (cached 2.5s)."""
    global _LINUX_CPU_PREV, _WIN_CPU_PREV
    now = time.time()
    with _SYS_LOCK:
        cached = _SYS_CACHE.get("data")
        if cached is not None and (now - float(_SYS_CACHE.get("ts") or 0.0)) < 2.5:
            return cached  # type: ignore[return-value]

    cores = max(1, os.cpu_count() or 1)
    os_name = "macOS" if IS_MAC else ("Windows" if IS_WINDOWS else "Linux")
    cpu_pct = 0
    load_1m: float | None = None
    ram_pct = 0
    ram_used_gb = 0.0
    ram_total_gb = 0.0
    batt_pct: int | None = None
    batt_chg = False
    uptime_sec: int | None = None

    try:
        du = shutil.disk_usage(str(HOME))
        disk_total_gb = round(du.total / (1024 ** 3), 1)
        disk_free_gb = round(du.free / (1024 ** 3), 1)
        disk_pct = max(0, min(100, round((du.used / max(du.total, 1)) * 100)))
    except Exception:
        disk_total_gb = 0.0
        disk_free_gb = 0.0
        disk_pct = 0

    if IS_MAC:
        try:
            load_1m = round(os.getloadavg()[0], 2)
        except Exception:
            load_1m = None
        try:
            ps_out = subprocess.check_output(
                ["/bin/ps", "-A", "-o", "%cpu"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=1.5,
            )
            total_cpu = 0.0
            for ln in ps_out.splitlines()[1:]:
                s = ln.strip()
                if s:
                    try:
                        total_cpu += float(s)
                    except ValueError:
                        pass
            cpu_pct = max(0, min(100, round(total_cpu / cores)))
        except Exception:
            if load_1m is not None:
                cpu_pct = max(0, min(100, round((load_1m / cores) * 100)))

        try:
            mem_raw = subprocess.check_output(
                ["/usr/sbin/sysctl", "-n", "hw.memsize"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=1.2,
            ).strip()
            vm_out = subprocess.check_output(
                ["/usr/bin/vm_stat"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=1.2,
            )
            ram_pct, ram_used_gb, ram_total_gb = _parse_mac_vm_stat(vm_out, int(mem_raw))
        except Exception:
            pass

        try:
            b_out = subprocess.check_output(
                ["/usr/bin/pmset", "-g", "batt"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=1.2,
            )
            m_b = re.search(r"(\d+)%", b_out)
            if m_b:
                batt_pct = max(0, min(100, int(m_b.group(1))))
                low = b_out.lower()
                batt_chg = ("ac power" in low or "charging" in low or "charged" in low) and ("discharging" not in low)
        except Exception:
            pass

        try:
            bt_out = subprocess.check_output(
                ["/usr/sbin/sysctl", "-n", "kern.boottime"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=1.2,
            )
            m_u = re.search(r"sec\s*=\s*(\d+)", bt_out)
            if m_u:
                uptime_sec = max(0, int(now) - int(m_u.group(1)))
        except Exception:
            pass

    elif IS_LINUX:
        try:
            load_1m = round(os.getloadavg()[0], 2)
        except Exception:
            load_1m = None
        try:
            stat_line = Path("/proc/stat").read_text(encoding="utf-8").splitlines()[0]
            nums = [int(x) for x in stat_line.split()[1:9]]
            idle_val = nums[3] + (nums[4] if len(nums) > 4 else 0)
            total_val = sum(nums)
            if _LINUX_CPU_PREV is not None:
                d_idle = idle_val - _LINUX_CPU_PREV[0]
                d_total = total_val - _LINUX_CPU_PREV[1]
                if d_total > 0:
                    cpu_pct = max(0, min(100, round((1.0 - d_idle / d_total) * 100)))
            elif load_1m is not None:
                cpu_pct = max(0, min(100, round((load_1m / cores) * 100)))
            _LINUX_CPU_PREV = (idle_val, total_val)
        except Exception:
            pass
        try:
            ram_pct, ram_used_gb, ram_total_gb = _parse_linux_meminfo(Path("/proc/meminfo").read_text(encoding="utf-8"))
        except Exception:
            pass
        try:
            up_raw = Path("/proc/uptime").read_text(encoding="utf-8").split()[0]
            uptime_sec = max(0, int(float(up_raw)))
        except Exception:
            pass
        try:
            for bp in sorted(glob.glob("/sys/class/power_supply/BAT*")):
                cap_p = Path(bp) / "capacity"
                if cap_p.exists():
                    batt_pct = max(0, min(100, int(cap_p.read_text(encoding="utf-8").strip())))
                    st_p = Path(bp) / "status"
                    if st_p.exists():
                        st_s = st_p.read_text(encoding="utf-8").strip().lower()
                        batt_chg = st_s in ("charging", "full")
                    break
        except Exception:
            pass

    elif IS_WINDOWS:
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            ms = MEMORYSTATUSEX()
            ms.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):  # type: ignore[attr-defined]
                ram_total_gb = round(ms.ullTotalPhys / (1024 ** 3), 1)
                used_b = max(0, ms.ullTotalPhys - ms.ullAvailPhys)
                ram_used_gb = round(used_b / (1024 ** 3), 1)
                ram_pct = max(0, min(100, int(ms.dwMemoryLoad)))

            class FILETIME(ctypes.Structure):
                _fields_ = [("dwLowDateTime", ctypes.c_uint), ("dwHighDateTime", ctypes.c_uint)]

            ft_idle, ft_kernel, ft_user = FILETIME(), FILETIME(), FILETIME()
            if ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(ft_idle), ctypes.byref(ft_kernel), ctypes.byref(ft_user)):  # type: ignore[attr-defined]
                idle_t = (ft_idle.dwHighDateTime << 32) | ft_idle.dwLowDateTime
                tot_t = ((ft_kernel.dwHighDateTime << 32) | ft_kernel.dwLowDateTime) + ((ft_user.dwHighDateTime << 32) | ft_user.dwLowDateTime)
                if _WIN_CPU_PREV is not None:
                    d_i = idle_t - _WIN_CPU_PREV[0]
                    d_t = tot_t - _WIN_CPU_PREV[1]
                    if d_t > 0:
                        cpu_pct = max(0, min(100, round((1.0 - d_i / d_t) * 100)))
                _WIN_CPU_PREV = (idle_t, tot_t)

            class SYSTEM_POWER_STATUS(ctypes.Structure):
                _fields_ = [
                    ("ACLineStatus", ctypes.c_byte),
                    ("BatteryFlag", ctypes.c_byte),
                    ("BatteryLifePercent", ctypes.c_byte),
                    ("SystemStatusFlag", ctypes.c_byte),
                    ("BatteryLifeTime", ctypes.c_ulong),
                    ("BatteryFullLifeTime", ctypes.c_ulong),
                ]

            sps = SYSTEM_POWER_STATUS()
            if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(sps)):  # type: ignore[attr-defined]
                if not (sps.BatteryFlag & 128) and 0 <= sps.BatteryLifePercent <= 100:
                    batt_pct = int(sps.BatteryLifePercent)
                    batt_chg = sps.ACLineStatus == 1

            uptime_sec = int(ctypes.windll.kernel32.GetTickCount64() // 1000)  # type: ignore[attr-defined]
        except Exception:
            pass

    data = {
        "os": os_name,
        "host": _get_host_label(),
        "cpu_pct": cpu_pct,
        "cpu_cores": cores,
        "load_1m": load_1m,
        "ram_pct": ram_pct,
        "ram_used_gb": ram_used_gb,
        "ram_total_gb": ram_total_gb,
        "disk_pct": disk_pct,
        "disk_free_gb": disk_free_gb,
        "disk_total_gb": disk_total_gb,
        "battery_pct": batt_pct,
        "battery_charging": batt_chg,
        "uptime_sec": uptime_sec,
    }
    with _SYS_LOCK:
        _SYS_CACHE["ts"] = now
        _SYS_CACHE["data"] = data
    return data


def _running_mac_player() -> str | None:
    for app_name in ("Spotify", "Music"):
        try:
            r = subprocess.run(
                ["/usr/bin/pgrep", "-x", app_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=1.0,
            )
            if r.returncode == 0:
                return app_name
        except Exception:
            continue
    return None


def get_now_playing() -> dict:
    """Return currently playing track metadata without launching closed apps (cached 3s)."""
    now = time.time()
    with _MEDIA_LOCK:
        cached = _MEDIA_CACHE.get("data")
        if cached is not None and (now - float(_MEDIA_CACHE.get("ts") or 0.0)) < 3.0:
            return cached  # type: ignore[return-value]

    data = {"playing": False, "title": "", "artist": "", "app": ""}
    if IS_MAC:
        app_name = _running_mac_player()
        if app_name:
            script = (
                f'tell application "{app_name}"\n'
                'set ps to (player state as string)\n'
                'if ps is "stopped" then return "stopped||"\n'
                'set t to name of current track\n'
                'set a to artist of current track\n'
                'return ps & "|" & t & "|" & a\n'
                'end tell'
            )
            try:
                out = subprocess.check_output(
                    ["/usr/bin/osascript", "-e", script],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=1.2,
                ).strip()
                parts = out.split("|", 2)
                if len(parts) == 3:
                    data = {
                        "playing": parts[0].strip().lower() == "playing",
                        "title": parts[1].strip()[:80],
                        "artist": parts[2].strip()[:60],
                        "app": app_name,
                    }
            except Exception:
                pass
    elif IS_LINUX and shutil.which("playerctl"):
        try:
            out = subprocess.check_output(
                ["playerctl", "metadata", "--format", "{{status}}|{{title}}|{{artist}}"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=1.2,
            ).strip()
            parts = out.split("|", 2)
            if len(parts) == 3:
                data = {
                    "playing": parts[0].strip().lower() == "playing",
                    "title": parts[1].strip()[:80],
                    "artist": parts[2].strip()[:60],
                    "app": "playerctl",
                }
        except Exception:
            pass

    with _MEDIA_LOCK:
        _MEDIA_CACHE["ts"] = now
        _MEDIA_CACHE["data"] = data
    return data


def _invalidate_media_cache() -> None:
    with _MEDIA_LOCK:
        _MEDIA_CACHE["ts"] = 0.0


def run_mac_action(action: str) -> dict:
    act = str(action or "").strip()
    if IS_MAC:
        if act in ("media_prev", "media_play", "media_next"):
            app_name = _running_mac_player()
            if not app_name:
                return {"action": act, "label": "Mở Spotify/Music"}
            cmd_map = {
                "media_prev": ("previous track", "Bài trước"),
                "media_play": ("playpause", "Phát / Tạm dừng"),
                "media_next": ("next track", "Bài tiếp"),
            }
            as_cmd, lbl = cmd_map[act]
            subprocess.run(
                ["/usr/bin/osascript", "-e", f'tell application "{app_name}" to {as_cmd}'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2.0,
                check=True,
            )
            _invalidate_media_cache()
            return {"action": act, "label": lbl}
        if act == "mute":
            subprocess.run(
                ["/usr/bin/osascript", "-e", "set volume output muted (not (output muted of (get volume settings)))"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2.5,
                check=True,
            )
            vs = get_mac_volume()
            return {"action": act, "label": "Đã tắt tiếng" if vs["muted"] else "Đã bật tiếng", **vs}
        if act == "vol_down":
            subprocess.run(
                [
                    "/usr/bin/osascript",
                    "-e", "set v to (output volume of (get volume settings)) - 10",
                    "-e", "if v < 0 then set v to 0",
                    "-e", "set volume output volume v",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2.5,
                check=True,
            )
            vs = get_mac_volume()
            lbl = f"Âm lượng {vs['volume']}%" if vs["volume"] is not None else "Đã giảm âm"
            return {"action": act, "label": lbl, **vs}
        if act == "vol_up":
            subprocess.run(
                [
                    "/usr/bin/osascript",
                    "-e", "set v to (output volume of (get volume settings)) + 10",
                    "-e", "if v > 100 then set v to 100",
                    "-e", "set volume output volume v",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2.5,
                check=True,
            )
            vs = get_mac_volume()
            lbl = f"Âm lượng {vs['volume']}%" if vs["volume"] is not None else "Đã tăng âm"
            return {"action": act, "label": lbl, **vs}
        if act == "open_antigravity":
            subprocess.run(["/usr/bin/open", "-a", "Antigravity"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3.0, check=True)
            return {"action": act, "label": "Đã mở Antigravity"}
        if act == "open_claude":
            subprocess.run(["/usr/bin/open", "-a", "Claude"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3.0, check=True)
            return {"action": act, "label": "Đã mở Claude"}
        if act == "sleep_display":
            subprocess.run(["/usr/bin/pmset", "displaysleepnow"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3.0, check=True)
            return {"action": act, "label": "Đã tắt màn hình"}
        raise ValueError(f"Unsupported action: {act}")

    if IS_LINUX:
        if act in ("media_prev", "media_play", "media_next"):
            if not shutil.which("playerctl"):
                raise RuntimeError("Install playerctl for media controls")
            cmd_map = {
                "media_prev": ("previous", "Bài trước"),
                "media_play": ("play-pause", "Phát / Tạm dừng"),
                "media_next": ("next", "Bài tiếp"),
            }
            p_cmd, lbl = cmd_map[act]
            subprocess.run(["playerctl", p_cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.5, check=True)
            _invalidate_media_cache()
            return {"action": act, "label": lbl}
        if act == "mute":
            if shutil.which("pactl"):
                subprocess.run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.5, check=True)
            elif shutil.which("amixer"):
                subprocess.run(["amixer", "set", "Master", "toggle"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.5, check=True)
            else:
                raise RuntimeError("No audio tool found (pactl/amixer)")
            vs = get_mac_volume()
            return {"action": act, "label": "Đã tắt tiếng" if vs["muted"] else "Đã bật tiếng", **vs}
        if act == "vol_down":
            if shutil.which("pactl"):
                subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", "-10%"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.5, check=True)
            elif shutil.which("amixer"):
                subprocess.run(["amixer", "set", "Master", "10%-"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.5, check=True)
            else:
                raise RuntimeError("No audio tool found (pactl/amixer)")
            vs = get_mac_volume()
            lbl = f"Âm lượng {vs['volume']}%" if vs["volume"] is not None else "Đã giảm âm"
            return {"action": act, "label": lbl, **vs}
        if act == "vol_up":
            if shutil.which("pactl"):
                subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", "+10%"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.5, check=True)
            elif shutil.which("amixer"):
                subprocess.run(["amixer", "set", "Master", "10%+"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.5, check=True)
            else:
                raise RuntimeError("No audio tool found (pactl/amixer)")
            vs = get_mac_volume()
            lbl = f"Âm lượng {vs['volume']}%" if vs["volume"] is not None else "Đã tăng âm"
            return {"action": act, "label": lbl, **vs}
        if act == "open_antigravity":
            _launch_linux_app(["antigravity"], "antigravity")
            return {"action": act, "label": "Đã mở Antigravity"}
        if act == "open_claude":
            _launch_linux_app(["claude-desktop", "claude"], "claude-desktop")
            return {"action": act, "label": "Đã mở Claude"}
        if act == "sleep_display":
            attempts = [
                ["xset", "dpms", "force", "off"],
                [
                    "busctl", "--user", "set-property",
                    "org.gnome.Mutter.DisplayConfig",
                    "/org/gnome/Mutter/DisplayConfig",
                    "org.gnome.Mutter.DisplayConfig",
                    "PowerSaveMode", "i", "1",
                ],
                ["loginctl", "lock-session"],
            ]
            for cmd in attempts:
                if shutil.which(cmd[0]):
                    r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3.0)
                    if r.returncode == 0:
                        return {"action": act, "label": "Đã khóa màn hình" if cmd[0] == "loginctl" else "Đã tắt màn hình"}
            raise RuntimeError("No display sleep command available")
        raise ValueError(f"Unsupported action: {act}")

    if IS_WINDOWS:
        local_app = Path(os.environ.get("LOCALAPPDATA") or (HOME / "AppData" / "Local"))
        if act in ("media_prev", "media_play", "media_next"):
            vk_map = {
                "media_prev": (0xB1, "Bài trước"),
                "media_play": (0xB3, "Phát / Tạm dừng"),
                "media_next": (0xB0, "Bài tiếp"),
            }
            vk_code, lbl = vk_map[act]
            _windows_media_key(vk_code, 1)
            return {"action": act, "label": lbl}
        if act == "mute":
            _windows_media_key(0xAD, 1)
            return {"action": act, "label": "Đã chuyển tắt tiếng"}
        if act == "vol_down":
            _windows_media_key(0xAE, 5)
            return {"action": act, "label": "Đã giảm âm"}
        if act == "vol_up":
            _windows_media_key(0xAF, 5)
            return {"action": act, "label": "Đã tăng âm"}
        if act == "open_antigravity":
            _launch_windows_app(
                ["Antigravity", "antigravity"],
                [local_app / "Programs" / "Antigravity" / "Antigravity.exe"],
            )
            return {"action": act, "label": "Đã mở Antigravity"}
        if act == "open_claude":
            _launch_windows_app(
                ["Claude", "claude"],
                [local_app / "AnthropicClaude" / "claude.exe", local_app / "Programs" / "Claude" / "Claude.exe"],
            )
            return {"action": act, "label": "Đã mở Claude"}
        if act == "sleep_display":
            import ctypes

            ctypes.windll.user32.SendMessageW(0xFFFF, 0x0112, 0xF170, 2)  # type: ignore[attr-defined]
            return {"action": act, "label": "Đã tắt màn hình"}
        raise ValueError(f"Unsupported action: {act}")

    raise ValueError(f"Unsupported platform: {sys.platform}")

_FILE_CACHE: dict[str, tuple[int, int, list[dict]]] = {}
_DESKTOP_CACHE: tuple[int, int, dict | None] = (0, 0, None)
_CACHE_LOCK = threading.Lock()
_CONFIG_LOCK = threading.Lock()
_HID_RE = re.compile(r'"HIDIdleTime"\s*=\s*(\d+)')
_WAKE_STATE: dict[str, object] = {
    "enabled": os.environ.get("AUTO_WAKE", "1") != "0",
    "mac_idle_sec": 0.0,
    "adb_connected": False,
    "last_wake_ts": 0.0,
}


def get_mac_idle_seconds() -> float | None:
    """Return seconds since last keyboard/mouse input (macOS, Linux, Windows)."""
    try:
        if IS_MAC:
            out = subprocess.check_output(
                ["/usr/sbin/ioreg", "-c", "IOHIDSystem"],
                stderr=subprocess.DEVNULL,
                timeout=1.5,
                text=True,
            )
            m = _HID_RE.search(out)
            if m:
                return int(m.group(1)) / 1_000_000_000.0
            return None
        if IS_WINDOWS:
            import ctypes

            class LASTINPUTINFO(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

            lii = LASTINPUTINFO()
            lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
            if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):  # type: ignore[attr-defined]
                tick = ctypes.windll.kernel32.GetTickCount()  # type: ignore[attr-defined]
                elapsed_ms = (tick - lii.dwTime) & 0xFFFFFFFF
                return elapsed_ms / 1000.0
            return None
        if IS_LINUX:
            if shutil.which("xprintidle"):
                out = subprocess.check_output(
                    ["xprintidle"],
                    stderr=subprocess.DEVNULL,
                    timeout=1.5,
                    text=True,
                ).strip()
                if out.isdigit():
                    return int(out) / 1000.0
            if shutil.which("gdbus"):
                out = subprocess.check_output(
                    [
                        "gdbus", "call", "--session",
                        "--dest", "org.gnome.Mutter.IdleMonitor",
                        "--object-path", "/org/gnome/Mutter/IdleMonitor/Core",
                        "--method", "org.gnome.Mutter.IdleMonitor.GetIdletime",
                    ],
                    stderr=subprocess.DEVNULL,
                    timeout=1.5,
                    text=True,
                )
                m = re.search(r"uint64\s+(\d+)", out)
                if m:
                    return int(m.group(1)) / 1000.0
            if shutil.which("qdbus"):
                out = subprocess.check_output(
                    ["qdbus", "org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver.GetSessionIdleTime"],
                    stderr=subprocess.DEVNULL,
                    timeout=1.5,
                    text=True,
                ).strip()
                if out.isdigit():
                    return int(out) / 1000.0
    except Exception:
        pass
    return None


def find_adb() -> str | None:
    candidates: list[str | None] = [shutil.which("adb")]
    if IS_MAC:
        candidates.extend(["/opt/homebrew/bin/adb", "/usr/local/bin/adb"])
    elif IS_WINDOWS:
        local_app = os.environ.get("LOCALAPPDATA") or str(HOME / "AppData" / "Local")
        candidates.append(str(Path(local_app) / "Android" / "Sdk" / "platform-tools" / "adb.exe"))
    for candidate in candidates:
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def get_connected_adb_serials(adb_bin: str) -> list[str]:
    try:
        out = subprocess.check_output(
            [adb_bin, "devices"],
            stderr=subprocess.DEVNULL,
            timeout=2.0,
            text=True,
        )
        serials = []
        for line in out.splitlines()[1:]:
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1] == "device":
                serials.append(parts[0])
        return serials
    except Exception:
        return []


def remember_wireless_target(target: str) -> None:
    if ":" not in target:
        return
    cfg = load_config()
    targets = list(cfg.get("wireless_adb_targets") or [])
    if target in targets:
        if targets[0] == target:
            return
        targets.remove(target)
    targets.insert(0, target)
    save_config({"wireless_adb_targets": targets[:5]})


def get_phone_wifi_ip(adb_bin: str, serial: str) -> str | None:
    try:
        out = subprocess.check_output(
            [adb_bin, "-s", serial, "shell", "ip addr show wlan0"],
            stderr=subprocess.DEVNULL,
            timeout=2.0,
            text=True,
        )
        m = re.search(r"inet\s+(\d+\.\d+\.\d+\.\d+)/", out)
        if m:
            return m.group(1)
    except Exception:
        pass
    return None


def discover_mdns_targets(adb_bin: str) -> list[str]:
    """Discover Android 11+ Wireless Debugging devices via adb mdns services."""
    targets: list[str] = []
    try:
        out = subprocess.check_output(
            [adb_bin, "mdns", "services"],
            stderr=subprocess.DEVNULL,
            timeout=2.0,
            text=True,
        )
        for line in out.splitlines():
            if "_adb-tls-connect._tcp" in line:
                m = re.search(r"(\d+\.\d+\.\d+\.\d+:\d+)", line)
                if m and m.group(1) not in targets:
                    targets.append(m.group(1))
    except Exception:
        pass
    return targets


def try_auto_reconnect(adb_bin: str, existing_serials: list[str]) -> list[str]:
    """Auto-connect saved wireless targets and mDNS-discovered devices when none are online."""
    cfg = load_config()
    candidates: list[str] = []
    for t in (cfg.get("wireless_adb_targets") or []):
        if t not in candidates and t not in existing_serials:
            candidates.append(t)
    for t in discover_mdns_targets(adb_bin):
        if t not in candidates and t not in existing_serials:
            candidates.append(t)

    for target in candidates:
        try:
            subprocess.run(
                [adb_bin, "connect", target],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3.0,
            )
        except Exception:
            pass
    return get_connected_adb_serials(adb_bin) if candidates else existing_serials


def activity_wake_loop(port: int) -> None:
    """Wake connected Android screen (USB or Wi-Fi ADB) whenever Mac keyboard/mouse is active."""
    active_window = float(os.environ.get("WAKE_IDLE_THRESHOLD", "25"))
    poke_interval = float(os.environ.get("WAKE_POKE_INTERVAL", "16"))
    reconnect_interval = 15.0
    was_active = False
    last_poke = 0.0
    last_reconnect = 0.0
    last_serials: set[str] = set()
    usb_provisioned: set[str] = set()

    while True:
        time.sleep(1.5)
        idle = get_mac_idle_seconds()
        if idle is None:
            continue
        _WAKE_STATE["mac_idle_sec"] = round(idle, 1)

        adb_bin = find_adb()
        if not adb_bin:
            _WAKE_STATE["adb_connected"] = False
            continue

        now = time.time()
        serials = get_connected_adb_serials(adb_bin)

        # Auto-reconnect saved Wi-Fi / mDNS targets when disconnected
        if not serials and (now - last_reconnect >= reconnect_interval):
            last_reconnect = now
            serials = try_auto_reconnect(adb_bin, serials)

        _WAKE_STATE["adb_connected"] = bool(serials)
        _WAKE_STATE["devices"] = serials
        if not serials:
            last_serials = set()
            was_active = False
            continue

        # Handle newly attached devices (save wireless targets, auto-enable tcpip on USB)
        cur_set = set(serials)
        for s in cur_set - last_serials:
            if ":" in s:
                try:
                    remember_wireless_target(s)
                except Exception:
                    pass
            try:
                subprocess.run([adb_bin, "-s", s, "shell", "svc", "power", "stayon", "false"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3.0)
                if ":" not in s:
                    subprocess.run([adb_bin, "-s", s, "reverse", f"tcp:{port}", f"tcp:{port}"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3.0)
                    # Auto-provision wireless ADB tcpip:5555 once per USB attach
                    if s not in usb_provisioned:
                        usb_provisioned.add(s)
                        wifi_ip = get_phone_wifi_ip(adb_bin, s)
                        if wifi_ip:
                            target = f"{wifi_ip}:5555"
                            remember_wireless_target(target)
                            if target not in cur_set:
                                subprocess.run([adb_bin, "-s", s, "tcpip", "5555"],
                                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3.0)
                                time.sleep(1.0)
                                subprocess.run([adb_bin, "connect", target],
                                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3.0)
            except Exception:
                pass

        # Clean up usb_provisioned when cable is unplugged
        usb_provisioned &= {s for s in cur_set if ":" not in s}
        last_serials = cur_set

        is_active = idle < active_window
        just_resumed = is_active and (not was_active or idle < 3.0)
        needs_keepalive = is_active and (now - last_poke >= poke_interval)

        if (just_resumed and (now - last_poke >= 3.0)) or needs_keepalive:
            # Prefer waking wireless or USB once (avoid waking same phone twice if both attached)
            targets_to_wake = [s for s in serials if ":" not in s] or serials
            for s in targets_to_wake:
                try:
                    subprocess.run(
                        [adb_bin, "-s", s, "shell", "input", "keyevent", "KEYCODE_WAKEUP"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=2.0,
                    )
                except Exception:
                    pass
            last_poke = now
            _WAKE_STATE["last_wake_ts"] = now

        was_active = is_active


def detect_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.2)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    if IS_MAC:
        for iface in ("en0", "en1"):
            try:
                ip = subprocess.check_output(
                    ["ipconfig", "getifaddr", iface],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=1.0,
                ).strip()
                if ip:
                    return ip
            except Exception:
                continue
    return "127.0.0.1"


def _normalize_mac(mac_str: str) -> str:
    parts = [p.strip().lower() for p in re.split(r"[:\-]", (mac_str or "").strip()) if p.strip()]
    if len(parts) != 6:
        return ""
    try:
        return ":".join(f"{int(p, 16):02x}" for p in parts)
    except ValueError:
        return ""


def _parse_arp_output(out: str, target_mac: str) -> str | None:
    norm_target = _normalize_mac(target_mac)
    if not norm_target:
        return None
    for line in (out or "").splitlines():
        m = re.search(r"\((\d+\.\d+\.\d+\.\d+)\)\s+at\s+([0-9a-fA-F:]+)", line)
        if not m:
            m = re.search(r"^(\d+\.\d+\.\d+\.\d+)\s+.*\blladdr\s+([0-9a-fA-F:]+)", line.strip())
        if not m:
            m = re.search(r"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F]{2}(?:-[0-9a-fA-F]{2}){5})\b", line)
        if not m:
            continue
        ip, mac = m.group(1), m.group(2)
        if _normalize_mac(mac) == norm_target:
            return ip
    return None


def _discover_ip_from_arp(target_mac: str) -> str | None:
    if not _normalize_mac(target_mac):
        return None
    cmds: list[list[str]] = []
    if IS_MAC:
        cmds.append(["/usr/sbin/arp", "-an"])
    elif IS_LINUX:
        if shutil.which("ip"):
            cmds.append(["ip", "neigh", "show"])
        if shutil.which("arp"):
            cmds.append(["arp", "-an"])
    elif IS_WINDOWS:
        cmds.append(["arp", "-a"])
    for cmd in cmds:
        try:
            out = subprocess.check_output(
                cmd,
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=2.0,
            )
            ip = _parse_arp_output(out, target_mac)
            if ip:
                return ip
        except Exception:
            continue
    return None


def _discover_wallpanel_on_subnet(lan_ip: str, wp_port: int, target_mac: str = "") -> str | None:
    """Probe the local /24 subnet for WallPanel HTTP REST API when ARP cache is cold."""
    if not lan_ip or lan_ip.startswith("127."):
        return None
    octets = lan_ip.split(".")
    if len(octets) != 4:
        return None
    prefix = ".".join(octets[:3]) + "."

    def _probe(host_num: int) -> str | None:
        ip = f"{prefix}{host_num}"
        if ip == lan_ip:
            return None
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.35)
        try:
            if s.connect_ex((ip, wp_port)) == 0:
                return ip
        except OSError:
            pass
        finally:
            s.close()
        return None

    with ThreadPoolExecutor(max_workers=48) as ex:
        hits = [ip for ip in ex.map(_probe, range(1, 255)) if ip]
    if not hits:
        return None

    time.sleep(0.15)

    def _verify(ip: str) -> bool:
        for attempt in range(2):
            if isinstance(_wallpanel_state(ip, wp_port), dict):
                return True
            if attempt == 0:
                time.sleep(0.2)
        return False

    if target_mac:
        arp_ip = _discover_ip_from_arp(target_mac)
        if arp_ip and arp_ip in hits and _verify(arp_ip):
            return arp_ip
    for ip in hits:
        if _verify(ip):
            return ip
    return None


def _wallpanel_cmd(ip: str, port: int, payload: dict) -> bool:
    if not ip:
        return False
    url = f"http://{ip}:{port}/api/command"
    body = json.dumps(payload).encode("utf-8")
    try:
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


def _wallpanel_state(ip: str, port: int) -> dict | None:
    if not ip:
        return None
    url = f"http://{ip}:{port}/api/state"
    try:
        with urllib.request.urlopen(url, timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return None


def _wallpanel_set_screen(
    ip: str,
    port: int,
    wake: bool,
    target_bright: int,
    target_url: str = "",
    force_wake_cmd: bool = False,
) -> bool:
    if wake:
        if force_wake_cmd:
            payload: dict[str, object] = {"wake": True, "brightness": target_bright}
            if target_url:
                payload["url"] = target_url
            return _wallpanel_cmd(ip, port, payload)
        return _wallpanel_cmd(ip, port, {"brightness": target_bright})
    return _wallpanel_cmd(ip, port, {"wake": False, "brightness": 1})


def _is_night_window(now_dt: datetime, start_hhmm: str, end_hhmm: str) -> bool:
    try:
        sh, sm = (int(x) for x in str(start_hhmm).strip().split(":", 1))
        eh, em = (int(x) for x in str(end_hhmm).strip().split(":", 1))
    except Exception:
        return False
    cur = now_dt.hour * 60 + now_dt.minute
    start = sh * 60 + sm
    end = eh * 60 + em
    if start == end:
        return False
    if start < end:
        return start <= cur < end
    return cur >= start or cur < end


def _wmo_info(code: int, is_day: bool) -> tuple[str, str]:
    if code == 0:
        return ("Trời quang", "clear_day" if is_day else "clear_night")
    if code == 1:
        return ("Ít mây", "partly_day" if is_day else "partly_night")
    if code == 2:
        return ("Mây rải rác", "partly_day" if is_day else "partly_night")
    if code == 3:
        return ("Nhiều mây", "cloudy")
    if code in (45, 48):
        return ("Sương mù", "fog")
    if code in (51, 53, 55, 56, 57):
        return ("Mưa phùn", "drizzle")
    if code in (61, 80):
        return ("Mưa nhẹ", "rain")
    if code in (63, 81):
        return ("Mưa vừa", "rain")
    if code in (65, 66, 67, 82):
        return ("Mưa to", "heavy_rain")
    if code in (71, 73, 75, 77, 85, 86):
        return ("Tuyết rơi", "cloudy")
    if code in (95, 96, 99):
        return ("Mưa dông", "storm")
    return ("Có mây", "cloudy")


def _pretty_city_name(name: str) -> str:
    raw = str(name or "").strip()
    if not raw:
        return "TP. Hồ Chí Minh"
    low = raw.lower()
    mapping = {
        "ho chi minh city": "TP. Hồ Chí Minh",
        "ho chi minh": "TP. Hồ Chí Minh",
        "thành phố hồ chí minh": "TP. Hồ Chí Minh",
        "tp. hồ chí minh": "TP. Hồ Chí Minh",
        "tphcm": "TP. Hồ Chí Minh",
        "saigon": "TP. Hồ Chí Minh",
        "hanoi": "Hà Nội",
        "ha noi": "Hà Nội",
        "da nang": "Đà Nẵng",
        "danang": "Đà Nẵng",
        "haiphong": "Hải Phòng",
        "hai phong": "Hải Phòng",
        "can tho": "Cần Thơ",
    }
    return mapping.get(low, raw)


def _http_get_json(url: str, timeout: float = 5.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "android-desk-hub/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _resolve_weather_location(city_query: str) -> tuple[float, float, str, str]:
    cq = str(city_query or "").strip()
    if cq:
        try:
            url = (
                "https://geocoding-api.open-meteo.com/v1/search?name="
                + quote(cq)
                + "&count=1&language=vi&format=json"
            )
            data = _http_get_json(url, timeout=5.0)
            results = data.get("results") if isinstance(data, dict) else None
            if isinstance(results, list) and results:
                r = results[0]
                return (
                    float(r["latitude"]),
                    float(r["longitude"]),
                    _pretty_city_name(r.get("name") or cq),
                    str(r.get("country_code") or ""),
                )
        except Exception:
            pass

    try:
        geo = _http_get_json("https://get.geojs.io/v1/ip/geo.json", timeout=4.0)
        if isinstance(geo, dict) and geo.get("latitude") and geo.get("longitude"):
            return (
                float(geo["latitude"]),
                float(geo["longitude"]),
                _pretty_city_name(geo.get("city") or geo.get("region") or ""),
                str(geo.get("country_code") or ""),
            )
    except Exception:
        pass

    try:
        geo = _http_get_json("https://ipwho.is/", timeout=4.0)
        if isinstance(geo, dict) and geo.get("success", True) and geo.get("latitude") is not None and geo.get("longitude") is not None:
            return (
                float(geo["latitude"]),
                float(geo["longitude"]),
                _pretty_city_name(geo.get("city") or geo.get("region") or ""),
                str(geo.get("country_code") or ""),
            )
    except Exception:
        pass

    return (10.8231, 106.6297, "TP. Hồ Chí Minh", "VN")


def _aqi_info(us_aqi: float) -> tuple[str, str]:
    v = float(us_aqi)
    if v <= 50:
        return ("Tốt", "ok")
    if v <= 100:
        return ("Trung bình", "warn")
    if v <= 150:
        return ("Kém", "danger")
    if v <= 200:
        return ("Xấu", "danger")
    return ("Rất xấu", "danger")


def _fetch_weather_sync(city_query: str) -> dict:
    lat, lon, city_name, country_code = _resolve_weather_location(city_query)
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat:.4f}&longitude={lon:.4f}"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,weather_code,wind_speed_10m"
        "&hourly=temperature_2m,precipitation_probability,weather_code,uv_index,is_day"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,uv_index_max"
        "&timezone=auto&forecast_days=2"
    )
    data = _http_get_json(url, timeout=6.0)
    cur = data.get("current") or {}
    hr = data.get("hourly") or {}
    dy = data.get("daily") or {}

    hr_times = hr.get("time") or []
    hr_temps = hr.get("temperature_2m") or []
    hr_probs = hr.get("precipitation_probability") or []
    hr_codes = hr.get("weather_code") or []
    hr_uvs = hr.get("uv_index") or []
    hr_days = hr.get("is_day") or []

    cur_prefix = str(cur.get("time") or "")[:13]
    cur_idx = 0
    if cur_prefix and hr_times:
        for i, t_str in enumerate(hr_times):
            if str(t_str).startswith(cur_prefix):
                cur_idx = i
                break

    def _at(arr: list, idx: int, default=0):
        if 0 <= idx < len(arr) and arr[idx] is not None:
            return arr[idx]
        return default

    is_day_now = bool(int(_at([cur.get("is_day")], 0, 1)))
    wmo_now = int(cur.get("weather_code") or 0)
    desc_now, icon_now = _wmo_info(wmo_now, is_day_now)
    uv_now = float(_at(hr_uvs, cur_idx, 0.0) or 0.0)
    rain_prob_now = int(round(float(_at(hr_probs, cur_idx, 0.0) or 0.0)))

    hourly_items = []
    for offset in (2, 4, 6, 8):
        idx = min(cur_idx + offset, len(hr_times) - 1) if hr_times else -1
        if idx < 0:
            break
        t_str = str(hr_times[idx])
        hh = t_str[11:13] if len(t_str) >= 13 else "--"
        h_is_day = bool(int(_at(hr_days, idx, 1)))
        h_code = int(_at(hr_codes, idx, 0) or 0)
        _, h_icon = _wmo_info(h_code, h_is_day)
        hourly_items.append({
            "hour": hh + "h",
            "temp_c": int(round(float(_at(hr_temps, idx, 0.0)))),
            "rain_prob": int(round(float(_at(hr_probs, idx, 0.0)))),
            "icon": h_icon,
        })

    first_rain_hh = None
    max_rain_12h = 0
    for offset in range(1, 13):
        idx = cur_idx + offset
        if idx >= len(hr_times):
            break
        prob = int(round(float(_at(hr_probs, idx, 0.0))))
        if prob > max_rain_12h:
            max_rain_12h = prob
        if first_rain_hh is None and prob >= 40:
            t_str = str(hr_times[idx])
            first_rain_hh = t_str[11:13] if len(t_str) >= 13 else "--"

    if first_rain_hh is not None:
        advice = {"level": "rain", "text": f"Có thể mưa lúc {first_rain_hh}:00 (cao nhất {max_rain_12h}%)"}
    elif uv_now >= 8.0:
        advice = {"level": "uv", "text": f"UV cao ({uv_now:.0f}) — nên che nắng"}
    else:
        advice = {"level": "ok", "text": "Trời khô ráo trong 12 giờ tới"}

    dy_max = dy.get("temperature_2m_max") or []
    dy_min = dy.get("temperature_2m_min") or []
    today_high = int(round(float(_at(dy_max, 0, cur.get("temperature_2m") or 0))))
    today_low = int(round(float(_at(dy_min, 0, cur.get("temperature_2m") or 0))))
    air_quality = None
    try:
        aq_url = (
            f"https://air-quality-api.open-meteo.com/v1/air-quality?latitude={lat:.4f}&longitude={lon:.4f}"
            "&current=us_aqi,pm2_5,pm10&timezone=auto"
        )
        aq_data = _http_get_json(aq_url, timeout=5.0)
        aq_cur = aq_data.get("current") if isinstance(aq_data, dict) else None
        if isinstance(aq_cur, dict) and aq_cur.get("us_aqi") is not None:
            us_aqi = float(aq_cur["us_aqi"])
            pm2_5 = float(aq_cur.get("pm2_5") or 0.0)
            pm10 = float(aq_cur.get("pm10") or 0.0)
            aq_label, aq_level = _aqi_info(us_aqi)
            air_quality = {
                "us_aqi": int(round(us_aqi)),
                "pm2_5": round(pm2_5, 1),
                "pm10": round(pm10, 1),
                "label": aq_label,
                "level": aq_level,
            }
    except Exception:
        air_quality = None
    now_ts = time.time()

    return {
        "city": city_name,
        "country": country_code,
        "lat": round(lat, 4),
        "lon": round(lon, 4),
        "updated_hm": datetime.fromtimestamp(now_ts, tz=LOCAL_TZ).strftime("%H:%M"),
        "updated_ts": now_ts,
        "current": {
            "temp_c": int(round(float(cur.get("temperature_2m") or 0))),
            "feels_like_c": int(round(float(cur.get("apparent_temperature") or 0))),
            "humidity": int(round(float(cur.get("relative_humidity_2m") or 0))),
            "wind_kmh": int(round(float(cur.get("wind_speed_10m") or 0))),
            "rain_prob": rain_prob_now,
            "uv_index": round(uv_now, 1),
            "desc": desc_now,
            "icon": icon_now,
            "is_day": is_day_now,
            "today_high": today_high,
            "today_low": today_low,
        },
        "air_quality": air_quality,
        "advice": advice,
        "hourly": hourly_items,
        "error": None,
    }


def _trigger_weather_refresh(city_query: str, force: bool = False) -> None:
    with _WEATHER_LOCK:
        if _WEATHER_CACHE["fetching"]:
            return
        now_ts = time.time()
        if (
            not force
            and _WEATHER_CACHE["data"] is not None
            and _WEATHER_CACHE["city_key"] == city_query
            and (now_ts - float(_WEATHER_CACHE["ts"] or 0.0)) < WEATHER_CACHE_SEC
        ):
            return
        _WEATHER_CACHE["fetching"] = True

    def _worker() -> None:
        try:
            payload = _fetch_weather_sync(city_query)
            with _WEATHER_LOCK:
                _WEATHER_CACHE["data"] = payload
                _WEATHER_CACHE["city_key"] = city_query
                _WEATHER_CACHE["ts"] = time.time()
        except Exception:
            pass
        finally:
            with _WEATHER_LOCK:
                _WEATHER_CACHE["fetching"] = False

    threading.Thread(target=_worker, daemon=True).start()


def get_weather_cached() -> dict | None:
    cfg = load_config()
    city_key = str(cfg.get("weather_city") or "").strip()
    now_ts = time.time()
    need_refresh = False
    with _WEATHER_LOCK:
        data = _WEATHER_CACHE["data"]
        if (
            data is None
            or _WEATHER_CACHE["city_key"] != city_key
            or (now_ts - float(_WEATHER_CACHE["ts"] or 0.0)) >= WEATHER_CACHE_SEC
        ):
            need_refresh = True
    if need_refresh:
        _trigger_weather_refresh(city_key, force=False)
    return data if isinstance(data, dict) else None


def get_weather_payload(force: bool = False) -> dict:
    cfg = load_config()
    city_key = str(cfg.get("weather_city") or "").strip()
    now_ts = time.time()
    with _WEATHER_LOCK:
        cached = _WEATHER_CACHE["data"]
        cached_city = _WEATHER_CACHE["city_key"]
        cached_ts = float(_WEATHER_CACHE["ts"] or 0.0)

    is_fresh = isinstance(cached, dict) and cached_city == city_key and (now_ts - cached_ts) < WEATHER_CACHE_SEC
    if is_fresh and not force:
        return cached
    if not force and isinstance(cached, dict) and cached_city == city_key:
        _trigger_weather_refresh(city_key, force=False)
        return cached

    try:
        payload = _fetch_weather_sync(city_key)
        with _WEATHER_LOCK:
            _WEATHER_CACHE["data"] = payload
            _WEATHER_CACHE["city_key"] = city_key
            _WEATHER_CACHE["ts"] = time.time()
        return payload
    except Exception as exc:
        if isinstance(cached, dict):
            res = dict(cached)
            res["error"] = str(exc)
            return res
        return {
            "city": _pretty_city_name(city_key) if city_key else "Thời tiết",
            "country": "",
            "updated_hm": "--:--",
            "updated_ts": 0,
            "current": None,
            "advice": {"level": "ok", "text": "Không tải được dữ liệu thời tiết"},
            "hourly": [],
            "error": str(exc),
        }


def wallpanel_sync_loop(port: int) -> None:
    """Sync Android WallPanel screen wake/sleep, StandBy clock mode, brightness, and URL with Mac activity."""
    cfg_init = load_config()
    state = "awake"
    active_ip = str(cfg_init.get("wallpanel_ip") or "").strip()
    last_wake_ts = 0.0
    last_bright_sent = -1
    last_url_check_ts = 0.0
    last_url_push_ts = 0.0
    last_subnet_scan_ts = 0.0

    while True:
        try:
            cfg = load_config()
            idle = get_mac_idle_seconds()
            if idle is not None:
                now = time.time()
                now_dt = datetime.now(LOCAL_TZ)
                wp_port = int(cfg.get("wallpanel_port", 2971))
                wp_mac = str(cfg.get("wallpanel_mac") or "").strip()
                bright_awake = int(cfg.get("wallpanel_bright_awake", 220))
                bright_standby = int(cfg.get("wallpanel_bright_standby", 70))
                sleep_after = int(cfg.get("wallpanel_idle_sleep_sec", 90))
                mode = str(cfg.get("wallpanel_mode") or "standby")
                if mode not in ("standby", "always_ai", "always_clock", "always_minimal", "sleep"):
                    mode = "standby"
                night_sleep = bool(cfg.get("wallpanel_night_sleep", True))
                in_night = _is_night_window(
                    now_dt,
                    str(cfg.get("wallpanel_night_start") or "23:00"),
                    str(cfg.get("wallpanel_night_end") or "07:00"),
                )
                cfg_ip = str(cfg.get("wallpanel_ip") or "").strip()
                if cfg_ip and cfg_ip != active_ip:
                    active_ip = cfg_ip

                if (mode == "sleep" and idle >= sleep_after) or (night_sleep and in_night and idle >= sleep_after):
                    should_sleep = True
                    desired_state = "asleep"
                    view_mode = "minimal"
                    target_bright = 1
                else:
                    should_sleep = False
                    if mode == "always_ai":
                        desired_state = "awake"
                        view_mode = "ai"
                        target_bright = bright_awake
                    elif mode == "always_minimal":
                        desired_state = "standby"
                        view_mode = "minimal"
                        target_bright = bright_awake if idle < sleep_after else bright_standby
                    elif mode == "always_clock":
                        desired_state = "standby"
                        view_mode = "clock"
                        target_bright = bright_awake if idle < sleep_after else bright_standby
                    else:
                        if idle < sleep_after:
                            desired_state = "awake"
                            view_mode = "ai"
                            target_bright = bright_awake
                        else:
                            desired_state = "standby"
                            view_mode = "minimal"
                            target_bright = bright_standby

                if not active_ip and not wp_mac:
                    state = desired_state
                elif should_sleep:
                    if state != "asleep":
                        state = "asleep"
                        last_bright_sent = 1
                        _wallpanel_set_screen(active_ip, wp_port, False, 1)
                else:
                    lan_ip = detect_lan_ip()
                    target_url = f"http://{lan_ip}:{port}" if (lan_ip and not lan_ip.startswith("127.")) else ""
                    wp_st = None
                    if (now - last_url_check_ts) >= 15.0 or last_wake_ts == 0.0:
                        last_url_check_ts = now
                        wp_st = _wallpanel_state(active_ip, wp_port)
                        if wp_st is None:
                            discovered = _discover_ip_from_arp(wp_mac) if wp_mac else None
                            if not discovered and (now - last_subnet_scan_ts) >= 45.0:
                                last_subnet_scan_ts = now
                                discovered = _discover_wallpanel_on_subnet(lan_ip, wp_port, wp_mac)
                            if discovered and discovered != active_ip:
                                active_ip = discovered
                                save_config({"wallpanel_ip": active_ip})
                                wp_st = _wallpanel_state(active_ip, wp_port)

                    screen_is_off = isinstance(wp_st, dict) and (wp_st.get("screenOn") is False)
                    need_wake_cmd = (state == "asleep") or screen_is_off
                    need_bright_cmd = (last_bright_sent != target_bright) or (state != desired_state) or (last_wake_ts == 0.0)

                    url_pushed_now = False
                    if need_wake_cmd:
                        if _wallpanel_set_screen(
                            active_ip,
                            wp_port,
                            True,
                            target_bright,
                            target_url=target_url,
                            force_wake_cmd=True,
                        ):
                            state = desired_state
                            last_wake_ts = now
                            last_bright_sent = target_bright
                            if target_url:
                                last_url_push_ts = now
                                url_pushed_now = True
                    elif need_bright_cmd:
                        if _wallpanel_set_screen(
                            active_ip,
                            wp_port,
                            True,
                            target_bright,
                            force_wake_cmd=False,
                        ):
                            state = desired_state
                            last_wake_ts = now
                            last_bright_sent = target_bright

                    if not url_pushed_now and target_url and isinstance(wp_st, dict):
                        cur_url = str(wp_st.get("currentUrl") or "").strip()
                        if cur_url.rstrip("/") != target_url.rstrip("/") and (now - last_url_push_ts) >= 15.0:
                            if _wallpanel_cmd(active_ip, wp_port, {"url": target_url}):
                                last_url_push_ts = now

                _WAKE_STATE["wallpanel"] = {
                    "ip": active_ip,
                    "port": wp_port,
                    "state": state,
                    "mode": mode,
                    "view_mode": view_mode,
                    "sleep_after_sec": sleep_after,
                    "night_sleep": night_sleep,
                    "bright_awake": bright_awake,
                    "bright_standby": bright_standby,
                    "last_wake_ts": last_wake_ts,
                }
        except Exception:
            pass
        time.sleep(2.0)


def load_config() -> dict:
    with _CONFIG_LOCK:
        cfg = dict(DEFAULT_CONFIG)
        if CONFIG_PATH.exists():
            try:
                saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    cfg.update(saved)
            except Exception:
                pass
        return cfg


def save_config(updates: dict) -> dict:
    with _CONFIG_LOCK:
        cfg = dict(DEFAULT_CONFIG)
        if CONFIG_PATH.exists():
            try:
                saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    cfg.update(saved)
            except Exception:
                pass

        if "claude_plan" in updates and updates["claude_plan"] in PLAN_PRESETS["claude"]:
            plan = updates["claude_plan"]
            cfg["claude_plan"] = plan
            cfg["claude_5h_eff"] = PLAN_PRESETS["claude"][plan]["h5_eff"]
            cfg["claude_weekly_eff"] = PLAN_PRESETS["claude"][plan]["weekly_eff"]

        if "agy_plan" in updates and updates["agy_plan"] in PLAN_PRESETS["antigravity"]:
            plan = updates["agy_plan"]
            cfg["agy_plan"] = plan
            cfg["agy_5h_eff"] = PLAN_PRESETS["antigravity"][plan]["h5_eff"]
            cfg["agy_weekly_eff"] = PLAN_PRESETS["antigravity"][plan]["weekly_eff"]

        if "wireless_adb_targets" in updates and isinstance(updates["wireless_adb_targets"], list):
            seen: list[str] = []
            for t in updates["wireless_adb_targets"]:
                s = str(t).strip()
                if s and ":" in s and s not in seen:
                    seen.append(s)
            cfg["wireless_adb_targets"] = seen[:5]

        if "wallpanel_ip" in updates:
            cfg["wallpanel_ip"] = str(updates["wallpanel_ip"] or "").strip()
        if "wallpanel_mac" in updates:
            cfg["wallpanel_mac"] = str(updates["wallpanel_mac"] or "").strip()
        if "wallpanel_port" in updates:
            try:
                cfg["wallpanel_port"] = max(1024, min(65535, int(updates["wallpanel_port"])))
            except (TypeError, ValueError):
                pass
        if "wallpanel_bright_awake" in updates:
            try:
                cfg["wallpanel_bright_awake"] = max(20, min(255, int(updates["wallpanel_bright_awake"])))
            except (TypeError, ValueError):
                pass
        if "wallpanel_bright_standby" in updates:
            try:
                cfg["wallpanel_bright_standby"] = max(20, min(255, int(updates["wallpanel_bright_standby"])))
            except (TypeError, ValueError):
                pass
        if "wallpanel_idle_sleep_sec" in updates:
            try:
                cfg["wallpanel_idle_sleep_sec"] = max(15, min(3600, int(updates["wallpanel_idle_sleep_sec"])))
            except (TypeError, ValueError):
                pass
        if "wallpanel_mode" in updates and str(updates["wallpanel_mode"]) in ("standby", "always_ai", "always_clock", "sleep"):
            cfg["wallpanel_mode"] = str(updates["wallpanel_mode"])
        if "wallpanel_night_sleep" in updates:
            val = updates["wallpanel_night_sleep"]
            cfg["wallpanel_night_sleep"] = (val.strip().lower() in ("1", "true", "yes", "on")) if isinstance(val, str) else bool(val)
        if "wallpanel_night_start" in updates and re.match(r"^\d{1,2}:\d{2}$", str(updates["wallpanel_night_start"]).strip()):
            cfg["wallpanel_night_start"] = str(updates["wallpanel_night_start"]).strip()
        if "wallpanel_night_end" in updates and re.match(r"^\d{1,2}:\d{2}$", str(updates["wallpanel_night_end"]).strip()):
            cfg["wallpanel_night_end"] = str(updates["wallpanel_night_end"]).strip()
        if "weather_city" in updates:
            cfg["weather_city"] = str(updates["weather_city"] or "").strip()[:80]

        CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        return cfg


def parse_iso_local(ts: str | None) -> datetime | None:
    if not ts or not isinstance(ts, str):
        return None
    try:
        if ts.endswith("Z"):
            ts = ts[:-1] + "+00:00"
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(LOCAL_TZ)
    except Exception:
        return None


def pretty_model(raw: str | None) -> str:
    if not raw:
        return ""
    low = raw.lower()
    if low.startswith("gemini-"):
        parts = raw.split("-")
        if len(parts) >= 4 and parts[2] in ("neon", "carbon", "helium", "hydrogen", "pro", "flash"):
            return f"Gemini {parts[2].capitalize()} ({parts[3].capitalize()})"
        return " ".join(p.capitalize() for p in parts)
    if low.startswith("claude-"):
        parts = raw.split("-")
        if len(parts) >= 4 and parts[2].isdigit() and parts[3].isdigit():
            return f"Claude {parts[1].capitalize()} {parts[2]}.{parts[3]}"
        if len(parts) >= 3 and parts[2].isdigit():
            return f"Claude {parts[1].capitalize()} {parts[2]}"
        return " ".join(p.capitalize() for p in parts[:3])
    return raw


def effective_tokens(inp: int, c_write: int, c_read: int, out: int) -> int:
    return int(round(inp + c_write * 1.25 + c_read * 0.10 + out * 5.0))


def load_claude_desktop_usage() -> dict | None:
    """Read official Claude Desktop plan-usage-history.json (fh = 5h %, sd = 7d weekly %)."""
    global _DESKTOP_CACHE
    if not CLAUDE_DESKTOP_USAGE.exists():
        return None
    try:
        st = os.stat(CLAUDE_DESKTOP_USAGE)
    except OSError:
        return None

    with _CACHE_LOCK:
        if _DESKTOP_CACHE[0] == st.st_mtime_ns and _DESKTOP_CACHE[1] == st.st_size:
            return _DESKTOP_CACHE[2]

    result = None
    try:
        data = json.loads(CLAUDE_DESKTOP_USAGE.read_text(encoding="utf-8"))
        samples = data.get("samples") if isinstance(data, dict) else None
        if isinstance(samples, list) and samples:
            valid = [s for s in samples if isinstance(s, dict) and isinstance(s.get("u"), dict) and s.get("t")]
            if valid:
                latest = max(valid, key=lambda s: s["t"])
                u = latest["u"]
                sample_ts = float(latest["t"]) / 1000.0
                sample_dt = datetime.fromtimestamp(sample_ts, tz=LOCAL_TZ)

                # Detect most recent weekly reset (drop in sd by >= 10%)
                ordered = sorted(valid, key=lambda s: s["t"])
                last_sd_reset_ts = 0.0
                for prev, cur in zip(ordered, ordered[1:]):
                    p_sd = prev["u"].get("sd")
                    c_sd = cur["u"].get("sd")
                    if isinstance(p_sd, (int, float)) and isinstance(c_sd, (int, float)) and (p_sd - c_sd) >= 10:
                        last_sd_reset_ts = float(cur["t"]) / 1000.0

                result = {
                    "fh": float(u.get("fh", 0)),
                    "sd": float(u.get("sd", 0)),
                    "sample_ts": sample_ts,
                    "sample_time": sample_dt.strftime("%H:%M"),
                    "sample_date": sample_dt.strftime("%d/%m"),
                    "sample_count": len(valid),
                    "last_sd_reset_ts": last_sd_reset_ts,
                }
    except Exception:
        result = None

    with _CACHE_LOCK:
        _DESKTOP_CACHE = (st.st_mtime_ns, st.st_size, result)
    return result


def parse_claude_file(path: str) -> list[dict]:
    p = Path(path)
    dedup: dict[str, dict] = {}
    fallback_idx = 0
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if '"usage"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                if not isinstance(d, dict) or d.get("type") != "assistant":
                    continue
                msg = d.get("message")
                if not isinstance(msg, dict):
                    continue
                usage = msg.get("usage")
                if not isinstance(usage, dict):
                    continue
                dt = parse_iso_local(d.get("timestamp"))
                if dt is None:
                    continue

                inp = int(usage.get("input_tokens") or 0)
                out = int(usage.get("output_tokens") or 0)
                c_read = int(usage.get("cache_read_input_tokens") or 0)
                c_write = int(usage.get("cache_creation_input_tokens") or 0)
                total = inp + out + c_read + c_write
                if total <= 0:
                    continue

                session_id = str(d.get("sessionId") or p.stem)
                msg_id = msg.get("id") or d.get("requestId")
                key = f"{session_id}:{msg_id}" if msg_id else f"{session_id}:#{(fallback_idx := fallback_idx + 1)}"

                prev = dedup.get(key)
                if prev is None or total >= prev["total"]:
                    dedup[key] = {
                        "provider": "claude",
                        "session_id": session_id,
                        "model": pretty_model(msg.get("model")),
                        "ts": dt.timestamp(),
                        "day": dt.strftime("%Y-%m-%d"),
                        "input": inp,
                        "cache_read": c_read,
                        "cache_write": c_write,
                        "output": out,
                        "total": total,
                        "eff": effective_tokens(inp, c_write, c_read, out),
                        "context": inp + c_read + c_write,
                    }
    except Exception:
        return []
    return list(dedup.values())


def parse_agy_file(path: str) -> list[dict]:
    p = Path(path)
    try:
        rel = p.relative_to(AGY_BRAIN_ROOT)
        conv_id = rel.parts[0] if rel.parts else p.stem
    except Exception:
        conv_id = p.stem

    records: list[dict] = []
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if '"PLANNER_RESPONSE"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                if not isinstance(d, dict) or d.get("type") != "PLANNER_RESPONSE":
                    continue
                dt = parse_iso_local(d.get("created_at"))
                if dt is None:
                    continue

                inp = int(d.get("input_tokens") or 0)
                c_read = int(d.get("cache_read_tokens") or 0)
                out = int(d.get("output_tokens") or 0)
                total = inp + c_read + out
                if total <= 0:
                    continue

                records.append({
                    "provider": "antigravity",
                    "session_id": conv_id,
                    "model": pretty_model(d.get("model")),
                    "ts": dt.timestamp(),
                    "day": dt.strftime("%Y-%m-%d"),
                    "input": inp,
                    "cache_read": c_read,
                    "cache_write": 0,
                    "output": out,
                    "total": total,
                    "eff": effective_tokens(inp, 0, c_read, out),
                    "context": inp + c_read,
                })
    except Exception:
        return []
    return records


def load_all_records() -> list[dict]:
    claude_files = glob.glob(str(CLAUDE_ROOT / "**" / "*.jsonl"), recursive=True) if CLAUDE_ROOT.exists() else []
    agy_files = glob.glob(str(AGY_BRAIN_ROOT / "*" / ".system_generated" / "logs" / "transcript.jsonl")) if AGY_BRAIN_ROOT.exists() else []

    active_paths: set[str] = set()
    all_records: list[dict] = []

    with _CACHE_LOCK:
        for kind, paths in (("claude", claude_files), ("agy", agy_files)):
            for path in paths:
                active_paths.add(path)
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                cached = _FILE_CACHE.get(path)
                if cached and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
                    recs = cached[2]
                else:
                    recs = parse_claude_file(path) if kind == "claude" else parse_agy_file(path)
                    _FILE_CACHE[path] = (st.st_mtime_ns, st.st_size, recs)
                all_records.extend(recs)

        for k in [k for k in _FILE_CACHE if k not in active_paths]:
            del _FILE_CACHE[k]

    return all_records


def compute_quota(
    records: list[dict],
    now_ts: float,
    limit_5h: int,
    limit_wk: int,
    plan_name: str,
    desktop_usage: dict | None = None,
) -> dict:
    recs = sorted(records, key=lambda r: r["ts"])
    window_5h = 5 * 3600.0
    window_7d = 7 * 86400.0

    # Active 5-hour session block from local logs
    block_start = 0.0
    recent_24h = [r for r in recs if r["ts"] >= now_ts - 86400.0]
    for r in recent_24h:
        if block_start == 0.0 or (r["ts"] - block_start) >= window_5h:
            block_start = r["ts"]

    if block_start > 0.0 and (now_ts - block_start) < window_5h:
        h5_recs = [r for r in recent_24h if r["ts"] >= block_start]
        h5_reset_sec = max(0, int((block_start + window_5h) - now_ts))
    else:
        h5_recs = []
        h5_reset_sec = 0

    wk_cutoff = now_ts - window_7d
    wk_recs = [r for r in recs if r["ts"] >= wk_cutoff]
    wk_reset_sec = max(0, int((wk_recs[0]["ts"] + window_7d) - now_ts)) if wk_recs else 0

    h5_eff = sum(r["eff"] for r in h5_recs)
    h5_total = sum(r["total"] for r in h5_recs)
    wk_eff = sum(r["eff"] for r in wk_recs)
    wk_total = sum(r["total"] for r in wk_recs)

    # Defaults from local logs
    source_tag = f"Local · {plan_name}"
    h5_used_pct = min(100.0, round((h5_eff / max(limit_5h, 1)) * 100.0, 1))
    wk_used_pct = min(100.0, round((wk_eff / max(limit_wk, 1)) * 100.0, 1))
    synced_label = ""

    # If official Claude Desktop plan-usage-history.json exists, use its real server %!
    if desktop_usage is not None:
        source_tag = "Claude Desktop"
        sample_ts = desktop_usage["sample_ts"]
        sample_age = max(0.0, now_ts - sample_ts)
        synced_label = f"Desktop {desktop_usage['sample_time']}"

        # Official 5h % (if sample is >5h old and no new local turns, 5h window has reset to 0%)
        if sample_age >= window_5h and not h5_recs:
            h5_used_pct = 0.0
        else:
            # Add any extra local Claude Code delta since the Desktop sample
            delta_h5_eff = sum(r["eff"] for r in h5_recs if r["ts"] > sample_ts)
            delta_h5_pct = (delta_h5_eff / max(limit_5h, 1)) * 100.0
            h5_used_pct = min(100.0, round(desktop_usage["fh"] + delta_h5_pct, 1))
            if h5_reset_sec == 0 and desktop_usage["fh"] > 0 and sample_age < window_5h:
                h5_reset_sec = max(0, int((sample_ts + window_5h) - now_ts))

        # Official 7-day weekly %
        delta_wk_eff = sum(r["eff"] for r in wk_recs if r["ts"] > sample_ts)
        delta_wk_pct = (delta_wk_eff / max(limit_wk, 1)) * 100.0
        wk_used_pct = min(100.0, round(desktop_usage["sd"] + delta_wk_pct, 1))

        # Estimate weekly reset from last observed weekly reset in plan-usage-history.json
        if desktop_usage.get("last_sd_reset_ts"):
            next_reset = desktop_usage["last_sd_reset_ts"] + window_7d
            while next_reset <= now_ts:
                next_reset += window_7d
            wk_reset_sec = max(0, int(next_reset - now_ts))

    h5_rem_pct = round(max(0.0, 100.0 - h5_used_pct), 1)
    wk_rem_pct = round(max(0.0, 100.0 - wk_used_pct), 1)

    last_r = recs[-1] if recs else None
    last_ts = last_r["ts"] if last_r else 0.0
    if desktop_usage is not None:
        last_ts = max(last_ts, desktop_usage["sample_ts"])
    active = (now_ts - (last_r["ts"] if last_r else 0.0)) <= 180.0 if last_r else False
    burn_15m = sum(r["total"] for r in h5_recs if r["ts"] >= now_ts - 900.0)

    prompt_wk = sum(r["input"] + r["cache_read"] + r["cache_write"] for r in wk_recs)
    cache_wk = sum(r["cache_read"] for r in wk_recs)
    cache_hit = round((cache_wk / prompt_wk) * 100.0, 1) if prompt_wk > 0 else 0.0

    return {
        "plan": source_tag,
        "official": desktop_usage is not None,
        "synced_label": synced_label,
        "active": active,
        "last_ts": last_ts,
        "last_model": last_r["model"] if last_r else "",
        "last_context": last_r["context"] if last_r else 0,
        "burn_rate_tpm": round(burn_15m / 15.0),
        "cache_hit_pct": cache_hit,
        "h5": {
            "used_pct": h5_used_pct,
            "remaining_pct": h5_rem_pct,
            "used_eff": h5_eff,
            "limit_eff": limit_5h,
            "used_total": h5_total,
            "turns": len(h5_recs),
            "reset_in_sec": h5_reset_sec,
        },
        "weekly": {
            "used_pct": wk_used_pct,
            "remaining_pct": wk_rem_pct,
            "used_eff": wk_eff,
            "limit_eff": limit_wk,
            "used_total": wk_total,
            "turns": len(wk_recs),
            "reset_in_sec": wk_reset_sec,
        },
    }


def build_metrics() -> dict:
    now = datetime.now(LOCAL_TZ)
    now_ts = now.timestamp()
    today_str = now.strftime("%Y-%m-%d")

    cfg = load_config()
    records = load_all_records()
    desktop_usage = load_claude_desktop_usage()

    claude_recs = [r for r in records if r["provider"] == "claude"]
    agy_recs = [r for r in records if r["provider"] == "antigravity"]

    claude_q = compute_quota(
        claude_recs,
        now_ts,
        cfg["claude_5h_eff"],
        cfg["claude_weekly_eff"],
        cfg["claude_plan"],
        desktop_usage=desktop_usage,
    )
    agy_q = compute_quota(
        agy_recs,
        now_ts,
        cfg["agy_5h_eff"],
        cfg["agy_weekly_eff"],
        cfg["agy_plan"],
        desktop_usage=None,
    )

    today_total = sum(r["total"] for r in records if r["day"] == today_str)

    return {
        "updated_at": now.strftime("%H:%M:%S"),
        "date": today_str,
        "host": socket.gethostname().split(".")[0],
        "active": claude_q["active"] or agy_q["active"],
        "today_total": today_total,
        "burn_rate_tpm": claude_q["burn_rate_tpm"] + agy_q["burn_rate_tpm"],
        "claude": claude_q,
        "antigravity": agy_q,
        "weather": get_weather_cached(),
        "phone_battery": get_phone_battery_snapshot(),
        "system": get_system_stats(),
        "media": get_now_playing(),
        "wake": dict(_WAKE_STATE),
        "config": cfg,
        "presets": PLAN_PRESETS,
    }


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        pass

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            try:
                self._send(200, INDEX_HTML_PATH.read_bytes(), "text/html; charset=utf-8")
            except OSError as exc:
                self._send(500, f"Missing index.html: {exc}".encode(), "text/plain")
            return

        if parsed.path == "/api/metrics":
            client_ip = self.client_address[0] if self.client_address else ""
            ua = (self.headers.get("User-Agent") or "").lower()
            if (
                client_ip
                and client_ip not in ("127.0.0.1", "::1")
                and "android" in ua
                and not str(load_config().get("wallpanel_ip") or "").strip()
                and client_ip != detect_lan_ip()
            ):
                save_config({"wallpanel_ip": client_ip})
            payload = json.dumps(build_metrics(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self._send(200, payload, "application/json; charset=utf-8")
            return

        if parsed.path == "/api/weather":
            qs = parse_qs(parsed.query)
            force = str((qs.get("force") or ["0"])[0]).strip().lower() in ("1", "true", "yes")
            payload = json.dumps(get_weather_payload(force=force), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self._send(200, payload, "application/json; charset=utf-8")
            return

        if parsed.path == "/api/system":
            payload = json.dumps(get_system_stats(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self._send(200, payload, "application/json; charset=utf-8")
            return

        if parsed.path == "/api/health":
            self._send(200, b'{"ok":true}', "application/json")
            return

        self._send(404, b"Not Found", "text/plain")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/api/mac-action", "/api/host-action"):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(min(length, 2048))
                body = json.loads(raw.decode("utf-8")) if raw else {}
                res = run_mac_action(body.get("action") if isinstance(body, dict) else "")
                payload = json.dumps({"ok": True, **res}, ensure_ascii=False).encode("utf-8")
                self._send(200, payload, "application/json; charset=utf-8")
            except Exception as exc:
                self._send(400, json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
            return

        if parsed.path == "/api/phone-battery":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(min(length, 2048))
                body = json.loads(raw.decode("utf-8")) if raw else {}
                ua = (self.headers.get("User-Agent") or "").lower()
                if "android" in ua and isinstance(body, dict) and body.get("level") is not None:
                    snap = record_phone_battery(body.get("level"), body.get("charging", False))
                else:
                    snap = get_phone_battery_snapshot()
                payload = json.dumps({"ok": True, "phone_battery": snap}).encode("utf-8")
                self._send(200, payload, "application/json")
            except Exception as exc:
                self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), "application/json")
            return

        if parsed.path == "/api/config":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(min(length, 8192))
                body = json.loads(raw.decode("utf-8")) if raw else {}
                old_city = str(load_config().get("weather_city") or "")
                cfg = save_config(body if isinstance(body, dict) else {})
                if str(cfg.get("weather_city") or "") != old_city:
                    with _WEATHER_LOCK:
                        _WEATHER_CACHE["ts"] = 0.0
                        _WEATHER_CACHE["city_key"] = None
                    _trigger_weather_refresh(str(cfg.get("weather_city") or ""), force=True)
                payload = json.dumps({"ok": True, "config": cfg}).encode("utf-8")
                self._send(200, payload, "application/json")
            except Exception as exc:
                self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), "application/json")
            return

        self._send(404, b"Not Found", "text/plain")


def main() -> None:
    port = int(os.environ.get("PORT", "8787"))
    host = os.environ.get("HOST", "0.0.0.0")
    if _WAKE_STATE["enabled"]:
        t = threading.Thread(target=activity_wake_loop, args=(port,), daemon=True)
        t.start()
        tw = threading.Thread(target=wallpanel_sync_loop, args=(port,), daemon=True)
        tw.start()
    threading.Thread(target=lambda: get_weather_payload(force=True), daemon=True).start()
    server = ThreadingHTTPServer((host, port), DashboardHandler)
    print(f"Android Desk Hub running at http://{host}:{port} (auto-wake={_WAKE_STATE['enabled']})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
