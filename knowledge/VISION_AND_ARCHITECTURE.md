# Smart Game Optimizer — Vision & Architecture (`v1.2.0`)

**Idea:** `razzprime23` | **Built with:** Antigravity | **License:** MIT | **Dependencies:** Python 3.10+ stdlib only (`0` pip packages, `0 MB` bundled AI weights)

## 1. Product Thesis: What This Tool Is (And Is Not)

`SMART_GAME_OPTIMIZER` is an **independent, GitHub-ready, all-in-one, privacy-first, read-only-by-default universal game optimizer and AI doctor for all Windows laptops** (NVIDIA, AMD Adrenalin, Intel Arc, and integrated/handheld APUs) covering **both Gaming and Daily / Work / Battery usage**.

| Approach | Scope | Why `SMART_GAME_OPTIMIZER` Differs |
| :--- | :--- | :--- |
| **Single-game fix packs** | Deep engine-specific DLLs/configs for one game (e.g., Northlight, UE3) | Cannot generalize to an entire Steam/GOG/Epic library without per-game builds. |
| **Graphics-only slider tools** | Graphic presets / upscaler tweaks only | Miss display pulldown/VRR math, hybrid MUX/Optimus, battery/thermal throttling, SSD vs HDD seek stalls, recording cadence hitches, overlay/audio crashes, and crash-log forensics. |
| **Pure-LLM config editors** | Ask an LLM to write `.ini` / Registry / driver flags directly | Probabilistic hallucinations break games (e.g., HDR forced on SDR = black screen; 32-bit `PoolSize=4096` = VAS overflow). |
| **Always-resident local AI** | Leave a 3B–4B LLM loaded in VRAM during gameplay | Steals ~2.5–3.5 GB VRAM on 4–6 GB laptop GPUs, causing the exact VRAM spill and micro-stutter we want to eliminate. |
| **`SMART_GAME_OPTIMIZER`** | **All-in-one universal laptop optimizer** | Combines **graphics + refresh/VRR sync + thermal/battery/SSD health + OS/overlay/audio hygiene + crash forensics + PCGamingWiki live hints + closed-loop telemetry learning + optional pre-launch AI**, all under a **Zero-Privacy-Collection Contract**. |

---

## 2. Zero-Privacy-Collection Contract

This tool is built to be shared publicly with any player on any laptop:

- **Zero accounts, zero telemetry, zero analytics, zero phone-home servers.**
- **Read-only by default:** Scans and outputs validated JSON plans + beginner-friendly explanations without silently modifying game files, drivers, Registry keys, or Steam configs.
- **No private data stored or transmitted:**
  - `optimizer/privacy.py` scrubs user-profile paths, emails, IP addresses, SteamID64 values, non-AppID Steam protocol URLs, GUIDs/serial-like strings, and runtime username/hostname tokens before any prompt leaves the terminal or enters local AI context.
  - PCGamingWiki lookups (`--pcgw`) send **only the game title** (never hardware specs, file paths, or logs) and can be disabled completely with `--offline`.
  - Optional local session history (`.tmp/session_history.json`, opt-in via `--record-history`) stores **anonymized game slugs and numeric metrics only** (VRAM, FPS, 1% lows, temps, VAS).
- **Single original launch path:** Never creates a second `.exe` or duplicate Desktop wrapper shortcut. Launch flags (such as P-core `/affinity` on hybrid CPUs) are printed clearly for the player's single original Steam shortcut.

---

## 3. Upgraded 3-Layer + Privacy Firewall Architecture

```text
User Goal / Interactive Menu / CLI Flags
   │
   ▼
[Privacy Firewall — optimizer/privacy.py]
   • Redacts paths, emails, IPs, SteamIDs, hostnames, usernames, GUIDs
   • Builds 100% sanitized prompt cards (--export-prompt) for any AI chat
   │
   ▼
[Layer 3 — Optional Pre-Launch AI (optimizer/ollama_advisor.py)]
   • Localhost only (127.0.0.1:11434), 0 MB bundled weights
   • Hardware-aware SLM picker (1B-1.7B on <=4.5 GB VRAM; 3B-4B on 6 GB+)
   • Constrained JSON Schema decoding (format=<schema>) + num_ctx=2048
   • Immediate VRAM unload (keep_alive: 0) before the game launches
   │  (produces ONLY strictly allowlisted intent JSON)
   ▼
[Layer 2 — Live Knowledge & Closed-Loop Telemetry]
   • pcgw_client.py: MediaWiki action=query&prop=revisions + 24h TTL cache
   • telemetry.py: PoolGuard logs, PresentMon v1 & v2 (GPU/CPU busy bottleneck), crash dumps
   • history.py: Local anonymized multi-session trend learning (session_history.json)
   │
   ▼
[Layer 1 — Deterministic Core (0 MB AI, 0 hallucinations)]
   • hardware.py: GPU/VRAM/RAM/Battery%/PowerSaver, EDID 0xFD VRR,
                  Windows VRROptimizeEnable/SwapEffectUpgradeEnable,
                  non-admin SSD/HDD seek-penalty check, dynamic P-core mask,
                  ShadowPlay DwmDvrEnabledV1 check, laptop tiering
   • steam_scanner.py: VDF/ACF + custom non-Steam folders + 12 engine markers
   • tuner.py + profiles/*.json: Control, Arkham City, Sleeping Dogs, engines.json
```

---

## 4. Roadmap
- **`v0.1.0` (Complete):** Pure-stdlib scaffold, Win32 HW scan, Steam scan, Control profile, basic PresentMon v1/PoolGuard/UE3 parsing, PCGamingWiki parse cache, optional `phi4-mini`.
- **`v0.2.0` (Complete):** Universal laptop detection (EDID `0xFD`, non-admin SSD/HDD, `DirectXUserGlobalSettings`, zero-subprocess P-core mask, recording cadence), `privacy.py`, `PresentMon v2`, `history.py`, `pcgw_client.py` `query&prop=revisions`, multi-game profiles (`Control`, `Arkham City`, `Sleeping Dogs`, `engines.json`), constrained JSON Schema decoding.
- **`v1.0.0` (Complete):** Integrates all 8 curated data catalogs (`display_sync_rules`, `gpu_driver_matrix`, `graphics_cost_matrix`, `upscalers_and_framegen`, `engine_configs`, `hardware_tiers`, `ai_models_catalog`, `troubleshooting_db`), **NVIDIA App Streamable HTTP MCP client** (`127.0.0.1:13508/mcp`, 6 read-only + 6 gated mutating tools), **AMD Adrenalin & Intel Graphics Software** adapters, **Gaming / Daily-Work / Battery / Recording** dual-mode profiles, **atomic SHA-256 config backup/apply/restore** (`config_adapter.py` with anti-cheat lock), **RAG-grounded local Ollama AI Doctor** (`rag.py` + `troubleshooter.py`), and **1-Click GitHub-independent `setup_wizard.py`**.
- **`v1.1.0` (Complete):** Adds `permissions.py`, `knowledge_store.py` (SQLite FTS5), `session_manager.py`, `bloatware.py`, `health_report.py`, and public `razzprime23` GitHub release.
- **`v1.2.0` (Current):** Adds **26-Year Runtime & Missing-DLL Doctor** (`runtime_doctor.py` + `data/runtimes_2000_2026.json`, verified official `winget` redistributables ONLY — never loose DLL sites!), **Guided 2-Stage Pipeline** (`pipeline.py`: Graphics/Display/Runtimes first -> AI/Session/Health second), **3 new game profiles** (`arkham_knight.json`, `witcher3.json`, `death_stranding.json`), and **GitHub Actions Windows CI** (`.github/workflows/ci.yml`, Python `3.11`–`3.13` + privacy leak gate).
