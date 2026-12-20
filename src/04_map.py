"""Step 04: interactive map -> outputs/map.html

Layers (toggle top-right): reserve boundary, rivers, roads, lodges, airstrips, distance rings, animal tracks
(colour by animal). A panel (bottom-left) shows a heatmap of either dataset by month or year with live counts
of fixes near the hotel. The panel's JavaScript and CSS live in src/templates/.
"""
import folium
import geopandas as gpd

from common import (HOTEL_PINK, NEW, OLD, OUT, PROC, RADII_KM, RESERVE_GREEN, RIVER_BLUE, UTM36S, WGS84,
                    add_hotel_marker, base_map, inject_app, load_layer, read_template, year_month)

MAIN_ROADS = ["trunk", "primary", "secondary", "tertiary"]
TRACKS_WITHIN_M = 40_000          # minor roads/tracks are drawn only this close to the hotel
TRACK_EVERY = {OLD: 6, NEW: 12}   # draw every Nth fix in the track lines
HEAT_EVERY = {OLD: 2, NEW: 3}     # embed every Nth fix in the heatmap (counts still use every fix)
PALETTE = ["#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4", "#008080", "#9a6324", "#800000",
           "#808000", "#000075", "#f032e6", "#46f0f0", "#bcf60c", "#fabebe", "#aaaaaa"]


def add_context_layers(m, hotel_utm) -> None:
    """Reserve, rivers, roads, lodges, airstrips and distance rings."""
    folium.GeoJson(load_layer("wdpa_mara_reserve"), name="Masai Mara National Reserve",
                   style_function=lambda f: {"color": RESERVE_GREEN, "weight": 2, "fillOpacity": 0.05},
                   tooltip="Masai Mara National Reserve (WDPA)").add_to(m)

    # rivers: named rivers + all 'river' class; streams omitted to keep the file small
    rivers = load_layer("osm_waterways")
    r = rivers[(rivers.waterway == "river") | rivers["name"].notna()]
    folium.GeoJson(r[["name", "geometry"]], name="Rivers",
                   style_function=lambda f: {"color": RIVER_BLUE, "weight": 1.5},
                   tooltip=folium.GeoJsonTooltip(["name"], aliases=["River"])).add_to(m)

    # roads: main roads everywhere, tracks only near the hotel
    roads = load_layer("osm_roads")
    near = roads.to_crs(UTM36S).distance(hotel_utm) < TRACKS_WITHIN_M
    folium.GeoJson(roads[roads.highway.isin(MAIN_ROADS) | near][["highway", "geometry"]], name="Roads & tracks",
                   show=False, style_function=lambda f: {"color": "#8d6e63", "weight": 1},
                   tooltip=folium.GeoJsonTooltip(["highway"])).add_to(m)

    for layer, label, color, default in (("osm_lodges", "Lodges & camps (OSM)", "#f57c00", "unnamed"),
                                         ("osm_airstrips", "Airstrips (OSM)", "#6a1b9a", "airstrip")):
        group = folium.FeatureGroup(name=label, show=False)
        for _, row in load_layer(layer).iterrows():
            c = row.geometry.centroid
            folium.CircleMarker([c.y, c.x], radius=3, color=color, fill=True,
                                tooltip=row.get("name") or default).add_to(group)
        group.add_to(m)


def add_rings(m, lat: float, lon: float) -> None:
    rings = folium.FeatureGroup(name="Hotel distance rings (1/5/10 km)")
    for km in RADII_KM:
        folium.Circle([lat, lon], radius=km * 1000, color=HOTEL_PINK, weight=2, fill=False,
                      dash_array="6", tooltip=f"{km} km").add_to(rings)
    rings.add_to(m)


def add_tracks(m, data: dict) -> None:
    """One polyline per animal per dataset (hidden by default)."""
    for label, df in data.items():
        k = TRACK_EVERY[label]
        tr = folium.FeatureGroup(name=f"Tracks {label} (every {k}th fix)", show=False)
        for i, (name, g) in enumerate(df.groupby("animal")):
            folium.PolyLine(list(zip(g.lat.iloc[::k], g.lon.iloc[::k])), color=PALETTE[i % len(PALETTE)],
                            weight=1.2, opacity=0.7, tooltip=f"{name} ({label})").add_to(tr)
        tr.add_to(m)


def pack_months(df: gpd.GeoDataFrame, hotel_utm, keep_every: int) -> dict:
    """Per year-month: thinned [lat, lon] points + exact counts (all fixes, within 5 km, within 10 km)."""
    df = df.copy()
    df["ym"] = year_month(df)
    d_km = df.to_crs(UTM36S).distance(hotel_utm) / 1000
    df["n5"], df["n10"] = (d_km <= 5), (d_km <= 10)
    months, pts, counts = [], {}, {}
    for ym, g in df.groupby("ym"):
        months.append(ym)
        sub = g.iloc[::keep_every]
        pts[ym] = [[round(a, 3), round(b, 3)] for a, b in zip(sub.lat, sub.lon)]
        counts[ym] = [int(len(g)), int(g.n5.sum()), int(g.n10.sum())]
    return {"months": months, "pts": pts, "counts": counts}


def main() -> None:
    OUT.mkdir(exist_ok=True)
    hotel = load_layer("hotel").geometry.iloc[0]
    hlat, hlon = hotel.y, hotel.x
    hotel_utm = gpd.GeoSeries([hotel], crs=WGS84).to_crs(UTM36S).iloc[0]

    m = base_map(hlat, hlon, with_osm=True)
    add_context_layers(m, hotel_utm)
    add_rings(m, hlat, hlon)

    data = {OLD: gpd.read_file(PROC / "wildebeest_mara.gpkg").sort_values(["animal", "timestamp"]),
            NEW: gpd.read_file(PROC / "wildebeest_serengeti.gpkg").sort_values(["animal", "timestamp"])}
    add_tracks(m, data)

    panel = {"old": {"label": "2010-13 resident Mara wildebeest", **pack_months(data[OLD], hotel_utm, HEAT_EVERY[OLD])},
             "new": {"label": "2019-23 migratory Serengeti wildebeest", **pack_months(data[NEW], hotel_utm, HEAT_EVERY[NEW])}}
    inject_app(m, "map_panel.js", "map_panel.css", panel)

    add_hotel_marker(m, hlat, hlon, popup=f"Hotel pin {hlat:.5f}, {hlon:.5f} (from Google Maps)")
    folium.LayerControl(collapsed=True).add_to(m)
    m.get_root().html.add_child(folium.Element(read_template("map_legend.html")))

    path = OUT / "map.html"
    m.save(path)
    n_heat = sum(len(v) for D in panel.values() for v in D["pts"].values())
    print(f"Saved {path} ({path.stat().st_size / 1e6:.1f} MB); heat points embedded: {n_heat}")


if __name__ == "__main__":
    main()
