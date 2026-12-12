"""P3: validate Claude's ActionCard draft against our own records before anything is shown."""

from __future__ import annotations

import re
from datetime import datetime

from .models import AgendaItem, Claim, ClaudeCard, Evidence

STATUS_LISTED = "Listed on upcoming committee agenda"
STATUS_PAST = "Listed on a committee agenda whose meeting date has passed"
STATUS_ADOPTED = "Adopted by City Council"


def status_for(future: bool, actions) -> str:
    """Fixed phrases only. Adopted only when the official history records an adoption by the City Council."""
    if future:
        return STATUS_LISTED
    if any("city council" in a.body.lower() and re.search(r"\bADOPT", a.action, re.I) for a in actions):
        return STATUS_ADOPTED
    return STATUS_PAST
POSITION_RE = re.compile(
    r"\b(?:I|we)\s+(?:live|reside|own|rent|support|oppose|favor|object)\b|\bI\s+am\s+(?:a\s+)?(?:neighbor|resident|homeowner)\b"
    r"|\bmy\s+(?:home|house|street|block|neighborhood|property|family)\b|\bnear\s+(?:me|my)\b", re.I)
URL_RE = re.compile(r"https?://[^\s)\]>\"']+")
DEFAULT_QUESTIONS = [
    "Where can residents read the full application and any staff report?",
    "How can residents comment at or before the committee meeting, and is there a sign-up deadline?",
    "What happens after the committee considers this item, and when would a final decision be made?",
]


def _norm(s: str | None) -> str:
    return " ".join((s or "").split()).lower()


def known_gaps(item: AgendaItem) -> list[str]:
    """Facts the record does not contain. Surfaced as uncertainties, never guessed."""
    gaps, t = [], item.raw_item_text.upper()
    if item.zoning_case_id and not re.search(r"\bZRB\b|ZONING REVIEW BOARD|NPU[^.;]{0,40}RECOMMEND|RECOMMEND", t):
        gaps.append("The agenda record shows no Zoning Review Board (ZRB) or NPU recommendation for this item.")
    missing = [name for name, v in (("NPU", item.npu), ("council district", item.district)) if not v]
    if missing:
        gaps.append(f"The agenda text for this item does not list its {' or '.join(missing)}.")
    return gaps


def _haystacks(evidence: list[Evidence], matches: list[AgendaItem]) -> dict[str, str]:
    hs = {e.id: _norm(e.quote) for e in evidence}
    for m in matches:  # an item's evidence covers its full stored agenda text, not just the 400-char display excerpt
        for eid in m.evidence_ids:
            hs[eid] = hs.get(eid, "") + " " + _norm(m.raw_item_text)
    return hs


def _strip_foreign_urls(text: str, allowed: set[str]) -> str:
    return URL_RE.sub(lambda m: m.group(0) if m.group(0).rstrip(".,;") in allowed else "[link removed]", text or "")


def comment_problems(text: str, item: AgendaItem) -> list[str]:
    problems, n = [], len(text.split())
    if not 80 <= n <= 120:
        problems.append(f"{n} words (needs 80-120)")
    if "[name]" not in text:
        problems.append("no [name] placeholder")
    for ident in (item.zoning_case_id, item.legislation_id):
        if ident and ident not in text:
            problems.append(f"does not cite {ident}")
    if POSITION_RE.search(text):
        problems.append("claims where the resident lives or what they support")
    return problems


def _proposal_phrase(item: AgendaItem) -> str:
    m = re.search(r"\b(FOR A SPECIAL USE PERMIT FOR [A-Z ]+?|TO REZONE FROM .+?\bTO\b [A-Z0-9/-]+)(?=\s+PURSUANT|\s+FOR PROPERTY|\s*\(|,)", item.raw_item_text)
    return m.group(1).lower().removeprefix("for ") if m else "this request"


def template_comment(item: AgendaItem, questions: list[str]) -> str:
    """Deterministic neutral comment, used only when Claude's draft fails the checks."""
    ids = " and ".join(x for x in [item.zoning_case_id and f"zoning case {item.zoning_case_id}",
                                   item.legislation_id and f"council legislation {item.legislation_id}"] if x)
    when = ""
    if item.meeting.starts_at:
        when = f" on {datetime.fromisoformat(item.meeting.starts_at):%A, %B %-d, %Y}"
    head = (f"My name is [name]. I am writing about {ids}, {_proposal_phrase(item)}"
            f"{' at ' + item.property_address if item.property_address else ''}, listed for the {item.meeting.committee}{when}. "
            f"I have not taken a position and would appreciate clarification before the committee acts.")
    tail = " Thank you for considering these questions and for making the application materials available to the public."
    for k in range(min(3, len(questions)), -1, -1):
        text = head + "".join(" " + q for q in questions[:k]) + tail
        if len(text.split()) <= 120:
            break
    if len(text.split()) < 80:
        text = text.replace(tail, " I would also like to know how residents can review the full application, any staff "
                                  "report and the conditions proposed, and how to provide input at or before the meeting." + tail)
    return text


def finalize(draft: ClaudeCard, *, item: AgendaItem, matches: list[AgendaItem], evidence: list[Evidence], future: bool,
             status: str | None = None) -> tuple[dict, list[str]]:
    """-> (validated ActionCard fields, list of corrections made). Identity, hearing and evidence always come from our records."""
    fixes: list[str] = []
    valid = {e.id: e for e in evidence}
    allowed_urls = {e.url for e in evidence}
    hs = _haystacks(evidence, matches)

    claims = []
    for c in draft.claims:
        if not c.evidence_ids or not set(c.evidence_ids) <= set(valid):
            fixes.append(f"dropped claim citing unknown evidence {c.evidence_ids}")
            continue
        quote = c.quote
        if quote and not any(_norm(quote) in hs.get(i, "") for i in c.evidence_ids):
            fixes.append("quote not found in stored excerpt -> null")
            quote = None
        claims.append(Claim(text=_strip_foreign_urls(c.text, allowed_urls), evidence_ids=c.evidence_ids, quote=quote))

    foreign = [e.url for e in draft.evidence if e.url not in allowed_urls or e.id not in valid]
    if foreign:
        fixes.append(f"ignored {len(foreign)} evidence entr{'y' if len(foreign) == 1 else 'ies'} not in our evidence list")
    cited = list(dict.fromkeys(i for c in claims for i in c.evidence_ids))
    ordered = [valid[i] for i in cited] + [e for e in evidence if e.id not in cited]

    questions = [q.strip() for q in draft.questions_to_ask if q.strip()][:5]
    for q in DEFAULT_QUESTIONS:
        if len(questions) >= 3:
            break
        questions.append(q)

    gaps = known_gaps(item)
    uncertainties = gaps + [u for u in draft.uncertainties if u.strip() and _norm(u) not in {_norm(g) for g in gaps}]

    if future:
        comment = _strip_foreign_urls(draft.public_comment.strip(), allowed_urls)
        problems = comment_problems(comment, item)
        if problems:
            fixes.append("public comment replaced by neutral template: " + "; ".join(problems))
            comment = template_comment(item, questions)
    else:
        comment = None  # decided or past: there is no upcoming hearing to comment at

    if draft.next_listed_hearing and draft.next_listed_hearing.model_dump() != item.meeting.model_dump():
        fixes.append("next_listed_hearing overwritten with the parsed meeting")
    return {
        "zoning_case_id": item.zoning_case_id, "legislation_id": item.legislation_id, "property_address": item.property_address,
        "proposal_summary": _strip_foreign_urls(draft.proposal_summary, allowed_urls),
        "documented_status": status or (STATUS_LISTED if future else STATUS_PAST),
        "next_listed_hearing": item.meeting if future else None,
        "claims": claims, "questions_to_ask": questions, "public_comment": comment,
        "uncertainties": uncertainties, "evidence": ordered,
    }, fixes
