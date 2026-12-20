"""Shared paths, constants, loaders and styling used by every pipeline step.

Keeping these in one place means a change (a new data folder, a different projection, a colour)
is made once instead of in nine scripts.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd

# ---- paths ----------------------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
OUT = ROOT / "outputs"
TEMPLATES = Path(__file__).resolve().parent / "templates"
RESULTS_FILE = OUT / "results.json"

# ---- coordinate reference systems -----------------------------------------------------------------
WGS84 = 4326    # longitude / latitude, used for storage and web maps
UTM36S = 32736  # UTM zone 36S, metres; used for every distance and grid calculation

# ---- study constants ------------------------------------------------------------------------------
HOTEL_NAME = "The Ritz-Carlton, Masai Mara Safari Camp"
HOTEL_PIN = (-1.555882, 35.031027)  # (lat, lon) manual Google Maps pin; OSM has no entry
RADII_KM = (1, 5, 10)               # distance rings around the hotel
CELL_M = 1000.0                     # grid cell size for density surfaces and the optimizer
STUDY_BUFFER_M = 30_000             # study area = reserve + this buffer
MAX_PLAUSIBLE_SPEED_KMH = 15        # faster moves between fixes are flagged as likely GPS errors

OLD = "2010-13 resident Mara"
NEW = "2019-23 migratory Serengeti"
GPS_FILES = {OLD: "wildebeest_mara", NEW: "wildebeest_serengeti"}

# ---- colours --------------------------------------------------------------------------------------
BLUE, ORANGE = "#2a78d6", "#eb6834"
SURFACE, INK, INK2, GRID_COLOR = "#fcfcfb", "#0b0b0b", "#52514e", "#e3e2de"
HOTEL_PINK, RESERVE_GREEN, RIVER_BLUE = "#d81b60", "#2e7d32", "#1e88e5"
DATASET_COLORS = {OLD: BLUE, NEW: ORANGE}

ESRI_STREET = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}"
ESRI_IMAGERY = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"


# ---- loaders --------------------------------------------------------------------------------------
def load_layer(name: str, crs: int | None = None) -> gpd.GeoDataFrame:
    """Read data/processed/<name>.geojson, optionally reprojected."""
    gdf = gpd.read_file(PROC / f"{name}.geojson")
    return gdf.to_crs(crs) if crs is not None else gdf


def load_hotel(crs: int = UTM36S):
    """The hotel location as a single shapely Point in the given CRS."""
    return load_layer("hotel", crs).geometry.iloc[0]


def load_reserve(crs: int = UTM36S):
    """The Masai Mara National Reserve boundary as a single shapely geometry."""
    return load_layer("wdpa_mara_reserve", crs).geometry.iloc[0]


def load_gps(dataset: str) -> pd.DataFrame:
    """A cleaned GPS table (one of GPS_FILES) with projected x/y columns in metres added."""
    d = pd.read_csv(PROC / f"{GPS_FILES[dataset]}.csv", parse_dates=["timestamp"])
    g = gpd.GeoSeries(gpd.points_from_xy(d.lon, d.lat), crs=WGS84).to_crs(UTM36S)
    d["x"], d["y"] = g.x.values, g.y.values
    return d


def year_month(df: pd.DataFrame) -> pd.Series:
    """'YYYY-MM' labels from integer year and month columns."""
    return df.year.astype(str) + "-" + df.month.astype(str).str.zfill(2)


# ---- results file ---------------------------------------------------------------------------------
def _plain(value: Any) -> Any:
    """Convert numpy scalars and arrays (recursively) to types json can write."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, np.ndarray):
        return _plain(value.tolist())
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    return value


def save_results(section: str, values: dict, path: Path | None = None) -> Path:
    """Write one section of the headline results to outputs/results.json, keeping other sections.

    Every number quoted in the README should come from this file, so it can be traced to code.
    """
    path = path or RESULTS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(path.read_text()) if path.exists() else {}
    data[section] = _plain(values)
    path.write_text(json.dumps(data, indent=2) + "\n")
    return path


# ---- charts ---------------------------------------------------------------------------------------
def setup_matplotlib():
    """Use a non-interactive backend and the project's chart style; returns pyplot."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.family": "sans-serif", "axes.edgecolor": INK2, "text.color": INK,
                         "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                         "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "font.size": 10})
    return plt


def tidy_axes(ax, grid_axis: str = "y") -> None:
    """Remove the top/right frame and add light gridlines behind the data."""
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis=grid_axis, color=GRID_COLOR, lw=0.8)
    ax.set_axisbelow(True)


# ---- web maps -------------------------------------------------------------------------------------
def read_template(name: str) -> str:
    """Text of a file in src/templates/ (the JavaScript, CSS and HTML injected into the maps)."""
    return (TEMPLATES / name).read_text()


def base_map(lat: float, lon: float, with_osm: bool = False):
    """A folium map centred on (lat, lon) with Esri street and satellite base layers.

    OSM's tile server blocks pages opened from a local file (403) and CARTO needs an API key, so Esri is
    the default. The OSM layer is optional and works once the page is hosted online.
    """
    import folium

    m = folium.Map(location=[lat, lon], zoom_start=10, tiles=None, control_scale=True)
    folium.TileLayer(ESRI_STREET, attr="Tiles &copy; Esri", name="Street map (Esri)").add_to(m)
    if with_osm:
        folium.TileLayer("OpenStreetMap", name="OpenStreetMap (hosted pages only)", show=False).add_to(m)
    folium.TileLayer(ESRI_IMAGERY, attr="Esri World Imagery", name="Satellite", show=False).add_to(m)
    return m


def add_hotel_marker(m, lat: float, lon: float, popup: str | None = None) -> None:
    """Plain circle marker (the default pin icon needs an online icon font that doesn't always load)."""
    import folium

    folium.CircleMarker([lat, lon], radius=9, color="white", weight=3, fill=True, fill_color=HOTEL_PINK,
                        fill_opacity=1, tooltip=HOTEL_NAME, popup=popup).add_to(m)


def inject_app(m, js_template: str, css_template: str, data: dict) -> None:
    """Add a CSS file and a JavaScript panel to a folium map, filling in the map name and data."""
    import folium

    css = read_template(css_template)
    js = read_template(js_template)
    m.get_root().header.add_child(folium.Element(f"<style>\n{css}</style>"))
    m.get_root().script.add_child(folium.Element(
        js.replace("__MAP__", m.get_name()).replace("__DATA__", json.dumps(data, separators=(",", ":")))))
