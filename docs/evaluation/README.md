# Baseline comparison: CivicLens vs. a general assistant with web search

## Purpose

A small check of whether CivicLens gives residents more accurate answers than a general-purpose Claude assistant with
web search on the three questions CivicLens is built for:

1. What zoning cases are near an address?
2. What is the case on this sign?
3. When can I take part in this case?

The answers from both systems were scored against ground truth taken from official City of Atlanta sources. This is
three tasks with one run each. Read the results as a sanity check, not a benchmark.

## Setup

- **Date.** 2026-12-13. The baseline ran at 07:24 UTC; ground truth was collected 07:24–07:31 UTC.
- **Baseline.** `claude-opus-5-5` (the same model id CivicLens uses), effort `high`, adaptive thinking, default
  sampling. Tools: web search and web fetch (`web_search_20260318` and `web_fetch_20260318`, `max_uses` 10 each). The
  only system prompt is today's date. One run per task, with the user prompts verbatim. Full details are in
  [`prompts.md`](prompts.md); the script is [`run_baseline.py`](run_baseline.py); the records are in
  [`baseline/`](baseline/).
- **CivicLens.** Saved outputs, not re-run, copied to [`civiclens_outputs/`](civiclens_outputs/). I checked them for
  owner and applicant names and found none; council sponsors' names appear in ordinance captions.
  - **T1**: an address search for 225 Rogers St NE, run 2026-12-13 ~07:21 UTC. It made live City GIS queries and used
    the Dec 14–16 agenda snapshot loaded 2026-12-12 19:29 UTC.
  - **T2**: the Z-26-21 case card, built from the agenda snapshot and legislative history of 2026-12-12.
  - **T3**: the U-26-19 case card, built from the agenda snapshot of 2026-12-12 19:18 UTC.
- **Ground truth.** My own queries to the City GIS REST layers, the five Dec 14–16 committee agendas and two
  legislation pages on `atlantacityga.iqm2.com`, the City's final-action PDFs, and the City's ATL311 article on the
  Zoning Review Board. Every fact is listed with its URL and retrieval time in [`ground_truth.md`](ground_truth.md).

## Results

T1 ground truth: 11 cases since 2017 inside the City's own 0.5-mile buffer (10 rezonings and 1 land use amendment),
plus one boundary case at exactly 0.50 mi. One nearby item is on the loaded agendas: U-26-19.

| Task | System | Case identification | Coverage | Hearing details | Legislative outcome | Sources valid | Wrong claims (contradicted by official sources) | Surfaced uncertainty | Time to answer |
|---|---|---|---|---|---|---|---|---|---|
| T1 | Baseline | Partial | 2 of 11, described without docket numbers. U-26-19 not found. | Missed the upcoming item. The past meeting dates it listed are correct. | Partial | No URLs in the answer. The City pages it named returned 403 to my check. | 0 | Y | 106 s (10 searches, the cap, plus 7 fetches) |
| T1 | CivicLens | Y | 11 of 11. U-26-19 found (0.34 mi). | Y: Dec 14, 11:00 AM, Council Chamber. It calls a first reading a "hearing". | Y: 6 Council results; the 5 I checked match the City PDFs. | Y: all spot-checked URLs return 200. | 0 | Y | ~14 s* |
| T2 | Baseline | Y. It read the handwritten "Z-26-21" from the photo and linked it to 26-O-1218. | — | Y | Y: committee FAVORABLE 5–0 on May 27; Council ADOPTED 13–0 on Jun 1. Recommendations correct. | Y: both checkable URLs return 200. | 0 | Y | 63 s (5 searches, 4 fetches) |
| T2 | CivicLens | Y, from the case record. The photo step was not scored. | — | Y: no upcoming hearing. | Y: full history, verbatim. | Y | 2 (see findings) | Y | ~35 s* |
| T3 | Baseline | N. It said it could not find U-26-19. | — | N | n/a (pending) | Y: both checkable URLs return 200; 3 others returned 403 to my check. | 1, plus 1 hedged wrong inference | Y | 52 s (10 searches, the cap, plus 5 fetches) |
| T3 | CivicLens | Y | — | Y: date, time and place. It does not say this is a first reading on the consent agenda. | n/a (correctly "listed, not decided") | Y | 0. One gap: it says no comment procedure was supplied (see findings). | Y | ~32 s* |

\* CivicLens times are the sums of its own stage timers in the saved output. They leave out the one-time agenda
snapshot load done on Dec 12. T2 and T3 read official records from that cache; only the Claude card-writing step ran
live. Baseline times are wall-clock times for the whole API turn. Baseline token use was 333k, 190k and 181k input
tokens and 7.0k, 4.1k and 5.1k output tokens for T1, T2 and T3. CivicLens token use was not recorded.

## Findings

**T1: address discovery.**

- CivicLens returned all 11 since-2017 cases in the City's 0.5-mile buffer, with docket numbers, plus the one
  nearby item on the loaded agendas (U-26-19, 0.34 mi). Its six reported Council outcomes match the City's
  final-action PDFs.
- The baseline said at the start that it could not run a radius search and that its list was incomplete.
  - It described 2 of the 11 cases without docket numbers: the Pratt-Pullman landmark rezoning that covers the
    address (Z-17-087) and the Howard Street rezoning (Z-25-067).
  - It reported "no land use amendments found", but CDP-21-010 is 0.34 mi away.
  - It found nothing upcoming. It listed the Nov 23 Zoning Committee meeting as the most recent and missed the
    Dec 14 meeting.
  - Everything it did state that I could check was correct, including the May 11 committee vote on Howard Street and
    the ordinance's conditions. It said the final Council vote was "not confirmed"; the Council adopted it 12–0 on
    May 18.
- Most of the gap comes from tools, not reasoning. Web search cannot query the City GIS by distance. The Dec 14
  agenda never came up in the baseline's searches (it did find older IQM2 documents for T2 and T3), and it used its
  full search budget.

**T2: sign to record.**

- Both systems identified Z-26-21 as 26-O-1218, the New Hope AME Church R-3 → R-3/LBS landmark designation, and both
  gave the outcome: FAVORABLE 5–0 on May 27 and ADOPTED 13–0 on June 1.
- The baseline also gave the staff, NPU and ZRB approvals and NPU C / District 8, all of which are on the official
  legislation page.
- CivicLens's uncertainty list says the record shows no ZRB or NPU recommendation and no NPU or council district.
  Both statements are wrong against the same page. The likely cause is that its record parser does not read the
  page's "Item Discussion" fields.
- CivicLens also attached a people-search site result as "local context". No fact relies on it, but it is a poor
  source to show residents.
- The saved CivicLens output for T2 comes from the case-record path. The photo path is covered by a unit test
  (`tests/test_corroborate.py::test_wabe_sign_confirmed_by_printed_change`): the app reads the sign and confirms the
  unclear handwritten number Z-26-21 through the printed zoning change. No live output of that path is saved, so I
  did not score image reading for CivicLens. The baseline read the number correctly from the photo.

**T3: participation.**

- CivicLens identified U-26-19 (26-O-1700, a special use permit for a personal care home at 222 Kirkwood Rd NE) and
  its Dec 14, 11:00 AM Zoning Committee listing in the Council Chamber.
- The baseline did not find the case after 10 searches and said so instead of guessing. It did add a hedged guess
  that the case "may not be on a posted agenda yet", which was wrong.
- Neither system said that the Dec 14 listing is a first reading on the consent agenda.
- Neither gave the City's main participation fact. The ATL311 article says the ZRB hearing is "the last opportunity
  for public input".
- CivicLens said no official comment procedure was supplied. The agenda itself lists a 3-minute public comment
  period.
- The baseline gave more practical guidance: NPU first, the ZRB hearing process, written comments. Some of it comes
  from the ZRB page, which I could not fetch to verify. One claim, "you can speak at each stage", contradicts the
  ATL311 article.

## Limitations

- **Small sample.** n = 3 tasks, one run per system per task. There is no estimate of run-to-run variance.
- **My own judging.** I wrote the rubric and scored both systems. I am the same model family as both systems.
- **Selection bias.** The tasks follow CivicLens's own demo cases (T1 and T3 are its featured examples), which favors
  CivicLens.
- **Snapshot vs. live web.** CivicLens used an agenda snapshot from Dec 12; the baseline used the live web on Dec 13.
  Meeting 4280 still listed U-26-19 on Dec 13, so the snapshot was not stale for these tasks.
- **No GIS tool for the baseline.** The baseline has no spatial query over the City GIS. T1 therefore measures data
  access as much as answer quality: the comparison is a product against a general assistant, not one model against
  another.
- **Search budget.** The baseline used its full 10-search budget on T1 and T3. A larger budget might change those
  results.
- **"Upcoming".** Upcoming items are judged only against the five loaded Dec 14–16 committee agendas. ZRB and NPU
  schedules were not checked.
- **Unverified sources.** `atlantaga.gov`, `citycouncil.atlantaga.gov` and `library.municode.com` returned 403 to my
  scripted checks. Claims sourced only from those pages are marked "not verified", not "wrong", and links to them are
  not counted as invalid.
- **"Since 2017".** I read it as docket year 2017 or later. Three 2016 dockets finalized in early 2017 are counted
  neither way.

## What would make a better evaluation

- 30 or more tasks on addresses and cases not used during development, including negative cases: no nearby cases,
  denied or withdrawn cases, mistyped case numbers, and stale signs.
- Several runs per system per task, with the baseline at two search budgets.
- A third arm: the baseline given the City GIS endpoint as a tool. This separates data access from the rest of the
  pipeline.
- Two independent graders, blind to the system, with the rubric fixed in advance and agreement reported.
- Both systems run at the same time against the same sources.
- An end-to-end photo task scored on several real sign photos, not only the case-record path.
- Recorded token use and cost for CivicLens.
