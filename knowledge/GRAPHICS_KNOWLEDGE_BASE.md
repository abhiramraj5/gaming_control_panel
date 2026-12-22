# Universal PC Game Graphics Knowledge Base

**Maintainer:** `razzprime23`  
**Scope:** Hardware-generic, engine-neutral visual quality, VRAM safety, frame pacing, upscaling, and laptop thermal longevity principles verified across Windows 10/11 PCs and laptops.

---

## 1. Visuals-Per-Millisecond Ranking (Digital Foundry Methodology)

Players who only know basic graphics menus can get ~90–95% of "Ultra" look at dramatically lower heat and far steadier frame times by separating settings into **four clear buckets**:

| Bucket | Setting | Visual Impact | GPU Time Cost | VRAM Cost | Best Default Rule |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Keep High (Best Value)** | **Anisotropic Filtering (AF)** | High (sharp roads/walls at angles) | Near-Zero | Negligible | Always **16x** (driver or in-game) |
| **Keep High (Best Value)** | **Texture Quality** | Very High | Low (if it fits!) | **Extreme** | Highest tier that leaves **~1–1.5 GB free VRAM headroom** |
| **Keep High (Best Value)** | **Mesh / Model / LOD Detail** | High (prevents pop-in) | Low–Medium | Low–Medium | High (Medium on iGPU / 4 GB) |
| **Keep On (World Depth)** | **Ambient Occlusion (SSAO / HBAO)** | High (stops "floating" objects) | Moderate | Low | Standard **SSAO / Medium** (never completely off unless iGPU) |
| **Smart Sweet Spot** | **Shadow Quality & Resolution** | Moderate | **High** | Moderate | **Medium–High** (Ultra rarely visible while moving) |
| **Smart Sweet Spot** | **Volumetric Fog / Clouds** | Moderate–High (mood/depth) | **Very High** | Moderate | **Medium–High** (huge FPS & heat savings vs Ultra) |
| **Smart Sweet Spot** | **Screen-Space Reflections (SSR)** | Moderate–High | Moderate–High | Low–Moderate | **Low–Medium** on 4–6 GB, Medium–High on 8 GB+ |
| **Smart Sweet Spot** | **Upscaling (DLSS / FSR / XeSS / TSR)** | Neutral–Positive | **Negative (Big FPS Boost)** | Low | Quality (`1440p/4K` & 6–8 GB), Balanced (`4 GB` / handheld) |
| **Heavy Luxury** | **Ray Tracing (GI / Reflections / Shadows)** | High–Transformative | **Extreme** | **Very High** | **OFF** on iGPU / 4 GB / 6 GB; selective + upscaling on 8–12 GB+ |
| **Usually OFF (Clean Image)** | **Film Grain / Vignette / Chromatic Aberration** | Personal taste (adds noise/blur) | Tiny | Tiny | **OFF** for crisp clarity & cleaner upscaler reconstruction |
| **Usually OFF (Clean Image)** | **Motion Blur / Depth of Field** | Cinematic only (causes ghosting) | Low | Low | **OFF** for responsive, sharp gameplay motion |

> **Why "Textures on Ultra" causes huge stutters on 4–8 GB GPUs:** Textures barely lower average FPS *until* they exceed dedicated VRAM. Once VRAM overflows into system RAM over PCIe, frame times spike from `16 ms` to `80–250 ms` ("traversal stutter") or crash DX12 titles.

---

## 2. Display Refresh Sync & Recording Cadence

Smoothness is determined by **even frame intervals**, not raw peak FPS:

| Display Refresh | Target FPS | Ratio | Result (No VRR) |
| :--- | :--- | :--- | :--- |
| `60 Hz` | `60 FPS` | `1:1` | Ideal (`16.67 ms`, coolest & quietest) |
| `120 Hz` | `60 FPS` | `2:1` | Ideal (each frame held for 2 refreshes) |
| `120 Hz` | `120 FPS` | `1:1` | Ideal (`8.33 ms`, desktops / strong GPUs) |
| `144 Hz` | `60 FPS` | `2.4:1` | **3:2 pulldown judder** (alternates 2 & 3 refreshes) |
| `144 Hz` | `72 FPS` | `2:1` | Ideal exact half-refresh (`13.89 ms`) |
| `165 Hz` | `60 FPS` | `2.75:1` | Uneven cadence |
| `165 Hz` | `55 FPS` | `3:1` | Exact 3:1 (or switch to `120 / 60 Hz`, or turn VRR ON) |
| `180 Hz` | `60 / 90 FPS` | `3:1 / 2:1` | Ideal exact divisors |
| `240 Hz` | `60 / 80 / 120 FPS` | `4:1 / 3:1 / 2:1` | Ideal exact divisors |

- **Golden Pacing Rule:** In-game `V-Sync = OFF`, GPU driver `V-Sync = ON` (tear-free ceiling guard), and **strictly ONE** limiter (never stack RTSS + driver cap + in-game limiter).
- **VRR / G-SYNC / FreeSync Active:** Check EDID descriptor `0xFD` (`Vmin–Vmax`) and CTA-861 VSDB (for HDMI FreeSync/HDMI 2.1 VRR). Any steady FPS inside `Vmin..Vmax` avoids pulldown judder; cap at **`max_hz − 3`** (e.g., `141` on `144 Hz`, `162` on `165 Hz`, `237` on `240 Hz`) to stay inside the VRR window without hitting V-Sync latency cliffs.
- **60 FPS Recording Rule:** When capturing gameplay video at `60 FPS`, run Windows at **`60 Hz` (`1:1`)** or **`120 Hz` (`2:1`)** — never fixed `144 Hz` — and disable background Xbox GameDVR to prevent double-encoder hitching.

---

## 3. Upscaling & Frame Generation Rules (2025–2026)

| Technology | Hardware Support | Practical Tuning Rule |
| :--- | :--- | :--- |
| **NVIDIA DLSS (CNN vs Transformer)** | RTX 20–50 | At **1440p / 4K**, Transformer presets (J/K) deliver razor-sharp stability. At **1080p** on mid-range GPUs, compare **legacy CNN** vs Transformer (Transformer can cause minor hair fizzle/oversharpening ringing at low base resolutions). Leave global override on *"Use the 3D application setting"* unless testing per game. |
| **AMD FSR (2 / 3 / 4)** | FSR 2/3 universal; FSR 4 ML on modern AMD | Quality mode (`67%` render) at 1080p–1440p; Balanced on handheld/4 GB. Prefer native FSR 3.1/4 over generic driver upscaling whenever the game supports it. |
| **Intel XeSS (1.3 / 2)** | XMX accel on Intel Arc; DP4a on all GPUs | Often cleaner temporal stability than older FSR 2 on Intel and non-RTX GPUs. Quality/Balanced recommended. |
| **UE5 TSR** | Built into UE5 | Strong vendor-neutral fallback when DLSS/FSR/XeSS are absent (`67–83%` Screen Percentage). |
| **Frame Generation (DLSS FG/MFG, FSR FG, AFMF 2, XeFG, LSFG)** | Modern GPUs | **Never use Frame Gen to "fix" 25–30 FPS.** Always achieve **`50–60+` base FPS FIRST** with low latency (`Reflex` / `Anti-Lag 2`) ON. Cap *output* FPS below max VRR (`Hz − 3`). Do **NOT** enable 2× Frame Gen on a fixed `60 Hz` display. Disable for competitive shooters. |

*(Informative note only — NOT installed by this tool: open-source **OptiScaler** swaps upscalers in single-player titles, and **Special K** repairs broken older frame limiters/HDR. Never inject DLL wrappers into anti-cheat multiplayer games.)*

---

## 4. Long-Term Laptop Smoothness & Thermal Longevity

1. **Sustained FPS beats peak spikes:** Locking a cool, flat `60 FPS` (`16.67 ms`) or `72 FPS` (`13.89 ms`) reduces average GPU wattage by 20–45%, keeping temperatures below throttling (~`85–87 °C` GPU), fan noise calm, and silicon/battery wear low over multi-hour sessions.
2. **Always judge tuning on AC power:** On battery (`ACLineStatus = 0`) or Battery Saver, laptops throttle GPU/CPU clocks by 40–65% and often drop displays to `60 Hz`. Use `BatteryLowSpec` when unplugged.
3. **Hybrid Optimus vs MUX:** Integrated-display routing copies dGPU frames through the iGPU buffer, sometimes blocking G-SYNC/FreeSync. Setting Windows `GpuPreference=2` ensures the dGPU *renders*; Advanced Optimus / MUX ensures it *scans out* directly to the panel.
4. **System RAM Floor (`≤ 9 GB`):** Tight RAM reduces DXGI shared backing memory; keep Windows Pagefile system-managed on SSD and trim texture tiers by 1 step.
5. **Storage Media (HDD vs SSD):** Games on mechanical HDDs stall during world streaming; keep texture streaming conservative and avoid background disk scanning during play.

---

## 5. Closed-Loop Tuning via `PresentMon v2`

Instead of guessing, import a short 2–5 minute **Intel PresentMon v2 CSV** capture:
- **`GPUBusy ≥ 0.85 × frame_ms`** → **GPU-bound**: lower Resolution/Upscaling 1 step, then Volumetrics → SSR → Shadows.
- **`CPUBusy ≥ 0.85 × frame_ms` (and `GPUBusy < 0.70 × frame_ms`)** → **CPU-bound**: lower Crowd Density / Draw Distance / CPU Physics, close background apps, or verify power mode / hybrid core scheduling.
- **`frame_ms` ≈ target with high `CPUWait` / `GPUWait`** → **Balanced & Capped**: ideal smooth, cool, long-term configuration!
- **`MsBetweenDisplayChange` variance ≫ `MsBetweenPresents` variance** → **Display-pacing mismatch**: check `144 Hz / 60 FPS` pulldown, borderless vs fullscreen, MPO, or stacked overlays.
