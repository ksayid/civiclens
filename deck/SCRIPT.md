# CivicLens pitch script (one block per slide)

Generated from the deck's speaker notes (press N in the deck): https://claude.ai/artifact/G1Ug5gN6utxNuhhFh3jkYi
Matches the app at main fbade8b (Dec 12 2026, ~3:15 PM ET). 311 words without the optional slide 7 line (about 2:05), 354 with it.

## 1 · Title (0:00)

> This is CivicLens. You take a photo of a zoning sign in Atlanta, or type a case number or an address, and it tells you what's being proposed, where the case stands now, and drafts your public comment.

## 2 · The problem: a real sign (0:10)

> So, say I'm walking down my street and I see a zoning sign. What is it? Where does it stand? Can I still say something? This one is real, in Buckhead. WABE published this photo in September. The sign has one date, May 7th.

## 3 · Live: the sign vs. the record (0:25)

> So I upload it. The number is handwritten, so CivicLens doesn't just trust the read. It checks the zoning change written on the sign against the council's record too. Both match: Z-26-21.

## 4 · Adopted June 1 (0:35)

> And here's the record. The Zoning Committee voted 5 to 0 in May, and City Council adopted it 13 to 0 on June 1st. So when WABE published that photo in September, the case had been decided for three months.

## 5 · Still open: U-26-19 (0:48)

> So here's one that's still open. U-26-19 is council legislation 26-O-1700, a special use permit for a personal care home at 222 Kirkwood Road. Zoning Committee, Monday, 11 AM. Every claim quotes the official agenda, and here's the calendar event.

## 6 · Have your say (1:02)

> And here's a drafted comment that cites the legislation number. It asks questions. It doesn't pick a side for me.

## 7 · Optional: start from right here (1:10)

> You can also start from an address. Here's this building, 90 Broad Street. 27 zoning cases within half a mile since 2017, from the City's own records, and Tavily Search found the local news, like a new hotel planned for the former Gulch.

## 8 · How it works (1:20)

> So, how does it work? Claude does the reading: the sign, the summary and the comment. Tavily does the finding, with Search and Extract. The match is an exact ID, not a guess.

## 9 · What didn't work (1:40)

> What didn't work? Tavily Map came up empty, so we point Extract at the meeting pages. And the only real sign we found was already out of date, so that became the demo.

## 10 · Close (1:55)

> So today, a photo, a case number or an address gets you the decision, the hearing, and a comment to start from. Next is alcohol license and variance signs. Thank you!

## Before you record

1. **Slide 1:** About 311 words without the optional slide 7 line (about 2:05 spoken); 354 with it. If you run over, cut slide 7 first, then trim 0:10.
2. **Slide 3:** Record with RESULT_CACHE=only TAVILY_CACHE=only so nothing waits on a live call. This slide is the fallback if the demo stalls.
3. **Slide 5:** Prewarm before recording (uv run python -m scripts.prewarm). In my run on port 8000 the U-26-19 card was generated live and took 28 seconds; the WABE and address results replayed instantly.
4. **Slide 9:** All three are true in the repo history (Map 0 URLs in the app's own trace; recreations taken off the page; commit 4ec5a7a fixed the redaction that hid NPU/district). Keep the two you want to say; the third card is optional.
5. **Slide 10:** The QR points at this deck. Share it publicly on claude.ai or scanners hit a sign-in page. To retarget it, change QR_URL near the bottom of the file.

Fact sources: `civiclens/SAMPLE_SOURCES.md` (WABE photo, published Sep 17 2026), `civiclens/fixtures/z26_21_card.json` (26-O-1218: favorable 5–0 May 27, adopted 13–0 Jun 1), `civiclens/fixtures/hero_card.json` (U-26-19), the app trace ("Tavily Map found 0 calendar URLs"), and the venue address search (90 Broad St SW, 27 cases within ½ mile).
