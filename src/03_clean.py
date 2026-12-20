"""Step 03: clean the 2010-13 resident wildebeest GPS data (Stabach et al., Movebank) and QA all layers.

- Keeps Mara-site animals (from the reference-data 'study-site' column)
- Drops fixes Movebank marks as invisible/outliers, missing coordinates and duplicates
- Flags fixes implying an implausible speed (suspect_speed column); they are kept, not dropped,
  so the analysis can be re-run with or without them
- Saves points in EPSG:4326 as data/processed/wildebeest_mara.gpkg and .csv
- Prints a QA report to review by eye
"""
import geopandas as gpd
import pandas as pd

from common import MAX_PLAUSIBLE_SPEED_KMH, PROC, RAW, UTM36S, WGS84, load_reserve
from geo import step_stats

SRC = RAW / "movebank_wildebeest"
GPS_CSV = SRC / "White-bearded wildebeest in Kenya-gps.csv"
REF_CSV = SRC / "White-bearded wildebeest in Kenya-reference-data.csv"
COLUMNS = ["event-id", "animal", "timestamp", "year", "month", "lon", "lat"]


def qa_layers() -> None:
    """Print CRS, feature counts and geometry problems for every processed GeoJSON."""
    print("== Layers ==")
    for f in sorted(PROC.glob("*.geojson")):
        g = gpd.read_file(f)
        print(f"{f.name:28s} n={len(g):6d} crs={g.crs} empty_geoms={g.geometry.is_empty.sum()} "
              f"invalid={(~g.geometry.is_valid).sum()}")


def clean(gps: pd.DataFrame, ref: pd.DataFrame, site: str = "Mara") -> gpd.GeoDataFrame:
    """Filter and standardise the raw Movebank table to one study site; returns WGS84 points."""
    print("raw fixes:", len(gps))
    print("study sites in reference data:", ref["study-site"].value_counts().to_dict())
    gps = gps.copy()
    gps["study_site"] = gps["individual-local-identifier"].map(ref.set_index("animal-id")["study-site"])
    print("animals without a study site:", gps["study_site"].isna().sum(), "fixes")

    n0 = len(gps)
    gps = gps[gps["visible"].astype(str).str.lower() == "true"]
    print("dropped invisible/outlier:", n0 - len(gps))
    n0 = len(gps)
    gps = gps.dropna(subset=["location-long", "location-lat"])
    gps = gps.drop_duplicates(subset=["individual-local-identifier", "timestamp"])
    print("dropped missing coords/duplicates:", n0 - len(gps))

    gps = gps[gps["study_site"] == site].copy()
    gps["timestamp"] = gps["timestamp"].dt.tz_localize("UTC")  # dataset README: UTC
    gps["month"] = gps["timestamp"].dt.month
    gps["year"] = gps["timestamp"].dt.year
    gps = gps.rename(columns={"individual-local-identifier": "animal", "location-long": "lon", "location-lat": "lat"})
    gps = gps[COLUMNS]
    return gpd.GeoDataFrame(gps, geometry=gpd.points_from_xy(gps.lon, gps.lat), crs=WGS84)


def add_speed_flags(pts: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Add speed_kmh (from the previous fix) and suspect_speed; print a summary."""
    p = pts.to_crs(UTM36S)
    s = step_stats(p.geometry.x, p.geometry.y, p.timestamp, p.animal)
    pts = pts.copy()
    pts["speed_kmh"] = s.speed_kmh.round(3)
    pts["suspect_speed"] = s.speed_kmh > MAX_PLAUSIBLE_SPEED_KMH
    sp, dt = s.speed_kmh, s.hours
    print("speed km/h  median=%.2f  p99=%.2f  max=%.1f" % (sp.median(), sp.quantile(0.99), sp.max()))
    print(f"fixes with speed >{MAX_PLAUSIBLE_SPEED_KMH} km/h (flagged as suspect_speed):", int(pts.suspect_speed.sum()))
    print("median hours between fixes:", round(float(dt.median()), 2), "| share of gaps > 6h:", round(float((dt > 6).mean()), 3))
    return pts


def report(pts: gpd.GeoDataFrame) -> None:
    print("\nMara animals:", pts.animal.nunique(), "| fixes:", len(pts))
    print("time range:", pts.timestamp.min(), "->", pts.timestamp.max())
    print("bounds (lon/lat):", [round(float(v), 3) for v in pts.total_bounds])
    print("fixes per month (all years):", pts.month.value_counts().sort_index().to_dict())
    print("fixes per year:", pts.year.value_counts().sort_index().to_dict())


def main() -> None:
    qa_layers()
    print("\n== Wildebeest GPS ==")
    gps = pd.read_csv(GPS_CSV, parse_dates=["timestamp"])
    ref = pd.read_csv(REF_CSV)
    pts = clean(gps, ref)
    report(pts)
    pts = add_speed_flags(pts)

    inside = pts.within(load_reserve(WGS84))
    print("share of Mara fixes inside the reserve polygon: %.1f%%" % (100 * inside.mean()))

    pts.to_file(PROC / "wildebeest_mara.gpkg", driver="GPKG")
    pts.drop(columns="geometry").to_csv(PROC / "wildebeest_mara.csv", index=False)
    print("\nSaved wildebeest_mara.gpkg and .csv in", PROC)


if __name__ == "__main__":
    main()
