"""Deterministic .ics from verified meeting fields only (spec 6F). No event for an unknown or past hearing.

Same parsed record + same retrieval time -> byte-identical file: DTSTAMP is when the official agenda was retrieved
(not the download time) and UID is derived from the meeting URL + legislation ID. No DTEND: the agenda publishes none.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from .models import AgendaItem


class NoCalendar(ValueError):
    """No .ics for this item; the message is the reason shown to the user."""


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    out, b = [], line.encode()
    while len(b) > 75:
        cut = 75
        while (b[cut] & 0xC0) == 0x80:  # don't split a UTF-8 character
            cut -= 1
        out.append(b[:cut].decode()); b = b" " + b[cut:]
    out.append(b.decode())
    return "\r\n".join(out)


def _utc(dt: datetime | str) -> str:
    dt = datetime.fromisoformat(dt) if isinstance(dt, str) else dt
    return f"{dt.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}"


def build_ics(item: AgendaItem, now: datetime | None = None, dtstamp: datetime | str | None = None) -> str:
    """`now` is only for the past-hearing check; pass the snapshot's retrieved_at as `dtstamp` (falls back to now)."""
    now = now or datetime.now(timezone.utc)
    m = item.meeting
    if not m.starts_at:
        raise NoCalendar(f"No calendar file: the official agenda for the {m.committee} lists no start time.")
    start = datetime.fromisoformat(m.starts_at)
    if start <= now:
        raise NoCalendar(f"No calendar file: this {m.committee} hearing ({m.starts_at}) has already taken place.")
    ids = " / ".join(x for x in [item.zoning_case_id, item.legislation_id] if x)
    head = [f"Zoning case: {item.zoning_case_id}" if item.zoning_case_id else None,
            f"Legislation: {item.legislation_id}" if item.legislation_id else None,
            f"Property: {item.property_address}" if item.property_address else None,
            f"Official agenda: {m.url}"]
    desc = ("\n".join(x for x in head if x) + "\n\n" + item.raw_item_text[:300] +
            "\n\nEnd time is not published. Confirm participation rules on the official agenda before attending.")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//CivicLens//Atlanta//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{uuid.uuid5(uuid.NAMESPACE_URL, m.url + '#' + (item.legislation_id or item.zoning_case_id or ''))}@civiclens",
        f"DTSTAMP:{_utc(dtstamp or now)}",
        f"DTSTART:{_utc(start)}",
        f"SUMMARY:{_esc(f'{m.committee}: {ids}')}",
        f"LOCATION:{_esc(m.location or 'Room not listed on the official agenda')}",
        f"DESCRIPTION:{_esc(desc)}",
        f"URL:{m.url}",
        "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Hearing in 1 hour", "TRIGGER:-PT1H", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(_fold(l) for l in lines) + "\r\n"
