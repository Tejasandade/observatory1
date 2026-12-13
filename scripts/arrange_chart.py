from pathlib import Path

p=Path('gold_observatory/static/index.html');s=p.read_text(encoding='utf-8')
s=s.replace('<script src="/static/chart-desk.js"','<script src="/static/chart-math.js" defer></script><script src="/static/chart-desk.js"')
s=s.replace('<button id="fit-chart">Fit</button><button id="fullscreen-chart">Expand</button>','')
s=s.replace('<button id="reset-view"','<button id="fit-chart" title="Fit loaded candles">Fit</button><button id="fullscreen-chart" title="Focus workspace">Focus</button><button id="toggle-inspector" aria-expanded="true" title="Show / hide candle inspector">Inspector</button><button id="reset-view"')
start=s.index('<div class="drawing-toolbar"');end=s.index('<div class="chart-footer"',start)
fragment=s[start:end]
rail_end=fragment.index('</div>')+len('</div>');rail=fragment[:rail_end];stack=fragment[rail_end:]
rail=rail.replace('<label><input id="show-patterns"','<button data-tool="measure" title="Measure price, percentage and elapsed time">↔ Ruler</button><button data-tool="position" title="Click entry, then stop; target is calculated from R:R">R:R plan</button><button id="clear-ruler" title="Clear the temporary measurement">Clear ruler</button><label><input id="show-patterns"')
rail=rail.replace('> Events</label>','> Flags</label>')
stack=stack.replace('<button id="save-drawing-label"','<label class="rr-input">Reward / risk<input id="reward-multiple" type="number" min="0.5" max="10" step="0.5" value="2"></label><button id="save-drawing-label"')
stack=stack.replace('<span id="activity-note">','<details class="indicator-controls"><summary>Overlays</summary><div><label><input id="show-ema" type="checkbox"> EMA 20 / 50</label><label><input id="show-day-levels" type="checkbox"> Previous UTC-day high / low</label></div></details><span id="activity-note">')
stack=stack.replace('<div id="chart-legend"','<div id="chart-event-tip" class="chart-event-tip" role="status" hidden></div><div id="chart-legend"')
s=s[:start]+'<div class="chart-body">'+rail+'<div class="chart-stack">'+stack+'</div></div>'+s[end:]
s=s.replace('<div class="inspect-select">','<div class="history-navigation"><button id="load-older">Older candles</button><button id="clear-history" hidden>Clear extra history</button><label for="jump-date">Go to UTC</label><input id="jump-date" type="datetime-local" aria-label="Go to UTC date and time"><button id="jump-chart">Go</button><span id="chart-history-note">History loads only when requested · 3,000-bar view limit</span></div><div class="inspect-select">')
s=s.replace('<dl id="metrics"','<div id="event-explanation" class="event-explanation"></div><dl id="metrics"')
p.write_text(s,encoding='utf-8')
