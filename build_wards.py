import csv
import glob
import json
import math
import os

LAT0, LNG0 = 27.7, 85.32
KX = 111_320 * math.cos(math.radians(LAT0))  # metres per degree longitude here
KY = 110_540                                  # metres per degree latitude
# Edge neighbourhoods we decided to leave out; they are not used as donors.
SKIP_DONORS = {"Tokha", "Budhanilkantha", "Gokarneshwor"}
# Outer areas (whole municipalities just outside the valley core). One polygon each.
OUTER_FILE = "data/outer_areas.geojson"


def proj(lng, lat):
    return (lng - LNG0) * KX, (lat - LAT0) * KY


def unproj(x, y):
    return x / KX + LNG0, y / KY + LAT0


def ring_area_centroid(ring):
    pts = [proj(lng, lat) for lng, lat in ring]
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        cr = x0 * y1 - x1 * y0
        a += cr
        cx += (x0 + x1) * cr
        cy += (y0 + y1) * cr
    a /= 2
    return a, cx / (6 * a), cy / (6 * a)


def polygon_area_centroid(rings):
    a, cx, cy = ring_area_centroid(rings[0])
    sa, sx, sy = abs(a), cx * abs(a), cy * abs(a)
    for hole in rings[1:]:
        ha, hx, hy = ring_area_centroid(hole)
        sa -= abs(ha)
        sx -= hx * abs(ha)
        sy -= hy * abs(ha)
    return sa, sx / sa, sy / sa


def main():
    all_donors = list(csv.DictReader(open("data/areas_raw_neighbourhoods.csv", newline="", encoding="utf-8")))
    donors = [r for r in all_donors if r["name"] not in SKIP_DONORS]  # used by the valley wards
    wards = []
    for path in sorted(glob.glob("data/*_wards.geojson")):
        for f in json.load(open(path, encoding="utf-8"))["features"]:
            if "ward" not in f["properties"]:  # skips same-named places elsewhere (e.g. Lalitpur in India)
                continue
            city =f["properties"]["name"].split("-")[0].strip()   # "Kathmandu-17" -> "Kathmandu"
            wards.append((city, int(f["properties"]["ward"]), f))
    wards.sort(key=lambda w: (w[0], w[1]))
    # (name, feature, donor list) for every area: wards first, then outer municipalities
    items = [(f"{city} Ward {n}", f, donors) for city, n, f in wards]
    if os.path.exists(OUTER_FILE):
        for f in json.load(open(OUTER_FILE, encoding="utf-8"))["features"]:
            p = f["properties"]
            if f["geometry"]["type"] != "Polygon" or "name:en" not in p:  # skip stray points
                continue
            items.append((p["name:en"], f, all_donors))  # outer areas may use every donor
    rows, feats = [], []
    for name, f, pool in items:
        area_m2, cx, cy = polygon_area_centroid(f["geometry"]["coordinates"])
        lng, lat = unproj(cx, cy)
        near = min(pool, key=lambda d: math.hypot(*[a - b for a, b in zip(proj(float(d["lng"]), float(d["lat"])), (cx, cy))]))
        rows.append({
            "name": name, "near": near["name"],
            "lat": round(lat, 5), "lng": round(lng, 5),
            "soil_perm": near["soil_perm"], "slope_pct": near["slope_pct"],
            "concrete_pct": near["concrete_pct"], "rainfall_mm": near["rainfall_mm"],
            "dist_water_m": near["dist_water_m"],
            "area_ha": round(area_m2 / 10_000, 1), "flood_prone": near["flood_prone"],
        })
        feats.append({"type": "Feature", "properties": {"name": name},
                      "geometry": f["geometry"]})
    with open("data/areas_raw.csv", "w", newline="", encoding="utf-8") as out:
        w = csv.DictWriter(out, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open("data/wards.js", "w", encoding="utf-8") as out:
        out.write("window.JALKOSH_WARDS = " + json.dumps(
            {"type": "FeatureCollection", "features": feats}, separators=(",", ":")) + ";\n")
    print(f"{len(rows)} wards written. Total area {sum(r['area_ha'] for r in rows):,.0f} ha")
    for r in rows:
        print(f'{r["name"]:<9} {r["area_ha"]:>8} ha  near {r["near"]}')


if __name__ == "__main__":
    main()