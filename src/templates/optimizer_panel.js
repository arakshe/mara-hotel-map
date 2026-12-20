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
