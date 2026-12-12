"""Decided case Z-26-21 / 26-O-1218: past agenda item + verbatim legislative history."""
import json
from pathlib import Path

from app.agendas import parse_meeting
from app.card import STATUS_ADOPTED, STATUS_LISTED, STATUS_PAST, status_for
from app.history import legi_url, parse_history
from app.resolve import resolve

FX = Path(__file__).parent / "fixtures"


def test_past_item_parsed_with_recorded_action():
    fx = json.loads((FX / "iqm2_4267.json").read_text())
    meeting, items, _ = parse_meeting("4267", fx["url"], fx["title"], fx["raw_content"], fx["retrieved_at"])
    assert meeting.committee == "Zoning Committee" and meeting.starts_at == "2026-05-27T11:00:00-04:00"
    item = next(i for i in items if i.legislation_id == "26-O-1218")
    assert item.zoning_case_id == "Z-26-21" and item.property_address == "3012 Arden Road NW"
    assert item.recorded_action == "Favorable [Unanimous]"
    assert resolve("Z-26-21", items)["status"] == "matched"
    assert legi_url(item.detail_url).endswith("Detail_LegiFile.aspx?ID=39916")


def test_history_rows_verbatim_and_chronological():
    fx = json.loads((FX / "iqm2_legi_39916.json").read_text())
    actions, evidence = parse_history(fx["raw_content"], fx["url"], fx["retrieved_at"], "26-O-1218")
    pairs = [(a.body, a.action, a.meeting_id) for a in actions]
    assert ("Zoning Committee", "FAVORABLE [5 TO 0]", "4267") in pairs
    assert ("Atlanta City Council", "ADOPTED [13 TO 0]", "4411") in pairs
    assert [a.date for a in actions] == sorted(a.date for a in actions)
    ids = {e.id for e in evidence}
    assert all(a.evidence_id in ids for a in actions)
    assert all(a.action in e.quote for a in actions for e in evidence if e.id == a.evidence_id)
    assert status_for(False, actions) == STATUS_ADOPTED
    assert status_for(True, actions) == STATUS_LISTED
    assert status_for(False, [a for a in actions if a.body != "Atlanta City Council"]) == STATUS_PAST
