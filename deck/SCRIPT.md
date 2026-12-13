# CivicLens speaker notes

Seven presentation slides, 246 spoken words (about 102 seconds at 145 words/minute, before pauses). Seven technical appendix slides follow.

The main story follows one real address, from discovering a nearby proposal to understanding its official record and preparing to participate. The examples are saved December 12–13, 2026 results, not current case status.

## Main presentation

### 1. The problem (0:00)

Say I want to understand what's happening in my neighborhood. What's being proposed? What has the City already decided? And how can I take part? That information is public, but it's scattered across agendas, zoning maps, PDFs and local news.

- Examples are drawn from the December 12–13, 2026 records near Pullman Yards. The agenda example is U-26-19; the GIS and final-action examples are Z-25-067 / 26-O-1173. The source labels are summaries, not reproduced documents.

### 2. CivicLens (0:18)

So I built CivicLens. Just enter an address. You don't need to know what to search for, understand zoning codes or come across a sign first.

- A photo of a notice, agenda screenshot or case identifier is an alternative input.

### 3. Discover (0:30)

Take Pullman Yards, for example. CivicLens finds twenty zoning and land-use cases within half a mile. It also finds a proposed personal care home about a third of a mile away, listed on the December 14 Zoning Committee agenda.

- Saved address result: December 13, 2026 (fixtures/area_225_rogers.json). Counts include 19 rezonings and one land-use amendment across all years; the nearby agenda item is separate. Eleven GIS cases since 2017 were listed.

### 4. Understand and participate (0:47)

I can open the case, read what the permit is for, check the official sources and see when the committee is scheduled to consider it. CivicLens also gives me questions and a draft comment, without taking a position for me.

- Saved case card: December 12, 2026 (fixtures/hero_card.json). The evaluation found the agenda listing was a first reading, not a Zoning Review Board hearing. The app does not establish whether public input is still open. Check official participation guidance. The screenshot is the original app, including its hearing label.

### 5. Differentiation (1:04)

The difference is that you start from a place, not a known case. In a small comparison, CivicLens found all eleven recent GIS cases near this address. Claude with web search found two and missed the agenda item.

- December 13, 2026 evaluation, one run per system per task. Same model ID, Claude Opus 5.5. Baseline had web search and fetch, not a GIS tool; tasks favored the demo. CivicLens used a saved agenda snapshot. Both systems got the landmark case and votes right; CivicLens had two incorrect missing-information statements. See appendix and docs/evaluation/README.md.

### 6. Architecture (1:21)

Under the hood, the City's GIS finds what's nearby. Tavily finds and reads the agendas, legislative histories and decision PDFs. My code resolves the cases and checks the evidence. Claude makes the records understandable.

- The diagram is a simplified representation of two workflows, not a fixed call sequence. See app/area.py, app/discovery.py, app/pipeline.py and app/card.py. Tavily Map returned no calendar URLs; known meeting pages are seeded. Citation and quote checks are not semantic verification.

### 7. Close (1:36)

Zoning is where I started. The goal is to help people understand what's happening in their communities and participate in the decisions that affect them. That's CivicLens. Thank you.

- The QR code points to the repository, which contains the original demo and updated documentation. Expansion beyond zoning is future work.

## Technical appendix

### A1. Spatial discovery

The City's address locator supplies a point. GIS layers and geocoded agenda items identify nearby cases. Tavily retrieves decision documents and related local reporting.

- Implementation: app/area.py. Polygon distances use a local approximation. Final-action extraction is capped; not all cases have a PDF. News matches may use case identifiers or addresses, including weaker street matches.

### A2. Document retrieval

The resolver normalizes IDs, links zoning and council identifiers through the agenda, and uses Tavily to discover and retrieve additional meeting and history pages.

- Implementation: app/resolve.py, app/discovery.py and app/history.py. Discovery uses a meeting index and bounded traversal; coverage is not exhaustive.

### A3. Multimodal corroboration

The number on this notice was handwritten. The zoning change provided corroborating evidence. The official record shows that City Council adopted the church landmark designation thirteen to zero.

- Photo credit: DorMiya Vance / WABE, Atlanta's NPR station. Publication date is not necessarily the photo date. No public copy of the uncommitted press photo is needed. The baseline photo task also identified the case correctly. See app/pipeline.py and tests/test_corroborate.py.

### A4. Grounding

Code controls case identity and selected critical facts. Claude writes the explanations. The server checks references, quotations and other constraints, but those checks do not prove every sentence is supported.

- Card checks drop claims with unknown evidence IDs, remove unmatched quotations, strip unrecognized URLs and enforce comment constraints. Area digest checks are different and do not independently validate restated votes. See app/card.py and app/area.py.

### A5. Conflicting sources

For Z-23-025, the GIS label is Reserved while the final-action PDF records adoption. The application shows the two recorded values together.

- Saved 90 Broad St SW result, December 12, 2026. The reason for the discrepancy is unknown. This is evidence of surfacing different source values, not a general-purpose contradiction detector.

### A6. Evaluation

The comparison was small. CivicLens did better on spatial discovery and meeting lookup; both systems got the landmark case right, and CivicLens made two incorrect statements. The results illustrate tool access rather than a general model-quality advantage.

- December 13, 2026. One run per task, same model ID, Claude Opus 5.5. Baseline had up to ten searches and ten fetches. CivicLens T2 was scored from case-record output, not its photo path. Time measurements were not comparable and are omitted. The evaluation documents selection bias, model grading, cache differences, and unverified sources.

### A7. Limitations

The initial coverage is limited and the prototype needs better freshness, participation guidance, evidence checks and evaluation. Tavily Map did not discover the calendar, so known meeting pages and on-demand search are used.

- Future work is proposed, not implemented. The saved agenda snapshot covers December 14–16, 2026. The absence of a listed case does not establish cancellation, approval or denial.

## Demo

Open the deck in a browser. Use the saved screenshots for the presentation; the original recording remains linked in the repository README. For a local replay, use `RESULT_CACHE=only TAVILY_CACHE=only GIS_CACHE=only uv run uvicorn app.server:app --port 8000` in a checkout with the saved results. The demo dates are historical; confirm current meeting and participation details from official sources.
