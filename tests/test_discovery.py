"""Tavily agenda discovery for cases not in the snapshot (offline: Tavily calls are stubbed with real IQM2 fixtures)."""
import json
from pathlib import Path

import pytest

from app import discovery, pipeline, tavily_client
from app.resolve import resolve

FX = Path(__file__).parent / "fixtures"
MEETING = json.loads((FX / "iqm2_4267.json").read_text())
LEGI = json.loads((FX / "iqm2_legi_39916.json").read_text())
IQ = "https://atlantacityga.iqm2.com/Citizens/"


def fake_tavily(search_results):
    calls = []

    def call(tool, **args):
        calls.append((tool, args))
        if tool == "search":
            assert args["include_domains"] == [discovery.IQM2]
            return {"result": {"results": search_results}, "cached": False, "retrieved_at": "2026-12-12T19:40:00+00:00", "credits": 2}
        url = args["urls"][0]
        page = MEETING if url.endswith("ID=4267") else LEGI if url.endswith("Detail_LegiFile.aspx?ID=39916") else None
        return {"result": {"results": [page] if page else []}, "cached": False, "retrieved_at": "2026-12-12T19:40:01+00:00", "credits": 1}
    return call, calls


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "STORE", tmp_path / "discovered_agendas.json")
    return tmp_path / "discovered_agendas.json"


def test_identifier_pattern_allows_zero_padding_only():
    p = discovery._pattern("zoning", "Z-26-21")
    assert p.search("26-O-1218 : Z-26-21 AN ORDINANCE") and p.search("Z-26-021 Exhibit A")
    assert not p.search("Z-26-210") and not p.search("Z-26-2")


def test_finds_official_agenda_and_caches_it(store, monkeypatch):
    results = [
        {"url": IQ + "Detail_Meeting.aspx?ID=4267", "title": MEETING["title"], "content": "26-O-1218 : Z-26-21 AN ORDINANCE BY ZONING COMMITTEE"},
        {"url": IQ + "Detail_LegiFile.aspx?Frame=&MeetingID=4095&ID=29322", "title": "22-O-1321 Z-22-21 AN ORDINANCE", "content": "Z-22-21"},
        {"url": "https://example.com/z-26-21", "title": "Z-26-21 blog", "content": "Z-26-21"},
    ]
    call, calls = fake_tavily(results)
    monkeypatch.setattr(tavily_client, "call", call)
    out = discovery.find("Z-26-21")
    assert out["found"] == ["26-O-1218"]
    assert [m.id for m in out["meetings"]] == ["4267"]
    extracted = [a["urls"][0] for t, a in calls if t == "extract"]
    assert IQ + "Detail_Meeting.aspx?ID=4095" not in extracted  # other case's search hit: text did not match, never fetched
    assert IQ + "Detail_LegiFile.aspx?ID=39916" in extracted  # followed the item's own legislation history

    items, evidence = discovery.load()
    assert {(i.zoning_case_id, i.legislation_id, i.meeting.id) for i in items} == {("Z-26-21", "26-O-1218", "4267")}
    assert {e.id for e in evidence} == {"item-4267-26-O-1218", "meeting-4267"}
    saved = json.loads(store.read_text())["lookups"]["zoning:Z-26-21"]
    assert saved["meeting_ids"] == ["4267"] and saved["search_urls"] == [IQ + "Detail_Meeting.aspx?ID=4267"]

    # Later lookups resolve from the cache with no Tavily call; snapshot items are never replaced.
    monkeypatch.setattr(tavily_client, "call", lambda *a, **k: pytest.fail("no Tavily call expected"))
    all_items, all_ev, snap = pipeline.load_items()
    res = resolve("Z-26-21", all_items)
    assert res["status"] == "matched" and res["matches"][0].meeting.starts_at == "2026-05-27T11:00:00-04:00"
    assert resolve("3012 Arden Rd NW", all_items)["status"] == "matched"
    assert len(all_items) == len(snap["items"]) + 1


def test_nothing_found_saves_nothing(store, monkeypatch):
    call, _ = fake_tavily([{"url": IQ + "Detail_Meeting.aspx?ID=4267", "title": MEETING["title"], "content": "Z-26-210"}])
    monkeypatch.setattr(tavily_client, "call", call)
    out = discovery.find("Z-26-99")
    assert out == {"searched": True, "found": [], "meetings": [], "urls": []}
    assert not store.exists()


def test_free_text_is_not_searched(store, monkeypatch):
    monkeypatch.setattr(tavily_client, "call", lambda *a, **k: pytest.fail("no Tavily call expected"))
    assert discovery.find("Kirkwood")["searched"] is False


def test_replay_miss_raises_not_faked(store, monkeypatch):
    def miss(tool, **args):
        raise tavily_client.CacheMiss("no saved search")
    monkeypatch.setattr(tavily_client, "call", miss)
    with pytest.raises(tavily_client.CacheMiss):
        pipeline._run(text="Z-26-99", use_claude=False)
