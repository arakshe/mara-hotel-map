"""Step 05: overlap analysis -- how much wildebeest GPS activity falls near the hotel?

Outputs (outputs/):
  overlap_by_month.csv, overlap_by_calendar_month.csv, overlap_by_year.csv
  density_summary.csv
  overlap_by_month.png, hotel_density_percentile.png, density_maps.png
  results.json ("overlap" section: the headline numbers quoted in the README)

Metrics
- % of GPS fixes within 1/5/10 km of the hotel (raw, but fix schedules are uneven day/night)
- % of ANIMAL-DAYS with at least one fix within r km (robust to uneven sampling)
- number of different animals seen within r km
- density: per-animal Gaussian-smoothed use surface on a 1 km grid (every animal counts equally),
  then the hotel cell's percentile among cells of the study area (reserve + 30 km buffer) and among
  cells the animals actually used, with a 95% interval from resampling animals (bootstrap).
"""
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

from common import (CELL_M, DATASET_COLORS, GPS_FILES, HOTEL_PINK, INK, INK2, OUT, RADII_KM, RESERVE_GREEN,
                    STUDY_BUFFER_M, SURFACE, load_gps, load_hotel, load_reserve, save_results, setup_matplotlib,
                    tidy_axes, year_month)
from geo import Grid, animal_surfaces, cell_percentile, hull_mask, proximity_summary

SEED = 42
N_BOOT = 300
BANDWIDTHS_KM = (2, 5, 10)
SEASONS = {"all months": list(range(1, 13)), "Jul-Oct": [7, 8, 9, 10], "Nov-Jun": [11, 12, 1, 2, 3, 4, 5, 6]}
PEAK_MONTHS = [7, 8, 9]  # Jul-Sep: when the migratory herds come closest
MAP_BANDWIDTH_KM = 5
COMPARISONS = ("whole study area", "area the animals used")

plt = setup_matplotlib()


# ---- data -----------------------------------------------------------------------------------------
def load_datasets(hotel) -> dict[str, pd.DataFrame]:
    """Both GPS datasets with distance to the hotel (km) and calendar date added."""
    data = {}
    for name in GPS_FILES:
        d = load_gps(name)
        d["d_km"] = np.hypot(d.x - hotel.x, d.y - hotel.y) / 1000
        d["date"] = d.timestamp.dt.date
        data[name] = d
    return data


# ---- 1. proximity tables --------------------------------------------------------------------------
def proximity_tables(data: dict) -> dict[str, pd.DataFrame]:
    """Proximity summaries by year-month, calendar month and year, for both datasets; saved as CSVs."""
    tabs = {"month": [], "calendar_month": [], "year": []}
    for name, df in data.items():
        df = df.assign(ym=year_month(df))
        for tab, keys in (("month", ["ym"]), ("calendar_month", ["month"]), ("year", ["year"])):
            t = proximity_summary(df, keys, RADII_KM)
            t.insert(0, "dataset", name)
            tabs[tab].append(t)
    for tab, parts in tabs.items():
        tabs[tab] = pd.concat(parts, ignore_index=True)
        tabs[tab].to_csv(OUT / f"overlap_by_{tab}.csv", index=False)
    return tabs


def overall_summary(data: dict) -> dict[str, pd.Series]:
    """One all-dates proximity row per dataset, printed and returned."""
    print("== Overall (all dates) ==")
    out = {}
    for name, df in data.items():
        o = proximity_summary(df.assign(all=1), ["all"], RADII_KM).iloc[0]
        out[name] = o
        print(f"{name}: {int(o.n_fixes):,} fixes, {int(o.n_animals)} animals, {int(o.animal_days):,} animal-days")
        for rad in RADII_KM:
            print(f"   within {rad:>2} km: {o[f'pct_fixes_{rad}km']:.2f}% of fixes | "
                  f"{o[f'pct_animal_days_{rad}km']:.2f}% of animal-days | {int(o[f'animals_{rad}km'])} of {int(o.n_animals)} animals")
    return out


# ---- 2. density percentile ------------------------------------------------------------------------
def density_analysis(data: dict, grid: Grid, inside: np.ndarray, hotel_ij, rng):
    """Hotel-cell density percentile for each dataset x season x bandwidth x comparison area.

    Returns (table, surfaces kept for the maps, convex hulls of the used areas).
    """
    rows, keep, hulls = [], {}, {}
    for name, df in data.items():
        used, hulls[name] = hull_mask(df, grid, inside)
        masks = dict(zip(COMPARISONS, (inside, used)))
        print(f"{name}: used area = {used.sum():,} cells; hotel cell inside used area: {bool(used[hotel_ij])}")
        for season, months in SEASONS.items():
            sub = df[df.month.isin(months)]
            for bw in BANDWIDTHS_KM:
                S = animal_surfaces(sub, grid, bw)
                if len(S) < 3:  # too few animals for a meaningful bootstrap
                    continue
                boot_idx = [rng.integers(0, len(S), len(S)) for _ in range(N_BOOT)]
                for cname, mask in masks.items():
                    p, ratio = cell_percentile(S.mean(axis=0), mask, hotel_ij)
                    boots = [cell_percentile(S[i].mean(axis=0), mask, hotel_ij)[0] for i in boot_idx]
                    rows.append(dict(dataset=name, comparison=cname, season=season, bandwidth_km=bw, n_animals=len(S),
                                     hotel_density_percentile=round(p, 1), ci_low=round(np.percentile(boots, 2.5), 1),
                                     ci_high=round(np.percentile(boots, 97.5), 1), hotel_vs_mean_ratio=round(ratio, 2)))
                if season == "all months" and bw == MAP_BANDWIDTH_KM:
                    keep[name] = S.mean(axis=0)
    return pd.DataFrame(rows), keep, hulls


# ---- 3. charts ------------------------------------------------------------------------------------
def footnote(fig, text: str) -> None:
    fig.text(0.01, 0.01, text, fontsize=8.5, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))


def plot_by_month(cm: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharex=True)
    for ax, rad in zip(axes, (5, 10)):
        for name, c in DATASET_COLORS.items():
            t = cm[cm.dataset == name].sort_values("month")
            ax.plot(t.month, t[f"pct_animal_days_{rad}km"], color=c, lw=2, marker="o", ms=8,
                    markeredgecolor=SURFACE, markeredgewidth=2, label=name)
        ax.set_title(f"Animal-days with a fix within {rad} km of the hotel", loc="left", fontsize=11, color=INK)
        ax.set_xticks(range(1, 13), list("JFMAMJJASOND"))
        ax.set_ylabel("% of animal-days")
        ax.set_ylim(bottom=0)
        tidy_axes(ax)
    axes[0].legend(frameon=False, loc="upper left", fontsize=9)
    footnote(fig, "One animal-day = one animal on one date. Calendar months combine all years of each dataset. "
                  "Small samples: 15 and 57 collared animals.")
    fig.savefig(OUT / "overlap_by_month.png", dpi=160)
    plt.close(fig)


def plot_percentiles(dens: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), sharey=True)
    al = dens[dens.season == "all months"]
    for ax, cname in zip(axes, COMPARISONS):
        for off, (name, c) in zip((-0.07, 0.07), DATASET_COLORS.items()):
            t = al[(al.dataset == name) & (al.comparison == cname)].sort_values("bandwidth_km")
            xs = np.arange(len(t)) + off
            ax.vlines(xs, t.ci_low, t.ci_high, color=c, lw=2)
            ax.plot(xs, t.hotel_density_percentile, "o", color=c, ms=9, markeredgecolor=SURFACE, markeredgewidth=2,
                    label=name)
        ax.axhline(50, color=INK2, lw=1, ls="--")
        ax.text(2.45, 51.5, "typical cell (50)", ha="right", fontsize=8.5, color=INK2)
        ax.set_xticks(range(len(BANDWIDTHS_KM)), [f"{b} km" for b in BANDWIDTHS_KM])
        ax.set_xlabel("Smoothing distance (bandwidth)")
        ax.set_ylim(0, 100)
        ax.set_title(f"Compared with the {cname}", loc="left", fontsize=11, color=INK)
        tidy_axes(ax)
    axes[0].set_ylabel("Hotel's density percentile")
    axes[0].legend(frameon=False, loc="lower left", fontsize=9)
    footnote(fig, "Dot = estimate, bar = 95% interval from resampling animals. 100 = busiest cell, 0 = emptiest. "
                  "'Area used' = convex hull of the dataset's fixes within the study area.")
    fig.savefig(OUT / "hotel_density_percentile.png", dpi=160)
    plt.close(fig)


def plot_density_maps(keep, hulls, grid: Grid, inside, study, reserve, hotel) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 5))
    for ax, (name, c) in zip(axes, DATASET_COLORS.items()):
        S = keep[name]
        order = np.sort(S[inside])
        rank = np.full(S.shape, np.nan)
        rank[inside] = 100 * np.searchsorted(order, S[inside], side="right") / len(order)
        cmap = LinearSegmentedColormap.from_list("seq", [SURFACE, c])
        im = ax.imshow(rank.T, origin="lower", extent=grid.extent_km, cmap=cmap, vmin=0, vmax=100)
        if reserve.geom_type == "Polygon":
            rx, ry = reserve.exterior.xy
            ax.plot(np.array(rx) / 1000, np.array(ry) / 1000, color=RESERVE_GREEN, lw=1.5)
        hx, hy = hulls[name].intersection(study).exterior.xy
        ax.plot(np.array(hx) / 1000, np.array(hy) / 1000, color=INK2, lw=1, ls="--")
        ax.plot(hotel.x / 1000, hotel.y / 1000, "o", color=HOTEL_PINK, ms=10, markeredgecolor="white", markeredgewidth=2)
        ax.set_title(name, loc="left", fontsize=11, color=INK)
        ax.set_xlabel("UTM 36S east (km)")
        ax.set_aspect("equal")
        fig.colorbar(im, ax=ax, shrink=0.75, label="density percentile within study area")
    axes[0].set_ylabel("UTM 36S north (km)")
    footnote(fig, "Pink dot = hotel; green = Masai Mara National Reserve; dashed grey = area the animals used; "
                  "5 km smoothing, each animal weighted equally.")
    fig.savefig(OUT / "density_maps.png", dpi=160)
    plt.close(fig)


# ---- 4. headline results --------------------------------------------------------------------------
def headline_results(data: dict, overall: dict, dens: pd.DataFrame) -> dict:
    """The numbers quoted in the README, per dataset."""
    out = {}
    for name, df in data.items():
        o = overall[name]
        peak = proximity_summary(df[df.month.isin(PEAK_MONTHS)].assign(all=1), ["all"], RADII_KM)
        al = dens[(dens.dataset == name) & (dens.season == "all months")]
        out[name] = {
            "n_fixes": int(o.n_fixes), "n_animals": int(o.n_animals), "animal_days": int(o.animal_days),
            "pct_animal_days_within_km": {r: o[f"pct_animal_days_{r}km"] for r in RADII_KM},
            "pct_fixes_within_km": {r: o[f"pct_fixes_{r}km"] for r in RADII_KM},
            "animals_within_km": {r: int(o[f"animals_{r}km"]) for r in RADII_KM},
            "jul_sep_pct_animal_days_within_10km": peak.pct_animal_days_10km.iloc[0] if len(peak) else None,
            "hotel_density_percentile_all_months": {
                cname: {f"{int(r.bandwidth_km)}km": [r.hotel_density_percentile, r.ci_low, r.ci_high]
                        for r in al[al.comparison == cname].itertuples()}
                for cname in COMPARISONS},
        }
    return out


def main() -> None:
    OUT.mkdir(exist_ok=True)
    rng = np.random.default_rng(SEED)
    hotel, reserve = load_hotel(), load_reserve()
    data = load_datasets(hotel)

    tabs = proximity_tables(data)
    overall = overall_summary(data)
    print("\n== By year ==")
    print(tabs["year"][["dataset", "year", "n_animals", "pct_animal_days_5km", "pct_animal_days_10km",
                        "animals_10km"]].to_string(index=False))

    study = reserve.buffer(STUDY_BUFFER_M)
    grid = Grid.covering(study, CELL_M)
    inside = grid.mask(study)
    hotel_ij = grid.index(hotel.x, hotel.y)
    print(f"\nStudy area: {inside.sum():,} cells of 1 km (reserve + 30 km buffer); hotel inside: {bool(inside[hotel_ij])}")

    dens, keep, hulls = density_analysis(data, grid, inside, hotel_ij, rng)
    dens.to_csv(OUT / "density_summary.csv", index=False)
    print("\n== Hotel cell density percentile (50 = typical cell of the comparison area) ==")
    print(dens.to_string(index=False))

    plot_by_month(tabs["calendar_month"])
    plot_percentiles(dens)
    plot_density_maps(keep, hulls, grid, inside, study, reserve, hotel)
    path = save_results("overlap", headline_results(data, overall, dens))
    print(f"\nSaved CSVs and 3 charts in {OUT}; headline numbers in {path.name}")


if __name__ == "__main__":
    main()
