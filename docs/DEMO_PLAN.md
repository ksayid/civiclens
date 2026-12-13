# Demo plan and interface proposals

Status as of December 13, 2026. The original hackathon video (December 12) stays in the README, labelled as such. This file plans an address-first recording and lists small interface changes that would make that story easier to follow. Nothing here is implemented yet.

## Address-first recording (≤ 2 minutes)

Record against saved results only (`RESULT_CACHE=only TAVILY_CACHE=only GIS_CACHE=only`), so nothing waits on a live call and nothing can be generated that wasn't retrieved. Label the video "Post-hackathon revision, recorded <date>, replaying results saved on December 12–13, 2026."

| Time | Screen | Narration (from [`deck/SCRIPT.md`](../deck/SCRIPT.md)) |
|---|---|---|
| 0:00 | Landing page | The question: what's changing around me, what's decided, how do I have a say |
| 0:15 | Type `225 Rogers St NE`, click *Or see all zoning activity within ½ mile* | Start with an address; no case number needed |
| 0:25 | Area result: counts, digest, then scroll to *Upcoming near you* | Twenty cases within half a mile; one coming up, a third of a mile away |
| 0:50 | *Open action card* on U-26-19 | What the permit is for; check the original sources |
| 1:10 | Hearing ticket, *Add hearing to calendar*, *Have your say* | Listed meeting, calendar file, and a draft that asks questions; verify participation rules |
| 1:30 | Back to the area result: a case row with its decision trail and *Final action (PDF, read with Tavily)*; the local-coverage block | How it works: the City's GIS, Tavily Search and Extract, code-checked Claude |
| 1:50 | End card: repository link | Purpose and scope |

Production notes: the December 12 recording used a Chrome DevTools screencast piped to ffmpeg, because Playwright's built-in recording produced empty files with system Chrome. Burned-in captions keep it watchable without sound. Keep it under two minutes.

Before publishing: check every frame for personal information, keep third-party photos credited, and say "as listed on December 12, 2026" for the hearing, since the meeting has passed by the time anyone watches.

## Interface proposals (small, not implemented)

These target the address-first story without changing the architecture. `app/static/index.html` was owned by a separate UI workstream during the hackathon, so they're proposals for that file.

1. **Put "Upcoming near you" second.** On the address result the order is counts → digest → local coverage → upcoming → case table, so the participation hook is below the fold. Showing upcoming items right after the counts would connect discovery to action.
2. **Make address search a first-class entry.** Today it's a text link under the case-number box. An "Address / Case or photo" toggle, with address first, would match how most people start.
3. **Collapse the retrieval trace by default.** "How CivicLens got here" is valuable for checking the work but competes with the answer; a disclosure ("Show how this was found") keeps it one click away.
4. **Keep the photo and case-number paths unchanged.** They remain the entry point for someone standing in front of a sign.

## A static, credit-free demo (evaluated, not built)

A static copy of the interface could replay the committed fixtures with no backend and no API keys: serve `app/static/index.html` and answer its `/api/area`, `/api/card` and `/api/status` requests from `fixtures/*.json` with a small fetch shim. That would let anyone click through the real outputs on GitHub Pages.

It's feasible and cheap, with three conditions:

- **Label every result with its date.** The fixtures are from December 12–13, 2026; the hearing in them has passed. The static demo must say so on every screen.
- **Disable live actions.** No calendar download for past hearings; no uploads (an uploaded photo can't be answered without the model).
- **Review the fixtures first.** Context items in two card fixtures come from property-listing sites; they should be removed before publishing a demo built on them.

Publishing it would be a public deployment, so it waits for the owner's approval.
