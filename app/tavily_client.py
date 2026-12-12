"""Tavily calls with a disk cache, so the recorded demo replays real retrievals.

TAVILY_CACHE: on (default) reuse an identical earlier call · off always live · only never call the API (replay).
A miss in "only" mode raises CacheMiss; it never fabricates a result.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import find_dotenv, load_dotenv
from tavily import TavilyClient

load_dotenv(find_dotenv())

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / ".cache" / "tavily"
METER = {"calls": 0, "cache_hits": 0, "credits": 0.0}


class CacheMiss(RuntimeError):
    pass


def cache_mode() -> str:
    return os.getenv("TAVILY_CACHE", "on").lower()


_client: TavilyClient | None = None


def _tavily() -> TavilyClient:
    global _client
    if _client is None:
        if not os.getenv("TAVILY_API_KEY"):  # the SDK would silently fall back to keyless mode
            raise RuntimeError("TAVILY_API_KEY is empty in .env")
        _client = TavilyClient()
    return _client


def call(tool: str, **args) -> dict:
    """Run tavily `tool` (search | extract | map | crawl). Returns {result, cached, retrieved_at, credits}."""
    key = hashlib.sha256(json.dumps({"tool": tool, "args": args}, sort_keys=True).encode()).hexdigest()[:24]
    path = CACHE_DIR / f"{tool}-{key}.json"
    mode = cache_mode()
    METER["calls"] += 1
    if mode != "off" and path.exists():
        saved = json.loads(path.read_text())
        METER["cache_hits"] += 1
        return {"result": saved["result"], "cached": True, "retrieved_at": saved["retrieved_at"], "credits": 0.0}
    if mode == "only":
        raise CacheMiss(f"TAVILY_CACHE=only and no saved result for {tool} {json.dumps(args)[:200]}")
    result = getattr(_tavily(), tool)(include_usage=True, **args)
    retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"retrieved_at": retrieved_at, "tool": tool, "args": args, "result": result}))
    credits = float((result.get("usage") or {}).get("credits") or 0)
    METER["credits"] += credits
    return {"result": result, "cached": False, "retrieved_at": retrieved_at, "credits": credits}
