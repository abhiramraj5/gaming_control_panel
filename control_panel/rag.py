"""Local RAG-lite retriever over verified data/*.json and knowledge/*.md (0 external deps)."""

from __future__ import annotations

import json
import pathlib
import re
from typing import Any

from .paths import DATA_DIR, KNOWLEDGE_DIR, RESOURCE_ROOT as ROOT_DIR

_STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "have",
    "how", "why", "what", "does", "can", "you", "your", "my", "on", "in", "to",
    "of", "is", "it", "be", "or", "at", "by", "as", "an", "a", "fix", "help",
}


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9_]{2,}", text.lower()) if t not in _STOP_WORDS}


def build_local_chunks() -> list[dict[str, str]]:
    """Index local knowledge markdown sections and troubleshooting/graphics JSON records."""
    chunks: list[dict[str, str]] = []
    if KNOWLEDGE_DIR.is_dir():
        for md in sorted(KNOWLEDGE_DIR.glob("*.md")):
            try:
                text = md.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            sections = re.split(r"(?=^##\s+)", text, flags=re.MULTILINE)
            for idx, sec in enumerate(sections):
                clean = sec.strip()
                if len(clean) >= 40:
                    first_line = clean.splitlines()[0].lstrip("# ").strip()
                    chunks.append({"source": f"{md.name}#{first_line or idx}", "text": clean[:1200]})

    tb_path = DATA_DIR / "troubleshooting_db.json"
    if tb_path.is_file():
        try:
            for item in json.loads(tb_path.read_text(encoding="utf-8")).get("issues", []):
                txt = (
                    f"{item.get('title', '')}\n"
                    f"Causes: {' '.join(item.get('root_causes', []))}\n"
                    f"Fixes: {' '.join(item.get('fixes', []))}"
                )
                chunks.append({"source": f"troubleshooting:{item.get('id', '')}", "text": txt})
        except Exception:
            pass

    cost_path = DATA_DIR / "graphics_cost_matrix.json"
    if cost_path.is_file():
        try:
            rows = []
            for s in json.loads(cost_path.read_text(encoding="utf-8")).get("settings", []):
                rows.append(f"{s.get('label')}: {s.get('bucket')} (GPU={s.get('gpu_cost')}, VRAM={s.get('vram_cost')}) - {s.get('rule')}")
            if rows:
                chunks.append({"source": "graphics_cost_matrix.json", "text": "\n".join(rows)[:1600]})
        except Exception:
            pass
    return chunks


def retrieve_context(query: str, max_chunks: int = 4, max_chars: int = 3200) -> list[dict[str, str]]:
    """Retrieve the highest-ranked verified local knowledge chunks (SQLite FTS5 BM25 + fallback)."""
    try:
        from .knowledge_store import search_fts

        fts_hits = search_fts(query, max_chunks=max_chunks, max_chars=max_chars)
        if fts_hits:
            return fts_hits
    except Exception:
        pass

    q_toks = _tokenize(query)
    if not q_toks:
        return []
    scored: list[tuple[int, dict[str, str]]] = []
    for ch in build_local_chunks():
        c_toks = _tokenize(ch["source"] + " " + ch["text"])
        overlap = len(q_toks & c_toks)
        if overlap > 0:
            # Slight boost for troubleshooting matches
            if ch["source"].startswith("troubleshooting:"):
                overlap += 1
            scored.append((overlap, ch))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    picked: list[dict[str, str]] = []
    total = 0
    for _, ch in scored[: max_chunks * 2]:
        if len(picked) >= max_chunks:
            break
        if total + len(ch["text"]) > max_chars and picked:
            continue
        picked.append(ch)
        total += len(ch["text"])
    return picked
