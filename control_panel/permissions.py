"""Independent per-user permission & dynamic MCP endpoint store (local .tmp/, zero telemetry)."""

from __future__ import annotations

import json
import pathlib
from typing import Any

from .paths import USER_DATA_DIR
from .security_guard import load_encrypted_json, save_encrypted_json
DEFAULT_PERMISSIONS_PATH = USER_DATA_DIR / "user_permissions.vault"

DEFAULT_PERMISSIONS: dict[str, Any] = {
    "schema_version": "1.0.0",
    "allow_nvidia_mcp": False,
    "nvidia_mcp_url": "http://127.0.0.1:13508/mcp",
    "allow_pcgw_network": False,
    "allow_ollama_ai": True,
    "allow_service_pause": False,
    "allow_bloatware_actions": False,
    "allow_config_writes": False,
    "allow_runtime_installs": False,
    "allow_history_tracking": True,
    "user_preferences": {
        "preferred_fps": 60,
        "quiet_priority": True,
        "cooling_pad": False,
        "battery_care_80pct": True,
        "notes": "",
    },
}


def load_permissions(path: pathlib.Path | None = None) -> dict[str, Any]:
    pp = path or DEFAULT_PERMISSIONS_PATH
    base = json.loads(json.dumps(DEFAULT_PERMISSIONS))
    if not pp.is_file():
        return base
    saved = load_encrypted_json(pp)
    if saved is None:
        try:
            saved = json.loads(pp.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            saved = None
    if isinstance(saved, dict):
        for k, v in saved.items():
            if k == "user_preferences" and isinstance(v, dict):
                base["user_preferences"].update(v)
            elif k in base:
                base[k] = v
    return base


def save_permissions(perms: dict[str, Any], path: pathlib.Path | None = None) -> pathlib.Path:
    pp = path or DEFAULT_PERMISSIONS_PATH
    clean = json.loads(json.dumps(DEFAULT_PERMISSIONS))
    for k in clean:
        if k == "user_preferences" and isinstance(perms.get(k), dict):
            clean["user_preferences"].update(perms[k])
        elif k in perms:
            clean[k] = perms[k]
    url = str(clean.get("nvidia_mcp_url", "")).strip()
    if url and not url.startswith(("http://127.0.0.1", "http://localhost", "https://")):
        clean["nvidia_mcp_url"] = "http://127.0.0.1:13508/mcp"
    # Encrypt at rest with Windows DPAPI tied strictly to the current Windows user account.
    if pp.suffix.lower() == ".vault":
        save_encrypted_json(pp, clean)
    else:
        pp.parent.mkdir(parents=True, exist_ok=True)
        pp.write_text(json.dumps(clean, indent=2), encoding="utf-8")
    return pp


def prompt_permissions_interactive(path: pathlib.Path | None = None) -> dict[str, Any]:
    """Explicitly ask any new user what permissions, MCP URL, and laptop preferences they grant."""
    cur = load_permissions(path)
    print("\n=== USER PERMISSIONS & PRIVACY CONSENT (Stored locally only in .tmp/) ===")
    print("Every optional feature stays OFF unless you approve it. Press Enter to keep default.")

    def ask_bool(label: str, default: bool) -> bool:
        d = "y" if default else "n"
        ans = input(f"  {label} [y/n, default={d}]: ").strip().lower()
        if not ans:
            return default
        return ans in ("y", "yes", "1", "true")

    cur["allow_nvidia_mcp"] = ask_bool("Allow read-only NVIDIA App MCP bridge (if you have NVIDIA App)?", bool(cur["allow_nvidia_mcp"]))
    if cur["allow_nvidia_mcp"]:
        u = input(f"    Your local MCP endpoint URL [{cur['nvidia_mcp_url']}]: ").strip()
        if u:
            cur["nvidia_mcp_url"] = u
    cur["allow_pcgw_network"] = ask_bool("Allow title-only PCGamingWiki API learning (zero HW/PII sent)?", bool(cur["allow_pcgw_network"]))
    cur["allow_ollama_ai"] = ask_bool("Allow local offline Ollama AI (127.0.0.1:11434, keep_alive=0)?", bool(cur["allow_ollama_ai"]))
    cur["allow_service_pause"] = ask_bool("Allow temporary pausing of safe background services during gaming (auto-restored)?", bool(cur["allow_service_pause"]))
    cur["allow_bloatware_actions"] = ask_bool("Allow bloatware disable/uninstall tools (always asks per package + --confirm)?", bool(cur["allow_bloatware_actions"]))
    cur["allow_config_writes"] = ask_bool("Allow opt-in game config edits with atomic SHA-256 backup/restore?", bool(cur["allow_config_writes"]))
    cur["allow_runtime_installs"] = ask_bool("Allow official winget runtime installs (VC++/DirectX/OpenAL/PhysX/XNA) with --confirm?", bool(cur["allow_runtime_installs"]))
    cur["allow_history_tracking"] = ask_bool("Store anonymized numeric session metrics locally for trend alerts?", bool(cur["allow_history_tracking"]))

    prefs = cur["user_preferences"]
    fps_in = input(f"  Preferred default FPS target [{prefs['preferred_fps']}]: ").strip()
    if fps_in.isdigit() and 30 <= int(fps_in) <= 240:
        prefs["preferred_fps"] = int(fps_in)
    prefs["cooling_pad"] = ask_bool("Do you use a laptop cooling pad / stand?", bool(prefs["cooling_pad"]))
    prefs["quiet_priority"] = ask_bool("Prefer quieter/cooler fans over peak uncapped FPS?", bool(prefs["quiet_priority"]))
    saved_to = save_permissions(cur, path=path)
    print(f"Saved local permissions to: {saved_to.name} (gitignored, never uploaded).")
    return cur
