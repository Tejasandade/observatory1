from pathlib import Path
root=Path(__file__).resolve().parents[1]/'gold_observatory'/'static'
p=root/'app.js'
s=p.read_text(encoding='utf-8').replace("new Date(now).toISOString().slice(0,19).replace('T',' ')+' UTC'", "window.ChartClock.format(now*1000)")
s += "\nwindow.addEventListener('chart-clock-change',()=>{if(state)render();const label=document.getElementById('chart-clock-label');if(label)label.textContent=window.ChartClock.label();});\nconst clockLabel=document.getElementById('chart-clock-label');if(clockLabel)clockLabel.textContent=window.ChartClock.label();\n"
p.write_text(s,encoding='utf-8')
p=root/'chart-workbench.js';s=p.read_text(encoding='utf-8').replace('new Date(a.updated_us/1000).toLocaleString()', 'window.ChartClock.format(a.updated_us)');p.write_text(s,encoding='utf-8')
p=root/'index.html';s=p.read_text(encoding='utf-8').replace('Charts by TradingView</a> · UTC','Charts by TradingView</a> · <span id="chart-clock-label">UTC</span>');p.write_text(s,encoding='utf-8')
