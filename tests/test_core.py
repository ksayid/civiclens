import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.agendas import parse_meeting
from app.ics import build_ics
from app.resolve import norm_zoning, resolve

FX = json.loads((Path(__file__).parent / "fixtures" / "iqm2_4280.json").read_text())


@pytest.fixture(scope="module")
def parsed():
    return parse_meeting(FX["meeting_id"], FX["url"], FX["title"], FX["raw_content"], FX["retrieved_at"])


def test_meeting_metadata(parsed):
    meeting, items, _ = parsed
    assert meeting.committee == "Zoning Committee"
    assert meeting.starts_at == "2026-12-14T11:00:00-05:00"
    assert len(items) >= 10


def test_hero_item(parsed):
    _, items, evidence = parsed
    hero = next(i for i in items if i.legislation_id == "26-O-1700")
    assert hero.zoning_case_id == "U-26-19"
    assert hero.property_address == "222 Kirkwood Road NE"
    assert (hero.npu, hero.district) == ("O", "5")
    assert "PERSONAL CARE HOME" in hero.raw_item_text
    assert "OWNER" not in hero.raw_item_text and "APPLICANT" not in hero.raw_item_text  # names redacted
    assert {e.id for e in evidence} >= set(hero.evidence_ids)


@pytest.mark.parametrize("q", ["U-26-19", "u 26 019", "U–26–19", "26-O-1700", "222 Kirkwood Rd NE", "222 Kirkwood Road, Northeast"])
def test_resolve_hero(parsed, q):
    r = resolve(q, parsed[1])
    assert r["status"] == "matched", (q, r["status"])
    assert r["matches"][0].legislation_id == "26-O-1700"


def test_resolve_street_only_is_ambiguous(parsed):
    assert resolve("Kirkwood Road", parsed[1])["status"] == "ambiguous"
    assert resolve("230 Kirkwood Rd NE", parsed[1])["status"] in ("ambiguous", "not_found")


def test_resolve_not_found(parsed):
    assert resolve("Z-99-999", parsed[1])["status"] == "not_found"
    assert norm_zoning("U-26-019") == norm_zoning("U-26-19") == "U-26-19"


def test_ics(parsed):
    hero = next(i for i in parsed[1] if i.legislation_id == "26-O-1700")
    ics = build_ics(hero, now=datetime(2026, 12, 12, tzinfo=timezone.utc))
    assert "DTSTART:20261214T160000Z" in ics and "DTEND" not in ics and "UID:" in ics
    assert all(len(l.encode()) <= 75 for l in ics.split("\r\n"))
    with pytest.raises(ValueError):
        build_ics(hero, now=datetime(2026, 12, 15, tzinfo=timezone.utc))  # past hearing


def test_multi_address_and_clause_cut(parsed):
    _, items, _ = parsed
    leila = next(i for i in items if i.legislation_id == "26-O-1702")
    assert leila.zoning_case_id == "Z-26-70"
    for q in ["2400 Leila Ln SE", "2413 Leila Lane", "Z-26-70"]:
        r = resolve(q, items)
        assert r["status"] == "matched" and r["matches"][0].legislation_id == "26-O-1702", q
    assert all("From The" not in (i.property_address or "") for i in items)


def test_parse_accepts_absolute_legifile_links():
    """extract_depth=advanced (used for meeting 4351) returns absolute item links; basic returns relative ones."""
    raw = ("1.[26-C-5103 : A COMMUNICATION SUBMITTING AN APPOINTMENT.](https://atlantacityga.iqm2.com/Citizens/"
           "Detail_LegiFile.aspx?Frame=&MeetingID=4351&ID=41712&CssClass=) 2.[26-O-1424 : AN ORDINANCE.](Detail_LegiFile.aspx?ID=1)")
    _, items, ev = parse_meeting("4351", "u", "2026/12/14 01:00 PM Public Safety Committee Regular", raw, "t")
    assert [i.legislation_id for i in items] == ["26-C-5103", "26-O-1424"]
    assert ev[1].url == "https://atlantacityga.iqm2.com/Citizens/Detail_LegiFile.aspx?Frame=&MeetingID=4351&ID=41712&CssClass="
    assert ev[2].url == "https://atlantacityga.iqm2.com/Citizens/Detail_LegiFile.aspx?ID=1"
