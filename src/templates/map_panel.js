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
