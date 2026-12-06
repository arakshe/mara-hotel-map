"""Step 4b: clean the 2019-2023 Serengeti migratory wildebeest data (Masolele et al., Dryad, CC0).

Coordinates are UTM zone 36S (EPSG:32736), dates are day/month/year (checked: first field goes to 31).
Output uses the same columns as wildebeest_mara so both datasets can be analysed together.
"""
from pathlib import Path

import geopandas as gpd
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = next((ROOT / "data" / "raw" / "dryad_wildebeest_2019_2023").rglob("WB2019_2023_data.csv"))
PROC = ROOT / "data" / "processed"

d = pd.read_csv(SRC)
print("raw rows:", len(d), "| animals:", d.AID.nunique())
d["timestamp"] = pd.to_datetime(d.Date, format="%d/%m/%Y %H:%M", errors="coerce")
bad = d.timestamp.isna().sum()
d = d.dropna(subset=["timestamp", "X", "Y"]).drop_duplicates(subset=["AID", "timestamp"])
print("bad dates dropped:", bad, "| rows after de-dup:", len(d))

g = gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d.X, d.Y), crs="EPSG:32736").to_crs(4326)
g["lon"], g["lat"] = g.geometry.x, g.geometry.y
g["timestamp"] = g.timestamp.dt.tz_localize("UTC")  # README gives no zone; treated as UTC (unverified)
g["year"], g["month"] = g.timestamp.dt.year, g.timestamp.dt.month
g = g.rename(columns={"AID": "animal"})
g["source"] = "Masolele 2019-2023 (Serengeti migratory)"
g = g[["animal", "timestamp", "year", "month", "lon", "lat", "SEX", "source", "geometry"]]

print("time range:", g.timestamp.min(), "->", g.timestamp.max())
print("fixes per year:", g.year.value_counts().sort_index().to_dict())
print("fixes per month:", g.month.value_counts().sort_index().to_dict())
print("bounds lon/lat:", [round(v, 3) for v in g.total_bounds])
print("median hours between fixes:", round(g.sort_values(["animal", "timestamp"]).groupby("animal").timestamp.diff().dt.total_seconds().median() / 3600, 2))

hotel = gpd.read_file(PROC / "hotel.geojson").to_crs(32736).geometry.iloc[0]
dist = g.to_crs(32736).distance(hotel) / 1000
print("\nDistance to hotel (km): closest %.2f | median %.1f" % (dist.min(), dist.median()))
for r in (1, 5, 10, 20, 30):
    print(f"  within {r:>2} km: {(dist <= r).sum():6d} fixes ({100 * (dist <= r).mean():.2f}%)  animals: {g[dist <= r].animal.nunique()}")
reserve = gpd.read_file(PROC / "wdpa_mara_reserve.geojson").geometry.iloc[0]
print("share inside Masai Mara reserve polygon: %.1f%%" % (100 * g.within(reserve).mean()))

g.to_file(PROC / "wildebeest_serengeti.gpkg", driver="GPKG")
g.drop(columns="geometry").to_csv(PROC / "wildebeest_serengeti.csv", index=False)
print("\nSaved wildebeest_serengeti.gpkg/.csv")
