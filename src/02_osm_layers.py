"""Step 02: download roads, waterways, lodges and airstrips for the Mara area from OpenStreetMap.

Saves one GeoJSON per layer in data/processed/ (skipping layers already downloaded) and prints a summary.
Public Overpass servers are slow and time out on big requests, so the area is fetched in tiles with
retries across several servers. Expect this to take up to an hour.
"""
import time

import geopandas as gpd
import osmnx as ox
import pandas as pd

from common import PROC, WGS84

# (west, south, east, north) -- covers the Mara reserve, conservancies and Sand River
BBOX = (34.60, -1.95, 35.55, -1.00)

LAYERS = {
    "roads": {"highway": ["motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "track", "service"]},
    "waterways": {"waterway": ["river", "stream"]},
    "lodges": {"tourism": ["hotel", "camp_site", "guest_house", "chalet", "resort", "lodge"]},
    "airstrips": {"aeroway": ["aerodrome", "airstrip", "runway"]},
}
KEEP_COLS = ("element", "id", "name", "highway", "waterway", "tourism", "aeroway", "geometry")

ENDPOINTS = [
    "https://overpass.kumi.systems/api",
    "https://overpass-api.de/api",
    "https://overpass.private.coffee/api",
]
ox.settings.requests_timeout = 300  # osmnx 2.x name; the old "timeout" setting is silently ignored


def empty() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(geometry=[], crs=WGS84)


def tiles(bbox=BBOX, n: int = 3) -> list[tuple]:
    """Split a (w, s, e, n) box into an n x n list of smaller boxes."""
    w, s, e, nn = bbox
    dx, dy = (e - w) / n, (nn - s) / n
    return [(w + i * dx, s + j * dy, w + (i + 1) * dx, s + (j + 1) * dy) for i in range(n) for j in range(n)]


def fetch_one(bbox, tags, attempts: int = 3) -> gpd.GeoDataFrame:
    """Fetch one tile, cycling through servers and backing off between rounds."""
    last = None
    for attempt in range(attempts):
        for url in ENDPOINTS:
            ox.settings.overpass_url = url
            try:
                return ox.features_from_bbox(bbox=bbox, tags=tags)
            except ox._errors.InsufficientResponseError:  # tile has no matching features
                return empty()
            except Exception as e:  # noqa: BLE001 -- any network/server error: try the next server
                last = e
                print(f"  {url} failed ({type(e).__name__}); trying next", flush=True)
        time.sleep(20 * (attempt + 1))
    raise last


def fetch(tags) -> gpd.GeoDataFrame:
    """Fetch all tiles and merge them, dropping features that appear in more than one tile."""
    parts = [p for p in (fetch_one(t, tags) for t in tiles()) if len(p)]
    if not parts:
        return empty()
    out = pd.concat(parts)
    return out[~out.index.duplicated()]


def save_layer(name: str, gdf: gpd.GeoDataFrame) -> None:
    gdf = gdf.reset_index()
    keep = [c for c in KEEP_COLS if c in gdf.columns]
    gdf = gpd.GeoDataFrame(gdf[keep], geometry="geometry", crs=WGS84)
    path = PROC / f"osm_{name}.geojson"
    gdf.to_file(path, driver="GeoJSON")
    print(f"  {len(gdf)} features -> {path.name}; geometry types: {gdf.geom_type.value_counts().to_dict()}")
    if "name" in gdf.columns:
        names = gdf["name"].dropna().unique()
        print(f"  {len(names)} named, e.g. {list(names[:8])}")


def main() -> None:
    PROC.mkdir(parents=True, exist_ok=True)
    for name, tags in LAYERS.items():
        if (PROC / f"osm_{name}.geojson").exists():
            print(f"{name}: already downloaded, skipping")
            continue
        print(f"Downloading {name} ...", flush=True)
        try:
            gdf = fetch(tags)
        except Exception as e:  # noqa: BLE001 -- report and carry on with the other layers
            print(f"  FAILED: {type(e).__name__}: {e}")
            continue
        save_layer(name, gdf)


if __name__ == "__main__":
    main()
