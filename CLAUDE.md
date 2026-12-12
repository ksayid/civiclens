# CivicLens: Claude Code guide

**Scan the sign. Find the decision. Have your say.** Atlanta Claude × Tavily Build Day, Sat Dec 12 2026 (City Hall Decoded track).
A photo of a zoning notice, an agenda screenshot, a case number or an address → the official agenda record → a cited action card with
the next listed hearing, a `.ics` file and an editable public comment.

**Build principle:** one real input, one real official case, one understandable result, one action the resident can take. Everything else is optional.
The full product spec lives in `docs/SPEC.md` (paste the latest version there).

## Commands

```bash
uv sync                                   # install
uv run pytest -q                          # parser / resolver / ics tests on the real Dec 14 Zoning agenda
uv run python -m scripts.ingest           # Tavily Map + Extract of the 5 committee agendas -> data/agenda_snapshot.json
uv run python -m scripts.ask "U-26-19" --no-claude      # text path without Claude
uv run python -m scripts.ask "U-26-19"                  # full card (needs Claude credits)
uv run python -m scripts.ask --image demo/notice.png    # vision path
uv run uvicorn app.server:app --reload --port 8000      # UI at http://localhost:8000
TAVILY_CACHE=only uv run uvicorn app.server:app --port 8000   # recording: replay saved Tavily results only
uv run python -m scripts.prewarm          # save complete cards for every demo input (samples, text samples, U/Z cases)
RESULT_CACHE=only TAVILY_CACHE=only uv run uvicorn app.server:app --port 8000   # fully offline replay (labelled in the UI)
```

## Files

| File | Role |
|---|---|
| `app/models.py` | Data contracts: Evidence, Meeting, AgendaItem, NoticeFields (vision), CardDraft (Claude prose), ActionCard (UI) |
| `app/prompts.py` | `VISION_PROMPT` (stage 1) and `CARD_SYSTEM` (stage 2) |
| `app/tavily_client.py` | Every Tavily call, disk-cached in `.cache/tavily/`; `TAVILY_CACHE=on/off/only`; `CacheMiss` never fabricates |
| `app/agendas.py` | Seed meeting IDs, Map discovery, batched Extract, IQM2 item parser (redacts owner/applicant names), snapshot |
| `app/resolve.py` | Deterministic ID/address normalisation and matching (exact first; street-only = possible matches) |
| `app/claude.py` | `read_notice()` (image → NoticeFields) and `draft_card()` via `messages.parse`, Opus 5.5, refusal fallback |
| `app/pipeline.py` | The one workflow used by server and CLI; returns `steps` for the progress list |
| `app/area.py` | `POST /api/area`: address → City locator → City GIS rezoning/SUP/land-use cases within a radius + nearby agenda hearings + cited Claude digest (CONTRACT.md, second half). GIS calls cached in `.cache/gis/` (`GIS_CACHE`, defaults to `TAVILY_CACHE`) |
| `app/ics.py` | Deterministic `.ics` from verified meeting fields; refuses unknown/past hearings |
| `app/server.py` | FastAPI: `/`, `POST /api/resolve` (form: text, file, stance), `GET /api/ics?case=`, `GET /api/status` |
| `app/static/index.html` | Upload / text input → steps → action card → evidence. Renders all source text with textContent |
| `tests/fixtures/iqm2_4280.json` | Real Tavily Extract of the Dec 14 Zoning Committee page |

## Verified data (Tavily, 2026-12-12 18:41 UTC)

- **P5 snapshot (2026-12-12 19:29 UTC, 5 of 5 committees):** 4351 Public Safety & Legal Administration (Mon Dec 14 1:00 PM, 89 items) now loads: basic Extract fails, so `ingest` retries that page once alone with `extract_depth="advanced"` (absolute item links, parsed too). Tavily Map is still called and recorded in `snapshot.map_call` (0 URLs) → `discovery: "seeded"`, and the stage reads "Official agendas loaded from seeded meeting pages". In `TAVILY_CACHE=only` a miss raises `CacheMiss` (Map, Extract and context Search alike; the API returns 503).
- Meetings parsed: 4280 Zoning (Mon Dec 14 11:00 AM, Council Chamber, 22 items), 4341 CD/HS (Tue Dec 15 1:30 PM), 4434 Transportation (Wed Dec 16 10:00 AM), 4302 Finance/Executive (Wed Dec 16 1:30 PM), all "Committee Room 55" except Zoning. **4351 (Public Safety, Dec 14) failed to extract**: retry alone or with `extract_depth="advanced"` if needed.
- Tavily Map of the calendar returns 0 URLs → seeds are used (`SEED_MEETING_IDS`). Still real Extract on the official pages.
- Hero: `U-26-19` ↔ `26-O-1700`, 222 Kirkwood Road NE, special use permit for a personal care home, NPU O, District 5, Zoning Committee Dec 14 11 AM.
- Secondary: `Z-26-70` ↔ `26-O-1702`, 2400 and 2413 Leila Lane SE, RG-2 → PD-MU (agenda text has no NPU/district for this item).
- `432 Inman St SW` is correctly **ambiguous** (26-O-1513 rezoning and 26-O-1664 land-use amendment).
- Stretch: `26-R-4475` (water/sewer write-off) is on Finance/Executive Dec 16.
- atlantaga.gov and Municode return only a banner/JS shell through Tavily: search snippets only. Live banner: "City of Atlanta Permit Services Suspended December 10–21 for New System Launch" (ATL OPAL).

## Sample images

`demo/samples/` (gitignored: press photos, keep them out of the repo) holds 11 test notices, served at `/samples` and shown as a
gallery. Credits: `SAMPLE_SOURCES.md` / `app/static/sample-sources.json`. Vision (P2) returns `sign_type` (Z/U/V/T only),
`zoning_case_id`, `is_labelled_recreation`, `confidence`, `candidates`. Only a confidently read, well-formed ID (or a printed address)
is routed to the resolver; otherwise the card is `match_status: "needs_input"` with `input_request` + `candidates` and no
claims/hearing/evidence. The page no longer shows the recreated notices (user decision; files stay on disk for testing): they still resolve to U-26-19 → 26-O-1700 via upload/API. The blank/unreadable press photos ask the user to type the number. `index.html` is owned by the UI session: message it before editing.

## Guardrails (do not break these)

1. A zoning case ID (U-26-19) and a legislation ID (26-O-1700) are different things; link them only from the agenda record.
2. Hearing date, time, place and the `.ics` come only from parsed `Meeting` fields, never from Claude's prose.
3. Every claim shown must cite evidence IDs that exist; `pipeline.run` drops claims that don't.
4. Never show owner/applicant names (private individuals). `agendas._clean` redacts them.
5. Never invent a hearing date, a sign photo, a comment channel or an approval status. A recreated notice must be labelled as recreated.
6. Context search is optional and must not block a valid card; results that don't mention the case/address are dropped.
7. A cache miss in replay mode is an error, never synthetic evidence. Replayed cards carry `result_cached` + `result_generated_at` and the UI labels them; only complete results are saved (`.cache/results/`). Show "Cached source replay · retrieved …" when `TAVILY_CACHE=only`.
8. Keys live only in `.env` (gitignored). Claude needs credits in the Console org that owns `ANTHROPIC_API_KEY`.

**Scope change (user, Dec 12 ~14:30):** address-first search of zoning activity in the area is in scope, via the City's own
locator and GIS layers (`app/area.py`). Still no third-party geocoders.

## Out of scope

Auth, databases, deployment, monitors, email/SMS, scraping Accela or Maps, auto-submitting comments,
legal advice, vote/price predictions, multi-agent frameworks, extra tabs before the core flow works.

## Time gates (ET)

2:00 text path + card · 2:30 photo path · 3:05 UI actions · 3:30 **stop adding features** · 3:45–4:05 record the video · 4:15 submit.
