"""Layer 3 (Optional): Pre-launch RAG-grounded local Ollama SLM advisor (auto-unloads VRAM)."""

from __future__ import annotations

import json
import pathlib
import re
import urllib.request
from typing import Any

from .privacy import redact_text
from .rag import retrieve_context
from .tuner import VALID_PRIORITIES, parse_goal_keywords, validate_intent

DEFAULT_HOST = "http://127.0.0.1:11434"
DEFAULT_MODEL = "phi4-mini"
from .paths import DATA_DIR

INTENT_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "target_fps": {"type": "integer"},
        "priority": {"type": "string", "enum": list(VALID_PRIORITIES)},
        "recording": {"type": "boolean"},
    },
    "required": ["target_fps", "priority", "recording"],
    "additionalProperties": False,
}


def load_ai_models_catalog() -> list[dict[str, Any]]:
    p = DATA_DIR / "ai_models_catalog.json"
    if not p.is_file():
        return []
    try:
        return list(json.loads(p.read_text(encoding="utf-8")).get("models", []))
    except Exception:
        return []


def recommend_local_model(vram_mb: int, ram_gb: float, installed: list[str] | None = None) -> dict[str, Any]:
    """Pick the safest optional Ollama SLM tag for this laptop's VRAM & RAM budget (never runs during play)."""
    vram_gb = vram_mb / 1024.0
    if vram_gb <= 4.5 or ram_gb <= 9.0:
        preferred = ["qwen3:1.7b", "gemma3:1b", "qwen2.5:3b"]
        est_vram = "1.2-2.0 GB (pre-launch only; unloaded with keep_alive=0)"
    elif vram_gb < 7.5:
        preferred = ["phi4-mini", "qwen3:4b", "qwen2.5:3b", "qwen3:1.7b"]
        est_vram = "2.5-3.6 GB (pre-launch only; unloaded with keep_alive=0)"
    else:
        preferred = ["qwen3:4b", "phi4-mini", "gemma3:4b"]
        est_vram = "2.8-4.5 GB (pre-launch only; unloaded with keep_alive=0)"

    chosen = preferred[0]
    installed_list = installed or []
    for cand in preferred:
        base = cand.split(":")[0]
        if any(base in tag for tag in installed_list):
            chosen = cand
            break
    return {
        "recommended_model": chosen,
        "alternatives": preferred,
        "estimated_vram_prelaunch": est_vram,
        "pull_command": f"ollama pull {chosen}",
        "note": "AI is strictly optional & pre-launch only (keep_alive=0 frees 100% VRAM before gameplay).",
    }


def is_ollama_available(host: str = DEFAULT_HOST, timeout_sec: float = 1.5) -> tuple[bool, list[str]]:
    """Check whether a local Ollama server is running and list installed model tags."""
    try:
        req = urllib.request.Request(f"{host.rstrip('/')}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        models = [str(m.get("name", "")) for m in data.get("models", []) if m.get("name")]
        return True, models
    except Exception:
        return False, []


def _generate(
    prompt: str,
    model: str = DEFAULT_MODEL,
    host: str = DEFAULT_HOST,
    timeout_sec: float = 180.0,
    json_schema: dict[str, Any] | None = None,
    num_predict: int = 320,
) -> str:
    # keep_alive=0 unloads weights immediately; num_ctx=2048 caps KV cache VRAM on laptop GPUs.
    body: dict[str, Any] = {
        "model": model,
        "prompt": redact_text(prompt),
        "stream": False,
        "keep_alive": 0,
        "options": {"temperature": 0.1, "num_ctx": 2048, "num_predict": num_predict},
    }
    if json_schema is not None:
        body["format"] = json_schema
    payload = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        f"{host.rstrip('/')}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="ignore"))
    return str(data.get("response", "")).strip()


def extract_json_object(text: str) -> dict[str, Any] | None:
    """Safely extract the first JSON object from model output; returns None if malformed."""
    m = re.search(r"\{[^{}]*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        parsed = json.loads(m.group(0))
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _pick_usable_model(requested: str, installed: list[str]) -> str | None:
    if not installed:
        return requested
    req_base = requested.split(":")[0]
    for tag in installed:
        if req_base in tag:
            return tag
    # Fallback cleanly to any supported SLM installed locally
    for pref in ("phi4-mini", "qwen3:4b", "qwen2.5:3b", "qwen3:1.7b", "gemma3:4b", "gemma3:1b"):
        base = pref.split(":")[0]
        for tag in installed:
            if base in tag:
                return tag
    return None


def goal_to_validated_intent(
    goal_text: str,
    model: str = DEFAULT_MODEL,
    host: str = DEFAULT_HOST,
) -> dict[str, Any]:
    """Translate a plain-English goal into STRICT schema-validated intent JSON (with VRAM unload)."""
    ok, models = is_ollama_available(host)
    if not ok:
        return {
            "ai_used": False,
            "reason": "Ollama is not running locally (optional). Using deterministic keyword mapper instead.",
            "intent": None,
        }
    chosen = _pick_usable_model(model, models)
    if chosen is None:
        return {
            "ai_used": False,
            "reason": f"Model '{model}' not pulled yet (installed: {', '.join(models)}). Run: ollama pull {model}",
            "intent": None,
        }
    safe_goal = redact_text(goal_text)
    prompt = (
        "Extract PC gaming intent as ONE JSON object with exact keys target_fps, priority, recording.\n"
        "Rules:\n"
        "- Copy any explicit FPS number (e.g. 30, 40, 60, 72, 90, 120, 144) into target_fps; default 60.\n"
        "- priority: 'thermals' if cool/quiet/temp/heat/battery; 'adaptive' if vrr/freesync/gsync; "
        "'visuals' if quality/sharp/ultra; 'balanced' if balanced; otherwise 'smooth'.\n"
        "- recording: true if record/obs/shadowplay/stream/capture, else false.\n"
        'Example: "quiet 72 fps stream" -> {"target_fps": 72, "priority": "thermals", "recording": true}\n'
        f"Goal: {safe_goal}"
    )
    try:
        raw = _generate(prompt, model=chosen, host=host, json_schema=INTENT_JSON_SCHEMA, num_predict=96)
        parsed = extract_json_object(raw)
        if parsed is None:
            return {"ai_used": False, "reason": "Model returned non-JSON; ignored safely.", "intent": None}
        intent = validate_intent(parsed)
        # Deterministic guardrail: explicit numeric FPS or thermal keywords in user text always override LLM drift.
        kw = parse_goal_keywords(safe_goal)
        if re.search(r"\b(30|40|48|60|72|90|120|144|165)\b", safe_goal):
            intent["target_fps"] = kw["target_fps"]
        if kw["priority"] == "thermals" and intent["priority"] != "thermals":
            intent["priority"] = "thermals"
        if kw["recording"]:
            intent["recording"] = True
        return {"ai_used": True, "model": chosen, "intent": intent, "vram_unloaded": True}
    except Exception as exc:
        return {"ai_used": False, "reason": str(exc), "intent": None}


def explain_crash_log(
    log_excerpt: str,
    model: str = DEFAULT_MODEL,
    host: str = DEFAULT_HOST,
) -> dict[str, Any]:
    """Summarize a redacted crash log grounded in local troubleshooting knowledge, then unload VRAM."""
    ok, models = is_ollama_available(host)
    if not ok:
        return {
            "ai_used": False,
            "reason": "Ollama not running locally. Run setup_wizard.py or 'ollama pull phi4-mini' for optional explanations.",
            "explanation": "",
        }
    chosen = _pick_usable_model(model, models)
    if chosen is None:
        return {"ai_used": False, "reason": f"Model '{model}' not pulled yet (run: ollama pull {model}).", "explanation": ""}
    clipped = redact_text(log_excerpt)[:5000]
    refs = retrieve_context(clipped[:1200], max_chunks=3, max_chars=1800)
    ref_txt = "\n---\n".join(f"[{r['source']}]\n{r['text']}" for r in refs)
    prompt = (
        "You are a concise, grounded PC gaming crash doctor. Use ONLY verified facts from the reference snippets "
        "and log excerpt below. Do NOT invent Registry hacks or unknown INI keys. Answer in 3-5 short bullet points.\n\n"
        f"REFERENCE KNOWLEDGE:\n{ref_txt}\n\nLOG EXCERPT:\n{clipped}"
    )
    try:
        text = _generate(prompt, model=chosen, host=host)
        return {
            "ai_used": True,
            "model": chosen,
            "sources": [r["source"] for r in refs],
            "explanation": text,
            "vram_unloaded": True,
        }
    except Exception as exc:
        return {"ai_used": False, "reason": str(exc), "explanation": ""}


def ask_with_rag(
    question: str,
    hw_summary: dict[str, Any] | None = None,
    extra_context: str = "",
    model: str = DEFAULT_MODEL,
    host: str = DEFAULT_HOST,
) -> dict[str, Any]:
    """Answer any laptop graphics, crash, black-screen, tearing, stutter, or work-mode question using local RAG."""
    refs = retrieve_context(question + " " + extra_context, max_chunks=4, max_chars=2800)
    ok, models = is_ollama_available(host)
    if not ok:
        return {
            "ai_used": False,
            "sources": [r["source"] for r in refs],
            "reason": "Ollama is not running locally; showing verified offline knowledge matches instead.",
            "answer": "\n\n".join(f"[{r['source']}]\n{r['text']}" for r in refs[:2]) or "No offline match found.",
        }
    chosen = _pick_usable_model(model, models)
    if chosen is None:
        return {
            "ai_used": False,
            "sources": [r["source"] for r in refs],
            "reason": f"Model '{model}' not pulled yet (run: ollama pull {model}).",
            "answer": "\n\n".join(f"[{r['source']}]\n{r['text']}" for r in refs[:2]),
        }
    ref_txt = "\n---\n".join(f"[{r['source']}]\n{r['text']}" for r in refs)
    hw_txt = json.dumps(hw_summary, indent=2) if hw_summary else "Not provided"
    prompt = (
        "You are Gaming Control Panel, a calm, beginner-friendly Windows laptop & gaming doctor. "
        "Ground your answer strictly in the VERIFIED LOCAL KNOWLEDGE and ANONYMIZED HARDWARE below. "
        "Cover exact causes and safe fixes (zero unsafe Registry guesses, never recommend leaving LLMs loaded while gaming). "
        "Keep it crisp and actionable (max 6 short bullets).\n\n"
        f"ANONYMIZED HARDWARE:\n{hw_txt}\n\n"
        f"VERIFIED LOCAL KNOWLEDGE:\n{ref_txt}\n\n"
        f"EXTRA CONTEXT:\n{redact_text(extra_context)[:1000]}\n\n"
        f"USER QUESTION: {redact_text(question)}"
    )
    try:
        text = _generate(prompt, model=chosen, host=host)
        return {
            "ai_used": True,
            "model": chosen,
            "sources": [r["source"] for r in refs],
            "answer": text,
            "vram_unloaded": True,
        }
    except Exception as exc:
        return {"ai_used": False, "sources": [r["source"] for r in refs], "reason": str(exc), "answer": ""}
