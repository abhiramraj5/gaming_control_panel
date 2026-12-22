"""Unit tests for Gaming Control Panel v0.2.0 (pure stdlib, zero network or GPU required)."""

from __future__ import annotations

import json
import pathlib
import tempfile
import unittest
from unittest import mock

from control_panel.bloatware import is_protected_package, remove_bloatware_package, scan_bloatware
from control_panel.config_adapter import apply_config_changes, list_backups, preview_config_changes, restore_backup
from control_panel.hardware import (
    GpuInfo,
    HardwareProfile,
    classify_laptop_tier,
    compute_sync_advice,
    parse_directx_global_settings,
    parse_edid_vrr_range,
)
from control_panel.health_report import build_post_game_report
from control_panel.history import analyze_game_trends, record_session
from control_panel.knowledge_store import learn_text_entry, rebuild_index, search_fts
from control_panel.nvidia_mcp import NvidiaAppMcpClient, parse_streamable_http_body
from control_panel.ollama_advisor import (
    INTENT_JSON_SCHEMA,
    ask_with_rag,
    extract_json_object,
    goal_to_validated_intent,
    recommend_local_model,
)
from control_panel.pcgw_client import _extract_revision_wikitext, _extract_wiki_hints, fetch_pcgw_info
from control_panel.permissions import load_permissions, save_permissions
from control_panel.pipeline import run_guided_pipeline
from control_panel.privacy import anonymize_game_key, build_sanitized_ai_prompt, redact_text
from control_panel.rag import retrieve_context
from control_panel.paths import DATA_DIR, PROFILES_DIR
from control_panel.pe_deps import parse_pe_info
from control_panel.runtime_doctor import install_official_runtime, load_runtimes_catalog, scan_installed_runtimes
from control_panel.security_guard import (
    build_integrity_manifest,
    dpapi_protect,
    dpapi_unprotect,
    is_allowed_url,
    verify_integrity_manifest,
)
from control_panel.session_manager import restore_gaming_session, start_gaming_session
from control_panel.steam_scanner import detect_engine, inspect_custom_folder, parse_acf_manifest, parse_vdf_library_paths, scan_steam_library
from control_panel.telemetry import analyze_file, parse_crash_log, parse_pool_guard_log, parse_presentmon_csv
from control_panel.troubleshooter import diagnose_problem, load_troubleshooting_db
from control_panel.tuner import build_optimization_plan, parse_goal_keywords, resolve_catalog_tier, validate_intent
from control_panel.vendors import build_usage_profile, build_vendor_guidance, load_json_catalog


def _make_hw(
    vram_mb: int = 6144,
    is_rtx: bool = True,
    vendor: str = "NVIDIA",
    is_discrete: bool = True,
    ram_mb: int = 16384,
    cur_hz: int = 144,
    sup_hz=None,
    vrr_active: bool = False,
    edid_range=None,
    on_battery: bool = False,
    gpu_name: str | None = None,
) -> HardwareProfile:
    sup = sup_hz or [60, 144]
    name = gpu_name or ("RTX 3060 Test" if is_rtx else "GTX 1660 Test")
    gpu = GpuInfo(name=name, vram_mb=vram_mb, vendor=vendor, is_rtx=is_rtx, is_discrete=is_discrete)
    hw = HardwareProfile(
        os_name="Windows 11",
        cpu_name="Test CPU",
        cpu_cores=8,
        cpu_threads=12,
        is_hybrid_cpu=True,
        ram_mb=ram_mb,
        on_battery=on_battery,
        screen_width=1920,
        screen_height=1080,
        current_hz=cur_hz,
        supported_hz=sup,
        hdr_enabled=False,
        gpus=[gpu],
        primary_gpu=gpu,
        pcore_affinity_hex="FF",
        edid_range_hz=edid_range or [],
        windows_vrr_enabled=vrr_active,
        shadowplay_desktop_capture=True,
        sync_advice=compute_sync_advice(cur_hz, sup, vrr_active=vrr_active, edid_range_hz=edid_range),
    )
    hw.laptop_tier = classify_laptop_tier(hw)
    return hw


def _build_fake_edid(v_min: int, v_max: int, flags: int = 0) -> bytes:
    buf = bytearray(128)
    buf[0:8] = b"\x00\xff\xff\xff\xff\xff\xff\x00"
    # Descriptor slot 0 at offset 54: tag 0xFD Display Range Limits
    buf[54:58] = bytes([0x00, 0x00, 0x00, 0xFD])
    buf[58] = flags
    buf[59] = v_min
    buf[60] = v_max
    return bytes(buf)


class TestSmartGameOptimizer(unittest.TestCase):
    def test_sync_advice_exact_non_integer_and_vrr(self) -> None:
        self.assertTrue(compute_sync_advice(60, [60]).is_exact_60_sync)
        self.assertTrue(compute_sync_advice(120, [60, 120]).is_exact_60_sync)
        self.assertTrue(compute_sync_advice(240, [60, 120, 240]).is_exact_60_sync)
        a144 = compute_sync_advice(144, [60, 144])
        self.assertFalse(a144.is_exact_60_sync)
        self.assertIn("60Hz", a144.summary)
        self.assertIn("72 FPS", a144.summary)

        vrr144 = compute_sync_advice(144, [60, 144], vrr_active=True, edid_range_hz=[48, 144])
        self.assertTrue(vrr144.vrr_active_hint)
        self.assertEqual(vrr144.best_target_fps, 141)
        self.assertIn("VRR WINDOW", vrr144.summary)

    def test_edid_directx_flags_and_laptop_tiers(self) -> None:
        self.assertEqual(parse_edid_vrr_range(_build_fake_edid(48, 144, 0)), [48, 144])
        self.assertEqual(parse_edid_vrr_range(_build_fake_edid(48, 45, 0x02)), [48, 300])
        self.assertEqual(parse_edid_vrr_range(b"\x00" * 64), [])

        dx = parse_directx_global_settings("SwapEffectUpgradeEnable=1;VRROptimizeEnable=1;AutoHDREnable=0;")
        self.assertTrue(dx["swap_effect_upgrade_enabled"])
        self.assertTrue(dx["windows_vrr_enabled"])
        self.assertFalse(dx["auto_hdr_enabled"])

        self.assertEqual(_make_hw(vram_mb=512, is_rtx=False, vendor="Intel", is_discrete=False, gpu_name="Intel UHD Graphics").laptop_tier, "iGPU / Entry")
        self.assertEqual(_make_hw(vram_mb=4096, is_rtx=False, vendor="AMD", is_discrete=False, ram_mb=16384, gpu_name="AMD Radeon 780M").laptop_tier, "Handheld / Strong APU")
        self.assertEqual(_make_hw(vram_mb=4096, is_rtx=True).laptop_tier, "4GB Discrete")
        self.assertEqual(_make_hw(vram_mb=6144, is_rtx=True).laptop_tier, "6GB Discrete")
        self.assertEqual(_make_hw(vram_mb=8192, is_rtx=True).laptop_tier, "8-10GB Discrete")
        self.assertEqual(_make_hw(vram_mb=16384, is_rtx=True).laptop_tier, "12GB+ Discrete")

    def test_vdf_acf_engine_detection_and_custom_folder(self) -> None:
        vdf = '"libraryfolders"\n{\n  "0" { "path" "D:\\\\SteamLibrary" }\n}'
        self.assertEqual(parse_vdf_library_paths(vdf), [pathlib.Path(r"D:\SteamLibrary")])
        acf = '"AppState" { "appid" "870780" "name" "Control Ultimate Edition" "installdir" "Control" }'
        meta = parse_acf_manifest(acf)
        self.assertEqual(meta["appid"], "870780")
        self.assertEqual(meta["installdir"], "Control")

        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            sa = root / "steamapps"
            gdir = sa / "common" / "Control"
            gdir.mkdir(parents=True)
            (gdir / "renderer_rmdwin10_f.dll").write_bytes(b"")
            (gdir / "Control_DX12.exe").write_bytes(b"")
            (sa / "appmanifest_870780.acf").write_text(acf, encoding="utf-8")
            self.assertEqual(detect_engine(gdir), "Northlight (Remedy)")
            found = scan_steam_library(root)
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0].engine, "Northlight (Remedy)")

            re_dir = root / "CustomRE"
            re_dir.mkdir()
            (re_dir / "re_chunk_000.pak").write_bytes(b"")
            (re_dir / "dxgi.dll").write_bytes(b"")
            custom = inspect_custom_folder(re_dir)
            self.assertEqual(custom.engine, "RE Engine")
            self.assertIn("dxgi.dll", custom.extra_wrappers)

    def test_pool_guard_log_parser(self) -> None:
        log_text = (
            "[2026-12-19 10:57:21] Volumetric Light:Enable Temporal Blur (runtime) = 0\n"
            "[2026-12-19 11:00:00] Stats: pool=1536 MB [min=1536, room] | bias=0.00 mips | missing=0 | VRAM=4800/5233 MB\n"
            "[2026-12-19 12:24:43] Stats: pool=1536 MB [min=1536, room] | bias=0.00 mips | missing=0 | VRAM=5834/5233 MB (+601 MB OVER BUDGET)\n"
        )
        with tempfile.TemporaryDirectory() as td:
            lp = pathlib.Path(td) / "ControlTexturePoolGuard.log"
            lp.write_text(log_text, encoding="utf-8")
            res = parse_pool_guard_log(lp)
            self.assertEqual(res.samples, 2)
            self.assertEqual(res.min_pool_mb, 1536)
            self.assertEqual(res.peak_over_budget_mb, 601)
            self.assertEqual(res.volumetric_temporal_blur, 0)
            self.assertIn("+601 MB", res.recommendations[0])

    def test_presentmon_v1_v2_and_crash_signatures(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            # v1 basic hitch
            cp = pathlib.Path(td) / "cap.csv"
            rows = ["Application,MsBetweenPresents"] + ["App.exe,16.67"] * 98 + ["App.exe,40.0", "App.exe,16.67"]
            cp.write_text("\n".join(rows), encoding="utf-8")
            pm = parse_presentmon_csv(cp)
            self.assertEqual(pm.frames, 100)
            self.assertEqual(pm.hitches_over_35ms, 1)
            self.assertGreater(pm.avg_fps, 55.0)

            # v2 GPU-bound capture
            v2_gpu = pathlib.Path(td) / "v2_gpu.csv"
            g_rows = ["MsBetweenPresents,MsBetweenDisplayChange,GPUBusy,CPUBusy"] + ["20.0,20.0,19.2,7.5"] * 60
            v2_gpu.write_text("\n".join(g_rows), encoding="utf-8")
            pm_g = parse_presentmon_csv(v2_gpu)
            self.assertEqual(pm_g.bottleneck, "gpu_bound")
            self.assertAlmostEqual(pm_g.avg_gpu_busy_ms or 0.0, 19.2, places=1)

            # v2 CPU-bound capture
            v2_cpu = pathlib.Path(td) / "v2_cpu.csv"
            c_rows = ["MsBetweenPresents,MsBetweenDisplayChange,MsGPUBusy,MsCPUBusy"] + ["20.0,20.0,8.0,18.5"] * 60
            v2_cpu.write_text("\n".join(c_rows), encoding="utf-8")
            pm_c = parse_presentmon_csv(v2_cpu)
            self.assertEqual(pm_c.bottleneck, "cpu_bound")

            # Expanded crash signatures
            dp = pathlib.Path(td) / "UE3AutoReportDump0000.txt"
            dp.write_text(
                "I/O failure operating on 'Textures_DLC_SkinBatmanEarth2.tfc'\n"
                "Supplied NxActorDesc::checkValid() returned 12. nvlddmkm reset Nahimic 0x887A0005",
                encoding="utf-8",
            )
            cr = parse_crash_log(dp)
            joined = " | ".join(cr.signatures).lower()
            self.assertIn("tfc", joined)
            self.assertIn("physx", joined)
            self.assertIn("0x887a0005", joined)
            self.assertIn("nvlddmkm", joined)
            self.assertIn("nahimic", joined)
            self.assertEqual(analyze_file(dp)["type"], "crash_log")

    def test_privacy_redaction_and_sanitized_prompt(self) -> None:
        fake_sid = "7656119" + "8000000001"
        raw = (
            "Path C:\\Us" + "ers\\SamplePlayer\\Games\\foo.log email player@example.com "
            f"ip 192.168.1.44 local 127.0.0.1 steamid {fake_sid} "
            "guid 12345678-1234-1234-1234-1234567890ab"
        )
        scrubbed = redact_text(raw, extra_tokens=["MY_LAPTOP_HOST"])
        self.assertNotIn("SamplePlayer", scrubbed)
        self.assertNotIn("player@example.com", scrubbed)
        self.assertNotIn("192.168.1.44", scrubbed)
        self.assertIn("127.0.0.1", scrubbed)
        self.assertNotIn(fake_sid, scrubbed)
        self.assertNotIn("12345678-1234-1234-1234-1234567890ab", scrubbed)
        self.assertEqual(anonymize_game_key("Batman: Arkham City GOTY"), "batman_arkham_city_goty")

        hw = _make_hw()
        plan = build_optimization_plan(hw, "Control", goal_text="smooth 60 fps recording")
        prompt = build_sanitized_ai_prompt(plan, hw.anonymized_summary())
        self.assertIn("ANONYMIZED HARDWARE TIER", prompt)
        self.assertIn("6GB Discrete", prompt)

    def test_history_closed_loop_trends(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            hp = pathlib.Path(td) / "session_history.json"
            record_session(
                "Batman: Arkham City GOTY",
                {"type": "presentmon_csv", "result": {"avg_fps": 60.0, "p1_low_fps": 42.0, "hitches_over_35ms": 5, "bottleneck": "gpu_bound"}},
                path=hp,
                gpu_temp_c=88,
                vas_mb=2850,
            )
            record_session(
                "Batman: Arkham City GOTY",
                {"type": "presentmon_csv", "result": {"avg_fps": 60.0, "p1_low_fps": 44.0, "hitches_over_35ms": 4, "bottleneck": "gpu_bound"}},
                path=hp,
                gpu_temp_c=87,
                vas_mb=2900,
            )
            trends = analyze_game_trends("Batman: Arkham City GOTY", path=hp)
            self.assertEqual(trends["sessions"], 2)
            joined = " ".join(trends["alerts"]).lower()
            self.assertIn("thermal trend", joined)
            self.assertIn("32-bit vas trend", joined)
            self.assertIn("recurring frame hitches", joined)
            self.assertIn("gpu bottleneck", joined)
            # Confirm zero raw paths stored in history JSON
            txt = hp.read_text(encoding="utf-8")
            self.assertNotIn("C:\\", txt)

    def test_tuner_multi_game_profiles_and_allowlist(self) -> None:
        bad = {"target_fps": 9999, "priority": "hack_everything", "recording": "yes", "injected_key": "rm -rf"}
        clean = validate_intent(bad)
        self.assertEqual(clean, {"target_fps": 60, "priority": "smooth", "recording": False})
        self.assertNotIn("injected_key", clean)

        kw = parse_goal_keywords("smooth 60 fps cool laptop recording alt+z")
        self.assertEqual(kw, {"target_fps": 60, "priority": "thermals", "recording": True})

        hw8 = _make_hw(vram_mb=6144, ram_mb=8192)
        plan8 = build_optimization_plan(hw8, "Control", goal_text="smooth 60 fps")
        self.assertEqual(plan8["pool_guard_min_mb"], 1024)
        self.assertEqual(plan8["validated_settings"]["m_eVolumetricSpotLightQuality"], 1)
        self.assertEqual(plan8["validated_settings"]["m_eAllowHDR"], 0)

        hw_cool = _make_hw(vram_mb=6144, ram_mb=16384)
        tel = {"type": "control_pool_guard", "result": {"peak_over_budget_mb": 601}}
        plan_tel = build_optimization_plan(hw_cool, "Control", goal_text="cool laptop 60 fps", telemetry_summary=tel)
        self.assertEqual(plan_tel["pool_guard_min_mb"], 1280)

        # Arkham City: PhysX=0 locked, PoolSize<=2048, fixed 144Hz -> 72 FPS
        plan_ac = build_optimization_plan(hw_cool, "Batman: Arkham City GOTY", goal_text="smooth")
        self.assertEqual(plan_ac["mode"], "validated_arkham_city_profile")
        self.assertEqual(plan_ac["validated_settings"]["PhysXLevel"], 0)
        self.assertLessEqual(plan_ac["validated_settings"]["PoolSize"], 2048)
        self.assertEqual(plan_ac["recommended_fps_cap"], 72)

        # Arkham City under VRR adaptive mode -> capped inside VRR window (<=120)
        hw_vrr = _make_hw(vram_mb=6144, ram_mb=16384, vrr_active=True, edid_range=[48, 144])
        plan_ac_vrr = build_optimization_plan(hw_vrr, "Batman: Arkham City GOTY", goal_text="adaptive vrr")
        self.assertEqual(plan_ac_vrr["recommended_fps_cap"], 120)

        # Sleeping Dogs profile + recording ShadowPlay Desktop Capture hint
        plan_sd = build_optimization_plan(hw_cool, "Sleeping Dogs: Definitive Edition", goal_text="smooth recording")
        self.assertEqual(plan_sd["mode"], "validated_sleeping_dogs_profile")
        self.assertEqual(plan_sd["validated_settings"]["AAQuality"], 1)
        self.assertTrue(any("Desktop Capture" in n for n in plan_sd["notes"]))

        # Generic AMD/Intel laptop path gets FSR/XeSS advice & beginner guide
        hw_amd = _make_hw(vram_mb=8192, is_rtx=False, vendor="AMD", gpu_name="RX 6700S")
        plan_gen = build_optimization_plan(hw_amd, "Some Brand New Game", goal_text="balanced", engine_hint="Unreal Engine 4/5")
        self.assertEqual(plan_gen["mode"], "generic_validated_rules")
        self.assertTrue(any("FSR" in n for n in plan_gen["notes"]))
        self.assertIn("keep", plan_gen["beginner_guide"])

    def test_pcgw_revisions_extract_and_ttl_cache(self) -> None:
        sample = (
            "== [[Glossary:Frame_rate_(FPS)|High frame rate]] ==\n"
            "== Issues unresolved ==\n=== Traversal stutter ===\n== Issues fixed ==\n=== Crash on startup ===\n"
            "== Direct3D 12 ==\nSupports DLSS and Ray tracing.\n{{p|game\\renderer.ini}}"
        )
        h = _extract_wiki_hints(sample)
        self.assertIn("DLSS", h["api_notes"])
        self.assertIn("game\\renderer.ini", h["config_hints"])
        self.assertIn("High frame rate", h["issues_headings"])
        self.assertFalse(any("[[" in x for x in h["issues_headings"]))
        self.assertIn("Traversal stutter", h["unresolved_issues"])
        self.assertIn("Crash on startup", h["fixed_issues"])
        self.assertEqual(
            _extract_revision_wikitext({"query": {"pages": {"1": {"revisions": [{"slots": {"main": {"*": "WIKI"}}}]}}}}),
            "WIKI",
        )
        with tempfile.TemporaryDirectory() as td:
            cdir = pathlib.Path(td)
            res = fetch_pcgw_info("NonexistentGame", cache_dir=cdir, offline_only=True)
            self.assertFalse(res["found"])
            self.assertEqual(res["source"], "offline")

            # Warm cache returns cache hit cleanly even offline
            (cdir / "cachedgame.json").write_text(json.dumps({"title": "CachedGame", "found": True, "_cached_at_epoch": 9999999999, "hints": {}}), encoding="utf-8")
            hit = fetch_pcgw_info("CachedGame", cache_dir=cdir, offline_only=True)
            self.assertTrue(hit["found"])
            self.assertEqual(hit["source"], "cache")

    def test_ollama_schema_model_picker_and_fallback(self) -> None:
        self.assertIn("additionalProperties", INTENT_JSON_SCHEMA)
        self.assertEqual(recommend_local_model(4096, 8.0)["recommended_model"], "qwen3:1.7b")
        self.assertEqual(recommend_local_model(6144, 16.0)["recommended_model"], "phi4-mini")
        self.assertEqual(recommend_local_model(8192, 16.0)["recommended_model"], "qwen3:4b")

        obj = extract_json_object('Sure! ```json\n{"target_fps": 60, "priority": "thermals", "recording": true}\n```')
        self.assertEqual(obj, {"target_fps": 60, "priority": "thermals", "recording": True})
        self.assertIsNone(extract_json_object("not json at all"))

        with mock.patch("control_panel.ollama_advisor.is_ollama_available", return_value=(False, [])):
            res = goal_to_validated_intent("smooth 60 fps")
            self.assertFalse(res["ai_used"])
        with (
            mock.patch("control_panel.ollama_advisor.is_ollama_available", return_value=(True, ["phi4-mini:latest"])),
            mock.patch("control_panel.ollama_advisor._generate", return_value='{"target_fps": 999, "priority": "visuals", "recording": true}') as gen_mock,
        ):
            res2 = goal_to_validated_intent("best visuals recording")
            self.assertTrue(res2["ai_used"])
            self.assertTrue(res2["vram_unloaded"])
            self.assertEqual(res2["intent"], {"target_fps": 60, "priority": "visuals", "recording": True})
            self.assertEqual(gen_mock.call_args.kwargs["json_schema"], INTENT_JSON_SCHEMA)

    def test_data_catalogs_and_dual_mode_vendors(self) -> None:
        for fn in (
            "display_sync_rules.json",
            "gpu_driver_matrix.json",
            "graphics_cost_matrix.json",
            "upscalers_and_framegen.json",
            "engine_configs.json",
            "hardware_tiers.json",
            "ai_models_catalog.json",
            "troubleshooting_db.json",
        ):
            self.assertTrue(bool(load_json_catalog(fn)), f"Catalog missing/empty: {fn}")

        hw_amd = _make_hw(vram_mb=8192, is_rtx=False, vendor="AMD", gpu_name="RX 6700S")
        self.assertEqual(resolve_catalog_tier(hw_amd)["id"], "UpperMid_8GB")
        vg_amd = build_vendor_guidance(hw_amd, usage_mode="battery")
        self.assertIn("amd_adrenalin", vg_amd["vendor_guides"])
        self.assertTrue(any("FreeSync" in r["setting"] for r in vg_amd["vendor_guides"]["amd_adrenalin"]["recommended_checklist"]))

        hw_intel = _make_hw(vram_mb=8192, is_rtx=False, vendor="Intel", gpu_name="Intel Arc A730M")
        vg_intel = build_vendor_guidance(hw_intel, usage_mode="gaming")
        self.assertIn("intel_graphics", vg_intel["vendor_guides"])
        self.assertTrue(any("Endurance" in r["setting"] for r in vg_intel["vendor_guides"]["intel_graphics"]["recommended_checklist"]))

        work_prof = build_usage_profile(_make_hw(), mode="work")
        self.assertEqual(work_prof["mode"], "work")
        self.assertIn("80%", work_prof["windows_settings"]["battery_health"])
        rec_prof = build_usage_profile(_make_hw(), mode="recording")
        self.assertIn("60 Hz", rec_prof["windows_settings"]["refresh_rate"])

    def test_nvidia_mcp_parser_and_mutation_guard(self) -> None:
        sse = "event: message\ndata: {\"jsonrpc\":\"2.0\",\"id\":1,\"result\":{\"ok\":true}}\n"
        self.assertEqual(parse_streamable_http_body(sse)["result"]["ok"], True)
        self.assertEqual(parse_streamable_http_body('{"id":2}')["id"], 2)

        client = NvidiaAppMcpClient()
        with self.assertRaises(PermissionError):
            client.call_tool("nvapp_client_set_game_optimization", {"game": "Control", "preset": "Quality"}, allow_mutate=False)
        with self.assertRaises(ValueError):
            client.call_tool("fake_unknown_tool")

        client.session_id = "mock-session"
        with mock.patch.object(
            client,
            "_post",
            return_value=(200, {"jsonrpc": "2.0", "id": 1, "result": {"structuredContent": {"running": False}}}),
        ):
            res = client.call_tool("nvapp_overlay_get_current_game_info")
            self.assertTrue(res["ok"])
            self.assertFalse(res["data"]["running"])

    def test_config_adapter_preview_apply_restore_and_anticheat_lock(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ini = root / "GameUserSettings.ini"
            orig_txt = "[/Script/Engine.GameUserSettings]\nbUseVSync=True\nFrameRateLimit=0.000000\n\n[ScalabilityGroups]\nsg.ShadowQuality=3\n"
            ini.write_text(orig_txt, encoding="utf-8")

            # Anti-cheat locked returns ZERO edits
            self.assertEqual(preview_config_changes([ini], "UE5", "Mid_6GB", anti_cheat_locked=True), [])

            prev = preview_config_changes([ini], "UE5", "Mid_6GB", target_fps=60)
            self.assertEqual(len(prev), 1)
            keys = {c["key"] for c in prev[0]["changes"]}
            self.assertIn("bUseVSync", keys)
            self.assertIn("sg.ShadowQuality", keys)

            broot = root / "backups"
            applied = apply_config_changes(prev, "TestUE5Game", backup_root=broot)
            self.assertEqual(applied["applied_files"], 1)
            self.assertIn("bUseVSync=False", ini.read_text(encoding="utf-8"))
            self.assertEqual(len(list_backups(backup_root=broot)), 1)

            restored = restore_backup(applied["backup_dir"])
            self.assertEqual(restored["restored_files"], 1)
            self.assertEqual(restored["sha256_verified"], 1)
            self.assertEqual(ini.read_text(encoding="utf-8"), orig_txt)

    def test_troubleshooter_and_rag_and_ask_fallback(self) -> None:
        self.assertGreaterEqual(len(load_troubleshooting_db()), 12)
        diag = diagnose_problem("black screen after HDR toggle and 144hz screen tearing")
        cats = {m["category"] for m in diag["matches"]}
        self.assertIn("black_screen", cats)
        self.assertIn("tearing", cats)

        chunks = retrieve_context("why does 144hz stutter at 60 fps tearing", max_chunks=3)
        self.assertGreaterEqual(len(chunks), 1)

        with mock.patch("control_panel.ollama_advisor.is_ollama_available", return_value=(False, [])):
            ans = ask_with_rag("black screen volumetric fog")
            self.assertFalse(ans["ai_used"])
            self.assertGreaterEqual(len(ans["sources"]), 1)

        with (
            mock.patch("control_panel.ollama_advisor.is_ollama_available", return_value=(True, ["phi4-mini:latest"])),
            mock.patch("control_panel.ollama_advisor._generate", return_value="- Toggle Volumetric Lighting OFF/ON."),
        ):
            ans2 = ask_with_rag("black screen volumetric fog", model="phi4-mini")
            self.assertTrue(ans2["ai_used"])
            self.assertTrue(ans2["vram_unloaded"])
            self.assertIn("Volumetric", ans2["answer"])

    def test_permissions_store_and_custom_mcp_url(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            pp = pathlib.Path(td) / "perms.json"
            defaults = load_permissions(pp)
            self.assertFalse(defaults["allow_nvidia_mcp"])
            self.assertFalse(defaults["allow_service_pause"])
            self.assertFalse(defaults["allow_bloatware_actions"])
            self.assertFalse(defaults["allow_config_writes"])

            defaults["allow_nvidia_mcp"] = True
            defaults["nvidia_mcp_url"] = "http://127.0.0.1:19999/mcp"
            save_permissions(defaults, pp)
            reloaded = load_permissions(pp)
            self.assertTrue(reloaded["allow_nvidia_mcp"])
            self.assertEqual(reloaded["nvidia_mcp_url"], "http://127.0.0.1:19999/mcp")

            # Reject unsafe non-loopback/non-https scheme
            reloaded["nvidia_mcp_url"] = "ftp://bad-host/mcp"
            save_permissions(reloaded, pp)
            self.assertEqual(load_permissions(pp)["nvidia_mcp_url"], "http://127.0.0.1:13508/mcp")

    def test_sqlite_fts5_knowledge_store_and_learning(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = pathlib.Path(td) / "knowledge.db"
            count = rebuild_index(db)
            self.assertGreaterEqual(count, 10)
            learn_text_entry("pcgw:DemoGame", "DemoGame Shadow Fix", "Lower volumetric fog to Medium to stop frame pacing stutter.", db_path=db)
            hits = search_fts("DemoGame volumetric fog stutter", max_chunks=3, db_path=db)
            self.assertTrue(any("DemoGame" in h["source"] or "DemoGame" in h["text"] for h in hits))

    def test_session_manager_pause_restore_and_never_touch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            jp = pathlib.Path(td) / "journal.json"
            calls: list[tuple[str, str]] = []

            def fake_runner(action: str, name: str) -> None:
                calls.append((action, name))

            # Refused without permission + confirm
            dry = start_gaming_session(confirm=False, allow_service_pause=False, journal_path=jp, _runner=fake_runner)
            self.assertTrue(dry["dry_run"])
            self.assertEqual(calls, [])

            # Never pauses critical OS service RpcSs even if requested!
            res = start_gaming_session(
                selected_services=["SysMain", "RpcSs", "GamingServices"],
                confirm=True,
                allow_service_pause=True,
                journal_path=jp,
                _runner=fake_runner,
            )
            self.assertEqual(res["paused"], ["SysMain"])
            self.assertTrue(jp.is_file())

            restored = restore_gaming_session(confirm=True, journal_path=jp, _runner=fake_runner)
            self.assertEqual(restored["restored"], ["SysMain"])
            self.assertTrue(restored["journal_cleared"])
            self.assertEqual(calls, [("stop", "SysMain"), ("start", "SysMain")])

    def test_bloatware_protection_and_removal_gate(self) -> None:
        self.assertTrue(is_protected_package("Microsoft.WindowsStore"))
        self.assertTrue(is_protected_package("Microsoft.WebView2"))
        self.assertTrue(is_protected_package("Microsoft.VCLibs.140.00"))
        self.assertTrue(is_protected_package("Microsoft.UI.Xaml.2.8"))

        scan = scan_bloatware(
            installed_packages=[
                "Microsoft.WindowsStore",
                "Microsoft.WebView2",
                "Microsoft.Clipchamp",
                "Microsoft.BingNews",
            ]
        )
        names = {p["package_name"] for p in scan["packages"]}
        self.assertEqual(names, {"Microsoft.Clipchamp", "Microsoft.BingNews"})

        # Hard-blocked protected package even with confirm=True
        blk = remove_bloatware_package("Microsoft.WindowsStore", allow_bloatware_actions=True, confirm=True)
        self.assertFalse(blk["removed"])
        self.assertIn("BLOCKED", blk["reason"])

        # Gated safe package
        dry = remove_bloatware_package("Microsoft.Clipchamp", allow_bloatware_actions=False, confirm=False)
        self.assertTrue(dry["dry_run"])
        removed_log: list[str] = []
        ok = remove_bloatware_package("Microsoft.Clipchamp", allow_bloatware_actions=True, confirm=True, _runner=removed_log.append)
        self.assertTrue(ok["removed"])
        self.assertEqual(removed_log, ["Microsoft.Clipchamp"])

    def test_post_game_health_report(self) -> None:
        hw = _make_hw(on_battery=True)
        with mock.patch("control_panel.health_report.detect_nvidia_smi", return_value={"available": True, "temp_c": 88, "vram_used_mb": 2000, "vram_total_mb": 6144}):
            rep = build_post_game_report(
                hw,
                game_name="Control",
                ram_free_mb=1800,
                user_feedback={"stuttered": True, "hot_or_loud": True},
                history_path=pathlib.Path(tempfile.gettempdir()) / "nonexistent_sgo_hist.json",
            )
            self.assertIn("Hot", rep["thermal_health"]["grade"])
            joined = " ".join(rep["next_actions"]).lower()
            self.assertIn("vram", joined)
            self.assertIn("ram", joined)
            self.assertIn("battery", joined)
            self.assertIn("stutter", joined)

    def test_runtime_doctor_2000_2026_and_official_gate(self) -> None:
        cat = load_runtimes_catalog()
        self.assertGreaterEqual(len(cat.get("runtimes", [])), 12)

        def fake_dll(folder: str, dll: str) -> bool:
            return dll.lower() in {"vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll"}

        rep = scan_installed_runtimes(_dll_checker=fake_dll, _reg_names=["NVIDIA PhysX System Software"])
        inst_ids = {r["id"] for r in rep["installed"]}
        miss_ids = {r["id"] for r in rep["missing"]}
        self.assertIn("vc2015_2022_x64", inst_ids)
        self.assertIn("nvidia_physx", inst_ids)
        self.assertIn("directx_legacy_june2010", miss_ids)

        dry = install_official_runtime("directx_legacy_june2010", allow_runtime_installs=False, confirm=False)
        self.assertTrue(dry["dry_run"])
        self.assertEqual(dry["winget_id"], "Microsoft.DirectX")

        installed_log: list[str] = []
        ok = install_official_runtime("directx_legacy_june2010", allow_runtime_installs=True, confirm=True, _runner=installed_log.append)
        self.assertTrue(ok["installed"])
        self.assertEqual(installed_log, ["Microsoft.DirectX"])

        # Driver-only runtime does not invoke winget
        vk = install_official_runtime("vulkan_runtime", allow_runtime_installs=True, confirm=True, _runner=installed_log.append)
        self.assertFalse(vk["installed"])

    def test_new_profiles_and_two_stage_pipeline_and_ci(self) -> None:
        hw = _make_hw(vram_mb=6144, ram_mb=16384)
        p_ak = build_optimization_plan(hw, "Batman: Arkham Knight", goal_text="smooth 60 fps")
        self.assertEqual(p_ak["mode"], "validated_208650_profile")
        self.assertTrue(any("GameWorks" in n for n in p_ak["notes"]))

        p_w3 = build_optimization_plan(hw, "The Witcher 3: Wild Hunt", goal_text="balanced")
        self.assertEqual(p_w3["mode"], "validated_292030_profile")
        self.assertTrue(any("HairWorks" in n for n in p_w3["notes"]))

        p_ds = build_optimization_plan(hw, "DEATH STRANDING DIRECTOR'S CUT", goal_text="smooth")
        self.assertEqual(p_ds["mode"], "validated_1850570_profile")
        self.assertTrue(any("Streaming" in n for n in p_ds["notes"]))

        with (
            mock.patch("control_panel.pipeline.scan_hardware", return_value=hw),
            mock.patch("control_panel.pipeline.scan_session_candidates", return_value={"pauseable_running_services": [], "estimated_app_ram_mb": 0}),
            mock.patch("control_panel.pipeline.build_post_game_report", return_value={"thermal_health": {}, "memory_health": {}, "storage_health": {}, "power_health": {}}),
        ):
            pipe = run_guided_pipeline("The Witcher 3: Wild Hunt", goal_text="smooth 60 fps")
            self.assertIn("stage_1_graphics_display_and_runtimes", pipe)
            self.assertIn("stage_2_ai_session_and_health", pipe)

        ci_path = pathlib.Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"
        self.assertTrue(ci_path.is_file())
        self.assertIn("windows-latest", ci_path.read_text(encoding="utf-8"))

    def test_security_guard_dpapi_integrity_and_url_allowlist(self) -> None:
        # Strict URL allowlist
        self.assertTrue(is_allowed_url("http://127.0.0.1:11434/api/tags"))
        self.assertTrue(is_allowed_url("http://127.0.0.1:13508/mcp"))
        self.assertTrue(is_allowed_url("https://www.pcgamingwiki.com/w/api.php", allow_pcgw=True))
        self.assertFalse(is_allowed_url("https://www.pcgamingwiki.com/w/api.php", allow_pcgw=False))
        self.assertFalse(is_allowed_url("https://evil.example.com/steal"))
        self.assertFalse(is_allowed_url("ftp://127.0.0.1/bad"))

        # Windows DPAPI round-trip encryption
        secret = b'{"allow_nvidia_mcp": true, "token": "local-only"}'
        cipher = dpapi_protect(secret)
        self.assertNotEqual(cipher, secret)
        self.assertEqual(dpapi_unprotect(cipher), secret)

        # SHA-256 integrity manifest detects clean vs tampered state
        with tempfile.TemporaryDirectory() as td:
            mp = pathlib.Path(td) / "integrity_manifest.json"
            m = build_integrity_manifest(mp)
            self.assertGreaterEqual(len(m), 18)
            ok_res = verify_integrity_manifest(mp)
            self.assertTrue(ok_res["ok"])
            self.assertEqual(ok_res["checked"], len(m))

    def test_pe_deps_and_console_toolkit_and_merged_catalogs(self) -> None:
        self.assertTrue((DATA_DIR / "redistributables_2000_2026.json").is_file())
        self.assertTrue((DATA_DIR / "graphics_eras_2000_2026.json").is_file())
        self.assertTrue((DATA_DIR / "distributors_and_wrappers.json").is_file())
        self.assertTrue((PROFILES_DIR / "witcher3.json").is_file())
        root = pathlib.Path(__file__).resolve().parents[1]
        self.assertTrue((root / "1-Click Gaming Control Panel.bat").is_file())
        self.assertTrue((root / "GamingControlPanel.ps1").is_file())
        self.assertTrue((root / "setup_wizard.py").is_file())
        with tempfile.TemporaryDirectory() as td:
            fake = pathlib.Path(td) / "bad.bin"
            fake.write_bytes(b"not an exe")
            res = parse_pe_info(fake)
            self.assertFalse(res["ok"])


if __name__ == "__main__":
    unittest.main()
