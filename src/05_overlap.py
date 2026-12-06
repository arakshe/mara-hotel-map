"""Step 6: overlap analysis -- how much wildebeest GPS activity falls near the hotel?

Outputs (outputs/):
  overlap_by_month.csv, overlap_by_calendar_month.csv, overlap_by_year.csv
  density_summary.csv
  overlap_by_month.png, hotel_density_percentile.png, density_maps.png

Metrics
- % of GPS fixes within 1/5/10 km of the hotel (raw, but fix schedules are uneven day/night)
- % of ANIMAL-DAYS with at least one fix within r km (robust to uneven sampling)
- number of different animals seen within r km
- density: per-animal Gaussian-smoothed use surface on a 1 km grid (every animal counts equally),
  then the hotel cell's percentile among cells of the study area (reserve + 30 km buffer),
  with a 95% interval from resampling animals (bootstrap).
"""
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shapely
from matplotlib.colors import LinearSegmentedColormap
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).resolve().parents[1]
PROC, OUT = ROOT / "data" / "processed", ROOT / "outputs"
OUT.mkdir(exist_ok=True)
rng = np.random.default_rng(42)

# ---- palette (validated reference palette, slots 1-2) and ink ------------------------------------
BLUE, ORANGE = "#2a78d6", "#eb6834"
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e3e2de"
COL = {"2010-13 resident Mara": BLUE, "2019-23 migratory Serengeti": ORANGE}
plt.rcParams.update({"font.family": "sans-serif", "axes.edgecolor": INK2, "text.color": INK,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "font.size": 10})

# ---- load -----------------------------------------------------------------------------------------
hotel = gpd.read_file(PROC / "hotel.geojson").to_crs(32736).geometry.iloc[0]
HX, HY = hotel.x, hotel.y
reserve = gpd.read_file(PROC / "wdpa_mara_reserve.geojson").to_crs(32736).geometry.iloc[0]


def load(name):
    d = pd.read_csv(PROC / name, parse_dates=["timestamp"])
    g = gpd.GeoSeries(gpd.points_from_xy(d.lon, d.lat), crs=4326).to_crs(32736)
    d["x"], d["y"] = g.x.values, g.y.values
    d["d_km"] = np.hypot(d.x - HX, d.y - HY) / 1000
    d["date"] = d.timestamp.dt.date
    return d


DATA = {"2010-13 resident Mara": load("wildebeest_mara.csv"),
        "2019-23 migratory Serengeti": load("wildebeest_serengeti.csv")}
RADII = (1, 5, 10)


# ---- 1. proximity tables --------------------------------------------------------------------------
def summarize(df, keys):
    rows = []
    for k, g in df.groupby(keys):
        k = k if isinstance(k, tuple) else (k,)
        r = dict(zip(keys, k))
        ad = g.groupby(["animal", "date"]).d_km.min().reset_index()
        r.update(n_fixes=len(g), n_animals=g.animal.nunique(), animal_days=len(ad))
        for rad in RADII:
            r[f"pct_fixes_{rad}km"] = round(100 * (g.d_km <= rad).mean(), 2)
            r[f"pct_animal_days_{rad}km"] = round(100 * (ad.d_km <= rad).mean(), 2)
            r[f"animals_{rad}km"] = g[g.d_km <= rad].animal.nunique()
        rows.append(r)
    return pd.DataFrame(rows)


tabs = {"month": [], "calendar_month": [], "year": []}
for name, df in DATA.items():
    df = df.assign(ym=df.year.astype(str) + "-" + df.month.astype(str).str.zfill(2))
    for tab, keys in (("month", ["ym"]), ("calendar_month", ["month"]), ("year", ["year"])):
        t = summarize(df, keys)
        t.insert(0, "dataset", name)
        tabs[tab].append(t)
for tab, parts in tabs.items():
    tabs[tab] = pd.concat(parts, ignore_index=True)
    tabs[tab].to_csv(OUT / f"overlap_by_{tab}.csv", index=False)

print("== Overall (all dates) ==")
for name, df in DATA.items():
    o = summarize(df.assign(all=1), ["all"]).iloc[0]
    print(f"{name}: {int(o.n_fixes):,} fixes, {int(o.n_animals)} animals, {int(o.animal_days):,} animal-days")
    for rad in RADII:
        print(f"   within {rad:>2} km: {o[f'pct_fixes_{rad}km']:.2f}% of fixes | {o[f'pct_animal_days_{rad}km']:.2f}% of animal-days"
              f" | {int(o[f'animals_{rad}km'])} of {int(o.n_animals)} animals")
print("\n== By year ==")
print(tabs["year"][["dataset", "year", "n_animals", "pct_animal_days_5km", "pct_animal_days_10km", "animals_10km"]].to_string(index=False))

# ---- 2. density percentile vs the study area ------------------------------------------------------
study = reserve.buffer(30000)
x0, y0, x1, y1 = study.bounds
CELL = 1000.0
xe, ye = np.arange(x0, x1 + CELL, CELL), np.arange(y0, y1 + CELL, CELL)
cx, cy = (xe[:-1] + xe[1:]) / 2, (ye[:-1] + ye[1:]) / 2
CX, CY = np.meshgrid(cx, cy, indexing="ij")
INSIDE = shapely.contains_xy(study, CX, CY)
hi, hj = int((HX - x0) // CELL), int((HY - y0) // CELL)
print(f"\nStudy area: {INSIDE.sum():,} cells of 1 km (reserve + 30 km buffer); hotel inside: {bool(INSIDE[hi, hj])}")


def surfaces(df, bw_km):
    """One smoothed, unit-mass use surface per animal."""
    out = []
    for _, g in df.groupby("animal"):
        h, _, _ = np.histogram2d(g.x, g.y, bins=[xe, ye])
        if h.sum() == 0:
            continue
        s = gaussian_filter(h, sigma=bw_km * 1000 / CELL, mode="constant")
        out.append(s / h.sum())
    return np.array(out)


def pct_of(surface, mask):
    v = surface[mask]
    return 100 * (v <= surface[hi, hj]).mean(), surface[hi, hj] / v.mean()


def used_mask(df):
    """Cells inside the convex hull of the dataset's fixes (the area its animals actually used), within the study area."""
    hull = shapely.MultiPoint(np.c_[df.x.values[::20], df.y.values[::20]]).convex_hull
    return INSIDE & shapely.contains_xy(hull, CX, CY), hull


SEASONS = {"all months": list(range(1, 13)), "Jul-Oct": [7, 8, 9, 10], "Nov-Jun": [11, 12, 1, 2, 3, 4, 5, 6]}
rows, KEEP, HULL = [], {}, {}
for name, df in DATA.items():
    umask, HULL[name] = used_mask(df)
    MASKS = {"whole study area": INSIDE, "area the animals used": umask}
    print(f"{name}: used area = {umask.sum():,} cells; hotel cell inside used area: {bool(umask[hi, hj])}")
    for sname, months in SEASONS.items():
        sub = df[df.month.isin(months)]
        for bw in (2, 5, 10):
            S = surfaces(sub, bw)
            if len(S) < 3:
                continue
            idx = [rng.integers(0, len(S), len(S)) for _ in range(300)]
            for cname, mask in MASKS.items():
                p, ratio = pct_of(S.mean(axis=0), mask)
                boots = [pct_of(S[i].mean(axis=0), mask)[0] for i in idx]
                rows.append(dict(dataset=name, comparison=cname, season=sname, bandwidth_km=bw, n_animals=len(S),
                                 hotel_density_percentile=round(p, 1), ci_low=round(np.percentile(boots, 2.5), 1),
                                 ci_high=round(np.percentile(boots, 97.5), 1), hotel_vs_mean_ratio=round(ratio, 2)))
            if sname == "all months" and bw == 5:
                KEEP[name] = S.mean(axis=0)
dens = pd.DataFrame(rows)
dens.to_csv(OUT / "density_summary.csv", index=False)
print("\n== Hotel cell density percentile (50 = typical cell of the comparison area) ==")
print(dens.to_string(index=False))

# ---- 3. charts ------------------------------------------------------------------------------------
cm = tabs["calendar_month"]
MON = ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"]
fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharex=True)
for ax, rad in zip(axes, (5, 10)):
    for name, c in COL.items():
        t = cm[cm.dataset == name].sort_values("month")
        ax.plot(t.month, t[f"pct_animal_days_{rad}km"], color=c, lw=2, marker="o", ms=8,
                markeredgecolor=SURFACE, markeredgewidth=2, label=name)
    ax.set_title(f"Animal-days with a fix within {rad} km of the hotel", loc="left", fontsize=11, color=INK)
    ax.set_xticks(range(1, 13), MON)
    ax.set_ylabel("% of animal-days")
    ax.set_ylim(bottom=0)
    ax.grid(axis="y", color=GRID, lw=0.8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
axes[0].legend(frameon=False, loc="upper left", fontsize=9)
fig.text(0.01, 0.01, "One animal-day = one animal on one date. Calendar months combine all years of each dataset. "
         "Small samples: 15 and 57 collared animals.", fontsize=8.5, color=INK2)
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(OUT / "overlap_by_month.png", dpi=160)
plt.close(fig)

fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), sharey=True)
al = dens[dens.season == "all months"]
for ax, cname in zip(axes, ("whole study area", "area the animals used")):
    for off, (name, c) in zip((-0.07, 0.07), COL.items()):
        t = al[(al.dataset == name) & (al.comparison == cname)].sort_values("bandwidth_km")
        xs = np.arange(len(t)) + off
        ax.vlines(xs, t.ci_low, t.ci_high, color=c, lw=2)
        ax.plot(xs, t.hotel_density_percentile, "o", color=c, ms=9, markeredgecolor=SURFACE, markeredgewidth=2, label=name)
    ax.axhline(50, color=INK2, lw=1, ls="--")
    ax.text(2.45, 51.5, "typical cell (50)", ha="right", fontsize=8.5, color=INK2)
    ax.set_xticks(range(3), ["2 km", "5 km", "10 km"])
    ax.set_xlabel("Smoothing distance (bandwidth)")
    ax.set_ylim(0, 100)
    ax.set_title(f"Compared with the {cname}", loc="left", fontsize=11, color=INK)
    ax.grid(axis="y", color=GRID, lw=0.8)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
axes[0].set_ylabel("Hotel's density percentile")
axes[0].legend(frameon=False, loc="lower left", fontsize=9)
fig.text(0.01, 0.01, "Dot = estimate, bar = 95% interval from resampling animals. 100 = busiest cell, 0 = emptiest. "
         "'Area used' = convex hull of the dataset's fixes within the study area.", fontsize=8.5, color=INK2)
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(OUT / "hotel_density_percentile.png", dpi=160)
plt.close(fig)

fig, axes = plt.subplots(1, 2, figsize=(11, 5))
ext = [x0 / 1000, x1 / 1000, y0 / 1000, y1 / 1000]
for ax, (name, c) in zip(axes, COL.items()):
    S = KEEP[name].copy()
    v = S[INSIDE]
    rank = np.full(S.shape, np.nan)
    order = np.sort(v)
    rank[INSIDE] = 100 * np.searchsorted(order, S[INSIDE], side="right") / len(order)
    cmap = LinearSegmentedColormap.from_list("seq", [SURFACE, c])
    im = ax.imshow(rank.T, origin="lower", extent=ext, cmap=cmap, vmin=0, vmax=100)
    rx, ry = reserve.exterior.xy if reserve.geom_type == "Polygon" else (None, None)
    ax.plot(np.array(rx) / 1000, np.array(ry) / 1000, color="#2e7d32", lw=1.5)
    hx_, hy_ = HULL[name].intersection(study).exterior.xy
    ax.plot(np.array(hx_) / 1000, np.array(hy_) / 1000, color=INK2, lw=1, ls="--")
    ax.plot(HX / 1000, HY / 1000, "o", color="#d81b60", ms=10, markeredgecolor="white", markeredgewidth=2)
    ax.set_title(name, loc="left", fontsize=11, color=INK)
    ax.set_xlabel("UTM 36S east (km)")
    ax.set_aspect("equal")
    fig.colorbar(im, ax=ax, shrink=0.75, label="density percentile within study area")
axes[0].set_ylabel("UTM 36S north (km)")
fig.text(0.01, 0.01, "Pink dot = hotel; green = Masai Mara National Reserve; dashed grey = area the animals used; 5 km smoothing, each animal weighted equally.",
         fontsize=8.5, color=INK2)
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(OUT / "density_maps.png", dpi=160)
plt.close(fig)
print("\nSaved CSVs and 3 charts in", OUT)
