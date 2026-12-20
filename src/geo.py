"""Spatial analysis functions shared by the overlap (05) and optimizer (06) steps.

All coordinates here are projected metres (UTM 36S). Functions take plain inputs and return plain
outputs, with no file access, so they can be unit-tested (see tests/test_geo.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import shapely
from scipy.ndimage import gaussian_filter


def in_mara_region(lat: float, lon: float) -> bool:
    """Rough sanity check that a coordinate is in the Mara area (catches swapped lat/lon)."""
    return -3 < lat < 0 and 34 < lon < 36


@dataclass
class Grid:
    """A regular grid of square cells covering a bounding box.

    xe/ye are cell edges; CX/CY are cell centres as 2-D arrays indexed [i, j] = [x, y].
    """

    x0: float
    y0: float
    x1: float
    y1: float
    cell: float = 1000.0
    xe: np.ndarray = field(init=False, repr=False)
    ye: np.ndarray = field(init=False, repr=False)
    CX: np.ndarray = field(init=False, repr=False)
    CY: np.ndarray = field(init=False, repr=False)

    def __post_init__(self):
        self.xe = np.arange(self.x0, self.x1 + self.cell, self.cell)
        self.ye = np.arange(self.y0, self.y1 + self.cell, self.cell)
        cx, cy = (self.xe[:-1] + self.xe[1:]) / 2, (self.ye[:-1] + self.ye[1:]) / 2
        self.CX, self.CY = np.meshgrid(cx, cy, indexing="ij")

    @classmethod
    def covering(cls, geom, cell: float = 1000.0) -> "Grid":
        """A grid over the bounding box of a shapely geometry."""
        return cls(*geom.bounds, cell=cell)

    @property
    def shape(self) -> tuple[int, int]:
        return self.CX.shape

    @property
    def extent_km(self) -> list[float]:
        """[x0, x1, y0, y1] in km, for matplotlib imshow."""
        return [self.x0 / 1000, self.x1 / 1000, self.y0 / 1000, self.y1 / 1000]

    def index(self, x: float, y: float) -> tuple[int, int]:
        """The (i, j) cell containing point (x, y)."""
        return int((x - self.x0) // self.cell), int((y - self.y0) // self.cell)

    def mask(self, geom) -> np.ndarray:
        """Boolean array: True where the cell centre falls inside geom."""
        return shapely.contains_xy(geom, self.CX, self.CY)

    def histogram(self, x, y) -> np.ndarray:
        """Count of points per cell (points outside the grid are ignored)."""
        h, _, _ = np.histogram2d(x, y, bins=[self.xe, self.ye])
        return h


def dist_to(gdf, pts) -> np.ndarray:
    """Distance (layer units) from each point in pts to the nearest feature in gdf.

    Polygons (e.g. lodges mapped as building outlines) are measured to their centroid.
    """
    geoms = gdf.geometry.values
    if gdf.geom_type.isin(["Polygon", "MultiPolygon"]).any():
        geoms = np.array([g.centroid for g in geoms])
    tree = shapely.STRtree(geoms)
    _, d = tree.query_nearest(pts, return_distance=True, all_matches=False)
    return d


def animal_surfaces(df: pd.DataFrame, grid: Grid, bw_km: float) -> np.ndarray:
    """One Gaussian-smoothed use surface per animal, each scaled to sum to 1 (before smoothing losses).

    Scaling per animal means every animal counts equally, however many fixes its collar recorded.
    Returns an array of shape (n_animals, nx, ny); animals with no fixes on the grid are skipped.
    """
    out = []
    for _, g in df.groupby("animal"):
        h = grid.histogram(g.x, g.y)
        if h.sum() == 0:
            continue
        s = gaussian_filter(h, sigma=bw_km * 1000 / grid.cell, mode="constant")
        out.append(s / h.sum())
    return np.array(out)


def mean_surface(df: pd.DataFrame, grid: Grid, bw_km: float) -> np.ndarray:
    """Average of the per-animal use surfaces."""
    return animal_surfaces(df, grid, bw_km).mean(axis=0)


def percentile_rank(surface: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Percentile (0-100] of every cell's value relative to the cells inside mask."""
    v = surface[mask]
    return 100 * np.searchsorted(np.sort(v), surface, side="right") / len(v)


def cell_percentile(surface: np.ndarray, mask: np.ndarray, ij: tuple[int, int]) -> tuple[float, float]:
    """For cell ij: (% of masked cells with value <= it, its value / mean of masked cells)."""
    v = surface[mask]
    return 100 * (v <= surface[ij]).mean(), surface[ij] / v.mean()


def hull_mask(df: pd.DataFrame, grid: Grid, within: np.ndarray, every: int = 20):
    """Cells inside the convex hull of the fixes (the area the animals used), restricted to `within`.

    Uses every Nth fix to build the hull (the hull is the same in practice and much faster).
    Returns (mask, hull).
    """
    hull = shapely.MultiPoint(np.c_[df.x.values[::every], df.y.values[::every]]).convex_hull
    return within & grid.mask(hull), hull


def proximity_summary(df: pd.DataFrame, keys: list[str], radii=(1, 5, 10)) -> pd.DataFrame:
    """Per group: fixes, animals, animal-days, and the share of each within each radius of the hotel.

    Needs columns animal, date and d_km (distance to the hotel in km). An animal-day counts as "within r"
    if any of that animal's fixes that day was within r, which is robust to uneven fix schedules.
    """
    rows = []
    for k, g in df.groupby(keys):
        k = k if isinstance(k, tuple) else (k,)
        r = dict(zip(keys, k))
        ad = g.groupby(["animal", "date"]).d_km.min().reset_index()
        r.update(n_fixes=len(g), n_animals=g.animal.nunique(), animal_days=len(ad))
        for rad in radii:
            r[f"pct_fixes_{rad}km"] = round(100 * (g.d_km <= rad).mean(), 2)
            r[f"pct_animal_days_{rad}km"] = round(100 * (ad.d_km <= rad).mean(), 2)
            r[f"animals_{rad}km"] = g[g.d_km <= rad].animal.nunique()
        rows.append(r)
    return pd.DataFrame(rows)


def step_stats(x: pd.Series, y: pd.Series, t: pd.Series, animal: pd.Series) -> pd.DataFrame:
    """Hours and speed (km/h) since each fix's previous fix of the same animal.

    Inputs are aligned Series (x/y in metres, t timestamps). The result has the same index as the inputs,
    with NaN for each animal's first fix.
    """
    d = pd.DataFrame({"x": x, "y": y, "t": t, "animal": animal}).sort_values(["animal", "t"])
    grp = d.groupby("animal")
    dist_m = np.hypot(d.x - grp.x.shift(), d.y - grp.y.shift())
    hours = grp.t.diff().dt.total_seconds() / 3600
    return pd.DataFrame({"hours": hours, "speed_kmh": dist_m / 1000 / hours}).reindex(x.index)
