"""Privacy firewall: generic zero-PII redaction and sanitized AI prompt export."""

from __future__ import annotations

import os
import re
import socket
from typing import Any

_WIN_USER_PATH_RE = re.compile(r"([A-Za-z]:\\Users\\)([^\\/\r\n\"'<>|]+)", re.IGNORECASE)
_POSIX_HOME_RE = re.compile(r"(/(?:home|Users)/)([^/\r\n\"'<>|\s]+)")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_STEAMID64_RE = re.compile(r"\b7656119\d{10}\b")
_STEAM_URL_RE = re.compile(r"steam://(?!rungameid/\d+\b)\S+", re.IGNORECASE)
_GUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_UNC_PATH_RE = re.compile(r"\\\\[A-Za-z0-9._-]+\\[A-Za-z0-9._$-]+")


def anonymize_game_key(game_name: str) -> str:
    """Create a safe, non-identifying slug key for local anonymized session history."""
    slug = re.sub(r"[^a-z0-9]+", "_", game_name.strip().lower()).strip("_")
    return slug[:64] or "unknown_game"


def _runtime_sensitive_tokens() -> list[str]:
    """Gather volatile local username/hostname solely in memory for scrubbing."""
    tokens: list[str] = []
    for env_key in ("USERNAME", "USER", "COMPUTERNAME", "HOSTNAME"):
        val = os.environ.get(env_key, "").strip()
        if len(val) >= 3 and val.lower() not in {"user", "admin", "root", "localhost", "pc", "desktop", "laptop"}:
            tokens.append(val)
    try:
        host = socket.gethostname().strip()
        if len(host) >= 3 and host.lower() not in {"localhost"}:
            tokens.append(host)
    except Exception:
        pass
    # Deduplicate preserving longest first
    seen: set[str] = set()
    unique: list[str] = []
    for t in sorted(tokens, key=len, reverse=True):
        low = t.lower()
        if low not in seen:
            seen.add(low)
            unique.append(t)
    return unique


def redact_text(text: str, extra_tokens: list[str] | None = None) -> str:
    """Scrub user-profile paths, emails, IPs, SteamIDs, GUIDs, and volatile OS identifiers."""
    if not text:
        return ""
    out = _WIN_USER_PATH_RE.sub(r"\1<USER>", text)
    out = _POSIX_HOME_RE.sub(r"\1<USER>", out)
    out = _UNC_PATH_RE.sub(r"\\\\<HOST>\\<SHARE>", out)
    out = _EMAIL_RE.sub("<EMAIL>", out)
    out = _STEAMID64_RE.sub("<STEAMID64>", out)
    out = _STEAM_URL_RE.sub("<STEAM_URL>", out)
    out = _GUID_RE.sub("<GUID>", out)
    # Scrub IPv4 except loopback (127.0.0.1) so local Ollama hints stay clear
    out = _IPV4_RE.sub(lambda m: m.group(0) if m.group(0) == "127.0.0.1" else "<IP>", out)

    scrub_list = _runtime_sensitive_tokens()
    if extra_tokens:
        scrub_list.extend(t for t in extra_tokens if isinstance(t, str) and len(t) >= 3)
    for tok in scrub_list:
        out = re.sub(rf"(?<![A-Za-z0-9]){re.escape(tok)}(?![A-Za-z0-9])", "<LOCAL_ID>", out, flags=re.IGNORECASE)
    return out


def redact_obj(obj: Any) -> Any:
    """Recursively sanitize strings inside nested dicts/lists."""
    if isinstance(obj, str):
        return redact_text(obj)
    if isinstance(obj, list):
        return [redact_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {str(k): redact_obj(v) for k, v in obj.items()}
    return obj


def build_sanitized_ai_prompt(plan: dict[str, Any], hw_summary: dict[str, Any]) -> str:
    """Render a compact, zero-PII diagnostic prompt users can copy into any AI chat they trust."""
    gpu_vendor = hw_summary.get("gpu_vendor", "Unknown")
    vram_gb = hw_summary.get("vram_gb", 0)
    tier = hw_summary.get("tier", "Unknown")
    ram_gb = hw_summary.get("ram_gb", 0)
    res = f"{hw_summary.get('screen_width', 1920)}x{hw_summary.get('screen_height', 1080)}"
    hz = hw_summary.get("current_hz", 60)
    sup_hz = hw_summary.get("supported_hz", [hz])
    vrr = hw_summary.get("vrr_range", "Unknown / Fixed")
    hybrid_cpu = hw_summary.get("is_hybrid_cpu", False)
    hybrid_gpu = hw_summary.get("is_hybrid_laptop", False)
    on_bat = hw_summary.get("on_battery", False)
    hdr = hw_summary.get("hdr_enabled", False)
    storage = hw_summary.get("storage_type", "Unknown")

    lines = [
        "You are assisting with Windows laptop game optimization. Do NOT suggest unsafe Registry hacks or unverified EXE patches.",
        "Return concise, beginner-friendly graphic + pacing + thermal advice using basic terms only.",
        "",
        "=== ANONYMIZED HARDWARE TIER (NO PERSONAL DATA) ===",
        f"Tier        : {tier} ({gpu_vendor}, ~{vram_gb} GB VRAM, {ram_gb} GB RAM)",
        f"Display     : {res} @ {hz}Hz (Supported: {sup_hz}, VRR: {vrr}, HDR: {hdr})",
        f"Topology    : HybridCPU={hybrid_cpu} | HybridMUX={hybrid_gpu} | Storage={storage} | OnBattery={on_bat}",
        "",
        "=== GAME & INTENT ===",
        f"Game        : {plan.get('game', 'Unknown')}",
        f"Engine      : {plan.get('engine', 'Generic / Unknown')}",
        f"Goal Intent : {plan.get('intent', {})}",
    ]
    if plan.get("telemetry_feedback"):
        lines.append(f"Telemetry   : {plan['telemetry_feedback'].get('type')} -> {plan['telemetry_feedback'].get('result', {})}")
    if plan.get("history_trends"):
        lines.append(f"History     : {plan['history_trends']}")
    if plan.get("pcgamingwiki"):
        lines.append(f"PCGW Notes  : APIs={plan['pcgamingwiki'].get('api_notes', [])} | Issues={plan['pcgamingwiki'].get('issues_headings', [])[:6]}")
    lines.extend([
        "",
        "Question: What are the safest 3 settings or laptop habits to maximize smooth frame pacing, sharp visuals, and cool long-term gameplay?",
    ])
    return redact_text("\n".join(lines))
