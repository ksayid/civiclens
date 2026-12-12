"""Deterministic .ics from verified meeting fields only (spec 6F). No event for an unknown or past hearing."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from .models import AgendaItem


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


def build_ics(item: AgendaItem, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    if not item.meeting.starts_at:
        raise ValueError("No verified start time for this meeting")
    start = datetime.fromisoformat(item.meeting.starts_at)
    if start <= now:
        raise ValueError("This hearing is in the past")
    case = " / ".join(x for x in [item.zoning_case_id, item.legislation_id] if x)
    loc = item.meeting.location or "Atlanta City Hall, 55 Trinity Ave SW, Atlanta, GA 30303 (room not listed)"
    desc = (f"{case}: {item.property_address or ''}\n{item.raw_item_text[:300]}\n\n"
            f"Official agenda: {item.meeting.url}\nEnd time is not published. Confirm participation rules before attending.")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//CivicLens//Atlanta//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{uuid.uuid5(uuid.NAMESPACE_URL, item.meeting.url + (item.legislation_id or ''))}@civiclens",
        f"DTSTAMP:{now.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}",
        f"DTSTART:{start.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}",
        f"SUMMARY:{_esc(f'{item.meeting.committee}: {case}')}",
        f"LOCATION:{_esc(loc)}",
        f"DESCRIPTION:{_esc(desc)}",
        f"URL:{item.meeting.url}",
        "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Hearing reminder", "TRIGGER:-PT1H", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(_fold(l) for l in lines) + "\r\n"
