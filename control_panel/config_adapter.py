"""Safe, allowlisted graphics config diff preview + atomic SHA-256 backup/apply/rollback.

Read-only by default: previews exact before -> after diffs without modifying any file.
Never touches anti-cheat-protected games, binary files, or non-allowlisted keys.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import shutil
import time
import xml.etree.ElementTree as ET
from typing import Any

from .paths import BACKUP_DIR as BACKUP_ROOT

INI_ALLOWLISTS: dict[str, dict[str, dict[str, Any]]] = {
    "UE4_UE5": {
        "/Script/Engine.GameUserSettings": {"bUseVSync": "False", "FrameRateLimit": "{fps:.6f}"},
        "ScalabilityGroups": {
            "sg.ShadowQuality": "{shadow}",
            "sg.PostProcessQuality": "1",
            "sg.EffectsQuality": "{effects}",
            "sg.TextureQuality": "{texture}",
            "sg.FoliageQuality": "{foliage}",
            "sg.ShadingQuality": "{shading}",
        },
    },
    "UE3": {
        "SystemSettings": {"UseVsync": "False", "MaxAnisotropy": "16"},
        "Engine.Engine": {"MinSmoothedFrameRate": "0", "bSmoothFrameRate": "FALSE"},
    },
    "Creation_Engine": {"Display": {"iVSyncPresentInterval": "0"}},
    "Godot": {"display": {"window/vsync/vsync_mode": "0"}},
    "RE_Engine": {"RenderConfig": {"VSync": "OFF"}},
    "REDengine": {"Rendering": {"VSync": "false"}},
}


def _sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _tier_to_ue_scalability(tier_id: str, usage_mode: str) -> dict[str, int]:
    table = {
        "MinSpec_iGPU": {"shadow": 0, "effects": 0, "texture": 1, "foliage": 0, "shading": 1},
        "Handheld_APU": {"shadow": 1, "effects": 1, "texture": 1, "foliage": 1, "shading": 1},
        "Entry_4GB": {"shadow": 1, "effects": 1, "texture": 1, "foliage": 1, "shading": 1},
        "Mid_6GB": {"shadow": 2, "effects": 2, "texture": 2, "foliage": 1, "shading": 2},
        "UpperMid_8GB": {"shadow": 2, "effects": 2, "texture": 3, "foliage": 2, "shading": 2},
        "High_12GB": {"shadow": 3, "effects": 3, "texture": 3, "foliage": 2, "shading": 3},
        "Enthusiast_16GBPlus": {"shadow": 3, "effects": 3, "texture": 3, "foliage": 3, "shading": 3},
    }
    vals = dict(table.get(tier_id, table["Mid_6GB"]))
    if usage_mode in ("battery", "thermals"):
        vals["shadow"] = max(0, vals["shadow"] - 1)
        vals["effects"] = max(0, vals["effects"] - 1)
        vals["foliage"] = 0
    return vals


def _desired_northlight_json(tier_id: str, hdr_enabled: bool, width: int) -> dict[str, Any]:
    tex_map = {"MinSpec_iGPU": 0, "Handheld_APU": 0, "Entry_4GB": 0, "Mid_6GB": 1, "UpperMid_8GB": 2, "High_12GB": 3, "Enthusiast_16GBPlus": 3}
    shadow_map = {"MinSpec_iGPU": 0, "Handheld_APU": 0, "Entry_4GB": 0, "Mid_6GB": 1, "UpperMid_8GB": 1, "High_12GB": 2, "Enthusiast_16GBPlus": 2}
    return {
        "m_eWindowMode": 1,
        "m_eAllowHDR": 1 if hdr_enabled else 0,
        "m_eVSync": 0,
        "m_bUncapFPS": False,
        "m_eTextureResolution": tex_map.get(tier_id, 1),
        "m_eTextureFilteringQuality": 2,
        "m_eShadowResolutionQuality": shadow_map.get(tier_id, 1),
        "m_eShadowFilteringQuality": 1,
        "m_eSSAOQuality": 1,
        "m_ePostProcessQuality": 1,
        "m_bFilmGrain": False,
        "m_bVignette": False,
        "m_bDepthOfField": False,
        "m_eMotionBlur": 0,
        "m_bDLSSLegacyModel": bool(width <= 1920),
    }


def _parse_ini_section_key(text: str, section: str, key: str) -> str | None:
    cur_sec = ""
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            cur_sec = s[1:-1].strip()
            continue
        if cur_sec.lower() == section.lower() and "=" in s and not s.startswith((";", "#")):
            k, _, v = s.partition("=")
            if k.strip().lower() == key.lower():
                return v.strip()
    return None


def _update_ini_text(text: str, updates: dict[str, dict[str, str]]) -> str:
    lines = text.splitlines()
    cur_sec = ""
    applied: set[tuple[str, str]] = set()
    sec_lower_map = {sec.lower(): (sec, {k.lower(): (k, v) for k, v in kv.items()}) for sec, kv in updates.items()}
    out: list[str] = []
    for line in lines:
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            cur_sec = s[1:-1].strip()
            out.append(line)
            continue
        sl = cur_sec.lower()
        if sl in sec_lower_map and "=" in s and not s.startswith((";", "#")):
            k, _, _ = s.partition("=")
            kl = k.strip().lower()
            orig_sec, kv_map = sec_lower_map[sl]
            if kl in kv_map:
                orig_k, new_val = kv_map[kl]
                out.append(f"{orig_k}={new_val}")
                applied.add((orig_sec.lower(), kl))
                continue
        out.append(line)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def _engine_to_adapter_family(engine_label: str) -> str:
    low = engine_label.lower()
    if "northlight" in low:
        return "Northlight"
    if "unreal engine 4" in low or "unreal engine 5" in low or low in ("ue4", "ue5"):
        return "UE4_UE5"
    if "unreal engine 3" in low or low == "ue3":
        return "UE3"
    if "godot" in low:
        return "Godot"
    if "re engine" in low or low == "re_engine":
        return "RE_Engine"
    if "redengine" in low:
        return "REDengine"
    if "creation" in low:
        return "Creation_Engine"
    if "rage" in low:
        return "RAGE"
    return "Generic"


def preview_config_changes(
    config_paths: list[str | pathlib.Path],
    engine_label: str,
    tier_id: str,
    target_fps: int = 60,
    usage_mode: str = "gaming",
    hdr_enabled: bool = False,
    screen_width: int = 1920,
    anti_cheat_locked: bool = False,
) -> list[dict[str, Any]]:
    """Build exact allowlisted before -> after diffs without touching files on disk."""
    if anti_cheat_locked:
        return []
    family = _engine_to_adapter_family(engine_label)
    previews: list[dict[str, Any]] = []

    for cp in config_paths:
        path = pathlib.Path(cp)
        if not path.is_file():
            continue
        suf = path.suffix.lower()
        if family == "Northlight" and path.name.lower() == "renderer.ini":
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
            except Exception:
                continue
            desired = _desired_northlight_json(tier_id, hdr_enabled, screen_width)
            changes = [
                {"section": "", "key": k, "old": data[k], "new": new_val}
                for k, new_val in desired.items()
                if k in data and data[k] != new_val
            ]
            if changes:
                previews.append({"file": str(path), "format": "json", "changes": changes})
        elif suf in (".ini", ".cfg", ".settings") and family in INI_ALLOWLISTS:
            allow = INI_ALLOWLISTS[family]
            raw = path.read_text(encoding="utf-8-sig", errors="replace")
            scal = _tier_to_ue_scalability(tier_id, usage_mode)
            ctx = {"fps": float(target_fps), **scal}
            changes = []
            for sec, kv in allow.items():
                for k, tmpl in kv.items():
                    new_val = str(tmpl).format(**ctx)
                    old_val = _parse_ini_section_key(raw, sec, k)
                    if old_val is not None and old_val.lower() != new_val.lower():
                        changes.append({"section": sec, "key": k, "old": old_val, "new": new_val})
            if changes:
                previews.append({"file": str(path), "format": "ini", "changes": changes})
        elif suf == ".xml" and family == "RAGE":
            try:
                tree = ET.parse(path)
                v_node = tree.getroot().find(".//video/VSync")
            except Exception:
                continue
            if v_node is not None and v_node.get("value") != "0":
                previews.append({
                    "file": str(path),
                    "format": "xml",
                    "changes": [{"section": "video", "key": "VSync", "old": v_node.get("value"), "new": "0"}],
                })
    return previews


def apply_config_changes(
    previews: list[dict[str, Any]],
    game_name: str,
    backup_root: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Atomically back up (with SHA-256) and apply ONLY previewed allowlisted diffs."""
    if not previews:
        return {"applied_files": 0, "backup_dir": None}
    broot = backup_root or BACKUP_ROOT
    slug = re.sub(r"[^a-z0-9]+", "_", game_name.lower()).strip("_") or "game"
    stamp = time.strftime("%Y%m%d_%H%M%S")
    bdir = broot / f"{slug}_{stamp}"
    bdir.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, str]] = []

    for idx, item in enumerate(previews):
        src = pathlib.Path(item["file"])
        if not src.is_file():
            continue
        bak = bdir / f"{idx}_{src.name}.bak"
        shutil.copy2(src, bak)
        orig_sha = _sha256_file(src)
        fmt = item["format"]
        if fmt == "json":
            data = json.loads(src.read_text(encoding="utf-8-sig"))
            for ch in item["changes"]:
                data[ch["key"]] = ch["new"]
            tmp = src.with_suffix(src.suffix + ".sgo.tmp")
            tmp.write_text(json.dumps(data, indent="\t") + "\n", encoding="utf-8")
            os.replace(tmp, src)
        elif fmt == "ini":
            raw = src.read_text(encoding="utf-8-sig", errors="replace")
            updates: dict[str, dict[str, str]] = {}
            for ch in item["changes"]:
                updates.setdefault(ch["section"], {})[ch["key"]] = str(ch["new"])
            updated = _update_ini_text(raw, updates)
            tmp = src.with_suffix(src.suffix + ".sgo.tmp")
            tmp.write_text(updated, encoding="utf-8")
            os.replace(tmp, src)
        elif fmt == "xml":
            tree = ET.parse(src)
            root = tree.getroot()
            for ch in item["changes"]:
                node = root.find(f".//{ch['section']}/{ch['key']}")
                if node is not None:
                    node.set("value", str(ch["new"]))
            tmp = src.with_suffix(src.suffix + ".sgo.tmp")
            tree.write(tmp, encoding="utf-8", xml_declaration=True)
            os.replace(tmp, src)
        manifest.append({
            "original": str(src),
            "backup": str(bak),
            "backup_sha256": orig_sha,
            "new_sha256": _sha256_file(src),
        })

    manifest_path = bdir / "manifest.json"
    manifest_path.write_text(json.dumps({"game": game_name, "created": stamp, "files": manifest}, indent=2), encoding="utf-8")
    return {"applied_files": len(manifest), "backup_dir": str(bdir)}


def list_backups(backup_root: pathlib.Path | None = None) -> list[dict[str, Any]]:
    broot = backup_root or BACKUP_ROOT
    if not broot.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for d in sorted(broot.iterdir(), reverse=True):
        mf = d / "manifest.json"
        if mf.is_file():
            try:
                data = json.loads(mf.read_text(encoding="utf-8"))
                out.append({"backup_dir": str(d), "game": data.get("game", d.name), "created": data.get("created", ""), "file_count": len(data.get("files", []))})
            except Exception:
                continue
    return out


def restore_backup(backup_dir: str | pathlib.Path) -> dict[str, Any]:
    """Restore files from a backup manifest and verify SHA-256 matches the original snapshot."""
    bdir = pathlib.Path(backup_dir)
    mf = bdir / "manifest.json"
    if not mf.is_file():
        raise FileNotFoundError(f"Backup manifest missing: {mf}")
    data = json.loads(mf.read_text(encoding="utf-8"))
    restored = 0
    verified = 0
    for entry in data.get("files", []):
        bak = pathlib.Path(entry["backup"])
        orig = pathlib.Path(entry["original"])
        if bak.is_file():
            shutil.copy2(bak, orig)
            restored += 1
            if entry.get("backup_sha256") and _sha256_file(orig) == entry["backup_sha256"]:
                verified += 1
    return {"restored_files": restored, "sha256_verified": verified, "game": data.get("game", "")}
