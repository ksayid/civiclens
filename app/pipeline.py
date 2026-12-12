"""The one workflow: input (image | text) -> notice fields -> resolve -> context search -> card. Used by server and CLI."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from datetime import datetime, timezone

from . import agendas, card as cardcheck, claude, discovery, history, tavily_client
from .models import ActionCard, AgendaItem, Evidence, NoticeFields, RecordAction
from .resolve import resolve


def _step(steps: list, label: str, ok: bool = True, detail: str = "", t0: float | None = None):
    steps.append({"label": label, "ok": ok, "detail": detail, "ms": int((time.time() - t0) * 1000) if t0 else None})


def load_items() -> tuple[list[AgendaItem], list[Evidence], dict]:
    """Loaded snapshot + agendas found earlier by Tavily discovery (data/discovered_agendas.json)."""
    snap = agendas.load_snapshot() or agendas.ingest()
    items, evidence = [AgendaItem(**i) for i in snap["items"]], [Evidence(**e) for e in snap["evidence"]]
    found_items, found_ev = discovery.load()
    have = {(i.meeting.id, i.legislation_id) for i in items}
    items += [i for i in found_items if (i.meeting.id, i.legislation_id) not in have]
    ev_ids = {e.id for e in evidence}
    evidence += [e for e in found_ev if e.id not in ev_ids]
    return items, evidence, snap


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


SIGN_LABELS = {"Z": "rezoning", "U": "special use permit", "V": "variance/special exception/appeal", "T": "tree appeal"}


def routed_query(fields: NoticeFields) -> str | None:
    """The identifier from the image that goes to the resolver. Only well-formed, confidently read IDs; never a guess."""
    from .resolve import norm_legislation, norm_zoning
    if fields.confidence == "low":
        return None
    if fields.zoning_case_id and norm_zoning(fields.zoning_case_id):
        return fields.zoning_case_id
    if fields.legislation_id and norm_legislation(fields.legislation_id):
        return fields.legislation_id
    return fields.property_address or None


def needs_input_card(fields: NoticeFields, snap: dict | None) -> ActionCard:
    label = SIGN_LABELS.get(fields.sign_type or "", "public")
    cands = list(dict.fromkeys(fields.candidates + ([fields.zoning_case_id] if fields.zoning_case_id else [])))
    ask = (f"The case number on this {label} notice isn't readable. Type the application number printed on the sign "
           f"(for example U-26-19) or the property address.")
    if cands:
        ask += " Possible readings: " + ", ".join(cands) + ". Check them against the sign; none is assumed."
    return ActionCard(match_status="needs_input", sign_type=fields.sign_type, input_request=ask, candidates=cands,
                      printed_hearing_date=fields.printed_hearing_date, snapshot_as_of=snap and snap["retrieved_at"])


def _run(*, text: str | None = None, image: bytes | None = None, media_type: str | None = None,
         stance: str = "questions", use_claude: bool = True) -> dict:
    steps: list[dict] = []
    fields: NoticeFields | None = None
    if image:
        t0 = time.time()
        fields = claude.read_notice(image, media_type)
        q = routed_query(fields)
        _step(steps, "Notice read" if q else "Case number not readable", bool(q),
              q or f"sign type {fields.sign_type or 'unknown'} · please type the case number", t0)
        if not q:  # never infer an ID: ask the user instead of producing a card
            out = {"steps": steps, "fields": fields.model_dump(), "card": needs_input_card(fields, agendas.load_snapshot()).model_dump(),
                   "cache_mode": tavily_client.cache_mode()}
            return out
    query = (fields and routed_query(fields)) or (text or "").strip()

    t0 = time.time()
    items, all_ev, snap = load_items()
    cov, mc = snap.get("coverage") or {}, snap.get("map_call") or {}
    seeded = snap.get("discovery", "seeded") == "seeded"
    found_earlier = len({i.meeting.id for i in items} - {m["id"] for m in snap["meetings"]})
    _step(steps, "Official agendas loaded from seeded meeting pages" if seeded else "Official agendas loaded from mapped calendar",
          True, f"{cov.get('label') or str(len(snap['meetings'])) + ' meetings'}"
          + (f" · Tavily Map found {mc['urls_found']} calendar URLs" if mc.get("urls_found") is not None else "")
          + f" · retrieved {snap['retrieved_at']}" + (" · cached" if snap.get("from_cache") else "")
          + (f" · +{found_earlier} meeting(s) found earlier by Tavily search" if found_earlier else ""), t0)
    card = ActionCard(match_status="unavailable", snapshot_as_of=snap["retrieved_at"])
    if not query:
        card.uncertainties = ["No case number, legislation number or address could be read from the input."]
        return {"steps": steps, "fields": fields and fields.model_dump(), "card": card.model_dump(), "cache_mode": tavily_client.cache_mode()}

    res = resolve(query, items)
    searched = False
    if res["status"] == "not_found":  # not in the loaded agendas: find the official agenda with Tavily, cache it
        t0 = time.time()
        try:
            found = discovery.find(query)
            searched = found["searched"]
            if searched:
                _step(steps, "Searched the City's agenda site (Tavily)", bool(found["found"]), discovery.describe(found), t0)
            if found["found"]:
                items, all_ev, snap = load_items()
                res = resolve(query, items)
        except tavily_client.CacheMiss:
            raise  # replay mode: a lookup that was never run live is an error (503), never a quiet "not found"
        except Exception as exc:  # search failure is reported, never turned into a guess
            _step(steps, "Agenda search unavailable", False, type(exc).__name__, t0)
    _step(steps, {"matched": "Matching legislation found", "ambiguous": "Possible matches found",
                  "not_found": "No official agenda found" if searched else "No matching case in the loaded agendas"}[res["status"]],
          res["status"] == "matched",
          ", ".join(list(dict.fromkeys(f"{m.zoning_case_id or ''} → {m.legislation_id}" for m in res["matches"]))[:3]))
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
        card.sign_type, card.printed_hearing_date = fields.sign_type, fields.printed_hearing_date
    card.next_listed_hearing = item.meeting if future else None
    _step(steps, "Hearing details checked" if future else "Listed meeting has passed", bool(future),
          f"{item.meeting.committee} · {item.meeting.starts_at}")
    record_actions, draft_minutes = [], False
    if not future:  # decided or past case: what the official record says happened
        try:
            t0 = time.time()
            record_actions, hist_ev, draft_minutes = history.fetch_history(item.detail_url, item.legislation_id)
            evidence += hist_ev
            _step(steps, "Legislative history checked", bool(record_actions), f"{len(record_actions)} recorded action(s)", t0)
        except tavily_client.CacheMiss:  # replay mode: a missing call is an error (503), never a fallback card
            raise
        except Exception as exc:
            _step(steps, "Legislative history unavailable", False, type(exc).__name__)
        if not record_actions:  # fall back to results printed on the past meeting page(s)
            record_actions = [RecordAction(date=m.meeting.starts_at, body=m.meeting.committee, action=m.recorded_action,
                                           meeting_id=m.meeting.id, evidence_id=m.meeting.source_id)
                              for m in res["matches"] if m.recorded_action and m.meeting.starts_at]
    card.record_actions = record_actions

    try:
        t0 = time.time()
        ctx = context_search(item)
        evidence += ctx
        _step(steps, "Context searched", True, f"{len(ctx)} relevant result(s)", t0)
    except tavily_client.CacheMiss:  # replay mode: a missing call is an error (503), never a quietly thinner card
        raise
    except Exception as exc:  # enrichment is never on the critical path
        _step(steps, "Context search unavailable", False, type(exc).__name__)

    card.evidence = list({e.id: e for e in evidence}.values())
    gaps = cardcheck.known_gaps(item)
    status = cardcheck.status_for(bool(future), record_actions)
    card.documented_status = status
    if draft_minutes:
        gaps.append("The official legislative history marks these meeting minutes as draft.")
    card.uncertainties = list(gaps)
    if use_claude:
        try:
            t0 = time.time()
            draft = claude.draft_card(user_input={"text": text, "notice": fields and fields.model_dump()},
                                      matches=res["matches"], evidence=card.evidence, known_gaps=gaps, stance=stance,
                                      documented_status=status, record_actions=record_actions, decided=not future)
            checked, fixes = cardcheck.finalize(draft, item=item, matches=res["matches"], evidence=card.evidence,
                                                future=bool(future), status=status)
            for k, v in checked.items():
                setattr(card, k, v)
            _step(steps, "Action card ready", True, f"{len(card.claims)} cited claims"
                  + (f" · {len(fixes)} correction(s): " + "; ".join(fixes) if fixes else " · all checks passed"), t0)
        except Exception as exc:
            card.uncertainties.append(f"Claude summary unavailable: {exc}")
            _step(steps, "Claude summary unavailable", False, type(exc).__name__)
    return {"steps": steps, "fields": fields and fields.model_dump(), "card": card.model_dump(), "cache_mode": tavily_client.cache_mode()}


# ---- Result cache: replay complete cards (Claude + Tavily) for demo inputs ------------------------------------
# RESULT_CACHE=on (default) replay a saved card for identical input, else compute and save · off always recompute ·
# only replay or fail. Replayed cards are labelled (card.result_cached + result_generated_at); never silent.
RESULT_DIR = Path(__file__).resolve().parent.parent / ".cache" / "results"
RESULT_VERSION = "6"  # bump when card semantics change; old results are never replayed (v6: P5 5-meeting snapshot, seeded label)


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
    saved = json.loads(path.read_text()) if mode != "off" and path.exists() else None
    if saved and saved["output"]["card"]["match_status"] == "not_found" and mode != "only":
        saved = None  # a "not found" may since have been found by Tavily discovery: look again
    if saved:
        out = saved["output"]
        out["card"]["result_cached"], out["card"]["result_generated_at"] = True, saved["generated_at"]
        out["steps"] = [{"label": "Replayed saved result", "ok": True, "detail": f"generated {saved['generated_at']}", "ms": None}] + out["steps"]
        out["cache_mode"] = tavily_client.cache_mode()
        return out
    if mode == "only":
        raise ResultCacheMiss("RESULT_CACHE=only and this input has no saved result")
    out = _run(text=text, image=image, media_type=media_type, stance=stance, use_claude=use_claude)
    card = out["card"]
    complete = card["match_status"] not in ("unavailable", "not_found") and not any("unavailable" in s["label"] for s in out["steps"])
    if use_claude and complete:  # only save complete results, never a degraded card
        RESULT_DIR.mkdir(parents=True, exist_ok=True)
        generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        path.write_text(json.dumps({"generated_at": generated_at, "input": {"text": text, "image_sha256": image and hashlib.sha256(image).hexdigest()}, "output": out}))
    return out
