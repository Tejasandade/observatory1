from pathlib import Path
root=Path(__file__).resolve().parents[1]/'gold_observatory'/'static'
p=root/'chart-desk.js';s=p.read_text().replace('ChartFlow.footprint(ctx,w,h,chart,series,data.flow)','ChartFlow.footprint(ctx,w,h,chart,series,data.flow,plotBars)');p.write_text(s)
p=root/'chart-grid.js';s=p.read_text().replace('chart,series,flow);','chart,series,flow,bars);');p.write_text(s)
