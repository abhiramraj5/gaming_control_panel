"""Multi-vendor GPU control-panel & dual-mode (Gaming / Work / Battery / Recording) advisor."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys
from typing import Any

from .hardware import HardwareProfile

from .paths import DATA_DIR
VALID_USAGE_MODES = ("gaming", "work", "battery", "recording")


def load_json_catalog(filename: str) -> dict[str, Any]:
    p = DATA_DIR / filename
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def detect_nvidia_smi() -> dict[str, Any]:
    """Read-only GPU temp / clock / VRAM snapshot via nvidia-smi if present (zero admin)."""
    if sys.platform != "win32":
        return {"available": False}
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,driver_version,temperature.gpu,memory.used,memory.total,utilization.gpu,pstate",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=4,
            stderr=subprocess.DEVNULL,
        ).strip()
        if not out:
            return {"available": False}
        parts = [p.strip() for p in out.splitlines()[0].split(",")]
        if len(parts) < 7:
            return {"available": False}
        return {
            "available": True,
            "name": parts[0],
            "driver_version": parts[1],
            "temp_c": int(float(parts[2])),
            "vram_used_mb": int(float(parts[3])),
            "vram_total_mb": int(float(parts[4])),
            "gpu_util_pct": int(float(parts[5])),
            "pstate": parts[6],
        }
    except Exception:
        return {"available": False}


def detect_vendor_software() -> dict[str, bool]:
    """Detect installed vendor graphics control centers cleanly without modifying them."""
    if sys.platform != "win32":
        return {"nvidia_app": False, "amd_adrenalin": False, "intel_graphics": False}
    nv_paths = (
        pathlib.Path(r"C:\Program Files\NVIDIA Corporation\NVIDIA App"),
        pathlib.Path(r"C:\Program Files\NVIDIA Corporation\NVIDIA app"),
    )
    amd_paths = (
        pathlib.Path(r"C:\Program Files\AMD\CNext\CNext\RadeonSoftware.exe"),
        pathlib.Path(r"C:\Program Files\AMD\CIM"),
    )
    intel_paths = (
        pathlib.Path(r"C:\Program Files\Intel\Intel Graphics Software"),
        pathlib.Path(r"C:\Program Files\Intel\Intel Arc Control"),
    )
    return {
        "nvidia_app": any(p.exists() for p in nv_paths),
        "amd_adrenalin": any(p.exists() for p in amd_paths),
        "intel_graphics": any(p.exists() for p in intel_paths),
    }


def build_vendor_guidance(hw: HardwareProfile, usage_mode: str = "gaming") -> dict[str, Any]:
    """Return honest, vendor-matched driver optimization checklists (NVIDIA / AMD Adrenalin / Intel)."""
    matrix = load_json_catalog("gpu_driver_matrix.json")
    installed = detect_vendor_software()
    primary = hw.primary_gpu
    vendor = primary.vendor if primary else "Unknown"
    mode = usage_mode.lower() if usage_mode.lower() in VALID_USAGE_MODES else "gaming"

    vendors_present = {g.vendor for g in hw.gpus}
    if vendor != "Unknown":
        vendors_present.add(vendor)

    result: dict[str, Any] = {
        "primary_vendor": vendor,
        "installed_software": installed,
        "windows_native": matrix.get("windows_native", {}),
        "vendor_guides": {},
    }

    if "NVIDIA" in vendors_present and "nvidia" in matrix:
        nv = matrix["nvidia"]
        result["vendor_guides"]["nvidia"] = {
            "vendor_name": nv.get("vendor_name"),
            "mcp_bridge": "Supports local Streamable HTTP MCP (http://127.0.0.1:13508/mcp) when 'Allow AI agents to control NVIDIA App' is enabled.",
            "drs_settings": nv.get("drs_settings", []) if mode in ("gaming", "recording") else [],
            "power_mode_note": (
                "Prefer Maximum Performance on AC while gaming; keep Normal/Adaptive for Daily/Work & Battery!"
                if mode in ("work", "battery")
                else "Use Prefer Maximum Performance per-game on AC only (keep global Power Mode at Normal for cool idle desktop!)."
            ),
            "manual_checklist": nv.get("manual_checklist", []),
        }

    if "AMD" in vendors_present and "amd" in matrix:
        amd = matrix["amd"]
        key = "battery" if mode in ("battery", "work") else "single_player"
        result["vendor_guides"]["amd_adrenalin"] = {
            "vendor_name": amd.get("vendor_name"),
            "programmatic_api": amd.get("programmatic_api"),
            "recommended_checklist": [
                {"setting": row["setting"], "recommended": row.get(key, ""), "why": row.get("why", "")}
                for row in amd.get("checklist", [])
            ],
        }

    if "Intel" in vendors_present and "intel" in matrix:
        intel = matrix["intel"]
        key = "battery" if mode in ("battery", "work") else "single_player"
        result["vendor_guides"]["intel_graphics"] = {
            "vendor_name": intel.get("vendor_name"),
            "programmatic_api": intel.get("programmatic_api"),
            "recommended_checklist": [
                {"setting": row["setting"], "recommended": row.get(key, ""), "why": row.get("why", "")}
                for row in intel.get("checklist", [])
            ],
        }

    return result


def build_usage_profile(hw: HardwareProfile, mode: str = "gaming") -> dict[str, Any]:
    """Generate tailored laptop optimization settings for Gaming vs Daily/Work vs Battery vs Recording."""
    m = mode.lower().strip()
    if m not in VALID_USAGE_MODES:
        m = "gaming"
    vendor_guide = build_vendor_guidance(hw, usage_mode=m)

    if m == "work":
        refresh_tip = "60 Hz on battery (longest runtime); 120/144 Hz allowed on AC for smooth text scrolling."
        return {
            "mode": "work",
            "title": "Daily Usage, Productivity & Study Mode",
            "goals": ["Silent fans", "Cool chassis", "Long battery runtime & lifespan", "Crisp text & smooth video playback"],
            "windows_settings": {
                "power_mode": "Balanced (or Best Power Efficiency on battery)",
                "preferred_gpu_for_apps": "Power Saving (iGPU) for browsers, PDFs, Office, calls; dGPU only for CAD/3D/editing.",
                "refresh_rate": refresh_tip,
                "game_dvr": "OFF",
                "hdr": "Keep OFF on SDR panels; toggle ON only for genuine HDR video playback.",
                "battery_health": "Enable 80% Charge Limit (Conservation / Battery Care Mode) inside your laptop OEM app when mostly plugged in.",
            },
            "driver_settings": vendor_guide,
            "background_hygiene": [
                "Close idle game launchers (Steam/Epic/EA/Ubisoft) and RGB bloat when working on battery.",
                "Keep local AI models (Ollama) unloaded (keep_alive: 0) to free RAM/VRAM for editing or study apps.",
            ],
        }

    if m == "battery":
        return {
            "mode": "battery",
            "title": "Battery Gaming & Travel Longevity Mode",
            "goals": ["Prevent rapid battery wear", "Smooth 30-40 FPS cap", "Cool skin temps"],
            "windows_settings": {
                "power_mode": "Balanced / Battery Saver tuned to avoid stuttering",
                "preferred_gpu": "iGPU / Endurance Gaming for indie & older titles; avoid heavy AAA DX12 unplugged.",
                "refresh_rate": "60 Hz (lowest supported divisor — saves significant panel power).",
                "fps_cap": "30 or 40 FPS locked (never uncapped on battery!).",
                "brightness": "40-60% for sustained battery life.",
            },
            "driver_settings": vendor_guide,
            "background_hygiene": [
                "Disable Ray Tracing, Volumetrics above Low, and Frame Generation.",
                "NVIDIA laptops: enable Whisper Mode / Battery Boost cap; AMD: HYPR-RX Eco / Chill; Intel: Endurance Gaming ON.",
            ],
        }

    if m == "recording":
        rec_hz = 60 if 60 in hw.supported_hz else (120 if 120 in hw.supported_hz else hw.current_hz)
        return {
            "mode": "recording",
            "title": "Smooth 60 FPS Gameplay Recording & Streaming Mode",
            "goals": ["Zero capture cadence glitches", "No double-encoder contention", "Stable 1% lows"],
            "windows_settings": {
                "power_mode": "Best Performance (AC plugged in)",
                "preferred_gpu": "High Performance (dGPU, GpuPreference=2)",
                "refresh_rate": f"Switch to {rec_hz} Hz before recording 60 FPS (avoids 144/60 = 2.4 mismatch).",
                "game_dvr": "OFF (prevent Windows Game Bar competing with NVIDIA/OBS encoder).",
                "desktop_capture": "OFF during Borderless gameplay (prevents DwmDvrEnabledV1 minor hitches).",
            },
            "driver_settings": vendor_guide,
            "background_hygiene": [
                "Keep strictly ONE overlay active (only your recorder).",
                "Leave ~1.0-1.5 GB free VRAM headroom for the NVENC/AMF/QSV video encoder.",
            ],
        }

    # Default: gaming
    return {
        "mode": "gaming",
        "title": "AC Gaming Mode (Smooth Pacing, Sharp Visuals & Cool Thermals)",
        "goals": ["Flat 1% lows", "Zero screen tearing/judder", "Cool long-term laptop temperatures", "No crash-prone overlays"],
        "windows_settings": {
            "power_mode": "Best Performance (AC plugged in!)",
            "preferred_gpu": "High Performance (dGPU, GpuPreference=2) per game",
            "refresh_rate": hw.sync_advice.summary if hw.sync_advice else "Match exact integer divisor or active VRR.",
            "game_dvr": "OFF",
            "single_overlay_rule": "Strictly ONE overlay active at a time.",
            "pcore_affinity": f"Optional Steam Launch Option /affinity {hw.pcore_affinity_hex} on older games" if hw.is_hybrid_cpu and hw.pcore_affinity_hex else "Not needed (non-hybrid CPU).",
        },
        "driver_settings": vendor_guide,
        "background_hygiene": [
            "Close heavy browser tabs before launching DX12/UE5 games on <=6 GB VRAM or <=9 GB RAM.",
            "Confirm local AI models (Ollama) are unloaded (keep_alive: 0) before launching.",
            "Lift rear laptop edge slightly on a stand for clean intake airflow.",
        ],
    }
