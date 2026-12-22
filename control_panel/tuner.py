"""Layer 1: Deterministic intent validator, multi-game profiles, and universal laptop planner."""

from __future__ import annotations

import json
import pathlib
from typing import Any

from .hardware import HardwareProfile, classify_laptop_tier
from .vendors import build_vendor_guidance, load_json_catalog

VALID_PRIORITIES = ("smooth", "adaptive", "balanced", "visuals", "thermals")
from .paths import PROFILES_DIR


def validate_intent(raw_intent: dict[str, Any] | None) -> dict[str, Any]:
    """Strictly sanitize any user or LLM-produced intent JSON against an allowlist."""
    safe = {"target_fps": 60, "priority": "smooth", "recording": False}
    if not isinstance(raw_intent, dict):
        return safe
    fps = raw_intent.get("target_fps")
    if isinstance(fps, int) and 30 <= fps <= 240:
        safe["target_fps"] = fps
    prio = raw_intent.get("priority")
    if isinstance(prio, str) and prio.lower() in VALID_PRIORITIES:
        safe["priority"] = prio.lower()
    rec = raw_intent.get("recording")
    if isinstance(rec, bool):
        safe["recording"] = rec
    return safe


def parse_goal_keywords(goal_text: str) -> dict[str, Any]:
    """Deterministic zero-AI keyword mapper from plain-English goals to safe intent JSON."""
    low = goal_text.lower()
    intent = {"target_fps": 60, "priority": "smooth", "recording": False}
    for fps_tok in (165, 144, 120, 90, 72, 48, 60, 40, 30):
        if str(fps_tok) in low:
            intent["target_fps"] = fps_tok
            break

    if any(k in low for k in ("cool", "thermal", "heat", "temp", "battery", "quiet")):
        intent["priority"] = "thermals"
    elif any(k in low for k in ("adaptive", "vrr", "gsync", "g-sync", "freesync", "high fps")):
        intent["priority"] = "adaptive"
    elif any(k in low for k in ("visual", "best look", "sharp", "ultra", "quality")):
        intent["priority"] = "visuals"
    elif "balanced" in low:
        intent["priority"] = "balanced"
    else:
        intent["priority"] = "smooth"

    intent["recording"] = any(k in low for k in ("record", "alt+z", "shadowplay", "obs", "stream", "capture"))
    return validate_intent(intent)


def _load_json_safe(path: pathlib.Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def resolve_catalog_tier(hw: HardwareProfile) -> dict[str, Any]:
    """Map HardwareProfile to the 7 universal public tiers in data/hardware_tiers.json."""
    tiers = load_json_catalog("hardware_tiers.json").get("tiers", [])
    gpu = hw.primary_gpu
    vram_mb = gpu.vram_mb if gpu else 0
    if gpu and not gpu.is_discrete:
        target_id = "Handheld_APU" if hw.laptop_tier == "Handheld / Strong APU" else "MinSpec_iGPU"
        for t in tiers:
            if t.get("id") == target_id:
                return t
    for t in tiers:
        if t.get("id") == "Handheld_APU":
            continue
        if int(t.get("min_vram_mb", 0)) <= vram_mb <= int(t.get("max_vram_mb", 9999999)):
            return t
    return {"id": "Mid_6GB", "label": "Mid-Range 6 GB VRAM GPU"}


def load_game_profile(game_name: str) -> dict[str, Any] | None:
    """Auto-discover matching profile from profiles/*.json (ignoring engines.json)."""
    low = game_name.strip().lower()
    if not PROFILES_DIR.exists():
        return None
    for jf in sorted(PROFILES_DIR.glob("*.json")):
        if jf.name.lower() == "engines.json":
            continue
        data = _load_json_safe(jf)
        if not data:
            continue
        title = str(data.get("game", "")).lower()
        aliases = [str(a).lower() for a in data.get("aliases", [])]
        if (title and (low in title or title in low)) or any(a and a in low for a in aliases):
            return data
        stem_tok = jf.stem.replace("_", " ")
        if stem_tok and stem_tok in low:
            return data
    return None


def load_engine_guide(engine_name: str) -> dict[str, Any]:
    data = _load_json_safe(PROFILES_DIR / "engines.json") or {}
    engines = data.get("engines", {})
    if engine_name in engines:
        return engines[engine_name]
    return engines.get("Generic / Unknown", {})


def _validate_schema(settings: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    validated: dict[str, Any] = {}
    for key, val in settings.items():
        rule = schema.get(key)
        if not rule:
            continue
        if rule.get("type") == "bool" and isinstance(val, bool):
            validated[key] = val
        elif rule.get("type") == "int" and isinstance(val, int) and rule.get("min", 0) <= val <= rule.get("max", 0):
            validated[key] = val
    return validated


def _upscaler_advice(hw: HardwareProfile, use_dx12: bool = True) -> str:
    gpu = hw.primary_gpu
    if gpu and gpu.vendor == "NVIDIA" and gpu.is_rtx:
        if hw.screen_height >= 1440 and (gpu.vram_mb / 1024.0) >= 7.5:
            return "NVIDIA DLSS Quality (Transformer model recommended at 1440p+)."
        return "NVIDIA DLSS Quality (~83% render, CNN/legacy model sharper & lighter at 1080p)." if use_dx12 else "Native 1080p or DLSS/FSR Quality."
    if gpu and gpu.vendor == "Intel" and gpu.is_discrete:
        return "Intel XeSS Quality (XMX hardware accelerated on Intel Arc)."
    if gpu and gpu.vendor == "AMD":
        return "AMD FSR 3/4 Quality (or Intel XeSS Quality if supported)."
    return "FSR / XeSS Quality (or 720p-900p render scale on entry iGPUs)."


def _common_laptop_notes(hw: HardwareProfile, intent: dict[str, Any], storage_type: str | None = None) -> list[str]:
    notes: list[str] = []
    if hw.on_battery:
        bat_txt = f" ({hw.battery_percent}%)" if hw.battery_percent is not None else ""
        notes.append(f"Laptop is on BATTERY{bat_txt} — plug in AC charger before gaming for stable clocks & longevity.")
    if hw.power_saver_active:
        notes.append("Windows Battery Saver is ON — turn it OFF when plugged in to avoid artificial frame drops.")
    stype = storage_type or hw.storage_type
    if stype == "HDD":
        notes.append("Game appears to be on a mechanical HDD — expect open-world traversal hitches; migrate to SSD when possible.")
    if hw.is_hybrid_cpu:
        aff = f" (/affinity {hw.pcore_affinity_hex})" if hw.pcore_affinity_hex else ""
        notes.append(f"Hybrid P+E CPU detected — optional Steam Launch Option pinning P-cores{aff} helps older/stuttery engines (zero duplicate EXE).")
    if hw.is_hybrid_laptop:
        notes.append("Hybrid MUX/Optimus laptop detected — force dGPU High Performance per-app in Windows Graphics Settings (and confirm G-SYNC/FreeSync is active in the GPU driver panel before relying on VRR).")
    if hw.sync_advice:
        notes.append(f"Refresh Sync: {hw.sync_advice.summary}")
    if hw.game_dvr_enabled:
        notes.append("Windows GameDVR background capture is ON — turn it OFF to save GPU/VRAM and prevent overlay crashes.")
    if intent["recording"]:
        rec_note = "Recording active: keep strictly ONE overlay active, disable GameDVR, and record at an exact Hz divisor (e.g., 60Hz for 60 FPS)."
        if hw.shadowplay_desktop_capture:
            rec_note += " ShadowPlay Desktop Capture appears ON — disable during Borderless gameplay to prevent minor capture hitches."
        notes.append(rec_note)
    return notes


def _build_control_plan(
    hw: HardwareProfile,
    intent: dict[str, Any],
    profile: dict[str, Any],
    telemetry_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    vram_gb = (hw.primary_gpu.vram_mb / 1024.0) if hw.primary_gpu else 4.0
    is_rtx = bool(hw.primary_gpu and hw.primary_gpu.is_rtx)
    ram_gb = hw.ram_gb
    prio = intent["priority"]

    use_dx12 = is_rtx and vram_gb >= 4.5
    api = "-dx12" if use_dx12 else "-dx11"
    render_scale = 0.8333 if use_dx12 else (1.0 if vram_gb >= 5.5 else 0.85)
    rw = int(round((hw.screen_width * render_scale) / 8.0) * 8)
    rh = int(round((hw.screen_height * render_scale) / 8.0) * 8)
    if hw.screen_width == 1920 and hw.screen_height == 1080 and use_dx12:
        rw, rh = 1600, 900

    tex_res = 2 if (not use_dx12 and vram_gb >= 5.5) else (3 if vram_gb >= 10.5 else (2 if vram_gb >= 7.5 else 1))
    pool_floor = 1024 if (vram_gb < 4.5 or ram_gb <= 9.0) else (1536 if vram_gb < 7.5 else (2048 if vram_gb < 11.5 else 3072))

    if telemetry_summary and telemetry_summary.get("type") == "control_pool_guard":
        res = telemetry_summary["result"]
        if res.get("peak_over_budget_mb", 0) >= 400 and (ram_gb <= 9.0 or prio == "thermals"):
            pool_floor = max(1024, pool_floor - 256)

    ssr = 1 if (vram_gb >= 7.5 and prio != "thermals") else 0
    settings: dict[str, Any] = {
        "m_iOutputResolutionX": hw.screen_width,
        "m_iOutputResolutionY": hw.screen_height,
        "m_iRenderResolutionX": rw,
        "m_iRenderResolutionY": rh,
        "m_eWindowMode": 1,
        "m_eVSync": 0,
        "m_bFilmGrain": False,
        "m_bVignette": False,
        "m_bDepthOfField": False,
        "m_eMotionBlur": 0,
        "m_eAllowHDR": 1 if hw.hdr_enabled else 0,
        "m_eTextureResolution": tex_res,
        "m_eTextureFilteringQuality": 2 if vram_gb >= 4.5 else 1,
        "m_eLodDetail": 2 if vram_gb >= 4.5 else 1,
        "m_eShadowResolutionQuality": 1 if vram_gb >= 4.5 else 0,
        "m_eShadowFilteringQuality": 1 if vram_gb >= 4.5 else 0,
        "m_eVolumeLightQuality": 1 if vram_gb >= 4.5 else 0,
        "m_eVolumetricSpotLightQuality": 1 if vram_gb >= 4.5 else 0,
        "m_eSSAOQuality": 1,
        "m_eSSRQuality": ssr,
        "m_eFoliageQuality": 1 if vram_gb >= 4.5 else 0,
        "m_eEffectQuality": 1,
        "m_eBuffersQuality": 1,
        "m_ePostProcessQuality": 1 if vram_gb >= 4.5 else 0,
        "m_eDLSSQuality": 1 if use_dx12 else 0,
        "m_bDLSSLegacyModel": not (is_rtx and hw.screen_height >= 1440 and vram_gb >= 7.5),
        "m_eRTReflectionQuality": 0,
        "m_bUncapFPS": False,
    }
    validated_settings = _validate_schema(settings, profile.get("renderer_ini_schema", {}))

    notes = [
        f"Recommended launch flag: {api}" + (f" (Steam P-Core mask: /affinity {hw.pcore_affinity_hex})" if hw.is_hybrid_cpu and hw.pcore_affinity_hex else ""),
        f"Upscaler: {_upscaler_advice(hw, use_dx12=use_dx12)}",
        f"PoolGuard floor: {pool_floor} MB (zero-ReShade iphlpapi.dll prevents DX12 ~100 MB clay collapse).",
        "Type B blackout recovery (3D black, HUD/outlines visible): ESC -> Options -> Display -> toggle Volumetric Lighting.",
    ] + _common_laptop_notes(hw, intent)

    return {
        "game": profile["game"],
        "engine": profile.get("engine", "Northlight (Remedy)"),
        "mode": "validated_control_profile",
        "tier": hw.laptop_tier or classify_laptop_tier(hw),
        "intent": intent,
        "recommended_api": api,
        "pool_guard_min_mb": pool_floor,
        "validated_settings": validated_settings,
        "beginner_guide": load_engine_guide(profile.get("engine", "Northlight (Remedy)")),
        "notes": notes,
    }


def _build_arkham_city_plan(hw: HardwareProfile, intent: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    vram_gb = (hw.primary_gpu.vram_mb / 1024.0) if hw.primary_gpu else 4.0
    ram_gb = hw.ram_gb
    prio = intent["priority"]

    if prio == "thermals" or hw.on_battery or vram_gb < 3.5:
        fps_cap = 60
    elif hw.sync_advice and hw.sync_advice.vrr_active_hint and prio == "adaptive":
        fps_cap = min(120, hw.sync_advice.best_target_fps)
    elif hw.current_hz == 144 and not (hw.sync_advice and hw.sync_advice.vrr_active_hint):
        fps_cap = 72
    else:
        fps_cap = 60

    pool_mb = 1024 if (vram_gb < 4.0 or ram_gb <= 9.0) else (1536 if vram_gb < 5.5 else 2048)
    raw = {
        "PhysXLevel": 0,
        "PoolSize": pool_mb,
        "OneFrameThreadLag": (hw.cpu_threads < 6 or vram_gb < 3.8 or fps_cap > 120),
        "bInitializeShadersOnDemand": False,
        "bEnableAsyncDefrag": False,
        "AllowD3D11": True,
        "bUseVSync": False,
        "MaxSmoothedFrameRate": fps_cap,
    }
    validated = _validate_schema(raw, profile.get("engine_ini_schema", {}))
    notes = list(profile.get("mandatory_safety_rules", []))
    notes.append(f"Recommended frame cap: {fps_cap} FPS (in-game VSync OFF + GPU driver V-Sync ON, ONE cap only).")
    notes.extend(_common_laptop_notes(hw, intent))
    return {
        "game": profile["game"],
        "engine": profile.get("engine", "Unreal Engine 3 (Rocksteady)"),
        "mode": "validated_arkham_city_profile",
        "tier": hw.laptop_tier or classify_laptop_tier(hw),
        "intent": intent,
        "recommended_fps_cap": fps_cap,
        "validated_settings": validated,
        "beginner_guide": load_engine_guide(profile.get("engine", "Unreal Engine 3 (Rocksteady)")),
        "notes": notes,
    }


def _build_sleeping_dogs_plan(hw: HardwareProfile, intent: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    vram_gb = (hw.primary_gpu.vram_mb / 1024.0) if hw.primary_gpu else 4.0
    prio = intent["priority"]
    aa_level = 2 if (vram_gb >= 10.0 and prio == "visuals") else (1 if vram_gb >= 4.5 else 0)
    fps_cap = 72 if (hw.current_hz == 144 and not (hw.sync_advice and hw.sync_advice.vrr_active_hint) and prio != "thermals") else 60
    raw = {
        "Windowed": False,
        "VSync": False,
        "AAQuality": aa_level,
        "ShadowRes": 1 if vram_gb < 7.5 else 2,
        "ShadowFilter": 1 if vram_gb < 7.5 else 2,
        "SSAO": 1 if vram_gb < 7.5 else 2,
        "WorldDensity": 1 if (vram_gb < 4.5 or prio == "thermals") else 2,
        "MotionBlur": 0,
    }
    validated = _validate_schema(raw, profile.get("settings_schema", {}))
    notes = list(profile.get("mandatory_safety_rules", []))
    notes.append(f"Recommended external FPS cap: {fps_cap} FPS (driver V-Sync ON + in-game V-Sync OFF).")
    notes.extend(_common_laptop_notes(hw, intent))
    return {
        "game": profile["game"],
        "engine": profile.get("engine", "UFG Engine (SDDE)"),
        "mode": "validated_sleeping_dogs_profile",
        "tier": hw.laptop_tier or classify_laptop_tier(hw),
        "intent": intent,
        "recommended_fps_cap": fps_cap,
        "validated_settings": validated,
        "beginner_guide": load_engine_guide(profile.get("engine", "UFG Engine (SDDE)")),
        "notes": notes,
    }


def build_optimization_plan(
    hw: HardwareProfile,
    game_name: str,
    goal_text: str = "",
    raw_intent: dict[str, Any] | None = None,
    telemetry_summary: dict[str, Any] | None = None,
    pcgw_info: dict[str, Any] | None = None,
    engine_hint: str | None = None,
    history_trends: dict[str, Any] | None = None,
    storage_type: str | None = None,
    usage_mode: str = "gaming",
) -> dict[str, Any]:
    """Generate a strictly validated, read-only, vendor-aware optimization plan JSON for any game."""
    intent = validate_intent(raw_intent) if raw_intent is not None else parse_goal_keywords(goal_text)
    profile = load_game_profile(game_name)
    app_id = str(profile.get("steam_app_id", "")) if profile else ""
    cat_tier = resolve_catalog_tier(hw)

    if profile and app_id == "870780":
        plan = _build_control_plan(hw, intent, profile, telemetry_summary)
    elif profile and app_id == "200260":
        plan = _build_arkham_city_plan(hw, intent, profile)
    elif profile and app_id == "307690":
        plan = _build_sleeping_dogs_plan(hw, intent, profile)
    elif profile:
        vram_gb = (hw.primary_gpu.vram_mb / 1024.0) if hw.primary_gpu else 4.0
        eng = profile.get("engine", engine_hint or "Generic / Unknown")
        tier = hw.laptop_tier or classify_laptop_tier(hw)
        fps_cap = 72 if (hw.current_hz == 144 and not (hw.sync_advice and hw.sync_advice.vrr_active_hint) and intent["priority"] != "thermals") else 60
        notes = list(profile.get("mandatory_safety_rules", []))
        notes.append(f"Recommended external FPS cap: {fps_cap} FPS (in-game VSync OFF + driver V-Sync ON).")
        notes.append(f"Upscaler tip: {_upscaler_advice(hw)}")
        notes.extend(_common_laptop_notes(hw, intent, storage_type=storage_type))
        plan = {
            "game": profile["game"],
            "engine": eng,
            "mode": f"validated_{app_id or 'custom'}_profile",
            "intent": intent,
            "tier": tier,
            "recommended_fps_cap": fps_cap,
            "config_file": profile.get("config_file", ""),
            "beginner_guide": load_engine_guide(eng),
            "notes": notes,
        }
    else:
        vram_gb = (hw.primary_gpu.vram_mb / 1024.0) if hw.primary_gpu else 4.0
        tier = hw.laptop_tier or classify_laptop_tier(hw)
        eng = engine_hint or "Generic / Unknown"
        notes = [
            f"Hardware tier: {tier} / {cat_tier.get('id')} ({vram_gb:.1f} GB VRAM, {hw.ram_gb} GB RAM, {hw.screen_width}x{hw.screen_height} @ {hw.current_hz}Hz).",
            f"Upscaler tip: {_upscaler_advice(hw)}",
            "Generic rule: Disable Motion Blur, Film Grain, Depth of Field; cap FPS via ONE limiter (driver or RTSS) with in-game VSync OFF + driver V-Sync ON.",
        ]
        if vram_gb < 7.5:
            notes.append("Keep Textures Medium/High (within VRAM), Ray Tracing OFF, and Volumetric Fog Medium to prevent VRAM spill.")
        notes.extend(_common_laptop_notes(hw, intent, storage_type=storage_type))
        plan = {
            "game": game_name,
            "engine": eng,
            "mode": "generic_validated_rules",
            "intent": intent,
            "tier": tier,
            "beginner_guide": load_engine_guide(eng),
            "notes": notes,
        }

    plan["usage_mode"] = usage_mode
    plan["catalog_tier_id"] = cat_tier.get("id", "Mid_6GB")
    plan["vendor_guidance"] = build_vendor_guidance(hw, usage_mode="recording" if intent["recording"] else usage_mode)

    if pcgw_info and pcgw_info.get("found"):
        hints = pcgw_info.get("hints", {})
        plan["pcgamingwiki"] = {
            "url": pcgw_info.get("url"),
            "api_notes": hints.get("api_notes", []),
            "issues_headings": hints.get("issues_headings", []),
            "unresolved_issues": hints.get("unresolved_issues", [])[:6],
            "fixed_issues": hints.get("fixed_issues", [])[:6],
        }
    if telemetry_summary:
        plan["telemetry_feedback"] = telemetry_summary
    if history_trends and history_trends.get("sessions", 0) > 0:
        plan["history_trends"] = history_trends
        for alert in history_trends.get("alerts", []):
            plan["notes"].append(f"[History Trend] {alert}")
    return plan
