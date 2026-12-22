"""Deterministic offline troubleshooting engine for crashes, black screens, tearing, stutter & sync."""

from __future__ import annotations

import json
import pathlib
import re
from typing import Any

from .paths import DATA_DIR


def load_troubleshooting_db(path: pathlib.Path | None = None) -> list[dict[str, Any]]:
    tp = path or (DATA_DIR / "troubleshooting_db.json")
    if not tp.exists():
        return []
    try:
        raw = json.loads(tp.read_text(encoding="utf-8"))
        issues = raw.get("issues", [])
        return issues if isinstance(issues, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def diagnose_problem(
    query: str,
    hw_summary: dict[str, Any] | None = None,
    crash_signatures: list[str] | None = None,
    top_k: int = 4,
) -> dict[str, Any]:
    """Match any user symptom or crash log text against verified root-cause & fix playbooks."""
    issues = load_troubleshooting_db()
    combined = " ".join(
        [query or ""] + list(crash_signatures or [])
    ).lower()
    tokens = set(re.findall(r"[a-z0-9_+-]{2,}", combined))

    scored: list[tuple[int, dict[str, Any]]] = []
    for issue in issues:
        score = 0
        for kw in issue.get("keywords", []):
            kl = str(kw).lower()
            if " " in kl:
                if kl in combined:
                    score += 5
            elif kl in tokens:
                score += 3
            elif kl in combined:
                score += 2
        if issue.get("category", "").lower() in tokens:
            score += 2
        if score > 0:
            scored.append((score, issue))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    matches = [item for _, item in scored[:top_k]]

    contextual_notes: list[str] = []
    if hw_summary:
        if hw_summary.get("on_battery"):
            contextual_notes.append("Your laptop is currently on BATTERY — plug in AC before diagnosing FPS drops or throttling.")
        if hw_summary.get("storage_type") == "HDD":
            contextual_notes.append("Drive detected as HDD — traversal stuttering may come from mechanical seek latency.")
        if hw_summary.get("current_hz") == 144 and "WinVRR=False" in str(hw_summary.get("vrr_range", "")):
            contextual_notes.append("144 Hz display with Windows VRR OFF causes 2.4:1 pulldown judder at 60 FPS; use 60/120 Hz or 72 FPS.")
        if hw_summary.get("is_hybrid_laptop"):
            contextual_notes.append("Hybrid MUX/Optimus laptop detected — force dGPU High Performance per-app and verify driver VRR state.")

    return {
        "query": query,
        "match_count": len(matches),
        "matches": matches,
        "contextual_notes": contextual_notes,
        "fallback_tip": (
            "No exact keyword hit — run with --telemetry on your log/CSV, or use --ask '...' with optional local Ollama."
            if not matches
            else ""
        ),
    }
