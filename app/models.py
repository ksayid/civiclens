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


# ---- What Claude returns ---------------------------------------------------------------

class NoticeFields(BaseModel):
    """Claude vision output: only what the image visibly supports."""
    input_type: Literal["notice_photo", "agenda_screenshot", "other_image"]
    zoning_case_id: str | None
    legislation_id: str | None
    property_address: str | None
    printed_hearing_date: str | None
    printed_hearing_type: str | None
    visible_text: str
    confidence: Literal["high", "medium", "low"]
    candidates: list[str]  # alternative readings of an ambiguous identifier
    notice_type: str | None  # e.g. "Special Use Permit", "Rezoning", "Variance/Special Exception/Appeal", "Tree Appeal"
    sign_letter: str | None  # the large code letter on Atlanta City Planning signs: Z, U, V, S, T, B ...
    printed_contact: str | None  # phone number / website printed on the sign
    fields_blank: bool  # True if the sign has labelled fields (Application Number, Hearing Date) that are empty


class Claim(BaseModel):
    text: str
    evidence_ids: list[str]


class CardDraft(BaseModel):
    """The prose Claude writes. Hearing date/time/place and evidence come from the app, not from here."""
    proposal_summary: str
    documented_status: str
    claims: list[Claim]
    questions_to_ask: list[str]
    public_comment: str
    uncertainties: list[str]


# ---- What the UI renders -------------------------------------------------------------------

class ActionCard(BaseModel):
    match_status: Literal["matched", "ambiguous", "not_found", "unavailable"]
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
    result_cached: bool = False
    result_generated_at: str | None = None
