"""The one entry point the UI calls: POST /api/card (text or image) -> {stages, extracted, card}.

Wraps pipeline.run and adds the contract fields from CONTRACT.md: is_labelled_recreation, source_mode, snapshot_as_of.
Kept in its own module so pipeline/server changes elsewhere don't collide with the contract.
"""

from __future__ import annotations

import re
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from . import agendas, claude, pipeline, tavily_client

router = APIRouter()
MAX_IMAGE = 5 * 1024 * 1024
IMAGE_TYPES = {"image/jpeg", "image/png"}  # content is re-checked by claude.check_image
RECREATION_RE = re.compile(r"recreat|not an official notice", re.I)


def is_labelled_recreation(extracted: dict | None) -> bool:
    """True only if the image itself says it is a recreation (vision field if present, else its visible text)."""
    if not extracted:
        return False
    if isinstance(extracted.get("is_labelled_recreation"), bool):
        return extracted["is_labelled_recreation"]
    return bool(RECREATION_RE.search(extracted.get("visible_text") or ""))


def build(*, text: str = "", image: bytes | None = None, media_type: str | None = None,
          stance: str = "questions", use_claude: bool = True) -> dict:
    """Run the workflow and shape the response. Used by the route, the CLI and the fixture script."""
    before = dict(tavily_client.METER)
    out = pipeline.run(text=text, image=image, media_type=media_type, stance=stance, use_claude=use_claude)
    calls = tavily_client.METER["calls"] - before["calls"]
    hits = tavily_client.METER["cache_hits"] - before["cache_hits"]
    # "cache": replay mode, or every Tavily call for this request came from the disk cache (zero calls = snapshot from disk).
    source_mode = "cache" if tavily_client.cache_mode() == "only" or calls == hits else "live"
    extracted = out.get("fields")
    card = dict(out["card"])
    card["is_labelled_recreation"] = is_labelled_recreation(extracted)
    card["source_mode"] = source_mode
    card.setdefault("snapshot_as_of", None)
    # Link for "Add to calendar": only when the parsed agenda lists an upcoming hearing (GET /api/ics re-checks it).
    key = card.get("legislation_id") or card.get("zoning_case_id")
    card["ics_url"] = f"/api/ics?case={quote(key)}" if card.get("next_listed_hearing") and key else None
    snap = agendas.load_snapshot() or {}
    card["coverage"] = snap.get("coverage")      # e.g. {"loaded": 4, "expected": 5, "label": "4 of 5 committees", ...}
    card["discovery"] = snap.get("discovery")    # "seeded": Tavily Map found no meeting URLs; seed IDs were extracted
    return {"stages": out["steps"], "extracted": extracted, "card": card}


@router.post("/api/card")
async def card_endpoint(text: str = Form(""), stance: str = Form("questions"), file: UploadFile | None = File(None)):
    image = media_type = None
    if file and file.filename:
        if file.content_type not in IMAGE_TYPES:
            raise HTTPException(415, "Upload a JPEG or PNG image")
        image = await file.read()
        if len(image) > MAX_IMAGE:
            raise HTTPException(413, "Image is larger than 5 MB")
        media_type = file.content_type
    if not image and not text.strip():
        raise HTTPException(400, "Upload a notice or enter a case number or address")
    try:
        return build(text=text, image=image, media_type=media_type, stance=stance)
    except claude.UnsupportedImage as exc:  # not really a JPEG/PNG by content, or over 5 MB
        raise HTTPException(415, str(exc))
    except (tavily_client.CacheMiss, pipeline.ResultCacheMiss) as exc:
        raise HTTPException(503, f"Offline replay has no saved result for this input: {exc}")
