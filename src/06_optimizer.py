"""Step 06: site-suitability 'optimizer' -- where does the real hotel rank among candidate sites?

Candidate sites = 1 km cells within the Masai Mara reserve + a 5 km buffer (note: this includes a thin strip
across the Tanzanian border; the model does not know about borders, land tenure or conservancy rules).

Each cell gets five 0-1 'goodness' factors (1 = best for a hotel that wants to avoid wildlife conflict):
  wildlife  1 - percentile of wildebeest use (smoothed GPS density, 5 km)
  river     distance to a major river (0 at the bank, 1 at >= 2 km): avoid riparian corridors / crossings
  road      closeness to a road (1 on a road, 0 at >= 10 km; tracks excluded)
  lodge     closeness to existing lodges (1 at a lodge, 0 at >= 15 km): shared infrastructure
  airstrip  closeness to an airstrip (1 at one, 0 at >= 30 km)
Score = weighted sum of the factors. Weights are adjustable (see outputs/optimizer.html) and tested for
sensitivity with 5,000 random weightings. No slope or land-cover data is used yet.

Outputs: outputs/optimizer_cells.csv, optimizer_sensitivity.csv, optimizer_sensitivity.png, optimizer.html,
         results.json ("optimizer" section)
"""
import folium
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from common import (BLUE, CELL_M, INK, INK2, NEW, OLD, OUT, RESERVE_GREEN, STUDY_BUFFER_M, SURFACE, UTM36S, WGS84,
                    add_hotel_marker, base_map, inject_app, load_gps, load_hotel, load_layer, load_reserve,
                    save_results, setup_matplotlib, tidy_axes)
from geo import Grid, dist_to, mean_surface, percentile_rank

SEED = 7
N_DRAWS = 5000
CANDIDATE_BUFFER_M = 5000
WILDLIFE_BW_KM = 5
PEAK_MONTHS = [7, 8, 9, 10]
# distance (m) at which each factor saturates
RIVER_SAFE_M, ROAD_MAX_M, LODGE_MAX_M, AIR_MAX_M = 2000, 10_000, 15_000, 30_000
FACTORS = ["wildlife", "river", "road", "lodge", "airstrip"]
DEFAULT_WEIGHTS = np.array([0.35, 0.15, 0.20, 0.15, 0.15])

plt = setup_matplotlib()


def load_features() -> dict[str, gpd.GeoDataFrame]:
    """OSM layers in projected metres: major rivers, roads excluding tracks, lodges, airstrips."""
    return {"rivers": load_layer("osm_waterways", UTM36S).query("waterway == 'river'"),
            "roads": load_layer("osm_roads", UTM36S).query("highway != 'track'"),
            "lodges": load_layer("osm_lodges", UTM36S),
            "air": load_layer("osm_airstrips", UTM36S)}


def wildlife_variants(grid: Grid, cand: np.ndarray) -> dict[str, np.ndarray]:
    """Wildlife 'goodness' (1 = least used) on the grid, under four definitions of wildlife use."""
    old, new = load_gps(OLD), load_gps(NEW)
    r_old = percentile_rank(mean_surface(old, grid, WILDLIFE_BW_KM), cand)
    r_new = percentile_rank(mean_surface(new, grid, WILDLIFE_BW_KM), cand)
    r_peak = percentile_rank(mean_surface(new[new.month.isin(PEAK_MONTHS)], grid, WILDLIFE_BW_KM), cand)
    return {"combined": 1 - (r_old + r_new) / 200, "2010-13 only": 1 - r_old / 100,
            "2019-23 only": 1 - r_new / 100, "2019-23 Jul-Oct only": 1 - r_peak / 100}


def distance_factors(d_river, d_road, d_lodge, d_air) -> dict[str, np.ndarray]:
    """Convert distances (m) into 0-1 factors where 1 is best."""
    clip = lambda a: np.clip(a, 0, 1)  # noqa: E731
    return {"river": clip(d_river / RIVER_SAFE_M), "road": 1 - clip(d_road / ROAD_MAX_M),
            "lodge": 1 - clip(d_lodge / LODGE_MAX_M), "airstrip": 1 - clip(d_air / AIR_MAX_M)}


def percentile_of(scores: np.ndarray, idx: int) -> float:
    """% of cells scoring strictly lower than cell idx (100 = better than every other cell)."""
    return float(100 * (scores < scores[idx]).mean())


def sensitivity(F: pd.DataFrame, wild: dict, ii, jj, hot_idx: int, rng):
    """Hotel percentile under N_DRAWS random weightings, for each wildlife definition."""
    draws = rng.dirichlet(np.ones(len(FACTORS)), N_DRAWS)
    rows, pct_combined, corr = [], None, None
    for wname, w in wild.items():
        Fv = F[FACTORS].copy()
        Fv["wildlife"] = w[ii, jj]
        sc = Fv.values @ draws.T
        pct = 100 * (sc < sc[hot_idx]).mean(axis=0)
        rows.append(dict(wildlife_measure=wname, default_weights_pct=round(percentile_of(Fv.values @ DEFAULT_WEIGHTS, hot_idx), 1),
                         random_median=round(np.median(pct), 1), p10=round(np.percentile(pct, 10), 1),
                         p90=round(np.percentile(pct, 90), 1), share_top25=round(100 * (pct >= 75).mean(), 1),
                         share_bottom50=round(100 * (pct < 50).mean(), 1)))
        if wname == "combined":
            pct_combined = pct
            corr = {n: round(float(np.corrcoef(draws[:, k], pct)[0, 1]), 2) for k, n in enumerate(FACTORS)}
    return pd.DataFrame(rows), pct_combined, corr


def plot_sensitivity(pct_combined, default_pct: float, alone: dict, n_cells: int) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.3, 1]})
    ax = axes[0]
    ax.hist(pct_combined, bins=np.arange(0, 105, 5), color=BLUE, edgecolor=SURFACE, linewidth=2)
    ax.axvline(default_pct, color=INK, lw=1.5, ls="--")
    ax.text(default_pct + 1.5, ax.get_ylim()[1] * 0.93, f"default weights: {default_pct:.0f}", fontsize=9, color=INK)
    ax.set_xlabel("Hotel's percentile among candidate sites (100 = best of all)")
    ax.set_ylabel(f"Number of random weightings (of {N_DRAWS:,})")
    ax.set_title("Does the hotel's rank depend on the weights?", loc="left", fontsize=11, color=INK)
    tidy_axes(ax, "y")

    ax = axes[1]
    vals = [alone[n] for n in FACTORS][::-1]
    ax.barh(FACTORS[::-1], vals, color=BLUE, height=0.55)
    ax.axvline(50, color=INK2, lw=1, ls="--")
    for y, v in enumerate(vals):
        ax.text(min(v + 2, 92), y, f"{v:.0f}", va="center", fontsize=9, color=INK)
    ax.set_xlim(0, 100)
    ax.set_xlabel("Hotel's percentile on this factor alone")
    ax.set_title("Where the hotel is strong or weak", loc="left", fontsize=11, color=INK)
    tidy_axes(ax, "x")

    fig.text(0.01, 0.01, f"{n_cells:,} candidate 1 km cells. Factors: wildlife use (penalty), river proximity (penalty), "
             "road / lodge / airstrip access (rewards). No slope or land cover.", fontsize=8.5, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(OUT / "optimizer_sensitivity.png", dpi=160)
    plt.close(fig)


def build_page(F: pd.DataFrame, wild: dict, ii, jj, hot_idx: int, hotel_wgs) -> None:
    """Interactive map with weight sliders (JavaScript in src/templates/optimizer_panel.js)."""
    hl, hlo = hotel_wgs.y, hotel_wgs.x
    variants = list(wild)
    cells = [[float(F.lat[k]), float(F.lon[k])] + [round(float(F[n][k]), 3) for n in FACTORS] +
             [round(float(wild[w][ii[k], jj[k]]), 3) for w in variants[1:]] for k in range(len(F))]
    app = dict(cells=cells, hotel=hot_idx, names=FACTORS, w0=DEFAULT_WEIGHTS.tolist(), wild_variants=variants)

    m = base_map(hl, hlo)
    folium.GeoJson(load_layer("wdpa_mara_reserve"), name="Masai Mara National Reserve",
                   style_function=lambda f: {"color": RESERVE_GREEN, "weight": 2, "fillOpacity": 0}).add_to(m)
    rv = load_layer("osm_waterways").query("waterway == 'river'")[["name", "geometry"]]
    folium.GeoJson(rv, name="Rivers", style_function=lambda f: {"color": "#1e88e5", "weight": 1.2}).add_to(m)
    add_hotel_marker(m, hl, hlo)
    folium.LayerControl(collapsed=True).add_to(m)
    inject_app(m, "optimizer_panel.js", "optimizer_panel.css", app)
    m.save(OUT / "optimizer.html")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    rng = np.random.default_rng(SEED)
    hotel, reserve, feat = load_hotel(), load_reserve(), load_features()

    # grid over the study area (wildlife surfaces need the surroundings); candidates = reserve + 5 km
    study = reserve.buffer(STUDY_BUFFER_M)
    grid = Grid.covering(study, CELL_M)
    cand = grid.mask(reserve.buffer(CANDIDATE_BUFFER_M))
    hi, hj = grid.index(hotel.x, hotel.y)
    print(f"Candidate cells: {cand.sum():,} (1 km each); hotel cell is a candidate: {bool(cand[hi, hj])}")
    if not cand[hi, hj]:
        raise SystemExit("The hotel's cell is not a candidate site -- check the hotel pin and reserve boundary.")

    wild = wildlife_variants(grid, cand)

    ii, jj = np.where(cand)
    pts = shapely.points(grid.CX[ii, jj], grid.CY[ii, jj])
    F = pd.DataFrame({"wildlife": wild["combined"][ii, jj],
                      **distance_factors(dist_to(feat["rivers"], pts), dist_to(feat["roads"], pts),
                                         dist_to(feat["lodges"], pts), dist_to(feat["air"], pts))})
    hot_idx = int(np.where((ii == hi) & (jj == hj))[0][0])

    hp = shapely.points([hotel.x], [hotel.y])  # the hotel's exact position, not its cell centre
    exact = {k: float(dist_to(feat[k], hp)[0]) for k in ("rivers", "roads", "lodges", "air")}
    print(f"Hotel exact distances: river {exact['rivers']:.0f} m, road {exact['roads']:.0f} m, "
          f"lodge {exact['lodges']:.0f} m, airstrip {exact['air'] / 1000:.1f} km")

    score0 = F.values @ DEFAULT_WEIGHTS
    default_pct = percentile_of(score0, hot_idx)
    F["score"] = score0
    F["rank"] = (-score0).argsort().argsort() + 1
    lonlat = gpd.GeoSeries(pts, crs=UTM36S).to_crs(WGS84)
    F["lat"], F["lon"] = lonlat.y.values.round(5), lonlat.x.values.round(5)
    F["is_hotel_cell"] = False
    F.loc[hot_idx, "is_hotel_cell"] = True
    F.round(4).to_csv(OUT / "optimizer_cells.csv", index=False)

    hotel_rank = int(F.loc[hot_idx, "rank"])
    alone = {n: round(percentile_of(F[n].values, hot_idx), 1) for n in FACTORS}
    print(f"\n== Default weights {dict(zip(FACTORS, DEFAULT_WEIGHTS.tolist()))} ==")
    print(f"Hotel cell: rank {hotel_rank} of {len(F)} (best = 1) -> better than {default_pct:.0f}% of cells")
    print("Hotel cell factor values (1 = best):", {k: float(v) for k, v in F.loc[hot_idx, FACTORS].round(2).items()})
    print("Hotel percentile on each factor alone (100 = better than all other cells):")
    print("  ", alone)
    print("\nTop 8 cells by default score (model output only; includes cells near the border):")
    print(F.nsmallest(8, "rank")[["rank", "lat", "lon"] + FACTORS].round(2).to_string(index=False))

    sens, pct_combined, corr = sensitivity(F, wild, ii, jj, hot_idx, rng)
    sens.to_csv(OUT / "optimizer_sensitivity.csv", index=False)
    print(f"\n== Sensitivity: hotel percentile (100 = better than every other cell) over {N_DRAWS:,} random weightings ==")
    print(sens.to_string(index=False))
    print("Correlation of each weight with the hotel's percentile (combined wildlife):", corr)

    plot_sensitivity(pct_combined, default_pct, alone, len(F))
    build_page(F, wild, ii, jj, hot_idx, gpd.GeoSeries([hotel], crs=UTM36S).to_crs(WGS84).iloc[0])

    path = save_results("optimizer", {
        "n_candidate_cells": len(F), "default_weights": dict(zip(FACTORS, DEFAULT_WEIGHTS)),
        "hotel_rank": hotel_rank, "hotel_better_than_pct": round(default_pct, 1),
        "hotel_factor_values": F.loc[hot_idx, FACTORS].round(3).to_dict(),
        "hotel_percentile_per_factor": alone,
        "hotel_exact_distance_m": {"river": round(exact["rivers"]), "road": round(exact["roads"]),
                                   "lodge": round(exact["lodges"]), "airstrip": round(exact["air"])},
        "sensitivity": sens.to_dict(orient="records"), "weight_correlation_with_hotel_pct": corr,
    })
    print(f"\nSaved optimizer_cells.csv, optimizer_sensitivity.csv/.png, optimizer.html "
          f"({(OUT / 'optimizer.html').stat().st_size / 1e6:.1f} MB); headline numbers in {path.name}")


if __name__ == "__main__":
    main()
