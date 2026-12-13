# CivicLens

**Scan the sign. Find the decision. Have your say.**

https://github.com/user-attachments/assets/1811dea4-0b46-40be-a501-8d181c3386f4

*1:51 demo with captions: a real zoning sign → the case it was about and how the City decided it; an open case → its next hearing and a draft comment; then everything within ½ mile of an address. Recorded Dec 12, 2026, replaying the app's saved Tavily, City GIS and Claude results.*

Atlanta posts zoning notices, but a sign is a snapshot of a moving process. CivicLens turns a photo of a notice, an agenda
screenshot, a case number or an address into an evidence-backed action card: what is proposed, where the case stands, the next
listed hearing, a calendar file and an editable public comment. Every factual claim links to the official agenda it came from.

Built at the Claude Community × Tavily Build Day, Atlanta, December 12, 2026 (City Hall Decoded track).

## How it works

1. **Claude (vision)** reads the notice: zoning case ID, legislation ID, address, any printed hearing date.
2. **Tavily Map + Extract** retrieve the official Atlanta City Council committee agendas (atlantacityga.iqm2.com).
3. A **deterministic resolver** links the zoning case (e.g. `U-26-19`) to its council legislation (`26-O-1700`) and meeting.
4. **Tavily Search** adds outside context that mentions the same case or address.
5. **Claude** writes a neutral, cited explanation, questions to ask and a draft comment; the hearing and `.ics` come from the
   official record, not from the model.

## Run it

```bash
cp .env.example .env            # ANTHROPIC_API_KEY, TAVILY_API_KEY
uv sync
uv run python -m scripts.ingest # fetch the agendas
uv run uvicorn app.server:app --port 8000
```

Open http://localhost:8000 and try `U-26-19`, `222 Kirkwood Rd NE` or upload a notice.

## Limits

Covers the Atlanta City Council committee agendas for Dec 14–16, 2026. A case missing from those agendas is reported as not found,
not as cancelled or approved. Not legal advice; confirm participation rules before attending or submitting a comment.
