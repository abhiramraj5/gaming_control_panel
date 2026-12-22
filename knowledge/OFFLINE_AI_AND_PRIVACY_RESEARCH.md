# Offline SLM, Structured Output, PCGamingWiki API & Privacy Research

Verified engineering reference (late 2026) governing Layer 2 (`pcgw_client.py`), Layer 3 (`ollama_advisor.py`), and `privacy.py`.

---

## 1. Small Local Models (SLMs) for Laptop GPUs (`Ollama` / `llama.cpp`)

**Core Rule:** Never run a local LLM *while* a 3D game is active. Always pass `keep_alive: 0` and constrain `num_ctx` (e.g., `2048`) so weights + KV cache stay tiny and **100% of VRAM returns to the game before launch**.

| Model Family | Typical Size (Q4) | Est. Peak VRAM (`num_ctx=2048`) | Strengths | Best Laptop Fit |
| :--- | :--- | :--- | :--- | :--- |
| **`qwen3:1.7b`** | `~1.1–1.4 GB` | `~1.6–2.0 GB` | Tiny, crisp JSON compliance, multilingual | `<= 4.5 GB` VRAM laptops & iGPUs |
| **`gemma3:1b`** | `~0.8–1.0 GB` | `~1.2–1.6 GB` | Ultra-fast plain-English summaries | Low-RAM / `4 GB` laptops |
| **`qwen2.5:3b`** | `~1.9–2.2 GB` | `~2.4–2.9 GB` | Reliable lightweight structured JSON | `4–6 GB` VRAM laptops |
| **`phi4-mini` (3.8B)** | `~2.5 GB` | `~3.0–3.6 GB` | Strong logical reasoning, crash explanation & tool JSON | **`6 GB+` VRAM laptops (Default)** |
| **`qwen3:4b`** | `~2.5–2.8 GB` | `~3.1–3.8 GB` | Top-tier structured schema adherence | **`6–8 GB+` VRAM laptops** |
| **`gemma3:4b`** | `~3.3 GB` | `~3.8–4.5 GB` | Fast conversational summaries | **`8 GB+` VRAM laptops** |

> **Industry Comparison:** Even **NVIDIA Project G-Assist** (bundled in NVIDIA App) requires RTX 20–50 GPUs with `>= 6 GB` VRAM and shares GPU memory when invoked. By keeping AI **strictly optional, pre-launch, and `keep_alive: 0`**, `SMART_GAME_OPTIMIZER` works on **every laptop** — including 4 GB GPUs, AMD, Intel, and iGPU notebooks — with `0 MB` bundled weights.

---

## 2. Constrained Structured Decoding (Stop LLM Hallucinations Mechanically)

Instead of trusting `"Output JSON only"` prompts (which break due to markdown fences or conversational preambles), `ollama_advisor.py` sends:

```json
{
  "model": "phi4-mini",
  "prompt": "...",
  "stream": false,
  "keep_alive": 0,
  "format": {
    "type": "object",
    "properties": {
      "target_fps": { "type": "integer" },
      "priority": { "type": "string", "enum": ["smooth", "adaptive", "balanced", "visuals", "thermals"] },
      "recording": { "type": "boolean" }
    },
    "required": ["target_fps", "priority", "recording"]
  },
  "options": { "temperature": 0.1, "num_ctx": 2048 }
}
```

- Ollama's grammar mask forces syntactically valid JSON matching the exact schema.
- **Defense in Depth:** Layer 1 (`tuner.validate_intent()`) *still* clamps every field and drops any unexpected key — even if a user switches to an older model server that ignores `format`.

---

## 3. PCGamingWiki MediaWiki API — Field-Verified Reality

1. **`action=cargoquery`:** Frequently returns `permissiondenied` for unauthenticated public clients on PCGamingWiki's production endpoint. Do **not** rely on it as the primary path.
2. **Reliable Unauthenticated Path:**
   - Step 1: `action=opensearch&search=<title>&limit=3&format=json`
   - Step 2: `action=query&titles=<matched>&prop=revisions&rvprop=content&rvslots=main&format=json` (fallback: `action=parse&page=<matched>&prop=wikitext&format=json`).
3. **Good-Citizen Rules:**
   - Descriptive custom `User-Agent` (never generic `python-urllib` / `curl`).
   - **24-hour local JSON cache TTL** under `.tmp/pcgw_cache/` to minimize server traffic and support offline use (`--offline`).
   - Sequential requests only (polite delay for multi-game lookups).
   - **Privacy boundary:** Send **only the public game title** — never send GPU model, RAM, paths, usernames, or logs.

---

## 4. Zero-PII Redaction Rules (`optimizer/privacy.py`)

Before any diagnostic summary is shown as a shareable prompt (`--export-prompt`) or sent to local Ollama:
- Replace Windows user-profile paths (`C:\Users\<name>\...`) -> `C:\Users\<USER>\...`
- Replace POSIX home paths (`/home/<name>/...`, `/Users/<name>/...`) -> `/home/<USER>/...`
- Replace email addresses -> `<EMAIL>`
- Replace IPv4 addresses -> `<IP>`
- Replace SteamID64 (`7656119\d{10}`) -> `<STEAMID64>`
- Replace non-AppID Steam protocol URLs (except generic `steam://rungameid/<id>`) -> `<STEAM_URL>`
- Replace UUID/GUID tokens -> `<GUID>`
- Replace runtime OS username and hostname (read dynamically via `os.environ` / `socket.gethostname()`, never hardcoded in source).
- Store local `session_history.json` strictly under `.tmp/` (gitignored) with slugged game keys and numeric metrics only.
