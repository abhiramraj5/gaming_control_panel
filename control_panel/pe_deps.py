"""Pure-stdlib Windows PE32 / PE32+ binary & DLL import inspector.

Reads:
- Machine architecture (x86 0x014C vs x64 0x8664)
- LARGE_ADDRESS_AWARE (4 GB flag for 32-bit executables)
- PE linker timestamp year (rough build era hint)
- Import Table (IMAGE_DIRECTORY_ENTRY_IMPORT) + Delay-Load Import Table
- Resolves DLLs across game_dir, exe_dir, System32 (x64) / SysWOW64 (x86), WinSxS
- Ignores Windows 10/11 virtual API-Set contracts (api-ms-win-*, ext-ms-win-*)
- Detects 32-bit / 64-bit DLL mismatch (0xC000007B root cause!)
"""

from __future__ import annotations

import datetime
import os
from pathlib import Path
import struct
from typing import Any

IMAGE_FILE_LARGE_ADDRESS_AWARE = 0x0020
MACHINE_X86 = 0x014C
MACHINE_X64 = 0x8664

_VIRTUAL_PREFIXES = ("api-ms-win-", "ext-ms-win-")
_WIN_CORE_DLLS = {
    "kernel32.dll", "user32.dll", "gdi32.dll", "advapi32.dll", "shell32.dll",
    "ole32.dll", "oleaut32.dll", "ws2_32.dll", "winmm.dll", "imm32.dll",
    "version.dll", "comctl32.dll", "comdlg32.dll", "ntdll.dll", "shlwapi.dll",
    "crypt32.dll", "secur32.dll", "rpcrt4.dll", "setupapi.dll", "cfgmgr32.dll",
    "psapi.dll", "bcrypt.dll", "ucrtbase.dll", "msvcrt.dll",
}


def _read_cstr(data: bytes, off: int, max_len: int = 256) -> str:
    if off < 0 or off >= len(data):
        return ""
    end = data.find(b"\x00", off, min(len(data), off + max_len))
    if end == -1:
        end = min(len(data), off + max_len)
    return data[off:end].decode("ascii", errors="ignore").strip()


def _rva_to_off(rva: int, sections: list[tuple[int, int, int, int]]) -> int | None:
    for vaddr, vsize, raw_ptr, raw_size in sections:
        span = max(vsize, raw_size)
        if vaddr <= rva < vaddr + span:
            delta = rva - vaddr
            if delta < raw_size or raw_size == 0:
                return raw_ptr + delta
    return None


def _pe_machine(path: Path) -> int | None:
    try:
        with path.open("rb") as fh:
            mz = fh.read(64)
            if len(mz) < 64 or mz[:2] != b"MZ":
                return None
            pe_off = struct.unpack_from("<I", mz, 0x3C)[0]
            fh.seek(pe_off)
            sig = fh.read(6)
            if len(sig) < 6 or sig[:4] != b"PE\x00\x00":
                return None
            return int(struct.unpack_from("<H", sig, 4)[0])
    except OSError:
        return None


def parse_pe_info(exe_path: str | Path, max_bytes: int = 64 * 1024 * 1024) -> dict[str, Any]:
    """Parse PE header metadata and imported DLL names safely."""
    p = Path(exe_path)
    if not p.is_file():
        return {"ok": False, "error": f"File not found: {p}"}
    try:
        size = p.stat().st_size
        with p.open("rb") as fh:
            # Cap full read to avoid huge binaries blowing RAM (headers + imports are usually early/small).
            data = fh.read(min(size, max_bytes))
    except OSError as exc:
        return {"ok": False, "error": str(exc)}

    if len(data) < 64 or data[:2] != b"MZ":
        return {"ok": False, "error": "Not a valid Windows MZ/PE binary."}
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    if pe_off + 24 > len(data) or data[pe_off : pe_off + 4] != b"PE\x00\x00":
        return {"ok": False, "error": "Missing PE signature."}

    machine, num_sections, timestamp, _, _, opt_size, characteristics = struct.unpack_from("<HHIIIHH", data, pe_off + 4)
    is_64 = machine == MACHINE_X64
    is_32 = machine == MACHINE_X86
    laa = bool(characteristics & IMAGE_FILE_LARGE_ADDRESS_AWARE)

    build_year: int | None = None
    if 946684800 <= timestamp <= 2147483647:  # 2000-01-01 .. 2038
        try:
            build_year = datetime.datetime.fromtimestamp(timestamp, tz=datetime.timezone.utc).year
        except (OSError, ValueError):
            build_year = None

    opt_off = pe_off + 24
    if opt_off + 2 > len(data):
        return {"ok": False, "error": "Truncated PE optional header."}
    magic = struct.unpack_from("<H", data, opt_off)[0]
    if magic == 0x20B:  # PE32+
        dd_off = opt_off + 112
        num_dd_off = opt_off + 108
    elif magic == 0x10B:  # PE32
        dd_off = opt_off + 96
        num_dd_off = opt_off + 92
    else:
        return {"ok": False, "error": f"Unknown PE optional header magic: 0x{magic:X}"}

    num_dd = struct.unpack_from("<I", data, num_dd_off)[0] if num_dd_off + 4 <= len(data) else 0
    sec_off = opt_off + opt_size
    sections: list[tuple[int, int, int, int]] = []
    for i in range(min(num_sections, 96)):
        soff = sec_off + i * 40
        if soff + 40 > len(data):
            break
        vsize, vaddr, raw_size, raw_ptr = struct.unpack_from("<IIII", data, soff + 8)
        sections.append((vaddr, vsize, raw_ptr, raw_size))

    imports: list[str] = []
    seen: set[str] = set()

    def _add_dll(name: str) -> None:
        nl = name.lower()
        if nl and nl.endswith(".dll") and nl not in seen and len(imports) < 256:
            seen.add(nl)
            imports.append(name)

    # Standard Import Directory (index 1)
    if num_dd > 1 and dd_off + 16 <= len(data):
        imp_rva, _ = struct.unpack_from("<II", data, dd_off + 8)
        if imp_rva:
            off = _rva_to_off(imp_rva, sections)
            if off is not None:
                for i in range(256):
                    entry_off = off + i * 20
                    if entry_off + 20 > len(data):
                        break
                    ilt_rva, _, _, name_rva, iat_rva = struct.unpack_from("<IIIII", data, entry_off)
                    if not (ilt_rva or name_rva or iat_rva):
                        break
                    n_off = _rva_to_off(name_rva, sections)
                    if n_off is not None:
                        _add_dll(_read_cstr(data, n_off))

    # Delay-Load Import Directory (index 13)
    if num_dd > 13 and dd_off + 14 * 8 <= len(data):
        d_rva, _ = struct.unpack_from("<II", data, dd_off + 13 * 8)
        if d_rva:
            off = _rva_to_off(d_rva, sections)
            if off is not None:
                for i in range(128):
                    entry_off = off + i * 32
                    if entry_off + 32 > len(data):
                        break
                    attrs, name_rva = struct.unpack_from("<II", data, entry_off)
                    if not name_rva:
                        break
                    if attrs & 1:  # RVA-based delay import descriptor
                        n_off = _rva_to_off(name_rva, sections)
                        if n_off is not None:
                            _add_dll(_read_cstr(data, n_off))

    return {
        "ok": True,
        "path": str(p),
        "machine": machine,
        "is_64bit": is_64,
        "is_32bit": is_32,
        "large_address_aware": laa,
        "build_year_hint": build_year,
        "imported_dlls": imports,
        "truncated_read": size > max_bytes,
    }


def _scan_winsxs_crt_prefixes() -> set[str]:
    found: set[str] = set()
    win_dir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    winsxs = win_dir / "WinSxS"
    if not winsxs.is_dir():
        return found
    try:
        for entry in winsxs.iterdir():
            low = entry.name.lower()
            if "microsoft.vc80.crt" in low or "microsoft.vc90.crt" in low:
                found.add(low)
    except OSError:
        pass
    return found


def resolve_pe_dependencies(
    exe_path: str | Path,
    game_dir: str | Path | None = None,
    extra_search_dirs: list[Path] | None = None,
) -> dict[str, Any]:
    """Check whether imported DLLs exist with matching PE bitness."""
    info = parse_pe_info(exe_path)
    if not info.get("ok"):
        return info

    exe_p = Path(exe_path).resolve()
    root = Path(game_dir).resolve() if game_dir else exe_p.parent
    is_64 = bool(info["is_64bit"])
    expected_machine = MACHINE_X64 if is_64 else MACHINE_X86

    win_dir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    sys_dir = win_dir / ("System32" if is_64 else "SysWOW64")
    search_dirs: list[Path] = [exe_p.parent]
    if root != exe_p.parent:
        search_dirs.append(root)
    if extra_search_dirs:
        search_dirs.extend(extra_search_dirs)

    winsxs_hits = _scan_winsxs_crt_prefixes() if os.name == "nt" else set()
    sxs_arch = "amd64" if is_64 else "x86"

    missing: list[str] = []
    mismatched: list[dict[str, str]] = []
    resolved_local: list[str] = []
    virtual_skipped = 0

    for dll in info["imported_dlls"]:
        dl = dll.lower()
        if dl.startswith(_VIRTUAL_PREFIXES):
            virtual_skipped += 1
            continue
        # WinSxS check for VC++ 2005 (vc80) and VC++ 2008 (vc90)
        if dl in ("msvcr80.dll", "msvcp80.dll", "msvcm80.dll"):
            if any(h.startswith(f"{sxs_arch}_microsoft.vc80.crt") for h in winsxs_hits):
                continue
        if dl in ("msvcr90.dll", "msvcp90.dll", "msvcm90.dll"):
            if any(h.startswith(f"{sxs_arch}_microsoft.vc90.crt") for h in winsxs_hits):
                continue

        found_path: Path | None = None
        is_local = False
        for d in search_dirs:
            cand = d / dll
            if cand.is_file():
                found_path = cand
                is_local = True
                break
        if found_path is None and sys_dir.is_dir():
            cand_sys = sys_dir / dll
            if cand_sys.is_file():
                found_path = cand_sys
            elif dl in _WIN_CORE_DLLS and os.name == "nt":
                # Some Windows core APIs resolve via KnownDLLs/System32 redirection; avoid false alarms.
                continue

        if found_path is None:
            if os.name == "nt":
                missing.append(dll)
            continue

        if is_local:
            resolved_local.append(dll)
            dll_machine = _pe_machine(found_path)
            if dll_machine is not None and dll_machine != expected_machine:
                mismatched.append({
                    "dll": dll,
                    "path": str(found_path),
                    "expected": "x64" if is_64 else "x86",
                    "actual": "x64" if dll_machine == MACHINE_X64 else "x86",
                })

    return {
        **info,
        "system_dir_checked": str(sys_dir),
        "virtual_contracts_skipped": virtual_skipped,
        "local_dlls_found": len(resolved_local),
        "missing_dlls": missing,
        "bitness_mismatches": mismatched,
    }
