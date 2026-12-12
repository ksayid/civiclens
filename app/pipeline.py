"""The one workflow: input (image | text) -> notice fields -> resolve -> context search -> card. Used by server and CLI."""

from __future__ import annotations

import time
from datetime import datetime, timezone

from . import agendas, claude, tavily_client
from .models import ActionCard, AgendaItem, Evidence, NoticeFields
from .resolve import resolve


def _step(steps: list, label: str, ok: bool = True, detail: str = "", t0: float | None = None):
    steps.append({"label": label, "ok": ok, "detail": detail, "ms": int((time.time() - t0) * 1000) if t0 else None})


def load_items() -> tuple[list[AgendaItem], list[Evidence], dict]:
    snap = agendas.load_snapshot() or agendas.ingest()
    return ([AgendaItem(**i) for i in snap["items"]], [Evidence(**e) for e in snap["evidence"]], snap)


def context_search(item: AgendaItem) -> list[Evidence]:
    """Optional enrichment. Results that don't mention this case/address are dropped. Failure is non-fatal."""
    q = " ".join(x for x in [f'"{item.zoning_case_id}"' if item.zoning_case_id else "", f'"{item.legislation_id}"',
                             item.property_address or "", "Atlanta"] if x)
    r = tavily_client.call("search", query=q, search_depth="basic", max_results=5, include_favicon=False)
    addr_words = (item.property_address or "").split()
    house_and_street = " ".join(addr_words[:2]) if len(addr_words) >= 2 else None  # e.g. "222 kirkwood"
    keys = [k.lower() for k in [item.zoning_case_id, item.legislation_id, house_and_street] if k]
    out = []
    for n, x in enumerate(r["result"].get("results", [])):
        text = f"{x.get('title', '')} {x.get('content', '')}".lower()
        if any(k in text for k in keys) and "iqm2.com" not in x.get("url", ""):
            out.append(Evidence(id=f"ctx-{n}", url=x["url"], title=x.get("title") or x["url"],
                                quote=(x.get("content") or "")[:300], retrieved_at=r["retrieved_at"], kind="local_context"))
    return out


def run(*, text: str | None = None, image: bytes | None = None, media_type: str | None = None,
        stance: str = "questions", use_claude: bool = True) -> dict:
    steps: list[dict] = []
    fields: NoticeFields | None = None
    if image:
        t0 = time.time()
        fields = claude.read_notice(image, media_type or "image/png")
        _step(steps, "Notice read", True, fields.zoning_case_id or fields.legislation_id or fields.property_address or "no identifier found", t0)
    query = (fields and (fields.zoning_case_id or fields.legislation_id or fields.property_address)) or (text or "").strip()

    t0 = time.time()
    items, all_ev, snap = load_items()
    _step(steps, "Official agendas loaded", True, f"{len(snap['meetings'])} meetings · retrieved {snap['retrieved_at']}"
          + (" · cached" if snap.get("from_cache") else ""), t0)
    card = ActionCard(match_status="unavailable", snapshot_as_of=snap["retrieved_at"])
    if not query:
        card.uncertainties = ["No case number, legislation number or address could be read from the input."]
        return {"steps": steps, "fields": fields and fields.model_dump(), "card": card.model_dump(), "cache_mode": tavily_client.cache_mode()}

    res = resolve(query, items)
    _step(steps, {"matched": "Matching legislation found", "ambiguous": "Possible matches found",
                  "not_found": "No matching case in the loaded agendas"}[res["status"]], res["status"] == "matched",
          ", ".join(f"{m.zoning_case_id or ''} → {m.legislation_id}" for m in res["matches"][:3]))
    card.match_status = res["status"]
    if res["status"] != "matched":
        card.possible_matches = res["matches"][:5]
        return {"steps": steps, "fields": fields and fields.model_dump(), "card": card.model_dump(), "cache_mode": tavily_client.cache_mode()}

    item = res["matches"][0]
    ev_by_id = {e.id: e for e in all_ev}
    evidence = [ev_by_id[i] for m in res["matches"] for i in m.evidence_ids if i in ev_by_id]
    future = item.meeting.starts_at and datetime.fromisoformat(item.meeting.starts_at) > datetime.now(timezone.utc)
    card.zoning_case_id, card.legislation_id, card.property_address = item.zoning_case_id, item.legislation_id, item.property_address
    card.next_listed_hearing = item.meeting if future else None
    _step(steps, "Hearing details checked", bool(future), f"{item.meeting.committee} · {item.meeting.starts_at}")

    try:
        t0 = time.time()
        ctx = context_search(item)
        evidence += ctx
        _step(steps, "Context searched", True, f"{len(ctx)} relevant result(s)", t0)
    except Exception as exc:  # enrichment is never on the critical path
        _step(steps, "Context search unavailable", False, type(exc).__name__)

    card.evidence = list({e.id: e for e in evidence}.values())
    if use_claude:
        try:
            t0 = time.time()
            d = claude.draft_card(user_input={"text": text, "notice": fields and fields.model_dump()},
                                  matches=res["matches"], evidence=card.evidence, stance=stance)
            valid = {e.id for e in card.evidence}
            card.proposal_summary, card.documented_status = d.proposal_summary, d.documented_status
            card.claims = [c for c in d.claims if c.evidence_ids and set(c.evidence_ids) <= valid]  # drop uncited claims
            card.questions_to_ask, card.public_comment, card.uncertainties = d.questions_to_ask, d.public_comment, d.uncertainties
            _step(steps, "Action card ready", True, f"{len(card.claims)} cited claims", t0)
        except Exception as exc:
            card.uncertainties.append(f"Claude summary unavailable: {exc}")
            _step(steps, "Claude summary unavailable", False, type(exc).__name__)
    return {"steps": steps, "fields": fields and fields.model_dump(), "card": card.model_dump(), "cache_mode": tavily_client.cache_mode()}
