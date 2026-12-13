# CivicLens

**Understand what's changing in your community. Have your say.**

CivicLens helps Atlanta residents and local business owners understand what's happening around them, what decisions their local government is making, and how they can participate in that process.

Much of this information is publicly available, but it's scattered across government websites, meeting agendas, legislative records, PDFs, and local news. CivicLens brings these sources together using Claude and Tavily.

## Demo

https://github.com/user-attachments/assets/1811dea4-0b46-40be-a501-8d181c3386f4

- **Scan a real zoning sign:** Understand what was proposed and how the City ultimately decided the case.
- **Explore an upcoming case:** Find the next scheduled hearing, add it to your calendar, and draft an informed public comment.
- **Discover what's happening nearby:** Enter an address to explore nearby zoning activity, government decisions, and relevant local news.

Recorded December 12, 2026, using saved results from real Tavily, City GIS, and Claude API calls.

## Slides

<a href="https://claude.ai/artifact/G1Ug5gN6utxNuhhFh3jkYi"><img src="https://github.com/user-attachments/assets/f180be94-4c65-4489-acaf-ed8afd63a65d" alt="CivicLens pitch deck. Click to open the live slides."></a>

[Open the live slides](https://claude.ai/artifact/G1Ug5gN6utxNuhhFh3jkYi) to click through them with speaker notes (press N).

<details>
<summary>All 10 slides</summary>

<img src="https://github.com/user-attachments/assets/59af4214-5a0b-4c51-9ee0-845c2afe46f2" alt="Slide 1. The problem: a real Atlanta zoning sign (photo: DorMiya Vance / WABE)">

<img src="https://github.com/user-attachments/assets/f180be94-4c65-4489-acaf-ed8afd63a65d" alt="Slide 2. CivicLens: three civic questions">

<img src="https://github.com/user-attachments/assets/9a50c007-d6d7-4a4a-b59b-dc3da8b78ad5" alt="Slide 3. The sign vs. the record">

<img src="https://github.com/user-attachments/assets/2f584436-304a-4c1f-b0cb-5b8db2b8fb92" alt="Slide 4. A landmark, adopted 13–0">

<img src="https://github.com/user-attachments/assets/d74d4e90-4a01-428b-aa5d-637e3619e960" alt="Slide 5. Still open: a case on Monday's Zoning Committee agenda">

<img src="https://github.com/user-attachments/assets/c48aad6a-96e2-46ec-984b-1c39f2d94c26" alt="Slide 6. Have your say: a draft comment that doesn't pick a side">

<img src="https://github.com/user-attachments/assets/f7f88db7-a5a9-45ac-ace5-714512032773" alt="Slide 7. No sign needed: 27 zoning cases within ½ mile">

<img src="https://github.com/user-attachments/assets/26d7189f-2a4f-4d0d-a63f-5e4a3612cd6e" alt="Slide 8. How it works: Claude reads, Tavily finds, code checks">

<img src="https://github.com/user-attachments/assets/c808a38e-5b27-4a20-849e-4fae94f37603" alt="Slide 9. Close">

<img src="https://github.com/user-attachments/assets/6cc8b553-b6f5-42f4-a8b9-b42bb0437062" alt="Slide 10. Backup: what we learned">

</details>

## Features

### Understand a zoning notice

Upload a photo of a zoning sign or an agenda screenshot, or enter a case number. CivicLens identifies the corresponding legislation, explains the proposal in plain language, and reconstructs its legislative history from official records.

### Discover what's happening around you

Enter the address of your home, business, or an area you're interested in. CivicLens queries the City of Atlanta's GIS datasets to discover nearby rezonings, special use permits, and land-use amendments, then retrieves government decisions and relevant local reporting.

You don't need to know which cases exist or what to search for.

### Participate in local government

For cases with an upcoming hearing, CivicLens provides the meeting details, a downloadable calendar event, suggested questions, and an editable public comment grounded in the retrieved records.

The default comment asks questions without taking a position on the user's behalf.

## How it works

1. **Claude Vision** extracts case identifiers, addresses, zoning codes, and hearing dates from public notices.
2. **City of Atlanta GIS** locates addresses and discovers nearby zoning activity through spatial queries.
3. **Tavily Search** discovers relevant government records and local reporting using case identifiers, legislation numbers, and addresses.
4. **Tavily Extract** retrieves official meeting agendas, legislative histories, voting records, and final-action PDFs.
5. **Deterministic resolution** links zoning cases to their corresponding legislation and meeting records, corroborating ambiguous identifiers where possible.
6. **Claude Opus 5.5** synthesizes the retrieved information into plain-language explanations, neighborhood summaries, suggested questions, and draft public comments.
7. **Server-side validation** checks citations and quotations against retrieved records. Critical facts such as case identity, hearing details, and recorded decisions come directly from the parsed government records.

Official records and independent reporting are distinguished throughout the application. Missing or uncertain information is surfaced rather than guessed.

## Tech stack

- **Claude:** Multimodal understanding, reasoning, and structured outputs
- **Tavily:** Web search, document extraction, and source discovery
- **Atlanta GIS:** Geocoding and spatial queries
- **Python, FastAPI, Pydantic:** Backend, deterministic resolution, and validation
- **HTML, CSS, JavaScript:** Web interface

## Getting started

Configure your Anthropic and Tavily API keys in `.env`.

```bash
cp .env.example .env
uv sync

# Retrieve the official committee agendas
uv run python -m scripts.ingest

# Start the application
uv run uvicorn app.server:app --port 8000
```

Open http://localhost:8000.

Try one of the following:

| Input | Example |
|---|---|
| Decided zoning case | Z-26-21 |
| Upcoming zoning case | U-26-19 |
| Property address | 222 Kirkwood Rd NE |
| Neighborhood discovery | 90 Broad St SW |
| Public notice | Upload a photo of an Atlanta zoning sign |

## Limitations

- Currently focused on zoning and land-use activity within the City of Atlanta.
- Initial agenda coverage includes committee meetings scheduled for December 14–16, 2026, with additional case discovery through Tavily Search.
- Government records may be incomplete, outdated, or inconsistent. A missing record does not establish that a case was cancelled, denied, or approved.
- Cached results reflect the information available at the time of retrieval.
- CivicLens does not submit public comments on behalf of users or provide legal advice. Confirm meeting details and participation requirements with official sources.

## Future work

- Neighborhood alerts for newly filed cases, upcoming hearings, and government decisions.
- Expanded coverage of variance hearings, alcohol licenses, and other public notices.
- Support for additional cities and municipal government systems.

---

Built at the **Claude Community × Tavily Build Day** in Atlanta on December 12, 2026, for the **City Hall Decoded** track.
