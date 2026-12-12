"""Area search: pure helpers only (no network). Live GIS behaviour is covered by fixtures/area_*.json."""

from app.area import AreaDigest, DigestPoint, _agenda_address, _soften_caps, _year, check_digest, polygon_distance_ft

SQUARE = [[[-84.001, 33.999], [-83.999, 33.999], [-83.999, 34.001], [-84.001, 34.001], [-84.001, 33.999]]]


def test_point_inside_polygon_is_zero():
    assert polygon_distance_ft(-84.0, 34.0, SQUARE) == (0.0, True)


def test_point_outside_polygon_distance():
    d, inside = polygon_distance_ft(-84.0, 34.002, SQUARE)  # 0.001 deg north of the top edge ~ 364 ft
    assert not inside and 330 < d < 400


def test_agenda_address_first_parcel_keeps_quadrant():
    assert _agenda_address("2400 Leila Lane And 2413 Leila Lane SE") == "2400 Leila Lane SE"
    assert _agenda_address("222 Kirkwood Road NE") == "222 Kirkwood Road NE"


def test_docket_year():
    assert _year("Z-26-070") == 2026 and _year("Z-01-070") == 2001 and _year("Z-99-001") == 1999 and _year(None) is None


def test_soften_caps_keeps_codes():
    t = _soften_caps("TO REZONE FROM R-4/BL (SINGLE FAMILY RESIDENTIAL) PURSUANT TO SECTION 16-06A.005(1)(G) NPU T")
    assert t.startswith("To rezone from R-4/BL (single family residential)") and "16-06A.005(1)(G)" in t and "NPU T" in t


def _d(points, headline="Two cases nearby.", qs=("What is next?",)):
    return AreaDigest(headline=headline, points=[DigestPoint(text=t, case_ids=i) for t, i in points], questions_to_ask=list(qs))


def test_digest_drops_unknown_ids_and_invented_ids():
    d, fixes = check_digest(_d([("Rezoning Z-25-067 nearby.", ["Z-25-067"]), ("Made up.", ["Z-99-999"]),
                                ("Mentions Z-11-111 too.", ["Z-25-067"])]), {"Z-25-067"})
    assert [p["text"] for p in d["points"]] == ["Rezoning Z-25-067 nearby."] and len(fixes) == 2


def test_digest_dates_must_be_listed_hearings():
    known, days = {"U-26-19"}, {"december 14"}
    ok, _ = check_digest(_d([("Heard on December 14.", ["U-26-19"])]), known, days)
    assert ok and len(ok["points"]) == 1
    bad, fixes = check_digest(_d([("Heard on December 15 at 11:00 AM.", ["U-26-19"])]), known, days)
    assert bad is None and fixes


def test_digest_strips_urls():
    d, _ = check_digest(_d([("See https://example.com", ["U-26-19"]), ("Fine.", ["U-26-19"])]), {"U-26-19"})
    assert [p["text"] for p in d["points"]] == ["Fine."]
