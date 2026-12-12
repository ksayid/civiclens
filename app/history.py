"""Legislative history of a council item, from its official IQM2 legislation page (Tavily Extract).

Each history row: "[May 27, 2026 11:00 AM](/Citizens/Detail_Meeting.aspx?ID=4267) ... | Zoning Committee | Regular ... |
... RESULT: | FAVORABLE [5 TO 0] |". Action text is kept verbatim; a row without a RESULT keeps its action sentence.
"""

from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from . import tavily_client
from .agendas import BASE
from .models import Evidence, RecordAction

ET = ZoneInfo("America/New_York")
ROW_RE = re.compile(
    r"\[(?P<date>[A-Z][a-z]{2} \d{1,2}, \d{4} \d{1,2}:\d{2} [AP]M)\]\(/Citizens/Detail_Meeting\.aspx\?ID=(?P<mid>\d+)\)"
    r"[^|]*\|\s*(?P<body>[^|]+?)\s*\|\s*(?P<type>[^|]+?)\s*\|(?P<rest>.*?)"
    r"(?=\[[A-Z][a-z]{2} \d{1,2}, \d{4} \d{1,2}:\d{2} [AP]M\]\(/Citizens/Detail_Meeting|\Z)", re.S)
RESULT_RE = re.compile(r"RESULT:\s*\|\s*([^|]+?)\s*\|")
ACTION_RE = re.compile(r"\|\s*([A-Z][A-Z0-9 ;,.'()/-]{8,}?)\s*\|")


def legi_url(detail_url: str | None) -> str | None:
    m = re.search(r"[?&]ID=(\d+)", detail_url or "")
    return f"{BASE}Detail_LegiFile.aspx?ID={m.group(1)}" if m else None


def parse_history(raw: str, url: str, retrieved_at: str, legislation_id: str) -> tuple[list[RecordAction], list[Evidence]]:
    actions, evidence, seen = [], [], set()
    for r in ROW_RE.finditer(raw):
        mid, body = r["mid"], " ".join(r["body"].split())
        if mid in seen or body.lower() in ("video", ""):
            continue
        rest = r["rest"].replace("\n", " ")
        res = RESULT_RE.search(rest)
        act = ACTION_RE.search(rest.split("RESULT:")[0])
        text = (res.group(1) if res else act.group(1) if act else "").strip()
        if not text:
            continue  # nothing recorded for this row: leave it out, never invent
        seen.add(mid)
        when = datetime.strptime(r["date"], "%b %d, %Y %I:%M %p").replace(tzinfo=ET).isoformat()
        ev = Evidence(id=f"history-{legislation_id}-{mid}", url=url, title=f"{legislation_id} legislative history · {body} · {r['date']}",
                      quote=f"{r['date']} | {body} | {r['type'].strip()} | " + (f"RESULT: {text}" if res else text),
                      retrieved_at=retrieved_at, kind="official_agenda")
        evidence.append(ev)
        actions.append(RecordAction(date=when, body=body, action=text, meeting_id=mid, evidence_id=ev.id))
    actions.sort(key=lambda a: a.date)
    drafts = "draft Draft" in raw
    return actions, evidence if not drafts else evidence


def fetch_history(detail_url: str | None, legislation_id: str) -> tuple[list[RecordAction], list[Evidence], bool]:
    """-> (actions, evidence, minutes_marked_draft). Raises on fetch failure (caller treats it as optional)."""
    url = legi_url(detail_url)
    if not url:
        return [], [], False
    r = tavily_client.call("extract", urls=[url], extract_depth="basic", format="markdown")
    res = r["result"].get("results") or []
    if not res:
        raise RuntimeError(f"Tavily could not fetch {url}")
    raw = res[0].get("raw_content") or ""
    actions, evidence = parse_history(raw, url, r["retrieved_at"], legislation_id)
    return actions, evidence, "draft Draft" in raw
