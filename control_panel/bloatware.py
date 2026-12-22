"""Safe, read-only-by-default Windows AppX bloatware awareness & user-permissioned removal."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys
from typing import Any

from .paths import DATA_DIR


def _load_catalog() -> dict[str, Any]:
    p = DATA_DIR / "services_and_bloatware.json"
    if not p.is_file():
        return {"never_remove_appx_prefixes": [], "safe_removable_bloatware": []}
    return json.loads(p.read_text(encoding="utf-8"))


def is_protected_package(pkg_name: str, catalog: dict[str, Any] | None = None) -> bool:
    """Hard block protecting Store, WebView2, VCLibs, UI.Xaml, .NET.Native, codecs & GPU drivers."""
    cat = catalog or _load_catalog()
    low = pkg_name.lower()
    return any(low.startswith(pref.lower()) or pref.lower() in low for pref in cat.get("never_remove_appx_prefixes", []))


def match_removable_entry(pkg_name: str, catalog: dict[str, Any] | None = None) -> dict[str, str] | None:
    cat = catalog or _load_catalog()
    if is_protected_package(pkg_name, cat):
        return None
    low = pkg_name.lower()
    for item in cat.get("safe_removable_bloatware", []):
        if item["pattern"].lower() in low:
            return item
    return None


def scan_bloatware(installed_packages: list[str] | None = None) -> dict[str, Any]:
    """List installed consumer AppX packages matching the safe removable allowlist (read-only)."""
    cat = _load_catalog()
    pkgs: list[str] = []
    if installed_packages is not None:
        pkgs = list(installed_packages)
    elif sys.platform == "win32":
        try:
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", "Get-AppxPackage | Select-Object -ExpandProperty Name"],
                text=True,
                timeout=12,
                stderr=subprocess.DEVNULL,
            )
            pkgs = [ln.strip() for ln in out.splitlines() if ln.strip()]
        except Exception:
            pkgs = []

    detected: list[dict[str, str]] = []
    seen: set[str] = set()
    for name in sorted(pkgs):
        if name in seen:
            continue
        entry = match_removable_entry(name, cat)
        if entry:
            seen.add(name)
            detected.append({
                "package_name": name,
                "label": entry["label"],
                "reason": entry["reason"],
                "options": "Keep (default) | Disable startup/background | Uninstall permanently (--remove-bloat <name> --confirm)",
            })
    return {
        "detected_count": len(detected),
        "packages": detected,
        "safety_note": "System dependencies (Store, WebView2, VCLibs, UI.Xaml, .NET.Native, codecs, GPU drivers) are hard-blocked and NEVER shown as removable.",
    }


def remove_bloatware_package(
    package_name: str,
    allow_bloatware_actions: bool = False,
    confirm: bool = False,
    _runner=None,
) -> dict[str, Any]:
    """Permanently remove ONE allowlisted consumer AppX package ONLY with full user permission."""
    cat = _load_catalog()
    if is_protected_package(package_name, cat):
        return {"removed": False, "package": package_name, "reason": "BLOCKED: protected Windows/driver dependency."}
    if match_removable_entry(package_name, cat) is None:
        return {"removed": False, "package": package_name, "reason": "BLOCKED: package is not on the verified safe removable consumer allowlist."}
    if not allow_bloatware_actions or not confirm:
        return {
            "removed": False,
            "package": package_name,
            "dry_run": True,
            "reason": "Requires user permission (allow_bloatware_actions=true) AND explicit --confirm.",
        }
    try:
        if _runner is not None:
            _runner(package_name)
        else:
            subprocess.check_call(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    f"Get-AppxPackage -Name '{package_name}' -ErrorAction Stop | Remove-AppxPackage -ErrorAction Stop",
                ],
                timeout=30,
                stderr=subprocess.DEVNULL,
            )
        return {"removed": True, "package": package_name}
    except Exception as exc:
        return {"removed": False, "package": package_name, "reason": str(exc)}
