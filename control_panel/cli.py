"""CLI & interactive menu for Gaming Control Panel v1.1.0 (All-Laptop AI, zero-telemetry)."""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

from . import __version__
from .bloatware import remove_bloatware_package, scan_bloatware
from .config_adapter import apply_config_changes, list_backups, preview_config_changes, restore_backup
from .hardware import scan_hardware
from .health_report import build_post_game_report
from .history import analyze_game_trends, record_session
from .knowledge_store import learn_from_pcgw, rebuild_index
from .nvidia_mcp import DEFAULT_NVIDIA_MCP_URL, NvidiaAppMcpClient, get_nvidia_mcp_snapshot
from .ollama_advisor import (
    DEFAULT_MODEL,
    ask_with_rag,
    goal_to_validated_intent,
    is_ollama_available,
    recommend_local_model,
)
from .pcgw_client import fetch_pcgw_info
from .permissions import load_permissions, prompt_permissions_interactive
from .pipeline import run_guided_pipeline
from .privacy import build_sanitized_ai_prompt
from .runtime_doctor import install_official_runtime, scan_installed_runtimes
from .session_manager import restore_gaming_session, scan_session_candidates, start_gaming_session
from .steam_scanner import inspect_custom_folder, scan_steam_library
from .telemetry import analyze_file
from .troubleshooter import diagnose_problem
from .tuner import build_optimization_plan, resolve_catalog_tier
from .vendors import VALID_USAGE_MODES, build_usage_profile, build_vendor_guidance, detect_nvidia_smi


def _print_hw(probe_path: str | None = None) -> None:
    hw = scan_hardware(storage_probe_path=probe_path)
    gpu_txt = f"{hw.primary_gpu.name} ({hw.primary_gpu.vram_mb} MB VRAM, {hw.primary_gpu.vendor})" if hw.primary_gpu else "Unknown"
    vrr_txt = f"{hw.edid_range_hz[0]}-{hw.edid_range_hz[1]}Hz" if len(hw.edid_range_hz) == 2 else "None/Unknown"
    bat_txt = f"{hw.on_battery} ({hw.battery_percent}%)" if hw.battery_percent is not None else str(hw.on_battery)
    smi = detect_nvidia_smi()
    print(f"=== HARDWARE & LAPTOP AUDIT (Tier: {hw.laptop_tier} / {resolve_catalog_tier(hw).get('id')}) ===")
    print(f"OS        : {hw.os_name}")
    print(f"CPU       : {hw.cpu_name} ({hw.cpu_cores}C/{hw.cpu_threads}T, Hybrid P/E={hw.is_hybrid_cpu}, PCoreHex={hw.pcore_affinity_hex or 'N/A'})")
    print(f"GPU       : {gpu_txt} | Hybrid MUX={hw.is_hybrid_laptop}")
    if smi.get("available"):
        print(f"GPU Live  : {smi['temp_c']} C | VRAM {smi['vram_used_mb']}/{smi['vram_total_mb']} MB | Util {smi['gpu_util_pct']}% | {smi['pstate']}")
    print(f"RAM/Power : {hw.ram_gb} GB RAM | On Battery={bat_txt} | PowerSaver={hw.power_saver_active} | Drive={hw.storage_type}")
    print(f"Display   : {hw.screen_width}x{hw.screen_height} @ {hw.current_hz}Hz (Supported: {hw.supported_hz} | EDID 0xFD: {vrr_txt})")
    print(f"Win Flags : HDR={hw.hdr_enabled} | WinVRR={hw.windows_vrr_enabled} | SwapEff={hw.swap_effect_upgrade_enabled} | MPO_Off={hw.mpo_disabled} | TDR={hw.tdr_delay_sec}s | HAGS={hw.hags_enabled}")
    print(f"Capture   : GameDVR={hw.game_dvr_enabled} | ShadowPlayDesktopCap={hw.shadowplay_desktop_capture}")
    if hw.sync_advice:
        print(f"Sync Math : {hw.sync_advice.summary}")


def _print_steam() -> None:
    games = scan_steam_library()
    print(f"=== INSTALLED STEAM GAMES ({len(games)}) ===")
    for g in games:
        flags = [g.storage_type]
        if g.has_pool_guard:
            flags.append("PoolGuard")
        if g.extra_wrappers:
            flags.append(f"{len(g.extra_wrappers)} wrapper(s)")
        if g.crash_files:
            flags.append(f"{len(g.crash_files)} crash/dump(s)")
        print(f"  [{g.app_id}] {g.name} — {g.engine} [{', '.join(flags)}]")


def _run_menu() -> int:
    while True:
        print("\n=========================================================================")
        print(f"  GAMING CONTROL PANEL v{__version__} (Idea: razzprime23 | Built w/ Antigravity)")
        print("=========================================================================")
        print("  [1] Scan Laptop Hardware, EDID VRR, SSD, GPU Temp & Sync Math")
        print("  [2] Scan Installed Steam Library (Engine, Drive & Crash Dumps)")
        print("  [3] Dual-Mode Profile (Gaming / Daily Work / Battery / Recording)")
        print("  [4] GPU Vendor Panel & Optional NVIDIA App MCP Status")
        print("  [5] Gaming Session Booster (Scan / Pause Services / Restore After Game)")
        print("  [6] Bloatware Scanner & Safe User-Permissioned Removal")
        print("  [7] Post-Gaming Laptop Health & Session Review")
        print("  [8] Diagnose Issue (Crashes, Black Screen, Tearing, Stutter, Sync)")
        print("  [9] Ask Local Offline AI Doctor (SQLite FTS5 RAG + Ollama)")
        print(" [10] Learn Game Notes Into Local FTS5 KB (PCGamingWiki Title-Only)")
        print(" [11] Analyze Telemetry / Log File (PoolGuard / PresentMon v1-v2 / UE3)")
        print(" [12] Generate Validated Optimization Plan + Beginner Slider Guide")
        print(" [13] Preview / Apply / Restore Safe Game Config (Atomic SHA-256 Backup)")
        print(" [14] Export 100% Zero-PII AI Prompt (Paste Into Any Trusted AI)")
        print(" [15] Configure Your Permissions & Custom MCP Endpoint")
        print(" [16] Scan Missing 2000-2026 Game Runtimes & Legacy DLLs")
        print(" [17] Run Guided 2-Stage Pipeline (Graphics First -> AI & Health)")
        print("  [0] Exit")
        choice = input("\nSelect [0-17]: ").strip()
        if choice == "0":
            return 0
        perms = load_permissions()
        if choice == "1":
            _print_hw()
        elif choice == "2":
            _print_steam()
        elif choice == "3":
            m = input("Mode (gaming / work / battery / recording) [gaming]: ").strip().lower() or "gaming"
            print(json.dumps(build_usage_profile(scan_hardware(), mode=m), indent=2))
        elif choice == "4":
            hw = scan_hardware()
            mcp_out = (
                get_nvidia_mcp_snapshot(url=perms["nvidia_mcp_url"])
                if perms.get("allow_nvidia_mcp")
                else {"skipped": True, "reason": "Enable allow_nvidia_mcp via menu [15] or --permissions."}
            )
            print(json.dumps({"vendors": build_vendor_guidance(hw), "nvidia_mcp": mcp_out}, indent=2))
        elif choice == "5":
            sub = input("[S]can / [P]ause Tier-1 safe services / [R]estore after gaming: ").strip().lower()
            if sub == "p":
                ok = input("Pause safe Tier-1 services now (restored cleanly afterward)? [y/N]: ").strip().lower() == "y"
                print(json.dumps(start_gaming_session(confirm=ok, allow_service_pause=bool(perms.get("allow_service_pause"))), indent=2))
            elif sub == "r":
                ok = input("Restore paused services from journal now? [y/N]: ").strip().lower() == "y"
                print(json.dumps(restore_gaming_session(confirm=ok), indent=2))
            else:
                print(json.dumps(scan_session_candidates(), indent=2))
        elif choice == "6":
            rep = scan_bloatware()
            print(json.dumps(rep, indent=2))
            pkg = input("Optional exact package name to remove (Enter to skip): ").strip()
            if pkg and input(f"Permanently uninstall '{pkg}'? [y/N]: ").strip().lower() == "y":
                print(json.dumps(remove_bloatware_package(pkg, allow_bloatware_actions=bool(perms.get("allow_bloatware_actions")), confirm=True), indent=2))
        elif choice == "7":
            game = input("Game just played [Control]: ").strip() or "Control"
            fb = {
                "stuttered": input("Any stuttering? [y/N]: ").strip().lower() == "y",
                "hot_or_loud": input("Laptop felt hot/loud? [y/N]: ").strip().lower() == "y",
                "crashed": input("Any crash/black screen? [y/N]: ").strip().lower() == "y",
            }
            print(json.dumps(build_post_game_report(scan_hardware(), game_name=game, user_feedback=fb), indent=2))
        elif choice == "8":
            q = input("Describe symptom (e.g. black screen HDR tearing 144hz stutter): ").strip()
            print(json.dumps(diagnose_problem(q, hw_summary=scan_hardware().anonymized_summary()), indent=2))
        elif choice == "9":
            hw = scan_hardware()
            q = input("Ask anything about graphics, crashes, services, bloatware, or work/gaming mode: ").strip()
            if q:
                _, models = is_ollama_available()
                rec = recommend_local_model(hw.primary_gpu.vram_mb if hw.primary_gpu else 0, hw.ram_gb, installed=models)
                print(json.dumps(ask_with_rag(q, hw_summary=hw.anonymized_summary(), model=rec["recommended_model"]), indent=2))
        elif choice == "10":
            title = input("Game title to learn from PCGamingWiki (title-only): ").strip()
            if title:
                print(json.dumps(learn_from_pcgw(title, offline_only=not bool(perms.get("allow_pcgw_network"))), indent=2))
        elif choice == "11":
            fp = input("Path to .log / .csv / dump file: ").strip().strip('"')
            if fp and pathlib.Path(fp).exists():
                print(json.dumps(analyze_file(pathlib.Path(fp)), indent=2))
            else:
                print("File not found.")
        elif choice == "12":
            title = input("Game title: ").strip() or "Control"
            goal = input("Plain-English goal: ").strip()
            hw = scan_hardware()
            pcgw = fetch_pcgw_info(title, offline_only=True)
            print(json.dumps(build_optimization_plan(hw, title, goal_text=goal, pcgw_info=pcgw, history_trends=analyze_game_trends(title)), indent=2))
        elif choice == "13":
            sub = input("[P]review config / [L]ist backups / [R]estore backup: ").strip().lower()
            if sub == "l":
                print(json.dumps(list_backups(), indent=2))
            elif sub == "r":
                bdir = input("Backup folder path: ").strip().strip('"')
                if bdir:
                    print(json.dumps(restore_backup(bdir), indent=2))
            else:
                fp = input("Config file path: ").strip().strip('"')
                eng = input("Engine (UE5 / UE4 / UE3 / Northlight / Godot / RE_Engine / REDengine): ").strip()
                if fp and pathlib.Path(fp).is_file():
                    hw = scan_hardware()
                    prev = preview_config_changes([fp], eng, resolve_catalog_tier(hw).get("id", "Mid_6GB"), hdr_enabled=hw.hdr_enabled, screen_width=hw.screen_width)
                    print(json.dumps(prev, indent=2))
                    if prev and perms.get("allow_config_writes") and input("Apply with SHA-256 backup? [y/N]: ").strip().lower() == "y":
                        print(json.dumps(apply_config_changes(prev, pathlib.Path(fp).parent.name), indent=2))
        elif choice == "14":
            title = input("Game title: ").strip() or "Control"
            goal = input("Goal text: ").strip() or "smooth 60 fps"
            hw = scan_hardware()
            plan = build_optimization_plan(hw, title, goal_text=goal, pcgw_info=fetch_pcgw_info(title, offline_only=True), history_trends=analyze_game_trends(title))
            print("\n" + build_sanitized_ai_prompt(plan, hw.anonymized_summary()))
        elif choice == "15":
            prompt_permissions_interactive()
        elif choice == "16":
            fp = input("Optional game folder path for DLL markers (Enter to skip): ").strip().strip('"')
            print(json.dumps(scan_installed_runtimes(game_folder=fp or None), indent=2))
        elif choice == "17":
            game = input("Game title [Control]: ").strip() or "Control"
            goal = input("Plain-English goal [smooth 60 fps]: ").strip() or "smooth 60 fps"
            print(json.dumps(run_guided_pipeline(game, goal_text=goal), indent=2))
        else:
            print("Invalid choice.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"Gaming Control Panel v{__version__} (privacy-first all-laptop AI optimizer)")
    parser.add_argument("--version", action="store_true", help="Print version and exit")
    parser.add_argument("--permissions", action="store_true", help="Show or interactively edit local user permissions")
    parser.add_argument("--scan-hw", action="store_true", help="Scan hardware, EDID VRR, SSD, GPU temp, and OS flags")
    parser.add_argument("--scan-steam", action="store_true", help="Scan installed Steam games & crash dumps")
    parser.add_argument("--folder", help="Scan any custom game folder (non-Steam / Epic / GOG)")
    parser.add_argument("--vendors", action="store_true", help="Show NVIDIA / AMD Adrenalin / Intel Graphics guidance")
    parser.add_argument("--usage", choices=VALID_USAGE_MODES, help="Show tailored laptop settings for gaming/work/battery/recording")
    parser.add_argument("--mcp-status", action="store_true", help="Read-only health & driver/laptop status via NVIDIA App MCP")
    parser.add_argument("--mcp-apps", action="store_true", help="List NVIDIA App discovered games via MCP (read-only)")
    parser.add_argument("--mcp-url", help="Custom local MCP URL override (default comes from user permissions)")
    parser.add_argument("--mcp-call", help="Invoke a specific NVIDIA App MCP tool (mutating tools require --confirm)")
    parser.add_argument("--mcp-args", default="{}", help="JSON arguments for --mcp-call")
    parser.add_argument("--confirm", action="store_true", help="Explicit approval for mutating actions")
    parser.add_argument("--boost-scan", action="store_true", help="Read-only scan of pauseable services & heavy RAM/VRAM apps")
    parser.add_argument("--boost-start", action="store_true", help="Pause safe gaming services (requires permission + --confirm + Admin)")
    parser.add_argument("--services", help="Comma-separated allowlisted service names for --boost-start")
    parser.add_argument("--boost-restore", action="store_true", help="Restore services paused by --boost-start from journal")
    parser.add_argument("--bloat-scan", action="store_true", help="Read-only scan of removable consumer AppX bloatware")
    parser.add_argument("--remove-bloat", help="Remove ONE allowlisted bloatware AppX package (requires permission + --confirm)")
    parser.add_argument("--scan-runtimes", action="store_true", help="Read-only scan of 2000-2026 official game runtimes & missing DLLs")
    parser.add_argument("--install-runtime", help="Install ONE verified official redistributable via winget (requires permission + --confirm)")
    parser.add_argument("--pipeline", action="store_true", help="Run guided 2-stage flow: Graphics/Display/Runtimes -> AI/Session/Health")
    parser.add_argument("--from-handover", help="Load a Step 1 Universal Game Graphic Optimizer handover JSON (read-only)")
    parser.add_argument("--post-game-report", action="store_true", help="Generate post-gaming laptop health & session review")
    parser.add_argument("--kb-rebuild", action="store_true", help="Rebuild local SQLite FTS5 knowledge base index")
    parser.add_argument("--learn", help="Fetch public PCGamingWiki title-only notes and store in local FTS5 KB")
    parser.add_argument("--diagnose", help="Deterministic offline diagnosis for crashes, black screens, tearing, stutter, sync")
    parser.add_argument("--ask", help="Ask the RAG-grounded local AI Doctor any graphics/laptop/troubleshooting question")
    parser.add_argument("--preview-config", help="Dry-run diff preview for a supported game config file")
    parser.add_argument("--engine", default="Generic", help="Engine label for --preview-config / --apply-config")
    parser.add_argument("--apply-config", action="store_true", help="Apply --preview-config changes with SHA-256 backup (needs --confirm)")
    parser.add_argument("--list-backups", action="store_true", help="List saved atomic config backups")
    parser.add_argument("--restore-backup", help="Restore a backup folder created by --apply-config")
    parser.add_argument("--telemetry", help="Analyze PoolGuard log, PresentMon v1/v2 CSV, or crash dump")
    parser.add_argument("--record-history", action="store_true", help="Append anonymized numeric metrics to .tmp/session_history.json")
    parser.add_argument("--gpu-temp", type=int, default=None, help="Optional peak GPU temp (C) with --record-history")
    parser.add_argument("--vas-mb", type=int, default=None, help="Optional peak 32-bit VAS (MB) with --record-history")
    parser.add_argument("--history", action="store_true", help="Show anonymized multi-session trend report for --game")
    parser.add_argument("--pcgw", help="Fetch cached PCGamingWiki hints (title-only, 24h TTL)")
    parser.add_argument("--offline", action="store_true", help="Do not make network requests (cache only)")
    parser.add_argument("--plan", action="store_true", help="Generate validated optimization plan JSON")
    parser.add_argument("--export-prompt", action="store_true", help="Output zero-PII AI prompt card for --game")
    parser.add_argument("--recommend-model", action="store_true", help="Recommend VRAM-safe optional local Ollama model")
    parser.add_argument("--game", default="Control", help="Game title for --plan / --history / --export-prompt / --post-game-report")
    parser.add_argument("--goal", default="smooth 60 fps", help="Plain-English goal text for --plan")
    parser.add_argument("--ai", action="store_true", help="Use optional local Ollama pre-launch (keep_alive=0)")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Local Ollama model name")
    parser.add_argument("--json", action="store_true", help="Output raw JSON for scripting")
    args = parser.parse_args(argv)

    if args.version:
        print(f"Gaming Control Panel v{__version__}")
        return 0

    has_flag = any(
        (
            args.permissions, args.scan_hw, args.scan_steam, args.folder, args.vendors,
            args.usage, args.mcp_status, args.mcp_apps, args.mcp_call, args.boost_scan,
            args.boost_start, args.boost_restore, args.bloat_scan, args.remove_bloat,
            args.scan_runtimes, args.install_runtime, args.pipeline, args.from_handover,
            args.post_game_report, args.kb_rebuild, args.learn, args.diagnose, args.ask,
            args.preview_config, args.list_backups, args.restore_backup, args.telemetry,
            args.history, args.pcgw, args.plan, args.export_prompt, args.recommend_model,
        )
    )
    if not has_flag:
        return _run_menu()

    perms = load_permissions()
    if args.permissions:
        print(json.dumps(perms if args.json else prompt_permissions_interactive(), indent=2))

    if args.kb_rebuild:
        print(json.dumps({"indexed_docs": rebuild_index()}, indent=2))

    if args.learn:
        allow_net = (not args.offline) and (bool(perms.get("allow_pcgw_network")) or args.confirm)
        print(json.dumps(learn_from_pcgw(args.learn, offline_only=not allow_net), indent=2))

    if args.boost_scan:
        print(json.dumps(scan_session_candidates(), indent=2))

    if args.boost_start:
        svcs = [s.strip() for s in args.services.split(",") if s.strip()] if args.services else None
        print(json.dumps(start_gaming_session(selected_services=svcs, confirm=args.confirm, allow_service_pause=bool(perms.get("allow_service_pause"))), indent=2))

    if args.boost_restore:
        print(json.dumps(restore_gaming_session(confirm=args.confirm), indent=2))

    if args.bloat_scan:
        print(json.dumps(scan_bloatware(), indent=2))

    if args.remove_bloat:
        print(json.dumps(remove_bloatware_package(args.remove_bloat, allow_bloatware_actions=bool(perms.get("allow_bloatware_actions")), confirm=args.confirm), indent=2))

    if args.scan_runtimes:
        print(json.dumps(scan_installed_runtimes(game_folder=args.folder), indent=2))

    if args.install_runtime:
        print(json.dumps(install_official_runtime(args.install_runtime, allow_runtime_installs=bool(perms.get("allow_runtime_installs")), confirm=args.confirm), indent=2))

    if args.pipeline:
        print(json.dumps(run_guided_pipeline(args.game, goal_text=args.goal, folder_path=args.folder, usage_mode=args.usage or "gaming", use_ai=args.ai, model=args.model), indent=2))

    if args.from_handover:
        hp = pathlib.Path(args.from_handover)
        if not hp.is_file():
            print(f"[ERROR] Handover file not found: {hp}", file=sys.stderr)
            return 2
        packet = json.loads(hp.read_text(encoding="utf-8"))
        gname = str((packet.get("game") or {}).get("name") or args.game)
        hw = scan_hardware()
        bridge_out = {
            "step1_handover": packet,
            "step2_service_candidates": scan_session_candidates(),
            "step2_health_baseline": build_post_game_report(hw, game_name=gname),
            "step2_kb_ready": (pathlib.Path(__file__).resolve().parents[1] / ".tmp" / "knowledge.db").is_file(),
        }
        print(json.dumps(bridge_out, indent=2))

    if args.post_game_report:
        hw = scan_hardware()
        rep = build_post_game_report(hw, game_name=args.game)
        if args.ai and perms.get("allow_ollama_ai", True):
            _, models = is_ollama_available()
            rec = recommend_local_model(hw.primary_gpu.vram_mb if hw.primary_gpu else 0, hw.ram_gb, installed=models)
            rep["ai_health_coach"] = ask_with_rag(
                "Give 3 concise tips to improve laptop health, VRAM/RAM headroom, and smoothness after this gaming session.",
                hw_summary=hw.anonymized_summary(),
                extra_context=json.dumps(rep["next_actions"]),
                model=rec["recommended_model"],
            )
        print(json.dumps(rep, indent=2))

    if args.scan_hw:
        if args.json:
            print(json.dumps(scan_hardware(storage_probe_path=args.folder).to_dict(), indent=2))
        else:
            _print_hw(probe_path=args.folder)

    if args.scan_steam:
        if args.json:
            print(json.dumps([g.to_dict() for g in scan_steam_library()], indent=2))
        else:
            _print_steam()

    folder_info = None
    if args.folder:
        fp = pathlib.Path(args.folder)
        if not fp.exists():
            print(f"[ERROR] Folder not found: {fp}", file=sys.stderr)
            return 2
        folder_info = inspect_custom_folder(fp)
        print(json.dumps(folder_info.to_dict(), indent=2))

    if args.vendors:
        print(json.dumps(build_vendor_guidance(scan_hardware(), usage_mode=args.usage or "gaming"), indent=2))

    if args.usage:
        print(json.dumps(build_usage_profile(scan_hardware(), mode=args.usage), indent=2))

    mcp_url = args.mcp_url or str(perms.get("nvidia_mcp_url") or DEFAULT_NVIDIA_MCP_URL)
    if args.mcp_status or args.mcp_apps:
        if not (perms.get("allow_nvidia_mcp") or args.confirm or args.mcp_url):
            print(json.dumps({"available": False, "permission_required": True, "reason": "MCP is opt-in per user. Run --permissions (or pass --confirm / --mcp-url <url>) to query your local MCP server."}, indent=2))
        else:
            print(json.dumps(get_nvidia_mcp_snapshot(url=mcp_url, include_apps=args.mcp_apps), indent=2))

    if args.mcp_call:
        try:
            call_args = json.loads(args.mcp_args)
            client = NvidiaAppMcpClient(url=mcp_url)
            print(json.dumps(client.call_tool(args.mcp_call, call_args, allow_mutate=args.confirm), indent=2))
        except Exception as exc:
            print(f"[ERROR] MCP call blocked/failed: {exc}", file=sys.stderr)
            return 2

    if args.diagnose:
        hw = scan_hardware()
        diag = diagnose_problem(args.diagnose, hw_summary=hw.anonymized_summary())
        if args.ai and perms.get("allow_ollama_ai", True):
            _, models = is_ollama_available()
            rec = recommend_local_model(hw.primary_gpu.vram_mb if hw.primary_gpu else 0, hw.ram_gb, installed=models)
            diag["ai_doctor"] = ask_with_rag(
                args.diagnose,
                hw_summary=hw.anonymized_summary(),
                extra_context=json.dumps(diag["matches"][:2]),
                model=args.model if args.model != DEFAULT_MODEL else rec["recommended_model"],
            )
        print(json.dumps(diag, indent=2))

    if args.ask:
        hw = scan_hardware()
        _, models = is_ollama_available()
        rec = recommend_local_model(hw.primary_gpu.vram_mb if hw.primary_gpu else 0, hw.ram_gb, installed=models)
        chosen = args.model if args.model != DEFAULT_MODEL else rec["recommended_model"]
        print(json.dumps(ask_with_rag(args.ask, hw_summary=hw.anonymized_summary(), model=chosen), indent=2))

    if args.preview_config:
        hw = scan_hardware()
        tier_id = resolve_catalog_tier(hw).get("id", "Mid_6GB")
        previews = preview_config_changes(
            [args.preview_config],
            args.engine,
            tier_id,
            usage_mode=args.usage or "gaming",
            hdr_enabled=hw.hdr_enabled,
            screen_width=hw.screen_width,
        )
        out: dict[str, object] = {"dry_run": not (args.apply_config and args.confirm and perms.get("allow_config_writes")), "previews": previews}
        if args.apply_config:
            if not (args.confirm and perms.get("allow_config_writes")):
                out["note"] = "Read-only preview shown. Enable allow_config_writes in --permissions AND pass --confirm to write with SHA-256 backup."
            elif previews:
                out["applied"] = apply_config_changes(previews, args.game)
        print(json.dumps(out, indent=2))

    if args.list_backups:
        print(json.dumps(list_backups(), indent=2))

    if args.restore_backup:
        print(json.dumps(restore_backup(args.restore_backup), indent=2))

    tel_res = None
    if args.telemetry:
        p = pathlib.Path(args.telemetry)
        if not p.exists():
            print(f"[ERROR] Telemetry file not found: {p}", file=sys.stderr)
            return 2
        tel_res = analyze_file(p)
        print(json.dumps(tel_res, indent=2))
        if args.record_history and perms.get("allow_history_tracking", True):
            print(json.dumps({"history_recorded": record_session(args.game, tel_res, gpu_temp_c=args.gpu_temp, vas_mb=args.vas_mb)}, indent=2))

    if args.history:
        print(json.dumps(analyze_game_trends(args.game), indent=2))

    pcgw_res = None
    if args.pcgw:
        pcgw_res = fetch_pcgw_info(args.pcgw, offline_only=args.offline)
        print(json.dumps(pcgw_res, indent=2))

    if args.recommend_model:
        hw = scan_hardware()
        ok, models = is_ollama_available()
        vram = hw.primary_gpu.vram_mb if hw.primary_gpu else 0
        print(json.dumps({"ollama_running": ok, "installed_models": models, "recommendation": recommend_local_model(vram, hw.ram_gb, installed=models)}, indent=2))

    if args.plan or args.export_prompt:
        hw = scan_hardware(storage_probe_path=args.folder)
        raw_intent = None
        ai_meta = None
        if args.ai and perms.get("allow_ollama_ai", True):
            ai_res = goal_to_validated_intent(args.goal, model=args.model)
            ai_meta = ai_res
            if ai_res.get("ai_used") and ai_res.get("intent"):
                raw_intent = ai_res["intent"]
        if pcgw_res is None:
            pcgw_res = fetch_pcgw_info(args.game, offline_only=True)
        plan = build_optimization_plan(
            hw, args.game, goal_text=args.goal, raw_intent=raw_intent, telemetry_summary=tel_res,
            pcgw_info=pcgw_res, engine_hint=folder_info.engine if folder_info else None,
            history_trends=analyze_game_trends(args.game),
            storage_type=folder_info.storage_type if folder_info else None,
            usage_mode=args.usage or "gaming",
        )
        if ai_meta is not None:
            plan["ai_advisor"] = ai_meta
        if args.plan:
            print(json.dumps(plan, indent=2))
        if args.export_prompt:
            print(build_sanitized_ai_prompt(plan, hw.anonymized_summary()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
