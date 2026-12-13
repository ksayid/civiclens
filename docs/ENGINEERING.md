# CivicLens: engineering notes

This is the technical companion to the [README](../README.md). It describes what the code does today (the hackathon implementation, unchanged since December 12, 2026), where model reasoning stops and deterministic code takes over, and what the checks do and don't establish. Links point to the implementation.

## The thesis

Most of what a resident needs to know about a zoning case is already public: a GIS layer says where it is, an agenda says when it's heard, a legislation page and a final-action PDF say how the votes went, and local news says why people care. The hard part is finding the right records for a place and connecting them reliably.

CivicLens builds that structured, domain-specific context first, with the City's GIS, Tavily and deterministic parsing, and only then asks Claude to explain it. Identity, dates, votes and documented status come from records; Claude writes the explanation, and code checks what it may claim.

## Address workflow

Entry point: `POST /api/area` → [`app/area.py`](../app/area.py).

1. **Locate.** The City's own composite locator (`GIS_CompositeLocator_2024/GeocodeServer/findAddressCandidates`) returns a point. ", Atlanta, GA" is added when the input has no city, state or ZIP; a match needs a score of 90 or more, otherwise the user gets up to four suggested addresses. NPU and council district come from point-intersect queries on City boundary layers. No third-party geocoder is used.
2. **Find nearby cases.** Three City GIS layers are queried with a buffer of the radius (default 0.5 mi): Rezoning Cases, Special Use Permits and Land Use Amendments. Only whitelisted fields are requested; fields that hold people's names are never requested. Polygons are grouped by docket, and distance is the minimum distance from the point to the polygon on a local flat-earth projection; a point inside the polygon is "on this property". Summaries (`R-4A → PD-H (0.67 acres)`) are built by code, not by Claude.
3. **Count and list.** The year comes from the docket number. Counts cover every year; cases since 2017 are listed and older ones counted (`older_count`).
4. **Join the agendas.** Every item in the loaded agenda snapshot that has an address is geocoded with the same locator and kept if it falls inside the radius; matching GIS cases are merged by normalized docket. An item counts as upcoming only if its meeting starts in the future.
5. **Read the decisions (Tavily Extract).** For up to eight listed cases with a final-action PDF link, one batched Extract call reads the PDFs. Regular expressions, not the model, pull out staff, NPU and ZRB recommendations, the Council result line and the application date; the caption is cut before any owner or applicant field.
6. **Find local coverage (Tavily Search).** Up to four searches, prioritizing upcoming items and contested decisions, with government and social domains excluded. A result is kept only if it names a nearby case strongly (docket in either padding, legislation or ordinance id, or house number plus street word); address-only matches must be non-PDF, non-government pages with planning vocabulary. Kept items are labelled "Local coverage (not official)".
7. **Digest (Claude) and checks.** Claude writes a headline, cited points and questions under explicit rules (no names, no URLs, no hearing dates, "marked Complete in the City's GIS" rather than "approved"). [`check_digest`](../app/area.py) then drops any point that cites no known case, names an unknown id, contains a link, or states a time or date that isn't a listed hearing or Council-result date. If nothing survives, the digest is withheld.

## Notice and case workflow

Entry point: `POST /api/card` → [`app/pipeline.py`](../app/pipeline.py).

1. **Read the notice (Claude vision).** Images are checked by their bytes (JPEG or PNG, up to 5 MB). Claude returns typed fields: sign type, zoning case id, legislation id, address, printed hearing, whether a recreation banner is visible, confidence and candidate readings. The prompt treats text in the image as data, and an unclear character means low confidence and a null id. → [`app/models.py`](../app/models.py) `NoticeFields`, [`app/prompts.py`](../app/prompts.py)
2. **Route.** A confident, well-formed zoning id is used first, then a legislation id, then a printed address.
3. **Corroborate an unclear reading.** When routing finds nothing, `corroborated_reading` tries the candidate readings (filtered to the sign's letter, at most three). Each must resolve to a record, using discovery if needed, and a second printed field must match that same record: the sign's `FROM X TO Y` zoning change (whole-token zones) or its address. The reading is used only if exactly one is confirmed; otherwise the user is asked to type the number. For the real Z-26-21 sign, the readings `Z-26-21` and `Z-26-2l` plus the handwritten change "From R-3 to R-3/LBS" resolve to legislation 26-O-1218. → [`tests/test_corroborate.py`](../tests/test_corroborate.py)
4. **Resolve.** [`app/resolve.py`](../app/resolve.py) normalizes zoning ids (`U-26-019` ≡ `U-26-19`), legislation ids (`26-O-1700`) and addresses (house number and street words; multi-parcel "A and B" split). Ids must match exactly. Same street with a different number, or a street-only query, is "ambiguous", never "matched". Re-filings of one zoning case under new legislation numbers collapse into one case.
5. **Agendas.** [`app/agendas.py`](../app/agendas.py) loads five seeded committee meetings (December 14–16, 2026). Tavily Map over the council calendar returned no URLs, so the seeded meeting pages are read with Tavily Extract (basic, retried once at advanced depth). The parser reads items, case ids, meeting date and time in America/New_York, addresses, NPU and district, and removes `OWNER:` and `APPLICANT:` fields.
6. **Discovery (Tavily Search).** If a case isn't in the loaded agendas, [`app/discovery.py`](../app/discovery.py) searches the council's agenda site for the agenda's own wording (for example `Z-26-21 AN ORDINANCE BY ZONING COMMITTEE`), keeps only hits whose title and content contain the exact id, extracts up to 14 meeting pages newest first (plus a 2023–2026 meeting index, so re-filed cases are followed to every filing), and follows up to three legislation history pages. Free text is never searched.
7. **History.** For a listed meeting that has passed, [`app/history.py`](../app/history.py) extracts the legislation page and parses each recorded action and result verbatim, in date order.
8. **Card (Claude) and finalize.** Claude writes a proposal summary, claims with evidence ids and quotes, questions, a public comment and uncertainties. [`card.finalize`](../app/card.py) then fixes everything that should come from records and checks the rest (next section).

The workflows meet in the interface: an upcoming item found by address search has an *Open action card* button that runs the case workflow on its legislation id, and a card with an address links back to address search.

## What Claude decides, and what it doesn't

| From the records, in code | From Claude, then checked |
|---|---|
| Zoning case and legislation ids, and the link between them | Plain-language proposal summary |
| Committee, date, time and place of the next listed hearing (only if it's in the future) | Claims, each citing evidence ids, with optional quotes |
| Recorded actions and votes; documented status (for example "Adopted by City Council" only when a Council row's action is an adoption) | Questions to ask |
| The `.ics` calendar file | Draft public comment |
| Known gaps (no ZRB or NPU recommendation, missing NPU or district), listed first | Neighborhood digest points and questions |

Checks in [`card.finalize`](../app/card.py):

- A claim with no evidence ids, or citing an unknown id, is dropped.
- A quote must appear in the cited evidence or the full agenda item text, compared case-insensitively with whitespace collapsed; otherwise the quote is removed.
- A URL in a claim, summary or comment must exactly match one of our evidence URLs; any other becomes "[link removed]". The evidence list itself is ours, never the model's.
- Questions are capped at five and padded to three.
- For a future hearing, the comment must be 80–120 words, contain `[name]`, contain both ids verbatim, and not claim residence or take a position; otherwise a deterministic neutral template is used. A past hearing gets no comment.

What these checks **don't** establish: that each sentence is fully supported by what it cites. They verify references, quotations, links and dates, not meaning. In the digest, Council results restated in prose are not re-checked against the PDFs.

## Contradictory records

Near 90 Broad St SW, case Z-23-025 has two official answers. The City's final-action PDF for ordinance 23-O-1081, read with Tavily Extract, says `ADOPTED [13 TO 0]` on June 20, 2023. The City's rezoning layer labels the same case `Reserved`. CivicLens keeps both fields with their sources: the case row shows the Council result from the PDF and the City status from GIS side by side, each linked. In the saved run ([`fixtures/area_90_broad.json`](../fixtures/area_90_broad.json)), the digest also stated both values rather than choosing one. There is no dedicated discrepancy detector; the design choice is to never overwrite one source with another.

## Calendar files

[`app/ics.py`](../app/ics.py) builds the event from parsed meeting fields only: start time parsed as America/New_York and written in UTC, a deterministic UID, the snapshot's retrieval time as DTSTAMP, a one-hour reminder, no end time (none is published), and escaped, folded text. It refuses meetings with no time or a time in the past.

## Caching and replay

- `TAVILY_CACHE`, `GIS_CACHE` (defaults to the Tavily mode) and `RESULT_CACHE` each take `on`, `off` or `only`. Every Tavily and GIS response is stored with its retrieval time; complete results are stored under a key that includes a result version, the model and the input.
- In `only` mode a miss raises an error (HTTP 503) instead of producing anything. Replayed results carry `result_cached` and `result_generated_at`, and the interface labels them.
- Saved results never expire on their own; changing the version, model or input is the only invalidation. `.cache/` is not committed, so the dated outputs in [`fixtures/`](../fixtures/) are the way to inspect real results without keys.

## Models

All Claude calls use `claude-opus-5-5` through structured outputs ([`app/claude.py`](../app/claude.py)), with effort set per task: medium for reading notices, high for the action card, low for the digest. A refusal or a truncated response raises an error rather than producing a partial card.

## Tests

62 test cases (53 functions), all passing on December 13, 2026, in about 7 seconds, fully offline (autouse fixtures block network access). Coverage by file:

| File | Covers |
|---|---|
| `test_core.py` | agenda parsing, redaction, id and address resolution, ambiguity, calendar basics |
| `test_corroborate.py` | handwritten-reading corroboration, zone-change parsing, re-filed cases |
| `test_discovery.py` | discovery search rules, saving, history follow-up, replay misses |
| `test_history.py` | recorded actions, ordering, documented status |
| `test_card.py` | `finalize` against a hostile draft, known gaps, the template comment |
| `test_area.py` | polygon distance, digest checks, final-action parsing and redaction |
| `test_ics_context.py` | calendar validity and refusals, the `/api/ics` and `/api/card` routes, context search failure |
| `test_vision_routing.py` | routing, needs-input, candidates, image validation |

## What didn't work

- **Tavily Map** returned no URLs for the council calendar. Ingestion records that and reads seeded meeting pages with Extract; discovery uses Search for anything beyond them. Map is an attempted integration, not one the pipeline depends on.
- **A photo of an open case's sign** couldn't be found in a day. The only real sign located (Z-26-21, published by WABE on September 17, 2026) belonged to a case already decided, which became the demonstration of reading a sign and reconstructing what happened.

## Known limitations

- Atlanta only; agendas loaded for December 14–16, 2026. After that date, nothing in the snapshot is upcoming and calendar requests are refused by design.
- No scheduled refresh; saved results don't expire.
- Parsing depends on the City's page and PDF formats; older final-action PDF layouts often parse to nothing, and at most eight PDFs are read per address.
- Distances use a flat-earth approximation, which is adequate at half a mile.
- Card context search does not filter property-listing or people-search sites, unlike the address workflow's local-coverage filter.
- Known gaps ("no ZRB or NPU recommendation", "no NPU or district") are computed from the agenda item text only. For a decided case whose legislation page lists them, the statement is wrong; the baseline comparison caught this on Z-26-21.
- Participation guidance stops at the next documented committee consideration. It doesn't read whether a listing is a first reading or which stage takes public input, and it reported no comment procedure although the agenda prints a public-comment period.
- No user study and no retrieval benchmark; the small comparison in [`evaluation/`](evaluation/README.md) is a sanity check.
