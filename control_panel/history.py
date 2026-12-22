"""Layer 2B: Strictly local, zero-PII closed-loop session history and trend analyzer."""

from __future__ import annotations

import datetime
import json
import pathlib
from typing import Any

from .privacy import anonymize_game_key

MAX_HISTORY_ENTRIES = 100
from .paths import USER_DATA_DIR
DEFAULT_HISTORY_PATH = USER_DATA_DIR / "session_history.json"


def load_history(path: pathlib.Path | None = None) -> list[dict[str, Any]]:
    hp = path or DEFAULT_HISTORY_PATH
    if not hp.exists():
        return []
    try:
        raw = json.loads(hp.read_text(encoding="utf-8"))
        return raw if isinstance(raw, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def extract_numeric_metrics(telemetry_summary: dict[str, Any], gpu_temp_c: int | None = None, vas_mb: int | None = None) -> dict[str, Any]:
    """Keep strictly non-identifying numeric metrics from telemetry for trend learning."""
    metrics: dict[str, Any] = {}
    ttype = telemetry_summary.get("type", "")
    res = telemetry_summary.get("result", {}) if isinstance(telemetry_summary.get("result"), dict) else {}
    if ttype == "control_pool_guard":
        metrics["peak_vram_mb"] = int(res.get("peak_vram_mb", 0) or 0)
        metrics["peak_over_budget_mb"] = int(res.get("peak_over_budget_mb", 0) or 0)
        metrics["max_bias_mips"] = float(res.get("max_bias_mips", 0.0) or 0.0)
        metrics["min_pool_mb"] = int(res.get("min_pool_mb", 0) or 0)
    elif ttype == "presentmon_csv":
        metrics["avg_fps"] = float(res.get("avg_fps", 0.0) or 0.0)
        metrics["p1_low_fps"] = float(res.get("p1_low_fps", 0.0) or 0.0)
        metrics["hitches_over_35ms"] = int(res.get("hitches_over_35ms", 0) or 0)
        metrics["bottleneck"] = str(res.get("bottleneck", "unknown"))
    elif ttype == "crash_log":
        metrics["crash_signature_count"] = len(res.get("signatures", []) or [])
    if gpu_temp_c is not None and gpu_temp_c > 0:
        metrics["peak_gpu_temp_c"] = int(gpu_temp_c)
    if vas_mb is not None and vas_mb > 0:
        metrics["peak_vas_mb"] = int(vas_mb)
    return metrics


def record_session(
    game_name: str,
    telemetry_summary: dict[str, Any],
    path: pathlib.Path | None = None,
    gpu_temp_c: int | None = None,
    vas_mb: int | None = None,
) -> dict[str, Any]:
    """Append an anonymized numeric snapshot to local .tmp/session_history.json (capped at 100 entries)."""
    hp = path or DEFAULT_HISTORY_PATH
    entries = load_history(hp)
    entry = {
        "ts_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "game_key": anonymize_game_key(game_name),
        "type": str(telemetry_summary.get("type", "unknown")),
        "metrics": extract_numeric_metrics(telemetry_summary, gpu_temp_c=gpu_temp_c, vas_mb=vas_mb),
    }
    entries.append(entry)
    entries = entries[-MAX_HISTORY_ENTRIES:]
    hp.parent.mkdir(parents=True, exist_ok=True)
    hp.write_text(json.dumps(entries, indent=2), encoding="utf-8")
    return entry


def analyze_game_trends(game_name: str, path: pathlib.Path | None = None) -> dict[str, Any]:
    """Inspect past anonymized sessions for recurring thermal, VRAM, VAS, or hitch patterns."""
    key = anonymize_game_key(game_name)
    entries = [e for e in load_history(path) if e.get("game_key") == key]
    if not entries:
        return {"game_key": key, "sessions": 0, "alerts": []}

    recent = entries[-5:]
    temps = [int(e["metrics"]["peak_gpu_temp_c"]) for e in recent if isinstance(e.get("metrics", {}).get("peak_gpu_temp_c"), (int, float))]
    vas_vals = [int(e["metrics"]["peak_vas_mb"]) for e in recent if isinstance(e.get("metrics", {}).get("peak_vas_mb"), (int, float))]
    over_budget = [int(e["metrics"]["peak_over_budget_mb"]) for e in recent if isinstance(e.get("metrics", {}).get("peak_over_budget_mb"), (int, float)) and e["metrics"]["peak_over_budget_mb"] >= 400]
    hitch_runs = [int(e["metrics"]["hitches_over_35ms"]) for e in recent if isinstance(e.get("metrics", {}).get("hitches_over_35ms"), (int, float)) and e["metrics"]["hitches_over_35ms"] >= 3]
    p1_lows = [float(e["metrics"]["p1_low_fps"]) for e in recent if isinstance(e.get("metrics", {}).get("p1_low_fps"), (int, float)) and e["metrics"]["p1_low_fps"] > 0]
    gpu_bounds = sum(1 for e in recent if e.get("metrics", {}).get("bottleneck") == "gpu_bound")
    cpu_bounds = sum(1 for e in recent if e.get("metrics", {}).get("bottleneck") == "cpu_bound")

    alerts: list[str] = []
    if temps and max(temps) >= 86:
        alerts.append(
            f"Thermal trend: GPU peaked at {max(temps)} C in recent sessions — switch to 'thermals' mode, cap at 60/72 FPS, or improve laptop cooling/airflow."
        )
    if vas_vals and max(vas_vals) >= 2700:
        alerts.append(
            f"32-bit VAS trend: peak {max(vas_vals)} MB approaches the ~3.5 GB crash ceiling — keep PoolSize <= 1536 MB and Tessellation/PhysX OFF."
        )
    if len(over_budget) >= 2:
        alerts.append(
            f"Recurring VRAM spill: {len(over_budget)} recent session(s) exceeded DXGI budget by >=400 MB — lower Textures/SSR/Pool floor by 1 step."
        )
    if len(hitch_runs) >= 2:
        alerts.append(
            f"Recurring frame hitches: {len(hitch_runs)} recent session(s) logged >=3 frames >35 ms — verify SSD drive, single overlay, P-core affinity, and exact Hz divisor."
        )
    if gpu_bounds >= 2:
        alerts.append("Consistent GPU bottleneck across sessions — lower Volumetrics/SSR/RT or drop upscaling 1 tier.")
    if cpu_bounds >= 2:
        alerts.append("Consistent CPU bottleneck across sessions — check background apps, hybrid P-core affinity, and crowd/draw-distance sliders.")

    return {
        "game_key": key,
        "sessions": len(entries),
        "recent_checked": len(recent),
        "avg_p1_low_fps": round(sum(p1_lows) / len(p1_lows), 2) if p1_lows else None,
        "alerts": alerts,
    }
