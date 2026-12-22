# Gaming Control Panel (`v1.1.1`) — 1-Click `.bat` Console Toolkit

**Idea & Vision:** `razzprime23` • **Built with:** Antigravity • **License:** MIT  
**One `.bat` Launcher • Open Plain-Text Scripts • Zero UI Bloat • Zero `.exe` • Zero Telemetry**

One clean, colorful, **mod-style `.bat` + PowerShell console toolkit** uniting **Universal Game Graphic Optimizer v2.0.0** (`35` engines, real PE32/PE32+ import-table DLL scanner, `22` official 2000–2026 runtimes) **+** **Smart Game Optimizer v1.2.0** (EDID `0xFD` VRR sync math, Dual-Mode `Gaming`/`Daily Work`/`Battery`/`Recording`, optional local NVIDIA App MCP / AMD Adrenalin / Intel Graphics checklists, SQLite FTS5 RAG + optional offline `Ollama` `keep_alive: 0`, reversible background service pause/restore, protected bloatware audit, and post-game laptop health review).

---

## Quick Start (Just Double-Click One `.bat` File)

1. Download **`Gaming_Control_Panel_v1.1.1.zip`** from **[Releases](https://github.com/abhiramraj5/gaming_control_panel/releases/latest)** and extract it (or `git clone https://github.com/abhiramraj5/gaming_control_panel.git`).
2. Double-click **`1-Click Gaming Control Panel.bat`**.
   - Clean, color-coded **`[OK]` / `[INFO]` / `[WARN]` / `[FIX]` / `[TIP]`** replies — easy to maintain, auditable, zero SmartScreen/AV warnings.
   - Pick `[15]` once to run `setup_wizard.py` (optional local Ollama + best VRAM-safe model for your laptop), or `[P]` anytime for a direct PowerShell / CMD shell inside the toolkit folder.

## Menu Overview (`[0-15]` & `[P]`)
- `[1]` Full Laptop, Refresh-Sync & Windows Health Check
- `[2]` Scan Installed Steam Games & Engine Check
- `[3]` **Guided 2-Stage Optimizer** (`Graphics & Runtimes first -> AI, Session & Health second`)
- `[4]` Dual-Mode Guide (`Gaming` / `Daily Work` / `Battery` / `Recording`)
- `[5]` 26-Year Runtime & Missing-DLL Doctor (`2000–2026`, official `winget` only — never loose DLL sites)
- `[6]` Gaming Session RAM/VRAM Booster (journal-backed reversible Tier-1 service pause & restore)
- `[7]` Bloatware Scanner & Safe User-Permissioned Removal (hard-blocks `Store`/`WebView2`/`VCLibs`)
- `[8]` Troubleshooter (Crashes, Type A/B/C Black Screens, Tearing, Stutter, Pulldown Sync)
- `[9]` Ask Offline AI Doctor (SQLite FTS5 RAG + optional local `Ollama`, `keep_alive: 0`)
- `[10]` Post-Gaming Laptop Health Review (Thermals, RAM/VRAM, SSD space, Battery)
- `[11]` GPU Vendor Panel & Opt-In NVIDIA App MCP Status
- `[12]` Rebuild Local FTS5 KB / Learn Game Notes From PCGamingWiki (title-only)
- `[13]` Export Zero-PII AI Prompt
- `[14]` Configure My Permissions & Custom MCP URL (Windows **DPAPI** encrypted vault)
- `[15]` Run 1-Click Setup Wizard
- `[P]` Direct PowerShell / CMD Shell

## CLI One-Liners & Tests
```powershell
.\GamingControlPanel.ps1 -Mode Audit -NoPause
python main.py --cli --version
python main.py --cli --pipeline --game "Control" --goal "smooth 60 fps"
python -m unittest discover -s tests -v
```

> Verified automatically on every push via **GitHub Actions Windows CI** (Python `3.11` / `3.12` / `3.13`, PowerShell AST check, and zero binary artifacts check).
