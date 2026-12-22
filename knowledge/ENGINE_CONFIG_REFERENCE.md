# Universal Game Engine Graphics Config Reference (Windows 11)

**Maintainer:** `razzprime23`  
**Rule:** Only plain-text, well-documented graphics keys inside standard config formats (`INI`, `JSON`, `XML`, `CFG`) are ever previewed or edited — always read-only by default, with explicit user confirmation and atomic `.bak` rollback. **Binary/opaque save files and anti-cheat games are NEVER edited.**

| Engine | Typical Folder Signatures | Windows 11 Graphics Config Path(s) | Format | Safe Graphics Focus |
| :--- | :--- | :--- | :--- | :--- |
| **Unreal Engine 5** | `Engine/Binaries`, `*.utoc`, `*.ucas`, `*-Win64-Shipping.exe` | `%LOCALAPPDATA%\<Game>\Saved\Config\Windows\GameUserSettings.ini` (+ `Engine.ini`) | INI | `[ScalabilityGroups]` (`sg.*`), `ResolutionSizeX/Y`, `FullscreenMode`, `bUseVSync=False`, `FrameRateLimit` (match single-limiter rule). |
| **Unreal Engine 4** | `Engine/Binaries`, `*.pak`, `UE4PrereqSetup_x64.exe` | `%LOCALAPPDATA%\<Game>\Saved\Config\WindowsNoEditor\GameUserSettings.ini` | INI | Same `[ScalabilityGroups]` + `bUseVSync=False` + VRAM-safe resolution/shadows/effects. |
| **Unreal Engine 3** | `CookedPCConsole`, `*.upk`, `*.tfc`, `GlobalShaderCache-PC-D3D-*.bin` | `%USERPROFILE%\Documents\...\Config\*Engine.ini` or game `Config\` | INI | `UseVsync=False`, `bSmoothFrameRate=False` (or exact driver cap), `MinSmoothedFrameRate=0`, `MaxAnisotropy=16`. *(Never set `PoolSize > 2048` on 32-bit x86!)* |
| **Unity (IL2CPP / Mono)** | `UnityPlayer.dll`, `*_Data/Managed` or `il2cpp_data` | Registry `HKCU\SOFTWARE\<Company>\<Game>` (`PlayerPrefs`) or `%USERPROFILE%\AppData\LocalLow\<Company>\<Game>\` | Reg / JSON / Custom | Mostly in-game menu + driver profile (`GpuPreference=2`, single cap, 16x AF). Read-only guidance prevents breaking custom serialized prefs. |
| **Godot (3 / 4)** | `*.pck`, `project.godot`, `override.cfg` | `%APPDATA%\Godot\app_userdata\<Game>\*.cfg` or game `override.cfg` | INI/CFG | `display/window/vsync/vsync_mode=0`, `scaling_3d/mode`, `scaling_3d/scale`, SDFGI/SSIL tiering. |
| **Valve Source 2** | `gameinfo.gi`, `engine2.dll`, `*.vpk` | `...\steamapps\userdata\<ID>\<AppID>\local\cfg\cs2_video.txt` / `video.txt` | KeyValues/CFG | Reflex/Anti-Lag 2 + VRR or exact integer cap; keep Vulkan/DX11 cache warm. *(Avoid touching competitive autoexecs silently.)* |
| **Valve Source (Legacy)** | `gameinfo.txt`, `engine.dll`, `*.vpk` | `...\cfg\config.cfg` / `video.txt` | CFG | Clean borderless/sync pacing, `fps_max` or single driver cap. |
| **Capcom RE Engine** | `re_chunk_000.pak` | Game folder `config.ini` (or `re2_config.ini` / `re4_config.ini`) | INI | Keep VRAM bar below dedicated budget (~1.5 GB headroom for shadows/RT), single driver cap. |
| **CDPR REDengine** | `content/content0`, `r6/config`, `*.bundle` / `*.archive` | `%USERPROFILE%\Documents\CD Projekt Red\<Game>\user.settings` | INI/JSON | DX12 vs DX11 by VRAM tier, RT off on `<= 6 GB`, preserve any installed mods. |
| **Rockstar RAGE** | `*.rpf` | `%USERPROFILE%\Documents\Rockstar Games\<Game>\settings.xml` | XML | Safe physics FPS ceiling, VRAM-safe texture/shadow/water tiers, single driver cap. |
| **Bethesda Creation Engine** | `*.esm`, `*.esp`, `*.bsa`, `*.ba2` | `%USERPROFILE%\Documents\My Games\<Game>\*Prefs.ini` | INI | **Physics safety!** Cap at `60 FPS` unless user already runs a high-FPS physics fix mod. |
| **Remedy Northlight** | `*.rmdp`, `renderer.ini`, `rl_rmdwin10_f.dll` | Game folder `renderer.ini` | JSON | `m_eWindowMode=1` (Borderless), match OS HDR (`m_eAllowHDR`), `m_eVSync=0`, CNN DLSS at 1080p, Film Grain/Vignette/DoF/Motion Blur off. |
| **EA Frostbite** | `Data/Win32`, `cas.cat`, `*.toc`, `*.cas` | `%USERPROFILE%\Documents\<Game>\settings\PROFILEOPTIONS_profile` | Custom/Text | Driver-level pacing & in-game slider card (avoid editing binary profile blocks). |
| **CryEngine / Anvil / Decima / id Tech** | `CrySystem.dll`, `*.forge`, `oo2core_*`, `*.resources` | Varies per title (discovered dynamically + PCGamingWiki lookup) | Mixed | Universal Tier 1 driver pacing + plain-English slider card + PCGamingWiki cached paths. |
| **Classic 2000–2012 Engines** (`RenderWare`, `UE1/2`, `GoldSrc`, `id Tech 3/4`, `Aurora/Odyssey`, `Lithtech`, `Gamebryo`, `SAGE`, `Chrome Engine`, `MT Framework`, `X-Ray`, `Fox Engine`, `Snowdrop`, `IW Engine`) | `.img`/`.txd`/`.dff`, `.utx`/`.unr`, `.wad`/`.mdl`, `.pk3`/`.pk4`, `.bif`, `.rez`, `.nif`, `.big`, `.scr`, `.arc`, `.db0`, `.fpk`, `.sdfdata`, `.iwd` | Game folder or `Documents\My Games\` (see `data/engine_configs.json` for all 35 engines!) | Mixed | Lock exact `60 FPS` on physics-tied classics, force `16x AF`, audit `LARGE_ADDRESS_AWARE` (`4 GB` flag) + DirectX June 2010 / VC++ 2005–2012 / PhysX Legacy / DirectPlay. |

---

## Anti-Cheat Safety Lock (Mandatory)

When any of these tokens appear in a game folder, **`config_adapter.py` locks the game to READ-ONLY advice + OS/driver tips only** (zero in-folder file writes ever):
- EasyAntiCheat (`easyanticheat`, `start_protected_game.exe`)
- BattlEye (`battleye`, `beservice`, `beclient_x64.dll`)
- Riot Vanguard (`vgk.sys`, `vgc.exe`)
- Call of Duty Ricochet (`randgrid.sys`)
- Anti-Cheat Expert (`sguard64.exe`, `ace-base`)
- nProtect GameGuard (`gameguard`, `npggnt.des`)
- XIGNCODE3 (`xigncode`, `x3.xem`)
- NetEase NEAC (`neacsafe`, `neacprotect`)
