# Offline AI Models, Cloud Fallback & Privacy Architecture

**Maintainer:** `razzprime23`  
**Core Engineering Verdict:** Pure deterministic rules + live telemetry do **95% of the heavy lifting instantly with `0 MB` VRAM**. An AI model should act strictly as a **pre-launch plain-English advisor / intent translator**, never as a blind `.ini`/registry editor or an always-on background process competing with your game for GPU memory.

---

## 1. Local / Offline Small Language Models (Q4_K_M Quantized, Verified 2026)

| Model | Params | Ollama Tag | Q4 VRAM / RAM | Min System RAM | Rec. GPU VRAM | Best Use |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Gemma 3 1B** | `1B` | `gemma3:1b` | **`~1.4 GB`** | `4 GB` | `4 GB` | Ultra-light offline laptop intent parsing & short explanations |
| **Qwen3 1.7B** | `2.03B` | `qwen3:1.7b` | **`~1.4 GB`** | `8 GB` | `4 GB` | Best tiny strict-JSON / instruction follower for low-VRAM PCs |
| **Phi-4-mini** | `3.8B` | `phi4-mini` | **`~2.6 GB`** | `8 GB` | `6 GB` | Strongest technical reasoning & plain-English tuning summaries |
| **Qwen3 4B** | `4B` | `qwen3:4b` | **`~2.7 GB`** | `8 GB` | `6 GB` | Very strong structured JSON & constraint following |
| **Gemma 3 4B** | `4B` | `gemma3:4b` | **`~3.2 GB`** | `8 GB` | `6 GB` | Rich explanations on 8 GB+ PCs |

> **KV-cache note:** Add **`+1–3 GB`** headroom if using large context windows (`8K–32K+`). Always run this tool with **`num_ctx: 2048`**, **`temperature: 0.0`**, and **`keep_alive: 0`** (immediately unloads model weights from VRAM after answering!).

### Comparison with NVIDIA Project G-Assist (2025–2026)
- **NVIDIA Project G-Assist** runs an on-device SLM inside the NVIDIA App and now requires **RTX 20/30/40/50 + ≥ 6 GB VRAM** (after a ~40% footprint reduction from its original 12 GB floor).
- It still shares GPU VRAM when invoked mid-game and works **only** on NVIDIA RTX cards.
- **Our tool works on ANY GPU (NVIDIA, AMD, Intel, integrated, 4 GB, handheld APUs)** with **`0 MB` VRAM consumed while playing**.

---

## 2. How `engine/ai_advisor.py` Keeps AI 100% Safe

1. **Strict 5-Field Intent Schema:** Ollama may ONLY emit validated enum/int fields:
   - `mode` (`UltraSmooth60` | `AdaptiveVRR` | `CrispQuality` | `BatteryLowSpec`)
   - `target_fps` (`30`, `40`, `48`, `55`, `60`, `72`, `80`, `90`, `120`, `141`, `162`, `237` — snapped by Layer 1 to display/VRR rules!)
   - `recording_60fps` (`bool`)
   - `prioritize_cool_temps` (`bool`)
   - `explanation` (short plain-English string, display only)
   Any extra/unknown keys or raw `.ini`/registry values returned by the LLM are **dropped silently**.
2. **Pre-Launch Unload:** Requests include `"keep_alive": 0` so VRAM returns to 100% free immediately.
3. **Graceful Offline Fallback:** If Ollama isn't installed or running, deterministic keyword parsing handles goals instantly with zero errors.
4. **Sanitized Cloud Prompt Fallback (`--export-prompt`):** For obscure/brand-new games where local rules lack game-specific notes, generates a copy-ready prompt scrubbed by `engine/privacy.py` (removes Windows usernames, full user paths, hostnames, emails, numeric Steam IDs, and hardware serial numbers).
