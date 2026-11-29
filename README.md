# JalKosh - Recharge Kathmandu

Kathmandu has too much water in July and not enough in April. In the monsoon the rain runs off concrete and floods the streets. By spring, wells and spouts are drying up. JalKosh is a map that asks a simple question: where in the valley could we send that rainwater underground instead?

It covers 61 wards across Kathmandu and Lalitpur, scores each one for how well it could recharge groundwater, and suggests what to build there: recharge pits, rooftop harvesting, reviving an old pokhari, or permeable paving.

This is a student prototype. Some of the data is real and some is a placeholder, and I've tried to be clear about which is which (see below).


## What you can do with it
- Look at all 61 wards, drawn from their real outlines, each with a recharge score from 0 to 100
- See a suggested fix for each ward, with a rough cost in NPR and a rough yearly recharge estimate
- Switch the map colours between recharge score and elevation. The valley is a bowl, and the elevation view shows rain running from the rim to the centre
- Drop flood-spot pins, and see where one fix could help with both flooding and recharge
- Check out a simulated pond water-level panel. It's fake for now, but I plan to feed it from a real ESP32 sensor later

## How the score works
Each ward gets a weighted sum of five things, each scaled from 0 to 1:

| Factor | Weight | What it means |
|---|---|---|
| Soil permeability | 30% | Water soaks in faster through permeable soil |
| Open (unpaved) land | 25% | The less concrete, the better |
| Slope | 20% | Flatter land gives water time to soak in (capped at 30%) |
| Distance to hiti/pokhari | 15% | Easier to revive or link up a nearby one (capped at 1,500 m) |
| Rainfall | 10% | More rain means more water to work with (capped at 2,000 mm) |

I picked these weights by hand for the prototype. They aren't calibrated against field data, so don't read the exact numbers too literally. You can change them at the top of `score.py`.


## What's in the folder
| File | What it does |
|---|---|
| `index.html` | The map: ward shapes, colour modes, details panel, flood pins, simulated sensor |
| `score.py` | The scoring model, the recommendation rules, and the cost and volume estimates |
| `build_wards.py` | Reads the ward outlines and creates `data/areas_raw.csv` and `data/wards.js` |
| `fetch_slopes.py` | Gets real elevation (Copernicus DEM via Open-Meteo) and works out slope per ward |
| `data/*_wards.geojson` | Real ward boundaries from OpenStreetMap |
| `data/areas_raw.csv` | The input numbers for each ward |
| `data/areas_raw_neighbourhoods.csv` | My earlier sample numbers for named neighbourhoods, used as starting estimates |
| `data/areas.json`, `data/areas.js` | The scored results the map reads (made by `score.py`) |
| `data/wards.js` | Ward outlines for the map (made by `build_wards.py`) |

The data flows like this: ward outlines + sample numbers -> `build_wards.py` -> `areas_raw.csv` -> `score.py` -> `areas.js` -> `index.html`.

## What's real, what's a guess
- **Real:** the ward outlines (OpenStreetMap), plus the area and centre point of each ward, which I calculate from those outlines. If you've run `fetch_slopes.py`, elevation and slope are real too (an average over about 1 km, from a 90 m elevation model).
- **Estimated:** soil permeability, concrete share, rainfall, distance to water, the flood-prone flag, costs, and recharge volumes. Each ward borrows these from the nearest sample neighbourhood, so neighbouring wards can end up with the same values.
- **Simulated:** the pond water-level chart. Nothing in it is measured.
- Flood pins are saved only in your own browser. Photos are never uploaded.

## Limits you should know about
- The scores are only as good as the inputs, and soil, which has the biggest weight, is still sample data. Treat the rankings as a starting point, not a survey.
- The yearly recharge numbers are rough, order-of-magnitude estimates (area x rainfall x runoff x the share an intervention can catch). They aren't a hydrological study.
- The model only looks at the surface. It says nothing about how deep the aquifer is or how clean the groundwater is, and both matter a lot in Kathmandu Valley.
- Costs are ballpark ranges, not quotes.

## What's next
- Swap the sample columns for real data: soil maps (SoilGrids or Kathmandu geology surveys), land cover (ESA WorldCover) for the built-up share, station rainfall from the Department of Hydrology and Meteorology, and hiti/pokhari locations
- Put real ESP32 water-level sensors at a few pilot ponds and spouts
- Add a shared database so flood reports from different people end up in one place

## Credits
Ward boundaries (c) OpenStreetMap contributors. Elevation: Copernicus DEM via Open-Meteo. Map library: Leaflet. Background tiles: Esri.
