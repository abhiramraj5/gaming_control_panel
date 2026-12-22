"""Layer 1: Deterministic Windows laptop hardware, EDID/VRR, SSD, power, and OS scanner."""

from __future__ import annotations

import ctypes
import json
import os
import platform
import sys
from ctypes import wintypes
from dataclasses import asdict, dataclass, field
from typing import Any

if sys.platform == "win32":
    import winreg
else:
    winreg = None  # type: ignore[assignment]


@dataclass
class GpuInfo:
    name: str
    vram_mb: int
    vendor: str
    is_rtx: bool
    is_discrete: bool
    driver_version: str = ""


@dataclass
class SyncAdvice:
    is_exact_60_sync: bool
    current_hz: int
    supported_hz: list[int]
    best_target_fps: int
    best_refresh_hz: int
    summary: str
    vrr_active_hint: bool = False


@dataclass
class HardwareProfile:
    os_name: str
    cpu_name: str
    cpu_cores: int
    cpu_threads: int
    is_hybrid_cpu: bool
    ram_mb: int
    on_battery: bool
    screen_width: int
    screen_height: int
    current_hz: int
    supported_hz: list[int] = field(default_factory=list)
    hdr_enabled: bool = False
    mpo_disabled: bool = False
    tdr_delay_sec: int = 2
    hags_enabled: bool = False
    game_dvr_enabled: bool = False
    gpus: list[GpuInfo] = field(default_factory=list)
    primary_gpu: GpuInfo | None = None
    sync_advice: SyncAdvice | None = None
    # v0.2.0 universal laptop extensions (all optional with safe defaults)
    pcore_affinity_hex: str = ""
    battery_percent: int | None = None
    power_saver_active: bool = False
    edid_range_hz: list[int] = field(default_factory=list)
    vrr_window_detected: bool = False
    windows_vrr_enabled: bool = False
    swap_effect_upgrade_enabled: bool = False
    auto_hdr_enabled: bool = False
    shadowplay_desktop_capture: bool = False
    storage_type: str = "Unknown"
    laptop_tier: str = "Unknown"

    @property
    def ram_gb(self) -> float:
        return round(self.ram_mb / 1024.0, 1)

    @property
    def is_hybrid_laptop(self) -> bool:
        has_igpu = any(not g.is_discrete for g in self.gpus)
        has_dgpu = any(g.is_discrete for g in self.gpus)
        return has_igpu and has_dgpu

    def anonymized_summary(self) -> dict[str, Any]:
        """Privacy-safe capability summary with zero personal paths, names, or serials."""
        gpu = self.primary_gpu
        vram_gb = round((gpu.vram_mb / 1024.0), 1) if gpu else 0.0
        vrr_txt = (
            f"{self.edid_range_hz[0]}-{self.edid_range_hz[1]}Hz (WinVRR={self.windows_vrr_enabled})"
            if len(self.edid_range_hz) == 2
            else f"Unknown/Fixed (WinVRR={self.windows_vrr_enabled})"
        )
        return {
            "tier": self.laptop_tier or classify_laptop_tier(self),
            "gpu_vendor": gpu.vendor if gpu else "Unknown",
            "is_rtx": bool(gpu.is_rtx) if gpu else False,
            "is_discrete": bool(gpu.is_discrete) if gpu else False,
            "vram_gb": vram_gb,
            "ram_gb": self.ram_gb,
            "screen_width": self.screen_width,
            "screen_height": self.screen_height,
            "current_hz": self.current_hz,
            "supported_hz": self.supported_hz,
            "vrr_range": vrr_txt,
            "hdr_enabled": self.hdr_enabled,
            "is_hybrid_cpu": self.is_hybrid_cpu,
            "is_hybrid_laptop": self.is_hybrid_laptop,
            "on_battery": self.on_battery,
            "storage_type": self.storage_type,
        }

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def classify_laptop_tier(profile: HardwareProfile) -> str:
    """Bucket any public laptop GPU/RAM into a vendor-neutral performance tier."""
    gpu = profile.primary_gpu
    if gpu is None:
        return "iGPU / Entry"
    vram_gb = gpu.vram_mb / 1024.0
    name_low = gpu.name.lower()
    if not gpu.is_discrete:
        if profile.ram_gb >= 15.0 and any(t in name_low for t in ("780m", "880m", "890m", "z1", "z2", "arc", "680m")):
            return "Handheld / Strong APU"
        return "iGPU / Entry"
    if vram_gb < 4.5:
        return "4GB Discrete"
    if vram_gb < 7.5:
        return "6GB Discrete"
    if vram_gb < 11.5:
        return "8-10GB Discrete"
    return "12GB+ Discrete"


def compute_sync_advice(
    current_hz: int,
    supported_hz: list[int] | None = None,
    vrr_active: bool = False,
    edid_range_hz: list[int] | None = None,
) -> SyncAdvice:
    """Compute exact integer-divisor refresh sync math (and VRR window cap) for smooth pacing."""
    cur = current_hz if current_hz > 0 else 60
    rates = sorted({int(r) for r in (supported_hz or [cur]) if 30 <= int(r) <= 500}) or [cur]
    if cur not in rates:
        rates.append(cur)
        rates.sort()

    has_60 = 60 in rates
    has_120 = 120 in rates
    has_240 = 240 in rates
    half_hz = cur // 2 if cur >= 96 and cur % 2 == 0 else 0

    if vrr_active and edid_range_hz and len(edid_range_hz) == 2 and edid_range_hz[1] >= 75:
        vmin, vmax = edid_range_hz[0], edid_range_hz[1]
        vrr_cap = max(48, min(cur, vmax) - 3)
        return SyncAdvice(
            is_exact_60_sync=(cur >= 60 and cur % 60 == 0),
            current_hz=cur,
            supported_hz=rates,
            best_target_fps=vrr_cap,
            best_refresh_hz=cur,
            vrr_active_hint=True,
            summary=(
                f"VRR WINDOW ({vmin}-{vmax}Hz, WinVRR ON): smooth anywhere inside range. "
                f"Cap at {vrr_cap} FPS (Hz-3) for max fluidity, OR 60/72 FPS for cool laptop thermals & 60 FPS recording "
                "(switch to 60/120Hz when recording if capture stutters)."
            ),
        )

    if cur >= 60 and cur % 60 == 0:
        div = cur // 60
        return SyncAdvice(
            is_exact_60_sync=True,
            current_hz=cur,
            supported_hz=rates,
            best_target_fps=60,
            best_refresh_hz=cur,
            vrr_active_hint=False,
            summary=(
                f"PERFECT SYNC: {cur}Hz divides evenly by 60 FPS ({div}:1). "
                "Use in-game VSync OFF + GPU driver V-Sync ON + ONE 60.00 FPS cap."
            ),
        )

    ratio = round(cur / 60.0, 2)
    options: list[str] = []
    if has_120:
        options.append("switch display to 120Hz (exact 2:1 for 60 FPS)")
    elif has_60:
        options.append("switch display to 60Hz (exact 1:1 for locked 60 FPS)")
    if has_240:
        options.append("use 240Hz (exact 4:1 for 60 FPS)")
    if 60 <= half_hz <= 120:
        options.append(f"stay at {cur}Hz and cap at {half_hz} FPS (exact 2:1)")
    alt = " OR ".join(options) if options else "enable VRR / G-SYNC / FreeSync if supported"
    best_hz = 120 if has_120 else (60 if has_60 else (240 if has_240 else cur))
    best_fps = 60 if (has_60 or has_120 or has_240) else (half_hz if 60 <= half_hz <= 120 else 60)
    return SyncAdvice(
        is_exact_60_sync=False,
        current_hz=cur,
        supported_hz=rates,
        best_target_fps=best_fps,
        best_refresh_hz=best_hz,
        vrr_active_hint=False,
        summary=(
            f"{cur}Hz / 60 FPS = {ratio} (uneven pulldown judder if VRR/G-SYNC is OFF). "
            f"Best fix: {alt}, or enable VRR/G-SYNC + driver V-Sync ON + ONE FPS cap."
        ),
    )


def parse_directx_global_settings(raw_value: str | None) -> dict[str, bool]:
    """Parse HKCU\\...\\DirectX\\UserGpuPreferences DirectXUserGlobalSettings string."""
    out = {
        "windows_vrr_enabled": False,
        "swap_effect_upgrade_enabled": False,
        "auto_hdr_enabled": False,
    }
    if not raw_value or not isinstance(raw_value, str):
        return out
    for part in raw_value.split(";"):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        kl = k.strip().lower()
        vl = v.strip()
        if kl == "vrroptimizeenable":
            out["windows_vrr_enabled"] = (vl == "1")
        elif kl == "swapeffectupgradeenable":
            out["swap_effect_upgrade_enabled"] = (vl == "1")
        elif kl == "autohdrenable":
            out["auto_hdr_enabled"] = (vl == "1")
    return out


def parse_edid_vrr_range(edid_bytes: bytes) -> list[int]:
    """Parse VESA EDID Descriptor Tag 0xFD (Display Range Limits) into [min_hz, max_hz] or []."""
    if not isinstance(edid_bytes, (bytes, bytearray)) or len(edid_bytes) < 128:
        return []
    if bytes(edid_bytes[0:8]) != b"\x00\xff\xff\xff\xff\xff\xff\x00":
        return []
    for offset in (54, 72, 90, 108):
        block = edid_bytes[offset : offset + 18]
        if len(block) < 18:
            continue
        if block[0] == 0 and block[1] == 0 and block[2] == 0 and block[3] == 0xFD:
            flags = int(block[4])
            v_min = int(block[5])
            v_max = int(block[6])
            # VESA E-EDID 1.4 Byte 4 bits 1..0: 0b10 => max+255, 0b11 => min+255 & max+255
            if flags & 0x02:
                v_max += 255
            if (flags & 0x03) == 0x03:
                v_min += 255
            if 24 <= v_min < v_max <= 600 and v_max >= 48:
                return [v_min, v_max]
    return []


def _classify_gpu(name: str) -> tuple[str, bool, bool]:
    low = name.lower()
    if "nvidia" in low or "geforce" in low or "rtx" in low or "gtx" in low:
        vendor = "NVIDIA"
        is_rtx = "rtx" in low
        is_discrete = True
    elif "radeon" in low or "amd" in low:
        vendor = "AMD"
        is_rtx = False
        has_disc_tag = any(tag in low for tag in ("rx ", "r9 ", "r7 ", "hd ", "pro w", "radeon 6", "radeon 7"))
        is_apu_tag = any(tag in low for tag in ("radeon(tm) graphics", "780m", "880m", "890m", "680m", "vega", "graphics"))
        is_discrete = has_disc_tag and not ("radeon(tm) graphics" in low or ("vega" in low and "rx " not in low))
        if not has_disc_tag and is_apu_tag:
            is_discrete = False
    elif "intel" in low:
        vendor = "Intel"
        is_rtx = False
        is_discrete = any(tag in low for tag in ("arc a", "arc b", "alchemist", "battlemage"))
    else:
        vendor = "Unknown"
        is_rtx = False
        is_discrete = False
    return vendor, is_rtx, is_discrete


def _read_reg_value(hive: int, path: str, name: str) -> Any:
    if winreg is None:
        return None
    try:
        with winreg.OpenKey(hive, path, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, name)
            return val
    except OSError:
        return None


def _detect_gpus() -> list[GpuInfo]:
    if winreg is None:
        return []
    gpus: list[GpuInfo] = []
    class_path = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, class_path, 0, winreg.KEY_READ) as root:
            for idx in range(32):
                try:
                    sub = winreg.EnumKey(root, idx)
                except OSError:
                    break
                if len(sub) != 4 or not sub.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root, sub, 0, winreg.KEY_READ) as sk:
                        name, _ = winreg.QueryValueEx(sk, "DriverDesc")
                        try:
                            drv, _ = winreg.QueryValueEx(sk, "DriverVersion")
                        except OSError:
                            drv = ""
                        mem_bytes = 0
                        for val_name in ("HardwareInformation.qwMemorySize", "HardwareInformation.MemorySize"):
                            try:
                                raw, _ = winreg.QueryValueEx(sk, val_name)
                                if isinstance(raw, int) and raw > 0:
                                    mem_bytes = raw
                                    break
                                if isinstance(raw, (bytes, bytearray)) and len(raw) in (4, 8):
                                    mem_bytes = int.from_bytes(raw, "little")
                                    if mem_bytes > 0:
                                        break
                            except OSError:
                                pass
                        vendor, is_rtx, is_discrete = _classify_gpu(str(name))
                        gpus.append(
                            GpuInfo(
                                name=str(name),
                                vram_mb=int(mem_bytes // (1024 * 1024)),
                                vendor=vendor,
                                is_rtx=is_rtx,
                                is_discrete=is_discrete,
                                driver_version=str(drv),
                            )
                        )
                except OSError:
                    continue
    except OSError:
        pass
    gpus.sort(key=lambda g: (1 if g.is_discrete else 0, g.vram_mb), reverse=True)
    return gpus


class _DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmPositionX", wintypes.LONG),
        ("dmPositionY", wintypes.LONG),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", ctypes.c_short),
        ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short),
        ("dmTTOption", ctypes.c_short),
        ("dmCollate", ctypes.c_short),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


def _detect_display() -> tuple[int, int, int, list[int]]:
    if sys.platform != "win32":
        return 1920, 1080, 60, [60]
    try:
        user32 = ctypes.windll.user32
        dm = _DEVMODEW()
        dm.dmSize = ctypes.sizeof(_DEVMODEW)
        ENUM_CURRENT_SETTINGS = 0xFFFFFFFF
        if not user32.EnumDisplaySettingsW(None, ENUM_CURRENT_SETTINGS, ctypes.byref(dm)):
            return 1920, 1080, 60, [60]
        w, h, cur_hz = int(dm.dmPelsWidth), int(dm.dmPelsHeight), int(dm.dmDisplayFrequency or 60)
        rates: set[int] = set()
        idx = 0
        while True:
            m = _DEVMODEW()
            m.dmSize = ctypes.sizeof(_DEVMODEW)
            if not user32.EnumDisplaySettingsW(None, idx, ctypes.byref(m)):
                break
            if int(m.dmPelsWidth) == w and int(m.dmPelsHeight) == h and 30 <= int(m.dmDisplayFrequency) <= 500:
                rates.add(int(m.dmDisplayFrequency))
            idx += 1
        return w, h, cur_hz, sorted(rates) or [cur_hz]
    except Exception:
        return 1920, 1080, 60, [60]


def _detect_edid_vrr_range() -> list[int]:
    """Read cached monitor EDID blobs from Windows Registry and return the best 0xFD Hz range."""
    if winreg is None:
        return []
    base = r"SYSTEM\CurrentControlSet\Enum\DISPLAY"
    best: list[int] = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base, 0, winreg.KEY_READ) as disp_key:
            for i in range(64):
                try:
                    sub = winreg.EnumKey(disp_key, i)
                except OSError:
                    break
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f"{base}\\{sub}", 0, winreg.KEY_READ) as dev_key:
                        for j in range(16):
                            try:
                                inst = winreg.EnumKey(dev_key, j)
                            except OSError:
                                break
                            blob = _read_reg_value(
                                winreg.HKEY_LOCAL_MACHINE,
                                f"{base}\\{sub}\\{inst}\\Device Parameters",
                                "EDID",
                            )
                            if isinstance(blob, (bytes, bytearray)):
                                rng = parse_edid_vrr_range(bytes(blob))
                                if rng and (not best or rng[1] > best[1]):
                                    best = rng
                except OSError:
                    continue
    except OSError:
        pass
    return best


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", wintypes.BYTE),
        ("BatteryFlag", wintypes.BYTE),
        ("BatteryLifePercent", wintypes.BYTE),
        ("SystemStatusFlag", wintypes.BYTE),
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]


def _detect_ram_and_power() -> tuple[int, bool, int | None, bool]:
    if sys.platform != "win32":
        return 16384, False, None, False
    ram_mb = 0
    on_battery = False
    bat_pct: int | None = None
    power_saver = False
    try:
        ms = _MEMORYSTATUSEX()
        ms.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            ram_mb = int(ms.ullTotalPhys // (1024 * 1024))
    except Exception:
        pass
    try:
        ps = _SYSTEM_POWER_STATUS()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(ps)):
            on_battery = ps.ACLineStatus == 0
            if 0 <= int(ps.BatteryLifePercent) <= 100:
                bat_pct = int(ps.BatteryLifePercent)
            power_saver = ps.SystemStatusFlag == 1
    except Exception:
        pass
    return ram_mb, on_battery, bat_pct, power_saver


def _detect_cpu_name() -> str:
    val = _read_reg_value(
        winreg.HKEY_LOCAL_MACHINE if winreg else 0,
        r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
        "ProcessorNameString",
    )
    if val:
        return str(val).strip()
    return platform.processor() or "Unknown CPU"


def _detect_cpu_topology() -> tuple[int, int, bool, str]:
    """Zero-subprocess Win32 topology scan: (physical_cores, threads, is_hybrid, pcore_affinity_hex)."""
    threads = os.cpu_count() or 4
    fallback_cores = max(1, threads // 2) if threads >= 4 else threads
    if sys.platform != "win32":
        return fallback_cores, threads, False, ""
    try:
        k32 = ctypes.windll.kernel32
        length = wintypes.DWORD(0)
        k32.GetLogicalProcessorInformationEx(0, None, ctypes.byref(length))
        if length.value == 0:
            return fallback_cores, threads, False, ""
        buf = ctypes.create_string_buffer(length.value)
        if not k32.GetLogicalProcessorInformationEx(0, buf, ctypes.byref(length)):
            return fallback_cores, threads, False, ""
        raw = buf.raw
        offset = 0
        core_count = 0
        cores_info: list[tuple[int, int]] = []
        ptr_size = ctypes.sizeof(ctypes.c_void_p)
        mask_size = 8 if ptr_size == 8 else 4
        while offset + 32 <= len(raw):
            rel = int.from_bytes(raw[offset : offset + 4], "little")
            size = int.from_bytes(raw[offset + 4 : offset + 8], "little")
            if size <= 0 or offset + size > len(raw):
                break
            if rel == 0:
                core_count += 1
                eff_class = int(raw[offset + 9])
                group_count = int.from_bytes(raw[offset + 30 : offset + 32], "little")
                g0_mask = 0
                if group_count >= 1 and offset + 32 + mask_size + 2 <= offset + size:
                    mask_val = int.from_bytes(raw[offset + 32 : offset + 32 + mask_size], "little")
                    grp = int.from_bytes(raw[offset + 32 + mask_size : offset + 32 + mask_size + 2], "little")
                    if grp == 0:
                        g0_mask = mask_val
                cores_info.append((eff_class, g0_mask))
            offset += size

        if core_count <= 0:
            return fallback_cores, threads, False, ""
        eff_classes = {ec for ec, _ in cores_info}
        is_hybrid = len(eff_classes) > 1
        pcore_hex = ""
        if is_hybrid:
            max_eff = max(eff_classes)
            combined = 0
            for ec, m in cores_info:
                if ec == max_eff:
                    combined |= m
            if combined > 0:
                pcore_hex = format(combined, "X")
        return core_count, threads, is_hybrid, pcore_hex
    except Exception:
        return fallback_cores, threads, False, ""


class _STORAGE_PROPERTY_QUERY(ctypes.Structure):
    _fields_ = [
        ("PropertyId", wintypes.DWORD),
        ("QueryType", wintypes.DWORD),
        ("AdditionalParameters", ctypes.c_ubyte * 1),
    ]


class _DEVICE_SEEK_PENALTY_DESCRIPTOR(ctypes.Structure):
    _fields_ = [
        ("Version", wintypes.DWORD),
        ("Size", wintypes.DWORD),
        ("IncursSeekPenalty", wintypes.BOOL),
    ]


def detect_storage_type(target_path: str | None = None) -> str:
    """Non-admin SSD vs HDD probe via IOCTL_STORAGE_QUERY_PROPERTY (StorageDeviceSeekPenaltyProperty)."""
    if sys.platform != "win32":
        return "Unknown"
    drive = "C:"
    if target_path and len(target_path) >= 2 and target_path[1] == ":" and target_path[0].isalpha():
        drive = target_path[:2].upper()
    vol_path = f"\\\\.\\{drive}"
    FILE_SHARE_READ = 0x00000001
    FILE_SHARE_WRITE = 0x00000002
    OPEN_EXISTING = 3
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    IOCTL_STORAGE_QUERY_PROPERTY = 0x002D1400

    k32 = ctypes.windll.kernel32
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    handle = k32.CreateFileW(vol_path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
    if not handle or handle == INVALID_HANDLE_VALUE:
        return "Unknown"
    try:
        query = _STORAGE_PROPERTY_QUERY()
        query.PropertyId = 7  # StorageDeviceSeekPenaltyProperty
        query.QueryType = 0   # PropertyStandardQuery
        out_buf = _DEVICE_SEEK_PENALTY_DESCRIPTOR()
        returned = wintypes.DWORD(0)
        ok = k32.DeviceIoControl(
            handle,
            IOCTL_STORAGE_QUERY_PROPERTY,
            ctypes.byref(query),
            ctypes.sizeof(query),
            ctypes.byref(out_buf),
            ctypes.sizeof(out_buf),
            ctypes.byref(returned),
            None,
        )
        if not ok:
            return "Unknown"
        return "HDD" if bool(out_buf.IncursSeekPenalty) else "SSD"
    except Exception:
        return "Unknown"
    finally:
        k32.CloseHandle(handle)


def _detect_hdr_enabled() -> bool:
    if winreg is None:
        return False
    base = r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers\MonitorDataStore"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base, 0, winreg.KEY_READ) as root:
            for i in range(32):
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                val = _read_reg_value(winreg.HKEY_LOCAL_MACHINE, base + "\\" + sub, "HDREnabled")
                if val == 1:
                    return True
    except OSError:
        pass
    return False


def _detect_shadowplay_desktop_capture() -> bool:
    if winreg is None:
        return False
    val = _read_reg_value(
        winreg.HKEY_CURRENT_USER,
        r"SOFTWARE\NVIDIA Corporation\Global\ShadowPlay\NVSPCAPS",
        "DwmDvrEnabledV1",
    )
    if isinstance(val, int):
        return val == 1
    if isinstance(val, (bytes, bytearray)) and len(val) >= 1:
        return val[0] == 1
    return False


def scan_hardware(storage_probe_path: str | None = None) -> HardwareProfile:
    """Perform a full read-only hardware, display/VRR, SSD, power, and OS stability audit."""
    gpus = _detect_gpus()
    w, h, cur_hz, sup_hz = _detect_display()
    ram_mb, on_battery, bat_pct, power_saver = _detect_ram_and_power()
    cpu_name = _detect_cpu_name()
    cores, threads, is_hybrid_cpu, pcore_hex = _detect_cpu_topology()
    edid_rng = _detect_edid_vrr_range()

    dx_global_raw = (
        _read_reg_value(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\DirectX\UserGpuPreferences", "DirectXUserGlobalSettings")
        if winreg
        else None
    )
    dx_flags = parse_directx_global_settings(str(dx_global_raw) if dx_global_raw else None)

    mpo_val = _read_reg_value(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\Dwm", "OverlayTestMode") if winreg else None
    tdr_val = _read_reg_value(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "TdrDelay") if winreg else None
    hags_val = _read_reg_value(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "HwSchMode") if winreg else None
    dvr_val = _read_reg_value(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled") if winreg else None

    vrr_window = len(edid_rng) == 2 and edid_rng[1] >= 75 and (edid_rng[1] - edid_rng[0]) >= 20
    vrr_active = vrr_window and dx_flags["windows_vrr_enabled"]

    profile = HardwareProfile(
        os_name=f"{platform.system()} {platform.release()} ({platform.version()})",
        cpu_name=cpu_name,
        cpu_cores=cores,
        cpu_threads=threads,
        is_hybrid_cpu=is_hybrid_cpu,
        ram_mb=ram_mb,
        on_battery=on_battery,
        screen_width=w,
        screen_height=h,
        current_hz=cur_hz,
        supported_hz=sup_hz,
        hdr_enabled=_detect_hdr_enabled(),
        mpo_disabled=(mpo_val == 5),
        tdr_delay_sec=int(tdr_val) if isinstance(tdr_val, int) else 2,
        hags_enabled=(hags_val == 2),
        game_dvr_enabled=(dvr_val == 1) if isinstance(dvr_val, int) else False,
        gpus=gpus,
        primary_gpu=gpus[0] if gpus else None,
        sync_advice=compute_sync_advice(cur_hz, sup_hz, vrr_active=vrr_active, edid_range_hz=edid_rng),
        pcore_affinity_hex=pcore_hex,
        battery_percent=bat_pct,
        power_saver_active=power_saver,
        edid_range_hz=edid_rng,
        vrr_window_detected=vrr_window,
        windows_vrr_enabled=dx_flags["windows_vrr_enabled"],
        swap_effect_upgrade_enabled=dx_flags["swap_effect_upgrade_enabled"],
        auto_hdr_enabled=dx_flags["auto_hdr_enabled"],
        shadowplay_desktop_capture=_detect_shadowplay_desktop_capture(),
        storage_type=detect_storage_type(storage_probe_path),
    )
    profile.laptop_tier = classify_laptop_tier(profile)
    return profile


def format_hardware_json(profile: HardwareProfile) -> str:
    return json.dumps(profile.to_dict(), indent=2)
