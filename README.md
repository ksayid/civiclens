# CivicLens

**Understand what's changing in your community. Have your say.**

Decisions about how a neighborhood changes are made in public, but the records are hard to use. A single zoning case can be spread across a council agenda, a City GIS map layer, a final-action PDF and a few local news stories, and most of those sources assume you already know the case number.

CivicLens starts from an **address**. It finds the zoning cases around it, explains them in plain language with the official record quoted, and, when a case has an upcoming hearing, helps you take part: the hearing details, a calendar file, questions to ask and an editable draft comment. A photo of a zoning sign, an agenda screenshot or a case number also works.

It runs on the City of Atlanta's own GIS data, **Tavily** to find and read official documents and local reporting, and **Claude** to read images and write the explanations. Deterministic code decides which case is which, what the dates and votes are, and what Claude is allowed to claim.

An individual project, built at the Claude × Tavily Build Day in Atlanta on December 12, 2026 (City Hall Decoded track). See [Project context](#project-context) for what changed afterwards.

| Discover | Understand and participate |
|---|---|
| <img src="deck/assets/app-area-upcoming.jpg" width="380" alt="Upcoming near you: U-26-19, a special use permit at 222 Kirkwood Road NE, Monday Dec 14, 11:00 AM, Zoning Committee, with an Open action card button"> | <img src="deck/assets/app-card-say.jpg" width="520" alt="Have your say: a neutral draft comment, five questions to ask, Copy comment and Add hearing to calendar buttons"> |
| From **225 Rogers St NE** (Pullman Yards): 20 City zoning cases within ½ mile, and one on an upcoming agenda, 0.34 mi away. | The same case, opened: what's proposed, the next listed hearing, questions and a draft comment that doesn't take a side. |

## Demo

### Address-first walkthrough (post-hackathon revision, saved results)

1. **Enter an address.** `225 Rogers St NE` is Pullman Yards, a public event venue in Kirkwood. Click *Or see all zoning activity within ½ mile of this address*.
2. **Discover.** The City's locator places the address (NPU O, Council District 5). City GIS layers return 20 rezoning, special-use-permit and land-use cases within half a mile across all years, with the 11 since 2017 listed. One item on the loaded agendas is nearby: **U-26-19**, a special use permit for a personal care home at 222 Kirkwood Road NE, 0.34 mi away. Tavily Extract reads six City final-action PDFs; Tavily Search finds local coverage of nearby cases, labelled unofficial.
3. **Understand.** *Open action card* shows that zoning case U-26-19 is council legislation 26-O-1700, explains the request, and links claims to retrieved evidence.
4. **Participate.** As listed on December 12, 2026, the case was on the Zoning Committee agenda for **December 14, 2026 at 11:00 AM, Council Chamber**. That is a committee consideration, not a final decision. The card offers a calendar file, five questions and a draft comment to edit; CivicLens never submits anything.

The address result was generated on December 13, 2026 (saved in [`fixtures/area_225_rogers.json`](fixtures/area_225_rogers.json)); the U-26-19 card on December 12, 2026 ([`fixtures/hero_card.json`](fixtures/hero_card.json)). Both reflect the records available at that time.

### Original demo video (recorded at the hackathon, December 12, 2026)

https://github.com/user-attachments/assets/1811dea4-0b46-40be-a501-8d181c3386f4

The hackathon video leads with a real zoning sign (Z-26-21), then an upcoming case, then address search near the event venue. It replays saved results from real Claude, Tavily and City GIS calls.

### Slides

The two-minute pitch deck and its technical appendix live in [`deck/`](deck/). Open `deck/index.html` in a browser; press **N** for speaker notes. The script is in [`deck/SCRIPT.md`](deck/SCRIPT.md).

## Why CivicLens?

**Public isn't the same as accessible.** Atlanta publishes zoning activity, but each source answers part of the question. The GIS map shows where cases are. Agendas show what's scheduled. Final-action PDFs show how the votes went. News explains why people care. Connecting them takes knowing the process and, usually, the case number.

**You don't need to know what to search for.** Conventional search and general-purpose assistants work best when you can name the thing you're looking for. CivicLens starts from a place: it queries the City's map layers spatially, matches each case to its official records by identifier, reads the underlying documents, and lists what it couldn't verify. A [small baseline comparison](docs/evaluation/README.md) against a general assistant with web search is in `docs/evaluation/`.

**Who it could help.** Residents, local business owners, people choosing where to rent or buy, and neighborhood planning units are plausible users. CivicLens has not been tested with users, so these are hypotheses, not demonstrated demand.

## How it works

```mermaid
flowchart LR
  subgraph Address["Address workflow"]
    direction LR
    A1["Address"] --> A2["City locator<br/>(GeocodeServer)"]
    A2 --> A3["City GIS layers<br/>rezoning · SUP · land use<br/>within ½ mile"]
    A2 --> A4["Loaded agendas<br/>items with nearby addresses"]
    A3 --> A5["Tavily Extract<br/>final-action PDFs"]
    A3 --> A6["Tavily Search<br/>local coverage"]
    A4 & A5 & A6 --> A7["Claude<br/>neighborhood digest"]
    A7 --> A8["check_digest<br/>known case ids · no unlisted dates or links"]
  end
  subgraph Case["Notice / case workflow"]
    direction LR
    B1["Photo or<br/>agenda screenshot"] --> B2["Claude vision<br/>structured fields"]
    B0["Case number<br/>or address"] --> B3
    B2 --> B3["resolve.py · pipeline.py<br/>normalize ids · match · corroborate"]
    B3 --> B4["Loaded agendas<br/>(Tavily Extract, seeded pages)"]
    B3 -->|"not in loaded agendas"| B5["Tavily Search on the agenda site<br/>+ Extract meeting pages"]
    B4 & B5 --> B6["Tavily Extract<br/>legislative history (past items)"]
    B6 --> B7["Claude<br/>action card (structured output)"]
    B7 --> B8["card.finalize<br/>evidence ids · quotes · URLs · comment rules"]
  end
  A4 -->|"Open action card"| B3
  A8 --> O1["Neighborhood digest"]
  B8 --> O2["Action card · calendar file · draft comment"]
```

The two workflows share the identifier normalization, the agenda snapshot, the Tavily client and the Claude client. An upcoming item found by address search opens the same action card as typing its case number.

The technical thesis is simple: **build structured, domain-specific context first, then ask the model to interpret it.** The City's GIS answers *where*. Tavily answers *what the documents say*. Code answers *which case, which date, which vote*. Claude answers *what this means for a resident*, inside limits the code enforces.

## Engineering highlights

- **Geospatial discovery.** The City's own locator turns an address into a point; three City GIS layers are queried with a half-mile buffer; distance is measured from the point to each case's polygon; agenda items with addresses are placed the same way and joined by normalized docket. → [`app/area.py`](app/area.py) (`geocode`, `layer_cases`, `agenda_cases`)
- **Document retrieval and traversal.** Meeting pages are read with Tavily Extract (with an advanced-depth retry). When a case isn't in the loaded agendas, Tavily Search restricted to the council's agenda site looks for the agenda's own wording, then Extract follows meeting and legislation pages, including every filing of a re-filed case. → [`app/agendas.py`](app/agendas.py), [`app/discovery.py`](app/discovery.py), [`app/history.py`](app/history.py)
- **Deterministic entity resolution.** Zoning case ids (U-26-019 ≡ U-26-19) and council legislation ids (26-O-1700) are normalized separately and linked only through the agenda record. A street-only match is reported as ambiguous, never as a match. → [`app/resolve.py`](app/resolve.py)
- **Corroborating an ambiguous reading.** For a handwritten sign, Claude returns possible readings; code accepts one only if exactly one well-formed reading matches a record *and* the sign's written zoning change or address matches that same record. Otherwise it asks. → [`app/pipeline.py`](app/pipeline.py) (`corroborated_reading`), [`tests/test_corroborate.py`](tests/test_corroborate.py)
- **Structured LLM outputs.** Vision, the action card and the digest use typed schemas through the Messages API (`claude-opus-5-5`). → [`app/claude.py`](app/claude.py), [`app/models.py`](app/models.py)
- **Evidence and quotation checks.** Card claims citing unknown evidence are dropped; a quote not found in the retrieved record (ignoring case and spacing) is removed; links not among our evidence URLs are removed; the comment must be 80–120 words, include both ids and take no stance, or a fixed neutral template is used. Digest points must cite known cases and may not state unlisted dates or links. → [`app/card.py`](app/card.py) (`finalize`), [`app/area.py`](app/area.py) (`check_digest`)
- **Calendar generation.** The `.ics` file is built from parsed meeting fields only (Eastern time, written in UTC) and refused for past or unknown hearings. → [`app/ics.py`](app/ics.py)
- **Reproducible replay.** Every Tavily and GIS response, and every complete result, can be saved with its retrieval time and replayed offline; replayed results are labelled with the time they were generated, and a cache miss in replay mode is an error, never a made-up answer. → [`app/tavily_client.py`](app/tavily_client.py), [`app/pipeline.py`](app/pipeline.py)

More detail, including handling of contradictory records, is in [`docs/ENGINEERING.md`](docs/ENGINEERING.md).

## Evaluation and reliability

- **Tests:** 62 test cases (53 test functions), all passing on December 13, 2026 (`uv run pytest -q`). They cover agenda parsing and redaction, identifier and address resolution, ambiguity, corroboration of handwritten readings, discovery, legislative history, the card and digest checks, calendar files and image validation. Most run against saved official pages; none call live services.
- **Baseline comparison** ([`docs/evaluation/`](docs/evaluation/README.md), December 13, 2026): the same model (`claude-opus-5-5`) as a general assistant with web search and fetch, against CivicLens's saved outputs, one run per task, graded against official City records.
  - *From an address (225 Rogers St NE):* CivicLens returned 11 of 11 cases since 2017 within half a mile, plus the upcoming case; the assistant said it couldn't search by radius and found 2, without the hearing.
  - *From the sign photo (Z-26-21):* both identified the case and its outcome. The assistant read the handwritten number correctly. CivicLens made two wrong statements, saying the record shows no NPU/ZRB recommendation and no district when the legislation page has both.
  - *How to take part (U-26-19):* CivicLens had the right committee, date, time and place; the assistant couldn't find the case and said so. Neither noted that the December 14 listing was a first reading.
  - It's three tasks, two of them CivicLens's own demo cases, and the assistant had no GIS tool: a sanity check, not a benchmark. The write-up lists what a proper evaluation would need.
- **What the checks establish:** cited evidence exists, quotes appear in the retrieved records, links are ours, hearing details and recorded votes come from parsed records, and the comment follows its rules.
- **What they don't:** that every sentence is fully supported by its source. The checks look at references, quotations, links and dates, not meaning, and the digest's restated council results are not re-checked against the PDFs.

## Getting started

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest -q                                   # offline tests
cp .env.example .env                               # add ANTHROPIC_API_KEY and TAVILY_API_KEY for live runs
uv run uvicorn app.server:app --port 8000          # http://localhost:8000
```

**Live vs. replay.** By default, the app reads saved results when they exist and calls Claude, Tavily and the City GIS otherwise. `RESULT_CACHE=only TAVILY_CACHE=only GIS_CACHE=only` runs fully offline from saved results and fails clearly on anything not saved. Saved results live in `.cache/`, which is not committed, so a fresh clone needs API keys for anything beyond the tests.

**Without API credits:** the [`fixtures/`](fixtures/) folder holds real, dated outputs: `area_225_rogers.json` (address search), `hero_card.json` (U-26-19), `z26_21_card.json` (the handwritten sign's case), `area_90_broad.json` (contradictory records), plus `needs_input.json`, `ambiguous.json` and `not_found.json` for the edge cases.

`uv run python -m scripts.ingest` refreshes the committee agendas (it needs a Tavily key). The committed snapshot covers the City Council committee meetings of December 14–16, 2026.

## Limitations and future work

- **Coverage.** Atlanta only. The loaded agendas cover December 14–16, 2026, so nothing in the snapshot is upcoming after that; discovery finds other cases on demand. A case missing from the records is reported as not found, never as cancelled or approved.
- **Freshness.** Saved results don't expire on their own, and the app doesn't yet refresh agendas on a schedule.
- **Formats.** Parsing depends on the City's agenda pages and PDF layouts; older final-action PDFs often don't parse.
- **Verification.** Reference and quote checks, not semantic verification of every generated sentence. The "known gaps" are computed from agenda text alone, so for decided cases they can claim a recommendation is missing when the legislation page has it. Card context search can surface property-listing pages, which should be filtered.
- **Participation guidance.** CivicLens identifies the next documented committee consideration, but not which stage takes public input: it missed that the December 14 listing was a first reading and the agenda's public-comment period.
- **Evaluation.** Unit tests and one small baseline comparison; no user study and no retrieval benchmark.
- **Deployment.** A local prototype, not a public service.
- **Next:** neighborhood alerts when a nearby case is filed, scheduled or decided; other public notices such as variances and alcohol licenses; other cities through the same retrieval layer; stronger evidence checks; a proper evaluation.

CivicLens does not submit comments, give legal advice or predict outcomes. Confirm meeting details and how a committee takes public comment with the official sources.

## Project context

CivicLens was built individually in one day at the Claude × Tavily Build Day in Atlanta on December 12, 2026, for the City Hall Decoded track. **The application code is the hackathon implementation**: the last change to `app/` was made that afternoon.

The post-hackathon revision (December 13, 2026) changes the presentation, not the product: this README, the deck and its notes, [`docs/ENGINEERING.md`](docs/ENGINEERING.md), the [baseline comparison](docs/evaluation/README.md), and two new dated fixtures from the unchanged code. The address-first walkthrough uses a new address search run on December 13 with the same code.

Third-party material: the zoning-sign photo used in the slides and the original video is by DorMiya Vance for WABE and is credited where shown; press photos are not committed to this repository (see [`SAMPLE_SOURCES.md`](SAMPLE_SOURCES.md)). News items shown by the app are linked and labelled unofficial.
