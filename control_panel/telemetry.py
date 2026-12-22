"""Layer 2B: Closed-loop telemetry & crash-log parsers (PoolGuard, PresentMon v1/v2, Crash dumps)."""

from __future__ import annotations

import csv
import pathlib
import re
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class PoolGuardSummary:
    log_path: str
    samples: int = 0
    min_pool_mb: int = 0
    max_bias_mips: float = 0.0
    max_missing_mips: int = 0
    dxgi_budget_mb: int = 0
    peak_vram_mb: int = 0
    over_budget_samples: int = 0
    peak_over_budget_mb: int = 0
    volumetric_temporal_blur: int | None = None
    recommendations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PresentMonSummary:
    csv_path: str
    frames: int = 0
    avg_fps: float = 0.0
    p1_low_fps: float = 0.0
    p01_low_fps: float = 0.0
    median_ms: float = 0.0
    max_ms: float = 0.0
    missed_60hz_frames: int = 0
    hitches_over_35ms: int = 0
    avg_display_ms: float | None = None
    display_p1_low_fps: float | None = None
    avg_gpu_busy_ms: float | None = None
    avg_cpu_busy_ms: float | None = None
    bottleneck: str = "unknown"
    recommendations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CrashLogSummary:
    path: str
    signatures: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_pool_guard_log(path: pathlib.Path) -> PoolGuardSummary:
    """Parse ControlTexturePoolGuard.log (or .prev.log) into structured metrics + exact tuning advice."""
    summary = PoolGuardSummary(log_path=str(path))
    text = path.read_text(encoding="utf-8", errors="ignore")
    for line in text.splitlines():
        m_vb = re.search(r"Volumetric Light:Enable Temporal Blur \(runtime\)\s*=\s*(\d+)", line)
        if m_vb:
            summary.volumetric_temporal_blur = int(m_vb.group(1))
        m_stat = re.search(
            r"Stats:\s*pool=(\d+)\s*MB.*?bias=([0-9.]+)\s*mips(?:\s*\|\s*missing=(\d+))?.*?VRAM=(\d+)/(\d+)\s*MB",
            line,
        )
        if not m_stat:
            continue
        summary.samples += 1
        pool_mb = int(m_stat.group(1))
        bias = float(m_stat.group(2))
        missing = int(m_stat.group(3)) if m_stat.group(3) is not None else 0
        vram = int(m_stat.group(4))
        budget = int(m_stat.group(5))
        if summary.min_pool_mb == 0 or pool_mb < summary.min_pool_mb:
            summary.min_pool_mb = pool_mb
        summary.max_bias_mips = max(summary.max_bias_mips, bias)
        summary.max_missing_mips = max(summary.max_missing_mips, missing)
        summary.dxgi_budget_mb = max(summary.dxgi_budget_mb, budget)
        summary.peak_vram_mb = max(summary.peak_vram_mb, vram)
        if budget > 0 and vram > budget:
            summary.over_budget_samples += 1
            summary.peak_over_budget_mb = max(summary.peak_over_budget_mb, vram - budget)

    if summary.samples == 0:
        summary.recommendations.append("No active renderer Stats lines found yet; play for 1+ minute in DX12 and re-check.")
    elif summary.peak_over_budget_mb >= 400:
        summary.recommendations.append(
            f"VRAM peaked +{summary.peak_over_budget_mb} MB over DXGI budget ({summary.peak_vram_mb}/{summary.dxgi_budget_mb} MB). "
            "On 8 GB system RAM or if micro-hitches appear, set MinPoolMB=1280 (or 1024) in ControlTexturePoolGuard.ini and keep SSR=0 / RT=0."
        )
    elif summary.max_bias_mips >= 1.0:
        summary.recommendations.append(
            f"Texture blur reached {summary.max_bias_mips:.2f} mips. Increase MinPoolMB by +256 MB (if VRAM headroom permits) or drop RT/SSR."
        )
    else:
        summary.recommendations.append(
            f"Healthy texture streaming: pool held at {summary.min_pool_mb} MB, max blur {summary.max_bias_mips:.2f} mips, missing={summary.max_missing_mips}."
        )
    return summary


def _read_float_col(row: dict[str, str], col_name: str | None) -> float | None:
    if not col_name:
        return None
    raw = (row.get(col_name) or "").strip()
    if not raw:
        return None
    try:
        val = float(raw)
        return val if 0.0 <= val <= 5000.0 else None
    except ValueError:
        return None


def parse_presentmon_csv(path: pathlib.Path) -> PresentMonSummary:
    """Parse PresentMon v1 & v2 CSV frame-time captures with GPU/CPU/Display bottleneck detection."""
    summary = PresentMonSummary(csv_path=str(path))
    frame_ms: list[float] = []
    disp_ms: list[float] = []
    gpu_busy: list[float] = []
    cpu_busy: list[float] = []

    with path.open("r", encoding="utf-8", errors="ignore", newline="") as fh:
        reader = csv.DictReader(fh)
        cols = {c.strip().lower(): c for c in (reader.fieldnames or [])}
        col = cols.get("msbetweenpresents") or cols.get("frametime") or cols.get("frametimems")
        if not col:
            summary.recommendations.append("CSV missing MsBetweenPresents or FrameTime column.")
            return summary
        disp_col = cols.get("msbetweendisplaychange")
        gpu_col = cols.get("gpubusy") or cols.get("msgpubusy")
        cpu_col = cols.get("cpubusy") or cols.get("mscpubusy")

        for row in reader:
            val = _read_float_col(row, col)
            if val is not None and val >= 0.5:
                frame_ms.append(val)
            dval = _read_float_col(row, disp_col)
            if dval is not None and dval >= 0.5:
                disp_ms.append(dval)
            gval = _read_float_col(row, gpu_col)
            if gval is not None:
                gpu_busy.append(gval)
            cval = _read_float_col(row, cpu_col)
            if cval is not None:
                cpu_busy.append(cval)

    if not frame_ms:
        summary.recommendations.append("No valid frame-time rows found in CSV.")
        return summary

    frame_ms_sorted = sorted(frame_ms)
    n = len(frame_ms_sorted)
    avg_ms = sum(frame_ms_sorted) / n
    p99_ms = frame_ms_sorted[min(n - 1, int(n * 0.99))]
    p999_ms = frame_ms_sorted[min(n - 1, int(n * 0.999))]
    med_ms = frame_ms_sorted[n // 2]

    summary.frames = n
    summary.avg_fps = round(1000.0 / avg_ms, 2)
    summary.p1_low_fps = round(1000.0 / p99_ms, 2)
    summary.p01_low_fps = round(1000.0 / p999_ms, 2)
    summary.median_ms = round(med_ms, 2)
    summary.max_ms = round(frame_ms_sorted[-1], 2)
    summary.missed_60hz_frames = sum(1 for v in frame_ms if v > 18.5)
    summary.hitches_over_35ms = sum(1 for v in frame_ms if v > 35.0)

    if disp_ms:
        disp_sorted = sorted(disp_ms)
        avg_disp = sum(disp_sorted) / len(disp_sorted)
        dp99 = disp_sorted[min(len(disp_sorted) - 1, int(len(disp_sorted) * 0.99))]
        summary.avg_display_ms = round(avg_disp, 2)
        summary.display_p1_low_fps = round(1000.0 / dp99, 2)
    if gpu_busy:
        summary.avg_gpu_busy_ms = round(sum(gpu_busy) / len(gpu_busy), 2)
    if cpu_busy:
        summary.avg_cpu_busy_ms = round(sum(cpu_busy) / len(cpu_busy), 2)

    # Deterministic v2 bottleneck classification
    if summary.avg_gpu_busy_ms is not None and summary.avg_cpu_busy_ms is not None and avg_ms > 0:
        gpu_ratio = summary.avg_gpu_busy_ms / avg_ms
        cpu_ratio = summary.avg_cpu_busy_ms / avg_ms
        if gpu_ratio >= 0.85 and gpu_ratio > cpu_ratio:
            summary.bottleneck = "gpu_bound"
            summary.recommendations.append(
                f"GPU-bound ({summary.avg_gpu_busy_ms:.1f} ms busy vs {avg_ms:.1f} ms frame). "
                "Drop Volumetrics, SSR, Ray Tracing, or upscaling tier by 1 step."
            )
        elif cpu_ratio >= 0.85 and gpu_ratio < 0.75:
            summary.bottleneck = "cpu_bound"
            summary.recommendations.append(
                f"CPU-bound ({summary.avg_cpu_busy_ms:.1f} ms busy vs {summary.avg_gpu_busy_ms:.1f} ms GPU). "
                "Check hybrid P-core affinity, background overlays/apps, and crowd/draw-distance settings."
            )
        elif gpu_ratio < 0.80 and cpu_ratio < 0.80:
            summary.bottleneck = "balanced_capped"
        else:
            summary.bottleneck = "balanced"
    if disp_ms and summary.display_p1_low_fps is not None and summary.p1_low_fps > 0:
        if summary.display_p1_low_fps < summary.p1_low_fps * 0.82:
            summary.bottleneck = "display_pacing_mismatch"
            summary.recommendations.append(
                f"Display pacing lag: display 1% low ({summary.display_p1_low_fps} FPS) trails submit 1% low ({summary.p1_low_fps} FPS). "
                "Check refresh divisor (60/120 Hz or 72 FPS on fixed 144 Hz), MPO, and Desktop Capture."
            )

    if summary.hitches_over_35ms > 0:
        summary.recommendations.append(
            f"Detected {summary.hitches_over_35ms} hitch frame(s) >35 ms (max {summary.max_ms:.1f} ms). "
            "Check background overlays, SSD vs HDD drive, P-core affinity (hybrid CPUs), and VRAM paging."
        )
    if summary.avg_fps >= 58.0 and summary.p1_low_fps < 50.0:
        summary.recommendations.append(
            f"1% low ({summary.p1_low_fps} FPS) dips far below average ({summary.avg_fps} FPS). "
            "Lower Volumetrics/SSR/RT by 1 tier and lock ONE precise frame cap (RTSS or GPU driver) at 60.00 FPS."
        )
    if not summary.recommendations:
        summary.recommendations.append(
            f"Rock-solid pacing: avg {summary.avg_fps} FPS, 1% low {summary.p1_low_fps} FPS, 0 hitches >35 ms."
        )
    return summary


def parse_crash_log(path: pathlib.Path) -> CrashLogSummary:
    """Extract known diagnostic signatures from crash reports (UE3, Northlight, DXGI, PhysX, audio)."""
    summary = CrashLogSummary(path=str(path))
    text = path.read_text(encoding="utf-8", errors="ignore")
    low = text.lower()

    tfc_match = re.search(r"I/O failure operating on ['\"]?([^'\"\r\n]+\.tfc)", text, re.IGNORECASE)
    if tfc_match:
        summary.signatures.append(f"TFC I/O failure: {tfc_match.group(1)}")
        summary.recommendations.append(
            "Verify game files in Steam and check DLC mounting paths / corrupted .tfc cache."
        )
    if "physxcore" in low or "nxscene::createactor" in low or "0x00e839cb" in low or "checkvalid() returned 12" in low:
        summary.signatures.append("PhysX NULL actor crash (PhysXCore / NxScene::createActor)")
        summary.recommendations.append(
            "Set PhysXLevel=0 in DX11 (prevents cloth/debris NULL actor crashes such as Museum/Iceberg Lounge)."
        )
    if "out of video memory" in low or "dxgi_error_out_of_memory" in low:
        summary.signatures.append("Out of Video Memory (VRAM / 32-bit pool exhaustion)")
        summary.recommendations.append(
            "Lower Texture Resolution, Ray Tracing, and render scale; on 32-bit UE3 keep PoolSize <= 2048 MB."
        )
    if "0x887a0005" in low or "dxgi_error_device_removed" in low:
        summary.signatures.append("GPU Device Removed (0x887A0005)")
        summary.recommendations.append(
            "Clean-update GPU driver, remove GPU undervolt/overclock, disable HDR if SDR display, and lower RT/VRAM load."
        )
    if "0x887a0006" in low or "dxgi_error_device_hung" in low:
        summary.signatures.append("GPU TDR / Device Hung (0x887A0006)")
        summary.recommendations.append(
            "Set TdrDelay=10 / TdrDdiDelay=10, remove GPU overclocks, and drop VRAM/RT load."
        )
    if any(drv in low for drv in ("nvlddmkm", "amdkmdag", "igdkmd64")):
        summary.signatures.append("Kernel display driver reset (nvlddmkm / amdkmdag / igdkmd64)")
        summary.recommendations.append(
            "Monitor GPU temps on AC, check MPO disable (OverlayTestMode=5), and remove unstable GPU OCs."
        )
    if any(a in low for a in ("nahimic", "a-volute", "sonicstudio")):
        summary.signatures.append("OEM audio-injector hook detected (Nahimic / A-Volute / Sonic Studio)")
        summary.recommendations.append("Pause/disable OEM audio enhancer services while launching affected DX11 titles.")
    if "vcruntime140" in low or "msvcp140" in low:
        summary.signatures.append("Visual C++ runtime fault (VCRUNTIME140 / MSVCP140)")
        summary.recommendations.append("Repair Microsoft Visual C++ 2015-2022 Redistributable (x86 and x64).")
    if "0xc0000005" in low:
        summary.signatures.append("Access violation (0xC0000005)")
        summary.recommendations.append(
            "Disable extra overlays/audio injectors (GameDVR, Nahimic, Steam+NVIDIA stacking) and check faulting module."
        )
    if "coherentgtcore" in low:
        summary.signatures.append("CoherentGT UI crash")
        summary.recommendations.append("Keep strictly ONE overlay active; disable GameDVR & OEM audio injectors.")
    if "flowconnectionmanager" in low or "0x73426" in low:
        summary.signatures.append("Northlight FlowConnectionManager::getOutputPinInfo scripting crash")
        summary.recommendations.append("Known native Remedy flow-graph transition crash; reload prior checkpoint if repeated.")
    if not summary.signatures:
        summary.signatures.append("No known fatal signature matched in text log.")
    return summary


def analyze_file(path: pathlib.Path) -> dict[str, Any]:
    """Auto-dispatch any supported telemetry or crash-log file."""
    low = path.name.lower()
    if low.endswith(".csv"):
        return {"type": "presentmon_csv", "result": parse_presentmon_csv(path).to_dict()}
    if "poolguard" in low or ("controltexturepoolguard" in low and low.endswith(".log")):
        return {"type": "control_pool_guard", "result": parse_pool_guard_log(path).to_dict()}
    return {"type": "crash_log", "result": parse_crash_log(path).to_dict()}
