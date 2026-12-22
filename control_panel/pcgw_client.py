"""Layer 2A: Polite PCGamingWiki MediaWiki API client (revisions API + 24h TTL cache)."""

from __future__ import annotations

import json
import pathlib
import re
import time
import urllib.parse
import urllib.request
from typing import Any

API_URL = "https://www.pcgamingwiki.com/w/api.php"
USER_AGENT = "GamingControlPanel/0.2 (+local-readonly; zero-telemetry)"
CACHE_TTL_SEC = 86400


def _slug_filename(title: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", title.strip().lower()).strip("_")
    return f"{safe or 'game'}.json"


def _clean_wiki_heading(raw: str) -> str:
    txt = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", raw)
    txt = re.sub(r"\{\{[^}]+\}\}", "", txt)
    return re.sub(r"\s+", " ", txt).strip()


def _extract_section_subheadings(wikitext: str, section_title: str) -> list[str]:
    pat = re.compile(rf"^\s*==\s*{re.escape(section_title)}\s*==\s*$", re.IGNORECASE | re.MULTILINE)
    m = pat.search(wikitext)
    if not m:
        return []
    rest = wikitext[m.end() :]
    next_h2 = re.search(r"^\s*==[^=].*?==\s*$", rest, re.MULTILINE)
    body = rest[: next_h2.start()] if next_h2 else rest
    subs: list[str] = []
    for sm in re.finditer(r"^\s*===+\s*([^=\n]+?)\s*===+\s*$", body, re.MULTILINE):
        label = _clean_wiki_heading(sm.group(1))
        if label and label not in subs:
            subs.append(label)
    return subs[:12]


def _extract_wiki_hints(wikitext: str) -> dict[str, Any]:
    hints: dict[str, Any] = {
        "api_notes": [],
        "config_hints": [],
        "issues_headings": [],
        "unresolved_issues": _extract_section_subheadings(wikitext, "Issues unresolved"),
        "fixed_issues": _extract_section_subheadings(wikitext, "Issues fixed"),
    }
    for m in re.finditer(r"^\s*==+\s*([^=\n]+?)\s*==+\s*$", wikitext, re.MULTILINE):
        heading = _clean_wiki_heading(m.group(1))
        low = heading.lower()
        if any(k in low for k in ("issue", "crash", "stutter", "black screen", "frame", "ultra", "api", "direct", "configuration")):
            if heading and heading not in hints["issues_headings"]:
                hints["issues_headings"].append(heading)
    for m in re.finditer(r"\{\{p\|([^}]+)\}\}", wikitext):
        val = m.group(1).strip()
        if any(k in val.lower() for k in (".ini", ".cfg", ".xml", ".json", "saved games", "appdata", "documents")):
            if val not in hints["config_hints"]:
                hints["config_hints"].append(val)
    for api_tok in ("Direct3D 11", "Direct3D 12", "Vulkan", "DLSS", "FSR", "XeSS", "Ray tracing", "HDR"):
        if api_tok.lower() in wikitext.lower():
            hints["api_notes"].append(api_tok)
    hints["issues_headings"] = hints["issues_headings"][:16]
    hints["config_hints"] = hints["config_hints"][:10]
    return hints


def _extract_revision_wikitext(query_data: dict[str, Any]) -> str:
    pages = query_data.get("query", {}).get("pages", {})
    if not isinstance(pages, dict):
        return ""
    for page in pages.values():
        revs = page.get("revisions") if isinstance(page, dict) else None
        if not revs or not isinstance(revs, list):
            continue
        first = revs[0]
        slots = first.get("slots", {}) if isinstance(first, dict) else {}
        main = slots.get("main", {}) if isinstance(slots, dict) else {}
        if isinstance(main, dict) and main.get("*"):
            return str(main["*"])
        if isinstance(first, dict) and first.get("*"):
            return str(first["*"])
    return ""


def fetch_pcgw_info(
    game_title: str,
    cache_dir: pathlib.Path | None = None,
    timeout_sec: float = 10.0,
    offline_only: bool = False,
    ttl_sec: int = CACHE_TTL_SEC,
) -> dict[str, Any]:
    """Query PCGamingWiki via unauthenticated query+revisions API (title-only, zero telemetry)."""
    cdir = cache_dir or (__import__('control_panel.paths', fromlist=['USER_DATA_DIR']).USER_DATA_DIR / "pcgw_cache")
    cfile = cdir / _slug_filename(game_title)
    stale_cache: dict[str, Any] | None = None

    if cfile.exists():
        try:
            cached = json.loads(cfile.read_text(encoding="utf-8"))
            fetched_ts = float(cached.get("_cached_at_epoch", 0) or 0)
            age_ok = (time.time() - fetched_ts) < ttl_sec if fetched_ts > 0 else False
            if offline_only or age_ok:
                cached["source"] = "cache"
                return cached
            stale_cache = cached
        except (OSError, json.JSONDecodeError, ValueError):
            pass

    if offline_only:
        return {"title": game_title, "found": False, "source": "offline", "hints": {}}

    try:
        search_params = urllib.parse.urlencode(
            {"action": "opensearch", "search": game_title, "limit": 3, "format": "json"}
        )
        req = urllib.request.Request(f"{API_URL}?{search_params}", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            search_data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        titles = search_data[1] if isinstance(search_data, list) and len(search_data) > 1 else []
        if not titles:
            return stale_cache or {"title": game_title, "found": False, "source": "pcgw_api", "hints": {}}
        matched = titles[0]
        url = (
            search_data[3][0]
            if len(search_data) > 3 and search_data[3]
            else f"https://www.pcgamingwiki.com/wiki/{urllib.parse.quote(matched.replace(' ', '_'))}"
        )

        # Primary: action=query&prop=revisions (note: action=cargoquery returns permissiondenied unauthenticated)
        q_params = urllib.parse.urlencode(
            {
                "action": "query",
                "titles": matched,
                "prop": "revisions",
                "rvprop": "content",
                "rvslots": "main",
                "format": "json",
            }
        )
        req2 = urllib.request.Request(f"{API_URL}?{q_params}", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req2, timeout=timeout_sec) as resp2:
            q_data = json.loads(resp2.read().decode("utf-8", errors="ignore"))
        wikitext = _extract_revision_wikitext(q_data)

        # Fallback: action=parse&prop=wikitext
        if not wikitext:
            parse_params = urllib.parse.urlencode(
                {"action": "parse", "page": matched, "prop": "wikitext", "format": "json"}
            )
            req3 = urllib.request.Request(f"{API_URL}?{parse_params}", headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req3, timeout=timeout_sec) as resp3:
                parse_data = json.loads(resp3.read().decode("utf-8", errors="ignore"))
            wikitext = parse_data.get("parse", {}).get("wikitext", {}).get("*", "")

        result = {
            "title": game_title,
            "matched_page": matched,
            "url": url,
            "found": bool(wikitext),
            "source": "pcgw_api",
            "_cached_at_epoch": int(time.time()),
            "hints": _extract_wiki_hints(wikitext),
        }
        cdir.mkdir(parents=True, exist_ok=True)
        cfile.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return result
    except Exception as exc:
        if stale_cache is not None:
            stale_cache["source"] = "stale_cache"
            return stale_cache
        return {
            "title": game_title,
            "found": False,
            "source": "error",
            "error": str(exc),
            "hints": {},
        }
