# Master Laptop Graphics & Gaming Troubleshooting Bible

Offline, deterministic fix reference grounded in verified Win32/EDID/DXGI behavior, PCGamingWiki patterns, and real DX11/DX12/UE3/UE5 playtests. Indexed automatically by `optimizer/troubleshooter.py` and `optimizer/rag.py`.

## 1. The 3 Black Screen Types
- **Type A (HDR/SDR or MPO Flicker):** Matching in-game HDR to Windows HDR (`HDREnabled`) solves wrong-signal black screens. Switching to Borderless + `SwapEffectUpgradeEnable=1` fixes alt-tab stalls; disabling MPO (`OverlayTestMode=5`) cures hybrid mixed-refresh black flashes.
- **Type B (3D Black, HUD/Outlines Visible):** Floating-point `NaN` inside DX12 volumetric lighting/temporal blur. Pause -> toggle **Volumetric Lighting** OFF/ON to clear the buffer immediately.
- **Type C (Launch Hang / Black Splash):** Hybrid laptop stuck on wrong GPU adapter, intro video codec stall, or overlay hook hang. Force per-app `GpuPreference=2` (dGPU), isolate overlays, check Controlled Folder Access.

## 2. Screen Tearing vs Stuttering vs Pulldown Judder
- **Screen Tearing:** Both in-game & driver V-Sync OFF without VRR, or FPS above `Vmax`. **Fix:** In-game V-Sync OFF + Driver V-Sync ON + ONE frame cap (`max_hz - 3` under VRR).
- **Pulldown Judder:** `144 ÷ 60 = 2.4` and `165 ÷ 60 = 2.75` non-integers alternate 2- and 3-refresh holds without VRR. **Fix:** `60 Hz` (`1:1`), `120 Hz` (`2:1`), `72 FPS` on fixed `144 Hz` (`2:1`), or verified active VRR.
- **VRAM Spill Stutter:** Textures/RT/browser/LLM exceed GPU VRAM -> PCIe paging + blurry clay textures. **Fix:** Keep `~1.0–1.5 GB` VRAM free; unload local AI (`keep_alive: 0`) before play.
- **CPU / E-Core / HDD Stutter:** Pin P-cores dynamically on hybrid CPUs via original Steam Launch Options; install heavy games on SSD; allow DX12/UE5 shader warm-up to finish.

## 3. Crashes & GPU Driver Resets
- **`0xC0000005` / `CoherentGTCore.dll`:** Stacked overlays or OEM audio hooks (`Nahimic`, `A-Volute`, `Sonic Studio`). Keep strictly **one** overlay.
- **UE3 `PhysXCore!NxScene::createActor` / `PoolSize=4096`:** Mandatory `PhysXLevel=0` in DX11 and `PoolSize <= 2048 MB` (32-bit `~3.5 GB` VAS limit).
- **`0x887A0005` / `0x887A0006` / `nvlddmkm` / `amdkmdag` / `igdkmd64`:** Remove GPU OCs, check AC/thermals, lower RT/VRAM, optionally raise `TdrDelay=10` (with reboot).
- **`.tfc` / DLC / `VCRUNTIME140`:** Verify Steam files, inspect DLC mounting folder, repair VC++ 2015–2022 (`x86` + `x64`).

## 4. Dual-Usage Laptop Health (Gaming vs Daily/Work vs Battery)
- **Gaming (AC):** Best Performance, dGPU High Performance, GameDVR/Desktop Capture OFF, cool synced cap (`60/72/90/Hz-3`), rear airflow lift.
- **Daily / Work / Study:** Balanced power, iGPU for browsers/PDFs/office, `60 Hz` on battery (or smooth refresh on AC), Night Light/SDR comfort, **80% battery charge limit** (OEM software) for long-term battery health, fans quiet.
- **Recording (`60 FPS`):** Match panel to `60 Hz` (`1:1`) or `120 Hz` (`2:1`), turn ShadowPlay Desktop Capture OFF in Borderless mode, GameDVR OFF.

## 5. Vendor Driver Quick Fixes
- **NVIDIA (App MCP / DRS / Control Panel):** Driver V-Sync ON + in-game OFF + single Max Frame Rate cap, `Low Latency = ON`, `16x AF`, `Prefer Max Perf` (AC only; `Normal` for battery/work!), `Shader Cache 10 GB` (SSD), keep global DLSS Override at *Use 3D Application Setting* on `1080p` to prevent ringing.
- **AMD Adrenalin:** `FreeSync ON`, `Anti-Lag ON` (don't pair with Chill on same profile), `Enhanced Sync OFF`, `Radeon Boost OFF`, `AFMF 2` only when base FPS `>= 50-60` on `>60 Hz`, avoid global `HYPR-RX` RSR blur.
- **Intel Graphics Software / Arc:** `Adaptive Sync ON`, `Low Latency ON`, `Endurance Gaming OFF` on AC / `ON` on battery, `Smooth Sync ON` only on fixed-Hz tearing, **`ReBAR ON` in BIOS** (critical for Arc dGPU), `XeSS Quality`.
