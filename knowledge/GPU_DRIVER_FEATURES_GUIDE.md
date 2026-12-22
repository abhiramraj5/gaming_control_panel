# GPU Driver Features & Programmatic Control Guide (NVIDIA / AMD / Intel / Windows)

**Maintainer:** `razzprime23`  
**Honesty First:** This guide documents both the **optimal graphics settings** for every major GPU vendor AND **what Windows / PowerShell / Python can safely automate vs. what requires a short manual toggle in vendor software**.

---

## 1. Windows 10/11 Native Layer (Works on ALL Vendors — No Admin Needed)

| Registry Key / Setting | Purpose | Safe Automation |
| :--- | :--- | :--- |
| `HKCU\Software\Microsoft\DirectX\UserGpuPreferences` → `<full_exe_path>` = `GpuPreference=2;` | Forces Windows to render that game on the High-Performance dGPU (NVIDIA / AMD / Intel Arc) on hybrid laptops. | **Fully automated (opt-in w/ JSON backup & restore).** |
| `DirectXUserGlobalSettings` (`VRROptimizeEnable=1`, `SwapEffectUpgradeEnable=1`, `AutoHDREnable=0/1`) | Windowed/borderless VRR, flip-model presentation upgrade, OS AutoHDR awareness. | Audited **read-only** (user decides global changes). |
| `TdrDelay` / `TdrDdiDelay` (`HKLM\...\GraphicsDrivers`) | Default 2 s GPU reset timeout can cause DX12 `0x887A0006` hangs during heavy shader spikes. | Audited **read-only** (suggest `10 s` only if crashing). |
| `OverlayTestMode` (`HKLM\...\Dwm`) | `5` disables Windows Multiplane Overlay (MPO) to mitigate black flashes/flicker on mixed-refresh laptops. | Audited **read-only** (only disable if flicker occurs). |
| `AppCaptureEnabled` (Xbox GameDVR) | Background capture reserves GPU encoder time and can conflict with other overlays. | Audited **read-only**. |
| `SystemParameters` / Windows HDR | Never enable in-game HDR while Windows HDR is OFF (washed-out image or black screen). | Audited **read-only**. |

---

## 2. NVIDIA GeForce / RTX (`nvapi64.dll` DRS — Opt-In Automated)

NVIDIA exposes a mature **Driver Settings (DRS)** subsystem through `nvapi64.dll` (`nvapi_QueryInterface`). Unlike AMD/Intel, per-game executable profiles can be **read, backed up, modified, and cleanly rolled back** via 64-bit PowerShell C# interop (`UniGfxNvDrs`).

### Verified Per-Game NVAPI DRS Setting IDs

| Feature | Setting ID (Hex) | Recommended Value (Hex / Dec) | Why |
| :--- | :--- | :--- | :--- |
| **Max Frame Rate** | `0x10835002` | Target FPS (`60`, `72`, `90`, `120`, or `Hz−3`) | Single ultra-flat driver limiter (matches Golden Rule). |
| **Vertical Sync** | `0x00A879CF` | `0x47814940` (**Force ON**) | Tear-free ceiling guard paired with in-game V-Sync OFF. |
| **VSync Tear Control** | `0x005A375C` | `0x96861077` (Standard) or `0x99941284` (Adaptive) | Standard with VRR/cap prevents half-refresh tears. |
| **Low Latency Mode** | `0x007BA09E` | `1` (ON) / `2` (Ultra if no Reflex) | Cuts render queue lag; **in-game NVIDIA Reflex supersedes it**. |
| **Power Management Mode** | `0x1057EB71` | `1` (Prefer Maximum Performance) | Prevents sudden GPU downclock micro-stutters mid-combat *(use Normal on battery)*. |
| **Anisotropic Filtering Mode** | `0x10D2BB16` | `1` (User-Defined) | Ensures crisp roads/floors when legacy games ship blurry bilinear/4x. |
| **Anisotropic Filtering Level** | `0x101E61A9` | `16` (`16x AF`) | Practically zero FPS cost on modern GPUs. |
| **DLSS SR Override Flags** | `0x10E41E01` / `0x10E41E02` | `0` (Use 3D app setting) | Avoids blind global Transformer overrides causing 1080p hair fizzle/ringing. |

> **Manual NVIDIA Control Panel / App extras:**
> - Set **G-SYNC** to *Enable for windowed and full screen mode* (when panel supports VRR + dGPU scanout).
> - Set **Shader Cache Size** to `10 GB` (or `Driver Default` on tiny SSDs) to avoid deleting compiled DX12 shaders.
> - Use **NVIDIA Reflex = On** (single-player) or **On + Boost** (CPU-bound competitive).

---

## 3. AMD Radeon (`AMD Software: Adrenalin Edition` & `ADLX`)

**Programmatic reality check:** AMD replaced legacy ADL with **ADLX** (native C++ SDK with `ADLXPybind` compiled bindings). ADLX excels at global feature toggles and telemetry, while fine-grained *per-game profile* automation is not exposed cleanly to zero-dependency PowerShell/Python without shipping compiled vendor DLLs. Therefore, this tool configures Windows `GpuPreference=2` automatically and gives you an **exact 30-second per-game Adrenalin checklist**:

| Adrenalin Feature | Single-Player / Smooth Long-Term | Competitive / Low-Latency | Battery / Handheld |
| :--- | :--- | :--- | :--- |
| **Radeon Anti-Lag / Anti-Lag 2** | **Enabled** (prefer in-game Anti-Lag 2) | **Enabled** (Anti-Lag 2 if supported) | Enabled |
| **AMD FreeSync** (Display tab) | **Enabled** | **Enabled** | Enabled |
| **Radeon Chill** | **Optional** (`min = max = target FPS` for cool cap!) | **Disabled** (avoid dynamic shifts) | **Enabled** (`40–60 FPS`) |
| **Radeon Boost** | **Disabled** (dynamic res hurts clarity) | **Disabled** (crosshair/clarity jitter) | Optional |
| **Enhanced Sync** | **Disabled** (can micro-stutter on dips) | **Disabled** | Disabled |
| **Fluid Motion Frames 2 (AFMF 2)** | Optional **ONLY** at `50–60+` base FPS (not fixed 60 Hz) | **Disabled** (latency + UI artifacts) | Disabled |
| **Radeon Image Sharpening** | **Enabled (`10–20%`)** | Enabled (`10–20%`) | `10%` |
| **Texture Filtering Quality** | Standard (or Performance) | Performance | Performance |
| **Surface Format Optimization** | **Enabled** | **Enabled** | Enabled |
| **Wait for Vertical Refresh** | Always Off (let FreeSync + cap handle it; or Driver On if no FreeSync) | Always Off | Off |

---

## 4. Intel Arc / Core Ultra / Iris Xe (`Intel Graphics Software` & `IGCL`)

**Programmatic reality check:** Intel's **IGCL** (Intel Graphics Control Library) is a C/C++ SDK replacing legacy CUI APIs. Without shipping compiled SDK binaries, this tool sets Windows `GpuPreference=2` (on hybrid laptops) and prints an **exact per-game Intel Graphics Software checklist**:

| Intel Feature | Single-Player / Smooth Long-Term | Competitive | Battery / Ultrabook |
| :--- | :--- | :--- | :--- |
| **Adaptive Sync** | **Enabled** (match cap `Hz − 3`) | **Enabled** | Enabled |
| **Low Latency Mode** | **Enabled** | **Enabled** | Auto |
| **Endurance Gaming** | **Disabled** on AC (causes throttling/stutters!) | **Disabled** | **Enabled** (extends battery) |
| **Intel XeSS** (in-game) | **Quality** (Balanced on iGPU / 4 GB) | Balanced / Performance | Performance |
| **Resizable BAR (ReBAR)** | **ON in BIOS** *(mandatory on Intel Arc dGPUs for full FPS!)* | **ON in BIOS** | ON |
| **Frame Cap** | One exact synced cap (`60 / 72 / Hz−3`) | `Hz − 3` | `30–60 FPS` |
