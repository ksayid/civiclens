"""Agenda ingestion: Tavily Map (discover) + Extract (official text) -> parsed items -> local JSON snapshot.

The snapshot is a build/demo cache, not a database. Run `uv run python -m scripts.ingest` to refresh it.
"""

from __future__ import annotations

import html
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from . import tavily_client
from .models import AgendaItem, Evidence, Meeting

BASE = "https://atlantacityga.iqm2.com/Citizens/"
CALENDAR_URL = BASE + "Calendar.aspx"
SNAPSHOT = Path(__file__).resolve().parent.parent / "data" / "agenda_snapshot.json"
ET = ZoneInfo("America/New_York")

# Seed hints from the Build Day research (Dec 14-16 committee meetings). Verified at parse time from each page's title.
SEED_MEETING_IDS = ["4280", "4351", "4341", "4434", "4302"]

ITEM_RE = re.compile(
    r"\[(?P<leg>\d{2}-[ORC]-\d{4})\s*:\s*(?P<body>[^\]]+?)\]\((?P<href>(?:https://atlantacityga\.iqm2\.com/Citizens/)?Detail_LegiFile\.aspx\?[^)\s]*)\)"
)
ZCASE_RE = re.compile(r"^(?P<z>[ZUV]-\d{2}-\d{1,3})\b[\s:-]*")
TITLE_RE = re.compile(
    r"(?P<date>\d{4}/\d{2}/\d{2}) (?P<time>\d{1,2}:\d{2} [AP]M) (?P<name>.+?)(?: - Web Outline|$)"
)
ADDR_RE = re.compile(r"LOCATED AT (?P<a>.+?)(?:,? FRONTING|,? BEING|;|\.\s)", re.I)
NPU_RE = re.compile(r"\bNPU[\s-]+(?P<n>[A-Z])\b")
DIST_RE = re.compile(r"COUNCIL DISTRICT (?P<d>\d{1,2})\b")
# Names only: stop at ";", before ", NPU"/" NPU", or at the item's closing "]". Never cross into NPU/district or the next item.
PRIVATE_RE = re.compile(r"\b(?:OWNERS?|APPLICANTS?)\s*:\s*[^;\]]*?(?=\s*;|,?\s*\bNPU\b|\]|$);?\s*", re.I)
LOCATION_RE = re.compile(r"(Council Chambers?|Committee Room\s*\d+)", re.I)


def meeting_url(meeting_id: str) -> str:
    return f"{BASE}Detail_Meeting.aspx?ID={meeting_id}"


def discover() -> list[str]:
    """Tavily Map over the council calendar -> the call's record {url, urls_found, ids, retrieved_at, cached, error}.

    Today Map returns 0 URLs for this calendar, so ingest uses SEED_MEETING_IDS and says so. A replay-mode cache miss
    raises; it is never read as "0 found". Other errors are recorded in `error`, not hidden.
    """
    try:
        r = tavily_client.call("map", url=CALENDAR_URL, max_depth=1, limit=60,
                               select_paths=[r"/Citizens/Detail_Meeting\.aspx.*"], allow_external=False)
    except tavily_client.CacheMiss:
        raise
    except Exception as exc:
        return {"url": CALENDAR_URL, "urls_found": None, "ids": [], "retrieved_at": None, "cached": False,
                "error": f"{type(exc).__name__}: {exc}"}
    urls = r["result"].get("results", [])
    ids = sorted(set(re.findall(r"Detail_Meeting\.aspx\?ID=(\d+)", " ".join(urls))))
    return {"url": CALENDAR_URL, "urls_found": len(urls), "ids": ids, "retrieved_at": r["retrieved_at"],
            "cached": r["cached"], "error": None}


def _clean(text: str) -> str:
    text = html.unescape(text)
    text = PRIVATE_RE.sub("", text)  # never show private individuals' names
    return re.sub(r"\s+", " ", text).strip(" ;,")


def _address(body: str) -> str | None:
    m = ADDR_RE.search(body)
    if not m:
        return None
    parts = [p.strip() for p in m.group("a").split(",")]
    kept = [parts[0]]
    for p in parts[1:]:  # keep ", NE" and ", AND 2413 X ST"; stop at clauses like ", FROM THE ..."
        if re.fullmatch(r"(NE|NW|SE|SW|NORTHEAST|NORTHWEST|SOUTHEAST|SOUTHWEST)", p, re.I) or re.match(r"(AND|&)?\s*\d+\s", p, re.I):
            kept.append(p)
        else:
            d = re.match(r"(NE|NW|SE|SW)\b", p, re.I)  # "NW (AKA AS 3030 ...": keep the direction, drop the aside
            if d:
                kept.append(d.group(1))
            break
    a = re.sub(r"\s+", " ", " ".join(kept)).title()
    return re.sub(r"\b(Ne|Nw|Se|Sw)\b", lambda d: d.group(1).upper(), a)


def parse_meeting(meeting_id: str, url: str, title: str, raw: str, retrieved_at: str) -> tuple[Meeting, list[AgendaItem], list[Evidence]]:
    """Parse one IQM2 meeting page (Tavily Extract markdown) into a Meeting, its items and evidence."""
    m = TITLE_RE.search(title or "") or TITLE_RE.search(raw[:3000])
    starts_at, committee = None, "Atlanta City Council meeting"
    if m:
        dt = datetime.strptime(f"{m['date']} {m['time']}", "%Y/%m/%d %I:%M %p").replace(tzinfo=ET)
        starts_at = dt.isoformat()
        committee = re.sub(r"\s+(Regular|Special|Called|Work)\b.*$", "", m["name"]).strip()
    loc = LOCATION_RE.search(raw)
    page_ev = Evidence(id=f"meeting-{meeting_id}", url=url, title=title or f"IQM2 meeting {meeting_id}",
                       quote=None, retrieved_at=retrieved_at, kind="official_agenda")
    meeting = Meeting(id=meeting_id, committee=committee, starts_at=starts_at,
                      location=loc.group(1) if loc else None, source_id=page_ev.id, url=url)
    items, evidence, seen = [], [page_ev], set()
    for im in ITEM_RE.finditer(raw):
        leg = im["leg"]
        if leg in seen:
            continue
        seen.add(leg)
        body = _clean(im["body"])
        z = ZCASE_RE.match(body)
        ev = Evidence(id=f"item-{meeting_id}-{leg}", url=urljoin(BASE, html.unescape(im["href"])),  # advanced Extract gives absolute links, basic relative
                      title=f"{leg} · {committee}", quote=body[:400], retrieved_at=retrieved_at, kind="official_agenda")
        evidence.append(ev)
        npu, dist = NPU_RE.search(body), DIST_RE.search(body)
        after = re.match(r"\s*([A-Z][A-Za-z]+(?: [A-Za-z]+){0,4}(?: \[[^\]|]+\])?)\s*\|", raw[im.end():im.end() + 120])
        items.append(AgendaItem(
            zoning_case_id=z["z"] if z else None, legislation_id=leg, property_address=_address(body),
            raw_item_text=body, meeting=meeting, npu=npu["n"] if npu else None, district=dist["d"] if dist else None,
            evidence_ids=[ev.id, page_ev.id], detail_url=ev.url, recorded_action=after.group(1) if after else None))
    return meeting, items, evidence


def ingest(meeting_ids: list[str] | None = None) -> dict:
    """Map (discover) + one batched Extract of the meeting pages -> snapshot dict, saved to data/."""
    map_call = discover()
    found = map_call["ids"]
    ids = meeting_ids or sorted(set(SEED_MEETING_IDS) | (set(found) & set(SEED_MEETING_IDS)))
    # One Extract per page: a batched call returned truncated item text (lost NPU/district on 26-O-1702).
    from concurrent.futures import ThreadPoolExecutor

    def one(mid):
        try:
            r = tavily_client.call("extract", urls=[meeting_url(mid)], extract_depth="basic", format="markdown")
            if not r["result"].get("results"):  # retry a failed page once, on its own, with advanced extraction
                r = tavily_client.call("extract", urls=[meeting_url(mid)], extract_depth="advanced", format="markdown")
            return mid, r
        except tavily_client.CacheMiss:  # replay miss: raise, never fall back to anything
            raise
        except Exception as exc:  # a failed page is reported, never fabricated
            return mid, exc
    meetings, items, evidence, failed, times, cached = [], [], [], [], [], []
    with ThreadPoolExecutor(5) as pool:
        for mid, r in pool.map(one, ids):
            if isinstance(r, Exception) or not r["result"].get("results"):
                failed.append(meeting_url(mid))
                continue
            page = r["result"]["results"][0]
            mt, its, evs = parse_meeting(mid, page["url"], page.get("title") or "", page.get("raw_content") or "", r["retrieved_at"])
            meetings.append(mt.model_dump()); items += [i.model_dump() for i in its]; evidence += [e.model_dump() for e in evs]
            times.append(r["retrieved_at"]); cached.append(r["cached"])
    r = {"retrieved_at": min(times) if times else None, "cached": all(cached) if cached else False}
    snap = {"retrieved_at": r["retrieved_at"], "from_cache": r["cached"], "map_found": found, "map_call": map_call,
            "discovery": "mapped" if set(found) & set(ids) else "seeded",
            "coverage": {"loaded": len(meetings), "expected": len(ids),
                         "label": f"{len(meetings)} of {len(ids)} committees", "missing_urls": failed},
            "meetings": meetings, "items": items, "evidence": evidence, "failed_urls": failed}
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(json.dumps(snap, indent=1))
    return snap


def load_snapshot() -> dict | None:
    return json.loads(SNAPSHOT.read_text()) if SNAPSHOT.exists() else None
