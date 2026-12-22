# Universal Windows Laptop Gaming Optimization Knowledge Base

Curated, vendor-neutral engineering principles verified across real DX11, DX12, and UE3/Northlight/UFG playtests and Win32/EDID specifications.

---

## 1. Display Refresh-Sync & Pulldown Math

Smoothness depends on **even frame pacing**, not peak FPS numbers:

| Panel Refresh | Target FPS | Ratio | Result (Without VRR) |
| :--- | :--- | :--- | :--- |
| `60 Hz` | `60 FPS` | `1:1` | Ideal (`16.67 ms` exact cadence, cool & quiet) |
| `120 Hz` | `60 FPS` | `2:1` | Ideal (each frame holds 2 refreshes) |
| `144 Hz` | `60 FPS` | `2.4:1` | **3:2 pulldown judder** (alternates 2 & 3 refreshes) |
| `144 Hz` | `72 FPS` | `2:1` | Ideal exact half-refresh lock |
| `165 Hz` | `60 FPS` | `2.75:1` | Uneven cadence without VRR |
| `165 Hz` | `55 FPS` | `3:1` | Exact 3:1 (or use VRR if supported) |
| `240 Hz` | `60 / 80 / 120 FPS` | `4:1 / 3:1 / 2:1` | Ideal exact integer divisors |

### Golden Pacing Rule
1. **In-game V-Sync:** `OFF` (avoids double-buffering stalls/input lag).
2. **GPU driver V-Sync:** `ON` (tear-free presentation guard).
3. **Frame-rate limiter:** **Strictly ONE** limiter (GPU driver cap OR RTSS — never stack both with in-game caps).
4. **With VRR / FreeSync / G-SYNC Compatible Active:**
   - Check panel EDID Descriptor Tag `0xFD` (Display Range Limits):
     - Bytes `0..2`: `0x00 0x00 0x00`, Byte `3`: `0xFD`
     - Byte `4`: EDID 1.4 offset flags (bit 0–1 add `+255` to max/min V-rate when set)
     - Byte `5`: Min vertical Hz (`Vmin`), Byte `6`: Max vertical Hz (`Vmax`)
   - Note: HDMI FreeSync / HDMI 2.1 VRR ranges may instead live in **CTA-861 Extension Block Vendor Specific Data Blocks (VSDB)** (e.g., FreeSync OUI `0x00001A` or HDMI Forum VSDB).
   - Check Windows 11 `HKCU\Software\Microsoft\DirectX\UserGpuPreferences` -> `DirectXUserGlobalSettings` (`REG_SZ`, semicolon-delimited): `VRROptimizeEnable=1`, `SwapEffectUpgradeEnable=1`, `AutoHDREnable=0/1`.
   - Cap at `max_hz - 3` (e.g., `141` on `144 Hz`, `162` on `165 Hz`) to stay inside the VRR window without hitting V-Sync ceiling lag — or choose `60 / 72 / 90 FPS` on laptops for lower fan noise and cooler silicon.

---

## 2. Recording & Streaming Cadence Rule

- Recording software targeting `60 FPS` on a **`144 Hz` fixed display** causes capture cadence mismatch (`144 / 60 = 2.4`), producing micro-hitches inside both preview and recordings even when the game feels mostly smooth.
- **Fix:** Switch Windows display refresh to **`60 Hz`** (exact `1:1`) or **`120 Hz`** (exact `2:1`) before recording at `60 FPS`.
- Disable **Desktop Capture** (e.g., ShadowPlay `DwmDvrEnabledV1`) when playing Borderless Windowed games, and disable **Windows GameDVR / Xbox Game Bar background capture** to prevent double encoder contention and overlay hook crashes.

---

## 3. Universal Public Laptop Hardware Tiers

| Tier | Typical GPU / Memory | Target Baseline (1080p) | Upscaling Guidance |
| :--- | :--- | :--- | :--- |
| **`iGPU`** | Intel UHD / Iris Xe, AMD Vega iGPU, shared RAM | `720p–900p`, Low–Med, `30–60 FPS` | FSR / XeSS Performance–Balanced |
| **`Handheld / APU`** | AMD 780M/880M/Z1, Intel Arc iGPU, `>= 16 GB` shared | `720p–900p`, Low–Med, `40–60 FPS` | FSR / XeSS Quality–Balanced |
| **`4 GB Discrete`** | GTX 1650, RTX 2050/3050 4 GB, RX 6500M | `1080p` upscaled, Med Textures, Shadows/Volumetrics Low–Med, RT OFF | DLSS (RTX) / FSR / XeSS Balanced–Quality |
| **`6 GB Discrete`** | RTX 3050/3060/4050 6 GB, RX 6600M | `1080p` Quality upscaled (`~1600x900` render), High Textures if budget allows, SSR Low/OFF, RT OFF | DLSS CNN (legacy) sharper/lighter at `<=1080p`; FSR/XeSS Quality |
| **`8–10 GB Discrete`** | RTX 3070/4060/4070, RX 6700S/7600S, Arc A730M | `1080p–1440p`, High, SSR Med, selective RT only with upscaling | DLSS Transformer (1440p+) / Quality; FSR/XeSS Quality |
| **`12 GB+ Discrete`** | RTX 3080/4080/4090/5080+, RX 7900M | `1440p–4K`, High–Ultra, `90–120+` VRR or cool locked `60` | Native / DLAA / Quality |

**RAM Safety Threshold:** Systems with `<= 9 GB` total system RAM have tighter OS + shared DXGI backing budgets; reduce texture-streaming pool floors (e.g., `1024 MB` instead of `1536 MB`) and close browser tabs before launching heavy DX12 games.

---

## 4. Hybrid Laptop Architecture, CPU Topology & Power Health

1. **MUX Switch vs Optimus / Hybrid Scanout:**
   - When the internal screen connects through the iGPU, frames rendered by the dGPU copy through the iGPU buffer, adding latency and occasionally blocking direct G-SYNC/FreeSync handshakes.
   - Force **High Performance (dGPU)** per-app in Windows Graphics Settings (`GpuPreference=2`), or enable dGPU-only MUX mode on AC when playing heavy titles.
2. **Hybrid CPU Topology (Intel P+E / LP-E, AMD Dual-CCD / X3D):**
   - Detect core efficiency classes via Win32 `GetLogicalProcessorInformationEx(RelationProcessorCore=0)` — zero subprocess needed.
   - Legacy engines (e.g., older DX9/DX11/UE3/Northlight ports) can schedule worker threads onto slow E-cores, causing micro-stutter or sector-load crashes. Dynamically computing the P-core bitmask applies cleanly via Steam Launch Options (`cmd /c start "" /b /wait /affinity <HEX> %command%`) without creating duplicate `.exe` files.
3. **AC Power, Thermals & Long-Term Laptop Longevity:**
   - Never judge performance or push high caps on **battery** (`ACLineStatus == 0`) or with **Battery Saver** active (`SystemStatusFlag == 1`).
   - Sustained GPU temps `>= 86 °C` over multiple sessions trigger clock throttling and fan wear; drop to an exact `60 FPS` (or `72 FPS` on `144 Hz`) cap, lift the rear chassis for airflow, or lower Volumetrics/SSR by 1 tier.
4. **Storage Media (SSD vs HDD, Non-Admin):**
   - Query `IOCTL_STORAGE_QUERY_PROPERTY` (`StorageDeviceSeekPenaltyProperty = 7`) using `CreateFileW` with `DesiredAccess = 0` and full sharing (`FILE_SHARE_READ | FILE_SHARE_WRITE`) — works without Administrator rights.
   - Games installed on mechanical HDDs suffer open-world traversal hitches when streaming textures/shaders; recommend SSD migration and keeping Windows Defender exclusions tidy (with user consent).

---

## 5. Overlay, Audio-Injector & OS Stability Hygiene

- **Single-Overlay Rule:** Stacking Steam Overlay + NVIDIA Overlay + Xbox Game Bar + RTSS + Overwolf causes `0xC0000005` crashes inside embedded UI engines (such as `CoherentGTCore.dll`). Keep strictly **one** overlay active (prefer only the recorder you actually use).
- **Audio Injectors:** OEM enhancers (`Nahimic`, `A-Volute`, `ASUS Sonic Studio`) hook DirectSound/DXGI and can crash older DX11/Wwise titles on launch or audio transitions.
- **OS Flags Audited Read-Only:**
  - `OverlayTestMode = 5` (MPO disabled — mitigates SDR/HDR flicker & `LiveKernelEvent 1b8` stalls on mixed-refresh/hybrid laptops).
  - `TdrDelay = 10` (prevents premature `0x887A0006` `DXGI_ERROR_DEVICE_HUNG` resets during heavy shader compilation).
  - `AppCaptureEnabled = 0` (Xbox GameDVR off).
  - `HDREnabled`: Never enable in-game HDR when Windows HDR is OFF (causes washed-out or Type A black screens).

---

## 6. `PresentMon v2` Closed-Loop Bottleneck Diagnosis

Modern **Intel PresentMon v2** CSV exports expose:
- `MsBetweenPresents`: Raw engine frame-submit interval.
- `MsBetweenDisplayChange`: Actual on-screen display duration (visual smoothness).
- `GPUBusy` (or `MsGPUBusy`): Time GPU spent actively rendering the frame.
- `CPUBusy` (or `MsCPUBusy`): Time CPU spent preparing/submitting the frame.
- `CPUWait` / `GPUWait`: Idle stalls waiting on limiter, V-Sync, or the other processor.

**Deterministic Classification:**
- **`GPUBusy >= 0.85 × frame_ms`:** **GPU-bound** -> lower resolution/upscaling tier, Volumetric Fog, SSR, RT, or Shadows by 1 step.
- **`CPUBusy >= 0.85 × frame_ms` (and `GPUBusy < 0.70 × frame_ms`):** **CPU-bound** -> check hybrid P-core affinity, background apps, draw distance/crowd density, or shader compilation stutter.
- **`frame_ms` near target (e.g., `16.67 ms`) with high `CPUWait` & `GPUWait`:** **Balanced / Properly Frame-Capped** -> ideal cool, quiet laptop operation!
- **`MsBetweenDisplayChange` variance >> `MsBetweenPresents` variance:** **Display-pacing mismatch** -> uneven refresh divisor (e.g., `144 Hz / 60 FPS`) or borderless/MPO/overlay interference.

---

## 7. Beginner-Friendly Universal Slider Ranking (Visuals per Millisecond)

- **Always Keep (High Impact, Cheap Cost):** Textures *(within VRAM budget!)*, Anisotropic Filtering `16x`, Model/LOD Detail (prevents pop-in).
- **Tune Carefully (Biggest FPS & Heat Levers):** Volumetric Fog/Lighting, Ray Tracing, Screen-Space Reflections (SSR), Shadow Resolution, Render Resolution / Upscaling.
- **Usually Turn OFF (Blurry/Noisy Post-FX, Zero Real-World Gain):** Film Grain, Motion Blur, Chromatic Aberration, Vignette, Depth of Field.
