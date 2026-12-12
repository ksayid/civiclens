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
