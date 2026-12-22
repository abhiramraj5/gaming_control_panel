"""Local SQLite FTS5 continuous-learning knowledge store (pure stdlib, zero telemetry)."""

from __future__ import annotations

import json
import pathlib
import re
import sqlite3
import time
from typing import Any

from .pcgw_client import fetch_pcgw_info

from .paths import DATA_DIR, KNOWLEDGE_DIR, RESOURCE_ROOT as ROOT_DIR
SIBLING_UGO_DIR = ROOT_DIR.parents[1] / "Universal_game_graphic optimizer"
from .paths import USER_DATA_DIR
DEFAULT_DB_PATH = USER_DATA_DIR / "knowledge.db"


def _connect(db_path: pathlib.Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS kb_fts USING fts5(doc_id UNINDEXED, source UNINDEXED, title, body)"
    )
    conn.commit()
    return conn


def _collect_seed_docs() -> list[tuple[str, str, str, str]]:
    """Gather (doc_id, source, title, body) across knowledge/*.md and data/*.json."""
    docs: list[tuple[str, str, str, str]] = []
    if KNOWLEDGE_DIR.is_dir():
        for md in sorted(KNOWLEDGE_DIR.glob("*.md")):
            try:
                text = md.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for idx, sec in enumerate(re.split(r"(?=^##\s+)", text, flags=re.MULTILINE)):
                clean = sec.strip()
                if len(clean) >= 40:
                    title = clean.splitlines()[0].lstrip("# ").strip()
                    docs.append((f"md:{md.name}:{idx}", f"{md.name}#{title}", title, clean[:2200]))

    tb_path = DATA_DIR / "troubleshooting_db.json"
    if tb_path.is_file():
        try:
            for item in json.loads(tb_path.read_text(encoding="utf-8")).get("issues", []):
                body = (
                    f"Keywords: {', '.join(item.get('keywords', []))}\n"
                    f"Causes: {' '.join(item.get('root_causes', []))}\n"
                    f"Fixes: {' '.join(item.get('fixes', []))}"
                )
                docs.append((f"tb:{item.get('id', '')}", f"troubleshooting:{item.get('id', '')}", str(item.get("title", "")), body))
        except Exception:
            pass

    cost_path = DATA_DIR / "graphics_cost_matrix.json"
    if cost_path.is_file():
        try:
            rows = []
            for s in json.loads(cost_path.read_text(encoding="utf-8")).get("settings", []):
                rows.append(f"{s.get('label')}: {s.get('bucket')} (GPU={s.get('gpu_cost')}, VRAM={s.get('vram_cost')}) - {s.get('rule')}")
            if rows:
                docs.append(("data:cost_matrix", "graphics_cost_matrix.json", "Graphics Settings Visuals-vs-Cost", "\n".join(rows)))
        except Exception:
            pass

    svc_path = DATA_DIR / "services_and_bloatware.json"
    if svc_path.is_file():
        try:
            svc_data = json.loads(svc_path.read_text(encoding="utf-8"))
            s_lines = [f"{s['name']} ({s['tier']}): {s['benefit']}" for s in svc_data.get("safe_pause_services", [])]
            b_lines = [f"{b['pattern']}: {b['reason']}" for b in svc_data.get("safe_removable_bloatware", [])]
            docs.append(("data:services", "services_and_bloatware.json#services", "Safe Gaming Background Services", "\n".join(s_lines)))
            docs.append(("data:bloatware", "services_and_bloatware.json#bloat", "Safe Removable Consumer Bloatware", "\n".join(b_lines)))
        except Exception:
            pass

    rt_path = DATA_DIR / "runtimes_2000_2026.json"
    if rt_path.is_file():
        try:
            rt_data = json.loads(rt_path.read_text(encoding="utf-8"))
            r_lines = [f"{r['label']} ({r['era']}): winget={r.get('winget_id') or 'driver/OS'} dlls={','.join(r.get('dlls', []))}" for r in rt_data.get("runtimes", [])]
            docs.append(("data:runtimes_2000_2026", "runtimes_2000_2026.json", "2000-2026 Game Runtimes & Legacy DLLs", "\n".join(r_lines)))
        except Exception:
            pass

    # Optional local bridge: index sibling Universal Game Graphic Optimizer v2.0.0 (2000-2026) docs & matrices.
    if SIBLING_UGO_DIR.is_dir():
        ugo_docs = SIBLING_UGO_DIR / "docs"
        if ugo_docs.is_dir():
            for md in sorted(ugo_docs.glob("*.md")):
                try:
                    text = md.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                for idx, sec in enumerate(re.split(r"(?=^##\s+)", text, flags=re.MULTILINE)):
                    clean = sec.strip()
                    if len(clean) >= 40:
                        title = clean.splitlines()[0].lstrip("# ").strip()
                        docs.append((f"ugo_md:{md.name}:{idx}", f"ugo:{md.name}#{title}", title, clean[:2200]))
        ugo_data = SIBLING_UGO_DIR / "data"
        eras_p = ugo_data / "graphics_eras_2000_2026.json"
        if eras_p.is_file():
            try:
                eras = json.loads(eras_p.read_text(encoding="utf-8")).get("eras", [])
                for e in eras:
                    body = f"APIs: {', '.join(e.get('apis', []))}\nShaders: {e.get('shader_models', '')}\nIssues: {' '.join(e.get('typical_issues', []))}\nGuidance: {e.get('graphics_guidance', '')}"
                    docs.append((f"ugo_era:{e.get('id', '')}", "ugo:graphics_eras_2000_2026.json", str(e.get("label", "")), body))
            except Exception:
                pass
        dist_p = ugo_data / "distributors_and_wrappers.json"
        if dist_p.is_file():
            try:
                d_json = json.loads(dist_p.read_text(encoding="utf-8"))
                d_lines = [f"{d['id']}: {d.get('note', '')}" for d in d_json.get("distributors", [])]
                docs.append(("ugo_dist", "ugo:distributors_and_wrappers.json", "PC Game Distributors (Steam/GOG/Epic/Xbox/Legacy)", "\n".join(d_lines)))
            except Exception:
                pass
        red_p = ugo_data / "redistributables_2000_2026.json"
        if red_p.is_file():
            try:
                r_pkgs = json.loads(red_p.read_text(encoding="utf-8")).get("packages", {})
                r_lines = [f"{m['name']} ({m.get('era', '')}): winget={m.get('winget_id') or 'official-url'} url={m.get('official_url', '')} - {m.get('why', '')}" for m in r_pkgs.values()]
                docs.append(("ugo_redists", "ugo:redistributables_2000_2026.json", "2000-2026 Official Game Redistributables & Missing DLLs", "\n".join(r_lines)[:4000]))
            except Exception:
                pass
        eng_p = ugo_data / "engine_configs.json"
        if eng_p.is_file():
            try:
                e_list = json.loads(eng_p.read_text(encoding="utf-8")).get("engines", [])
                e_lines = [f"{e['id']} ({e['label']}): {e.get('safe_strategy', '')}" for e in e_list]
                docs.append(("ugo_engines_35", "ugo:engine_configs.json", "35 Classic & Modern Game Engines (2000-2026)", "\n".join(e_lines)[:4000]))
            except Exception:
                pass
    return docs


def rebuild_index(db_path: pathlib.Path | None = None) -> int:
    """Index all local curated knowledge cleanly into SQLite FTS5 while keeping learned docs."""
    dp = db_path or DEFAULT_DB_PATH
    conn = _connect(dp)
    try:
        conn.execute("DELETE FROM kb_fts WHERE doc_id NOT LIKE 'learned:%'")
        docs = _collect_seed_docs()
        conn.executemany("INSERT INTO kb_fts (doc_id, source, title, body) VALUES (?, ?, ?, ?)", docs)
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('rebuilt_at', ?)", (str(int(time.time())),))
        conn.commit()
        return len(docs)
    finally:
        conn.close()


def learn_text_entry(source: str, title: str, body: str, db_path: pathlib.Path | None = None) -> dict[str, Any]:
    """Store a sanitized learned note inside the local SQLite FTS5 knowledge base."""
    dp = db_path or DEFAULT_DB_PATH
    slug = re.sub(r"[^a-z0-9_]+", "_", f"{source}_{title}".lower()).strip("_")[:80]
    doc_id = f"learned:{slug}"
    conn = _connect(dp)
    try:
        conn.execute("DELETE FROM kb_fts WHERE doc_id = ?", (doc_id,))
        conn.execute("INSERT INTO kb_fts (doc_id, source, title, body) VALUES (?, ?, ?, ?)", (doc_id, source, title, body[:4000]))
        conn.commit()
        return {"stored": True, "doc_id": doc_id, "source": source, "title": title}
    finally:
        conn.close()


def learn_from_pcgw(game_title: str, db_path: pathlib.Path | None = None, offline_only: bool = False) -> dict[str, Any]:
    """Fetch public PCGamingWiki notes (title-only, zero PII) and store them in the local FTS5 KB."""
    info = fetch_pcgw_info(game_title, offline_only=offline_only)
    if not info.get("found"):
        return {"learned": False, "title": game_title, "reason": info.get("source", "not_found")}
    hints = info.get("hints", {})
    body = (
        f"Page: {info.get('matched_page', game_title)}\n"
        f"URL: {info.get('url', '')}\n"
        f"APIs: {', '.join(hints.get('api_notes', []))}\n"
        f"Configs: {', '.join(hints.get('config_hints', []))}\n"
        f"Unresolved Issues: {', '.join(hints.get('unresolved_issues', []))}\n"
        f"Fixed Issues: {', '.join(hints.get('fixed_issues', []))}"
    )
    res = learn_text_entry(f"pcgw:{game_title}", f"PCGamingWiki — {info.get('matched_page', game_title)}", body, db_path=db_path)
    return {"learned": True, "source": info.get("source"), "entry": res}


def search_fts(query: str, max_chunks: int = 4, max_chars: int = 3200, db_path: pathlib.Path | None = None) -> list[dict[str, str]]:
    """BM25-ranked full-text search over local curated + learned knowledge."""
    dp = db_path or DEFAULT_DB_PATH
    if not dp.is_file():
        try:
            rebuild_index(dp)
        except Exception:
            return []
    tokens = re.findall(r"[A-Za-z0-9]{2,}", query.lower())
    if not tokens:
        return []
    fts_query = " OR ".join(f'"{t}"' for t in tokens[:10])
    try:
        conn = _connect(dp)
        try:
            rows = conn.execute(
                "SELECT source, title, body, bm25(kb_fts) AS rank FROM kb_fts WHERE kb_fts MATCH ? ORDER BY rank LIMIT ?",
                (fts_query, max_chunks * 2),
            ).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        return []

    picked: list[dict[str, str]] = []
    total = 0
    for src, title, body, _ in rows:
        if len(picked) >= max_chunks:
            break
        txt = f"{title}\n{body}"[:1200] if title and title not in body[:120] else body[:1200]
        if total + len(txt) > max_chars and picked:
            continue
        picked.append({"source": str(src), "text": txt})
        total += len(txt)
    return picked
