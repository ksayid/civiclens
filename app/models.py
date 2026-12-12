"""Data contracts (spec section 7). Models Claude fills have no defaults: structured outputs need every field required."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class Evidence(BaseModel):
    id: str
    url: str
    title: str
    quote: str | None
    retrieved_at: str
    kind: Literal["official_agenda", "official_notice", "official_guidance", "local_context"]


class Meeting(BaseModel):
    id: str
    committee: str
    starts_at: str | None  # ISO 8601 with offset
    location: str | None
    source_id: str  # Evidence id of the meeting page
    url: str


class AgendaItem(BaseModel):
    zoning_case_id: str | None
    legislation_id: str | None
    property_address: str | None
    raw_item_text: str  # owner/applicant names removed
    meeting: Meeting
    npu: str | None
    district: str | None
    evidence_ids: list[str]
    detail_url: str | None
    recorded_action: str | None = None  # verbatim result printed after the item on a past meeting page


class RecordAction(BaseModel):
    """One recorded action on a council item, verbatim from the official legislative history."""
    date: str  # ISO 8601 meeting start
    body: str  # e.g. "Zoning Committee", "Atlanta City Council"
    action: str  # verbatim result text, e.g. "ADOPTED [13 TO 0]"
    meeting_id: str
    evidence_id: str


# ---- What Claude returns ---------------------------------------------------------------

class NoticeFields(BaseModel):
    """Claude vision output (spec 6B + P2): only what the image visibly shows."""
    input_type: Literal["notice_photo", "agenda_screenshot", "other_image"]
    sign_type: Literal["Z", "U", "V", "T"] | None  # the big code letter on an Atlanta City Planning sign
    zoning_case_id: str | None
    legislation_id: str | None
    property_address: str | None
    printed_hearing_date: str | None
    printed_hearing_type: str | None
    is_labelled_recreation: bool  # the image itself says it is a recreation / not an official notice
    visible_text: str
    confidence: Literal["high", "medium", "low"]  # of the case number reading; low if any digit is unclear
    candidates: list[str]  # possible readings of an unclear case number (never a guess presented as fact)


class Claim(BaseModel):
    text: str
    evidence_ids: list[str]
    quote: str | None = None  # verbatim substring of the cited stored excerpt, else None


class ClaudeClaim(BaseModel):
    text: str
    evidence_ids: list[str]
    quote: str | None  # exact substring copied from the cited record, or null


class ClaudeCard(BaseModel):
    """What Claude returns for a matched case (ActionCard shape). Every field is re-checked in app/card.py."""
    zoning_case_id: str | None
    legislation_id: str | None
    property_address: str | None
    proposal_summary: str
    documented_status: str
    next_listed_hearing: Meeting | None
    claims: list[ClaudeClaim]
    questions_to_ask: list[str]
    public_comment: str
    uncertainties: list[str]
    evidence: list[Evidence]


# ---- What the UI renders -------------------------------------------------------------------

class ActionCard(BaseModel):
    match_status: Literal["matched", "ambiguous", "not_found", "unavailable", "needs_input"]
    zoning_case_id: str | None = None
    legislation_id: str | None = None
    property_address: str | None = None
    proposal_summary: str | None = None
    documented_status: str | None = None
    next_listed_hearing: Meeting | None = None
    claims: list[Claim] = []
    questions_to_ask: list[str] = []
    public_comment: str | None = None
    uncertainties: list[str] = []
    evidence: list[Evidence] = []
    snapshot_as_of: str | None = None
    possible_matches: list[AgendaItem] = []
    notice_type: str | None = None
    printed_contact: str | None = None
    printed_hearing_date: str | None = None
    record_actions: list[RecordAction] = []  # chronological; empty when none
    sign_type: str | None = None
    input_request: str | None = None  # needs_input: what to ask the user to type
    candidates: list[str] = []  # needs_input: possible readings of an unclear case number
    result_cached: bool = False
    result_generated_at: str | None = None
