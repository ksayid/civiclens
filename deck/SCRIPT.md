# CivicLens pitch script (one block per slide)

Generated from the deck's speaker notes (press N in the deck): https://claude.ai/artifact/G1Ug5gN6utxNuhhFh3jkYi
Matches the app at main aa191b6 (Dec 12 2026, ~3:50 PM ET). 311 words, about 2:00 at 150 words a minute plus clicks.

**Core message:** CivicLens helps people understand what's changing in their community, what their local government has decided, and where they can still have a say.

**Three demos, three questions:** the Buckhead sign (what happened?) → U-26-19 on Kirkwood Road (how can I get involved?) → this building (what's happening around me?).

## 1 · The problem: a real sign (0:00)

> So, you've probably walked past one of these zoning signs before. But what's actually being proposed? What has the City decided? And how can you have a say? A lot of this is public, but it's scattered across government websites, meeting agendas and PDFs.

## 2 · CivicLens: three questions, three ways in (0:16)

> So we built CivicLens to make that information easier to use. You can start from a photo, a case number or an address.

## 3 · Demo: the sign vs. the record (0:22)

> This is a real zoning sign WABE photographed in Buckhead. We're replaying saved, real results, so the demo doesn't depend on the Wi-Fi. Claude reads the sign and Tavily finds the government records. The case number is handwritten, so we cross-check the zoning change on the sign to confirm the case.

## 4 · What's already been decided (0:40)

> It was a proposal to make New Hope AME Church a landmark, and City Council adopted it 13 to 0 on June 1st, months before the article came out.

## 5 · Where you can still have a say (0:51)

> Now here's a proposal for a personal care home on Kirkwood Road, on Monday's Zoning Committee agenda. CivicLens explains the proposal, gives me the original sources, and lets me add the meeting to my calendar.

## 6 · Have your say (1:05)

> And it helps me draft a public comment that asks questions without taking a side for me.

## 7 · No sign needed: around this building (1:11)

> But what if I just want to know what's happening around my home or my business? Let's look at the building we're in right now. We found 27 zoning cases within half a mile. Tavily Extract pulls the City's actual decisions, and Tavily Search finds local reporting, like plans for another hotel in Centennial Yards, a few blocks from here.

## 8 · How it works (1:28)

> Under the hood: Claude reads, Tavily finds, and our code checks the facts.

## 9 · Close (1:45)

> So we built a way for residents and local business owners to understand what's changing in their communities, what their local government is doing, and where they can take part. Zoning is where we started. That's CivicLens. Thank you!

## Before you present

1. **Slide 1:** About 300 words, about 2:00 at 150 words a minute plus clicks. If you run over, shorten slide 7, then drop slide 8's line (show the diagram silently).
2. **Slide 3:** Start the server fully offline: RESULT_CACHE=only TAVILY_CACHE=only GIS_CACHE=only uv run uvicorn app.server:app --port 8000. Test all three buttons first.

## Optional lines

- **Slide 8:** Optional 15 seconds on accuracy: 'We don't let Claude invent hearing dates or decide whether something was approved. Those come from the records we retrieve, and we check Claude's citations and quotations against them.'
- **Slide 9:** Optional thanks (adds ~8 s): 'Thanks to Tyler for hosting, to Justin and the Silicon South team for the space, and to Claude and Tavily for the credits.'

## Backup slide 10 · What we learned

> One thing we learned is that government sources don't always agree. Tavily Extract pulled a final-action PDF showing a 2023 rezoning near here was adopted 13 to 0, but the City's map still labels it Reserved. We show that as a question instead of picking one.

## Judges' questions

- If today's criteria ask what didn't work or what you learned (Tyler's August rubric did), say this in the pitch (~15 s). Z-23-025 / ordinance 23-O-1081: final action 'ADOPTED [13 TO 0]' on 2023-06-20; City GIS status 'Reserved'.
- Map: we tried Tavily Map to discover the council's meeting pages; it returned no URLs, so Extract reads the known pages and Search finds cases beyond them.
- Why not just ChatGPT or Claude? A general assistant can explain a zoning document. CivicLens connects the physical notice to its legislative record, pulls its history, checks for an upcoming hearing, and gives you a way to take part. The City's map data also surfaces cases you didn't know existed.
- Why Tavily? The records change and are scattered. Search finds them; Extract lets us work from the government documents themselves instead of the model's memory or search snippets.
- Hallucinations? Claude doesn't decide case identity, hearing dates or vote outcomes; those come from the official records. Claims must cite known sources and their quotes must appear in the records. If we can't identify a case, we ask instead of guessing.
- Unreadable sign? We try to confirm a reading with a second printed field (the zoning change or the address). No unique match: we ask the user to type the number.
- Small business owner? Search your shop's address: what's been proposed or approved nearby, land-use changes, what's still pending. Say 'understand nearby development', not 'stay compliant'.
- Is it live? We're replaying real, timestamped retrieval results to avoid network delays on stage. The app does live retrievals too, and it labels saved results versus new ones.
- What's next? Variance hearings, alcohol-license notices and other Atlanta notices; then a general government-record layer for other cities; then neighborhood alerts when a case is filed, scheduled or decided nearby (a natural fit for Tavily's monitoring).
- Coverage: say 'we retrieve the official agendas and discover more cases on demand', not 'we monitor all Atlanta hearings in real time'. Say 'Search and Extract power the workflow; we also tried Map', not 'we use three Tavily capabilities'.

## Say instead

- Say 'on Kirkwood Road', not 'in Kirkwood': the record gives the street and NPU O, not the neighborhood name.
- Say 'the next documented committee consideration', not 'when public comment closes'; the app doesn't know comment deadlines.
- Say 'we check citations and quotations against the retrieved records', not 'every claim is verified'.

Fact sources: `civiclens/SAMPLE_SOURCES.md` (WABE photo), `civiclens/fixtures/z26_21_card.json` (26-O-1218: favorable 5–0 May 27, adopted 13–0 Jun 1 2026), `civiclens/fixtures/hero_card.json` (U-26-19), the venue address search (90 Broad St SW: 27 cases within ½ mile, 11 since 2017; U-24-042 at 0.27 mi; Z-23-025 final action ADOPTED [13 TO 0] 2023-06-20 vs GIS "Reserved").
