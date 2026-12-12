"""P2: vision fields route into the same resolver; unreadable case numbers ask the user instead of producing a card."""
import pytest

from app import claude, pipeline
from app.models import NoticeFields

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100
JPG = b"\xff\xd8\xff" + b"0" * 100


def fields(**kw):
    base = dict(input_type="notice_photo", sign_type=None, zoning_case_id=None, legislation_id=None, property_address=None,
                printed_hearing_date=None, printed_hearing_type=None, is_labelled_recreation=False, visible_text="",
                confidence="high", candidates=[])
    return NoticeFields(**(base | kw))


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(pipeline, "context_search", lambda item: [])


def run_with(monkeypatch, f, image=PNG, media_type="image/png"):
    monkeypatch.setattr(claude, "read_notice", lambda img, mt: f)
    return pipeline.run(image=image, media_type=media_type, use_claude=False, fresh=True)


def test_readable_id_resolves(monkeypatch):
    out = run_with(monkeypatch, fields(sign_type="U", zoning_case_id="U-26-019", is_labelled_recreation=True))
    c = out["card"]
    assert c["match_status"] == "matched" and c["legislation_id"] == "26-O-1700" and c["sign_type"] == "U"


def test_unreadable_id_asks_user_no_card(monkeypatch):
    out = run_with(monkeypatch, fields(sign_type="Z", confidence="low"), image=JPG, media_type="image/jpeg")
    c = out["card"]
    assert c["match_status"] == "needs_input" and c["zoning_case_id"] is None
    assert "Type the application number" in c["input_request"]
    assert not c["claims"] and c["next_listed_hearing"] is None and not c["evidence"]


def test_ambiguous_digit_returns_candidates_not_a_guess(monkeypatch):
    out = run_with(monkeypatch, fields(sign_type="U", zoning_case_id="U-26-19", confidence="low", candidates=["U-26-18"]))
    c = out["card"]
    assert c["match_status"] == "needs_input" and set(c["candidates"]) == {"U-26-18", "U-26-19"}


def test_malformed_id_is_not_routed(monkeypatch):
    out = run_with(monkeypatch, fields(sign_type="U", zoning_case_id="U-26-1?"))
    assert out["card"]["match_status"] == "needs_input"


def test_text_path_unchanged():
    out = pipeline.run(text="U-26-19", use_claude=False, fresh=True)
    assert out["card"]["match_status"] == "matched" and out["card"]["legislation_id"] == "26-O-1700"


@pytest.mark.parametrize("img,mt", [(b"GIF89a" + b"0" * 10, "image/gif"), (b"RIFF0000WEBP", "image/webp"),
                                    (PNG, "image/gif"), (b"\x89PNG\r\n\x1a\n" + b"0" * (5 * 1024 * 1024), "image/png")])
def test_rejects_non_jpeg_png_and_oversize(img, mt):
    with pytest.raises(claude.UnsupportedImage):
        claude.check_image(img, mt)
