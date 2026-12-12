"""Address -> zoning activity around it: POST /api/area.

Sources (all official, City of Atlanta):
  * the City's own address locator (GIS_CompositeLocator_2024) to place the address,
  * the City GIS layers Rezoning Cases, Special Use Permits and Land Use Amendments (spatial query within a radius),
  * NPU and Council District polygons,
  * the parsed IQM2 committee agendas (upcoming hearings), placed with the same locator.

Every GIS/locator response is disk-cached in .cache/gis/ like Tavily calls (GIS_CACHE, default = TAVILY_CACHE mode);
a miss in "only" mode raises CacheMiss, never synthetic data. Names of grantees/approvers are never read out of the layers.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException
from pydantic import BaseModel

from . import agendas, claude, pipeline, tavily_client
from .card import STATUS_LISTED, STATUS_PAST
from .models import Meeting
from .resolve import norm_zoning

GIS = "https://gis.atlantaga.gov/dpcd/rest/services/"
LOCATOR = GIS + "GIS_CompositeLocator_2024/GeocodeServer/findAddressCandidates"
LAYERS = {
    "rezoning": ("Rezoning Cases", "LandUsePlanning/LandUsePlanning/MapServer/10", "DOCKET_NO"),
    "special_use_permit": ("Special Use Permits", "LandUsePlanning/LandUsePlanning/MapServer/11", "SUP_DOCKET"),
    "land_use_amendment": ("Land Use Amendments", "LandUsePlanning/Landuse_Amendments/MapServer/0", "CASENO"),
}
# Only these attributes are ever read (GRANTEE / APPROVED_B / *_USER hold people's names and are never requested).
OUT_FIELDS = {
    "rezoning": "DOCKET_NO,FROM_ZONE,TO_ZONE,STATUSTYPE,ORDINANCE,ORDHYPERLINK,ACRES",
    "special_use_permit": "SUP_DOCKET,ADDRESS,APPSTATUS,ORDINANCE,SUP_TYPE,DATE_APP",
    "land_use_amendment": "CASENO,CURRENTLU,PROPOSEDLU,ZONING_NO,STATUS,APPROVED",
}
NPU_LAYER = "EnerGovGIS_Pro/MapServer/2"
DISTRICT_LAYER = "EnerGovGIS_Pro/MapServer/1"
KIND_LABEL = {"rezoning": "Rezoning", "special_use_permit": "Special use permit",
              "land_use_amendment": "Land use amendment", "council_legislation": "Council legislation"}
CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache" / "gis"
RESULT_DIR = Path(__file__).resolve().parent.parent / ".cache" / "results"
AREA_VERSION = "2"  # 2: Tavily final actions + local coverage
MIN_SCORE = 90  # locator score needed to treat a match as this address
FT_PER_MI = 5280


# ---- cached HTTP ----------------------------------------------------------------------------------------------

def _mode() -> str:
    return os.getenv("GIS_CACHE", tavily_client.cache_mode()).lower()


def _get(url: str, params: dict) -> dict:
    """GET url?params as JSON, disk-cached. -> {result, retrieved_at, cached}."""
    full = url + "?" + urllib.parse.urlencode(params)
    path = CACHE_DIR / f"{hashlib.sha256(full.encode()).hexdigest()[:24]}.json"
    mode = _mode()
    if mode != "off" and path.exists():
        saved = json.loads(path.read_text())
        return {"result": saved["result"], "retrieved_at": saved["retrieved_at"], "cached": True}
    if mode == "only":
        raise tavily_client.CacheMiss(f"GIS_CACHE=only and no saved result for {full[:200]}")
    req = urllib.request.Request(full, headers={"User-Agent": "CivicLens/0.1 (Build Day demo)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        result = json.load(r)
    if isinstance(result, dict) and result.get("error"):
        raise RuntimeError(f"City GIS error: {result['error'].get('message')}")
    retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"retrieved_at": retrieved_at, "url": full, "result": result}))
    return {"result": result, "retrieved_at": retrieved_at, "cached": False}


# ---- geometry -------------------------------------------------------------------------------------------------

def _ft(lon0: float, lat0: float, lon: float, lat: float) -> tuple[float, float]:
    """Local equirectangular projection around (lon0, lat0), in feet. Fine at neighbourhood scale."""
    k = 364_000.0  # feet per degree of latitude
    return (lon - lon0) * k * math.cos(math.radians(lat0)), (lat - lat0) * k


def _seg_dist(p, a, b) -> float:
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def polygon_distance_ft(lon0: float, lat0: float, rings: list) -> tuple[float, bool]:
    """-> (distance in feet from the point to the polygon, point is inside). Rings are [[lon, lat], ...]."""
    inside, best = False, float("inf")
    for ring in rings:
        pts = [_ft(lon0, lat0, x, y) for x, y in ring]
        for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
            if (ay > 0) != (by > 0) and 0 < ax + (0 - ay) * (bx - ax) / (by - ay):
                inside = not inside
            best = min(best, _seg_dist((0, 0), (ax, ay), (bx, by)))
    return (0.0, True) if inside else (best, False)


# ---- locator --------------------------------------------------------------------------------------------------

def _pretty(addr: str) -> str:
    a = addr.title().replace(", Ga", ", GA")
    return re.sub(r"\b(Ne|Nw|Se|Sw)\b", lambda m: m[1].upper(), a)


def geocode(address: str) -> dict:
    """-> {ok, matched_address, lon, lat, score, candidates[], retrieved_at}. Only the City's own locator."""
    if not re.search(r"\batlanta\b|,\s*ga\b|\b3\d{4}\b", address, re.I):
        address += ", Atlanta, GA"  # the City locator returns nothing for many bare street addresses
    r = _get(LOCATOR, {"SingleLine": address, "outSR": 4326, "maxLocations": 5, "f": "json"})
    cands = r["result"].get("candidates", [])
    best = cands[0] if cands else None
    ok = bool(best and best["score"] >= MIN_SCORE)
    return {"ok": ok, "matched_address": best and _pretty(best["address"]),
            "lon": best and best["location"]["x"], "lat": best and best["location"]["y"],
            "score": best and best["score"], "retrieved_at": r["retrieved_at"], "cached": r["cached"],
            # suggestions only when they look like a real street address (the locator also returns bare street/zone hits)
            "candidates": list(dict.fromkeys(_pretty(c["address"]) for c in cands if c["score"] >= 80 and re.match(r"\d+ \S", c["address"])))[:4]}


def _point_query(layer: str, lon: float, lat: float, **extra) -> dict:
    p = dict(geometry=f"{lon},{lat}", geometryType="esriGeometryPoint", inSR=4326,
             spatialRel="esriSpatialRelIntersects", f="json", **extra)
    return _get(GIS + layer + "/query", p)


def boundaries(lon: float, lat: float) -> dict:
    npu = _point_query(NPU_LAYER, lon, lat, outFields="NAME", returnGeometry="false")["result"].get("features", [])
    dist = _point_query(DISTRICT_LAYER, lon, lat, outFields="NAME", returnGeometry="false")["result"].get("features", [])
    return {"npu": npu[0]["attributes"]["NAME"] if npu else None,
            "council_district": dist[0]["attributes"]["NAME"] if dist else None}


# ---- models ---------------------------------------------------------------------------------------------------

class Source(BaseModel):
    label: str
    url: str
    retrieved_at: str


class AreaCase(BaseModel):
    id: str                         # docket / case number exactly as the City records it (e.g. Z-25-067, U-22-025)
    kind: str                       # rezoning | special_use_permit | land_use_amendment | council_legislation
    kind_label: str
    year: int | None                # from the docket number
    summary: str                    # deterministic, from the record fields (never Claude)
    address: str | None
    city_status: str | None         # the status label as recorded by the City (GIS or agenda), never interpreted
    ordinance_id: str | None
    ordinance_url: str | None       # City final-action PDF when the GIS record links one
    distance_mi: float
    on_property: bool               # the searched address falls inside this case's parcel
    upcoming_hearing: Meeting | None = None   # only from the parsed agenda (same rule as the action card)
    legislation_id: str | None = None
    source: Source


class DigestPoint(BaseModel):
    text: str
    case_ids: list[str]


class AreaDigest(BaseModel):
    """What Claude returns. Re-checked in check_digest before it is shown."""
    headline: str
    points: list[DigestPoint]
    questions_to_ask: list[str]


# ---- records -> cases -----------------------------------------------------------------------------------------

def _year(docket: str | None) -> int | None:
    m = re.search(r"-(\d{2})-", docket or "")
    if not m:
        return None
    yy = int(m[1])
    return 2000 + yy if yy <= datetime.now().year % 100 + 1 else 1900 + yy


def _clean(s) -> str | None:
    s = " ".join(str(s).split()) if s is not None else ""
    return s or None


def _record_url(layer: str, field: str, value: str) -> str:
    q = urllib.parse.urlencode({"where": f"{field}='{value}'", "outFields": OUT_FIELDS_BY_FIELD[field], "f": "html"})
    return f"{GIS}{layer}/query?{q}"


OUT_FIELDS_BY_FIELD = {v[2]: OUT_FIELDS[k] for k, v in LAYERS.items()}


def _domain(layer: str, field: str) -> dict[str, str]:
    """The layer's own coded-value labels (e.g. SUP_TYPE PCH -> Personal Care Home). Empty if unavailable."""
    try:
        meta = _get(GIS + layer, {"f": "json"})["result"]
    except Exception:
        return {}
    for f in meta.get("fields", []):
        if f["name"] == field and f.get("domain"):
            return {c["code"]: c["name"] for c in f["domain"].get("codedValues", [])}
    return {}


def layer_cases(kind: str, lon: float, lat: float, radius_mi: float) -> tuple[list[AreaCase], str]:
    label, layer, key = LAYERS[kind]
    r = _point_query(layer, lon, lat, distance=round(radius_mi * FT_PER_MI), units="esriSRUnit_Foot",
                     outFields=OUT_FIELDS[kind], returnGeometry="true", outSR=4326, geometryPrecision=6,
                     maxAllowableOffset=0.00005)
    groups: dict[str, list[dict]] = {}
    for f in r["result"].get("features", []):
        docket = _clean(f["attributes"].get(key))
        if docket:
            groups.setdefault(docket.upper(), []).append(f)
    sup_types = _domain(layer, "SUP_TYPE") if kind == "special_use_permit" else {}
    out = []
    for docket, feats in groups.items():
        a = feats[0]["attributes"]
        dists = [polygon_distance_ft(lon, lat, f.get("geometry", {}).get("rings", [])) for f in feats]
        d_ft, inside = min(dists) if dists else (radius_mi * FT_PER_MI, False)
        inside = any(i for _, i in dists)
        if kind == "rezoning":
            pairs = list(dict.fromkeys(f"{_clean(f['attributes'].get('FROM_ZONE')) or '?'} → {_clean(f['attributes'].get('TO_ZONE')) or '?'}" for f in feats))
            acres = sum(float(f["attributes"].get("ACRES") or 0) for f in feats)
            summary = "Rezoning " + "; ".join(pairs) + (f" ({acres:.2f} acres)" if acres else "")
            status, ordinance, url, address = _clean(a.get("STATUSTYPE")), _clean(a.get("ORDINANCE")), _clean(a.get("ORDHYPERLINK")), None
        elif kind == "special_use_permit":
            t = _clean(a.get("SUP_TYPE"))
            summary = "Special use permit" + (f": {sup_types.get(t, t)}" if t and t not in ("UNK", "None") else "")
            status, ordinance, url, address = _clean(a.get("APPSTATUS")), _clean(a.get("ORDINANCE")), None, _clean(a.get("ADDRESS"))
        else:
            summary = f"Future land use {_clean(a.get('CURRENTLU')) or '?'} → {_clean(a.get('PROPOSEDLU')) or '?'}"
            if _clean(a.get("ZONING_NO")):
                summary += f" (with {_clean(a.get('ZONING_NO'))})"
            status, ordinance, url, address = _clean(a.get("STATUS")), None, None, None
        if url and not url.startswith("https://"):
            url = None
        out.append(AreaCase(
            id=docket, kind=kind, kind_label=KIND_LABEL[kind], year=_year(docket), summary=summary, address=address,
            city_status=status, ordinance_id=ordinance, ordinance_url=url, distance_mi=round(d_ft / FT_PER_MI, 2),
            on_property=inside, source=Source(label=f"City of Atlanta GIS · {label}", url=_record_url(layer, key, docket),
                                              retrieved_at=r["retrieved_at"])))
    return out, r["retrieved_at"]


def _agenda_address(addr: str) -> str:
    """'2400 Leila Lane And 2413 Leila Lane SE' -> '2400 Leila Lane SE' (first parcel, keep the quadrant)."""
    parts = re.split(r"\s+(?:and|&)\s+", addr, flags=re.I)
    first = parts[0]
    if first.strip().isdigit() and len(parts) > 1:  # "2400 and 2413 Leila Lane SE" -> "2400 Leila Lane SE"
        first = first.strip() + " " + re.sub(r"^\d+\s+", "", parts[1])
    quad = re.search(r"\b(NE|NW|SE|SW)\s*$", addr)
    if quad and not re.search(r"\b(NE|NW|SE|SW)\s*$", first):
        first += " " + quad[1]
    return first


SMALL = {"A", "AN", "THE", "FOR", "AND", "OF", "TO", "AT", "IN", "ON", "BY", "OR", "IS", "BE", "AS", "ITS", "FROM"}


def _soften_caps(text: str) -> str:
    """ALL-CAPS agenda text -> readable case; codes (R-4/BL, 16-06A.005(1)(G)) and short acronyms (NPU, ZRB, NE) keep caps."""
    words = [w.lower() if w in SMALL else re.sub(r"\b[A-Z]{4,}\b", lambda m: m[0].lower(), w) for w in text.split()]
    out = " ".join(words)
    return out[:1].upper() + out[1:]


def agenda_cases(lon: float, lat: float, radius_mi: float) -> list[AreaCase]:
    """Items on the loaded committee agendas whose address the City locator places within the radius."""
    snap = agendas.load_snapshot()
    if not snap:
        return []
    from .models import AgendaItem
    now = datetime.now(timezone.utc)
    from concurrent.futures import ThreadPoolExecutor
    items = [AgendaItem(**raw) for raw in snap["items"] if raw.get("property_address")]
    with ThreadPoolExecutor(8) as pool:
        placed = list(pool.map(lambda i: geocode(_agenda_address(i.property_address)), items))
    out = []
    for item, g in zip(items, placed):
        if not g["ok"]:
            continue
        dx, dy = _ft(lon, lat, g["lon"], g["lat"])
        d_mi = math.hypot(dx, dy) / FT_PER_MI
        if d_mi > radius_mi:
            continue
        future = bool(item.meeting.starts_at and datetime.fromisoformat(item.meeting.starts_at) > now)
        zid = item.zoning_case_id
        kind = {"Z": "rezoning", "U": "special_use_permit"}.get((zid or " ")[0], "council_legislation")
        text = item.raw_item_text
        summary = re.sub(r"^(?:[ZUV]-\d{2}-\d{1,3}\s*)?AN? (?:ORDINANCE|RESOLUTION) BY [A-Z ]+?COMMITTEE\s*", "", text, flags=re.I)
        summary = _soften_caps(summary)[:220] + ("…" if len(summary) > 220 else "")
        out.append(AreaCase(
            id=zid or item.legislation_id, kind=kind, kind_label=KIND_LABEL[kind], year=_year(zid or item.legislation_id),
            summary=summary, address=item.property_address, city_status=STATUS_LISTED if future else STATUS_PAST,
            ordinance_id=None, ordinance_url=None, distance_mi=round(d_mi, 2), on_property=d_mi < 0.01,
            upcoming_hearing=item.meeting if future else None, legislation_id=item.legislation_id,
            source=Source(label=f"Atlanta City Council agenda · {item.meeting.committee}", url=item.detail_url or item.meeting.url,
                          retrieved_at=snap["retrieved_at"])))
    return out


# ---- Tavily: official final actions (Extract on the City's PDFs) + local coverage (Search) ----------------------

MAX_FINAL_ACTIONS = 8
REC_VALUE = r"(N/?A\b|[A-Z][a-z/]+(?:\s+(?:conditional|conditionally|with conditions|of conditions|deferral|as amended))*)"
REC_RE = {k: re.compile(rf"{label} Recommendation\s+{REC_VALUE}") for k, label in
          (("staff", "Staff"), ("npu", "NPU"), ("zrb", "ZRB"))}
RESULT_RE = re.compile(r"(?P<date>\d{2}/\d{2}/\d{4}) Atlanta City Council (?P<action>[A-Z][A-Z ]+?) RESULT: "
                       r"(?P<result>.+?)(?= MOVER:| SECONDER:| AYES:| NAYS:| ABSENT:| AWAY:|$)")
FILED_RE = re.compile(r"Application File Date\s+(\d{1,2}/\d{1,2}/\d{2,4})")
SKIP_NEWS = ["iqm2.com", "atlantaga.gov", "blob.core.windows.net", "facebook.com", "instagram.com", "x.com",
             "twitter.com", "tiktok.com", "youtube.com", "reddit.com"]


class FinalAction(BaseModel):
    """Parsed by us (regex, not Claude) from the City's final-action PDF, which Tavily Extract read."""
    case_id: str
    ordinance_id: str | None
    url: str
    retrieved_at: str
    property_address: str | None
    caption: str | None                # ordinance caption, owner/applicant names removed
    application_filed: str | None      # as printed, e.g. 10/07/2025
    staff_recommendation: str | None
    npu_recommendation: str | None
    zrb_recommendation: str | None
    council_result: str | None         # verbatim, e.g. "ADOPTED AS AMENDED BY CONSENT VOTE [12 TO 0]"
    council_result_date: str | None    # ISO date of that council action
    quote: str | None                  # verbatim excerpt of the PDF containing the council result


class NewsItem(BaseModel):
    id: str                            # N1, N2, ... (the digest may cite it)
    title: str
    url: str
    site: str
    snippet: str | None
    published_date: str | None
    case_ids: list[str]                # nearby cases the article text names (by case number or street address)
    mentions: list[str]                # the exact strings that matched
    retrieved_at: str
    query: str


def parse_final_action(case_id: str, ordinance_id: str | None, url: str, raw: str, retrieved_at: str) -> FinalAction:
    text = " ".join(raw.split())
    cap_end = re.search(r"\bOWNERS?\s*:|\bAPPLICANTS?\s*:|Application File Date", text)
    caption = agendas._clean(text[:cap_end.start()] if cap_end else text[:600])
    caption = re.sub(r"^.*?Page \d+ of \d+\s*", "", caption)[:400] or None
    recs = {k: (m[1].strip() if (m := r.search(text)) else None) for k, r in REC_RE.items()}
    results = list(RESULT_RE.finditer(text))
    last = results[-1] if results else None
    when = None
    if last:
        try:
            when = datetime.strptime(last["date"], "%m/%d/%Y").date().isoformat()
        except ValueError:
            pass
    filed = FILED_RE.search(text)
    return FinalAction(case_id=case_id, ordinance_id=ordinance_id, url=url, retrieved_at=retrieved_at,
                       property_address=agendas._address(caption or ""), caption=caption,
                       application_filed=filed[1] if filed else None, staff_recommendation=recs["staff"],
                       npu_recommendation=recs["npu"], zrb_recommendation=recs["zrb"],
                       council_result=last["result"].strip() if last else None, council_result_date=when,
                       quote=last[0].strip() if last else None)


def final_actions(cases: list[dict]) -> tuple[list[FinalAction], int, bool]:
    """One batched Tavily Extract of the newest decided cases' final-action PDFs. -> (actions, failed, cached)."""
    todo = [c for c in cases if c.get("ordinance_url")][:MAX_FINAL_ACTIONS]
    if not todo:
        return [], {}, True
    r = tavily_client.call("extract", urls=[c["ordinance_url"] for c in todo], extract_depth="basic", format="text")
    by_url = {x["url"]: x for x in r["result"].get("results", [])}
    out = []
    for c in todo:
        x = by_url.get(c["ordinance_url"])
        if x and (x.get("raw_content") or "").strip():
            out.append(parse_final_action(c["id"], c["ordinance_id"], c["ordinance_url"], x["raw_content"], r["retrieved_at"]))
    fetched = len(out)
    out = [a for a in out if a.council_result or a.staff_recommendation or a.npu_recommendation]  # older layouts parse to nothing
    return out, {"not_fetched": len(todo) - fetched, "no_result_parsed": fetched - len(out)}, r["cached"]


def _keys_for(case_id: str, ids: list[str | None], addresses: list[str | None]) -> list[tuple[str, str]]:
    """-> [(case_id, needle)]: docket variants (Z-25-67 / Z-25-067), ordinance ids, 'house-number street-word'."""
    out = []
    for i in ids:
        if not i:
            continue
        out.append((case_id, i.upper()))
        if (z := norm_zoning(i)):
            out += [(case_id, z), (case_id, re.sub(r"-(\d{2})$", r"-0\1", z) if re.search(r"-\d{2}$", z) else z)]
    for a in addresses:
        w = (a or "").upper().split()
        if len(w) >= 2 and w[0].isdigit():
            out.append((case_id, f"{w[0]} {w[1]}"))
    return list(dict.fromkeys(out))


LISTING_RE = re.compile(r"zillow|redfin|realtor\.com|homes\.com|xome|trulia|apartments\.com|loopnet|propertyshark|movoto|"
                        r"compass\.com|estately|rent\.com|maps\.google|google\.com/maps|/homedetails/|/properties/|/property/|/listing")
PLANNING_RE = re.compile(r"REZON|ZONING|SPECIAL USE|PERMIT|NPU|PROPOSAL|PLANNED|DEVELOPMENT|CONSTRUCTION")
SUFFIX_WORDS = {"STREET": "ST", "ROAD": "RD", "AVENUE": "AVE", "DRIVE": "DR", "LANE": "LN", "BOULEVARD": "BLVD",
                "PLACE": "PL", "COURT": "CT", "CIRCLE": "CIR", "PARKWAY": "PKWY", "WAY": "WAY", "TERRACE": "TER"}


def _street(addr: str | None) -> str | None:
    """'78 Howard Street And 88 Howard Street NE' -> 'Howard Street NE' (first parcel, no house number)."""
    first = _agenda_address(addr or "")
    m = re.match(r"\d+\s+(.+)$", first.strip())
    return m[1] if m else None


def _street_keys(addr: str | None) -> list[str]:
    """'Howard Street NE' -> ['HOWARD STREET', 'HOWARD ST']: weak keys, only valid for that case's own search."""
    w = (_street(addr) or "").upper().split()
    for i, x in enumerate(w):
        if x in SUFFIX_WORDS or x in SUFFIX_WORDS.values():
            name = " ".join(w[:i])
            full = next((k for k, v in SUFFIX_WORDS.items() if x in (k, v)), x)
            return [f"{name} {full}", f"{name} {SUFFIX_WORDS[full]}"] if name else []
    return []


def local_coverage(area: dict, actions: list[FinalAction]) -> tuple[list[NewsItem], int]:
    """Tavily Search for local reporting, one search per case (upcoming first, then decided cases where the NPU and the
    final result differ, then the newest decided). A page is kept if it names a nearby case number / ordinance /
    house-number address (strong), or, for the case its own search was about, that case's street on a non-government
    web page that also says Atlanta and zoning (weak)."""
    from concurrent.futures import ThreadPoolExecutor
    act = {a.case_id: a for a in actions}
    strong = []
    for c in area["upcoming"] + area["cases"]:
        a = act.get(c["id"])
        strong += _keys_for(c["id"], [c["id"], c.get("legislation_id"), c.get("ordinance_id")],
                            [c.get("address"), a and a.property_address])
    here = [c["id"] for c in area["upcoming"] + area["cases"] if c["on_property"]]
    m = (area["matched_address"] or "").split(",")[0]
    strong += [(cid, k) for cid in here for _, k in _keys_for("", [], [m])]

    def contested(a: FinalAction) -> bool:
        return bool(a.npu_recommendation and a.council_result and
                    a.npu_recommendation.lower().startswith("den") != ("DENIED" in a.council_result))
    plans = [(u["id"], u.get("address")) for u in area["upcoming"] if u.get("address")][:2]
    decided = sorted([a for a in actions if a.property_address], key=lambda a: (not contested(a), -(a.council_result_date or "0")[:4].isdigit()))
    plans += [(a.case_id, a.property_address) for a in decided][: 4 - len(plans)]
    # Then the newest cases that carry their own address (special use permits), e.g. downtown where rezonings are rare.
    plans += [(c["id"], c["address"]) for c in area["cases"] if c.get("address") and c["id"] not in dict(plans)][: max(0, 4 - len(plans))]
    what = {c["id"]: (c["summary"].split(": ", 1)[1] if ": " in c["summary"] else c["kind_label"]).lower()
            for c in area["upcoming"] + area["cases"]}
    queries = []
    for cid, addr in plans:
        z = norm_zoning(cid) or cid
        topic = "rezoning" if what.get(cid, "").startswith("rezoning") or cid.startswith("Z") else what.get(cid, "zoning")
        queries.append((cid, f"{z} {_street(addr) or addr} Atlanta {topic}"))

    def one(job):
        cid, q = job
        return cid, q, tavily_client.call("search", query=q, search_depth="basic", max_results=6, include_raw_content=True,
                                          exclude_domains=SKIP_NEWS, include_favicon=False)
    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(one, queries))
    addr_of = dict(plans)
    news, seen = [], set()
    for cid, q, r in answers:
        for x in r["result"].get("results", []):
            url = x.get("url") or ""
            host = urllib.parse.urlparse(url).netloc.lower()
            title_key = " ".join((x.get("title") or "").lower().split())
            if url in seen or title_key in seen or any(d in url for d in SKIP_NEWS) or LISTING_RE.search(url) \
                    or host.startswith(("stage.", "staging.")) or ".stage." in host:
                continue
            webpage = not url.lower().split("?")[0].endswith(".pdf") and not re.search(r"\.(gov|mil)(/|$)", host + "/")
            text = " ".join(f"{x.get('title', '')} {x.get('content', '')} {x.get('raw_content') or ''}".upper().split())
            if "ATLANTA" not in text:
                continue
            hits = [(c, k) for c, k in strong if re.search(rf"(?<![\w-]){re.escape(k)}(?![\w-])", text)]
            if hits and not any("-" in k for _, k in hits) and not (webpage and PLANNING_RE.search(text)):
                hits = []  # an address alone (e.g. "201 WASHINGTON" in a contractor list) is not enough
            if not hits and webpage and re.search(r"REZON|ZONING", text):
                hits = [(cid, k) for k in _street_keys(addr_of.get(cid)) if re.search(rf"(?<![\w-]){re.escape(k)}(?![\w-])", text)][:1]
            if not hits:
                continue
            seen.update({url, title_key})
            news.append(NewsItem(id=f"N{len(news) + 1}", title=(x.get("title") or url)[:200], url=url,
                                 site=urllib.parse.urlparse(url).netloc.removeprefix("www."),
                                 snippet=" ".join((x.get("content") or "").split())[:300] or None,
                                 published_date=x.get("published_date"),
                                 case_ids=list(dict.fromkeys(c for c, _ in hits if c)),
                                 mentions=list(dict.fromkeys(k for _, k in hits))[:5],
                                 retrieved_at=r["retrieved_at"], query=q))
    return news[:8], len(queries)


# ---- Claude digest --------------------------------------------------------------------------------------------

DIGEST_SYSTEM = """You summarise official City of Atlanta zoning records near one address for a resident.
Rules:
- Use only the supplied records. Every point cites the case ids it is based on (exact ids from the data).
- Neutral and factual. No predictions, no property-value or neighbourhood-change claims, no guesses about intent.
- City status labels are recorded labels: say "marked Complete in the City's GIS", not "approved", unless the label says Approved.
- A listed hearing is a scheduled committee consideration, not a decision.
- Never include people's names. Never include URLs.
- Do not state hearing dates, times or rooms: the page shows them from the official record. Say "an upcoming committee hearing".
- Plain language; explain zoning codes only in general terms (e.g. "a planned development district").
- final_actions are parsed from the City's own final-action records: you may state the council result and vote as
  printed (e.g. "adopted as amended, 12 to 0") and the staff / NPU / ZRB recommendations, citing the case id.
- local_coverage is press or community reporting, not official. Attribute it to the outlet by name and cite its id
  (N1, ...) together with the case id it is about. Say only what its title/snippet says."""


def draft_digest(area: dict) -> AreaDigest:
    data = {k: area[k] for k in ("matched_address", "npu", "council_district", "radius_mi", "since_year")}
    data["upcoming"] = [{k: c[k] for k in ("id", "kind_label", "summary", "address", "distance_mi", "on_property", "upcoming_hearing")}
                        for c in area["upcoming"]]
    data["history"] = [{k: c[k] for k in ("id", "kind_label", "year", "summary", "city_status", "distance_mi", "on_property")}
                       for c in area["cases"][:40]]
    data["final_actions"] = [{k: a[k] for k in ("case_id", "property_address", "staff_recommendation", "npu_recommendation",
                                                "zrb_recommendation", "council_result", "council_result_date")}
                             for a in area.get("decisions", [])]
    data["local_coverage"] = [{k: n[k] for k in ("id", "site", "title", "snippet", "published_date", "case_ids")}
                              for n in area.get("news", [])]
    content = [{"type": "text", "text": "<area_records>\n" + json.dumps(data, ensure_ascii=False, default=str, indent=1)
                + "\n</area_records>\nReturn: headline (one sentence on what has been happening near this address), "
                  "points (3 to 5, upcoming hearings first, then what was decided nearby and how (council results, "
                  "where the NPU and the council differed), then patterns, then what local coverage reported), questions_to_ask (2 to 3 neutral questions a resident could bring to their NPU)."}]
    return claude._parse(system=DIGEST_SYSTEM, content=content, output_format=AreaDigest, effort="low")


ID_RE = re.compile(r"\b(?:[ZUV]-\d{2}-\d{2,3}|\d{2}-[ORC]-\d{4}|CDP-\d{2}-\d{2,3})\b", re.I)


MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE_RE = re.compile(rf"\b({MONTHS})\s+(\d{{1,2}})\b|\b\d{{1,2}}:\d{{2}}\s*[AP]\.?M\.?|\b\d{{1,2}}\s*[AP]\.?M\.?\b", re.I)


def check_digest(d: AreaDigest, known: set[str], hearing_days: set[str] = frozenset()) -> tuple[dict | None, list[str]]:
    """Drop text that cites unknown ids, names ids not in the data, has URLs, or states a time / a date that is not a
    listed hearing day (hearing details come only from the parsed agenda). -> (digest, fixes)."""
    def nid(x: str) -> str:
        return norm_zoning(x) or x.upper()
    fixes, norm = [], {nid(k) for k in known}
    def ok_dates(t: str) -> bool:
        for m in DATE_RE.finditer(t):
            if not m[1] or f"{m[1].lower()} {int(m[2])}" not in hearing_days:
                return False
        return True
    def ok_text(t: str) -> bool:
        return all(nid(m) in norm for m in ID_RE.findall(t)) and "http" not in t.lower() and ok_dates(t)
    points = []
    for p in d.points:
        ids = [i for i in p.case_ids if nid(i) in norm]
        if not ids or not ok_text(p.text):
            fixes.append(f"dropped point: {p.text[:60]}")
            continue
        points.append({"text": p.text, "case_ids": ids})
    if not points:
        return None, fixes + ["no verifiable points"]
    headline = d.headline if ok_text(d.headline) else None
    if headline is None:
        fixes.append("headline removed")
    qs = [q for q in d.questions_to_ask if ok_text(q)][:3]
    return {"headline": headline, "points": points, "questions_to_ask": qs}, fixes


# ---- the workflow ---------------------------------------------------------------------------------------------

def _step(steps, label, ok=True, detail="", t0=None):
    steps.append({"label": label, "ok": ok, "detail": detail, "ms": int((time.time() - t0) * 1000) if t0 else None})


def _run(address: str, radius_mi: float, years: int, use_claude: bool) -> dict:
    steps: list[dict] = []
    t0 = time.time()
    g = geocode(_agenda_address(address))  # "2400 and 2413 Leila Lane SE" -> first parcel
    area = {"query": address, "match_status": "ok", "radius_mi": radius_mi, "matched_address": g["matched_address"],
            "location": None, "geocode_score": g["score"], "npu": None, "council_district": None,
            "since_year": None, "upcoming": [], "cases": [], "older_count": 0, "counts": {}, "digest": None,
            "candidates": [], "sources": [], "input_request": None, "decisions": [], "news": []}
    if not g["ok"]:
        area["match_status"], area["matched_address"] = "needs_input", None
        area["candidates"] = g["candidates"]
        area["input_request"] = ("The City's address locator couldn't place that address confidently. Type a house number, "
                                 "street and quadrant (for example 222 Kirkwood Rd NE).")
        _step(steps, "Address not found", False, f"best score {g['score']}" if g["score"] else "no candidates", t0)
        return {"stages": steps, "area": area}
    lon, lat = g["lon"], g["lat"]
    area["location"] = {"lon": round(lon, 6), "lat": round(lat, 6)}
    area["sources"].append({"label": "City of Atlanta address locator", "url": LOCATOR.rsplit("/", 1)[0], "retrieved_at": g["retrieved_at"]})
    area.update(boundaries(lon, lat))
    _step(steps, "Address placed", True, f"{g['matched_address']} · NPU {area['npu'] or '?'} · District {area['council_district'] or '?'}", t0)

    t0 = time.time()
    cases, counts = [], {}
    for kind in LAYERS:
        found, retrieved = layer_cases(kind, lon, lat, radius_mi)
        counts[kind] = len(found)
        cases += found
        area["sources"].append({"label": f"City of Atlanta GIS · {LAYERS[kind][0]}", "url": GIS + LAYERS[kind][1], "retrieved_at": retrieved})
    _step(steps, "City zoning records searched", True,
          f"{sum(counts.values())} case(s) within {radius_mi:g} mi · " + ", ".join(f"{v} {KIND_LABEL[k].lower()}" for k, v in counts.items()), t0)

    t0 = time.time()
    upcoming = agenda_cases(lon, lat, radius_mi)
    snap = agendas.load_snapshot() or {}
    # A GIS case that is also on a loaded agenda carries the hearing (joined by normalised docket number).
    by_id = {norm_zoning(u.id): u for u in upcoming if norm_zoning(u.id)}
    kept = []
    for c in cases:
        u = by_id.get(norm_zoning(c.id))
        if u:  # same case: show it once, under upcoming, with the City's zoning-change summary
            u.summary, u.on_property = f"{c.summary}. Agenda: {u.summary}", u.on_property or c.on_property
            u.distance_mi = min(u.distance_mi, c.distance_mi)
        else:
            kept.append(c)
    cases = kept
    _step(steps, "Upcoming hearings checked", True, f"{len(upcoming)} nearby item(s) on the {len(snap.get('meetings', []))} loaded committee agendas", t0)

    since = datetime.now().year - years + 1 if years else None
    recent = [c for c in cases if since is None or (c.year or 0) >= since]
    area["older_count"] = len(cases) - len(recent)
    recent.sort(key=lambda c: (-(c.year or 0), c.distance_mi))
    area.update(since_year=since, upcoming=[u.model_dump() for u in sorted(upcoming, key=lambda u: u.distance_mi)],
                cases=[c.model_dump() for c in recent], counts={**counts, "upcoming": len(upcoming)})
    if snap:
        area["sources"].append({"label": "Atlanta City Council committee agendas (IQM2)", "url": agendas.CALENDAR_URL,
                                "retrieved_at": snap.get("retrieved_at")})

    try:  # Tavily Extract: what the council actually decided (official PDFs). Optional: never blocks the list.
        t0 = time.time()
        actions, failed, cached = final_actions(area["cases"])
        area["decisions"] = [a.model_dump() for a in actions]
        for c in area["cases"]:
            a = next((a for a in actions if a.case_id == c["id"]), None)
            if a and not c["address"] and a.property_address:
                c["address"] = a.property_address
        if actions:
            area["sources"].append({"label": "City final-action PDFs, read with Tavily Extract", "url": actions[0].url.rsplit("/", 1)[0] + "/",
                                    "retrieved_at": actions[0].retrieved_at})
        _step(steps, "Final actions read (Tavily Extract)", True, f"{len(actions)} City PDF(s) parsed"
              + "".join(f" · {v} {k.replace('_', ' ')}" for k, v in failed.items() if v) + (" · cached" if cached else ""), t0)
    except Exception as exc:
        actions = []
        _step(steps, "Final actions unavailable", False, type(exc).__name__)
    try:  # Tavily Search: local coverage that names these cases. Optional.
        t0 = time.time()
        news, nq = local_coverage(area, actions)
        area["news"] = [n.model_dump() for n in news]
        _step(steps, "Local coverage searched (Tavily Search)", True, f"{len(news)} article(s) name a nearby case · {nq} searches", t0)
    except Exception as exc:
        _step(steps, "Local coverage unavailable", False, type(exc).__name__)

    if use_claude and (recent or upcoming):
        try:
            t0 = time.time()
            known = {c["id"] for c in area["cases"] + area["upcoming"]} | {c["legislation_id"] for c in area["upcoming"] if c["legislation_id"]}
            known |= {c["ordinance_id"] for c in area["cases"] if c.get("ordinance_id")} | {n["id"] for n in area["news"]}
            days = {datetime.fromisoformat(u["upcoming_hearing"]["starts_at"]).strftime("%B %-d").lower()
                    for u in area["upcoming"] if u.get("upcoming_hearing") and u["upcoming_hearing"].get("starts_at")}
            days |= {datetime.fromisoformat(a["council_result_date"]).strftime("%B %-d").lower()
                     for a in area["decisions"] if a.get("council_result_date")}
            digest, fixes = check_digest(draft_digest(area), known, days)
            area["digest"] = digest
            _step(steps, "Neighbourhood digest ready" if digest else "Digest withheld", bool(digest),
                  (f"{len(digest['points'])} cited point(s)" if digest else "") + (" · " + "; ".join(fixes) if fixes else " · all checks passed"), t0)
        except Exception as exc:  # the record list stands on its own
            _step(steps, "Digest unavailable", False, type(exc).__name__)
    return {"stages": steps, "area": area}


def run(address: str, radius_mi: float = 0.5, years: int = 10, use_claude: bool = True, fresh: bool = False) -> dict:
    """Result-cached like pipeline.run (RESULT_CACHE on/off/only); replays are labelled."""
    mode = "off" if fresh else os.getenv("RESULT_CACHE", "on").lower()
    key = hashlib.sha256(f"area|v{AREA_VERSION}|{claude.MODEL}|{radius_mi}|{years}|{use_claude}|{' '.join(address.upper().split())}".encode()).hexdigest()[:32]
    path = RESULT_DIR / f"area-{key}.json"
    if mode != "off" and path.exists():
        saved = json.loads(path.read_text())
        out = saved["output"]
        out["area"]["result_cached"], out["area"]["result_generated_at"] = True, saved["generated_at"]
        out["stages"] = [{"label": "Replayed saved result", "ok": True, "detail": f"generated {saved['generated_at']}", "ms": None}] + out["stages"]
        return out
    if mode == "only":
        raise pipeline.ResultCacheMiss("RESULT_CACHE=only and this address has no saved area result")
    out = _run(address, radius_mi, years, use_claude)
    out["area"]["result_cached"], out["area"]["result_generated_at"] = False, None
    complete = out["area"]["match_status"] == "ok" and not any("unavailable" in s["label"] or "withheld" in s["label"] for s in out["stages"])
    if use_claude and complete:
        RESULT_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                    "input": {"address": address, "radius_mi": radius_mi, "years": years}, "output": out}))
    return out


router = APIRouter()


@router.post("/api/area")
def area_endpoint(text: str = Form(""), radius_mi: float = Form(0.5), years: int = Form(10)):
    if not text.strip():
        raise HTTPException(400, "Enter a street address")
    radius_mi = min(max(radius_mi, 0.1), 1.0)
    years = min(max(years, 0), 30)
    try:
        out = run(text.strip(), radius_mi, years)
    except (tavily_client.CacheMiss, pipeline.ResultCacheMiss) as exc:
        raise HTTPException(503, f"Offline replay has no saved result for this input: {exc}")
    out["area"]["source_mode"] = "cache" if _mode() == "only" else "live"
    return out
