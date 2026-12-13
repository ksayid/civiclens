# CivicLens pitch script

Generated from the speaker notes in [`index.html`](index.html) (press **N** in the deck). Keep the two in sync by editing the notes, then regenerating this file.

**Main track:** 7 slides, 258 spoken words, about 1:50 at a relaxed, conversational pace. **Appendix:** 7 slides for questions and technical readers.

**Core message:** CivicLens helps people understand what's changing in their community, what the City has already decided, and where they can still have a say.

**One story, one address:** Pullman Yards (225 Rogers St NE) → a nearby proposal (U-26-19) → what it means → how to take part.

## Main track

### 1 · What's changing around you? (0:00)

> Say I want to understand what's happening in my neighborhood. What's being proposed near me? What has the City already decided? And if I care, how do I have a say? The records exist, but they're spread across agendas, a zoning map, decision PDFs and the local news.

- The four tiles are real records near Pullman Yards: U-26-19's agenda text (Zoning Committee agenda, meeting 4280); the City GIS row for Z-25-067 (R-4A → PD-H, 0.67 acres, Complete); its final-action PDF 26-O-1173 (Staff and ZRB: approval conditional; NPU: denial; Council 5/18/2026: ADOPTED AS AMENDED BY CONSENT VOTE [12 TO 0]); and a Busybody ATL headline about the same case. Retrieved Dec 12–13, 2026.
- **To do:** Timing: about 260 words, roughly 1:50 at a relaxed pace. If you run long, shorten slide 6 first.

### 2 · CivicLens: start with an address (0:20)

> So I built CivicLens. You start with an address. No case number, no zoning vocabulary, and you don't need to walk past a sign first.

- A photo, an agenda screenshot or a case number still work; they're the other way in (slide 6, bottom row).

### 3 · Discover: one address, a hearing nearby (0:31)

> Let's try Pullman Yards, on Rogers Street. CivicLens finds twenty City zoning cases within half a mile. And one is coming up: a special use permit for a personal care home, about a third of a mile away, on the Zoning Committee agenda for December 14th.

- In the app: type 225 Rogers St NE, then click 'Or see all zoning activity within ½ mile of this address'. Saved result from Dec 13, 2026, 2:21 AM ET (original run 14.3 s).
- Counts cover all years: 20 cases within 0.5 mi (19 rezonings, 1 land use amendment); 11 since 2017 are listed, 9 older are counted. One item on the loaded Dec 14–16 agendas: U-26-19 at 222 Kirkwood Road NE, 0.34 mi away. Say 'twenty within half a mile', not 'since 2017'.
- Pullman Yards is a public event venue at 225 Rogers St NE. The case is on a different property, so this is genuine discovery, not a search of the applicant's own address.

### 4 · Understand and participate (0:51)

> I open it. A special use permit is how the City approves a use the zoning allows only with its approval. Each claim quotes the agenda. I can add the hearing to my calendar and start from a draft comment that asks questions, without taking a side.

- In the app: click 'Open action card →' on the U-26-19 card. Saved card from Dec 12, 2026.
- As of the Dec 12 snapshot, U-26-19 / 26-O-1700 was listed for the Zoning Committee on Dec 14, 2026 at 11:00 AM, Council Chamber. That's a scheduled committee consideration, not a final decision. After Dec 16, 2026 the snapshot has no upcoming items and the calendar button returns an error by design.
- Don't invent participation procedures or deadlines; the draft tells people to confirm how the committee takes public comment.
- From the evaluation: the Dec 14 listing is a first reading on the consent agenda, and the agenda prints a 3-minute public comment period. The City's ATL311 guidance describes the Zoning Review Board hearing as 'the last opportunity for public input'. CivicLens doesn't surface either yet, so don't promise that Dec 14 is the moment to speak; say 'the next documented committee consideration'.

### 5 · Why not just search? (1:11)

> Why not just search? Search works when you know what to look for. Here you start from a place. CivicLens finds what's nearby on the City's map, connects each case to its records, and says what it couldn't verify.

- Evidence (docs/evaluation, Dec 13, 2026): same model, one run per task, graded against official records. From 225 Rogers St NE, CivicLens returned 11 of 11 cases since 2017 plus U-26-19; Claude with web search found 2 of 11 and no hearing. On the Z-26-21 sign both got the case and outcome right; CivicLens made two wrong statements about missing recommendations. Two of three tasks are CivicLens's own demo cases. Call it a sanity check, not a benchmark.

### 6 · How it works (1:28)

> Under the hood, the City's GIS finds what's nearby, Tavily finds and reads the agendas, histories and decision PDFs, and my code pins down IDs, dates and votes. Claude explains it last.

- Accurate details if asked: the City's locator and three GIS layers (rezoning, special use permit, land use amendment); Tavily Extract for agendas, legislation history and final-action PDFs; Tavily Search on the council's agenda site and for local news; Claude (claude-opus-5-5) for reading images, the card and the digest. Server checks: known evidence IDs, card quotes matched against the record, our URLs only, comment rules.

### 7 · Close (1:42)

> Zoning is where I started. The goal is simple: understand what's changing in your community, and have your say. Thank you!

- QR codes: the GitHub repository and the README's demo video. Other notice types and cities are possible extensions, not built.

## Appendix (for questions)

### A1 · geospatial discovery

> From an address: the City's locator gives a point, three City GIS layers are queried within half a mile, distance is measured to each case's boundary, and agenda items are placed the same way. Tavily Extract reads final-action PDFs and Tavily Search finds local coverage.

- Code: app/area.py (geocode, layer_cases, agenda_cases, final actions, local coverage, digest checks). Distances use a local flat-earth approximation; fine at half a mile.

### A2 · retrieval across documents

> Case numbers are normalized, the zoning case and the council legislation are linked only through the agenda, and when a case isn't in the loaded agendas, Tavily Search on the council's site finds it and Extract reads its history.

- Code: app/resolve.py (IDs, addresses, ambiguity), app/discovery.py (Search + Extract, meeting index for every filing), app/history.py (recorded actions).

### A3 · a handwritten sign

> Claude gives possible readings of the handwritten number. Code accepts one only if exactly one reading matches a record and the sign's written zoning change matches that same record. This one is New Hope AME Church's landmark designation, adopted 13 to 0 on June 1st, 2026.

- Photo: DorMiya Vance / WABE, Atlanta's NPR station. The article was published Sep 17, 2026; the date the photo was taken isn't stated, so don't claim the sign was still up in September.
- Code: app/pipeline.py corroborated_reading; tests/test_corroborate.py.

### A4 · what Claude decides, and what it doesn't

> Identity, dates, votes and status come from records in code. Claude writes the explanation, and its references, quotes, links and dates are checked. The checks don't prove every sentence is fully supported.

- Code: app/card.py finalize (evidence IDs, quote matching, URL filter, question count, comment rules, known gaps), app/area.py check_digest, app/ics.py.

### A5 · when records disagree

> For Z-23-025, the final-action PDF says adopted 13 to 0 in June 2023, while the City's map labels it Reserved. CivicLens shows both with their sources instead of picking one.

- Saved result for 90 Broad St SW from Dec 12, 2026. The row shows both values from their sources; in that run the digest also stated both.

### A6 · a small baseline comparison

> Same model on both sides, three tasks, one run each, graded against official records. From an address, CivicLens found all eleven nearby cases and the hearing; the assistant found two. On the sign photo both got the case right, and CivicLens made two wrong statements. Small and biased toward my demo cases, so it's a sanity check.

- Details, prompts, raw answers and ground truth: docs/evaluation/README.md. Better evaluation: 30+ held-out tasks, repeated runs, a baseline given the GIS tool, blind independent graders.

### A7 · what didn't work, limits, next

> Tavily Map returned nothing for the council calendar, so known meeting pages are seeded and Search finds cases beyond them. Coverage is limited, saved results don't expire, and there's no user study yet.

- Next steps are proposals, not features: alerts, more notice types, other cities, stronger checks, a proper evaluation.

## Before presenting

1. Start the app from a checkout that has the saved results: `RESULT_CACHE=only TAVILY_CACHE=only GIS_CACHE=only uv run uvicorn app.server:app --port 8000`.
2. Click through the exact path once: type `225 Rogers St NE` → *Or see all zoning activity within ½ mile* → *Open action card* on U-26-19. A cache miss fails instead of making something up.
3. Say "as of December 12, 2026" for the hearing; after December 16, 2026 the snapshot has no upcoming items.
4. Rehearse twice with the clicks; aim for 1:50–2:00.
