"""Refresh the agenda snapshot with Tavily Map + Extract:  uv run python -m scripts.ingest [meeting_id ...]"""

import sys

from app import agendas, tavily_client

snap = agendas.ingest(sys.argv[1:] or None)
print(f"retrieved_at {snap['retrieved_at']} · from_cache={snap['from_cache']} · Map: {snap['map_call']} · pages {snap['discovery']} · coverage {snap['coverage']['label']}")
for m in snap["meetings"]:
    n = sum(1 for i in snap["items"] if i["meeting"]["id"] == m["id"])
    print(f"  {m['id']}  {m['starts_at']}  {m['committee']:<45} {n:>3} items  location={m['location']}")
if snap["failed_urls"]:
    print("FAILED:", snap["failed_urls"])
print("Tavily:", tavily_client.METER)
