"""The one workflow: input (image | text) -> notice fields -> resolve -> context search -> card. Used by server and CLI."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, wait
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


# ---- Context search (PLAN §6D): optional, never blocks the card --------------------------------------------------
_STREET_SUFFIX = {"road", "rd", "street", "st", "avenue", "ave", "drive", "dr", "lane", "ln", "boulevard", "blvd", "place",
                  "pl", "court", "ct", "circle", "cir", "way", "parkway", "pkwy", "terrace", "ter", "trail", "trl",
                  "highway", "hwy", "square", "sq", "alley", "walk", "row", "path", "crossing", "point", "pt"}
_DIRECTION = {"n", "s", "e", "w", "ne", "nw", "se", "sw"}
CONTEXT_DEADLINE_S = 12  # the card never waits longer than this for context


def address_keys(address: str | None) -> tuple[list[str], str | None]:
    """House numbers and street name: '2400 and 2413 Leila Lane SE' -> (['2400', '2413'], 'leila')."""
    words = re.findall(r"[A-Za-z0-9]+", address or "")
    nums = [w for w in words if w.isdigit()]
    if not nums:
        return [], None
    after = words[len(words) - words[::-1].index(nums[-1]):]
    while after and after[0].lower() in _DIRECTION:
        after = after[1:]
    name = []
    for w in after:
        if w.lower() in _STREET_SUFFIX or w.lower() in _DIRECTION:
            break
        name.append(w.lower())
    return nums, " ".join(name) or None


def _id_pattern(ident: str) -> re.Pattern:
    """'U-26-19' also matches 'U-26-019' / 'U 26 19'; '26-O-1700' also matches '26O1700'. Not 'U-26-190'."""
    parts = [f"0*{int(p)}" if p.isdigit() else re.escape(p) for p in re.findall(r"[A-Za-z]+|\d+", ident)]
    return re.compile(r"(?<![A-Za-z0-9])" + r"[-\s]?".join(parts) + r"(?![A-Za-z0-9])", re.I)


def context_patterns(item: AgendaItem) -> list[re.Pattern]:
    """A result is kept only if its text contains the case ID, the legislation ID, or street number + street name."""
    pats = [_id_pattern(x) for x in [item.zoning_case_id, item.legislation_id] if x]
    nums, street = address_keys(item.property_address)
    if nums and street:
        name = r"\s+".join(map(re.escape, street.split()))
        pats.append(re.compile(rf"\b(?:{'|'.join(nums)})\s+(?:(?:n|s|e|w|north|south|east|west)\.?\s+)?{name}\b", re.I))
    return pats


def context_queries(item: AgendaItem) -> list[str]:
    """2-3 targeted queries from the case ID, legislation ID and address (PLAN §6D examples)."""
    nums, street = address_keys(item.property_address)
    qs = []
    if item.zoning_case_id:
        qs.append(f'"{item.zoning_case_id}" ' + (f'"{street.title()}" ' if street else "") + "Atlanta")
    if item.legislation_id:
        qs.append(f'"{item.legislation_id}" Atlanta ' + ("zoning" if item.zoning_case_id else "City Council"))
    if item.property_address:
        qs.append((f'"{nums[0]} {street.title()}"' if nums and street else f'"{item.property_address}"') + " Atlanta zoning")
    return list(dict.fromkeys(qs))[:3]


def context_search(item: AgendaItem) -> list[Evidence]:
    """Tavily basic searches in parallel. No include_domains (hard filter) and no time_range (drops agenda pages).
    Returns only results that mention this case/address, labelled local_context. Raises only if every query failed."""
    queries, pats = context_queries(item), context_patterns(item)
    if not queries:
        return []
    ex = ThreadPoolExecutor(max_workers=len(queries))
    futs = [ex.submit(tavily_client.call, "search", query=q, search_depth="basic", max_results=5, include_favicon=False)
            for q in queries]
    wait(futs, timeout=CONTEXT_DEADLINE_S)
    ex.shutdown(wait=False, cancel_futures=True)
    responses, errors = [], []
    for f in futs:  # query order, so evidence IDs are stable
        if not f.done():
            errors.append(TimeoutError(f"context search exceeded {CONTEXT_DEADLINE_S}s"))
        elif f.exception():
            errors.append(f.exception())
        else:
            responses.append(f.result())
    if errors and not responses:
        raise errors[0]
    out, seen = [], set()
    for r in responses:
        for x in r["result"].get("results", []):
            url = x.get("url") or ""
            text = f"{x.get('title') or ''} {x.get('content') or ''}"
            # iqm2.com is the official agenda, already cited as official_agenda; never relabel it as local context
            if not url or url in seen or "iqm2.com" in url or not any(p.search(text) for p in pats):
                continue
            seen.add(url)
            out.append(Evidence(id=f"ctx-{len(out)}", url=url, title=x.get("title") or url,
                                quote=(x.get("content") or "")[:300], retrieved_at=r["retrieved_at"], kind="local_context"))
    return out


def context_unavailable(item: AgendaItem, exc: Exception | None = None) -> str:
    what = " / ".join(x for x in [item.zoning_case_id, item.legislation_id, item.property_address] if x)
    why = f"the search failed ({type(exc).__name__})" if exc else f"no search result mentioned {what}"
    return f"Local context unavailable: {why}. This card relies only on the official agenda record."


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


_ZONE = r"[A-Z0-9][A-Z0-9/-]*(?:\s+(?=[A-Z/-]*\d)[A-Z0-9/-]{2,6})?"  # 'R-3/LBS', 'SPI-3 SA1' (2nd word needs a digit)
CHANGE_RE = re.compile(rf"\bFROM\s+({_ZONE})\s+TO\s+({_ZONE})")
ARROW_RE = re.compile(rf"\b({_ZONE})\s*(?:→|->)\s*({_ZONE})")  # 'SPI-3 SA1 → SPI-3 SA3' as vision often transcribes it


def corroborated_reading(fields: NoticeFields) -> tuple[str, str] | None:
    """An unclear case number is used only if exactly ONE reading is a well-formed case number of the sign's type, that
    reading matches an official agenda record (loaded, found earlier, or found now by discovery), AND a second field printed
    on the sign matches the same record: the zoning change (FROM R-3 TO R-3/LBS) or the property address.
    -> (case id, why) or None (then the user is asked, as before)."""
    from .resolve import norm_address, norm_addresses, norm_zoning
    reads = {r for r in (norm_zoning(c) for c in [fields.zoning_case_id, *fields.candidates] if c) if r}
    if fields.sign_type:
        reads = {r for r in reads if r[0] == fields.sign_type}
    if not reads or len(reads) > 3:
        return None
    text = (fields.visible_text or "").upper()
    change = CHANGE_RE.search(text) or ARROW_RE.search(text)
    confirmed = []
    for r in sorted(reads):
        items, _, _ = load_items()
        res = resolve(r, items)
        if res["status"] == "not_found" and discovery.find(r)["found"]:  # CacheMiss raises in replay (P5 rule)
            res = resolve(r, load_items()[0])
        if res["status"] != "matched":
            continue
        item = res["matches"][0]
        rec = item.raw_item_text.upper()
        zone = lambda z: r"\s+".join(map(re.escape, z.split())) + r"(?![A-Z0-9/-])"
        if change and re.search(rf"\bFROM\s+{zone(change[1])}.*?\bTO\s+{zone(change[2])}", rec):
            confirmed.append((r, f"the sign's change {change[1]} → {change[2]} matches the official record for {r}"))
        elif fields.property_address and norm_address(fields.property_address) in norm_addresses(item.property_address):
            confirmed.append((r, f"the sign's address matches the official record for {r} ({item.property_address})"))
    return confirmed[0] if len(confirmed) == 1 else None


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
    reading_note = None  # set when an unclear case number was confirmed by a second printed field
    if image:
        t0 = time.time()
        fields = claude.read_notice(image, media_type)
        q = routed_query(fields)
        if not q and (reading := corroborated_reading(fields)):
            q, reading_note = reading[0], (f"The case number on the sign is unclear (possible readings: "
                                           f"{', '.join(dict.fromkeys([*fields.candidates] or [reading[0]]))}). "
                                           f"CivicLens used {reading[0]} because {reading[1]}.")
        _step(steps, "Notice read" if q else "Case number not readable", bool(q),
              (q + (" · unclear number confirmed: " + reading[1] if reading_note else "")) if q
              else f"sign type {fields.sign_type or 'unknown'} · please type the case number", t0)
        if not q:  # never infer an ID: ask the user instead of producing a card
            out = {"steps": steps, "fields": fields.model_dump(), "card": needs_input_card(fields, agendas.load_snapshot()).model_dump(),
                   "cache_mode": tavily_client.cache_mode()}
            return out
    query = (fields and (routed_query(fields) or (reading_note and q))) or (text or "").strip()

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

    ctx_note = None  # appended last, so later uncertainty rewrites can't drop it
    try:
        t0 = time.time()
        ctx = context_search(item)
        evidence += ctx
        ctx_note = None if ctx else context_unavailable(item)
        _step(steps, "Context searched", True, f"{len(ctx)} relevant result(s)" + ("" if ctx else " · context unavailable"), t0)
    except tavily_client.CacheMiss:  # replay mode: a missing call is an error (503), never a quietly thinner card
        raise
    except Exception as exc:  # enrichment is never on the critical path
        ctx_note = context_unavailable(item, exc)
        _step(steps, "Context search unavailable", False, type(exc).__name__)

    card.evidence = list({e.id: e for e in evidence}.values())
    gaps = cardcheck.known_gaps(item)
    status = cardcheck.status_for(bool(future), record_actions)
    card.documented_status = status
    if draft_minutes:
        gaps.append("The official legislative history marks these meeting minutes as draft.")
    if reading_note:
        gaps.insert(0, reading_note)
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
    if ctx_note:
        card.uncertainties.append(ctx_note)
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
