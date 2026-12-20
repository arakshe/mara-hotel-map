"""Step 03b: clean the 2019-23 Serengeti migratory wildebeest GPS data (Masolele et al., Dryad, CC0).

Coordinates are UTM zone 36S (EPSG:32736) and dates are day/month/year (checked: first field goes to 31).
All animals are kept (this is the migratory population, not a single site). The output uses the same
columns as wildebeest_mara so both datasets can be analysed together.
"""
import geopandas as gpd
import pandas as pd

from common import PROC, RAW, UTM36S, WGS84, load_hotel, load_reserve

SRC_DIR = RAW / "dryad_wildebeest_2019_2023"
LABEL = "Masolele 2019-2023 (Serengeti migratory)"
COLUMNS = ["animal", "timestamp", "year", "month", "lon", "lat", "SEX", "source", "geometry"]
REPORT_RADII_KM = (1, 5, 10, 20, 30)


def clean(d: pd.DataFrame) -> gpd.GeoDataFrame:
    """Parse dates, drop bad rows and duplicates, and convert UTM 36S to WGS84 points."""
    print("raw rows:", len(d), "| animals:", d.AID.nunique())
    d = d.copy()
    d["timestamp"] = pd.to_datetime(d.Date, format="%d/%m/%Y %H:%M", errors="coerce")
    bad = d.timestamp.isna().sum()
    d = d.dropna(subset=["timestamp", "X", "Y"]).drop_duplicates(subset=["AID", "timestamp"])
    print("bad dates dropped:", bad, "| rows after de-dup:", len(d))

    g = gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d.X, d.Y), crs=UTM36S).to_crs(WGS84)
    g["lon"], g["lat"] = g.geometry.x, g.geometry.y
    g["timestamp"] = g.timestamp.dt.tz_localize("UTC")  # dataset gives no time zone; treated as UTC (unverified)
    g["year"], g["month"] = g.timestamp.dt.year, g.timestamp.dt.month
    g = g.rename(columns={"AID": "animal"})
    g["source"] = LABEL
    return g[COLUMNS]


def report(g: gpd.GeoDataFrame) -> None:
    print("time range:", g.timestamp.min(), "->", g.timestamp.max())
    print("fixes per year:", g.year.value_counts().sort_index().to_dict())
    print("fixes per month:", g.month.value_counts().sort_index().to_dict())
    print("bounds lon/lat:", [round(float(v), 3) for v in g.total_bounds])
    gaps = g.sort_values(["animal", "timestamp"]).groupby("animal").timestamp.diff().dt.total_seconds()
    print("median hours between fixes:", round(gaps.median() / 3600, 2))

    dist = g.to_crs(UTM36S).distance(load_hotel()) / 1000
    print("\nDistance to hotel (km): closest %.2f | median %.1f" % (dist.min(), dist.median()))
    for r in REPORT_RADII_KM:
        near = dist <= r
        print(f"  within {r:>2} km: {near.sum():6d} fixes ({100 * near.mean():.2f}%)  animals: {g[near].animal.nunique()}")
    print("share inside Masai Mara reserve polygon: %.1f%%" % (100 * g.within(load_reserve(WGS84)).mean()))


def main() -> None:
    src = next(SRC_DIR.rglob("WB2019_2023_data.csv"), None)
    if src is None:
        raise SystemExit(f"WB2019_2023_data.csv not found under {SRC_DIR} -- see README for the manual Dryad download.")
    g = clean(pd.read_csv(src))
    report(g)
    g.to_file(PROC / "wildebeest_serengeti.gpkg", driver="GPKG")
    g.drop(columns="geometry").to_csv(PROC / "wildebeest_serengeti.csv", index=False)
    print("\nSaved wildebeest_serengeti.gpkg/.csv")


if __name__ == "__main__":
    main()
