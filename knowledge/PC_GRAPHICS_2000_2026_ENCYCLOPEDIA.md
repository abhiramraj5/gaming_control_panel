# PC Game Graphics & Compatibility Encyclopedia (`2000–2026`)

**Maintainer:** `razzprime23`  
**Scope:** 26 years of PC gaming graphics APIs, shader models, engines, distributors, runtime DLLs, and Windows 10/11 compatibility — **pure graphics & official runtime health only (never a mod)**.

---

## 1. The 4 Eras of PC Gaming Graphics (`2000–2026`)

### Era 1 — `2000–2005`: Fixed-Function to Early Programmable Shaders
- **APIs:** DirectDraw, 3dfx Glide (late), DirectX 7 (`T&L`), DirectX 8 (`SM 1.1`), DirectX 9.0–9.0c (`SM 2.0 / 3.0`), OpenGL `1.2–2.0`.
- **Engines:** Unreal Engine 1/2 (`System/*.u`, `.utx`, `.unr`), GoldSrc (`valve/`, `.mdl`, `.bsp`), id Tech 3 (`.pk3`), id Tech 4 (`.pk4`), RenderWare (`.img`/`.dir`, `.dff`, `.txd`), Aurora/Odyssey (`.bif`/`.key`, `override/`), Lithtech (`.rez`), SAGE (`.big`).
- **Typical Graphics & Win11 Issues:**
  - DirectDraw / DX8 256-color or neon palette corruption, broken alt-tab, stretched `4:3` HUD, uncapped menu FPS overheating GPUs.
  - Missing `d3dx9_24..43.dll`, `msvcr71.dll`, `DirectPlay` disabled on Win11.
  - **Physical-disc DRM (`SafeDisc` / `SecuROM`):** `secdrv.sys` is permanently blocked by Windows 10/11 (use official DRM-free GOG/Steam digital releases or community SafeDisc shim notes).
  - **32-bit 2 GB ceiling:** Classic executables without `LARGE_ADDRESS_AWARE` (`LAA`) crash when modded or pushed to high resolutions.
- **Safe Pure-Graphics Fixes:**
  - Install official **Microsoft DirectX End-User Runtime (June 2010)** + **VC++ 2005/2008 x86** + enable **DirectPlay** (Windows Optional Features) only if asked.
  - Set `GpuPreference=2` on hybrid laptops, lock **exact `60 FPS`** (many classic engines tie physics/menus to `30` or `60 FPS`!), keep `16x AF` on in driver.
  - *Informative community note (NOT installed by this tool):* **dgVoodoo2** translates Glide/DirectDraw/DX8 → DX11/12 cleanly on single-player classics.

### Era 2 — `2006–2012`: Unified Shaders, HD Consoles & DX11 Tessellation
- **APIs:** DirectX 9.0c (`SM 3.0`), DirectX 10/10.1 (`SM 4.0`, Geometry Shaders), DirectX 11 (`SM 5.0`, **Hardware Tessellation & Compute Shaders**), OpenGL `3.0–4.2`.
- **Engines:** Unreal Engine 3 (`CookedPCConsole`, `.upk`, `.tfc`), Source 1 (`.vpk`, `gameinfo.txt`), CryEngine 2/3 (`CrySystem.dll`), Frostbite 1/2, RAGE (`.rpf`), Gamebryo/Creation (`.bsa`/`.esm`/`.esp`), Chrome Engine (`.scr`), MT Framework (`nativePC/`, `.arc`), Anvil (`.forge`), IW Engine.
- **Typical Graphics & Win11 Issues:**
  - **32-bit `LAA` (~3.2–3.5 GB VAS):** Setting texture `PoolSize` above `2048 MB` or stacking `4x/8x MSAA` causes out-of-memory crashes even on 32 GB RAM PCs.
  - **Hardware PhysX Legacy (`PhysXLoader.dll`, `PhysXCore.dll`, `cudart32_*.dll`):** Missing runtime or unstable legacy CUDA physics on modern drivers (keep PhysX OFF/CPU where unstable).
  - **Games for Windows LIVE (`xlive.dll`):** Defunct 2008–2012 service fails to sign in or save.
  - **Heavy early DX11 Tessellation & MSAA:** Crushes 1% lows on laptops; prefer `FXAA`/`SMAA` + moderate/off tessellation.
  - **Missing runtimes:** `d3dx9_43.dll`, `d3dx10_43.dll`, `d3dx11_43.dll`, `xinput1_3.dll`, `x3daudio1_7.dll`, `openal32.dll`, `VC++ 2005/2008/2010 x86/x64`, `XNA 4.0`.
- **Safe Pure-Graphics Fixes:**
  - Official **DirectX June 2010**, **VC++ 2005–2012 x86 & x64**, **NVIDIA PhysX System Software / Legacy 9.13.0604**, **OpenAL**.
  - Single driver cap (`60 FPS` on 60/120 Hz, `72 FPS` on fixed 144 Hz, or VRR `60–120 FPS`), driver `V-Sync ON` + in-game `V-Sync OFF`, `16x AF`. *(Optional single-player note: `x32 DXVK` can cut heavy native DX11 draw-call stutters.)*

### Era 3 — `2013–2019`: 64-Bit Transition & Low-Level APIs
- **APIs:** DirectX 11 (mature), **DirectX 12** (Win10), AMD Mantle (2013 precursor), **Vulkan `1.0–1.1`**, OpenGL `4.3–4.6`.
- **Engines:** Unreal Engine 4 (`Content/Paks/*.pak`), Frostbite 3 (`cas.cat`, `.toc`/`.cas`), REDengine 3 (`user.settings`, `.bundle`), RE Engine (`re_chunk_000.pak`), Decima, Fox Engine, Snowdrop, Northlight (`renderer.ini`, `.rmdp`), id Tech 6, AnvilNext 2, Apex.
- **Typical Graphics & Win11 Issues:**
  - Early **DX12** ports often run slower or stutter more than mature **DX11** paths on mid-range GPUs (and suffer texture-pool / VRAM overflow issues on 4–6 GB GPUs).
  - Early **TAA**, Film Grain, Chromatic Aberration, and Motion Blur cause smeared foliage/hair.
  - Missing `vcruntime140.dll`, `msvcp140.dll`, `msvcp120.dll`, `d3dcompiler_47.dll`, `vulkan-1.dll`.
  - Stacked overlays (`Steam` + `NVIDIA Alt+Z` + `GameDVR` + `Discord` + `RTSS` + `Nahimic`) crash UI layers (`CoherentGT`, etc.).
- **Safe Pure-Graphics Fixes:**
  - Official **VC++ 2012/2013/2015–2022 x64 (and x86)** + up-to-date GPU driver (includes Vulkan Runtime).
  - Compare DX11 vs DX12 when offered; keep Textures inside VRAM (`~1–1.5 GB` free headroom), turn Film Grain / Motion Blur / DoF / Vignette OFF, `16x AF`, **single** limiter + driver `V-Sync ON`.

### Era 4 — `2020–2026`: DX12 Ultimate, Ray/Path Tracing & Neural Upscaling
- **APIs:** **DirectX 12 Ultimate** (`DXR 1.1`, **Mesh Shaders**, **Sampler Feedback**, **Variable Rate Shading**), **Vulkan `1.2–1.4` RT**, **DirectStorage** (`dstorage.dll`).
- **Engines:** **Unreal Engine 5** (`*.utoc`/`*.ucas` IoStore, **Nanite**, **Lumen**, **Virtual Shadow Maps**), RE Engine (modern), REDengine 4, Decima (modern), id Tech 7/8, Source 2 (`engine2.dll`), Frostbite (modern), Snowdrop (modern).
- **Typical Graphics & Win11 Issues:**
  - **Shader Compilation (PSO) Stutter & Traversal Stutter:** DX12 puts shader compilation on the engine; let initial "optimizing shaders" finish completely and keep GPU driver Shader Cache Size generous (`10 GB`).
  - **VRAM Exhaustion:** Nanite + Lumen + Ultra Textures + RT regularly exceed `8–12 GB` even at 1440p; spills over PCIe into RAM with huge hitches.
  - **Windows 11 Quirks:** Hybrid **Optimus** blocking G-SYNC/VRR, **HDR mismatch** (in-game HDR ON while OS HDR is OFF = black/washed screen), **HAGS** (ON for modern RTX/Radeon DX12 & Frame Gen, watch older drivers), **MPO** flashes on mixed-refresh screens, **GameDVR** double-encoding.
  - **Upscaling & Frame Gen Misuse:** Enabling **Frame Generation** below `50–60` base FPS adds rubbery latency; forcing global DLSS Transformer presets at `1080p` can introduce hair fizzle vs legacy CNN.
  - **Modern Kernel Anti-Cheat:** `EasyAntiCheat`, `BattlEye`, `Vanguard`, `Ricochet`, `ACE`, `GameGuard`, `XIGNCODE3`, `NEAC` — **strictly read-only for game files!**
- **Safe Pure-Graphics Fixes:**
  - Official **VC++ 2015–2022 x64**, modern GPU driver, NVMe/SSD (especially DirectStorage titles).
  - Use **DLSS 4 / FSR 3.1–4 / XeSS 2 / UE5 TSR Quality** (`1080p–1440p`, Balanced on 4 GB/handheld); keep RT OFF on `≤ 6 GB` VRAM; stay inside VRR (`Hz − 3` ceiling) or locked `60 / 72 FPS` on laptops for cool, quiet multi-hour play.

---

## 2. Official Missing-DLL & Runtime Safety Rules

1. **NEVER** download standalone `.dll` files from random DLL-download websites (malware, outdated versions, broken signatures, anti-cheat bans).
2. **ALWAYS** check the game's own `_CommonRedist\`, `Redist\`, or `Installers\` folder first.
3. **ALWAYS** install missing runtimes from **official publishers** (`Microsoft`, `NVIDIA`, `Creative Technology / OpenAL`, GPU vendor drivers for `Vulkan`) via verified **`winget`** package IDs or official HTTPS pages.
4. **Understanding Error `0xC000007B` (`STATUS_INVALID_IMAGE_FORMAT`):** Almost always caused by a **32-bit `.dll` placed next to a 64-bit `.exe`** (or vice versa). `engine/pe_deps.py` detects exact PE bitness mismatches automatically!
5. **Understanding `api-ms-win-crt-*.dll` errors:** Part of the Windows **Universal C Runtime (UCRT)** shipped inside **Visual C++ 2015–2022 Redistributable** (on Win10/11, `api-ms-win-*` are virtual contract DLLs resolved by the kernel — never copy them manually!).
