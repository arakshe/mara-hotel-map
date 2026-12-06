"""Step 3b: download roads, waterways, lodges and airstrips for the Mara area from OSM.

Saves one GeoJSON per layer in data/processed/ and prints a summary to check.
"""
import time

import pandas as pd
from pathlib import Path

import geopandas as gpd
import osmnx as ox

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)

# (west, south, east, north) -- covers the Mara reserve, conservancies and Sand River
BBOX = (34.60, -1.95, 35.55, -1.00)

LAYERS = {
    "roads": {"highway": ["motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "track", "service"]},
    "waterways": {"waterway": ["river", "stream"]},
    "lodges": {"tourism": ["hotel", "camp_site", "guest_house", "chalet", "resort", "lodge"]},
    "airstrips": {"aeroway": ["aerodrome", "airstrip", "runway"]},
}

ox.settings.timeout = 300
ENDPOINTS = [
    "https://overpass.kumi.systems/api",
    "https://overpass-api.de/api",
    "https://overpass.private.coffee/api",
]


def tiles(n=3):
    w, s, e, nn = BBOX
    dx, dy = (e - w) / n, (nn - s) / n
    return [(w + i * dx, s + j * dy, w + (i + 1) * dx, s + (j + 1) * dy) for i in range(n) for j in range(n)]


def fetch(tags):
    """Fetch in small tiles (public servers time out on one big request)."""
    parts = [fetch_one(t, tags) for t in tiles()]
    parts = [p for p in parts if len(p)]
    if not parts:
        return gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")
    out = pd.concat(parts)
    return out[~out.index.duplicated()]


def fetch_one(bbox, tags):
    last = None
    for attempt in range(3):
        for url in ENDPOINTS:
            ox.settings.overpass_url = url
            try:
                return ox.features_from_bbox(bbox=bbox, tags=tags)
            except ox._errors.InsufficientResponseError:
                return gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")
            except Exception as e:  # noqa: BLE001
                last = e
                print(f"  {url} failed ({type(e).__name__}); trying next", flush=True)
        time.sleep(20 * (attempt + 1))
    raise last

for name, tags in LAYERS.items():
    if (OUT / f"osm_{name}.geojson").exists():
        print(f"{name}: already downloaded, skipping")
        continue
    print(f"Downloading {name} ...", flush=True)
    try:
        gdf = fetch(tags)
    except Exception as e:  # noqa: BLE001
        print(f"  FAILED: {type(e).__name__}: {e}")
        continue
    gdf = gdf.reset_index()
    keep = [c for c in ("element", "id", "name", "highway", "waterway", "tourism", "aeroway", "geometry") if c in gdf.columns]
    gdf = gpd.GeoDataFrame(gdf[keep], geometry="geometry", crs="EPSG:4326")
    path = OUT / f"osm_{name}.geojson"
    gdf.to_file(path, driver="GeoJSON")
    print(f"  {len(gdf)} features -> {path.name}; geometry types: {gdf.geom_type.value_counts().to_dict()}")
    if "name" in gdf.columns:
        names = gdf["name"].dropna().unique()
        print(f"  {len(names)} named, e.g. {list(names[:8])}")
