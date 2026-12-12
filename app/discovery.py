"""Find agendas for a case that is not in the loaded snapshot, with Tavily, and cache them once found.

1. Tavily Search, restricted to the City's IQM2 site, for official pages that print this case number / legislation
   number / address (a result is used only if its own text contains the identifier).
2. Tavily Extract of those meeting pages; each is parsed with `agendas.parse_meeting` (same parser, same redaction).
3. Follow the item's official legislation page: its meeting history lists every meeting that took the item up, and
   those meeting pages are extracted too, so the latest (or next) listing is known.
4. Only items whose own agenda text matches the identifier are kept. They are saved to data/discovered_agendas.json and
   merged into every later lookup, so a found case resolves without searching again (and in TAVILY_CACHE=only replay).

Nothing is inferred: no hearing, status or link comes from search snippets, only from parsed official pages.
"""

from __future__ import annotations

import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from . import agendas, tavily_client
from .models import AgendaItem, Evidence, Meeting
from .resolve import classify, norm_address, norm_addresses, norm_zoning

STORE = agendas.SNAPSHOT.parent / "discovered_agendas.json"
IQM2 = "atlantacityga.iqm2.com"
MAX_MEETINGS = 14  # meeting pages extracted per lookup (index + search hits + legislation history)
INDEX = agendas.SNAPSHOT.parent / "iqm2_meeting_index.json"  # case/legislation -> meeting ids (2023-2026), ids only
URL_MEETING_RE = re.compile(r"Detail_Meeting\.aspx\?ID=(\d+)|[?&]MeetingID=(\d+)")
URL_LEGI_RE = re.compile(r"Detail_LegiFile\.aspx\?\S*?[?&]ID=(\d+)")
HISTORY_MEETING_RE = re.compile(r"Detail_Meeting\.aspx\?ID=(\d+)")
_LOCK = threading.Lock()  # one writer at a time (concurrent requests)


def legi_url(legi_id: str) -> str:
    return f"{agendas.BASE}Detail_LegiFile.aspx?ID={legi_id}"


def _pattern(kind: str, q: str) -> re.Pattern:
    """How the identifier appears in official text. Case numbers are printed both as Z-26-21 and Z-26-021."""
    if kind == "zoning":
        letter, yy, n = q.split("-")
        return re.compile(rf"\b{letter}-{yy}-0*{int(n)}\b", re.I)
    if kind == "legislation":
        return re.compile(rf"\b{re.escape(q)}\b", re.I)
    num, street = norm_address(q)
    first = street.split()[0] if street else ""
    return re.compile(rf"\b{num}\s+{re.escape(first)}", re.I)


def queries(kind: str, q: str) -> list[str]:
    """IQM2 titles read '26-O-1218 : Z-26-21 AN ORDINANCE BY ZONING COMMITTEE ...'; meeting pages read
    '2026/05/27 11:00 AM Zoning Committee Regular Committee Meeting - Web Outline'. Mirror that wording."""
    if kind == "zoning":
        return [f"{q} AN ORDINANCE BY ZONING COMMITTEE", f'"{q}" Zoning Committee Regular Committee Meeting Web Outline']
    if kind == "legislation":
        return [f"{q} : AN ORDINANCE", f'"{q}" Committee Meeting Web Outline']
    return [f"{q.upper()} AN ORDINANCE BY ZONING COMMITTEE", f'"{q}" Zoning Committee Regular Committee Meeting Web Outline']


def _is_match(kind: str, q: str, item: AgendaItem) -> bool:
    """Exact identity only (spec 6C): never a near or fuzzy match."""
    if kind == "zoning":
        return norm_zoning(item.zoning_case_id) == q
    if kind == "legislation":
        return item.legislation_id == q
    return norm_address(q) in norm_addresses(item.property_address)


def _search(kind: str, q: str, pat: re.Pattern) -> tuple[set[str], set[str], list[str]]:
    """-> (meeting ids, legislation page ids, official URLs) from IQM2 results whose own text contains the identifier."""
    def one(query: str) -> dict:
        return tavily_client.call("search", query=query, include_domains=[IQM2], search_depth="advanced", max_results=10)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(one, queries(kind, q)))
    meetings, legis, urls = set(), set(), []
    for r in results:
        for x in r["result"].get("results", []):
            url = x.get("url") or ""
            if IQM2 not in url or not pat.search(f"{x.get('title') or ''} {x.get('content') or ''}"):
                continue
            urls.append(url)
            meetings |= {a or b for a, b in URL_MEETING_RE.findall(url)}
            legis |= set(URL_LEGI_RE.findall(url))
    return meetings, legis, list(dict.fromkeys(urls))


def _fetch_meeting(mid: str):
    """Same Extract call as agendas.ingest (shared disk cache). -> (Meeting, items, evidence) or None if it failed."""
    try:
        r = tavily_client.call("extract", urls=[agendas.meeting_url(mid)], extract_depth="basic", format="markdown")
    except tavily_client.CacheMiss:
        raise
    except Exception:
        return None
    pages = r["result"].get("results") or []
    if not pages:
        return None
    p = pages[0]
    return agendas.parse_meeting(mid, p["url"], p.get("title") or "", p.get("raw_content") or "", r["retrieved_at"])


def _history_meetings(legi_id: str) -> set[str]:
    """Meeting ids in the legislation page's meeting history (same Extract call as the history step)."""
    try:
        r = tavily_client.call("extract", urls=[legi_url(legi_id)], extract_depth="basic", format="markdown")
    except tavily_client.CacheMiss:
        raise
    except Exception:
        return set()
    pages = r["result"].get("results") or []
    return set(HISTORY_MEETING_RE.findall(pages[0].get("raw_content") or "")) if pages else set()


def _index_meetings(kind: str, q: str) -> set[str]:
    """Meeting ids that listed this case number (every filing: re-filed cases get a new legislation number) or legislation
    number, from the saved IQM2 index. Only ids: each page is still fetched and parsed from the official site."""
    if kind not in ("zoning", "legislation") or not INDEX.exists():
        return set()
    rows = json.loads(INDEX.read_text()).get("rows", [])
    key = "case" if kind == "zoning" else "leg"
    want = q if kind == "legislation" else norm_zoning(q)
    return {r["meeting_id"] for r in rows if (norm_zoning(r[key]) if kind == "zoning" else r[key]) == want}


def load() -> tuple[list[AgendaItem], list[Evidence]]:
    if not STORE.exists():
        return [], []
    d = json.loads(STORE.read_text())
    return [AgendaItem(**i) for i in d.get("items", [])], [Evidence(**e) for e in d.get("evidence", [])]


def _save(items: list[AgendaItem], evidence: list[Evidence], lookup_key: str, lookup: dict) -> None:
    with _LOCK:
        _save_locked(items, evidence, lookup_key, lookup)


def _save_locked(items: list[AgendaItem], evidence: list[Evidence], lookup_key: str, lookup: dict) -> None:
    d = json.loads(STORE.read_text()) if STORE.exists() else {"items": [], "evidence": [], "lookups": {}}
    have = {(i["meeting"]["id"], i["legislation_id"]) for i in d["items"]}
    d["items"] += [i.model_dump() for i in items if (i.meeting.id, i.legislation_id) not in have]
    ev_ids = {e["id"] for e in d["evidence"]}
    d["evidence"] += [e.model_dump() for e in evidence if e.id not in ev_ids]
    d["lookups"][lookup_key] = lookup
    STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=1))
    tmp.replace(STORE)


def find(query: str) -> dict:
    """Search + extract + parse. -> {searched, found: [legislation ids], meetings: [Meeting], urls}. Saves what it finds.
    Raises tavily_client.CacheMiss in replay mode when this lookup was never run live."""
    kind, q = classify(query)
    if kind not in ("zoning", "legislation", "address"):
        return {"searched": False, "found": [], "meetings": [], "urls": []}
    pat = _pattern(kind, q)
    meeting_ids, legi_ids, urls = _search(kind, q, pat)
    indexed = _index_meetings(kind, q)
    meeting_ids = indexed | meeting_ids

    parsed: dict[str, tuple] = {}

    def fetch(ids: set[str]) -> None:  # newest meeting ids first, so the latest listings survive the cap
        todo = sorted((i for i in ids if i not in parsed), key=int, reverse=True)[: max(0, MAX_MEETINGS - len(parsed))]
        with ThreadPoolExecutor(5) as pool:
            for mid, res in zip(todo, pool.map(_fetch_meeting, todo)):
                parsed[mid] = res

    def hits() -> list[AgendaItem]:
        return [i for res in parsed.values() if res for i in res[1] if _is_match(kind, q, i)]

    fetch(meeting_ids)
    # The item's own legislation page lists every meeting that took it up: fetch those too (latest/next listing).
    legi_ids |= {m for i in hits() for m in URL_LEGI_RE.findall(i.detail_url or "")}
    for lid in sorted(legi_ids)[:3]:
        fetch(_history_meetings(lid))

    found = hits()
    if found:
        keep_ev = {eid for i in found for eid in i.evidence_ids}
        evidence = [e for res in parsed.values() if res for e in res[2] if e.id in keep_ev]
        meetings = list({i.meeting.id: i.meeting for i in found}.values())
        _save(found, evidence, f"{kind}:{q}", {
            "query": query, "found_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "legislation_ids": sorted({i.legislation_id for i in found if i.legislation_id}),
            "meeting_ids": [m.id for m in meetings], "search_urls": urls, "index_meeting_ids": sorted(indexed, key=int),
        })
    else:
        meetings = []
    return {"searched": True, "found": sorted({i.legislation_id for i in found if i.legislation_id}),
            "meetings": meetings, "urls": urls}


def describe(result: dict) -> str:
    """One line for the progress list."""
    if not result["found"]:
        return "no official agenda found that lists this case"
    ms: list[Meeting] = sorted(result["meetings"], key=lambda m: m.starts_at or "")
    dates = ", ".join(f"{m.committee} {m.starts_at[:10]}" if m.starts_at else m.committee for m in ms[:4])
    return f"{', '.join(result['found'])} on {len(ms)} official agenda(s): {dates} · saved for next time"
