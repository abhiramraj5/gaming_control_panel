"""Safe, reversible, journal-backed gaming session background service & RAM/VRAM optimizer.

Read-only by default: scans running services/processes and shows exact RAM MB freed potential.
Only pauses explicitly allowlisted Tier 1/2 services when user permission + --confirm are provided,
recording exact prior state into .tmp/session_restore_journal.json for 1-click restoration after gaming.
"""

from __future__ import annotations

import ctypes
import datetime
import json
import pathlib
import subprocess
import sys
from typing import Any

from .paths import DATA_DIR
from .paths import USER_DATA_DIR
DEFAULT_JOURNAL_PATH = USER_DATA_DIR / "session_restore_journal.json"


def _load_service_catalog() -> dict[str, Any]:
    p = DATA_DIR / "services_and_bloatware.json"
    if not p.is_file():
        return {"never_touch_services": [], "safe_pause_services": [], "heavy_background_process_hints": []}
    return json.loads(p.read_text(encoding="utf-8"))


def is_admin() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _query_running_services(names: list[str]) -> dict[str, dict[str, str]]:
    if sys.platform != "win32" or not names:
        return {}
    escaped = ",".join(f"'{n}'" for n in names)
    ps = (
        f"$items = @({escaped}); "
        "Get-Service -Name $items -ErrorAction SilentlyContinue | "
        "Select-Object Name, Status, StartType | ConvertTo-Json -Compress"
    )
    try:
        out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps], text=True, timeout=8, stderr=subprocess.DEVNULL).strip()
        if not out:
            return {}
        data = json.loads(out)
        if isinstance(data, dict):
            data = [data]
        return {
            str(row["Name"]): {"status": str(row["Status"]), "start_type": str(row["StartType"])}
            for row in data
            if "Name" in row
        }
    except Exception:
        return {}


def _query_heavy_processes(hints: list[dict[str, str]]) -> list[dict[str, Any]]:
    if sys.platform != "win32" or not hints:
        return []
    ps = (
        "Get-Process -ErrorAction SilentlyContinue | "
        "Group-Object ProcessName | "
        "ForEach-Object { [pscustomobject]@{Name=$_.Name; Count=$_.Count; RAM_MB=[math]::Round(($_.Group | Measure-Object WorkingSet64 -Sum).Sum / 1MB, 1)} } | "
        "Sort-Object RAM_MB -Descending | Select-Object -First 40 | ConvertTo-Json -Compress"
    )
    try:
        out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps], text=True, timeout=8, stderr=subprocess.DEVNULL).strip()
        if not out:
            return []
        data = json.loads(out)
        if isinstance(data, dict):
            data = [data]
    except Exception:
        return []

    found: list[dict[str, Any]] = []
    for proc in data:
        pname = str(proc.get("Name", "")).lower()
        # Never tell users to kill Windows/app WebView2 runtime host!
        if "webview2" in pname:
            continue
        for h in hints:
            if h["match"].lower() in pname:
                found.append({
                    "process": proc.get("Name"),
                    "label": h["label"],
                    "instances": int(proc.get("Count", 1)),
                    "ram_mb": float(proc.get("RAM_MB", 0.0)),
                    "advice": h["advice"],
                })
                break
    return found


def scan_session_candidates() -> dict[str, Any]:
    """Read-only scan of safe-to-pause Windows services + heavy RAM/VRAM background apps."""
    cat = _load_service_catalog()
    never_set = {s.lower() for s in cat.get("never_touch_services", [])}
    safe_defs = [s for s in cat.get("safe_pause_services", []) if s["name"].lower() not in never_set]
    names = [s["name"] for s in safe_defs]
    states = _query_running_services(names)

    pauseable: list[dict[str, Any]] = []
    for s in safe_defs:
        st = states.get(s["name"])
        if st and st["status"].lower() in ("running", "4"):
            pauseable.append({
                "name": s["name"],
                "tier": s["tier"],
                "label": s["label"],
                "status": "Running",
                "start_type": st["start_type"],
                "benefit": s["benefit"],
                "caveat": s["caveat"],
            })

    heavy = _query_heavy_processes(cat.get("heavy_background_process_hints", []))
    est_ram = round(sum(float(x["ram_mb"]) for x in heavy), 1)
    return {
        "is_admin": is_admin(),
        "pauseable_running_services": pauseable,
        "heavy_background_apps": heavy,
        "estimated_app_ram_mb": est_ram,
        "note": (
            "Service pause/restore needs Administrator privileges and explicit user --confirm. "
            "Heavy apps (browsers/Discord/Teams/Wallpaper Engine) are advisory only — close them yourself so no unsaved work is lost."
        ),
    }


def start_gaming_session(
    selected_services: list[str] | None = None,
    confirm: bool = False,
    allow_service_pause: bool = False,
    journal_path: pathlib.Path | None = None,
    _runner=None,
) -> dict[str, Any]:
    """Pause explicitly allowed Tier 1/2 services and save exact prior state to restore journal."""
    cat = _load_service_catalog()
    never_set = {s.lower() for s in cat.get("never_touch_services", [])}
    allowed_map = {s["name"].lower(): s["name"] for s in cat.get("safe_pause_services", []) if s["name"].lower() not in never_set}

    if not allow_service_pause or not confirm:
        return {
            "paused": [],
            "dry_run": True,
            "reason": "Requires user permission (allow_service_pause=true) AND explicit --confirm.",
        }

    targets: list[str] = []
    if selected_services:
        for req in selected_services:
            canon = allowed_map.get(req.strip().lower())
            if canon:
                targets.append(canon)
    else:
        # Default safe subset only: tier1_safe (never auto-pause OEM audio unless user picks it!)
        targets = [s["name"] for s in cat.get("safe_pause_services", []) if s["tier"] == "tier1_safe" and s["name"].lower() not in never_set]

    if not targets:
        return {"paused": [], "dry_run": False, "reason": "No allowlisted services selected."}

    if _runner is None and not is_admin():
        return {"paused": [], "dry_run": False, "reason": "Administrator rights required to pause Windows services. Re-run terminal as Admin."}

    jp = journal_path or DEFAULT_JOURNAL_PATH
    journal: list[dict[str, str]] = []
    failed: list[dict[str, str]] = []

    states = _query_running_services(targets) if _runner is None else {t: {"status": "Running", "start_type": "Automatic"} for t in targets}
    for name in targets:
        st = states.get(name)
        if not st or st["status"].lower() not in ("running", "4"):
            continue
        try:
            if _runner is not None:
                _runner("stop", name)
            else:
                subprocess.check_call(
                    ["powershell", "-NoProfile", "-Command", f"Stop-Service -Name '{name}' -Force -ErrorAction Stop"],
                    timeout=10,
                    stderr=subprocess.DEVNULL,
                )
            journal.append({"name": name, "prior_status": "Running", "prior_start_type": st["start_type"]})
        except Exception as exc:
            failed.append({"name": name, "error": str(exc)})

    if journal:
        jp.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "created_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "services": journal,
        }
        jp.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    return {"paused": [j["name"] for j in journal], "failed": failed, "journal_saved": bool(journal)}


def restore_gaming_session(
    confirm: bool = False,
    journal_path: pathlib.Path | None = None,
    _runner=None,
) -> dict[str, Any]:
    """Restart every service recorded in session_restore_journal.json back to its prior state."""
    jp = journal_path or DEFAULT_JOURNAL_PATH
    if not jp.is_file():
        return {"restored": [], "reason": "No active session restore journal found."}
    if not confirm:
        data = json.loads(jp.read_text(encoding="utf-8"))
        return {"dry_run": True, "would_restore": [s["name"] for s in data.get("services", [])], "reason": "Pass --confirm to restart services."}
    if _runner is None and not is_admin():
        return {"restored": [], "reason": "Administrator rights required to restart Windows services."}

    data = json.loads(jp.read_text(encoding="utf-8"))
    restored: list[str] = []
    failed: list[dict[str, str]] = []
    for entry in data.get("services", []):
        name = str(entry.get("name", ""))
        if not name:
            continue
        try:
            if _runner is not None:
                _runner("start", name)
            else:
                subprocess.check_call(
                    ["powershell", "-NoProfile", "-Command", f"Start-Service -Name '{name}' -ErrorAction Stop"],
                    timeout=10,
                    stderr=subprocess.DEVNULL,
                )
            restored.append(name)
        except Exception as exc:
            failed.append({"name": name, "error": str(exc)})

    if not failed:
        try:
            jp.unlink()
        except OSError:
            pass
    return {"restored": restored, "failed": failed, "journal_cleared": not failed}
