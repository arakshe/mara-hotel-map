"""Step 3a: save the hotel's location as GeoJSON.

OpenStreetMap has no entry for this hotel, so the coordinates come from Google Maps
(right-click the pin -> copy coordinates). Usage:

    python src/01_hotel_location.py LAT LON
"""
import sys
from pathlib import Path

import geopandas as gpd
from shapely.geometry import Point

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "processed" / "hotel.geojson"

if len(sys.argv) != 3:
    sys.exit("Usage: python src/01_hotel_location.py LAT LON")

lat, lon = float(sys.argv[1]), float(sys.argv[2])
if not (-3 < lat < 0 and 34 < lon < 36):
    sys.exit(f"({lat}, {lon}) is outside the Mara region -- check lat/lon order.")

gdf = gpd.GeoDataFrame(
    {"name": ["The Ritz-Carlton, Masai Mara Safari Camp"], "source": ["google-maps-manual"]},
    geometry=[Point(lon, lat)],
    crs="EPSG:4326",
)
OUT.parent.mkdir(parents=True, exist_ok=True)
gdf.to_file(OUT, driver="GeoJSON")
print(f"Saved {OUT}")
print(f"lat={lat:.6f} lon={lon:.6f}")
print(f"Verify: https://www.google.com/maps?q={lat},{lon}")
