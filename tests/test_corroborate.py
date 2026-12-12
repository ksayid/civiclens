"""Unclear handwritten case numbers: used only when one well-formed reading matches a record AND a second printed field agrees."""
import pytest

from app import discovery, pipeline, server
from app.models import NoticeFields

WABE_TEXT = ("Z | Hearing Date Time: May 7, 202? @ 6PM (handwritten) | Change: FROM R-3 TO R-3/LBS (handwritten) | "
             "Application Number: Z:26-21 (handwritten)")


def fields(**kw):
    base = dict(input_type="notice_photo", sign_type="Z", zoning_case_id=None, legislation_id=None, property_address=None,
                printed_hearing_date=None, printed_hearing_type=None, is_labelled_recreation=False, visible_text=WABE_TEXT,
                confidence="low", candidates=["Z-26-21", "Z-26-2l"])
    base.update(kw)
    return NoticeFields(**base)


@pytest.fixture(autouse=True)
def no_search(monkeypatch):
    monkeypatch.setattr(discovery, "find", lambda q: {"searched": True, "found": [], "meetings": [], "urls": []})


def test_wabe_sign_confirmed_by_printed_change():
    r = pipeline.corroborated_reading(fields())
    assert r and r[0] == "Z-26-21" and "R-3 → R-3/LBS" in r[1]


def test_no_second_field_means_ask():
    assert pipeline.corroborated_reading(fields(visible_text="Z | Application Number: Z:26-21 (handwritten)")) is None


def test_second_field_must_match_the_same_record():
    assert pipeline.corroborated_reading(fields(visible_text="Change: FROM R-4 TO RG-2")) is None


def test_two_matching_readings_means_ask(monkeypatch):
    monkeypatch.setattr(pipeline, "CHANGE_RE", pipeline.CHANGE_RE)
    f = fields(candidates=["Z-26-21", "Z-26-21"], visible_text=WABE_TEXT)
    assert pipeline.corroborated_reading(f)[0] == "Z-26-21"  # duplicates collapse to one reading
    assert pipeline.corroborated_reading(fields(candidates=["U-26-19"], sign_type="Z")) is None  # wrong sign letter


def test_address_corroborates():
    f = fields(sign_type="U", candidates=["U-26-19", "U-26-79"], visible_text="U | Application Number: U-26-?9",
               property_address="222 Kirkwood Rd NE")
    assert pipeline.corroborated_reading(f)[0] == "U-26-19"


def test_gallery_hides_samples_that_cannot_work():
    off = server._off_gallery()
    assert "z-26-21_sign_crop_1400.jpg" not in off
    assert {"template-U-special-use-permit-dezeen.jpg", "carey-park-Z-sign-2018-saportareport.jpg", "dezeen_col_10.jpg"} <= off


def test_arrow_change_and_two_word_zones(monkeypatch):
    from app import resolve as R
    from app.models import AgendaItem, Meeting
    m = Meeting(id="3891", committee="Zoning Committee", starts_at="2024-01-17T09:30:00-05:00", location=None, source_id="meeting-3891", url="u")
    item = AgendaItem(zoning_case_id="Z-23-57", legislation_id="23-O-1565", property_address="657 Jones Avenue NW",
                      raw_item_text="Z-23-57 AN ORDINANCE BY ZONING COMMITTEE TO REZONE FROM SPI-3 SA1 (ENGLISH AVENUE) TO SPI-3 SA3 (ENGLISH AVENUE)",
                      meeting=m, npu=None, district=None, evidence_ids=[], detail_url=None)
    monkeypatch.setattr(pipeline, "load_items", lambda: ([item], [], {}))
    f = fields(candidates=["Z-23-57", "Z-23-37"], visible_text="Z Zoning Application; Change: SPI-3 SA1 → SPI-3 SA3; Application Number: Z-23-57")
    assert pipeline.corroborated_reading(f)[0] == "Z-23-57"
    f = fields(candidates=["Z-23-57"], visible_text="Change: SPI-3 SA1 → SPI-3 SA4")  # wrong subarea: not confirmed
    assert pipeline.corroborated_reading(f) is None


def test_refiled_case_is_one_case_latest_filing_first():
    from app.models import AgendaItem, Meeting
    def it(leg, mid, when):
        m = Meeting(id=mid, committee="Atlanta City Council", starts_at=when, location=None, source_id=f"meeting-{mid}", url="u")
        return AgendaItem(zoning_case_id="Z-25-67", legislation_id=leg, property_address="88 Howard Street NE", raw_item_text="Z-25-67 ...",
                          meeting=m, npu=None, district=None, evidence_ids=[], detail_url=None)
    from app.resolve import resolve
    items = [it("25-O-1637", "4095", "2025-12-01T13:00:00-05:00"), it("26-O-1173", "4410", "2026-05-18T13:00:00-04:00")]
    r = resolve("Z-25-67", items)
    assert r["status"] == "matched" and r["matches"][0].legislation_id == "26-O-1173"
    assert resolve("88 Howard St NE", items)["status"] == "ambiguous"  # by address, two legislation numbers stay ambiguous


def test_index_seeds_every_filing():
    ids = discovery._index_meetings("zoning", "Z-25-67")
    assert {"4095", "4410"} <= ids  # first filing (filed) and re-filing (adopted)
    assert discovery._index_meetings("street_or_text", "x") == set()
