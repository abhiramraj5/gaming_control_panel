# 26-Year PC Game Runtimes & Legacy DLL Guide (2000–2026)

Games released across 26 years depend on different Visual C++, DirectX, audio, physics, and .NET redistributables.

> **Security Rule — NEVER Download Loose `.dll` Files!**  
> Third-party "DLL download" websites frequently distribute outdated, mismatched, or malware-tainted binaries. Always install the **official vendor redistributable** (`winget` / Microsoft / Creative / NVIDIA / Khronos / Steam `_CommonRedist`).

## Era Matrix
| Era | Typical APIs & Arch | Common Missing Runtimes / DLLs | Safe Fix |
| :--- | :--- | :--- | :--- |
| **2000–2005** | DX7/DX8/DX9, 32-bit | `d3dx9_24..30.dll`, `DirectPlay`, `msvcr71.dll` | DirectX June 2010 (`Microsoft.DirectX`), optional Windows `DirectPlay` feature; community note: `dgVoodoo2` / `DXVK` for stubborn DX7/8/9 wrapper issues. |
| **2006–2012** | DX9/DX10/DX11, 32-bit LAA | `d3dx9_43.dll`, `d3dx10_43.dll`, `d3dx11_43.dll`, `xinput1_3.dll`, `xaudio2_7.dll`, `msvcr80/90/100/110.dll`, `openal32.dll`, `physxloader.dll`, `XNA 4.0` | Official VC++ 2005–2012 (`x86` & `x64`), `Microsoft.DirectX`, `CreativeTechnology.OpenAL`, `Microsoft.XNARedist`, NVIDIA PhysX Legacy. |
| **2013–2019** | DX11/DX12, mostly 64-bit | `msvcr120.dll`, `msvcp120.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`, `d3dcompiler_47.dll` | Official VC++ 2013 & 2015–2022 (`x86` & `x64`). |
| **2020–2026** | DX12 Ultimate, Vulkan, DirectStorage | `vcruntime140_1.dll`, `vulkan-1.dll`, `d3d12core.dll`, `.NET 6/8` (mod tools) | Official VC++ 2015–2022 (`x64`), updated GPU driver (bundles Vulkan Runtime), Windows Update (DX12 Agility). |

## Guided 2-Stage Optimization Flow
1. **Stage 1 — Graphics, Display & Runtimes (`Universal Graphic Optimizer` phase):** Fix missing official runtimes, detect laptop tier/EDID `0xFD` VRR/SSD/power, preview/apply safe graphics settings, and align vendor panel (`NVIDIA`/`AMD`/`Intel`).
2. **Stage 2 — AI, Session Boost & Laptop Health (`Smart Game Optimizer` phase):** Load PCGamingWiki + FTS5 RAG + optional `Ollama` (`keep_alive: 0`), optionally pause Tier 1/2 background services with restore journal, play, restore services, and run the post-gaming health review.
