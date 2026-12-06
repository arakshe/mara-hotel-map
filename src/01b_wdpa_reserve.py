"""Step 3 (data): extract the Masai Mara National Reserve polygon from a WDPA download.

Manual step first: download from https://www.protectedplanet.net (search 'Masai Mara', Download -> Shapefile),
unzip it, and unzip any nested *_shp_0.zip into data/raw/wdpa/. This script finds the *polygons.shp file(s)
there, keeps the Masai Mara National Reserve, and writes data/processed/wdpa_mara_reserve.geojson.
"""
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
shps = sorted((ROOT / "data" / "raw").glob("wdpa*/**/*polygons.shp"))
if not shps:
    sys.exit("No WDPA polygon shapefile found under data/raw/wdpa*/ -- see the docstring for the manual download.")

g = pd.concat([gpd.read_file(p) for p in shps], ignore_index=True)
g = gpd.GeoDataFrame(g, geometry="geometry", crs="EPSG:4326")
mara = g[g.NAME.str.contains("Masai Mara", case=False, na=False) & (g.DESIG_ENG == "National Reserve")]
if mara.empty:
    sys.exit("Masai Mara National Reserve not found in the shapefile(s).")

out = ROOT / "data" / "processed" / "wdpa_mara_reserve.geojson"
out.parent.mkdir(parents=True, exist_ok=True)
mara[["NAME", "DESIG_ENG", "IUCN_CAT", "REP_AREA", "geometry"]].to_file(out, driver="GeoJSON")
print(f"Saved {out} ({len(mara)} polygon, from {len(shps)} shapefile(s))")
