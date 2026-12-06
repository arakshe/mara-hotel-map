"""Step 7: site-suitability 'optimizer' -- where does the real hotel rank among candidate sites?

Candidate sites = 1 km cells within the Masai Mara reserve + a 5 km buffer (note: this includes a thin strip
across the Tanzanian border; the model does not know about borders, land tenure or conservancy rules).

Each cell gets five 0-1 'goodness' factors (1 = best for a hotel that wants to avoid wildlife conflict):
  wildlife  1 - percentile of wildebeest use (smoothed GPS density, 5 km)
  river     distance to a major river (0 at the bank, 1 at >= 2 km): avoid riparian corridors / crossings
  road      closeness to a road (1 on a road, 0 at >= 10 km; tracks excluded)
  lodge     closeness to existing lodges (1 at a lodge, 0 at >= 15 km): shared infrastructure
  airstrip  closeness to an airstrip (1 at one, 0 at >= 30 km)
Score = weighted sum of the factors. Weights are adjustable (see outputs/optimizer.html) and tested for
sensitivity. No slope or land-cover data is used yet (needs a DEM / land-cover download).

Outputs: outputs/optimizer_cells.csv, optimizer_sensitivity.csv, optimizer_sensitivity.png, optimizer.html
"""
import json
from pathlib import Path

import folium
import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shapely
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).resolve().parents[1]
PROC, OUT = ROOT / "data" / "processed", ROOT / "outputs"
rng = np.random.default_rng(7)
BLUE, SURFACE, INK, INK2, GRID = "#2a78d6", "#fcfcfb", "#0b0b0b", "#52514e", "#e3e2de"
plt.rcParams.update({"font.family": "sans-serif", "axes.edgecolor": INK2, "text.color": INK, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "figure.facecolor": SURFACE, "axes.facecolor": SURFACE})

# ---- layers (projected, metres) -----------------------------------------------------------------
P = lambda g: g.to_crs(32736)
hotel = P(gpd.read_file(PROC / "hotel.geojson")).geometry.iloc[0]
reserve = P(gpd.read_file(PROC / "wdpa_mara_reserve.geojson")).geometry.iloc[0]
rivers = P(gpd.read_file(PROC / "osm_waterways.geojson")).query("waterway == 'river'")
roads = P(gpd.read_file(PROC / "osm_roads.geojson")).query("highway != 'track'")
lodges = P(gpd.read_file(PROC / "osm_lodges.geojson"))
air = P(gpd.read_file(PROC / "osm_airstrips.geojson"))

# ---- grid ---------------------------------------------------------------------------------------
study = reserve.buffer(30000)  # grid extent (wildlife surfaces need the surroundings)
cand_poly = reserve.buffer(5000)
CELL = 1000.0
x0, y0, x1, y1 = study.bounds
xe, ye = np.arange(x0, x1 + CELL, CELL), np.arange(y0, y1 + CELL, CELL)
cx, cy = (xe[:-1] + xe[1:]) / 2, (ye[:-1] + ye[1:]) / 2
CX, CY = np.meshgrid(cx, cy, indexing="ij")
CAND = shapely.contains_xy(cand_poly, CX, CY)
hi, hj = int((hotel.x - x0) // CELL), int((hotel.y - y0) // CELL)
print(f"Candidate cells: {CAND.sum():,} (1 km each); hotel cell is a candidate: {bool(CAND[hi, hj])}")


def dist_to(gdf, pts):
    geoms = gdf.geometry.values
    if gdf.geom_type.isin(["Polygon", "MultiPolygon"]).any():
        geoms = np.array([g.centroid for g in geoms])
    tree = shapely.STRtree(geoms)
    _, d = tree.query_nearest(pts, return_distance=True, all_matches=False)
    return d


# ---- wildlife use surfaces ----------------------------------------------------------------------
def load(name):
    d = pd.read_csv(PROC / name, parse_dates=["timestamp"])
    g = gpd.GeoSeries(gpd.points_from_xy(d.lon, d.lat), crs=4326).to_crs(32736)
    d["x"], d["y"] = g.x.values, g.y.values
    return d


def use_surface(df, bw_km=5):
    ss = []
    for _, g in df.groupby("animal"):
        h, _, _ = np.histogram2d(g.x, g.y, bins=[xe, ye])
        if h.sum():
            ss.append(gaussian_filter(h, sigma=bw_km * 1000 / CELL, mode="constant") / h.sum())
    return np.mean(ss, axis=0)


def rank_pct(surface):
    v = surface[CAND]
    return 100 * np.searchsorted(np.sort(v), surface, side="right") / len(v)


old, new = load("wildebeest_mara.csv"), load("wildebeest_serengeti.csv")
R_old, R_new = rank_pct(use_surface(old)), rank_pct(use_surface(new))
R_jo = rank_pct(use_surface(new[new.month.isin([7, 8, 9, 10])]))
WILD = {"combined": 1 - (R_old + R_new) / 200, "2010-13 only": 1 - R_old / 100,
        "2019-23 only": 1 - R_new / 100, "2019-23 Jul-Oct only": 1 - R_jo / 100}

# ---- factors for candidate cells ----------------------------------------------------------------
ii, jj = np.where(CAND)
pts = shapely.points(CX[ii, jj], CY[ii, jj])
d_riv, d_road = dist_to(rivers, pts), dist_to(roads, pts)
d_lodge, d_air = dist_to(lodges, pts), dist_to(air, pts)
clip = lambda a: np.clip(a, 0, 1)
F = pd.DataFrame({
    "wildlife": WILD["combined"][ii, jj],
    "river": clip(d_riv / 2000), "road": 1 - clip(d_road / 10000),
    "lodge": 1 - clip(d_lodge / 15000), "airstrip": 1 - clip(d_air / 30000)})
NAMES = list(F.columns)
hot_idx = int(np.where((ii == hi) & (jj == hj))[0][0])
# the hotel's own cell, using its exact position for the distance factors
hp = shapely.points([hotel.x], [hotel.y])
print(f"Hotel exact distances: river {dist_to(rivers, hp)[0]:.0f} m, road {dist_to(roads, hp)[0]:.0f} m, "
      f"lodge {dist_to(lodges, hp)[0]:.0f} m, airstrip {dist_to(air, hp)[0]/1000:.1f} km")

W0 = np.array([0.35, 0.15, 0.20, 0.15, 0.15])  # default weights: wildlife, river, road, lodge, airstrip


def hotel_pct(score):
    return 100 * (score < score[hot_idx]).mean()


score0 = F.values @ W0
F["score"] = score0
F["rank"] = (-score0).argsort().argsort() + 1
lonlat = gpd.GeoSeries(pts, crs=32736).to_crs(4326)
F["lat"], F["lon"] = lonlat.y.values.round(5), lonlat.x.values.round(5)
F["is_hotel_cell"] = False
F.loc[hot_idx, "is_hotel_cell"] = True
F.round(4).to_csv(OUT / "optimizer_cells.csv", index=False)

print(f"\n== Default weights {dict(zip(NAMES, W0))} ==")
print(f"Hotel cell: rank {F.loc[hot_idx, 'rank']} of {len(F)} (best = 1) -> better than {hotel_pct(score0):.0f}% of cells")
print("Hotel cell factor values (1 = best):", F.loc[hot_idx, NAMES].round(2).to_dict())
print("Hotel percentile on each factor alone (100 = better than all other cells):")
alone = {n: round(100 * (F[n] < F.loc[hot_idx, n]).mean(), 1) for n in NAMES}
print("  ", alone)
print("\nTop 8 cells by default score (model output only; includes cells near the border):")
print(F.nsmallest(8, "rank")[["rank", "lat", "lon"] + NAMES].round(2).to_string(index=False))

# ---- sensitivity ---------------------------------------------------------------------------------
rows = []
draws = rng.dirichlet(np.ones(5), 5000)
for wname, wil in WILD.items():
    Fv = F[NAMES].copy()
    Fv["wildlife"] = wil[ii, jj]
    sc = Fv.values @ draws.T
    pct = 100 * (sc < sc[hot_idx]).mean(axis=0)
    p0 = hotel_pct(Fv.values @ W0)
    rows.append(dict(wildlife_measure=wname, default_weights_pct=round(p0, 1), random_median=round(np.median(pct), 1),
                     p10=round(np.percentile(pct, 10), 1), p90=round(np.percentile(pct, 90), 1),
                     share_top25=round(100 * (pct >= 75).mean(), 1), share_bottom50=round(100 * (pct < 50).mean(), 1)))
    if wname == "combined":
        pct_comb = pct
        wcorr = {n: round(np.corrcoef(draws[:, k], pct)[0, 1], 2) for k, n in enumerate(NAMES)}
sens = pd.DataFrame(rows)
sens.to_csv(OUT / "optimizer_sensitivity.csv", index=False)
print("\n== Sensitivity: hotel percentile (100 = better than every other cell) over 5,000 random weightings ==")
print(sens.to_string(index=False))
print("Correlation of each weight with the hotel's percentile (combined wildlife):", wcorr)

fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.3, 1]})
ax = axes[0]
ax.hist(pct_comb, bins=np.arange(0, 105, 5), color=BLUE, edgecolor=SURFACE, linewidth=2)
ax.axvline(hotel_pct(score0), color=INK, lw=1.5, ls="--")
ax.text(hotel_pct(score0) + 1.5, ax.get_ylim()[1] * 0.93, f"default weights: {hotel_pct(score0):.0f}", fontsize=9, color=INK)
ax.set_xlabel("Hotel's percentile among candidate sites (100 = best of all)")
ax.set_ylabel("Number of random weightings (of 5,000)")
ax.set_title("Does the hotel's rank depend on the weights?", loc="left", fontsize=11, color=INK)
ax = axes[1]
vals = [alone[n] for n in NAMES][::-1]
ax.barh(NAMES[::-1], vals, color=BLUE, height=0.55)
ax.axvline(50, color=INK2, lw=1, ls="--")
for y, v in enumerate(vals):
    ax.text(min(v + 2, 92), y, f"{v:.0f}", va="center", fontsize=9, color=INK)
ax.set_xlim(0, 100)
ax.set_xlabel("Hotel's percentile on this factor alone")
ax.set_title("Where the hotel is strong or weak", loc="left", fontsize=11, color=INK)
for a in axes:
    for s in ("top", "right"):
        a.spines[s].set_visible(False)
    a.grid(axis="x" if a is axes[1] else "y", color=GRID, lw=0.8)
    a.set_axisbelow(True)
fig.text(0.01, 0.01, f"{len(F):,} candidate 1 km cells. Factors: wildlife use (penalty), river proximity (penalty), "
         "road / lodge / airstrip access (rewards). No slope or land cover.", fontsize=8.5, color=INK2)
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(OUT / "optimizer_sensitivity.png", dpi=160)
plt.close(fig)

# ---- interactive page with weight sliders -------------------------------------------------------
hl, hlo = gpd.GeoSeries([hotel], crs=32736).to_crs(4326).iloc[0].y, gpd.GeoSeries([hotel], crs=32736).to_crs(4326).iloc[0].x
cells = [[float(F.lat[k]), float(F.lon[k])] + [round(float(F[n][k]), 3) for n in NAMES] +
         [round(float(WILD[w][ii[k], jj[k]]), 3) for w in list(WILD)[1:]] for k in range(len(F))]
APP = dict(cells=cells, hotel=hot_idx, names=NAMES, w0=W0.tolist(), wild_variants=list(WILD))

m = folium.Map(location=[hl, hlo], zoom_start=10, tiles=None, control_scale=True)
folium.TileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
                 attr="Tiles &copy; Esri", name="Street map (Esri)").add_to(m)
folium.TileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                 attr="Esri World Imagery", name="Satellite", show=False).add_to(m)
folium.GeoJson(gpd.read_file(PROC / "wdpa_mara_reserve.geojson"), name="Masai Mara National Reserve",
               style_function=lambda f: {"color": "#2e7d32", "weight": 2, "fillOpacity": 0}).add_to(m)
rv = gpd.read_file(PROC / "osm_waterways.geojson").query("waterway == 'river'")[["name", "geometry"]]
folium.GeoJson(rv, name="Rivers", style_function=lambda f: {"color": "#1e88e5", "weight": 1.2}).add_to(m)
folium.CircleMarker([hl, hlo], radius=9, color="white", weight=3, fill=True, fill_color="#d81b60", fill_opacity=1,
                    tooltip="The Ritz-Carlton, Masai Mara Safari Camp").add_to(m)
folium.LayerControl(collapsed=True).add_to(m)

APP_JS = r"""
window.addEventListener("load", function () {
  var map = __MAP__, A = __DATA__, N = A.cells.length, NF = 5, rects = [], w = A.w0.slice(), wv = 0;
  var group = L.layerGroup().addTo(map);
  var canvas = L.canvas({padding: 0.5});
  var COLORS = ['#f1f6fc','#cfe0f5','#9cc2ea','#5b9bdc','#2a78d6','#1c4f8f'];
  function col(p){ return COLORS[Math.min(COLORS.length-1, Math.floor(p/100*COLORS.length))]; }
  function factor(k, f){ return (f === 0 && wv > 0) ? A.cells[k][2+NF+wv-1] : A.cells[k][2+f]; }
  for (var k = 0; k < N; k++) {
    var la = A.cells[k][0], lo = A.cells[k][1], dla = 500/110574, dlo = 500/(111320*Math.cos(la*Math.PI/180));
    var r = L.rectangle([[la-dla, lo-dlo],[la+dla, lo+dlo]], {renderer: canvas, stroke: k === A.hotel, color: '#d81b60',
      weight: 3, fillOpacity: 0.65, fillColor: '#fff'});
    r.addTo(group); rects.push(r);
  }
  function update(){
    var s = w.reduce(function(a,b){return a+b;}, 0) || 1, sc = new Array(N);
    for (var k = 0; k < N; k++) { var t = 0; for (var f = 0; f < NF; f++) t += w[f]/s*factor(k,f); sc[k] = t; }
    var order = sc.map(function(v,i){return i;}).sort(function(a,b){return sc[b]-sc[a];});
    var rank = new Array(N); order.forEach(function(i,pos){ rank[i] = pos; });
    for (var k = 0; k < N; k++) {
      var pct = 100 * (1 - rank[k]/(N-1));
      rects[k].setStyle({fillColor: col(pct)});
      rects[k].unbindTooltip();
    }
    var h = A.hotel, hp = 100 * (1 - rank[h]/(N-1)), best = order[0];
    document.getElementById('op-result').innerHTML = 'Hotel ranks <b>' + (rank[h]+1) + ' of ' + N + '</b> candidate sites<br>' +
      '(better than <b>' + hp.toFixed(0) + '%</b> of them; 100% = best)<br>Best cell: ' + A.cells[best][0].toFixed(3) + ', ' + A.cells[best][1].toFixed(3);
    A.names.forEach(function(n, f){ document.getElementById('op-v'+f).textContent = (w[f]/s*100).toFixed(0) + '%'; });
  }
  var c = L.control({position: 'bottomleft'});
  c.onAdd = function(){
    var d = L.DomUtil.create('div', 'op-panel'), html = '<div class="op-title">Site suitability: set your weights</div>';
    var lab = ['Avoid wildlife use','Avoid rivers (riparian)','Near roads','Near existing lodges','Near an airstrip'];
    A.names.forEach(function(n, f){
      html += '<div class="op-row"><span>' + lab[f] + '</span><span id="op-v'+f+'"></span></div>' +
              '<input type="range" id="op-s'+f+'" min="0" max="100" value="'+Math.round(A.w0[f]*100)+'" style="width:100%">';
    });
    html += '<div style="margin:6px 0">Wildlife measure: <select id="op-wild">' + A.wild_variants.map(function(v,i){return '<option value="'+i+'">'+v+'</option>';}).join('') +
            '</select> <button id="op-reset" type="button">Reset</button></div><div id="op-result" class="op-result"></div>' +
            '<div class="op-note">Darker = better site. Pink outline = the hotel\'s cell. Model only: no slope, land cover, borders or land rules.</div>';
    d.innerHTML = html; L.DomEvent.disableClickPropagation(d); return d;
  };
  c.addTo(map);
  A.names.forEach(function(n, f){ document.getElementById('op-s'+f).addEventListener('input', function(e){ w[f] = +e.target.value/100; update(); }); });
  document.getElementById('op-wild').addEventListener('change', function(e){ wv = +e.target.value; update(); });
  document.getElementById('op-reset').addEventListener('click', function(){
    w = A.w0.slice(); A.names.forEach(function(n,f){ document.getElementById('op-s'+f).value = Math.round(A.w0[f]*100); }); update(); });
  update();
});
"""
CSS = """<style>.op-panel{background:#fff;padding:8px 10px;border:1px solid #999;border-radius:6px;font:12px sans-serif;width:290px;line-height:1.3}
.op-title{font-weight:bold;margin-bottom:4px}.op-row{display:flex;justify-content:space-between;margin-top:4px}
.op-result{margin-top:4px;font-size:13px}.op-note{margin-top:6px;color:#555;font-size:11px}</style>"""
m.get_root().header.add_child(folium.Element(CSS))
m.get_root().script.add_child(folium.Element(
    APP_JS.replace("__MAP__", m.get_name()).replace("__DATA__", json.dumps(APP, separators=(",", ":")))))
m.save(OUT / "optimizer.html")
print(f"\nSaved optimizer_cells.csv, optimizer_sensitivity.csv/.png, optimizer.html "
      f"({(OUT / 'optimizer.html').stat().st_size / 1e6:.1f} MB)")
