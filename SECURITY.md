# Security & Privacy Policy — Gaming Control Panel (`razzprime23`)

- **Distribution Model:** Source code is maintained privately by the maintainer (`razzprime23`); this public repository ships **only** user documentation, SHA-256 checksums, and the compiled standalone **`GamingControlPanel.exe`** in GitHub Releases.
- **Zero Telemetry / Zero Data Collection:** No accounts, no analytics, no crash uploads, no ad trackers, and no phone-home servers.
- **Strict Network Allowlist:** Only loopback (`127.0.0.1` / `localhost` for optional local `Ollama` or a user-configured local MCP server) and opt-in `https://www.pcgamingwiki.com` (game title only — zero hardware specs, paths, or logs ever sent).
- **Local DPAPI Protection & Integrity:** User settings/permissions are stored strictly locally under `%LOCALAPPDATA%\GamingControlPanel\` (Windows DPAPI user-bound encryption available via `security_guard.py`). Bundled data catalogs and game profiles are verified against an embedded SHA-256 integrity manifest at startup.
- **Safe Defaults:** Read-only by default. Service pausing, bloatware removal, config edits (with atomic SHA-256 `.bak` restore), official `winget` runtime installs, and mutating MCP calls all require explicit per-user opt-in + confirmation. **Loose `.dll` downloads from third-party websites are never performed.**
- **Checksum Verification:** Always compare `Get-FileHash GamingControlPanel.exe -Algorithm SHA256` against `SHA256SUMS.txt` on the official release page.
- **Honest Note:** No binary running locally on an end-user PC can claim mathematical immunity to expert reverse engineering; our private-source + public-binary split protects raw project internals while runtime hardening protects end-user PCs.
