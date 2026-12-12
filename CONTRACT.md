# CivicLens UI contract

One entry point. The UI sends either text or an image and renders what comes back. Implemented in `app/entry.py` (wraps `pipeline.run`), mounted in `app/server.py`.

## Route

`POST /api/card` · `multipart/form-data`

| Field | Type | Required | Notes |
|---|---|---|---|
| `text` | string | one of `text`/`file` | Case number (`U-26-19`, `U-26-019`), legislation number (`26-O-1700`) or street address (`222 Kirkwood Rd NE`) |
| `file` | image | one of `text`/`file` | **JPEG or PNG only**, ≤ 5 MB; the content is checked, not just the declared type. If both are sent, identifiers read from the image win |
| `stance` | string | no | `questions` (default) · `support` · `oppose`; shapes the drafted comment only |

Errors (FastAPI `{"detail": "…"}`):
- `400`: no input.
- `413`: declared image > 5 MB.
- `415`: not a JPEG/PNG, by declared type or by content (e.g. a renamed file).
- `503`: replay mode has nothing saved for this input. Either `TAVILY_CACHE=only` with a missing Tavily call, or `RESULT_CACHE=only` with no saved card. Never synthetic data.

```bash
curl -s -F text=U-26-19 http://localhost:8000/api/card
curl -s -F file=@app/static/sample-notice-U-26-019.png http://localhost:8000/api/card
```

### Caching (server env, both labelled in the response)

| Env | Values | Effect |
|---|---|---|
| `TAVILY_CACHE` | `on` (default) · `off` · `only` | Reuse identical Tavily calls from `.cache/tavily/`; `only` = never call Tavily |
| `RESULT_CACHE` | `on` (default) · `off` · `only` | Replay a saved complete card for identical input (image bytes or normalised text + stance + model + result version) from `.cache/results/`; `only` = replay or 503. Only complete cards are saved. `uv run python -m scripts.prewarm` fills it for all demo inputs |

## Response

```ts
{
  stages: { label: string; ok: boolean; detail: string; ms: number | null }[];  // real completed steps, in order.
                          // A replay starts with "Replayed saved result"; needs_input stops at "Case number not readable".
  extracted: NoticeFields | null;   // Claude vision output; null for text input
  card: ActionCard & {
    is_labelled_recreation: boolean; // true only if the image itself says it is a recreation (vision field)
    source_mode: "live" | "cache";   // "cache" = TAVILY_CACHE=only, or every Tavily call for this request came from
                                     // .cache/tavily (replays and needs_input make no Tavily calls, so they are "cache")
    snapshot_as_of: string | null;   // when the official agenda snapshot was retrieved (ISO 8601 UTC)
    coverage: { loaded: number; expected: number; label: string; missing_urls: string[] } | null;
                                     // committees in the snapshot, e.g. "5 of 5 committees"; a page that fails is listed, never filled in
    discovery: "seeded" | "mapped" | null; // "seeded": Tavily Map found no meeting URLs on the calendar, so the seeded meeting pages were extracted
    result_cached: boolean;          // true = this whole card was replayed from .cache/results
    result_generated_at: string | null; // when a replayed card was originally generated (ISO 8601 UTC)
    ics_url: string | null;          // "/api/ics?case=26-O-1700" when next_listed_hearing is set, else null (see Calendar file)
  };
}

type NoticeFields = {               // only what the image visibly shows (app/models.py)
  input_type: "notice_photo" | "agenda_screenshot" | "other_image";
  sign_type: "Z" | "U" | "V" | "T" | null;  // the big letter on an Atlanta City Planning sign
  zoning_case_id: string | null; legislation_id: string | null; property_address: string | null;
  printed_hearing_date: string | null; printed_hearing_type: string | null;
  is_labelled_recreation: boolean; visible_text: string;
  confidence: "high" | "medium" | "low";    // of the case-number reading; low if any digit is unclear
  candidates: string[];                     // possible readings of an unclear case number
};
```

`ActionCard` is PLAN.md §7 (`app/models.py`):
- **`match_status`:** `matched | ambiguous | not_found | unavailable | needs_input`.
- **Core fields:** `zoning_case_id`, `legislation_id`, `property_address`, `proposal_summary`, `documented_status`, `next_listed_hearing` (`Meeting`: `id, committee, starts_at, location, source_id, url`), `claims[{text, evidence_ids, quote}]`, `questions_to_ask[]`, `public_comment`, `uncertainties[]`, `evidence[{id, url, title, quote, retrieved_at, kind}]`, `snapshot_as_of`.
- **Extras:**
  - `possible_matches[]` (`AgendaItem`, when ambiguous)
  - `sign_type` (Z/U/V/T, from the image)
  - `input_request` (needs_input: what to ask the user)
  - `candidates[]` (needs_input: possible readings, possibly empty)
  - `printed_hearing_date`
  - `record_actions[]`: `{date, body, action, meeting_id, evidence_id}`, chronological. `action` is the verbatim result text from the official legislative history (e.g. `"ADOPTED [13 TO 0]"`). `[]` when none.
  - `AgendaItem.recorded_action` (optional): a result printed on a past meeting page.
  - `notice_type` and `printed_contact`, always null and kept only for compatibility.

### Server-side guarantees (`app/card.finalize`, after Claude drafts an ActionCard-shaped `ClaudeCard`)

- **Ids, address and hearing are overwritten from our records.** `zoning_case_id`, `legislation_id`, `property_address` and `next_listed_hearing` come from the parsed agenda, never from Claude.
- **`documented_status` is fixed text,** exactly one of:
  - `"Listed on upcoming committee agenda"`
  - `"Listed on a committee agenda whose meeting date has passed"`
  - `"Adopted by City Council"`, only when a City Council row in the official legislative history says ADOPT.
  It is null when not matched.
- **Decided or past cases** (adopted, or the listed meeting has passed): `next_listed_hearing`, `public_comment` and `ics_url` are null, `/api/ics` refuses the case, and the card shows `record_actions` instead of a hearing.
- **`record_actions` come only from the official record**, quoted verbatim with the meeting and an evidence id. Never written by Claude.
- **Claims citing unknown evidence ids are dropped.**
- **`Claim.quote` is a verbatim substring** of the cited stored excerpt; a non-verbatim quote is nulled, not shown.
- **URLs in prose are checked.** Any URL that isn't one of our evidence URLs becomes `[link removed]`.
- **`questions_to_ask` has 3–5 items.**
- **`public_comment` is checked against the rules:** 80–120 words, contains `[name]`, contains both ids, no claimed residence or stance unless the user chose a stance. If it fails, a neutral template replaces it.
- **`uncertainties` start with the known gaps** from the record: no ZRB/NPU recommendation, missing NPU or district. Claude's own caveats follow.
- **The "Action card ready" stage `detail`** lists every correction made (e.g. "comment replaced by template"), or "all checks passed".

### `needs_input`

Returned when an image has no readable case number, or an unclear one. The pipeline stops: there are no claims, no hearing and no evidence, and nothing is guessed.
- Show `input_request` and a text box.
- Offer each of `candidates[]` as one-click suggestions. They are readings to confirm, not matches.
- Resubmit the typed value as `text`.

Rendering rules:
- Every claim's `evidence_ids` exist in `evidence`; claims without them are dropped server-side.
- When `quote` is set, show it as the claim's supporting excerpt, linked to the cited evidence. When null, show the claim with its source link only.
- The hearing, `.ics` and calendar button use only `next_listed_hearing` (parsed agenda fields), never prose. It is null if the meeting is past or unknown.
- **When `source_mode` is `"cache"`,** show "Cached source replay · retrieved {snapshot_as_of}".
- **When `result_cached` is true,** also show "Replayed saved result · generated {result_generated_at}".
- **When `is_labelled_recreation` is true,** show a "Labelled recreation" badge.
- **When `match_status` is `ambiguous`,** render `possible_matches` as choices. A street-only match is never a verified match.
- **Evidence with `kind: "local_context"`** comes from the optional context search (below). Show it apart from the official record.
- Render all source text with `textContent`.

### Context search (matched cards only; never blocks the card)

After a match, the server runs 2–3 Tavily **basic** searches built from the case ID, legislation ID and address
(e.g. `"U-26-19" "Kirkwood" Atlanta`, `"26-O-1700" Atlanta zoning`, `"222 Kirkwood" Atlanta zoning`), in parallel, 12 s deadline.
No `include_domains`, no `time_range`.
- **Kept** only if title + content contains the case ID (`U-26-019` counts), the legislation ID, or a street number plus street name (`222 Kirkwood Rd`). `iqm2.com` results are dropped (already cited as `official_agenda`).
- **Kept results** are added to `evidence` as `ctx-0, ctx-1, …` with `kind: "local_context"`.
- **On an error, a timeout, or zero kept results,** the card is still returned. `uncertainties[]` gets one entry beginning `Local context unavailable:` and the stage reads `Context search unavailable` (error) or `Context searched · 0 relevant result(s) · context unavailable`.
- **A card whose context search errored is never saved to the result cache.**

## Calendar file

`GET /api/ics?case=<case ID | legislation ID | address>` → `text/calendar` attachment `civiclens-<id>.ics`. Link to `card.ics_url`; don't build the URL.

Generated deterministically from the parsed `Meeting` and `AgendaItem` (`app/ics.py`). The same record always gives the same bytes. Fields:
- `DTSTART`: UTC (`20261214T160000Z` = Dec 14 11:00 AM ET).
- `UID`: uuid5 of meeting URL + legislation ID.
- `DTSTAMP`: when the agenda snapshot was retrieved.
- `SUMMARY`: `<committee>: <case ID> / <legislation ID>`.
- `LOCATION`: the parsed room, or "Room not listed on the official agenda".
- `DESCRIPTION`: the case ID, legislation ID, address, official agenda URL and item excerpt.
- `URL`.
- `VALARM`: `TRIGGER:-PT1H`.
- **No `DTEND`:** the agenda publishes no end time.

No file is returned, with a reason in `{"detail": "…"}`:
- **`404`:** not a single verified case (`not in the loaded official agendas`, or `matches N agenda items`).
- **`409`:** the hearing has already taken place, the case is decided (e.g. adopted by City Council), or the agenda lists no start time.

```bash
curl -OJ "http://localhost:8000/api/ics?case=U-26-19"   # -> civiclens-U-26-19.ics (fixtures/civiclens-U-26-19.ics)
```

## Example: matched (real output, trimmed; full file `fixtures/hero_card.json`, generated fresh with `RESULT_CACHE=off`)

`curl -s -F text=U-26-19 http://localhost:8000/api/card`

```json
{
 "stages": [
  {
   "label": "Official agendas loaded",
   "ok": true,
   "detail": "4 meetings · retrieved 2026-12-12T19:18:24+00:00 · cached",
   "ms": 0
  },
  {
   "label": "Matching legislation found",
   "ok": true,
   "detail": "U-26-19 → 26-O-1700",
   "ms": null
  },
  {
   "label": "Hearing details checked",
   "ok": true,
   "detail": "Zoning Committee · 2026-12-14T11:00:00-05:00",
   "ms": null
  },
  {
   "label": "Context searched",
   "ok": true,
   "detail": "1 relevant result(s)",
   "ms": 0
  },
  {
   "label": "Action card ready",
   "ok": true,
   "detail": "7 cited claims · all checks passed",
   "ms": 32231
  }
 ],
 "extracted": null,
 "card": {
  "match_status": "matched",
  "zoning_case_id": "U-26-19",
  "legislation_id": "26-O-1700",
  "property_address": "222 Kirkwood Road NE",
  "proposal_summary": "This is a request for a special use permit that would allow a personal care home at 222 Kirkwood Road NE, under Section 16-06A.005(1)(G) of …",
  "documented_status": "Listed on upcoming committee agenda",
  "next_listed_hearing": {
   "id": "4280",
   "committee": "Zoning Committee",
   "starts_at": "2026-12-14T11:00:00-05:00",
   "location": "Council Chamber",
   "source_id": "meeting-4280",
   "url": "https://atlantacityga.iqm2.com/Citizens/Detail_Meeting.aspx?ID=4280"
  },
  "claims": [
   {
    "text": "Zoning case U-26-19 appears on the Zoning Committee agenda as ordinance (legislation) 26-O-1700.",
    "evidence_ids": [
     "item-4280-26-O-1700"
    ],
    "quote": "U-26-19 AN ORDINANCE BY ZONING COMMITTEE"
   },
   {
    "text": "The ordinance concerns a special use permit for a personal care home under Section 16-06A.005(1)(G).",
    "evidence_ids": [
     "item-4280-26-O-1700"
    ],
    "quote": "FOR A SPECIAL USE PERMIT FOR A PERSONAL CARE HOME PURSUANT TO SECTION 16-06A.005(1)(G)"
   },
   "…"
  ],
  "questions_to_ask": [
   "How many residents would the proposed personal care home serve, and what staffing or operating arrangements are described in the application…",
   "What criteria does the City use to evaluate a special use permit under Section 16-06A.005(1)(G)?",
   "…"
  ],
  "public_comment": "My name is [name]. I am writing as [your connection to the property] regarding zoning case U-26-19, legislation 26-O-1700, a proposed special use permit for a personal care home at 222 Kirkwood Road N…",
  "uncertainties": [
   "The agenda record shows no Zoning Review Board (ZRB) or NPU recommendation for this item.",
   "No printed public notice was supplied. Only the typed case number U-26-19 was provided, so no notice text or earlier printed hearing date co…",
   "…"
  ],
  "evidence": [
   {
    "id": "item-4280-26-O-1700",
    "url": "https://atlantacityga.iqm2.com/Citizens/Detail_LegiFile.aspx?Frame=&MeetingID=4280&MediaPosition=&ID=41811&CssClass=",
    "title": "26-O-1700 · Zoning Committee",
    "quote": "U-26-19 AN ORDINANCE BY ZONING COMMITTEE FOR A SPECIAL USE PERMIT FOR A PERSONAL CARE HOME PURSUANT TO SECTION 16-06A.005(1)(G) FOR PROPERTY…",
    "retrieved_at": "2026-12-12T19:18:26+00:00",
    "kind": "official_agenda"
   },
   {
    "id": "meeting-4280",
    "url": "https://atlantacityga.iqm2.com/Citizens/Detail_Meeting.aspx?ID=4280",
    "title": "2026/12/14 11:00 AM Zoning Committee Regular Committee Meeting - Web Outline - City of Atlanta, Georgia",
    "quote": null,
    "retrieved_at": "2026-12-12T19:18:26+00:00",
    "kind": "official_agenda"
   },
   "…"
  ],
  "snapshot_as_of": "2026-12-12T19:18:24+00:00",
  "is_labelled_recreation": false,
  "source_mode": "cache",
  "result_cached": false,
  "result_generated_at": null,
  "sign_type": null,
  "input_request": null,
  "candidates": [],
  "possible_matches": [],
  "printed_hearing_date": null
 }
}
```

## Example: needs_input (real output; `fixtures/needs_input.json`, the 2018 Carey Park "Z" sign photo, fine print unreadable)

`curl -s -F file=@demo/samples/carey-park-Z-sign-2018-saportareport.jpg http://localhost:8000/api/card`

```json
{
 "stages": [
  {
   "label": "Case number not readable",
   "ok": false,
   "detail": "sign type Z · please type the case number",
   "ms": 2600
  }
 ],
 "extracted": {
  "input_type": "notice_photo",
  "sign_type": "Z",
  "zoning_case_id": null,
  "legislation_id": null,
  "property_address": null,
  "printed_hearing_date": null,
  "printed_hearing_type": null,
  "is_labelled_recreation": false,
  "visible_text": "Z Zoning Application 404-330-6145 (small text unreadable). Nearby sign: NETWORK CAPITAL BUYS HOUSES Any Condition • Any …",
  "confidence": "low",
  "candidates": []
 },
 "card": {
  "match_status": "needs_input",
  "sign_type": "Z",
  "input_request": "The case number on this rezoning notice isn't readable. Type the application number printed on the sign (for example U-26-19) or the property address.",
  "candidates": [],
  "claims": [],
  "next_listed_hearing": null,
  "evidence": [],
  "snapshot_as_of": "2026-12-12T18:41:25+00:00",
  "is_labelled_recreation": false,
  "source_mode": "cache",
  "result_cached": false
 }
}
```

Other fixtures: `fixtures/ambiguous.json` (`432 Inman St SW` → 26-O-1513 / 26-O-1664), `fixtures/not_found.json` (`Z-99-999`), `fixtures/context_unavailable.json` (`U-26-19` with Tavily forced to fail: still a full matched card), `fixtures/civiclens-U-26-19.ics`, and `fixtures/z26_21_card.json`.

**`z26_21_card.json` is a decided case:** the real WABE sign photo's Z-26-21 → 26-O-1218, status `"Adopted by City Council"`, five verbatim `record_actions` from Mar 9 to the Jun 1, 2026 adoption [13 to 0], and no hearing or comment. It was generated while meeting 4267 was still a seed. That seed has since been dropped for Tavily discovery, so a rerun on current main may list fewer history rows until discovery lands.

---

# Around this address: `POST /api/area` (added Dec 12 ~14:45, branch `area-search`)

Type an address instead of uploading a sign → every zoning case the City has mapped near it, the upcoming hearings
nearby, and a short cited Claude digest. Implemented in `app/area.py`; mounted in `app/server.py`. `/api/card` is unchanged.

| Field | Type | Required | Notes |
|---|---|---|---|
| `text` | string | yes | Street address (`222 Kirkwood Rd NE`). ", Atlanta, GA" is appended when no city is given |
| `radius_mi` | number | no | default `0.5`, clamped to 0.1–1.0 |
| `years` | int | no | default `10` (cases whose docket year is in the last 10 years); `0` = all years. Older ones are counted in `older_count` |

Errors: `400` empty text · `503` replay mode with nothing saved (same rules as `/api/card`).

```bash
curl -s -F "text=432 Inman St SW" http://localhost:8000/api/area
```

Sources, all official: the City of Atlanta address locator (`GIS_CompositeLocator_2024`), the City GIS layers
Rezoning Cases / Special Use Permits / Land Use Amendments (spatial query within the radius), NPU and Council District
polygons, and the loaded IQM2 committee agendas (upcoming hearings, placed with the same locator).

```ts
{
  stages: { label, ok, detail, ms }[];   // Address placed → City zoning records searched → Upcoming hearings checked → Neighbourhood digest ready
  area: {
    match_status: "ok" | "needs_input";  // needs_input: the locator score was < 90. Show input_request + candidates (may be empty)
    query: string; matched_address: string | null; geocode_score: number | null;
    location: { lon: number; lat: number } | null;
    npu: string | null; council_district: string | null;
    radius_mi: number; since_year: number | null;
    upcoming: AreaCase[];   // on a loaded committee agenda near the address, nearest first. These carry upcoming_hearing
    cases: AreaCase[];      // City GIS history, newest docket year first, then nearest. A case already in `upcoming` is not repeated
    older_count: number;    // cases before since_year (not listed)
    counts: { rezoning, special_use_permit, land_use_amendment, upcoming: number };
    digest: { headline: string | null; points: { text: string; case_ids: string[] }[]; questions_to_ask: string[] } | null;
    sources: { label, url, retrieved_at }[];
    input_request: string | null; candidates: string[];
    result_cached: boolean; result_generated_at: string | null; source_mode: "live" | "cache";
  }
}

type AreaCase = {
  id: string;             // docket as the City records it: Z-25-067, U-22-025, CDP-25-026 (agenda items: Z-26-51 or 26-O-1664)
  kind: "rezoning" | "special_use_permit" | "land_use_amendment" | "council_legislation";
  kind_label: string;     // "Rezoning", "Special use permit", ...
  year: number | null;    // from the docket number
  summary: string;        // deterministic from the record: "Rezoning R-4 → NC-15 (0.21 acres)", "Special use permit: Personal Care Home"
  address: string | null; // SUP and agenda items only (rezoning polygons have no address field)
  city_status: string | null;  // the City's own label, shown verbatim: GIS "Complete" / "Pending" / "Filed" / "Denied" / "Approved",
                               // or "Listed on upcoming committee agenda". Never say "approved" for "Complete".
  ordinance_id: string | null; ordinance_url: string | null;  // ordinance_url = City final-action PDF when linked
  distance_mi: number; on_property: boolean;                  // on_property: the address falls inside this case's parcel
  upcoming_hearing: Meeting | null;   // parsed agenda fields only (same rule as the action card); use it for date/time/place
  legislation_id: string | null;      // when on a loaded agenda → open the action card with POST /api/card text=<id>
  source: { label: string; url: string; retrieved_at: string };  // url = the City GIS record (HTML) or the agenda item
};
```

### Tavily stages (added ~14:45; optional fields, older responses simply lack them)

Stages after "Upcoming hearings checked": `Final actions read (Tavily Extract)` → `Local coverage searched (Tavily Search)` →
digest. Either can fail (`… unavailable`, ok=false) without blocking the list.

```ts
area.decisions: FinalAction[];   // City final-action PDFs (ordinance_url of the newest ≤8 decided cases), read by Tavily Extract,
                                 // parsed by OUR regexes (not Claude). Only PDFs where something parsed are listed.
type FinalAction = {
  case_id: string;               // = AreaCase.id in area.cases (join on it)
  ordinance_id: string | null; url: string /* the PDF */; retrieved_at: string;
  property_address: string | null;     // from the ordinance caption (also copied into AreaCase.address when that was null)
  caption: string | null;              // ordinance caption, owner/applicant names removed
  application_filed: string | null;    // as printed, "10/07/2025"
  staff_recommendation: string | null; npu_recommendation: string | null; zrb_recommendation: string | null;  // "Approval conditional", "Denial", …
  council_result: string | null;       // verbatim, "ADOPTED AS AMENDED BY CONSENT VOTE [12 TO 0]"
  council_result_date: string | null;  // ISO date of that council action
  quote: string | null;                // verbatim PDF excerpt containing the result
};
area.news: NewsItem[];           // Tavily Search, one search per case (upcoming first, then decided cases where the NPU and the result differ)
type NewsItem = {
  id: string;                    // "N1"… — the digest may cite it in points[].case_ids next to the case id
  title: string; url: string; site: string; snippet: string | null; published_date: string | null;
  case_ids: string[];            // nearby cases the page names
  mentions: string[];            // what matched: "Z-25-067", "432 INMAN", or the case's street ("HOWARD STREET") for its own search
  retrieved_at: string; query: string;
};
```

Kept only if the page says Atlanta and names a nearby case number / ordinance (anywhere), or a house-number address on a
non-PDF, non-.gov/.mil page that uses planning words (zoning, permit, development…). A street-name-only
match counts just for the case its own search was about, on a non-.gov, non-PDF page that also mentions zoning. Listing sites,
social media, IQM2/atlantaga.gov/the PDFs themselves are excluded. Label news as "Local coverage (not official)".

Suggested rendering: in each history row, if a `decisions` entry has the same `case_id`, show "Staff · NPU · ZRB" as three
small labels plus `council_result` (verbatim) and its date, linked to `url` as "Final action (PDF, read with Tavily)". Under the
digest, a "Local coverage" list: `site` · `title` (link) · `snippet`, with its case_ids as chips.

Real example in `fixtures/area_hero.json`: Z-25-067 (78/88 Howard St NE) Staff "Approval conditional" · NPU "Denial" · ZRB
"Approval conditional" · "ADOPTED AS AMENDED BY CONSENT VOTE [12 TO 0]" 2026-05-18, plus Urbanize / Busybody / Rough Draft coverage (N1–N4).

Prewarmed (`RESULT_CACHE=only` replays): 222 Kirkwood Rd NE, 222 Kirkwood Road NE, 432 Inman St SW, 2400 Leila Ln SE,
2400 and 2413 Leila Lane SE, 3012 Arden Road NW, 90 Broad St SW (the venue: U-24-042 hotel permit at 88 Elliott St SW ↔
Urbanize's Centennial Yards hotel coverage). Multi-parcel inputs ("2400 and 2413 Leila Lane SE") are placed at the first parcel.

Rendering rules:
- Hearing date/time/room only from `upcoming_hearing`. The digest is told not to state them, and server-side checks drop any point that names a date or time that isn't a listed hearing day.
- Digest `case_ids` always exist in `upcoming`/`cases`. Render them as chips that scroll to the case row. Points citing unknown ids are dropped server-side.
- Show `city_status` verbatim with the label "City record". Link `ordinance_url` as "Final action (PDF)" and `source.url` as "City record".
- For an `upcoming` item, offer "Open action card" → `POST /api/card` with `text=<legislation_id>`. It already has a saved result for every agenda U/Z case.
- No people's names are ever returned (grantee/approver fields are never requested from the GIS).

Fixtures (real output, generated live): `fixtures/area_hero.json` (222 Kirkwood Rd NE: U-26-19 on the property + 8 cases),
`fixtures/area_432_inman.json` (2 upcoming on the property + 16 cases), `fixtures/area_needs_input.json`.
