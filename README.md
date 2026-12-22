# Gaming Control Panel (`v1.0.0`) — Standalone Windows Desktop App

**Idea & Vision:** `razzprime23` • **Built with:** Antigravity • **License:** MIT  
**Zero Telemetry • Zero Accounts • Zero Python Required • Zero Personal Data Collected**

One minimal, calm Windows desktop app uniting **Universal Game Graphic Optimizer** (`35` engines, PE32/PE32+ DLL import scanner, `22` official 2000–2026 runtimes) **+** **Smart Game Optimizer** (EDID VRR/Hz sync, Gaming/Work/Battery/Recording modes, optional local NVIDIA App MCP / AMD Adrenalin / Intel Graphics checklists, SQLite FTS5 RAG + optional offline `Ollama` AI Doctor, reversible background service pause/restore, protected bloatware audit, and post-game laptop health review).

---

## Download & Run (No Setup Needed)

1. Download **`GamingControlPanel.exe`** from the **[Latest GitHub Release (`v1.0.0`)](https://github.com/abhiramraj5/gaming_control_panel/releases/latest)**.
2. *(Recommended)* Verify its SHA-256 checksum against [`SHA256SUMS.txt`](SHA256SUMS.txt):
   ```powershell
   Get-FileHash .\GamingControlPanel.exe -Algorithm SHA256
   ```
3. Double-click **`GamingControlPanel.exe`** (or run `.\GamingControlPanel.exe --cli --version` from PowerShell for CLI scripting).

> **Windows SmartScreen / Antivirus Note:** Because this independent release is not commercially code-signed, Windows SmartScreen or heuristic scanners may briefly warn on first launch of a new PyInstaller executable. Always verify the SHA-256 checksum matches `SHA256SUMS.txt` on the official GitHub Release before allowing it.

---

## 6 Minimal Tabs
1. **Dashboard:** Hardware tier, live GPU temp/VRAM, EDID `0xFD` VRR & exact Hz sync math, `Gaming` / `Work` / `Battery` / `Recording` modes, SHA-256 integrity check.
2. **Games & Graphics:** Steam scan or pick any game folder -> **2-Stage Pipeline** (`Graphics & Runtimes first -> AI, Session & Health second`), vendor checklists (`NVIDIA` / `AMD Adrenalin` / `Intel`).
3. **Runtimes & DLLs (2000–2026):** Check missing official `VC++ 2005–2022`, `DirectX June 2010`, `XNA 4.0`, `OpenAL`, `PhysX`, `Vulkan`, `DX12`, and inspect **PE32/PE32+ EXE import tables** (`0xC000007B` 32/64-bit mismatch!).
4. **Services & Bloat:** Read-only RAM scan, journal-backed reversible Tier-1 service pause/restore (Admin), and safe consumer AppX audit (hard-blocks `Store`/`WebView2`/`VCLibs`).
5. **AI Doctor & Health:** Symptom troubleshooter, SQLite FTS5 RAG + optional local **`Ollama`** (`keep_alive: 0` unloads VRAM before play!), Post-Game Health Review, and **Zero-PII Prompt Export**.
6. **Permissions:** Every optional/mutating feature defaults to **OFF**; customize your own local MCP endpoint URL; saved locally inside your Windows account (**DPAPI encrypted**).

> See [`SECURITY.md`](SECURITY.md) for privacy/integrity details and [`what really cause of this and what are fixed.txt`](what%20really%20cause%20of%20this%20and%20what%20are%20fixed.txt) for engine root causes.
