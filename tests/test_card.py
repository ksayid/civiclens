"""P3: Claude's card draft is validated against our records before display."""
import json
from pathlib import Path

import pytest

from app.agendas import parse_meeting
from app.card import STATUS_LISTED, comment_problems, finalize, known_gaps, template_comment
from app.models import ClaudeCard, ClaudeClaim, Evidence, Meeting

FX = json.loads((Path(__file__).parent / "fixtures" / "iqm2_4280.json").read_text())


@pytest.fixture(scope="module")
def data():
    meeting, items, evidence = parse_meeting(FX["meeting_id"], FX["url"], FX["title"], FX["raw_content"], FX["retrieved_at"])
    by = {i.legislation_id: i for i in items}
    return by, evidence


def ev_for(item, evidence):
    return [e for e in evidence if e.id in item.evidence_ids]


def bad_draft(item):
    return ClaudeCard(
        zoning_case_id="U-99-1", legislation_id="26-O-9999", property_address="1 Fake St",
        proposal_summary="A permit request. See https://evil.example/x for details.",
        documented_status="Approved by the committee",
        next_listed_hearing=Meeting(id="x", committee="Made up", starts_at="2027-01-01T10:00:00-05:00", location="Moon", source_id="x", url="https://evil.example"),
        claims=[ClaudeClaim(text="Real claim.", evidence_ids=["item-4280-26-O-1700"], quote="SPECIAL USE PERMIT FOR A PERSONAL CARE HOME"),
                ClaudeClaim(text="Quote not in source.", evidence_ids=["item-4280-26-O-1700"], quote="unanimously approved"),
                ClaudeClaim(text="Unknown evidence.", evidence_ids=["made-up"], quote=None),
                ClaudeClaim(text="Deep quote.", evidence_ids=["item-4280-26-O-1700"], quote="DEPTH: 280 FEET")],
        questions_to_ask=["Q1?", "Q2?"],
        public_comment="I live next door and I support this.",
        uncertainties=["Something else."],
        evidence=[Evidence(id="fake", url="https://evil.example/doc", title="x", quote=None, retrieved_at="now", kind="local_context")])


def test_finalize_corrects_everything(data):
    by, evidence = data
    item = by["26-O-1700"]
    out, fixes = finalize(bad_draft(item), item=item, matches=[item], evidence=ev_for(item, evidence), future=True)
    assert (out["zoning_case_id"], out["legislation_id"], out["property_address"]) == ("U-26-19", "26-O-1700", "222 Kirkwood Road NE")
    assert out["documented_status"] == STATUS_LISTED
    assert out["next_listed_hearing"] == item.meeting
    texts = [c.text for c in out["claims"]]
    assert "Unknown evidence." not in texts and len(out["claims"]) == 3
    quotes = {c.text: c.quote for c in out["claims"]}
    assert quotes["Real claim."] and quotes["Quote not in source."] is None and quotes["Deep quote."] == "DEPTH: 280 FEET"
    assert "evil.example" not in out["proposal_summary"]
    assert all(e.url.startswith("https://atlantacityga.iqm2.com") for e in out["evidence"])
    assert 3 <= len(out["questions_to_ask"]) <= 5
    assert not comment_problems(out["public_comment"], item)
    assert any("ZRB" in u for u in out["uncertainties"])
    assert fixes


def test_known_gaps(data):
    by, _ = data
    assert any("ZRB" in g for g in known_gaps(by["26-O-1700"]))
    leila = by["26-O-1702"]
    assert (leila.npu, leila.district) == ("Z", "1")  # from the official text (redaction once swallowed it)
    assert not any("NPU or council district" in g for g in known_gaps(leila))
    incomplete = leila.model_copy(update={"npu": None, "district": None})
    assert any("does not list its NPU or council district" in g for g in known_gaps(incomplete))


@pytest.mark.parametrize("leg", ["26-O-1700", "26-O-1702"])
def test_template_comment_is_valid(data, leg):
    item = data[0][leg]
    text = template_comment(item, ["What conditions are proposed?", "Has NPU reviewed it?", "Where is the site plan?"])
    assert not comment_problems(text, item), (text, comment_problems(text, item))
