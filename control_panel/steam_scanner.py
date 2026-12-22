"""Layer 1: Read-only Steam library & custom-folder engine/config/crash/hook scanner."""

from __future__ import annotations

import pathlib
import re
import sys
from dataclasses import asdict, dataclass, field
from typing import Any

from .hardware import detect_storage_type

if sys.platform == "win32":
    import winreg
else:
    winreg = None  # type: ignore[assignment]

_WATCHED_WRAPPER_DLLS = {
    "d3d8.dll",
    "d3d9.dll",
    "d3d11.dll",
    "dxgi.dll",
    "dinput8.dll",
    "iphlpapi.dll",
    "version.dll",
    "winmm.dll",
    "xinput1_3.dll",
    "xinput1_4.dll",
}


@dataclass
class InstalledGame:
    app_id: str
    name: str
    install_dir: str
    engine: str
    executables: list[str] = field(default_factory=list)
    config_files: list[str] = field(default_factory=list)
    log_files: list[str] = field(default_factory=list)
    crash_files: list[str] = field(default_factory=list)
    has_pool_guard: bool = False
    storage_type: str = "Unknown"
    extra_wrappers: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_vdf_library_paths(vdf_text: str) -> list[pathlib.Path]:
    """Extract all Steam library root paths from libraryfolders.vdf text."""
    paths: list[pathlib.Path] = []
    for match in re.finditer(r'"path"\s+"((?:\\.|[^"\\])*)"', vdf_text):
        raw = match.group(1).replace(r"\\", "\\").replace(r'\"', '"')
        p = pathlib.Path(raw)
        if p not in paths:
            paths.append(p)
    return paths


def parse_acf_manifest(acf_text: str) -> dict[str, str]:
    """Extract top-level string key/value pairs from a Steam appmanifest_*.acf file."""
    out: dict[str, str] = {}
    for key in ("appid", "name", "installdir", "buildid", "SizeOnDisk"):
        m = re.search(rf'"{key}"\s+"((?:\\.|[^"\\])*)"', acf_text)
        if m:
            out[key] = m.group(1).replace(r"\\", "\\").replace(r'\"', '"')
    return out


def find_steam_root() -> pathlib.Path | None:
    if winreg is not None:
        for hive, subkey, valname in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ) as k:
                    val, _ = winreg.QueryValueEx(k, valname)
                    p = pathlib.Path(str(val))
                    if p.exists():
                        return p
            except OSError:
                continue
    default = pathlib.Path(r"C:\Program Files (x86)\Steam")
    return default if default.exists() else None


def detect_engine(game_dir: pathlib.Path) -> str:
    """Identify game engine family safely via top-level / shallow folder markers."""
    try:
        names = {p.name.lower() for p in game_dir.iterdir()}
    except OSError:
        return "Unknown"
    if any(n.startswith("renderer_rmdwin") or n.startswith("rl_rmdwin") for n in names):
        return "Northlight (Remedy)"
    if (game_dir / "BmGame").exists():
        return "Unreal Engine 3 (Rocksteady)"
    if (game_dir / "Engine" / "Binaries").exists():
        return "Unreal Engine 4/5"
    if any(n.endswith("_data") for n in names) or "unityplayer.dll" in names:
        return "Unity"
    if any(n.endswith(".pck") for n in names) and any("godot" in n for n in names):
        return "Godot"
    if any(n.startswith("re_chunk_000.pak") for n in names):
        return "RE Engine"
    if (game_dir / "LocalDownloadDataPC").exists() or ("oo2core_7_win64.dll" in names and "decima" in str(game_dir).lower()):
        return "Decima"
    if (game_dir / "bin" / "x64_dx12").exists() or (game_dir / "content" / "content0").exists():
        return "REDengine"
    if "madmax.exe" in names or (game_dir / "archives_win64").exists():
        return "Apex (Avalanche)"
    if "sdhdship.exe" in names:
        return "UFG Engine (SDDE)"
    if (game_dir / "game" / "bin" / "win64").exists() or "tier0.dll" in names or "vstdlib.dll" in names:
        return "Source / Source 2"
    return "Generic / Unknown"


def inspect_game_folder(
    app_id: str,
    name: str,
    game_dir: pathlib.Path,
    storage_cache: dict[str, str] | None = None,
) -> InstalledGame:
    exes: list[str] = []
    configs: list[str] = []
    logs: list[str] = []
    crashes: list[str] = []
    wrappers: list[str] = []
    has_pool_guard = False

    dir_str = str(game_dir)
    drive_key = dir_str[:2].upper() if len(dir_str) >= 2 and dir_str[1] == ":" else "C:"
    if storage_cache is not None and drive_key in storage_cache:
        storage_type = storage_cache[drive_key]
    else:
        storage_type = detect_storage_type(dir_str) if game_dir.exists() else "Unknown"
        if storage_cache is not None:
            storage_cache[drive_key] = storage_type

    if game_dir.exists():
        try:
            for item in sorted(game_dir.iterdir()):
                low = item.name.lower()
                if item.is_file():
                    if low.endswith(".exe"):
                        exes.append(item.name)
                    elif low in ("renderer.ini", "settings.cfg", "controltexturepoolguard.ini", "displaysettings.xml") or low.endswith(".ini"):
                        configs.append(item.name)
                    elif low.endswith(".log") or "autoreportdump" in low:
                        logs.append(item.name)
                    elif low.endswith(".dmp"):
                        crashes.append(item.name)
                    if low in _WATCHED_WRAPPER_DLLS or low == "reshade.log":
                        wrappers.append(item.name)
                    if low == "iphlpapi.dll":
                        try:
                            has_pool_guard = b"ControlTexturePoolGuard" in item.read_bytes()
                        except OSError:
                            pass
        except OSError:
            pass

        # Shallow check for common Log / Win32 wrapper subfolders without deep crawling
        for sub in ("BmGame/Logs", "Logs", "logs", "Binaries/Win32", "bin/x64"):
            sub_p = game_dir / sub
            if sub_p.exists() and sub_p.is_dir():
                try:
                    for item in sorted(sub_p.iterdir()):
                        if item.is_file():
                            low = item.name.lower()
                            if "autoreportdump" in low or low.endswith(".dmp"):
                                crashes.append(f"{sub}/{item.name}")
                            elif low.endswith(".log"):
                                logs.append(f"{sub}/{item.name}")
                            elif low in _WATCHED_WRAPPER_DLLS:
                                wrappers.append(f"{sub}/{item.name}")
                except OSError:
                    pass

    return InstalledGame(
        app_id=app_id,
        name=name,
        install_dir=dir_str,
        engine=detect_engine(game_dir),
        executables=exes[:12],
        config_files=configs[:12],
        log_files=logs[:12],
        crash_files=crashes[:12],
        has_pool_guard=has_pool_guard,
        storage_type=storage_type,
        extra_wrappers=wrappers[:12],
    )


def inspect_custom_folder(folder_path: str | pathlib.Path) -> InstalledGame:
    """Scan any user-supplied game folder (Epic, GOG, standalone, or Steam)."""
    p = pathlib.Path(folder_path)
    return inspect_game_folder(app_id="custom", name=p.name or "Custom Game", game_dir=p)


def scan_steam_library(steam_root: pathlib.Path | None = None) -> list[InstalledGame]:
    """Enumerate installed Steam games cleanly from libraryfolders.vdf and appmanifest_*.acf."""
    root = steam_root or find_steam_root()
    if root is None or not root.exists():
        return []

    libs = [root]
    vdf_file = root / "steamapps" / "libraryfolders.vdf"
    if vdf_file.exists():
        try:
            for extra in parse_vdf_library_paths(vdf_file.read_text(encoding="utf-8", errors="ignore")):
                if extra not in libs and extra.exists():
                    libs.append(extra)
        except OSError:
            pass

    games: list[InstalledGame] = []
    seen_ids: set[str] = set()
    storage_cache: dict[str, str] = {}
    for lib in libs:
        sa = lib / "steamapps"
        if not sa.exists():
            continue
        for acf in sorted(sa.glob("appmanifest_*.acf")):
            try:
                meta = parse_acf_manifest(acf.read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                continue
            app_id = meta.get("appid", "")
            name = meta.get("name", "")
            install_name = meta.get("installdir", "")
            if not app_id or not install_name or app_id in seen_ids:
                continue
            if "redistributables" in name.lower() or "steamworks" in name.lower():
                continue
            seen_ids.add(app_id)
            games.append(inspect_game_folder(app_id, name or install_name, sa / "common" / install_name, storage_cache=storage_cache))

    games.sort(key=lambda g: g.name.lower())
    return games
