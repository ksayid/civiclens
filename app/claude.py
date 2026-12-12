"""Claude stages: (1) read a notice image into NoticeFields, (2) write the ClaudeCard (ActionCard shape) for a matched case.

Structured outputs via messages.parse; server-side refusal fallback on by default (CIVIC_FALLBACKS=0 turns it off).
"""

from __future__ import annotations

import base64
import json
import os

import anthropic
from dotenv import find_dotenv, load_dotenv

from .models import AgendaItem, ClaudeCard, Evidence, NoticeFields
from .prompts import CARD_SYSTEM, VISION_PROMPT

load_dotenv(find_dotenv())

MODEL = os.getenv("CIVIC_MODEL", "claude-opus-5-5")
FALLBACK_BETA = "server-side-fallback-2026-07-01"
_fallbacks = os.getenv("CIVIC_FALLBACKS", "1") == "1"
IMAGE_TYPES = {"image/jpeg", "image/png"}
MAX_IMAGE = 5 * 1024 * 1024


class ClaudeError(RuntimeError):
    pass


class UnsupportedImage(ValueError):
    """Not a JPEG/PNG (checked by content, not just the declared type) or larger than 5 MB."""


def check_image(image: bytes, media_type: str | None) -> str:
    if len(image) > MAX_IMAGE:
        raise UnsupportedImage("Image is larger than 5 MB")
    if image[:8] == b"\x89PNG\r\n\x1a\n":
        sniffed = "image/png"
    elif image[:3] == b"\xff\xd8\xff":
        sniffed = "image/jpeg"
    else:
        raise UnsupportedImage("Upload a JPEG or PNG image")
    if media_type and media_type not in IMAGE_TYPES:
        raise UnsupportedImage("Upload a JPEG or PNG image")
    return sniffed


def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic()


def _parse(*, system: str, content, output_format, effort: str):
    global _fallbacks
    params = dict(model=MODEL, max_tokens=16000, system=system, messages=[{"role": "user", "content": content}],
                  output_format=output_format, output_config={"effort": effort})
    client = _client()
    try:
        if _fallbacks:
            resp = client.beta.messages.parse(betas=[FALLBACK_BETA], fallbacks="default", **params)
        else:
            resp = client.messages.parse(**params)
    except anthropic.BadRequestError as exc:
        if _fallbacks and "fallback" in str(exc).lower():
            _fallbacks = False
            resp = client.messages.parse(**params)
        else:
            raise
    if resp.stop_reason == "refusal":
        raise ClaudeError("Claude declined this request.")
    if resp.stop_reason == "max_tokens" or resp.parsed_output is None:
        raise ClaudeError("Claude's answer was cut off or did not match the schema.")
    return resp.parsed_output


def read_notice(image: bytes, media_type: str | None) -> NoticeFields:
    """Image bytes go only to the API; nothing about them is logged."""
    media_type = check_image(image, media_type)
    content = [
        {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": base64.b64encode(image).decode()}},
        {"type": "text", "text": "Extract the notice fields."},
    ]
    return _parse(system=VISION_PROMPT, content=content, output_format=NoticeFields, effort="medium")


def draft_card(*, user_input: dict, matches: list[AgendaItem], evidence: list[Evidence], known_gaps: list[str],
               stance: str = "questions", documented_status: str = "Listed on upcoming committee agenda",
               record_actions: list | None = None, decided: bool = False) -> ClaudeCard:
    """Only the matched record(s), the extracted input fields, meeting metadata and evidence go to Claude."""
    item = matches[0]
    payload = {
        "extracted_input_fields": user_input,
        "matched_agenda_records": [m.model_dump(exclude={"meeting"}) for m in matches],
        "meeting": item.meeting.model_dump(),
        "evidence": [e.model_dump() for e in evidence],
        "known_gaps": known_gaps,
        "recorded_actions": [a.model_dump() for a in (record_actions or [])],
        "stance": stance,  # questions | support | oppose
    }
    ids = " and ".join(x for x in [item.zoning_case_id, item.legislation_id] if x)
    comment_rule = ('an empty string. This case is decided or its meeting has passed; there is no upcoming hearing. '
                    'Describe the recorded_actions verbatim in claims, citing their evidence ids.' if decided else
                    f'80 to 120 words. Start with "My name is [name]." Cite {ids}. Ask neutral questions (or follow the '
                    'stated stance). Make no claim about where the resident lives or what they support.')
    content = [{"type": "text", "text": "<case_data>\n" + json.dumps(payload, ensure_ascii=False, indent=1) + "\n</case_data>\n" + f"""
Return the ActionCard JSON for this case.
- proposal_summary: 2-4 plain-language sentences on what is being requested. It is a proposal, not a decision.
- documented_status: "{documented_status}". Never imply approval or a vote beyond the recorded_actions.
- claims: material facts only, each with evidence_ids from the evidence list. quote: an exact substring copied from the
  cited record's text, or null.
- questions_to_ask: 3 to 5 neutral questions.
- uncertainties: include every item in known_gaps, plus anything else missing, stale or inconsistent.
- public_comment: {comment_rule}
- zoning_case_id, legislation_id, property_address, next_listed_hearing, evidence: copy from the supplied data only.
  Never invent URLs."""}]
    return _parse(system=CARD_SYSTEM, content=content, output_format=ClaudeCard, effort="high")
