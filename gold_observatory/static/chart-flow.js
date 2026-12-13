"use strict";
// Measured receipt totals and OHLC estimates have separate labels and inputs.
window.ChartFlow=(()=>{
  const palette=()=>window.ChartAppearance?.palette()||{green:'#71cbb1',red:'#ec8d8d',blue:'#82b8ed',gold:'#d9bc7e'};
  const compact=n=>Number.isFinite(n)?Intl.NumberFormat('en-US',{notation:'compact',maximumFractionDigits:2}).format(n):'—';
  const clock=c=>c?.start_us/1e6;
  function rows(bars,flow,mode){
    const measured=new Map((flow?.bars||[]).map(b=>[b.start_us,b]));
    const window=[],displayWindow=[];
    return bars.map(c=>{
      const f=measured.get(c.start_us),p=mode==='flow'?f?{up:f.buy,down:f.sell}:null:ChartTools.pressure(c);
      const total=mode==='flow'?(f?.volume??(c.price_basis==='captured_trade_receipts'?c.volume:undefined)):c.volume;
      // Candle totals cover older history; receipt splits only cover our capture.
      // Keep both sources separate, including when their totals disagree.
      const reported_total=mode==='flow'&&c.price_basis!=='captured_trade_receipts'?c.volume:undefined;
      const display_total=Number.isFinite(reported_total)?Math.max(reported_total,total||0):total;
      window.push(Number.isFinite(total)?total:null);if(window.length>20)window.shift();
      const avg=window.length===20&&window.every(v=>v!=null)?window.reduce((a,b)=>a+b,0)/20:null;
      const reference=mode==='flow'&&c.price_basis!=='captured_trade_receipts'?reported_total:total;
      displayWindow.push(Number.isFinite(reference)?reference:null);if(displayWindow.length>20)displayWindow.shift();
      const display_avg=displayWindow.length===20&&displayWindow.every(v=>v!=null)?displayWindow.reduce((a,b)=>a+b,0)/20:null;
      return {time:clock(c),start_us:c.start_us,up:p?.up,down:p?.down,total,avg,reported_total,display_total,display_avg,unknown:mode==='flow'?f?.unknown:0};
    });
  }
  function activity(chart,series,legend){
    let values=[],mode='pressure',update=()=>{},average=null;
    const view={zOrder:()=> 'top',renderer:()=>({draw:t=>t.useMediaCoordinateSpace(s=>{
      if(!['pressure','flow'].includes(mode))return;
      const {green,red,blue}=palette(),ctx=s.context,base=series.priceToCoordinate(0),width=Math.max(1,Math.min(18,chart.timeScale().options().barSpacing*.38));
      if(base==null)return;
      for(const v of values){const x=chart.timeScale().timeToCoordinate(v.time);if(x==null||x<-20||x>s.mediaSize.width+20)continue;
        // Native histograms draw historical totals even without a receipt
        // bucket. This primitive only overlays actual captured trade sides.
        for(const [value,col,offset] of [[v.down,red,-width],[v.up,green,0]]){if(!Number.isFinite(value))continue;const y=series.priceToCoordinate(value);if(y==null)continue;ctx.fillStyle=col;ctx.fillRect(x+offset,Math.min(y,base),Math.max(1,width-1),Math.max(value?1:0,Math.abs(base-y)));}
      }
    })})};
    series.attachPrimitive({attached:p=>{update=p.requestUpdate;},paneViews:()=>[view],
      autoscaleInfo:(start,end)=>{
        if(mode!=='flow')return null;
        const range=chart.timeScale().getVisibleRange?.();
        const visible=range?values.filter(v=>v.time>=range.from&&v.time<=range.to):values;
        const max=Math.max(0,...visible.map(v=>Number.isFinite(v.display_total)?v.display_total:0));
        return max?{priceRange:{minValue:0,maxValue:max}}:null;
      }});
    function show(start){
      if(!legend)return;const {green,red,blue,gold}=palette(),r=values.find(v=>v.start_us===start)||values.at(-1);
      legend.replaceChildren();const label=document.createElement('span');label.textContent=mode==='flow'?'Total volume + captured sell / buy':mode==='pressure'?'OHLC estimate · not trade sides':mode==='volume'?'Venue volume':'Activity';legend.append(label);
      const add=(text,value,col)=>{const s=document.createElement('span');s.style.color=col;s.textContent=text+' '+compact(value);s.title=Number.isFinite(value)?value.toLocaleString('en-US',{maximumFractionDigits:4}):'Unavailable';legend.append(s);};
      if(['flow','pressure'].includes(mode)){add(mode==='flow'?'Sell':'Sell est.',r?.down,red);add(mode==='flow'?'Buy':'Buy est.',r?.up,green);if(r?.unknown)add('Unknown',r.unknown,'#abb6bf');}
      add(mode==='flow'?'Captured':'Total',r?.total,window.ChartAppearance?.values().text||'#b0c3cc');
      if(mode==='flow'&&Number.isFinite(r?.reported_total))add('Venue total',r.reported_total,blue);
      add(mode==='flow'&&Number.isFinite(r?.reported_total)?'SMA 20 total':'SMA 20',r?.display_avg,gold);
      legend.title=mode==='volume'?'Provider candle total volume. This does not reveal buy/sell aggressor sides.':mode==='flow'?'Background: provider candle total volume. Paired bars: captured aggressive sell/buy, only where receipts exist. Captured totals are a separate partial sample, not added to venue totals. Missing splits are unavailable, not zero. SMA uses candle totals where available.':'Estimate only: Buy = volume × (close − low) / (high − low); Sell = volume − Buy. This cannot determine which trades bought or sold. A forming estimate changes with close/range/volume.';
    }
    return {set(bars,flow,value){mode=value;values=rows(bars,flow,mode);
      const paired=['pressure','flow'].includes(mode);
      // Draw provider totals with the chart's native histogram renderer.
      // Receipt totals are a fallback only for receipt-derived intervals.
      // Autoscaling includes larger captured quantities without changing
      // the height of the provider's actual total-volume bar.
      series.setData(values.map(v=>{
        const quantity=mode==='flow'?(Number.isFinite(v.reported_total)?v.reported_total:v.total):v.display_total;
        return Number.isFinite(quantity)?{time:v.time,value:quantity,color:mode==='flow'?palette().blue+'99':paired?'#84939c24':palette().blue}:{time:v.time};
      }));
      if(paired&&!average)average=chart.addSeries(LightweightCharts.LineSeries,{color:'#d9bc7e',lineWidth:2,lastValueVisible:false,priceLineVisible:false,crosshairMarkerVisible:false,priceFormat:{type:'volume'}},1);
      if(average)average.setData(paired?values.filter(v=>v.display_avg!=null).map(v=>({time:v.time,value:v.display_avg})):[]);
      average?.applyOptions({color:palette().gold});
      show();update();},show,destroy(){if(average){chart.removeSeries(average);average=null;}},values:()=>values};
  }
  const styles=new WeakMap();
  const priceColour=c=>c?.close>=c?.open?palette().green:palette().red;
  function candleStyle(series,mode,spacing,last){
    const p=palette(),v=window.ChartAppearance?.values()||{};
    const hidden=mode==='volume'||mode==='footprint'&&spacing>=78;
    const options={upColor:hidden?'transparent':p.green,downColor:hidden?'transparent':p.red,wickUpColor:hidden?'transparent':v.wickUp||p.green,wickDownColor:hidden?'transparent':v.wickDown||p.red,priceLineColor:priceColour(last),priceLineVisible:true},key=JSON.stringify(options);
    const current=series.options?.();
    if(styles.get(series)!==key||current&&Object.keys(options).some(k=>current[k]!==options[k])){series.applyOptions(options);styles.set(series,key);}
  }
  function footprint(ctx,w,h,chart,priceSeries,flow,bars=[]){
    const {green,red}=palette();
    const spacing=chart.timeScale().options().barSpacing;
    ctx.save();ctx.beginPath();ctx.rect(0,0,w,h);ctx.clip();ctx.font='10px Consolas,monospace';ctx.textAlign='right';
    if(spacing<78){ctx.fillStyle='#d9bc7e';ctx.textAlign='left';ctx.fillText('Price history · zoom in for captured sell × buy cells',12,48);ctx.restore();return;}
    const recorded=new Map((flow?.bars||[]).map(b=>[b.start_us,b])),candles=new Map(bars.map(c=>[c.start_us,c]));
    for(const c of bars){
      const x=chart.timeScale().timeToCoordinate(clock(c)),y=priceSeries.priceToCoordinate(c.high);if(x==null||y==null||x<0||x>w)continue;
      const captured=recorded.has(c.start_us),width=Math.min(150,spacing*.85),cx=captured?x-width/2-7:x,col=c.close>=c.open?green:red;
      const o=priceSeries.priceToCoordinate(c.open),close=priceSeries.priceToCoordinate(c.close),low=priceSeries.priceToCoordinate(c.low);
      ctx.strokeStyle=col;ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(cx,y);ctx.lineTo(cx,low);ctx.stroke();
      if(captured)ctx.strokeRect(cx-2,Math.min(o,close),4,Math.max(1,Math.abs(o-close)));
      else{const bodyWidth=Math.max(4,Math.min(30,spacing*.35));ctx.fillStyle=col;ctx.fillRect(cx-bodyWidth/2,Math.min(o,close),bodyWidth,Math.max(1,Math.abs(o-close)));}
    }
    for(const b of flow?.bars||[]){
      const candle=candles.get(b.start_us);if(bars.length&&!candle)continue;
      const x=chart.timeScale().timeToCoordinate(clock(b));if(x==null||x<-spacing||x>w+spacing)continue;
      const pixelStep=Math.abs(priceSeries.priceToCoordinate(b.low+b.bin_step)-priceSeries.priceToCoordinate(b.low));
      const low=Math.min(b.low,candle?.low??b.low),high=Math.max(b.high,candle?.high??b.high);
      const merge=Math.max(1,Math.ceil(13/(pixelStep||1)),Math.ceil((high-low)/b.bin_step/40)),step=b.bin_step*merge,merged=new Map();
      for(const cell of b.cells){const k=Math.floor((cell.price+step*1e-8)/step),c=merged.get(k)||{price:k*step,buy:0,sell:0,unknown:0,observed:true};c.buy+=cell.buy;c.sell+=cell.sell;c.unknown+=cell.unknown;merged.set(k,c);}
      // Unobserved rows are unavailable, never fabricated zero-size trades.
      for(let k=Math.floor((low+step*1e-8)/step);k<=Math.floor((high+step*1e-8)/step);k++)if(!merged.has(k))merged.set(k,{price:k*step,observed:false});
      const cells=[...merged.values()],width=Math.min(150,spacing*.85),max=Math.max(1,...cells.filter(c=>c.observed).map(c=>c.buy+c.sell+c.unknown));
      for(const cell of cells){
        const y=priceSeries.priceToCoordinate(cell.price+step/2),bottom=priceSeries.priceToCoordinate(cell.price),top=priceSeries.priceToCoordinate(cell.price+step);
        if(y==null||y<12||y>h-20)continue;
        const height=Math.max(1,Math.abs(bottom-top));
        ctx.fillStyle=window.ChartAppearance?.values().background||'#14252e';ctx.fillRect(x-width/2,y-height/2,width,height);
        if(!cell.observed){ctx.fillStyle=(window.ChartAppearance?.values().text||'#b0c3cc')+'0c';ctx.fillRect(x-width/2,y-height/2,width,height);if(height>=10){ctx.fillStyle=window.ChartAppearance?.values().text||'#b0c3cc';ctx.textAlign='right';ctx.fillText('—',x-5,y+3);ctx.textAlign='left';ctx.fillText('—',x+5,y+3);}continue;}
        ctx.fillStyle=red+Math.round(25+110*cell.sell/max).toString(16).padStart(2,'0');ctx.fillRect(x-width/2,y-height/2,width/2,height);
        ctx.fillStyle=green+Math.round(25+110*cell.buy/max).toString(16).padStart(2,'0');ctx.fillRect(x,y-height/2,width/2,height);
        if(height>=10){ctx.fillStyle=red;ctx.textAlign='right';ctx.fillText(compact(cell.sell),x-5,y+3);ctx.fillStyle=green;ctx.textAlign='left';ctx.fillText(compact(cell.buy),x+5,y+3);}
      }
      const y=priceSeries.priceToCoordinate(b.high);if(y!=null){ctx.textAlign='center';ctx.fillStyle=b.delta>=0?green:red;ctx.fillText('Δ '+compact(b.delta)+(b.unknown?' · ? '+compact(b.unknown):''),x,Math.max(30,y-24));}
    }
    ctx.restore();
  }
  // Draw after the footprint cells, which otherwise cover the native price line.
  function priceLine(ctx,w,h,series,bars){
    const last=bars.at(-1),y=last&&series.priceToCoordinate(last.close);if(y==null||y<0||y>h)return;
    ctx.save();ctx.strokeStyle=priceColour(last);ctx.lineWidth=1;ctx.setLineDash([2,3]);ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke();ctx.restore();
  }
  return {rows,activity,footprint,compact,candleStyle,priceLine,priceColour};
})();
