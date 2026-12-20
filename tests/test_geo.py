"""Unit tests for the spatial functions in src/geo.py, using small hand-made inputs."""
import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import shapely
from shapely.geometry import LineString, Point, box

from geo import (Grid, animal_surfaces, cell_percentile, dist_to, hull_mask, in_mara_region, percentile_rank,
                 proximity_summary, step_stats)


# ---- in_mara_region -------------------------------------------------------------------------------
def test_hotel_pin_is_in_region():
    assert in_mara_region(-1.555882, 35.031027)


def test_swapped_lat_lon_is_rejected():
    assert not in_mara_region(35.031027, -1.555882)


# ---- Grid -----------------------------------------------------------------------------------------
@pytest.fixture
def grid():
    return Grid(0, 0, 10_000, 5_000, cell=1000)  # 10 x 5 cells of 1 km


def test_grid_shape_and_centres(grid):
    assert grid.shape == (10, 5)
    assert grid.CX[0, 0] == 500 and grid.CY[0, 0] == 500
    assert grid.CX[9, 4] == 9500 and grid.CY[9, 4] == 4500


def test_grid_index_finds_containing_cell(grid):
    assert grid.index(500, 500) == (0, 0)
    assert grid.index(2999, 1001) == (2, 1)


def test_grid_mask_counts_cells_inside_polygon(grid):
    assert grid.mask(box(0, 0, 3000, 2000)).sum() == 6  # 3 x 2 cell centres


def test_grid_histogram_ignores_points_outside(grid):
    h = grid.histogram([500, 500, 1500, -100], [500, 500, 500, 500])
    assert h[0, 0] == 2 and h[1, 0] == 1 and h.sum() == 3


# ---- dist_to --------------------------------------------------------------------------------------
def test_dist_to_points():
    gdf = gpd.GeoDataFrame(geometry=[Point(0, 0), Point(100, 0)])
    d = dist_to(gdf, shapely.points([10, 90, 50], [0, 0, 0]))
    np.testing.assert_allclose(d, [10, 10, 50])


def test_dist_to_line_is_perpendicular_distance():
    gdf = gpd.GeoDataFrame(geometry=[LineString([(0, 0), (1000, 0)])])
    np.testing.assert_allclose(dist_to(gdf, shapely.points([500], [300])), [300])


def test_dist_to_polygons_uses_centroid():
    gdf = gpd.GeoDataFrame(geometry=[box(0, 0, 100, 100)])  # centroid (50, 50)
    np.testing.assert_allclose(dist_to(gdf, shapely.points([50], [50])), [0])


# ---- density surfaces -----------------------------------------------------------------------------
def gps(points_per_animal: dict) -> pd.DataFrame:
    rows = [{"animal": a, "x": x, "y": y} for a, pts in points_per_animal.items() for x, y in pts]
    return pd.DataFrame(rows)


def test_each_animal_has_equal_weight(grid):
    # animal A has 1 fix, animal B has 100: each surface still sums to 1 before averaging
    df = gps({"A": [(500, 500)], "B": [(9500, 4500)] * 100})
    S = animal_surfaces(df, grid, bw_km=0.001)  # tiny bandwidth: no smoothing loss
    assert S.shape == (2, 10, 5)
    np.testing.assert_allclose(S.sum(axis=(1, 2)), [1, 1])
    mean = S.mean(axis=0)
    assert mean[0, 0] == pytest.approx(mean[9, 4])


def test_animals_off_grid_are_skipped(grid):
    df = gps({"A": [(500, 500)], "far": [(1e6, 1e6)]})
    assert len(animal_surfaces(df, grid, bw_km=1)) == 1


def test_percentile_rank_range():
    surface = np.arange(10, dtype=float).reshape(5, 2)
    mask = np.ones_like(surface, dtype=bool)
    r = percentile_rank(surface, mask)
    assert r.min() == pytest.approx(10) and r.max() == pytest.approx(100)


def test_cell_percentile_busiest_and_emptiest():
    surface = np.array([[0.0, 1.0], [2.0, 3.0]])
    mask = np.ones_like(surface, dtype=bool)
    assert cell_percentile(surface, mask, (1, 1))[0] == 100
    assert cell_percentile(surface, mask, (0, 0))[0] == 25
    assert cell_percentile(surface, mask, (1, 1))[1] == pytest.approx(3 / 1.5)


def test_hull_mask_restricted_to_within(grid):
    df = gps({"A": [(0, 0), (4000, 0), (4000, 4000), (0, 4000)]})
    within = np.zeros(grid.shape, dtype=bool)
    within[:2, :] = True
    mask, hull = hull_mask(df, grid, within, every=1)
    assert hull.area == pytest.approx(16e6)
    assert mask.sum() == 8 and not mask[2:, :].any()


# ---- proximity_summary ----------------------------------------------------------------------------
def test_proximity_counts_animal_days_not_fixes():
    # animal A: day 1 has one fix at 0.5 km and three far fixes -> 1 of 2 animal-days within 1 km
    df = pd.DataFrame({
        "animal": ["A"] * 5 + ["B"],
        "date": ["d1", "d1", "d1", "d1", "d2", "d1"],
        "d_km": [0.5, 20, 20, 20, 20, 8],
        "g": 1,
    })
    r = proximity_summary(df, ["g"], radii=(1, 10)).iloc[0]
    assert r.n_fixes == 6 and r.n_animals == 2 and r.animal_days == 3
    assert r.pct_fixes_1km == pytest.approx(100 / 6, abs=0.01)
    assert r.pct_animal_days_1km == pytest.approx(100 / 3, abs=0.01)
    assert r.animals_1km == 1 and r.animals_10km == 2


def test_point_exactly_on_radius_counts_as_within():
    df = pd.DataFrame({"animal": ["A"], "date": ["d1"], "d_km": [5.0], "g": 1})
    assert proximity_summary(df, ["g"], radii=(5,)).iloc[0].pct_fixes_5km == 100


# ---- step_stats -----------------------------------------------------------------------------------
def test_step_stats_speed_per_animal_and_original_order():
    t = pd.to_datetime(["2020-01-01 00:00", "2020-01-01 02:00", "2020-01-01 01:00", "2020-01-01 00:00"])
    df = pd.DataFrame({"x": [0, 20_000, 10_000, 0], "y": [0, 0, 0, 0], "t": t, "animal": ["A", "A", "A", "B"]},
                      index=[10, 11, 12, 13])
    s = step_stats(df.x, df.y, df.t, df.animal)
    assert list(s.index) == [10, 11, 12, 13]
    assert np.isnan(s.speed_kmh[10]) and np.isnan(s.speed_kmh[13])  # first fix of each animal
    assert s.speed_kmh[12] == pytest.approx(10) and s.speed_kmh[11] == pytest.approx(10)
    assert s.hours[11] == pytest.approx(1)
