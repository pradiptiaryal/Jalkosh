import csv
import json
import math
import urllib.request

STEP = 0.005  # in degrees roughly 500 m
API = "https://api.open-meteo.com/v1/elevation"


def fetch_elevations(points):
    """points: list of (lat, lng). Returns list of elevations in metres."""
    out = []
    for i in range(0, len(points), 100):  # API takes up to 100 points per call
        chunk = points[i:i + 100]
        url = (f"{API}?latitude={','.join(str(p[0]) for p in chunk)}"
               f"&longitude={','.join(str(p[1]) for p in chunk)}")
        with urllib.request.urlopen(url, timeout=30) as r:
            out += json.load(r)["elevation"]
    return out


def slope_percent(lat, e, w, n, s):
    dx = 2 * STEP * 111_320 * math.cos(math.radians(lat))  # metres east-west
    dy = 2 * STEP * 110_540                                # metres north-south
    dzdx, dzdy = (e - w) / dx, (n - s) / dy
    return round(math.hypot(dzdx, dzdy) * 100, 1)


def main():
    with open("data/areas_raw.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    points = []
    for r in rows:
        lat, lng = float(r["lat"]), float(r["lng"])
        points += [(lat, lng), (lat, lng + STEP), (lat, lng - STEP),
                   (lat + STEP, lng), (lat - STEP, lng)]  # centre, E, W, N, S
    elev = fetch_elevations(points)
    for i, r in enumerate(rows):
        c, e, w, n, s = elev[5 * i: 5 * i + 5]
        r["slope_pct"] = slope_percent(float(r["lat"]), e, w, n, s)
        r["elevation_m"] = round(c)
        print(f'{r["name"]:<18} elevation {r["elevation_m"]} m   slope {r["slope_pct"]}%')
    with open("data/areas_raw_real_slope.csv", "w", newline="", encoding="utf-8") as f:
        w_ = csv.DictWriter(f, fieldnames=rows[0].keys())
        w_.writeheader()
        w_.writerows(rows)
    print("Wrote data/areas_raw_real_slope.csv")


if __name__ == "__main__":
    main()
