# Baseline prompts and settings

Sent by `run_baseline.py` on 2026-12-13, starting 07:24:08 UTC. Each task got one run. The three tasks ran in
parallel.

## Request settings (same for all three tasks)

| Setting | Value |
|---|---|
| API | Anthropic Messages API, Python SDK `anthropic` 2.20.0, streaming |
| Model | `claude-opus-5-5`. This is the same id CivicLens uses (`app/claude.py`, `MODEL`); the API reported the same id back. |
| Thinking | Adaptive, the model's default. Not set explicitly. |
| Effort | `high`. CivicLens writes its cards at `high`; the API default for this model is `medium`. I used `high` so the baseline was not weaker than the app. |
| Sampling | Default. No temperature, top_p or top_k. |
| max_tokens | 32,000 |
| Tools | `web_search_20260318` (`max_uses: 10`) and `web_fetch_20260318` (`max_uses: 10`). Both include built-in dynamic filtering, which runs code server-side; that is why `code_execution` calls show up in the records. |
| Fallbacks | None. A refusal would have been recorded as is. None happened. |
| pause_turn | Resumed automatically (up to 8 times). No run paused. |

## System prompt

The only system text, to give the model today's date as any assistant app would:

```
The current date is Sunday, December 13, 2026.
```

## User prompts (verbatim)

**T1 (address discovery)**

```
I'm at 225 Rogers St NE, Atlanta, GA 30317 (Pullman Yards). What zoning and land-use cases (rezonings, special use permits, land use amendments) are there within half a mile of this address since 2017, and is anything nearby scheduled for an upcoming City of Atlanta hearing? Cite official sources.
```

**T2 (sign → record).** A base64 JPEG image block (`demo/samples/z-26-21_sign_crop_1400.jpg`, 1026×1400, a crop of a
WABE news photo of a real City "Z / Zoning Application" sign) came first, then this text:

```
I saw this zoning sign in Atlanta. What case is it, what was proposed, and what has the City decided? Cite official sources.
```

**T3 (participation)**

```
Atlanta zoning case U-26-19 — what is it, when and where is its next listed hearing, what's the official source, and how can I prepare to take part? Cite official sources.
```

## What was stored

`baseline/T1.json`, `T2.json` and `T3.json` each hold:

- the prompt, timestamp, model, effort and tool settings
- the number of API requests, the stop reason and the counts of server tool calls
- the search queries the model issued and the URLs it fetched (URLs only)
- latency and token usage
- the final answer text
- the URLs the answer cites (structured citations plus URLs written in the text)

They hold no fetched page contents and no `cited_text` quotes.

One edit after the run: in `T3.json`, a City staff member's name and work email were replaced with a placeholder.
The file's `redactions` field records this.

## CivicLens settings, for comparison

CivicLens's model calls (`app/claude.py`) use the same model. Notice reading runs at effort `medium` and card
writing at `high`, both with structured outputs and server-side refusal fallback on. CivicLens does not let the model
search the web freely. Its pipeline does the retrieval: the City GIS, the IQM2 agenda snapshot and legislative
history, Tavily Extract on City final-action PDFs, and Tavily Search for local news. Claude then writes from the
records it is given. The CivicLens outputs scored here are saved results (see `civiclens_outputs/`); they were not
re-run.
