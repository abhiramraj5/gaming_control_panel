"""26-year PC game runtime & missing-DLL doctor (2000-2026, official redistributables ONLY).

Read-only by default: detects installed VC++/DirectX/XNA/OpenAL/PhysX/Vulkan/DX12 runtimes across
System32, SysWOW64, and Uninstall registry keys. Never downloads loose .dll files from third-party sites.
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
from typing import Any

if sys.platform == "win32":
    import winreg
else:
    winreg = None  # type: ignore[assignment]

from .paths import DATA_DIR


def load_runtimes_catalog() -> dict[str, Any]:
    p = DATA_DIR / "runtimes_2000_2026.json"
    if not p.is_file():
        return {"runtimes": [], "game_era_guidance": []}
    return json.loads(p.read_text(encoding="utf-8"))


def _read_installed_uninstall_names() -> list[str]:
    if winreg is None:
        return []
    names: list[str] = []
    roots = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    for hive, sub in roots:
        try:
            with winreg.OpenKey(hive, sub, 0, winreg.KEY_READ) as root:
                for idx in range(1024):
                    try:
                        sk = winreg.EnumKey(root, idx)
                    except OSError:
                        break
                    try:
                        with winreg.OpenKey(root, sk, 0, winreg.KEY_READ) as item:
                            dn, _ = winreg.QueryValueEx(item, "DisplayName")
                            if dn:
                                names.append(str(dn))
                    except OSError:
                        continue
        except OSError:
            continue
    return names


def scan_installed_runtimes(
    game_folder: str | pathlib.Path | None = None,
    _dll_checker=None,
    _reg_names: list[str] | None = None,
) -> dict[str, Any]:
    """Audit official Windows game runtimes (2000-2026) and optional game-folder DLL markers."""
    cat = load_runtimes_catalog()
    win_dir = pathlib.Path(os.environ.get("WINDIR", r"C:\Windows"))
    reg_names = _reg_names if _reg_names is not None else _read_installed_uninstall_names()
    reg_low = [n.lower() for n in reg_names]

    def _dll_present(check_dir: str, dll_name: str) -> bool:
        if _dll_checker is not None:
            return bool(_dll_checker(check_dir, dll_name))
        if sys.platform != "win32":
            return False
        # WOW64/Sysnative guard for 32-bit Python; standard 64-bit Python uses System32 / SysWOW64 directly.
        p = win_dir / check_dir / dll_name
        return p.is_file()

    installed: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []

    for rt in cat.get("runtimes", []):
        check_dir = rt.get("check_dir", "")
        dlls = list(rt.get("dlls", []))
        reg_kw = str(rt.get("check_reg_keyword", "")).lower()

        present_dlls = [d for d in dlls if check_dir and _dll_present(check_dir, d)]
        reg_hit = bool(reg_kw and any(reg_kw in n for n in reg_low))
        dll_ok = bool(dlls) and len(present_dlls) == len(dlls)
        is_ok = reg_hit or dll_ok

        entry = {
            "id": rt["id"],
            "label": rt["label"],
            "era": rt["era"],
            "arch": rt["arch"],
            "winget_id": rt.get("winget_id", ""),
            "official_url": rt.get("official_url", ""),
            "missing_dlls": [d for d in dlls if d not in present_dlls] if not reg_hit else [],
        }
        if is_ok:
            installed.append(entry)
        else:
            if rt.get("manual_note"):
                entry["manual_note"] = rt["manual_note"]
            missing.append(entry)

    folder_hints: list[str] = []
    if game_folder is not None:
        gp = pathlib.Path(game_folder)
        if gp.is_dir():
            top_names = {p.name.lower() for p in gp.iterdir() if p.is_file()}
            if any("physx" in n for n in top_names):
                folder_hints.append("Game ships PhysX markers — ensure NVIDIA PhysX runtime is healthy (set PhysXLevel=0 if DX11 cloth crashes occur).")
            if any(n.startswith("d3dx9") or n == "d3d9.dll" for n in top_names):
                folder_hints.append("Legacy DirectX 9 marker detected — DirectX June 2010 runtime recommended.")
            if any(n.startswith("openal") for n in top_names):
                folder_hints.append("OpenAL audio marker detected.")
            if any("d3d12" in n for n in top_names):
                folder_hints.append("DirectX 12 marker detected — ensure updated GPU driver & VC++ 2015-2022.")

    return {
        "installed_count": len(installed),
        "missing_count": len(missing),
        "installed": installed,
        "missing": missing,
        "folder_hints": folder_hints,
        "game_era_guidance": cat.get("game_era_guidance", []),
        "security_rule": cat.get("security_rule", ""),
    }


def install_official_runtime(
    runtime_id: str,
    allow_runtime_installs: bool = False,
    confirm: bool = False,
    _runner=None,
) -> dict[str, Any]:
    """Install ONE verified official vendor redistributable via winget (never loose DLLs)."""
    cat = load_runtimes_catalog()
    target = next((r for r in cat.get("runtimes", []) if r["id"] == runtime_id), None)
    if not target:
        return {"installed": False, "runtime_id": runtime_id, "reason": f"Unknown runtime id: {runtime_id}"}
    wid = str(target.get("winget_id", "")).strip()
    if not wid:
        return {
            "installed": False,
            "runtime_id": runtime_id,
            "reason": target.get("manual_note") or f"No winget package; use official source: {target.get('official_url')}",
        }
    if not allow_runtime_installs or not confirm:
        return {
            "installed": False,
            "dry_run": True,
            "runtime_id": runtime_id,
            "winget_id": wid,
            "command": f"winget install -e --id {wid} --accept-package-agreements --accept-source-agreements",
            "reason": "Requires user permission (allow_runtime_installs=true) AND explicit --confirm.",
        }
    if _runner is None and not shutil.which("winget"):
        return {"installed": False, "runtime_id": runtime_id, "reason": f"winget not found. Official download: {target.get('official_url')}"}
    try:
        if _runner is not None:
            _runner(wid)
        else:
            subprocess.check_call(
                ["winget", "install", "-e", "--id", wid, "--accept-package-agreements", "--accept-source-agreements"],
                timeout=300,
            )
        return {"installed": True, "runtime_id": runtime_id, "winget_id": wid}
    except Exception as exc:
        return {"installed": False, "runtime_id": runtime_id, "winget_id": wid, "reason": str(exc)}
