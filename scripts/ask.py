"""Text-first path from the terminal:  uv run python -m scripts.ask "U-26-19" [--no-claude] [--image notice.png]"""

import argparse
import json
import mimetypes
from pathlib import Path

from app import pipeline

p = argparse.ArgumentParser()
p.add_argument("query", nargs="?", default="")
p.add_argument("--image")
p.add_argument("--no-claude", action="store_true", help="resolve + evidence only (no Claude calls)")
a = p.parse_args()
img = Path(a.image).read_bytes() if a.image else None
out = pipeline.run(text=a.query, image=img, media_type=mimetypes.guess_type(a.image or "")[0], use_claude=not a.no_claude)
for s in out["steps"]:
    print(("✓ " if s["ok"] else "• ") + s["label"], "—", s["detail"])
print(json.dumps(out["card"], indent=1, ensure_ascii=False)[:4000])
