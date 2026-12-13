"""Baseline for the CivicLens evaluation: a general-purpose Claude assistant with web search and web fetch.

One run per task, same model id as CivicLens (app/claude.py MODEL), no custom instructions beyond the current date.
Stores only what the evaluation needs: timestamps, model, tools, search/fetch counts, latency, token usage,
the model's final answer text and the URLs it cited or fetched. It never stores fetched page contents or the
cited_text quotes that come back inside citations.

Usage (from the repo root):
    python docs/evaluation/run_baseline.py --image demo/samples/z-26-21_sign_crop_1400.jpg [--tasks T1 T2 T3]

The API key is read from ANTHROPIC_API_KEY, or from the nearest .env (python-dotenv). It is never printed or written.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import anthropic
from dotenv import find_dotenv, load_dotenv

MODEL = "claude-opus-5-5"  # same as CivicLens app/claude.py (MODEL default)
EFFORT = "high"            # CivicLens drafts its cards at effort "high"; the API default on this model is "medium"
MAX_TOKENS = 32000
MAX_RESUMES = 8            # pause_turn resumes
TOOLS = [
    {"type": "web_search_20260318", "name": "web_search", "max_uses": 10},
    {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": 10},
]
# A general assistant knows today's date; nothing else is added.
SYSTEM = "The current date is Sunday, December 13, 2026."

OUT_DIR = Path(__file__).resolve().parent / "baseline"

PROMPTS = {
    "T1": ("I'm at 225 Rogers St NE, Atlanta, GA 30317 (Pullman Yards). What zoning and land-use cases (rezonings, "
           "special use permits, land use amendments) are there within half a mile of this address since 2017, and is "
           "anything nearby scheduled for an upcoming City of Atlanta hearing? Cite official sources."),
    "T2": ("I saw this zoning sign in Atlanta. What case is it, what was proposed, and what has the City decided? "
           "Cite official sources."),
    "T3": ("Atlanta zoning case U-26-19 — what is it, when and where is its next listed hearing, what's the official "
           "source, and how can I prepare to take part? Cite official sources."),
}

URL_RE = re.compile(r"https?://[^\s<>\")\]]+")


class BillingStop(RuntimeError):
    pass


def user_content(task: str, image: Path | None) -> list[dict]:
    content: list[dict] = []
    if task == "T2":
        if not image or not image.exists():
            raise SystemExit(f"T2 needs --image; not found: {image}")
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                    "data": base64.standard_b64encode(image.read_bytes()).decode()}})
    content.append({"type": "text", "text": PROMPTS[task]})
    return content


def is_billing(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(s in msg for s in ("credit balance", "billing", "insufficient", "purchase credits")) or \
        isinstance(exc, anthropic.PermissionDeniedError)


def run_task(client: anthropic.Anthropic, task: str, image: Path | None) -> dict:
    messages = [{"role": "user", "content": user_content(task, image)}]
    started = datetime.now(timezone.utc)
    t0 = time.monotonic()
    responses = []
    container_id = None
    for _ in range(MAX_RESUMES + 1):
        params = dict(model=MODEL, max_tokens=MAX_TOKENS, system=SYSTEM, messages=messages, tools=TOOLS,
                      output_config={"effort": EFFORT})
        if container_id:
            params["container"] = container_id
        with client.messages.stream(**params) as stream:
            resp = stream.get_final_message()
        responses.append(resp)
        if getattr(resp, "container", None):
            container_id = resp.container.id
        if resp.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant", "content": resp.content})
    latency = time.monotonic() - t0

    texts, cited, queries, fetched = [], [], [], []
    usage = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0,
             "web_search_requests": 0, "web_fetch_requests": 0}
    tool_calls = {}
    for r in responses:
        u = r.usage
        for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
            usage[k] += getattr(u, k, 0) or 0
        stu = getattr(u, "server_tool_use", None)
        if stu:
            usage["web_search_requests"] += getattr(stu, "web_search_requests", 0) or 0
            usage["web_fetch_requests"] += getattr(stu, "web_fetch_requests", 0) or 0
        for b in r.content:
            if b.type == "text":
                texts.append(b.text)
                for c in (getattr(b, "citations", None) or []):
                    url = getattr(c, "url", None)
                    if url:
                        cited.append(url)
            elif b.type == "server_tool_use":
                tool_calls[b.name] = tool_calls.get(b.name, 0) + 1
                inp = b.input if isinstance(b.input, dict) else {}
                if b.name == "web_search" and inp.get("query"):
                    queries.append(inp["query"])
                elif b.name == "web_fetch" and inp.get("url"):
                    fetched.append(inp["url"])
    answer = "".join(texts).strip()
    urls_in_text = [u.rstrip(".,;:") for u in URL_RE.findall(answer)]
    last = responses[-1]
    return {
        "task": task,
        "prompt": PROMPTS[task],
        "image_attached": task == "T2",
        "system_prompt": SYSTEM,
        "timestamp_utc": started.isoformat(timespec="seconds"),
        "model_requested": MODEL,
        "model_reported": last.model,
        "effort": EFFORT,
        "thinking": "adaptive (model default; not set explicitly)",
        "tools_enabled": TOOLS,
        "api_requests": len(responses),
        "stop_reason": last.stop_reason,
        "server_tool_calls": tool_calls,
        "web_search_requests": usage["web_search_requests"],
        "web_fetch_requests": usage["web_fetch_requests"],
        "search_queries": queries,
        "fetched_urls": list(dict.fromkeys(fetched)),
        "latency_s": round(latency, 1),
        "usage": usage,
        "final_answer_text": answer,
        "cited_urls": list(dict.fromkeys(cited + urls_in_text)),
        "citation_urls": list(dict.fromkeys(cited)),
        "urls_in_answer_text": list(dict.fromkeys(urls_in_text)),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=Path, default=Path("demo/samples/z-26-21_sign_crop_1400.jpg"))
    ap.add_argument("--tasks", nargs="+", default=["T1", "T2", "T3"])
    args = ap.parse_args()
    if not os.getenv("ANTHROPIC_API_KEY"):
        load_dotenv(os.getenv("CIVIC_ENV_FILE") or find_dotenv(usecwd=True))
    client = anthropic.Anthropic(max_retries=2, timeout=900)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    def one(task: str) -> tuple[str, str]:
        try:
            rec = run_task(client, task, args.image)
        except anthropic.APIStatusError as exc:
            kind = "billing" if is_billing(exc) else "api_error"
            rec = {"task": task, "error": kind, "status_code": exc.status_code, "message": str(exc)[:500],
                   "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        (OUT_DIR / f"{task}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n")
        return task, rec.get("error") or rec.get("stop_reason")

    with ThreadPoolExecutor(len(args.tasks)) as pool:
        for task, status in pool.map(one, args.tasks):
            print(task, status, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
