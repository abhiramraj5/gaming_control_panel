"""Post-gaming laptop health & session review (RAM, VRAM, thermals, SSD space, battery & trends)."""

from __future__ import annotations

import shutil
from typing import Any

from .hardware import HardwareProfile
from .history import analyze_game_trends
from .vendors import detect_nvidia_smi


def _thermal_grade(temp_c: int | None) -> tuple[str, str]:
    if temp_c is None:
        return "Unknown", "No GPU temp sensor readout available (non-NVIDIA or driver inactive)."
    if temp_c < 72:
        return "Cool", "Excellent thermal headroom for long-term laptop silicon & fan longevity."
    if temp_c < 82:
        return "Normal", "Healthy gaming temperature. Keep rear vents clear."
    if temp_c < 86:
        return "Warm", "Watch temperatures during long sessions; consider a stand or 60/72 FPS cap."
    return "Hot (Action Recommended)", "Sustained >=86 C increases throttling & wear — cap FPS to 60/72, lift rear chassis, clean vents, or lower Volumetrics/SSR."


def build_post_game_report(
    hw: HardwareProfile,
    game_name: str = "Control",
    ram_free_mb: int | None = None,
    drive_path: str = "C:\\",
    user_feedback: dict[str, Any] | None = None,
    history_path=None,
) -> dict[str, Any]:
    """Generate a concise post-gaming laptop health & smoothness improvement report."""
    smi = detect_nvidia_smi()
    temp_c = int(smi["temp_c"]) if smi.get("available") else None
    t_grade, t_tip = _thermal_grade(temp_c)

    try:
        usage = shutil.disk_usage(drive_path)
        free_gb = round(usage.free / (1024**3), 1)
        total_gb = round(usage.total / (1024**3), 1)
        free_pct = round((usage.free / usage.total) * 100.0, 1) if usage.total else 0.0
    except OSError:
        free_gb, total_gb, free_pct = 0.0, 0.0, 0.0

    # Available physical RAM readout on Windows via GlobalMemoryStatusEx (fallback None)
    avail_ram_mb = ram_free_mb
    if avail_ram_mb is None:
        try:
            import ctypes
            from ctypes import wintypes

            class _MS(ctypes.Structure):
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

            ms = _MS()
            ms.dwLength = ctypes.sizeof(_MS)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                avail_ram_mb = int(ms.ullAvailPhys // (1024 * 1024))
        except Exception:
            pass

    actions: list[str] = []
    if free_pct > 0 and free_pct < 15.0:
        actions.append(f"Disk space is low ({free_gb} GB / {free_pct}% free). Keep >=15-20% free on SSDs for wear-leveling and DX12 shader caches.")
    if smi.get("available") and int(smi.get("vram_used_mb", 0)) > 1500:
        actions.append(f"VRAM still holds {smi['vram_used_mb']} MB after gaming — verify local AI models or heavy browsers are unloaded before your next game.")
    if avail_ram_mb is not None and avail_ram_mb < 2500:
        actions.append(f"Only ~{avail_ram_mb} MB RAM currently free — close idle browser tabs/launchers or use --boost-scan.")
    if hw.on_battery:
        actions.append("Laptop is currently on BATTERY — switch back to Work/Battery mode (60 Hz + Balanced) to extend charge life.")
    if temp_c is not None and temp_c >= 82:
        actions.append(t_tip)

    fb = user_feedback or {}
    if fb.get("stuttered"):
        actions.append("You reported stutters: check PresentMon CSV (--telemetry), verify SSD drive, single overlay, and exact Hz divisor (60/120 Hz or 72 FPS on 144 Hz).")
    if fb.get("crashed"):
        actions.append("You reported a crash: run --diagnose '<symptom>' or --telemetry on the game's newest .log/.dmp.")
    if fb.get("hot_or_loud"):
        actions.append("You reported heat/fan noise: lower Volumetrics/SSR by 1 step, enable a cool 60 FPS cap, and keep vents elevated.")

    trends = analyze_game_trends(game_name, path=history_path)
    if trends.get("alerts"):
        actions.extend(trends["alerts"])

    if not actions:
        actions.append("Laptop health looks great! Ready for your next Gaming session or switch to Work mode (--usage work).")

    return {
        "game": game_name,
        "thermal_health": {"gpu_temp_c": temp_c, "grade": t_grade, "advice": t_tip},
        "memory_health": {
            "ram_total_gb": hw.ram_gb,
            "ram_free_mb": avail_ram_mb,
            "vram_used_mb": smi.get("vram_used_mb") if smi.get("available") else None,
            "vram_total_mb": smi.get("vram_total_mb") if smi.get("available") else None,
        },
        "storage_health": {"drive": drive_path, "free_gb": free_gb, "total_gb": total_gb, "free_pct": free_pct},
        "power_health": {"on_battery": hw.on_battery, "battery_percent": hw.battery_percent},
        "history_trends": trends,
        "next_actions": actions,
    }
