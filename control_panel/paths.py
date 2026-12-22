"""Unified resource & writable user-data paths (works both from source and frozen PyInstaller .exe)."""

from __future__ import annotations

import os
import pathlib
import sys


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))


def get_resource_root() -> pathlib.Path:
    if is_frozen():
        return pathlib.Path(str(getattr(sys, "_MEIPASS")))
    return pathlib.Path(__file__).resolve().parents[1]


def get_user_data_root() -> pathlib.Path:
    if is_frozen():
        local = os.environ.get("LOCALAPPDATA") or os.environ.get("USERPROFILE") or str(pathlib.Path.cwd())
        p = pathlib.Path(local) / "GamingControlPanel"
        p.mkdir(parents=True, exist_ok=True)
        return p
    return get_resource_root() / ".tmp"


RESOURCE_ROOT = get_resource_root()
DATA_DIR = RESOURCE_ROOT / "data"
KNOWLEDGE_DIR = RESOURCE_ROOT / "knowledge"
PROFILES_DIR = RESOURCE_ROOT / "profiles"
USER_DATA_DIR = get_user_data_root()
BACKUP_DIR = (USER_DATA_DIR / "backups") if is_frozen() else (RESOURCE_ROOT / "backups")
