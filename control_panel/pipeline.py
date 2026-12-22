"""Guided 2-Stage Pipeline: Stage 1 (Graphics/Display/Runtimes) -> Stage 2 (AI/Session/Health)."""

from __future__ import annotations

import pathlib
from typing import Any

from .hardware import scan_hardware
from .health_report import build_post_game_report
from .history import analyze_game_trends
from .ollama_advisor import DEFAULT_MODEL, goal_to_validated_intent, is_ollama_available, recommend_local_model
from .pcgw_client import fetch_pcgw_info
from .permissions import load_permissions
from .runtime_doctor import scan_installed_runtimes
from .session_manager import scan_session_candidates
from .steam_scanner import inspect_custom_folder
from .tuner import build_optimization_plan
from .vendors import build_usage_profile


def run_guided_pipeline(
    game_name: str,
    goal_text: str = "smooth 60 fps",
    folder_path: str | pathlib.Path | None = None,
    usage_mode: str = "gaming",
    use_ai: bool = False,
    model: str = DEFAULT_MODEL,
) -> dict[str, Any]:
    """Execute the full recommended read-only 2-stage flow without mutating any game or OS state."""
    perms = load_permissions()
    hw = scan_hardware(storage_probe_path=str(folder_path) if folder_path else None)
    folder_info = inspect_custom_folder(folder_path) if folder_path and pathlib.Path(folder_path).exists() else None
    effective_game = folder_info.name if (folder_info and game_name == "Control" and "control" not in folder_info.name.lower()) else game_name

    # === STAGE 1: Graphics, Display Sync, Vendor Panel & 2000-2026 Runtimes ===
    runtimes = scan_installed_runtimes(game_folder=folder_path)
    usage_profile = build_usage_profile(hw, mode=usage_mode)
    pcgw = fetch_pcgw_info(effective_game, offline_only=not bool(perms.get("allow_pcgw_network")))

    raw_intent = None
    ai_meta = None
    if use_ai and perms.get("allow_ollama_ai", True):
        _, models = is_ollama_available()
        vram = hw.primary_gpu.vram_mb if hw.primary_gpu else 0
        rec = recommend_local_model(vram, hw.ram_gb, installed=models)
        chosen = model if model != DEFAULT_MODEL else rec["recommended_model"]
        ai_meta = goal_to_validated_intent(goal_text, model=chosen)
        if ai_meta.get("ai_used") and ai_meta.get("intent"):
            raw_intent = ai_meta["intent"]

    trends = analyze_game_trends(effective_game)
    plan = build_optimization_plan(
        hw,
        effective_game,
        goal_text=goal_text,
        raw_intent=raw_intent,
        pcgw_info=pcgw,
        engine_hint=folder_info.engine if folder_info else None,
        history_trends=trends,
        storage_type=folder_info.storage_type if folder_info else None,
        usage_mode=usage_mode,
    )
    if ai_meta is not None:
        plan["ai_advisor"] = ai_meta

    # === STAGE 2: AI Optimizer, Session Boost Preview & Laptop Health ===
    boost_preview = scan_session_candidates()
    health_baseline = build_post_game_report(hw, game_name=effective_game)

    next_steps = [
        "1. Fix any missing official runtimes listed under stage_1.runtimes_summary.missing (use --install-runtime <id> --confirm).",
        "2. Apply the validated graphics/refresh/vendor-panel plan first (in-game VSync OFF + driver VSync ON + ONE FPS cap).",
        "3. Optionally run --boost-start --confirm (Admin) before launching, then --boost-restore --confirm + --post-game-report afterward.",
    ]

    return {
        "pipeline": "Gaming Control Panel Guided 2-Stage Flow (Read-Only Default)",
        "game": effective_game,
        "usage_mode": usage_mode,
        "stage_1_graphics_display_and_runtimes": {
            "laptop_tier": hw.laptop_tier,
            "sync_math": hw.sync_advice.summary if hw.sync_advice else "",
            "runtimes_summary": {
                "installed_count": runtimes["installed_count"],
                "missing_count": runtimes["missing_count"],
                "missing_ids": [m["id"] for m in runtimes["missing"]],
                "folder_hints": runtimes["folder_hints"],
            },
            "usage_profile": usage_profile["windows_settings"],
            "graphics_plan": plan,
        },
        "stage_2_ai_session_and_health": {
            "ai_advisor": ai_meta or {"ai_used": False, "reason": "Pass --ai to enable optional pre-launch Ollama (keep_alive=0)."},
            "boost_preview": {
                "pauseable_services": [s["name"] for s in boost_preview["pauseable_running_services"]],
                "heavy_apps_ram_mb": boost_preview["estimated_app_ram_mb"],
            },
            "health_baseline": {
                "thermal": health_baseline["thermal_health"],
                "memory": health_baseline["memory_health"],
                "storage": health_baseline["storage_health"],
                "power": health_baseline["power_health"],
            },
        },
        "recommended_order": next_steps,
    }
