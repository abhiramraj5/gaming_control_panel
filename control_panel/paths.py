"""Unified resource & writable user-data paths for the plain-text console toolkit."""

from __future__ import annotations

import pathlib


def get_resource_root() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parents[1]


def get_user_data_root() -> pathlib.Path:
    return get_resource_root() / ".tmp"


RESOURCE_ROOT = get_resource_root()
DATA_DIR = RESOURCE_ROOT / "data"
KNOWLEDGE_DIR = RESOURCE_ROOT / "knowledge"
PROFILES_DIR = RESOURCE_ROOT / "profiles"
USER_DATA_DIR = get_user_data_root()
BACKUP_DIR = RESOURCE_ROOT / "backups"
