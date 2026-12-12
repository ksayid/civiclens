# CivicLens UI contract

One entry point. The UI sends either text or an image and renders what comes back. Implemented in `app/entry.py` (wraps `pipeline.run`), mounted in `app/server.py`.

## Route

`POST /api/card` · `multipart/form-data`

| Field | Type | Required | Notes |
|---|---|---|---|
| `text` | string | one of `text`/`file` | Case number (`U-26-19`, `U-26-019`), legislation number (`26-O-1700`) or street address (`222 Kirkwood Rd NE`) |
| `file` | image | one of `text`/`file` | JPEG, PNG, WebP or GIF, ≤ 5 MB. If both are sent, identifiers read from the image win |
| `stance` | string | no | `questions` (default) · `support` · `oppose`; shapes the drafted comment only |

Errors (FastAPI `{"detail": "…"}`): `400` no input · `413` image > 5 MB · `415` wrong image type · `503` `TAVILY_CACHE=only` and this input was never cached (never synthetic data).

```bash
curl -s -F text=U-26-19 http://localhost:8000/api/card
curl -s -F file=@app/static/sample-notice-U-26-019.png http://localhost:8000/api/card
```

## Response

```ts
{
  stages: { label: string; ok: boolean; detail: string; ms: number | null }[];  // real completed steps, in order
  extracted: NoticeFields | null;   // Claude vision output; null for text input (see app/models.py NoticeFields)
  card: ActionCard & {
    is_labelled_recreation: boolean; // true only if the image itself says it is a recreation (banner / vision field)
    source_mode: "live" | "cache";   // "cache" = TAVILY_CACHE=only, or every Tavily call for this request came from .cache/tavily
    snapshot_as_of: string | null;   // when the official agenda snapshot was retrieved (ISO 8601 UTC)
  };
}
```

`ActionCard` is PLAN.md §7 (`app/models.py`):
- **Core fields:** `match_status` (`matched|ambiguous|not_found|unavailable`), `zoning_case_id`, `legislation_id`, `property_address`, `proposal_summary`, `documented_status`, `next_listed_hearing` (`Meeting`: `id, committee, starts_at, location, source_id, url`), `claims[{text, evidence_ids}]`, `questions_to_ask[]`, `public_comment`, `uncertainties[]`, `evidence[{id, url, title, quote, retrieved_at, kind}]`, `snapshot_as_of`.
- **Extras:** `possible_matches[]` (`AgendaItem`, filled when ambiguous), `notice_type`, `printed_contact`, `printed_hearing_date`.

Rendering rules:
- Every claim's `evidence_ids` exist in `evidence`; claims without them are dropped server-side.
- The hearing, `.ics` and calendar button use only `next_listed_hearing` (parsed agenda fields), never prose. It is null if the meeting is past or unknown.
- **When `source_mode` is `"cache"`,** show "Cached source replay · retrieved {snapshot_as_of}".
- **When `is_labelled_recreation` is true,** show a "Labelled recreation" badge.
- **When `match_status` is `ambiguous`,** render `possible_matches` as choices. A street-only match is never a verified match.
- Render all source text with `textContent`.

Calendar file: `GET /api/ics?case=U-26-19` (404 unless a single verified case; 409 if the hearing is past or unknown).

## Example (real output, trimmed; full file: `fixtures/hero_card.json`)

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
   "ms": 20210
  }
 ],
 "extracted": null,
 "card": {
  "match_status": "matched",
  "zoning_case_id": "U-26-19",
  "legislation_id": "26-O-1700",
  "property_address": "222 Kirkwood Road NE",
  "proposal_summary": "Zoning case U-26-19, filed as City Council legislation 26-O-1700, is an ordinance for a special use permit (SUP) that would allow a personal…",
  "documented_status": "Scheduled for a hearing, with no decision shown. Legislation 26-O-1700 (U-26-19) is on the agenda of the Atlanta City Council Zoning Committ…",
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
    "text": "Zoning case U-26-19 corresponds to City Council legislation 26-O-1700, according to the official agenda item.",
    "evidence_ids": [
     "item-4280-26-O-1700"
    ]
   },
   {
    "text": "The item is described as \"AN ORDINANCE BY ZONING COMMITTEE FOR A SPECIAL USE PERMIT FOR A PERSONAL CARE HOME PURSUANT TO SECTION 16-06A.005(…",
    "evidence_ids": [
     "item-4280-26-O-1700"
    ]
   },
   "…"
  ],
  "questions_to_ask": [
   "How many residents would the proposed personal care home serve, and who would operate it?",
   "Has NPU O reviewed U-26-19, and what was its recommendation?",
   "…"
  ],
  "public_comment": "Dear Members of the Zoning Committee,\n\nMy name is [name], and I am writing as [your connection to the property] regarding U-26-19 (26-O-1700), a special use permit request for a personal care home at …",
  "uncertainties": [
   "No printed notice was supplied, only the case number, so notice details and earlier hearing dates could not be checked.",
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
  "possible_matches": [],
  "notice_type": null,
  "printed_contact": null,
  "printed_hearing_date": null
 }
}
```

Other fixtures: `fixtures/ambiguous.json` (`432 Inman St SW` → 26-O-1513 / 26-O-1664), `fixtures/not_found.json` (`Z-99-999`).
