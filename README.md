# CivicLens

**Understand what's changing in your community. Have your say.**

CivicLens helps Atlanta residents and local businesses discover nearby zoning activity, understand government decisions, and prepare to participate in local government.

Enter an address to explore proposed developments, past decisions, and cases on upcoming agendas. You don't need to know what to search for or come across a zoning sign first. A photo of a notice, agenda screenshot, or case number works too.

CivicLens combines geospatial queries over the City's records, Tavily Search and Extract, and Claude's multimodal reasoning to make fragmented public information accessible.

*Individual submission for Claude × Tavily Build Day ATL 2026 · City Hall Decoded*

## Demo

### From an address to a local decision

<img src="deck/assets/app-area-head.jpg" alt="CivicLens area search around Pullman Yards, showing zoning activity within half a mile" width="100%">

Starting from Pullman Yards (225 Rogers St NE), CivicLens found **20 GIS cases within half a mile**, including 11 dated 2017 onward. It also discovered a proposed personal care home (U-26-19) 0.34 miles away, listed on the December 14, 2026 Zoning Committee agenda.

| Discover a nearby proposal | Understand it and prepare to participate |
| :--- | :--- |
| <img src="deck/assets/app-area-upcoming.jpg" width="340" alt="Nearby special use permit with committee meeting details and official record link"> | <img src="deck/assets/app-card-say.jpg" width="580" alt="Editable public comment, suggested questions and calendar download"> |

Open the case to see what's proposed, the underlying legislation, the listed meeting, and questions to bring to the City. CivicLens provides an editable comment and calendar file, leaving the position and decision to participate to the user.

*Saved results from December 12–13, 2026. The December 14 listing was a first reading, not a verified opportunity to comment on the case.*

### Original hackathon demo (1:51)

https://github.com/user-attachments/assets/1811dea4-0b46-40be-a501-8d181c3386f4

A real zoning notice traced to its final decision, an open case, and neighborhood discovery. Recorded December 12, 2026, replaying actual Claude, Tavily and City GIS results.

[View the slides online](https://claude.ai/artifact/G1Ug5gN6utxNuhhFh3jkYi) · [Presentation source and technical appendix](deck/) · [Speaker notes](deck/SCRIPT.md) · [Example outputs](fixtures/)

## How it works

The information is already public, but it lives in different places: the City's GIS layers tell you where a case is, agendas tell you what's scheduled, final-action PDFs tell you what was decided, and local reporting provides context.

CivicLens builds structured context from these records before asking Claude to explain it.

```mermaid
flowchart TD
    A["Street address"] --> G["City GIS<br/>Geocode and spatial query"]
    G --> R["Nearby cases and agenda items"]
    R --> E["Tavily Extract: final-action PDFs<br/>Tavily Search: local reporting"]
    E --> D["Claude: neighborhood digest"]
    P["Notice photo or screenshot"] --> V["Claude Vision"]
    V --> I["Case identifiers"]
    C["Case number"] --> I
    R -->|"Open action card"| I
    I --> H["Resolve identity using official agendas<br/>Tavily Search + Extract on demand"]
    H --> J["Legislative history and parsed records"]
    J --> S["Claude: explanation and draft comment"]
    D --> Q["Digest checks"]
    S --> F["Evidence and output checks"]
    Q --> O["Neighborhood view"]
    F --> B["Action card and calendar file"]
```

- **Spatial discovery:** query three municipal GIS layers, measure distance to case boundaries, and join nearby agenda items by normalized docket. [Area search](app/area.py)
- **Document retrieval:** discover relevant official pages with Tavily Search; extract agendas, legislative histories and final-action PDFs; filter local reporting by case identifiers or addresses. [Discovery](app/discovery.py) · [Agenda parser](app/agendas.py) · [History](app/history.py)
- **Deterministic entity resolution:** link zoning and council legislation identifiers through official records. Corroborate ambiguous handwritten readings with a second field rather than guessing. [Resolver](app/resolve.py) · [Pipeline](app/pipeline.py)
- **Grounded synthesis:** Claude Opus 5.5 produces typed outputs. Code fixes critical fields from parsed records, checks evidence references and quotations, and generates calendar files from meeting metadata. [Model integration](app/claude.py) · [Validation](app/card.py) · [Calendar](app/ics.py)

**Stack:** Python · FastAPI · Pydantic · Claude · Tavily · ArcGIS REST

[Engineering notes](docs/ENGINEERING.md) cover the data model, validation boundaries, conflicting records, and timestamped replay.

## Evaluation

A small December 13, 2026 comparison with the same Claude model using web search and fetch, scored against official City records:

| Task | CivicLens | Claude + web search/fetch |
| --- | --- | --- |
| Nearby GIS cases dated 2017 onward | **11 / 11**; found nearby agenda item | 2 / 11; missed agenda item |
| Landmark designation (Z-26-21) | Correct case and outcome; two incorrect missing-information claims | Correct case, outcome and recommendations |
| Meeting lookup (U-26-19) | Correct committee, date, time and place | Case not found |

Three tasks, one run per system per task. The baseline had no GIS tool, CivicLens used saved agenda records, and the tasks favored the project's demo cases. Claude graded the outputs against official records. The landmark comparison used CivicLens's saved case output, not its image-reading path. Neither system identified the first-reading context for U-26-19.

These results illustrate the value of domain-specific retrieval, not a general model-quality or accuracy claim.

[Methods, prompts, raw outputs and ground truth](docs/evaluation/README.md)

**Tests:** 62 test cases passed on December 13, 2026, covering parsing, resolution, evidence checks, spatial queries and calendar generation.

## Getting started

Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env
# Set ANTHROPIC_API_KEY and TAVILY_API_KEY in .env
uv run uvicorn app.server:app --port 8000
```

Open [localhost:8000](http://localhost:8000). Try `225 Rogers St NE` for area search, `U-26-19` for the case card, or `Z-26-21` for a decided case.

Run the offline test suite with `uv run pytest -q`. Use `TAVILY_CACHE=off uv run python -m scripts.ingest` to retrieve the selected committee agenda pages again.

A fresh checkout includes dated [example fixtures](fixtures/) for inspection, but not the private local result cache. With a populated cache, replay using `RESULT_CACHE=only TAVILY_CACHE=only GIS_CACHE=only`. Replay does not require live API calls.

## Scope and limitations

CivicLens is an Atlanta-focused prototype, not a public service. Its initial agenda snapshot covers December 14–16, 2026; saved results do not expire automatically. Municipal record formats, coverage, and participation guidance remain incomplete. Evidence and quotation checks do not establish semantic correctness of every generated statement.

Confirm meeting details and public-comment rules with official sources. CivicLens never submits comments or takes a position for the user.

Future work: neighborhood alerts, additional notice types and cities, stronger evidence checks, refresh policies, and evaluation with held-out cases and real users.

---

Built individually on December 12, 2026. The address-first presentation and baseline evaluation were added after Build Day; the application is the original hackathon implementation. Third-party notice photography in the original demo is credited to DorMiya Vance / WABE. [Source provenance](SAMPLE_SOURCES.md)
