# Masai Mara hotel and wildebeest movement

A student project asking whether The Ritz-Carlton, Masai Mara Safari Camp (opened 15 August 2025) sits in an area used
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

## Data (all open licences)
- Stabach et al. (2020), white-bearded wildebeest in Kenya, Movebank Data Repository, CC0. 15 resident Mara animals, 2010-13.
- Masolele et al., migratory Serengeti wildebeest GPS, Dryad, CC0. 57 animals, 2019-23.
- Masai Mara National Reserve boundary: UNEP-WCMC and IUCN, Protected Planet (WDPA).
- Rivers, roads, lodges, airstrips: (c) OpenStreetMap contributors, ODbL. Base map tiles: Esri.

## Reproduce it
Raw data is not stored in the repo (it is large and belongs to its original sources), so some downloads are needed.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt     # Python 3.11
.venv/bin/python src/00_download_movebank.py                            # 2010-13 GPS (automatic, ~49 MB)
```

Two downloads are **manual** (their sites block scripted downloads):
1. **Reserve boundary:** from protectedplanet.net, search "Masai Mara", download the shapefile. Unzip it, and unzip any
   nested `*_shp_0.zip` into `data/raw/wdpa/`. Then run `src/01b_wdpa_reserve.py`.
2. **2019-23 GPS:** from the Dryad page for doi:10.5061/dryad.rn8pk0ps8 click Download dataset and unzip it into
   `data/raw/dryad_wildebeest_2019_2023/`.

Then run, in order (all from the project folder):

| Script | What it does |
|---|---|
| `01_hotel_location.py -1.555882 35.031027` | saves the hotel point (manual Google Maps pin; OSM has no entry) |
| `01b_wdpa_reserve.py` | extracts the reserve polygon from the WDPA download |
| `02_osm_layers.py` | downloads OSM roads, waterways, lodges, airstrips (tiled; public servers can be slow, about an hour) |
| `03_clean.py`, `03b_clean_dryad.py` | clean both GPS datasets (UTM 36S to WGS84, dates, Mara animals only) |
| `04_map.py` | builds the date map (`outputs/map.html`) |
| `05_overlap.py` | proximity tables, density percentile vs comparison areas, bootstrap over animals, charts |
| `06_optimizer.py` | suitability score, ranking, weight sensitivity, `outputs/optimizer.html` |

Copy the finished `outputs/map.html`, `optimizer.html` and charts into `docs/` to refresh the site.
Hotel coordinates are a manual pin: check them yourself on a real map.

## Limitations
- Collars cover a small sample, placed in particular places. The 2010-13 animals are resident herds, not the Serengeti migration.
- Only 1% to 4% of animal activity falls within 10 km of the hotel, so near-hotel percentages rest on small numbers.
- The hotel pin may be off by tens of metres and sits within about 100 m of the reserve boundary and the Kenya-Tanzania border.
- Density percentiles depend on the comparison area chosen; both a wide study area and the animals' used area are reported.
- Optimizer "low wildlife use" means no collared animals recorded there. It ignores borders, land rules, slope and land cover,
  so top-ranked cells are not building recommendations.
- The Masolele timestamps have no stated time zone (treated as UTC); the 2010-13 collars sampled hourly by day and every 3 hours at night.
