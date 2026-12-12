# CivicLens pitch script (one block per slide)

Generated from the deck's speaker notes (press N in the deck): https://claude.ai/artifact/G1Ug5gN6utxNuhhFh3jkYi
Matches the app at main aa191b6 (Dec 12 2026, ~3:35 PM ET). 289 words, about 1:57 at 150 words a minute plus clicks.

**Core message:** CivicLens helps people understand what's happening in their community, what's already been decided, and where they can still have a say.

**Memorize the order, not the words:** the sign → the decided case → the upcoming case → this building → Claude + Tavily.

## 1 · The problem: a real sign (0:00)

> So, say I'm walking down the street and I see this zoning sign. What's being proposed? Has it already been decided? Can I still have a say? That information is public, but it's scattered across government websites, agendas and PDFs.

## 2 · CivicLens: three questions, three ways in (0:16)

> So we built CivicLens. You can start from a photo, a case number or an address.

## 3 · Demo: the sign vs. the record (0:22)

> This is a real sign from a WABE article published in September. The date on it is May 7th. Claude reads the sign, and Tavily finds the government records. Since the number is handwritten, we also cross-check the zoning change against the record.

## 4 · What's already been decided (0:40)

> It turns out City Council adopted this 13 to 0 on June 1st. By the time the article came out, it had been decided for three months.

## 5 · Where you can still have a say (0:51)

> Now here's a case that's coming up: a proposed personal care home on Kirkwood Road, on Monday's Zoning Committee agenda at 11 AM. I can read the original source and add the meeting to my calendar.

## 6 · Have your say (1:05)

> And I can draft a public comment that asks questions without taking a position for me.

## 7 · No sign needed: around this building (1:11)

> But you shouldn't need to stumble across a sign to know what's happening around you. If I search the building we're in right now, I see 27 zoning cases within half a mile since 2017, plus the decisions and local news coverage.

## 8 · How it works (1:28)

> So, how does it work? We combine Atlanta's GIS data with Tavily Search to find records and local reporting, and Tavily Extract to read agendas, legislative histories and final decisions. Our code pins down the facts, and Claude Opus 5.5 makes them understandable.

## 9 · Close (1:45)

> Whether you're a resident or a local business owner, we want to help you understand what's changing in your community, and have your say. Thank you!

## Before you record

1. **Slide 1:** About 290 words, about 1:57 at 150 words a minute plus clicks. Aim for 1:50–2:00. If you run over, shorten slide 7's last sentence first.
2. **Slide 3:** Start the server fully offline: RESULT_CACHE=only TAVILY_CACHE=only GIS_CACHE=only uv run uvicorn app.server:app --port 8000. Test all three buttons first: a cache miss fails instead of making something up.
3. **Slide 5:** Prewarm first (uv run python -m scripts.prewarm). Earlier the U-26-19 card took 28 seconds when it wasn't cached.

## Backup slide 10 · What didn't work

> What didn't work? We tried Tavily Map to discover the council's meeting pages automatically, but it returned no URLs. So we read the known meeting pages with Tavily Extract, and use Tavily Search to find cases beyond them.

## Judges' questions

- Why not just ChatGPT or Claude? A general assistant can explain a zoning document. CivicLens connects the physical notice to its legislative record, pulls its history, checks for an upcoming hearing, and gives you a way to take part. The City's map data also surfaces cases you didn't know existed.
- Why Tavily? The records change and are scattered. Search finds them; Extract lets us work from the government documents themselves instead of the model's memory or search snippets.
- Hallucinations? Claude doesn't decide case identity, hearing dates or vote outcomes; those come from the official records. Claims must cite known sources and their quotes must appear in the records. If we can't identify a case, we ask instead of guessing.
- Unreadable sign? We try to confirm a reading with a second printed field (the zoning change or the address). No unique match: we ask the user to type the number.
- Small business owner? Search your shop's address: what's been proposed or approved nearby, land-use changes, what's still pending. Say 'understand nearby development', not 'stay compliant'.
- Is it live? We're replaying real, timestamped retrieval results to avoid network delays on stage. The app does live retrievals too, and it labels saved results versus new ones.
- What's next? Variance hearings, alcohol-license notices and other Atlanta notices; then a general government-record layer for other cities; then neighborhood alerts when a case is filed, scheduled or decided nearby (a natural fit for Tavily's monitoring).
- Coverage: say 'we retrieve the official agendas and discover more cases on demand', not 'we monitor all Atlanta hearings in real time'. Say 'Search and Extract power the workflow; we also tried Map', not 'we use three Tavily capabilities'.

## Say instead

- Say 'the next documented committee consideration', not 'when public comment closes'; the app doesn't know comment deadlines.
- Say 'we check citations and quotations against the retrieved records', not 'every claim is verified'. Say 'we constrain critical facts to official records and show what we couldn't verify', not 'we never hallucinate'.

Fact sources: `civiclens/SAMPLE_SOURCES.md` (WABE photo, published Sep 17 2026), `civiclens/fixtures/z26_21_card.json` (26-O-1218: favorable 5–0 May 27, adopted 13–0 Jun 1), `civiclens/fixtures/hero_card.json` (U-26-19), the venue address search (90 Broad St SW: 27 cases within ½ mile), and the app trace ("Tavily Map found 0 calendar URLs").
