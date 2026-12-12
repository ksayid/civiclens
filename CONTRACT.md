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
- **Core fields:** `zoning_case_id`, `legislation_id`, `property_address`, `proposal_summary`, `documented_status`, `next_listed_hearing` (`Meeting`: `id, committee, starts_at, location, source_id, url`), `claims[{text, evidence_ids}]`, `questions_to_ask[]`, `public_comment`, `uncertainties[]`, `evidence[{id, url, title, quote, retrieved_at, kind}]`, `snapshot_as_of`.
- **Extras:**
  - `possible_matches[]` (`AgendaItem`, when ambiguous)
  - `sign_type` (Z/U/V/T, from the image)
  - `input_request` (needs_input: what to ask the user)
  - `candidates[]` (needs_input: possible readings, possibly empty)
  - `printed_hearing_date`
  - `notice_type` and `printed_contact`, always null and kept only for compatibility.

### `needs_input`

Returned when an image has no readable case number, or an unclear one. The pipeline stops: there are no claims, no hearing and no evidence, and nothing is guessed.
- Show `input_request` and a text box.
- Offer each of `candidates[]` as one-click suggestions. They are readings to confirm, not matches.
- Resubmit the typed value as `text`.

Rendering rules:
- Every claim's `evidence_ids` exist in `evidence`; claims without them are dropped server-side.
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
- **`409`:** the hearing has already taken place, or the agenda lists no start time.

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
   "detail": "4 meetings · retrieved 2026-12-12T18:41:25+00:00 · cached",
   "ms": 1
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
   "detail": "6 cited claims",
   "ms": 24748
  }
 ],
 "extracted": null,
 "card": {
  "match_status": "matched",
  "zoning_case_id": "U-26-19",
  "legislation_id": "26-O-1700",
  "property_address": "222 Kirkwood Road NE",
  "proposal_summary": "Case U-26-19 is a request for a special use permit to operate a personal care home at 222 Kirkwood Road NE. It is filed as City of Atlanta l…",
  "documented_status": "Ordinance 26-O-1700 (zoning case U-26-19) is listed on the agenda for the Atlanta City Council Zoning Committee Regular Committee Meeting on…",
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
    "text": "Zoning case U-26-19 corresponds to council legislation 26-O-1700. The official agenda item for 26-O-1700 begins with 'U-26-19'.",
    "evidence_ids": [
     "item-4280-26-O-1700"
    ]
   },
   {
    "text": "The item is 'AN ORDINANCE BY ZONING COMMITTEE FOR A SPECIAL USE PERMIT FOR A PERSONAL CARE HOME PURSUANT TO SECTION 16-06A.005(1)(G) FOR PRO…",
    "evidence_ids": [
     "item-4280-26-O-1700"
    ]
   },
   "…"
  ],
  "questions_to_ask": [
   "How many residents would the proposed personal care home serve, and what does the application say about staffing and operations?",
   "Are any conditions proposed to be attached to the special use permit?",
   "…"
  ],
  "public_comment": "To the Atlanta City Council Zoning Committee: My name is [name], and I am [your connection to the property]. I am writing about U-26-19 (legislation 26-O-1700), a proposed special use permit for a per…",
  "uncertainties": [
   "No public notice was supplied, so this card relies only on the matched official agenda record and meeting listing.",
   "…"
  ],
  "evidence": [
   {
    "id": "item-4280-26-O-1700",
    "url": "https://atlantacityga.iqm2.com/Citizens/Detail_LegiFile.aspx?Frame=&MeetingID=4280&MediaPosition=&ID=41811&CssClass=",
    "title": "26-O-1700 · Zoning Committee",
    "quote": "U-26-19 AN ORDINANCE BY ZONING COMMITTEE FOR A SPECIAL USE PERMIT FOR A PERSONAL CARE HOME PURSUANT TO SECTION 16-06A.005(1)(G) FOR PROPERTY…",
    "retrieved_at": "2026-12-12T18:41:25+00:00",
    "kind": "official_agenda"
   },
   {
    "id": "meeting-4280",
    "url": "https://atlantacityga.iqm2.com/Citizens/Detail_Meeting.aspx?ID=4280",
    "title": "2026/12/14 11:00 AM Zoning Committee Regular Committee Meeting - Web Outline - City of Atlanta, Georgia",
    "quote": null,
    "retrieved_at": "2026-12-12T18:41:25+00:00",
    "kind": "official_agenda"
   },
   "…"
  ],
  "snapshot_as_of": "2026-12-12T18:41:25+00:00",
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

Other fixtures: `fixtures/ambiguous.json` (`432 Inman St SW` → 26-O-1513 / 26-O-1664), `fixtures/not_found.json` (`Z-99-999`), `fixtures/context_unavailable.json` (`U-26-19` with Tavily forced to fail: still a full matched card), `fixtures/civiclens-U-26-19.ics`.
