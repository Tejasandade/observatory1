"""One-off migration from the preserved v0.1 markup; not used at runtime."""
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "gold_observatory" / "static"
p = root / "index.html"
s = p.read_text(encoding="utf-8")
s = s.replace('<script src="/static/app.js" defer></script>', '<script src="/static/lightweight-charts.js" defer></script><script src="/static/chart-desk.js" defer></script><script src="/static/app.js" defer></script>')
s = s.replace('<main>', '<nav class="desk-nav"><a href="#workspace">Workspace</a><a href="#paper-desk">Paper signals</a><a href="#client-context">Drawings &amp; methodology</a><a href="#data-health">Data health</a><span>RESEARCH MODE · NO EXECUTION</span></nav><main>')
s = s.replace('<div class="workspace">', '<div id="market-brief" class="market-brief"></div><div class="workspace" id="workspace">')
s = s.replace('<div class="chart-wrap"><canvas id="chart" aria-label="Candlestick chart. Select a candle using the inspector below."></canvas>', '''<div class="drawing-toolbar" role="group" aria-label="Chart drawing tools"><button data-tool="select" class="active" title="Pan and inspect (Esc)">↖ Cursor</button><button data-tool="horizontal" title="Click a price">— Level</button><button data-tool="trend" title="Click two points">╱ Trend</button><button data-tool="rectangle" title="Click two zone corners">▱ Zone</button><button data-tool="leg" title="Select the start and end candles of a leg">A–B MTL leg</button><button id="fit-chart">Fit</button><button id="fullscreen-chart">Expand</button><label><input id="show-patterns" type="checkbox" checked> Events</label><label><input id="show-mtl" type="checkbox" checked> MTL</label></div><div class="drawing-options"><span id="drawing-hint" role="status">Drag to pan · Wheel to zoom · Drag price scale to resize</span><input id="drawing-label" maxlength="80" placeholder="Drawing label" aria-label="Drawing label"><select id="drawing-color" aria-label="Drawing color"><option value="gold">Gold</option><option value="green">Green</option><option value="red">Red</option><option value="blue">Blue</option></select><button id="save-drawing-label" disabled>Rename / color</button><button id="redraw-drawing" disabled>Redraw</button><button id="delete-drawing" disabled>Archive</button></div><div class="chart-wrap"><div id="chart" aria-label="Interactive candlestick chart"></div><div id="chart-legend" class="chart-legend"></div>''')
s = s.replace('Scroll to zoom / Drag to pan / Click to inspect', '<a href="https://www.tradingview.com/" target="_blank" rel="noopener">Charts by TradingView</a> · UTC')
s = s.replace('<section class="evidence-grid">', '''<section class="panel paper-desk" id="paper-desk"><div class="section-heading"><div><div class="eyebrow">AUTONOMOUS RESEARCH / PAPER SIGNALS</div><h2>Trade hypotheses, with an audit trail</h2></div><span class="badge">VALIDATION GATE CLOSED</span></div><p class="footnote">Entry, stop and target are experimental rules. No probability is assigned. Fresh same-market quotes are required; no broker orders are sent.</p><div id="paper-status" class="paper-status"></div><div id="paper-signals" class="signal-grid"></div><details><summary>Historical evaluation &amp; assumptions</summary><div id="research-report">Loading research report…</div><p id="paper-costs" class="footnote"></p></details></section><section class="evidence-grid">''')
s = s.replace('<section class="panel levels">', '<section class="panel levels" id="client-context">').replace('<h2>Manual zones</h2>', '<h2>Your visual context</h2><div id="drawing-list" class="drawing-list"></div><p id="mtl-status" class="footnote">Draw an A–B leg to inspect the closed-bar MTL adaptation.</p>')
s = s.replace('<section class="panel health-panel">', '<section class="panel health-panel" id="data-health">')
p.write_text(s, encoding="utf-8")
p = root / "app.js"
s = p.read_text(encoding="utf-8").replace('const canvas = $("chart"), ctx = canvas.getContext("2d");', '')
a, b = s.index('function drawChart() {'), s.index('$("level-form").addEventListener')
s = s[:a] + '''function drawChart() { ChartDesk.render(state, selectedStart); }
function changeMarket() { selectedStart=null; state=null; ChartDesk.reset(); refresh(); }
document.querySelectorAll('[data-frame]').forEach(button=>button.addEventListener('click',()=>{
  frame=button.dataset.frame;
  document.querySelectorAll('[data-frame]').forEach(b=>b.classList.toggle('active',b===button));
  changeMarket();
}));
$("instrument").addEventListener("change",changeMarket);
$("candle-select").addEventListener("change",()=>{selectedStart=Number($("candle-select").value);renderInspector();drawChart();});
$("reset-view").addEventListener("click",()=>{selectedStart=null;ChartDesk.latest();if(state)render();});
ChartDesk.init({inspect:start=>{selectedStart=start;if(state){$("candle-select").value=String(start);renderInspector();}}, refresh});

''' + s[b:]
s = s.replace('renderInspector(); renderHorizons(); renderFlow(); renderLevels(); renderHealth(); drawChart();', 'renderInspector(); renderHorizons(); renderFlow(); renderLevels(); renderHealth(); renderDesk(); drawChart();')
s = s.replace('$("last-price").textContent = num(latest?.close);', 'const freshQuote=s.quote && (s.server_us-s.quote.event_us)<45e6 && (s.server_us-s.quote.received_us)<45e6;\n  $("last-price").textContent = freshQuote ? `${num(s.quote.bid)} / ${num(s.quote.ask)}` : num(latest?.close);')
s = s.replace('if (s.quote) $("price-label").textContent +=', 'if (freshQuote) $("price-label").textContent = `Displayed bid / ask · quote age ${age((s.server_us-s.quote.event_us)/1e6)}`;\n  else if (s.quote) $("price-label").textContent +=')
p.write_text(s, encoding="utf-8")
