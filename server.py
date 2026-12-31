#!/usr/bin/env python3
"""
Lightweight AI Quota & Token Monitor Server (Claude Desktop + Claude Code + Antigravity)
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
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

HOME = Path.home()
CLAUDE_ROOT = HOME / ".claude" / "projects"
CLAUDE_DESKTOP_USAGE = HOME / "Library" / "Application Support" / "Claude" / "plan-usage-history.json"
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
}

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
    """Return seconds since last macOS keyboard/mouse input (no Accessibility permission needed)."""
    try:
        out = subprocess.check_output(
            ["/usr/sbin/ioreg", "-c", "IOHIDSystem"],
            stderr=subprocess.DEVNULL,
            timeout=1.5,
            text=True,
        )
        m = _HID_RE.search(out)
        if m:
            return int(m.group(1)) / 1_000_000_000.0
    except Exception:
        pass
    return None


def find_adb() -> str | None:
    for candidate in ("/opt/homebrew/bin/adb", "/usr/local/bin/adb", shutil.which("adb")):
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
            payload = json.dumps(build_metrics(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self._send(200, payload, "application/json; charset=utf-8")
            return

        if parsed.path == "/api/health":
            self._send(200, b'{"ok":true}', "application/json")
            return

        self._send(404, b"Not Found", "text/plain")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/config":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(min(length, 8192))
                body = json.loads(raw.decode("utf-8")) if raw else {}
                cfg = save_config(body if isinstance(body, dict) else {})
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
    server = ThreadingHTTPServer((host, port), DashboardHandler)
    print(f"AI Quota Monitor running at http://{host}:{port} (auto-wake={_WAKE_STATE['enabled']})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
