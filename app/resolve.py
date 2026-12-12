"""Deterministic case resolution (spec 6C). Exact normalized identifiers first; never fuzzy-match identity."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from .models import AgendaItem

SUFFIX = {"ROAD": "RD", "STREET": "ST", "AVENUE": "AVE", "DRIVE": "DR", "LANE": "LN", "BOULEVARD": "BLVD",
          "PARKWAY": "PKWY", "PLACE": "PL", "COURT": "CT", "CIRCLE": "CIR", "TERRACE": "TER", "HIGHWAY": "HWY",
          "TRAIL": "TRL", "WAY": "WAY", "SQUARE": "SQ"}
DIRS = {"NORTHEAST": "NE", "NORTHWEST": "NW", "SOUTHEAST": "SE", "SOUTHWEST": "SW"}
ZCASE = re.compile(r"^([ZUV])\s*-?\s*(\d{2})\s*-?\s*0*(\d{1,3})$")
LEG = re.compile(r"^(\d{2})\s*-?\s*([ORC])\s*-?\s*(\d{4})$")


def _dash(s: str) -> str:
    return s.strip().upper().replace("–", "-").replace("—", "-")


def norm_zoning(s: str | None) -> str | None:
    m = ZCASE.match(_dash(s or ""))
    return f"{m[1]}-{m[2]}-{int(m[3])}" if m else None


def norm_legislation(s: str | None) -> str | None:
    m = LEG.match(_dash(s or ""))
    return f"{m[1]}-{m[2]}-{m[3]}" if m else None


def norm_address(s: str | None) -> tuple[str, str] | None:
    """-> (house number, street words without suffix/direction), or None if there is no house number."""
    words = re.sub(r"[^A-Z0-9 ]", " ", _dash(s or "")).split()
    words = [DIRS.get(w, w) for w in words]
    if not words or not words[0].isdigit():
        return None
    street = [w for w in words[1:] if w not in SUFFIX and w not in SUFFIX.values() and w not in DIRS.values()]
    return words[0], " ".join(street)


def norm_addresses(s: str | None) -> list[tuple[str, str]]:
    """'2400 Leila Lane And 2413 Leila Lane SE' or '2400 AND 2413 LEILA LN' -> [(2400, LEILA), (2413, LEILA)]."""
    chunks = [c for c in re.split(r"\s+(?:AND|&)\s+|\s*&\s*", _dash(s or "")) if c.strip()]
    out, pending = [], []
    for c in chunks:
        a = norm_address(c)
        if a and a[1]:
            out += [(n, a[1]) for n in pending] + [a]
            pending = []
        elif c.strip().isdigit():
            pending.append(c.strip())
    return out


def classify(query: str) -> tuple[str, str]:
    q = query.strip()
    if (z := norm_zoning(q)):
        return "zoning", z
    if (l := norm_legislation(q)):
        return "legislation", l
    if norm_address(q):
        return "address", q
    return "street_or_text", q


def _future_first(items: list[AgendaItem]) -> list[AgendaItem]:
    now = datetime.now(timezone.utc)
    def key(i: AgendaItem):  # upcoming meetings soonest first, then past meetings most recent first, undated last
        t = datetime.fromisoformat(i.meeting.starts_at) if i.meeting.starts_at else None
        if t is None:
            return (2, 0.0)
        return (0, t.timestamp()) if t >= now else (1, -t.timestamp())
    return sorted(items, key=key)


def resolve(query: str, items: list[AgendaItem]) -> dict:
    """-> {status: matched|ambiguous|not_found, kind, matches: [AgendaItem] (soonest upcoming, then latest past)}"""
    kind, q = classify(query)
    if kind == "zoning":
        hits = [i for i in items if norm_zoning(i.zoning_case_id) == q]
    elif kind == "legislation":
        hits = [i for i in items if i.legislation_id == q]
    elif kind == "address":
        num, street = norm_address(q)
        hits = [i for i in items if (num, street) in norm_addresses(i.property_address)]
        if not hits:  # same street, different number: possible matches only, never a verified match
            near = [i for i in items if any(a[1] == street for a in norm_addresses(i.property_address))]
            return {"status": "ambiguous" if near else "not_found", "kind": kind, "matches": _future_first(near)}
    else:
        street = " ".join(w for w in re.sub(r"[^A-Z0-9 ]", " ", _dash(q)).split() if w not in SUFFIX and w not in SUFFIX.values() and w not in DIRS.values() and w not in DIRS)
        near = [i for i in items if street and any(a[1] == street for a in norm_addresses(i.property_address))]
        return {"status": "ambiguous" if near else "not_found", "kind": kind, "matches": _future_first(near)}
    hits = _future_first(hits)
    # A case number re-filed under a new legislation number is still one case (latest filing first); a legislation
    # number or address that maps to two different cases is ambiguous.
    cases = ({norm_zoning(i.zoning_case_id) for i in hits} if kind == "zoning"
             else {(i.legislation_id, norm_zoning(i.zoning_case_id)) for i in hits})
    status = "matched" if len(cases) == 1 else ("ambiguous" if hits else "not_found")
    return {"status": status, "kind": kind, "matches": hits}
