"""Step 01b: extract the Masai Mara National Reserve polygon from a WDPA download.

Manual step first: download from https://www.protectedplanet.net (search 'Masai Mara', Download -> Shapefile),
unzip it, and unzip any nested *_shp_0.zip into data/raw/wdpa/. This script finds the *polygons.shp file(s)
there, keeps the Masai Mara National Reserve, and writes data/processed/wdpa_mara_reserve.geojson.
"""
import sys

import geopandas as gpd
import pandas as pd

from common import PROC, RAW, WGS84

OUT = PROC / "wdpa_mara_reserve.geojson"
KEEP_COLS = ["NAME", "DESIG_ENG", "IUCN_CAT", "REP_AREA", "geometry"]


def select_reserve(g: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Rows for the Masai Mara National Reserve (not conservancies or other designations)."""
    is_mara = g.NAME.str.contains("Masai Mara", case=False, na=False)
    return g[is_mara & (g.DESIG_ENG == "National Reserve")]


def main() -> None:
    shps = sorted(RAW.glob("wdpa*/**/*polygons.shp"))
    if not shps:
        sys.exit("No WDPA polygon shapefile found under data/raw/wdpa*/ -- see the docstring for the manual download.")

    g = pd.concat([gpd.read_file(p) for p in shps], ignore_index=True)
    g = gpd.GeoDataFrame(g, geometry="geometry", crs=WGS84)
    mara = select_reserve(g)
    if mara.empty:
        sys.exit("Masai Mara National Reserve not found in the shapefile(s).")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    mara[KEEP_COLS].to_file(OUT, driver="GeoJSON")
    print(f"Saved {OUT} ({len(mara)} polygon, from {len(shps)} shapefile(s))")


if __name__ == "__main__":
    main()
