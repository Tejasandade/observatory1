"""Apply the chart workspace migration; guarded replacements in existing JS."""
from pathlib import Path


def edit(name, pairs):
    p=Path('gold_observatory/static')/name
    s=p.read_text(encoding='utf-8')
    for a,b in pairs:
        assert a in s,(name,a[:100])
        s=s.replace(a,b,1)
    p.write_text(s,encoding='utf-8')


edit('chart-desk.js',[
    ("const previous=data;", "const previous=data,oldBars=plotBars;"),
    ("&&!s.flow)s.flow=previous.flow;", ")s.flow=ChartMath.mergeFlow(previous.flow,s.flow);"),
    ("ChartLive.bars(s.candles,s.live)","ChartLive.bars(s.candles,s.chart_pinned?null:s.live)"),
    ("const range=!change&&previous?.candles[0]?.start_us!==s.candles[0]?.start_us?chart.timeScale().getVisibleRange():null;", "const range=!change&&oldBars[0]?.start_us!==plotBars[0]?.start_us?chart.timeScale().getVisibleLogicalRange():null;const shift=range?plotBars.findIndex(c=>c.start_us===oldBars[0]?.start_us):0;"),
    ("if(range)chart.timeScale().setVisibleRange(range);", "if(range&&shift>=0)chart.timeScale().setVisibleLogicalRange({from:range.from+shift,to:range.to+shift});"),
    ("const volumeStyle=['volume','footprint'].includes(byId('candle-style').value)","const volumeStyle=byId('candle-style').value==='volume'"),
    ("data.flow=snapshot;", "data.flow=ChartMath.mergeFlow(data.flow,snapshot);"),
    ("data.flow=message.flow;", "data.flow=ChartMath.mergeFlow(data.flow,message.flow);"),
    ("plotBars=ChartLive.bars(data.candles,message);", "plotBars=ChartLive.bars(data.candles,data.chart_pinned?null:message);"),
    ("return {init,render,live,flow,select,jump,", "return {init,render,live,flow,select,jump,needsHistory:()=>{const r=chart?.timeScale().getVisibleLogicalRange();return !!r&&r.from<15;},"),
])

edit('chart-flow.js',[
    ("Footprint · zoom in for sell × buy values", "Price history · zoom in for captured sell × buy cells"),
    ("ctx.fillText('Δ '+compact(b.delta),x,Math.max(30,y-12));", "ctx.fillText('Δ '+compact(b.delta)+(b.unknown?' · ? '+compact(b.unknown):'')+(b.clipped?' *':''),x,Math.max(30,y-12));"),
])

edit('app.js',[
    ("chartArchive=null,chartHistoryBusy", "chartArchive=null,chartPinned=false,historyBootstrapped='',chartHistoryBusy"),
    ("if(chartArchive){chartArchive=ChartMath.merge(chartArchive,data);Object.assign(data,chartArchive);}", "if(chartArchive){const incoming=chartPinned?{...data,candles:data.candles.filter(c=>c.start_us>=chartArchive.candles[0]?.start_us&&c.start_us<=chartArchive.candles.at(-1)?.start_us)}:data;chartArchive=ChartMath.merge(chartArchive,incoming);Object.assign(data,chartArchive);data.chart_pinned=chartPinned;}"),
    ("analyseLeg();\n", "analyseLeg();\n    const historyKey=data.instrument+'/'+frame;if(historyBootstrapped!==historyKey){historyBootstrapped=historyKey;if(data.view?.derived||data.candles.length<150)setTimeout(()=>loadChartHistory(data.server_us,true,true),150);}\n"),
    ("chartArchive=null;chartHistoryBusy=false;chartHistoryGeneration++;", "chartArchive=null;chartPinned=false;historyBootstrapped='';chartHistoryBusy=false;chartHistoryGeneration++;"),
    ("historyRetryAt=Date.now()+3000;$('load-older')", "historyRetryAt=0;$('load-older')"),
    ("async function loadChartHistory(around=0,automatic=false){", "async function loadChartHistory(around=0,automatic=false,bootstrap=false){"),
    ("automatic&&(historyExhausted||Date.now()<historyRetryAt)", "automatic&&!bootstrap&&(historyExhausted||Date.now()<historyRetryAt)"),
    ("chartArchive=ChartMath.merge(windowed?{}:state,page,10000);", "chartPinned=!!around&&!bootstrap||!!windowed&&!bootstrap;chartArchive=ChartMath.merge(windowed?{}:state,page,10000);state.chart_pinned=chartPinned;"),
    ("Object.assign(state,chartArchive);render();", "Object.assign(state,chartArchive);if(page.flow)ChartDesk.flow(page.flow);render();if(bootstrap){ChartDesk.latest();}if(state.instrument.startsWith('delta:')&&!/[st]$/.test(frame)){const r=await fetch('/api/order-flow?instrument='+encodeURIComponent(market)+'&timeframe='+currentFrame+'&before='+edge+'&limit=600');if(r.ok&&generation===chartHistoryGeneration)ChartDesk.flow(await r.json());}"),
    ("if(!automatic||windowed)ChartDesk.jump", "if(!bootstrap&&(!automatic||windowed))ChartDesk.jump"),
    ("chartHistoryBusy=false;$('load-older').disabled=false;$('jump-chart').disabled=false;}}", "chartHistoryBusy=false;$('load-older').disabled=false;$('jump-chart').disabled=false;if(!historyExhausted&&(!pagePendingBootstrap()||ChartDesk.needsHistory()))setTimeout(()=>loadChartHistory(0,true),3600);}}"),
    ("$('load-older').onclick", "function pagePendingBootstrap(){return (state?.candles.length||0)>=20;}\n$('load-older').onclick"),
    ("chartArchive=null;chartHistoryGeneration++;", "chartArchive=null;chartPinned=false;if(state)state.chart_pinned=false;chartHistoryGeneration++;"),
    ("ChartDesk.latest();if(state)render();", "if(chartPinned){$('clear-history').click();return;}ChartDesk.latest();if(state)render();"),
])
