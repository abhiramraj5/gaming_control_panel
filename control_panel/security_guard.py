"""Security hardening: Windows DPAPI encrypted vault, SHA-256 integrity manifest & URL allowlist.

Honest engineering note: local software running on an end-user PC cannot be mathematically
immune to expert reverse engineering. Real IP protection combines a PRIVATE source repository
with a PUBLIC binary release repo, zero embedded secrets/PII, DPAPI-encrypted local user state,
SHA-256 asset verification, and strict network/command allowlisting.
"""

from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import pathlib
import sys
import urllib.parse
from ctypes import wintypes
from typing import Any

from .paths import DATA_DIR, PROFILES_DIR, RESOURCE_ROOT

ALLOWED_EXTERNAL_HOSTS = frozenset({"www.pcgamingwiki.com", "pcgamingwiki.com"})
ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def is_allowed_url(url: str, allow_pcgw: bool = False) -> bool:
    """Allow strictly loopback URLs (Ollama / user MCP) or opt-in PCGamingWiki HTTPS only."""
    try:
        parsed = urllib.parse.urlparse(url.strip())
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    if host in ALLOWED_LOOPBACK_HOSTS and parsed.scheme in ("http", "https"):
        return True
    if allow_pcgw and host in ALLOWED_EXTERNAL_HOSTS and parsed.scheme == "https":
        return True
    return False


def _sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_integrity_manifest(out_path: pathlib.Path | None = None) -> dict[str, str]:
    """Compute SHA-256 hashes of all bundled data/*.json & profiles/*.json assets."""
    manifest: dict[str, str] = {}
    for folder in (DATA_DIR, PROFILES_DIR):
        if not folder.is_dir():
            continue
        for jf in sorted(folder.glob("*.json")):
            rel = f"{folder.name}/{jf.name}"
            manifest[rel] = _sha256_file(jf)
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    return manifest


def verify_integrity_manifest(manifest_path: pathlib.Path | None = None) -> dict[str, Any]:
    """Verify bundled data/profiles against integrity_manifest.json to catch tampering/corruption."""
    mp = manifest_path or (RESOURCE_ROOT / "integrity_manifest.json")
    if not mp.is_file():
        return {"ok": True, "checked": 0, "mismatches": [], "note": "No integrity manifest bundled (dev mode)."}
    try:
        expected: dict[str, str] = json.loads(mp.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"ok": False, "checked": 0, "mismatches": [f"Manifest unreadable: {exc}"]}

    mismatches: list[str] = []
    for rel, exp_hash in expected.items():
        fp = RESOURCE_ROOT / rel
        if not fp.is_file():
            mismatches.append(f"MISSING: {rel}")
        elif _sha256_file(fp) != exp_hash:
            mismatches.append(f"MODIFIED: {rel}")
    return {"ok": len(mismatches) == 0, "checked": len(expected), "mismatches": mismatches}


# --- Windows DPAPI (CryptProtectData / CryptUnprotectData) local user-bound encryption ---
class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _make_blob(raw: bytes) -> tuple[_DATA_BLOB, Any]:
    buf = ctypes.create_string_buffer(raw, len(raw))
    blob = _DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    return blob, buf


def dpapi_protect(plaintext: bytes) -> bytes:
    """Encrypt bytes with the current Windows user's DPAPI key (falls back to base64 only off-Windows)."""
    if sys.platform != "win32":
        return base64.b64encode(plaintext)
    crypt32 = ctypes.windll.crypt32
    k32 = ctypes.windll.kernel32
    in_blob, _keep = _make_blob(plaintext)
    out_blob = _DATA_BLOB()
    # CRYPTPROTECT_UI_FORBIDDEN = 0x1
    if not crypt32.CryptProtectData(ctypes.byref(in_blob), "GamingControlPanelVault", None, None, None, 0x1, ctypes.byref(out_blob)):
        raise RuntimeError("DPAPI CryptProtectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        k32.LocalFree(out_blob.pbData)


def dpapi_unprotect(ciphertext: bytes) -> bytes:
    """Decrypt bytes previously encrypted by dpapi_protect on the same Windows user account."""
    if sys.platform != "win32":
        return base64.b64decode(ciphertext)
    crypt32 = ctypes.windll.crypt32
    k32 = ctypes.windll.kernel32
    in_blob, _keep = _make_blob(ciphertext)
    out_blob = _DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0x1, ctypes.byref(out_blob)):
        raise RuntimeError("DPAPI CryptUnprotectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        k32.LocalFree(out_blob.pbData)


def save_encrypted_json(path: pathlib.Path, data: dict[str, Any]) -> pathlib.Path:
    raw = json.dumps(data, indent=2).encode("utf-8")
    enc = dpapi_protect(raw)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(base64.b64encode(enc).decode("ascii"), encoding="ascii")
    return path


def load_encrypted_json(path: pathlib.Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        enc = base64.b64decode(path.read_text(encoding="ascii").encode("ascii"))
        raw = dpapi_unprotect(enc)
        obj = json.loads(raw.decode("utf-8"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None
