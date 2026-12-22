# Security & Privacy Policy — Gaming Control Panel (`razzprime23`)

- **Single Open Public Repository (`v1.1.1`):** Everything lives transparently in this repository as plain-text `.bat`, PowerShell 5.1+, and pure Python 3.10+ stdlib scripts (`0` third-party `pip` dependencies, `0` UI/desktop frameworks, `0` compiled `.exe` binaries, `0` SmartScreen/AV heuristic warnings).
- **Zero Telemetry / Zero Data Collection:** No accounts, no analytics, no crash uploads, no ad trackers, and no phone-home servers.
- **Strict Network Allowlist:** Only loopback (`127.0.0.1` / `localhost` for optional local `Ollama` or a user-configured local MCP server) and opt-in `https://www.pcgamingwiki.com` (game title only — zero hardware specs, paths, or logs ever sent).
- **Local DPAPI Protection & Safe Defaults:** User settings/permissions stay strictly local under `.tmp\` using Windows DPAPI user-bound encryption (`security_guard.py`). Read-only by default: service pausing, bloatware removal, config edits (with atomic SHA-256 `.bak` restore), official `winget` runtime installs, and mutating MCP calls all require explicit per-user opt-in + confirmation.
- **No Loose DLL Downloads:** Missing game runtimes (`2000–2026`) map strictly to official vendor installers via `winget` — third-party DLL download sites are never used.
- **Protected OS & App Components:** `RpcSs`, `GamingServices`, `WinDefend`, anti-cheat services, `Microsoft Store`, `WebView2`, `VCLibs`, `UI.Xaml`, and `.NET Native` are hard-blocked from pause or removal.
