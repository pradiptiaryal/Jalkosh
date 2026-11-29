
import json
import math
import os
import ssl
import time
import urllib.parse
import urllib.request

ENDPOINTS = ["https://overpass-api.de/api/interpreter",
             "https://overpass.private.coffee/api/interpreter",
             "https://overpass.kumi.systems/api/interpreter"]
try:  # certifi has a fresher certificate list than some Windows installs (pip install certifi)
    import certifi
    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CTX = ssl.create_default_context()
LAT0, LNG0 = 27.7, 85.32
KX = 111_320 * math.cos(math.radians(LAT0))  # metres per degree longitude here
KY = 110_540                                  # metres per degree latitude
MIN_M2 = 200          # ignore tiny scraps of open space
DRAIN_NEAR_M = 150    # a drain or stream this close to an open space can feed it
QUERY = """[out:json][timeout:180];
(
  way["leisure"~"^(park|playground|pitch|garden|recreation_ground|common)$"]({b});
  way["landuse"~"^(grass|meadow|recreation_ground|village_green|greenfield)$"]({b});
  way["amenity"~"^(school|college|university|place_of_worship)$"]({b});
  nwr["natural"="water"]({b});
  nwr["water"~"^(pond|reservoir|lake)$"]({b});
  node["man_made"="water_well"]({b});
  node["amenity"~"^(fountain|water_point)$"]({b});
  nwr["name"~"hiti|dhara|pokhari|kunda",i]({b});
  way["waterway"~"^(drain|ditch|stream|canal|river)$"]({b});
);
out geom;"""


# ---------- geometry helpers (flat projection is fine at valley scale) ----------
def proj(lng, lat):
    return (lng - LNG0) * KX, (lat - LAT0) * KY


def area_centroid(pts):
    """Shoelace area (m2) and centroid (lng, lat) of a ring of (lng, lat) points."""
    xy = [proj(*p) for p in pts]
    a = cx = cy = 0.0
    for (x1, y1), (x2, y2) in zip(xy, xy[1:] + xy[:1]):
        c = x1 * y2 - x2 * y1
        a += c
        cx += (x1 + x2) * c
        cy += (y1 + y2) * c
    if abs(a) < 1e-9:
        return 0, pts[0][0], pts[0][1]
    return abs(a) / 2, (cx / (3 * a)) / KX + LNG0, (cy / (3 * a)) / KY + LAT0


def inside(lng, lat, ring):
    ins, j = False, len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > lat) != (yj > lat) and lng < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            ins = not ins
        j = i
    return ins


def dist_to_line_m(p, line):
    """Shortest distance in metres from point p (lng, lat) to a polyline of (lng, lat)."""
    px, py = proj(*p)
    best = float("inf")
    for (a, b) in zip(line, line[1:]):
        ax, ay = proj(*a)
        bx, by = proj(*b)
        dx, dy = bx - ax, by - ay
        t = 0 if dx == dy == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(px - ax - t * dx, py - ay - t * dy))
    return best


def thin(line, step_m=40):
    """Drop points closer than step_m to the last kept one, so the map file stays small."""
    out = [line[0]]
    for p in line[1:-1]:
        x0, y0 = proj(*out[-1])
        x1, y1 = proj(*p)
        if math.hypot(x1 - x0, y1 - y0) >= step_m:
            out.append(p)
    out.append(line[-1])
    return [[round(lng, 5), round(lat, 5)] for lng, lat in out]


# ---------- what to build where ----------
def suggest(kind, m2, near_drain):
    """Suggested structure and a one-line reason for an open space."""
    if m2 >= 5000:
        return ("Recharge pond / retention basin",
                "Big enough to hold monsoon runoff and let it soak in slowly.")
    if kind in ("school", "college", "university", "place_of_worship"):
        return ("Rooftop harvesting + recharge pits",
                "Large roofs and a courtyard: pipe roof water into pits in the grounds.")
    if m2 >= 1000 or near_drain:
        return ("Infiltration trench + recharge pits",
                "Room for a trench along the edge that catches water running off the street."
                if near_drain else "Room for a row of pits or a trench along the edge.")
    return ("Recharge pit", "A small pit with a silt trap fits here.")


def water_info(tags):
    """Classify a water point and say what could be done with it."""
    name = (tags.get("name") or tags.get("name:en") or "").lower()
    if tags.get("man_made") == "water_well":
        return "Well", "Recharge well: route filtered roof water into it."
    if "hiti" in name or "dhara" in name or tags.get("amenity") == "fountain":
        return "Stone spout (hiti)", "Protect its source: add recharge pits uphill of it."
    if tags.get("natural") == "water" or tags.get("water") or "pokhari" in name or "kunda" in name:
        return "Pond (pokhari)", "Revive it: clear silt, add an inlet from nearby drains."
    return "Water point", "Check on site whether it can take recharge water."


def priority(m2, near_drain, area_score):
    pts = (2 if m2 >= 5000 else 1 if m2 >= 1000 else 0) + (1 if near_drain else 0) \
        + (2 if area_score >= 60 else 1 if area_score >= 45 else 0)
    return "high" if pts >= 4 else "medium" if pts >= 2 else "low"


# ---------- data loading ----------
def load_js(path):
    t = open(path, encoding="utf-8").read()
    return json.loads(t[t.index("=") + 1:].rstrip().rstrip(";"))


def outer_rings(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"][0]]
    if geom["type"] == "MultiPolygon":
        return [poly[0] for poly in geom["coordinates"]]
    return []


def query(bbox):
    body = urllib.parse.urlencode({"data": QUERY.format(b=bbox)}).encode()
    for attempt in range(4):
        for url in ENDPOINTS:
            try:
                req = urllib.request.Request(url, data=body, headers={"User-Agent": "jalkosh-student-project"})
                return json.load(urllib.request.urlopen(req, timeout=240, context=SSL_CTX))["elements"]
            except Exception as err:
                print(f"   retry, {url.split('/')[2]} failed: {err}")
        time.sleep(5 * (attempt + 1))
    raise SystemExit("Could not reach OpenStreetMap. Check your internet and try again.")


# Optional: a file you downloaded yourself from overpass-turbo (raw OSM data or GeoJSON both work)
RAW_FILES = ["data/osm_raw.json", "data/osm_raw.geojson", "data/export.geojson", "data/export.json"]


def from_geojson(data):
    """Turn an overpass-turbo GeoJSON export into the same shape as raw Overpass data."""
    out = []
    for i, f in enumerate(data.get("features", [])):
        p, g = f.get("properties") or {}, f.get("geometry") or {}
        ref = str(p.get("@id") or p.get("id") or f.get("id") or f"x/{i}")
        typ, _, num = ref.partition("/")
        tags = dict(p.get("tags") or {k: v for k, v in p.items() if not k.startswith("@") and k != "id"})
        el = {"type": typ if typ in ("node", "way", "relation") else "way",
              "id": int(num) if num.isdigit() else i, "tags": tags}
        if g.get("type") == "Point":
            el.update(type="node", lon=g["coordinates"][0], lat=g["coordinates"][1])
        elif g.get("type") in ("LineString", "Polygon"):
            line = g["coordinates"] if g["type"] == "LineString" else g["coordinates"][0]
            el["geometry"] = [{"lon": c[0], "lat": c[1]} for c in line]
            if el["type"] == "relation":
                el["type"] = "way"
        elif g.get("type") in ("MultiPolygon", "MultiLineString"):
            pts = [c for part in g["coordinates"] for ring in (part if g["type"] == "MultiPolygon" else [part]) for c in ring]
            el.update(type="relation", bounds={"minlon": min(c[0] for c in pts), "minlat": min(c[1] for c in pts),
                                               "maxlon": max(c[0] for c in pts), "maxlat": max(c[1] for c in pts)})
        else:
            continue
        out.append(el)
    return out
CACHE_DIR = "data/osm_cache"     # each downloaded piece is saved here, so a stopped run resumes
TILES = 2                        # the valley is split into TILES x TILES pieces


def ebox(e):
    """(min lng, min lat, max lng, max lat) of an OpenStreetMap element."""
    if "lat" in e:
        return e["lon"], e["lat"], e["lon"], e["lat"]
    if "bounds" in e:
        b = e["bounds"]
        return b["minlon"], b["minlat"], b["maxlon"], b["maxlat"]
    g = e.get("geometry") or [{"lon": 0, "lat": 0}]
    return (min(p["lon"] for p in g), min(p["lat"] for p in g),
            max(p["lon"] for p in g), max(p["lat"] for p in g))


def overlaps(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def download_all(feats, fetch):
    """All OpenStreetMap features for the whole study area, in a few big requests."""
    for path in RAW_FILES:
        if os.path.exists(path):
            print(f"Using {path} (delete it to download fresh data)")
            data = json.load(open(path, encoding="utf-8"))
            return data["elements"] if "elements" in data else from_geojson(data)
    pts = [p for f in feats for r in outer_rings(f["geometry"]) for p in r]
    w, s_, e, n = (min(p[0] for p in pts), min(p[1] for p in pts),
                   max(p[0] for p in pts), max(p[1] for p in pts))
    os.makedirs(CACHE_DIR, exist_ok=True)
    out, total = {}, TILES * TILES
    for i in range(TILES):
        for j in range(TILES):
            k = i * TILES + j + 1
            path = f"{CACHE_DIR}/piece_{k}_of_{total}.json"
            if os.path.exists(path):
                print(f"Piece {k}/{total}: already downloaded")
                els = json.load(open(path, encoding="utf-8"))
            else:
                x0, x1 = w + (e - w) * i / TILES, w + (e - w) * (i + 1) / TILES
                y0, y1 = s_ + (n - s_) * j / TILES, s_ + (n - s_) * (j + 1) / TILES
                print(f"Piece {k}/{total}: downloading (can take a minute or two)...")
                els = fetch(f"{y0},{x0},{y1},{x1}")
                json.dump(els, open(path, "w", encoding="utf-8"))
                print(f"Piece {k}/{total}: {len(els):,} features saved")
            for el in els:
                out[(el["type"], el["id"])] = el  # pieces overlap at the edges; keep one copy
    return list(out.values())


def main(fetch=query):
    feats = [f for f in load_js("data/wards.js")["features"] if outer_rings(f["geometry"])]
    scores = {}
    if os.path.exists("data/areas.js"):
        scores = {a["name"]: a["score"] for a in load_js("data/areas.js")}
    everything = download_all(feats, fetch)
    print(f"Got {len(everything):,} OpenStreetMap features. Sorting them into areas...")
    seen = set()
    opens, waters, drains = [], [], []
    for n, f in enumerate(feats, 1):
        name = f["properties"]["name"]
        rings = outer_rings(f["geometry"])
        allpts = [p for r in rings for p in r]
        lngs, lats = [p[0] for p in allpts], [p[1] for p in allpts]
        box = (min(lngs), min(lats), max(lngs), max(lats))
        elements = [e for e in everything if overlaps(ebox(e), box)]
        in_area = lambda lng, lat: any(inside(lng, lat, r) for r in rings)

        # drains first, so open spaces can check whether one passes nearby
        local_drains = []
        for e in elements:
            t = e.get("tags", {})
            if e["type"] != "way" or "waterway" not in t:
                continue
            line = [(g["lon"], g["lat"]) for g in e.get("geometry", [])]
            if len(line) < 2:
                continue
            local_drains.append(line)
            key = ("w", e["id"])
            if key not in seen and any(in_area(*p) for p in line):
                seen.add(key)
                drains.append({"kind": t["waterway"], "name": t.get("name", ""), "line": thin(line)})

        c_open = c_water = 0
        for e in elements:
            t = e.get("tags", {})
            key = (e["type"][0], e["id"])
            if key in seen or "waterway" in t:
                continue
            is_water = (t.get("natural") == "water" or "water" in t or t.get("man_made") == "water_well"
                        or t.get("amenity") in ("fountain", "water_point")
                        or any(w in (t.get("name") or "").lower() for w in ("hiti", "dhara", "pokhari", "kunda")))
            # point position (and size for polygons)
            if e["type"] == "node":
                m2, lng, lat = 0, e["lon"], e["lat"]
            elif e["type"] == "way":
                pts = [(g["lon"], g["lat"]) for g in e.get("geometry", [])]
                if len(pts) < 4:
                    continue
                m2, lng, lat = area_centroid(pts)
            elif e["type"] == "relation" and "bounds" in e:  # large ponds mapped as relations
                b = e["bounds"]
                m2, lng, lat = 0, (b["minlon"] + b["maxlon"]) / 2, (b["minlat"] + b["maxlat"]) / 2
            else:
                continue
            if not in_area(lng, lat):
                continue
            seen.add(key)
            label = t.get("name") or t.get("name:en") or ""
            if is_water:
                kind, action = water_info(t)
                waters.append({"area": name, "name": label, "kind": kind, "action": action,
                               "lat": round(lat, 6), "lng": round(lng, 6), "m2": round(m2)})
                c_water += 1
                continue
            if m2 < MIN_M2:
                continue
            kind = t.get("leisure") or t.get("landuse") or t.get("amenity")
            near_drain = any(dist_to_line_m((lng, lat), d) <= DRAIN_NEAR_M + math.sqrt(m2) / 2
                             for d in local_drains)
            build, why = suggest(kind, m2, near_drain)
            opens.append({"area": name, "name": label, "type": kind, "lat": round(lat, 6), "lng": round(lng, 6),
                          "m2": round(m2), "near_drain": near_drain, "build": build, "why": why,
                          "priority": priority(m2, near_drain, scores.get(name, 50))})
            c_open += 1
        print(f"[{n}/{len(feats)}] {name}: {c_open} open spaces, {c_water} water points, "
              f"{len(local_drains)} drains/streams nearby")
    rank = {"high": 0, "medium": 1, "low": 2}
    opens.sort(key=lambda s: (s["area"], rank[s["priority"]], -s["m2"]))
    with open("data/spots.js", "w", encoding="utf-8") as out:
        out.write("window.JALKOSH_SPOTS = " + json.dumps(
            {"open": opens, "water": waters, "drains": drains}, ensure_ascii=False, separators=(",", ":")) + ";\n")
    print(f"Wrote data/spots.js: {len(opens)} open spaces, {len(waters)} water points, {len(drains)} drains/streams")


if __name__ == "__main__":
    main()
