"""Step 4: clean and standardise all layers.

- Selects Mara-site wildebeest (using the reference-data 'study-site' column)
- Drops invisible/outlier fixes, duplicates, bad coordinates
- Saves everything in EPSG:4326 (GeoPackage for points; GeoJSON for layers already made)
- Prints a QA report to review by eye
"""
from pathlib import Path

import geopandas as gpd
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "movebank_wildebeest"
PROC = ROOT / "data" / "processed"

# ---- 1. layers: check CRS and counts ---------------------------------------------------
print("== Layers ==")
for f in sorted(PROC.glob("*.geojson")):
    g = gpd.read_file(f)
    print(f"{f.name:28s} n={len(g):6d} crs={g.crs} empty_geoms={g.geometry.is_empty.sum()} invalid={(~g.geometry.is_valid).sum()}")

# ---- 2. wildebeest GPS ----------------------------------------------------------------
gps = pd.read_csv(RAW / "White-bearded wildebeest in Kenya-gps.csv", parse_dates=["timestamp"])
ref = pd.read_csv(RAW / "White-bearded wildebeest in Kenya-reference-data.csv")
print("\n== Wildebeest GPS ==")
print("raw fixes:", len(gps))
print("study sites in reference data:", ref["study-site"].value_counts().to_dict())

site = ref.set_index("animal-id")["study-site"]
gps["study_site"] = gps["individual-local-identifier"].map(site)
print("animals without a study site:", gps["study_site"].isna().sum(), "fixes")

n0 = len(gps)
gps = gps[gps["visible"].astype(str).str.lower() == "true"]
print("dropped invisible/outlier:", n0 - len(gps))
n0 = len(gps)
gps = gps.dropna(subset=["location-long", "location-lat"])
gps = gps.drop_duplicates(subset=["individual-local-identifier", "timestamp"])
print("dropped missing coords/duplicates:", n0 - len(gps))

gps = gps[gps["study_site"] == "Mara"].copy()
gps["timestamp"] = gps["timestamp"].dt.tz_localize("UTC")  # README: UTC
gps["month"] = gps["timestamp"].dt.month
gps["year"] = gps["timestamp"].dt.year
gps = gps.rename(columns={"individual-local-identifier": "animal", "location-long": "lon", "location-lat": "lat"})
gps = gps[["event-id", "animal", "timestamp", "year", "month", "lon", "lat"]]

pts = gpd.GeoDataFrame(gps, geometry=gpd.points_from_xy(gps.lon, gps.lat), crs="EPSG:4326")

print("\nMara animals:", pts.animal.nunique(), "| fixes:", len(pts))
print("time range:", pts.timestamp.min(), "->", pts.timestamp.max())
print("bounds (lon/lat):", [round(v, 3) for v in pts.total_bounds])
print("fixes per month (all years):", pts.month.value_counts().sort_index().to_dict())
print("fixes per year:", pts.year.value_counts().sort_index().to_dict())

# QA: implausible jumps (speed between consecutive fixes, projected metres)
p = pts.to_crs(32736).sort_values(["animal", "timestamp"])
dx = p.groupby("animal").geometry.transform(lambda s: s.shift())
dist = p.geometry.distance(dx)
dt = p.groupby("animal").timestamp.diff().dt.total_seconds() / 3600
speed = dist / 1000 / dt
print("speed km/h  median=%.2f  p99=%.2f  max=%.1f" % (speed.median(), speed.quantile(0.99), speed.max()))
print("fixes with speed >15 km/h (possible errors):", int((speed > 15).sum()))
print("median hours between fixes:", round(float(dt.median()), 2), "| share of gaps > 6h:", round(float((dt > 6).mean()), 3))

# QA: how many fixes fall inside the reserve polygon
reserve = gpd.read_file(PROC / "wdpa_mara_reserve.geojson")
inside = pts.within(reserve.geometry.iloc[0])
print("share of Mara fixes inside the reserve polygon: %.1f%%" % (100 * inside.mean()))

pts.to_file(PROC / "wildebeest_mara.gpkg", driver="GPKG")
pts.drop(columns="geometry").to_csv(PROC / "wildebeest_mara.csv", index=False)
print("\nSaved wildebeest_mara.gpkg and .csv in", PROC)
