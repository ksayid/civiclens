"""The one workflow: input (image | text) -> notice fields -> resolve -> context search -> card. Used by server and CLI."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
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


NOTICE_TYPES = {
    "Z": ("Rezoning", "Atlanta rezoning application public hearing Zoning Review Board NPU City Council"),
    "U": ("Special Use Permit", "Atlanta special use permit public hearing process Zoning Review Board City Council"),
    "V": ("Variance/Special Exception/Appeal", "Atlanta Board of Zoning Adjustment variance special exception appeal public hearing"),
    "S": ("Proposed Land Subdivision", "Atlanta proposed land subdivision public hearing notice City Planning"),
    "T": ("Tree Appeal", "Atlanta Tree Conservation Commission tree removal appeal public hearing"),
    "B": ("Bike Share Station", "Atlanta Relay bike share station location notice Department of City Planning"),
}
KEYWORDS = [("rezon", "Z"), ("zoning application", "Z"), ("special use", "U"), ("variance", "V"), ("special exception", "V"),
            ("subdivision", "S"), ("tree", "T"), ("bike", "B")]


def notice_letter(fields: NoticeFields) -> str | None:
    if fields.sign_letter and fields.sign_letter.upper() in NOTICE_TYPES:
        return fields.sign_letter.upper()
    nt = (fields.notice_type or "").lower()
    return next((l for k, l in KEYWORDS if k in nt), None)


def guidance_search(letter: str) -> list[Evidence]:
    label, query = NOTICE_TYPES[letter]
    r = tavily_client.call("search", query=query, search_depth="basic", max_results=5, include_favicon=False)
    out = []
    for n, x in enumerate(r["result"].get("results", [])):
        url = x.get("url", "")
        official = any(d in url for d in (".gov", "atlantatreecommission", "atlantaga", "iqm2.com"))
        out.append(Evidence(id=f"guide-{n}", url=url, title=x.get("title") or url, quote=(x.get("content") or "")[:300],
                            retrieved_at=r["retrieved_at"], kind="official_guidance" if official else "local_context"))
    return out


def notice_type_card(fields: NoticeFields, items: list[AgendaItem], snap: dict, steps: list, use_claude: bool) -> ActionCard:
    """No readable case number: identify the notice type, list same-type upcoming cases as *possible* matches, explain with citations."""
    letter = notice_letter(fields)
    label = NOTICE_TYPES[letter][0] if letter else (fields.notice_type or "Public notice")
    card = ActionCard(match_status="not_found", snapshot_as_of=snap["retrieved_at"], notice_type=label,
                      printed_contact=fields.printed_contact, printed_hearing_date=fields.printed_hearing_date)
    possible = [i for i in items if letter in ("U", "Z") and (i.zoning_case_id or "").startswith(letter + "-")]
    if possible:
        from .resolve import _future_first
        card.possible_matches = _future_first(possible)[:8]
        card.match_status = "ambiguous"
    _step(steps, f"Upcoming {label} cases on loaded agendas", bool(possible),
          f"{len(possible)} possible match(es)" if letter in ("U", "Z") else "this notice type is not heard by these council committees")
    ev: list[Evidence] = []
    if letter:
        try:
            t0 = time.time(); ev = guidance_search(letter)
            _step(steps, "Guidance searched", True, f"{len(ev)} source(s)", t0)
        except Exception as exc:
            _step(steps, "Guidance search unavailable", False, type(exc).__name__)
    card.evidence = ev
    card.uncertainties = ["The case number and address are not readable on this notice, so it can't be linked to a specific case."]
    if use_claude and ev:
        try:
            t0 = time.time()
            d = claude.explain_notice(fields=fields, notice_label=label, possible=card.possible_matches, evidence=ev)
            valid = {e.id for e in ev}
            card.proposal_summary, card.documented_status = d.proposal_summary, d.documented_status
            card.claims = [c for c in d.claims if c.evidence_ids and set(c.evidence_ids) <= valid]
            card.questions_to_ask, card.uncertainties = d.questions_to_ask, d.uncertainties or card.uncertainties
            _step(steps, "Notice explained", True, f"{len(card.claims)} cited claims", t0)
        except Exception as exc:
            _step(steps, "Claude explanation unavailable", False, type(exc).__name__)
    return card


def _run(*, text: str | None = None, image: bytes | None = None, media_type: str | None = None,
         stance: str = "questions", use_claude: bool = True) -> dict:
    steps: list[dict] = []
    fields: NoticeFields | None = None
    if image:
        t0 = time.time()
        fields = claude.read_notice(image, media_type or "image/png")
        ident = fields.zoning_case_id or fields.legislation_id or fields.property_address
        _step(steps, "Notice read", True, ident or f"{fields.notice_type or 'notice'} · case fields {'blank' if fields.fields_blank else 'not found'}", t0)
    query = (fields and (fields.zoning_case_id or fields.legislation_id or fields.property_address)) or (text or "").strip()

    t0 = time.time()
    items, all_ev, snap = load_items()
    _step(steps, "Official agendas loaded", True, f"{len(snap['meetings'])} meetings · retrieved {snap['retrieved_at']}"
          + (" · cached" if snap.get("from_cache") else ""), t0)
    card = ActionCard(match_status="unavailable", snapshot_as_of=snap["retrieved_at"])
    if not query and fields and (fields.notice_type or fields.sign_letter):
        card = notice_type_card(fields, items, snap, steps, use_claude)
        return {"steps": steps, "fields": fields.model_dump(), "card": card.model_dump(), "cache_mode": tavily_client.cache_mode()}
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
    if fields:
        card.notice_type, card.printed_contact, card.printed_hearing_date = fields.notice_type, fields.printed_contact, fields.printed_hearing_date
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


# ---- Result cache: replay complete cards (Claude + Tavily) for demo inputs ------------------------------------
# RESULT_CACHE=on (default) replay a saved card for identical input, else compute and save · off always recompute ·
# only replay or fail. Replayed cards are labelled (card.result_cached + result_generated_at); never silent.
RESULT_DIR = Path(__file__).resolve().parent.parent / ".cache" / "results"
RESULT_VERSION = "1"


class ResultCacheMiss(RuntimeError):
    pass


def _result_key(text, image, stance, use_claude) -> str:
    h = hashlib.sha256()
    h.update(f"v{RESULT_VERSION}|{claude.MODEL}|{stance}|{use_claude}|".encode())
    h.update(image if image else " ".join((text or "").upper().split()).encode())
    return h.hexdigest()[:32]


def run(*, text: str | None = None, image: bytes | None = None, media_type: str | None = None,
        stance: str = "questions", use_claude: bool = True, fresh: bool = False) -> dict:
    mode = "off" if fresh else os.getenv("RESULT_CACHE", "on").lower()
    path = RESULT_DIR / f"{_result_key(text, image, stance, use_claude)}.json"
    if mode != "off" and path.exists():
        saved = json.loads(path.read_text())
        out = saved["output"]
        out["card"]["result_cached"], out["card"]["result_generated_at"] = True, saved["generated_at"]
        out["steps"] = [{"label": "Replayed saved result", "ok": True, "detail": f"generated {saved['generated_at']}", "ms": None}] + out["steps"]
        out["cache_mode"] = tavily_client.cache_mode()
        return out
    if mode == "only":
        raise ResultCacheMiss("RESULT_CACHE=only and this input has no saved result")
    out = _run(text=text, image=image, media_type=media_type, stance=stance, use_claude=use_claude)
    card = out["card"]
    complete = card["match_status"] != "unavailable" and not any("unavailable" in s["label"] for s in out["steps"])
    if use_claude and complete:  # only save complete results, never a degraded card
        RESULT_DIR.mkdir(parents=True, exist_ok=True)
        generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        path.write_text(json.dumps({"generated_at": generated_at, "input": {"text": text, "image_sha256": image and hashlib.sha256(image).hexdigest()}, "output": out}))
    return out
