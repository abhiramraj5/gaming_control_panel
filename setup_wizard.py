"""Independent 1-Click Setup Wizard for Gaming Control Panel (v1.1.0).

Idea by razzprime23 | Built with Antigravity | MIT License | Zero telemetry
"""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys

from control_panel import APP_NAME, __version__
from control_panel.hardware import scan_hardware
from control_panel.knowledge_store import rebuild_index
from control_panel.nvidia_mcp import get_nvidia_mcp_snapshot
from control_panel.ollama_advisor import is_ollama_available, recommend_local_model
from control_panel.permissions import load_permissions, prompt_permissions_interactive
from control_panel.vendors import detect_vendor_software


def _find_ollama() -> str | None:
    hit = shutil.which("ollama")
    if hit:
        return hit
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        cand = pathlib.Path(local) / "Programs" / "Ollama" / "ollama.exe"
        if cand.is_file():
            return str(cand)
    return None


def run_setup(auto_yes: bool = False, dry_run: bool = False) -> int:
    print("=================================================================")
    print(f"  {APP_NAME} v{__version__} — 1-CLICK SETUP WIZARD")
    print("  Idea: razzprime23 | Built with Antigravity | Zero-Telemetry MIT")
    print("=================================================================")
    print(f"[OK] Python {sys.version.split()[0]} ready.")

    hw = scan_hardware()
    vram_mb = hw.primary_gpu.vram_mb if hw.primary_gpu else 0
    print(f"[INFO] Laptop Tier: {hw.laptop_tier} | RAM: {hw.ram_gb} GB | VRAM: {vram_mb} MB | {hw.screen_width}x{hw.screen_height} @ {hw.current_hz}Hz")

    sw = detect_vendor_software()
    perms = load_permissions()
    print(f"[INFO] GPU Software: NVIDIA App={sw['nvidia_app']} | AMD Adrenalin={sw['amd_adrenalin']} | Intel Graphics={sw['intel_graphics']}")

    ok_oll, models = is_ollama_available()
    rec = recommend_local_model(vram_mb, hw.ram_gb, installed=models)
    print(f"[INFO] Optional Local AI (Ollama): running={ok_oll} | installed={models or 'None'}")
    print(f"       Best VRAM-safe model for this laptop: {rec['recommended_model']} ({rec['estimated_vram_prelaunch']})")

    if dry_run:
        mcp_txt = "skipped (opt-in OFF)" if not perms.get("allow_nvidia_mcp") else str(get_nvidia_mcp_snapshot(url=perms["nvidia_mcp_url"]).get("available"))
        print(f"[OK] Dry-run complete (MCP probe={mcp_txt}; no installs or writes performed).")
        return 0

    indexed = rebuild_index()
    print(f"[OK] Indexed {indexed} local knowledge documents into SQLite FTS5.")

    if not auto_yes:
        perms = prompt_permissions_interactive()

    ollama_exe = _find_ollama()
    if perms.get("allow_ollama_ai", True):
        if not ollama_exe and not ok_oll:
            do_inst = auto_yes or input("\nInstall optional local Ollama runtime via winget? [y/N]: ").strip().lower() == "y"
            if do_inst and shutil.which("winget"):
                subprocess.call(["winget", "install", "-e", "--id", "Ollama.Ollama", "--accept-package-agreements", "--accept-source-agreements"])
                ollama_exe = _find_ollama()
            elif do_inst:
                print("[TIP] Install Ollama manually from https://ollama.com/download")
        if ollama_exe and not any(rec["recommended_model"].split(":")[0] in m for m in models):
            do_pull = auto_yes or input(f"Download '{rec['recommended_model']}' (unloaded before gaming)? [y/N]: ").strip().lower() == "y"
            if do_pull:
                subprocess.call([ollama_exe, "pull", rec["recommended_model"]])

    print("[OK] Setup finished! Double-click '1-Click Gaming Control Panel.bat' anytime.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_setup(auto_yes="--yes" in sys.argv, dry_run="--dry-run" in sys.argv))
