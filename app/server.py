"""uv run uvicorn app.server:app --reload --port 8000  ->  http://localhost:8000"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import agendas, claude, pipeline, tavily_client
from .ics import NoCalendar, build_ics
from .resolve import resolve

app = FastAPI(title="CivicLens")
from .entry import router as entry_router  # noqa: E402  POST /api/card, the UI contract (CONTRACT.md)
app.include_router(entry_router)
from .area import router as area_router  # noqa: E402  POST /api/area, address -> nearby zoning activity
app.include_router(area_router)
STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")
SAMPLES = Path(__file__).resolve().parent.parent / "demo" / "samples"  # local test images, not committed
if SAMPLES.is_dir():
    app.mount("/samples", StaticFiles(directory=SAMPLES), name="samples")
MAX_IMAGE = 5 * 1024 * 1024


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/samples")
def samples():
    if not SAMPLES.is_dir():
        return []
    return sorted(f.name for f in SAMPLES.iterdir()
                  if f.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} and f.name not in _off_gallery())


def _off_gallery() -> set[str]:
    """Samples flagged "gallery": false in sample-sources.json (no readable case number -> no card). Files stay on disk."""
    try:
        meta = json.loads((STATIC / "sample-sources.json").read_text())
    except (OSError, ValueError):
        return set()
    return {x["file"] for x in meta.get("samples", []) if x.get("gallery") is False}


@app.get("/api/status")
def status():
    snap = agendas.load_snapshot()
    return {"cache_mode": tavily_client.cache_mode(), "meter": tavily_client.METER,
            "snapshot": snap and {"retrieved_at": snap["retrieved_at"], "meetings": [
                {"id": m["id"], "committee": m["committee"], "starts_at": m["starts_at"]} for m in snap["meetings"]],
                "items": len(snap["items"])}}


@app.post("/api/resolve")
async def resolve_endpoint(text: str = Form(""), stance: str = Form("questions"), file: UploadFile | None = File(None)):
    image = media_type = None
    if file and file.filename:
        if file.content_type not in {"image/jpeg", "image/png"}:
            raise HTTPException(415, "Upload a JPEG or PNG image")
        image = await file.read()
        if len(image) > MAX_IMAGE:
            raise HTTPException(413, "Image is larger than 5 MB")
        media_type = file.content_type
    if not image and not text.strip():
        raise HTTPException(400, "Upload a notice or enter a case number or address")
    try:
        return pipeline.run(text=text, image=image, media_type=media_type, stance=stance)
    except claude.UnsupportedImage as exc:
        raise HTTPException(415, str(exc))
    except (tavily_client.CacheMiss, pipeline.ResultCacheMiss) as exc:
        raise HTTPException(503, f"Offline replay has no saved result for this input: {exc}")


@app.get("/api/ics")
def ics(case: str):
    """Calendar file for one verified hearing. 404 = no single verified case, 409 = hearing past or start unknown."""
    items, _, snap = pipeline.load_items()
    res = resolve(case, items)
    if res["status"] == "ambiguous":
        raise HTTPException(404, f"No calendar file: '{case}' matches {len(res['matches'])} agenda items; "
                                 "use the legislation number (e.g. 26-O-1700)")
    if res["status"] != "matched":
        raise HTTPException(404, f"No calendar file: '{case}' is not in the loaded official agendas")
    try:
        body = build_ics(res["matches"][0], dtstamp=snap["retrieved_at"])
    except NoCalendar as exc:
        raise HTTPException(409, str(exc))
    name = (res["matches"][0].zoning_case_id or res["matches"][0].legislation_id or "hearing").replace(" ", "")
    return Response(body, media_type="text/calendar",
                    headers={"Content-Disposition": f'attachment; filename="civiclens-{name}.ics"'})
