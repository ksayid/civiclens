"""P4: deterministic .ics + optional context search that never blocks the card."""
import json
from functools import partial
from datetime import datetime, timedelta, timezone
from pathlib import Path

import icalendar
import pytest
from fastapi.testclient import TestClient

from app import entry, pipeline, tavily_client
from app.agendas import parse_meeting
from app.ics import NoCalendar, build_ics
from app.server import app

FX = json.loads((Path(__file__).parent / "fixtures" / "iqm2_4280.json").read_text())
NOW = datetime(2026, 12, 12, 20, 0, tzinfo=timezone.utc)
STAMP = FX["retrieved_at"]


@pytest.fixture(scope="module")
def items():
    return parse_meeting(FX["meeting_id"], FX["url"], FX["title"], FX["raw_content"], FX["retrieved_at"])[1]


@pytest.fixture(scope="module")
def hero(items):
    return next(i for i in items if i.legislation_id == "26-O-1700")


# ---- ICS ----------------------------------------------------------------------------------------------------------
def test_kirkwood_ics_parses_with_icalendar(hero):
    body = build_ics(hero, now=NOW, dtstamp=STAMP)
    assert "DTSTART:20261214T160000Z" in body
    cal = icalendar.Calendar.from_ical(body)
    [ev] = [c for c in cal.walk() if c.name == "VEVENT"]
    assert ev.decoded("dtstart") == datetime(2026, 12, 14, 16, 0, tzinfo=timezone.utc)  # 11:00 AM EST
    assert "dtend" not in ev and "duration" not in ev  # no end time is published
    assert str(ev["location"]) == "Council Chamber"
    desc = str(ev["description"])
    assert "U-26-19" in desc and "26-O-1700" in desc and FX["url"] in desc
    assert str(ev["summary"]) == "Zoning Committee: U-26-19 / 26-O-1700"
    [alarm] = [c for c in ev.walk() if c.name == "VALARM"]
    assert alarm.decoded("trigger") == timedelta(hours=-1)
    assert ev.decoded("dtstamp") == datetime.fromisoformat(STAMP)


def test_ics_is_deterministic_and_uids_unique(items, hero):
    assert build_ics(hero, now=NOW, dtstamp=STAMP) == build_ics(hero, now=NOW + timedelta(hours=5), dtstamp=STAMP)
    uids = [icalendar.Calendar.from_ical(build_ics(i, now=NOW, dtstamp=STAMP)).walk("VEVENT")[0]["uid"] for i in items]
    assert len(set(uids)) == len(uids)


def test_no_file_for_past_or_unknown(hero):
    with pytest.raises(NoCalendar, match="already taken place"):
        build_ics(hero, now=datetime(2026, 12, 15, tzinfo=timezone.utc))
    unknown = hero.model_copy(update={"meeting": hero.meeting.model_copy(update={"starts_at": None})})
    with pytest.raises(NoCalendar, match="no start time"):
        build_ics(unknown, now=NOW)


def test_ics_route(monkeypatch, hero):
    client = TestClient(app)
    r = client.get("/api/ics", params={"case": "U-26-19"})
    if datetime.now(timezone.utc) < datetime(2026, 12, 14, 16, tzinfo=timezone.utc):
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/calendar")
        assert "DTSTART:20261214T160000Z" in r.text and 'filename="civiclens-U-26-19.ics"' in r.headers["content-disposition"]
    assert client.get("/api/ics", params={"case": "Z-99-999"}).status_code == 404
    amb = client.get("/api/ics", params={"case": "432 Inman St SW"})
    assert amb.status_code == 404 and "matches 2" in amb.json()["detail"]
    past = hero.model_copy(update={"meeting": hero.meeting.model_copy(update={"starts_at": "2026-01-05T11:00:00-05:00"})})
    monkeypatch.setattr(pipeline, "load_items", lambda: ([past], [], {"retrieved_at": STAMP}))
    r = client.get("/api/ics", params={"case": "26-O-1700"})
    assert r.status_code == 409 and "already taken place" in r.json()["detail"]


# ---- Context search -----------------------------------------------------------------------------------------------
def fake_search(results, calls):
    def call(tool, **args):
        calls.append((tool, args))
        return {"result": {"results": results}, "cached": False, "retrieved_at": STAMP, "credits": 1}
    return call


def test_context_queries_and_filter(monkeypatch, hero):
    results = [
        {"url": "https://news.example/a", "title": "Personal care home", "content": "Case U-26-019 heads to committee"},
        {"url": "https://npu.example/b", "title": "NPU-O minutes", "content": "SUP at 222 Kirkwood Rd NE discussed"},
        {"url": "https://x.example/c", "title": "Kirkwood news", "content": "Kirkwood Road NE repaving"},  # street only
        {"url": "https://x.example/d", "title": "Other", "content": "224 Kirkwood Road NE; U-26-190; 26-O-17000"},
        {"url": "https://atlantacityga.iqm2.com/x", "title": "26-O-1700", "content": "26-O-1700"},  # official, not context
        {"url": "https://news.example/a", "title": "dup", "content": "U-26-19"},
    ]
    calls = []
    monkeypatch.setattr(tavily_client, "call", fake_search(results, calls))
    ev = pipeline.context_search(hero)
    assert [e.url for e in ev] == ["https://news.example/a", "https://npu.example/b"]
    assert {e.kind for e in ev} == {"local_context"} and [e.id for e in ev] == ["ctx-0", "ctx-1"]
    assert 2 <= len(calls) <= 3
    for tool, args in calls:
        assert tool == "search" and args["search_depth"] == "basic"
        assert "include_domains" not in args and "time_range" not in args
    qs = [a["query"] for _, a in calls]
    assert any('"U-26-19"' in q for q in qs) and any('"26-O-1700"' in q for q in qs) and any('"222 Kirkwood"' in q for q in qs)


def test_address_keys():
    assert pipeline.address_keys("222 Kirkwood Road NE") == (["222"], "kirkwood")
    assert pipeline.address_keys("2400 and 2413 Leila Lane SE") == (["2400", "2413"], "leila")
    assert pipeline.address_keys("100 W Peachtree St NW") == (["100"], "peachtree")
    assert pipeline.address_keys(None) == ([], None)


def boom(tool, **args):
    raise RuntimeError("forced Tavily failure")


def test_forced_failure_still_returns_card(monkeypatch):
    monkeypatch.setattr(tavily_client, "call", boom)
    out = entry.build(text="U-26-19", use_claude=False)
    card = out["card"]
    assert card["match_status"] == "matched" and card["legislation_id"] == "26-O-1700"
    assert any(e["kind"] == "official_agenda" for e in card["evidence"])
    assert not any(e["kind"] == "local_context" for e in card["evidence"])
    assert any("context unavailable" in u.lower() and "RuntimeError" in u for u in card["uncertainties"])
    assert any(s["label"] == "Context search unavailable" and not s["ok"] for s in out["stages"])


def test_zero_results_adds_uncertainty(monkeypatch):
    monkeypatch.setattr(tavily_client, "call", fake_search([], []))
    card = entry.build(text="26-O-1700", use_claude=False)["card"]
    assert card["match_status"] == "matched"
    assert any("context unavailable" in u.lower() for u in card["uncertainties"])


def test_card_route_survives_failure(monkeypatch):
    monkeypatch.setattr(tavily_client, "call", boom)
    monkeypatch.setenv("RESULT_CACHE", "off")
    monkeypatch.setattr(entry, "build", partial(entry.build, use_claude=False))  # offline: no Claude call
    r = TestClient(app).post("/api/card", data={"text": "U-26-19"})
    assert r.status_code == 200
    card = r.json()["card"]
    assert card["match_status"] == "matched"
    assert any("context unavailable" in u.lower() for u in card["uncertainties"])
    if card["next_listed_hearing"]:
        assert card["ics_url"] == "/api/ics?case=26-O-1700"
