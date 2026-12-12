"""Fill the result cache for every demo input:  uv run python -m scripts.prewarm [--fresh]

Sample images in demo/samples/, the text samples, and every U/Z case a possible-match button can open.
"""

import json
import mimetypes
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app import agendas, pipeline

fresh = "--fresh" in sys.argv
root = Path(__file__).resolve().parent.parent
jobs = [("image", f) for f in sorted((root / "demo" / "samples").glob("*")) if f.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}]
jobs += [("image", root / "app" / "static" / n) for n in ["sample-notice-U-26-019.png"] if (root / "app" / "static" / n).exists()]
texts = ["U-26-19", "222 Kirkwood Rd NE", "26-O-1700", "2400 Leila Ln SE", "Z-26-70", "432 Inman St SW", "26-R-4475", "Kirkwood Rd",
         "Z-26-21"]  # Z-26-21: the real WABE sign photo's confirm step (decided case, found via Tavily discovery)
snap = agendas.load_snapshot()
texts += sorted({i["legislation_id"] for i in snap["items"] if (i["zoning_case_id"] or "")[:2] in ("U-", "Z-")})
jobs += [("text", t) for t in dict.fromkeys(texts)]


def go(job):
    kind, x = job
    t0 = time.time()
    try:
        if kind == "area":
            from app import area
            out = area.run(x, fresh=fresh)
            a = out["area"]
            return f"{'replay' if a.get('result_cached') else 'saved '} {time.time() - t0:5.0f}s  area {a['match_status']:<4} {x}"
        if kind == "image":
            out = pipeline.run(image=x.read_bytes(), media_type=mimetypes.guess_type(x.name)[0], fresh=fresh)
            label = x.name
        else:
            out = pipeline.run(text=x, fresh=fresh)
            label = x
        c = out["card"]
        return f"{'replay' if c.get('result_cached') else 'saved '} {time.time() - t0:5.0f}s  {c['match_status']:<9} {label}"
    except Exception as exc:
        return f"ERROR  {label if 'label' in dir() else x}: {type(exc).__name__}: {exc}"[:200]


AREA = ["222 Kirkwood Rd NE", "432 Inman St SW", "2400 Leila Ln SE",  # POST /api/area demo addresses (default radius/years)
        "222 Kirkwood Road NE", "3012 Arden Road NW", "2400 and 2413 Leila Lane SE",  # as the card link sends them
        "90 Broad St SW"]  # the Build Day venue (Silicon South Group HQ, formerly RenderATL HQ)
jobs += [("area", a) for a in AREA]
print(f"{len(jobs)} inputs")
with ThreadPoolExecutor(4) as pool:
    for line in pool.map(go, jobs):
        print(line, flush=True)
print("done:", len(list((root / ".cache" / "results").glob("*.json"))), "saved results")
