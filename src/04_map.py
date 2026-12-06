"""Step 5: interactive map -> outputs/map.html

Layers (toggle top-right): reserve boundary, rivers, roads, lodges, airstrips, distance rings,
animal tracks (colour by animal), heatmap (all months), heatmap by month (slider).
"""
from pathlib import Path

import folium
import geopandas as gpd
import pandas as pd
from folium.plugins import HeatMap, HeatMapWithTime

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
OUT = ROOT / "outputs"
OUT.mkdir(exist_ok=True)

hotel = gpd.read_file(PROC / "hotel.geojson")
hlon, hlat = hotel.geometry.iloc[0].x, hotel.geometry.iloc[0].y
reserve = gpd.read_file(PROC / "wdpa_mara_reserve.geojson")
pts = gpd.read_file(PROC / "wildebeest_mara.gpkg")
rivers = gpd.read_file(PROC / "osm_waterways.geojson")
roads = gpd.read_file(PROC / "osm_roads.geojson")
lodges = gpd.read_file(PROC / "osm_lodges.geojson")
air = gpd.read_file(PROC / "osm_airstrips.geojson")

m = folium.Map(location=[hlat, hlon], zoom_start=10, tiles=None, control_scale=True)
# Base maps. OSM's tile server blocks pages opened from a local file (403) and CARTO now needs an API
# key, so Esri tiles are the default; OSM is optional and works once the page is hosted online.
folium.TileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    attr="Tiles &copy; Esri", name="Street map (Esri)",
).add_to(m)
folium.TileLayer("OpenStreetMap", name="OpenStreetMap (hosted pages only)", show=False).add_to(m)
folium.TileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attr="Esri World Imagery", name="Satellite", show=False,
).add_to(m)

# reserve
folium.GeoJson(reserve, name="Masai Mara National Reserve",
               style_function=lambda f: {"color": "#2e7d32", "weight": 2, "fillOpacity": 0.05},
               tooltip="Masai Mara National Reserve (WDPA)").add_to(m)

# rivers: named rivers + all 'river' class; streams omitted to keep the file small
r = rivers[(rivers.waterway == "river") | rivers["name"].notna()]
folium.GeoJson(r[["name", "geometry"]], name="Rivers",
               style_function=lambda f: {"color": "#1e88e5", "weight": 1.5},
               tooltip=folium.GeoJsonTooltip(["name"], aliases=["River"])).add_to(m)

# roads: main roads everywhere, tracks only near the hotel
rd = roads.to_crs(32736)
hp = gpd.GeoSeries([hotel.geometry.iloc[0]], crs=4326).to_crs(32736).iloc[0]
main = roads.highway.isin(["trunk", "primary", "secondary", "tertiary"])
near = rd.distance(hp) < 40000
folium.GeoJson(roads[main | near][["highway", "geometry"]], name="Roads & tracks", show=False,
               style_function=lambda f: {"color": "#8d6e63", "weight": 1},
               tooltip=folium.GeoJsonTooltip(["highway"])).add_to(m)

# lodges and airstrips as points
lg = folium.FeatureGroup(name="Lodges & camps (OSM)", show=False)
for _, row in lodges.iterrows():
    c = row.geometry.centroid
    folium.CircleMarker([c.y, c.x], radius=3, color="#f57c00", fill=True,
                        tooltip=row.get("name") or "unnamed").add_to(lg)
lg.add_to(m)
ag = folium.FeatureGroup(name="Airstrips (OSM)", show=False)
for _, row in air.iterrows():
    c = row.geometry.centroid
    folium.CircleMarker([c.y, c.x], radius=3, color="#6a1b9a", fill=True,
                        tooltip=row.get("name") or "airstrip").add_to(ag)
ag.add_to(m)

# distance rings
rings = folium.FeatureGroup(name="Hotel distance rings (1/5/10 km)")
for km in (1, 5, 10):
    folium.Circle([hlat, hlon], radius=km * 1000, color="#d81b60", weight=2, fill=False,
                  dash_array="6", tooltip=f"{km} km").add_to(rings)
rings.add_to(m)

# --- animal data: two datasets ---------------------------------------------------------
OLD = "2010-13 resident Mara"
NEW = "2019-23 migratory Serengeti"
old = pts.sort_values(["animal", "timestamp"]).copy()
new = gpd.read_file(PROC / "wildebeest_serengeti.gpkg").sort_values(["animal", "timestamp"]).copy()
STEP = {OLD: 5, NEW: 8}  # heatmap thinning: keep every Nth fix (keeps file size down)

palette = ["#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4", "#008080", "#9a6324", "#800000",
           "#808000", "#000075", "#f032e6", "#46f0f0", "#bcf60c", "#fabebe", "#aaaaaa"]
for label, df, k in ((OLD, old, 6), (NEW, new, 12)):
    tr = folium.FeatureGroup(name=f"Tracks {label} (every {k}th fix)", show=False)
    for i, (name, g) in enumerate(df.groupby("animal")):
        folium.PolyLine(list(zip(g.lat.iloc[::k], g.lon.iloc[::k])), color=palette[i % len(palette)],
                        weight=1.2, opacity=0.7, tooltip=f"{name} ({label})").add_to(tr)
    tr.add_to(m)

# --- time-slider panel (replaces per-year layers): data embedded compactly, drawn with leaflet.heat ----
import json

hp_ = gpd.GeoSeries([hotel.geometry.iloc[0]], crs=4326).to_crs(32736).iloc[0]


def pack(df, keep_every):
    """Per year-month: thinned [lat, lon] points + exact counts (all fixes, within 5 km, within 10 km)."""
    df = df.copy()
    df["ym"] = df.year.astype(str) + "-" + df.month.astype(str).str.zfill(2)
    d_km = df.to_crs(32736).distance(hp_) / 1000
    df["n5"], df["n10"] = (d_km <= 5), (d_km <= 10)
    months, pts_, counts = [], {}, {}
    for ym, g in df.groupby("ym"):
        months.append(ym)
        sub = g.iloc[::keep_every]
        pts_[ym] = [[round(a, 3), round(b, 3)] for a, b in zip(sub.lat, sub.lon)]
        counts[ym] = [int(len(g)), int(g.n5.sum()), int(g.n10.sum())]
    return {"months": months, "pts": pts_, "counts": counts}


DATA = {
    "old": {"label": "2010-13 resident Mara wildebeest", **pack(old, 2)},
    "new": {"label": "2019-23 migratory Serengeti wildebeest", **pack(new, 3)},
}

PANEL_JS = r"""
window.addEventListener("load", function () {
  var map = __MAP__;
  var DATA = __DATA__;
  var MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  var COL = {old: {0.25:'#c6dbef',0.55:'#6baed6',1:'#08519c'}, new: {0.25:'#fdd0a2',0.55:'#fd8d3c',1:'#a63603'}};
  var ds = 'old', idx = 0, win = 'month', heat = null, timer = null;
  function lab(ym){ var p = ym.split('-'); return MON[+p[1]-1] + ' ' + p[0]; }
  function inWin(j, months){
    if (win === 'all') return true;
    if (win === 'month') return j === idx;
    if (win === 'year') return months[j].slice(0,4) === months[idx].slice(0,4);
    return j <= idx;  // upto
  }
  function draw(){
    var D = DATA[ds], pts = [], tot = 0, n5 = 0, n10 = 0, first = null, last = null;
    for (var j = 0; j < D.months.length; j++) {
      if (!inWin(j, D.months)) continue;
      var ym = D.months[j];
      Array.prototype.push.apply(pts, D.pts[ym]);
      tot += D.counts[ym][0]; n5 += D.counts[ym][1]; n10 += D.counts[ym][2];
      if (first === null) first = ym; last = ym;
    }
    if (heat) map.removeLayer(heat);
    heat = L.heatLayer(pts, {radius: 8, blur: 12, minOpacity: 0.3, gradient: COL[ds]}).addTo(map);
    var when = win === 'all' ? 'All dates (' + lab(D.months[0]) + ' to ' + lab(D.months[D.months.length-1]) + ')'
             : win === 'month' ? lab(D.months[idx])
             : win === 'year' ? 'All of ' + D.months[idx].slice(0,4) + ' in this dataset'
             : lab(first) + ' to ' + lab(last);
    document.getElementById('tp-when').textContent = when;
    document.getElementById('tp-counts').innerHTML = 'GPS fixes shown: <b>' + tot.toLocaleString() + '</b><br>' +
      'within 5 km of hotel: <b>' + n5.toLocaleString() + '</b> (' + (tot ? (100*n5/tot).toFixed(1) : '0') + '%)<br>' +
      'within 10 km of hotel: <b>' + n10.toLocaleString() + '</b> (' + (tot ? (100*n10/tot).toFixed(1) : '0') + '%)';
    document.getElementById('tp-slider').disabled = (win === 'all');
  }
  function setDs(k){
    ds = k; idx = 0; var s = document.getElementById('tp-slider');
    s.max = DATA[k].months.length - 1; s.value = 0; draw();
    document.getElementById('tp-from').textContent = lab(DATA[k].months[0]);
    document.getElementById('tp-to').textContent = lab(DATA[k].months[DATA[k].months.length-1]);
  }
  function build(){
    var c = L.control({position: 'bottomleft'});
    c.onAdd = function(){
      var d = L.DomUtil.create('div', 'tp-panel');
      d.innerHTML =
        '<div class="tp-title">Wildebeest GPS by date</div>' +
        '<label><input type="radio" name="tp-ds" value="old" checked> 2010-13 resident Mara <span style="color:#08519c">&#9632;</span></label><br>' +
        '<label><input type="radio" name="tp-ds" value="new"> 2019-23 migratory Serengeti <span style="color:#a63603">&#9632;</span></label>' +
        '<div class="tp-when" id="tp-when"></div>' +
        '<input id="tp-slider" type="range" min="0" max="0" value="0" step="1" style="width:100%">' +
        '<div class="tp-ends"><span id="tp-from"></span><span id="tp-to"></span></div>' +
        '<div style="margin:4px 0">Show: <select id="tp-win"><option value="month">that month only</option>' +
        '<option value="year">that whole year</option><option value="upto">everything up to that month</option>' +
        '<option value="all">all dates</option></select> ' +
        '<button id="tp-play" type="button">Play</button></div>' +
        '<div id="tp-counts" class="tp-counts"></div>';
      L.DomEvent.disableClickPropagation(d);
      return d;
    };
    c.addTo(map);
    document.getElementById('tp-slider').addEventListener('input', function(e){ idx = +e.target.value; draw(); });
    document.getElementById('tp-win').addEventListener('change', function(e){ win = e.target.value; draw(); });
    [].forEach.call(document.getElementsByName('tp-ds'), function(r){ r.addEventListener('change', function(e){ setDs(e.target.value); }); });
    document.getElementById('tp-play').addEventListener('click', function(){
      var b = document.getElementById('tp-play');
      if (timer) { clearInterval(timer); timer = null; b.textContent = 'Play'; return; }
      if (win === 'all') { win = 'month'; document.getElementById('tp-win').value = 'month'; }
      b.textContent = 'Pause';
      timer = setInterval(function(){
        var s = document.getElementById('tp-slider');
        if (idx >= +s.max) { clearInterval(timer); timer = null; b.textContent = 'Play'; return; }
        idx++; s.value = idx; draw();
      }, 600);
    });
    setDs('old');
  }
  var sc = document.createElement('script');
  sc.src = 'https://cdnjs.cloudflare.com/ajax/libs/leaflet.heat/0.2.0/leaflet-heat.js';
  sc.onload = build;
  document.head.appendChild(sc);
});
"""
PANEL_CSS = """<style>
.tp-panel{background:#fff;padding:8px 10px;border:1px solid #999;border-radius:6px;font:12px sans-serif;width:300px;line-height:1.35}
.tp-title{font-weight:bold;margin-bottom:4px}.tp-when{font-size:15px;font-weight:bold;margin:6px 0 2px}
.tp-ends{display:flex;justify-content:space-between;color:#555;font-size:11px}.tp-counts{margin-top:4px;color:#222}
</style>"""
m.get_root().header.add_child(folium.Element(PANEL_CSS))
m.get_root().script.add_child(folium.Element(
    PANEL_JS.replace("__MAP__", m.get_name()).replace("__DATA__", json.dumps(DATA, separators=(",", ":")))))
thin = [p for D in DATA.values() for v in D["pts"].values() for p in v]

# hotel marker
# plain circle marker: the default pin icon needs an online icon font that doesn't always load
folium.CircleMarker([hlat, hlon], radius=9, color="white", weight=3, fill=True, fill_color="#d81b60",
                    fill_opacity=1, tooltip="The Ritz-Carlton, Masai Mara Safari Camp",
                    popup=f"Hotel pin {hlat:.5f}, {hlon:.5f} (from Google Maps)").add_to(m)

folium.LayerControl(collapsed=True).add_to(m)

legend = """
<div style="position:fixed;bottom:30px;right:10px;z-index:9999;background:white;padding:8px 10px;
border:1px solid #999;border-radius:6px;font:12px sans-serif;max-width:290px">
<b>Mara hotel &amp; wildebeest</b><br>
Pink dot = hotel. Dashed rings = 1, 5, 10 km.<br>
Data (both CC0, both BEFORE the camp opened in Aug 2025):<br>
2010-13: 15 resident Mara wildebeest (Stabach et al. 2020).<br>
2019-23: 57 migratory Serengeti wildebeest (Masolele et al.).<br>
Samples of animals. Shows overlap and proximity, not proof of harm.</div>"""
m.get_root().html.add_child(folium.Element(legend))

path = OUT / "map.html"
m.save(path)
print(f"Saved {path} ({path.stat().st_size/1e6:.1f} MB); heat points embedded: {len(thin)}")
