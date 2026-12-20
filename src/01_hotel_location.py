"""Step 01: save the hotel's location as GeoJSON (data/processed/hotel.geojson).

OpenStreetMap has no entry for this hotel, so the coordinates come from a Google Maps pin
(right-click the pin -> copy coordinates). With no arguments the project's saved pin is used:

    python src/01_hotel_location.py              # uses HOTEL_PIN from common.py
    python src/01_hotel_location.py LAT LON      # use a different pin
"""
import argparse
import sys

import geopandas as gpd
from shapely.geometry import Point

from common import HOTEL_NAME, HOTEL_PIN, PROC, WGS84
from geo import in_mara_region

OUT = PROC / "hotel.geojson"


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("lat", type=float, nargs="?", default=HOTEL_PIN[0], help="latitude (negative = south)")
    p.add_argument("lon", type=float, nargs="?", default=HOTEL_PIN[1], help="longitude")
    return p.parse_args(argv)


def main(argv=None) -> None:
    args = parse_args(argv)
    lat, lon = args.lat, args.lon
    if not in_mara_region(lat, lon):
        sys.exit(f"({lat}, {lon}) is outside the Mara region -- check lat/lon order.")

    gdf = gpd.GeoDataFrame({"name": [HOTEL_NAME], "source": ["google-maps-manual"]},
                           geometry=[Point(lon, lat)], crs=WGS84)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(OUT, driver="GeoJSON")
    print(f"Saved {OUT}")
    print(f"lat={lat:.6f} lon={lon:.6f}")
    print(f"Verify: https://www.google.com/maps?q={lat},{lon}")


if __name__ == "__main__":
    main()
