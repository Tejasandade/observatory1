"""Apply the compact workstation markup to the existing local page."""
from pathlib import Path

p=Path('gold_observatory/static/index.html')
s=p.read_text(encoding='utf-8')
start=s.index('<header>'); end=s.index('<main>',start)
s=s[:start]+'''<header class="app-header"><a class="brand" href="/" aria-label="Gold Observatory home"><span class="brand-mark">Au</span><span>GOLD <b>OBSERVATORY</b></span></a><nav class="desk-nav" aria-label="Workspace navigation"><a href="#workspace">Chart</a><a href="#paper-desk">Paper signals</a><a href="#client-context">Drawings</a><a href="#data-health">Data health</a></nav><div class="connection"><span id="connection" class="badge">CONNECTING</span><time id="clock">—</time></div></header>'''+s[end:]
s=s.replace('01 / MARKET OBSERVATION','01 / MARKET')
s=s.replace('<button id="reset-view"', '<label class="sr-only" for="timeframe-select">All chart intervals</label><select id="timeframe-select" title="All chart intervals"></select><button id="reset-view"')
s=s.replace('<div class="drawing-options">','<details class="drawing-controls" id="drawing-controls"><summary>Drawing settings <span id="drawing-hint" role="status">Drag to pan · Wheel to zoom</span></summary><div class="drawing-options">')
s=s.replace('<span id="drawing-hint" role="status">Drag to pan · Wheel to zoom · Drag price scale to resize</span>','')
s=s.replace('<div class="chart-wrap">','</details><div class="activity-toolbar"><label for="activity-select">Activity bars</label><select id="activity-select"><option value="volume">Volume</option><option value="oi">Open interest</option><option value="oi-change">OI change</option></select><span id="activity-note">Closed intervals · venue observations</span></div><div class="chart-wrap">')
s=s.replace('<p class="footnote">ATR and reference ranges', '<div id="inspector-activity" class="inspector-activity"></div><p class="footnote">ATR and reference ranges')
s=s.replace('<h2>Trade hypotheses, with an audit trail</h2>','<h2>Active paper plans <span id="active-count" class="tag">0</span></h2>')
s=s.replace('<details><summary>Historical evaluation &amp; assumptions', '''<details id="signal-history"><summary>Signal history <span class="summary-note">Expired, cancelled, suspended &amp; closed plans</span></summary><div class="history-controls"><label for="history-filter">Status</label><select id="history-filter"><option value="all">All history</option><option>expired</option><option>cancelled</option><option>suspended</option><option value="stopped">Stop reached</option><option value="target_reached">Target reached</option><option value="time_exit">Time exit</option></select><label class="sr-only" for="history-search">Search loaded history</label><input id="history-search" placeholder="Search loaded history"><button id="history-refresh">Refresh history</button></div><p id="history-message" class="footnote"></p><div id="history-items" class="history-table"></div><button id="history-more" hidden>Load older plans</button></details><details><summary>Historical evaluation &amp; assumptions''')
p.write_text(s,encoding='utf-8')
