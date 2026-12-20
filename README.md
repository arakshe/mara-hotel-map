# Masai Mara hotel and wildebeest movement

open https://arakshe.github.io/mara-hotel-map/

[![tests](https://github.com/arakshe/mara-hotel-map/actions/workflows/tests.yml/badge.svg)](https://github.com/arakshe/mara-hotel-map/actions/workflows/tests.yml)

A project asking whether The Ritz-Carlton, Masai Mara Safari Camp (opened 15 August 2025) sits in an area used
by wildebeest. The claim that the camp "blocks migration" is treated as a **hypothesis to examine, not a fact**.

**Live site:** the GitHub Pages link for this repository (served from `docs/`).

## Read this first
- **Both animal datasets end before the camp opened.** They show how collared wildebeest used the area beforehand. They
  cannot show any effect of the hotel. A real before-and-after test needs tracking data from after August 2025, and none
  was found publicly.
- Results show **overlap and proximity, not proof of harm**. A hotel's effects can be indirect (noise, vehicles, fencing).

## What's in the site (`docs/`)
- `index.html` summary with charts
- `map.html` date map: heatmaps by month and year for two datasets, 1/5/10 km rings, live counts near the hotel
- `optimizer.html` site-suitability ranking with adjustable weights

## Findings
- About 1.5% (2010-13 resident herds) and 4.2% (2019-23 migratory herds) of animal-days fall within 10 km of the hotel.
- The migratory herds come near mostly in July to September (about 13-15% of animal-days within 10 km).
- Hotel-cell density is about the 78th-88th percentile for the migratory herds (compared with the area they used);
  not clearly different from typical for the resident herds.
- Optimizer: under default weights the hotel ranks near the bottom (better than about 3% of 2,513 candidate cells) because
  it is next to a river and in a busier-than-average cell; it ranks well only if existing-lodge access dominates.
  Factors and weights are the author's choices.

Every number above is written by the code to `outputs/results.json` (steps 05 and 06), so each one can be traced
back to the script that produced it.

## Data (all open licences)
- Stabach et al. (2020), white-bearded wildebeest in Kenya, Movebank Data Repository, CC0. 15 resident Mara animals, 2010-13.
- Masolele et al., migratory Serengeti wildebeest GPS, Dryad, CC0. 57 animals, 2019-23.
- Masai Mara National Reserve boundary: UNEP-WCMC and IUCN, Protected Planet (WDPA).
- Rivers, roads, lodges, airstrips: (c) OpenStreetMap contributors, ODbL. Base map tiles: Esri.

## Reproduce it
Raw data is not stored in the repo (it is large and belongs to its original sources), so some downloads are needed.

**1. Set up** (Python 3.11 or 3.12):

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip install -r requirements.txt
```

**2. Two manual downloads** (their sites block scripted downloads):
1. **Reserve boundary:** from protectedplanet.net, search "Masai Mara", download the shapefile. Unzip it, and unzip any
   nested `*_shp_0.zip` into `data/raw/wdpa/`.
2. **2019-23 GPS:** from the Dryad page for doi:10.5061/dryad.rn8pk0ps8 click Download dataset and unzip it into
   `data/raw/dryad_wildebeest_2019_2023/`.

**3. Run everything:**

```bash
.venv/bin/python run_all.py              # all steps, in order; stops at the first failure
.venv/bin/python run_all.py --from 04    # resume or re-run from a step
.venv/bin/python run_all.py --list       # show the steps
```

| Step | Script | What it does |
|---|---|---|
| 00 | `00_download_movebank.py` | downloads the 2010-13 GPS data (automatic, ~49 MB) |
| 01 | `01_hotel_location.py` | saves the hotel point (manual Google Maps pin in `common.py`; pass `LAT LON` to override) |
| 01b | `01b_wdpa_reserve.py` | extracts the reserve polygon from the WDPA download |
| 02 | `02_osm_layers.py` | downloads OSM roads, waterways, lodges, airstrips (tiled; public servers are slow, about an hour) |
| 03 | `03_clean.py` | cleans the 2010-13 data: Mara animals only, Movebank outliers and duplicates removed, implausible speeds flagged |
| 03b | `03b_clean_dryad.py` | cleans the 2019-23 data: UTM 36S to WGS84, day/month/year dates, duplicates removed |
| 04 | `04_map.py` | builds the date map (`outputs/map.html`) |
| 05 | `05_overlap.py` | proximity tables, density percentile vs comparison areas, bootstrap over animals, charts |
| 06 | `06_optimizer.py` | suitability score, ranking, weight sensitivity, `outputs/optimizer.html` |

Copy the finished `outputs/map.html`, `optimizer.html` and charts into `docs/` to refresh the site.
Hotel coordinates are a manual pin: check them yourself on a real map.

## Viewing the results
After `run_all.py` finishes, everything is in `outputs/`:
- `map.html` and `optimizer.html`: open in a browser (Mac: `open outputs/map.html`)
- `*.png`: the charts
- `results.json`: the headline numbers quoted in Findings

## Troubleshooting
- **"Could not find a version that satisfies the requirement"**: your `.venv` uses Python older than 3.11.
  Delete it (`rm -rf .venv`) and recreate it with Python 3.11 or 3.12.
- **`pyproj` fails to build ("proj executable not found")**: install only ready-made packages with
  `.venv/bin/pip install --only-binary=:all: -r requirements.txt`.
- **A step fails partway**: fix the cause, then resume with `python run_all.py --from <step>`.

## Project structure

```
src/
  common.py        shared paths, constants (CRS, radii, hotel pin), loaders, chart and map styling
  geo.py           spatial functions: grid, distances, per-animal density surfaces, proximity summaries
  00_ ... 06_*.py  pipeline steps; each has a main() and can be run on its own
  templates/       JavaScript, CSS and HTML injected into the interactive maps
tests/             unit tests for geo.py and common.py
run_all.py         runs the pipeline in order
docs/              the published site (GitHub Pages)
```

## Tests

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

The tests check the core calculations on small hand-made inputs: distances, grid cells, the animal-day rule, equal
weighting of animals in density surfaces, and speed between fixes. They run automatically on every push (GitHub Actions).

## Limitations
- Collars cover a small sample, placed in particular places. The 2010-13 animals are resident herds, not the Serengeti migration.
- Only 1% to 4% of animal activity falls within 10 km of the hotel, so near-hotel percentages rest on small numbers.
- The hotel pin may be off by tens of metres and sits within about 100 m of the reserve boundary and the Kenya-Tanzania border.
- Density percentiles depend on the comparison area chosen; both a wide study area and the animals' used area are reported.
- Optimizer "low wildlife use" means no collared animals recorded there. It ignores borders, land rules, slope and land cover,
  so top-ranked cells are not building recommendations.
- Fixes implying a speed above 15 km/h are flagged (`suspect_speed`) in the 2010-13 data but kept, so the results above
  include them.
- The Masolele timestamps have no stated time zone (treated as UTC); the 2010-13 collars sampled hourly by day and every 3 hours at night.
