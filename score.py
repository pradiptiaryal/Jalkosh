
import csv
import json

WEIGHTS = {
    "soil": 0.30,       # soil permeability higher = better
    "slope": 0.20,      # flatter is better, water has time to soak in
    "openness": 0.25,   # share of unpaved land
    "rainfall": 0.10,   # more rain = more water to recharge
    "proximity": 0.15,  # close to existing hiti/pokhari = easier to revive
}


def score_area(a):
    parts = {
        "soil": a["soil_perm"],
        "slope": 1 - min(a["slope_pct"], 30) / 30,
        "openness": 1 - a["concrete_pct"] / 100,
        "rainfall": min(a["rainfall_mm"] / 2000, 1),
        "proximity": 1 - min(a["dist_water_m"], 1500) / 1500,
    }
    total = sum(WEIGHTS[k] * parts[k] for k in WEIGHTS)
    return round(total * 100, 1), {k: round(v, 2) for k, v in parts.items()}


def recommend(a, score):
   
    if score >= 55 and a["concrete_pct"] < 60:
        return "Recharge pits / recharge wells", "NPR 25,000 - 60,000 per pit"
    if a["dist_water_m"] < 400:
        return "Revive nearby pokhari / hiti catchment", "NPR 3 - 8 lakh per site"
    if a["concrete_pct"] >= 75:
        return "Rooftop harvesting + permeable paving", "NPR 40,000 - 1 lakh per building"
    return "Rooftop rainwater harvesting", "NPR 30,000 - 80,000 per building"


def recharge_volume_kl(a, capture=0.05):
    """
    area x rainfall x runoff coefficient x share of area an intervention
    can capture. Prototype estimate only, not a hydrological survey.
    """
    runoff_coeff = 0.3 + 0.6 * a["concrete_pct"] / 100
    area_m2 = a["area_ha"] * 10_000
    return round(area_m2 * (a["rainfall_mm"] / 1000) * runoff_coeff * capture)


def main():
    out = []
    with open("data/areas_raw.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            a = {k: (v if k in ("name", "near") else float(v)) for k, v in row.items()}
            score, parts = score_area(a)
            rec, cost = recommend(a, score)
            out.append({
                **a,
                "score": score,
                "factors": parts,
                "recommendation": rec,
                "cost": cost,
                "recharge_kl_per_year": recharge_volume_kl(a),
            })
    out.sort(key=lambda x: -x["score"])
    with open("data/areas.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    
    with open("data/areas.js", "w", encoding="utf-8") as f:
        f.write("window.JALKOSH_DATA = " + json.dumps(out, ensure_ascii=False) + ";\n")
    for a in out:
        print(f'{a["name"]:<16} {a["score"]:>5}  {a["recommendation"]}')


if __name__ == "__main__":
    main()
