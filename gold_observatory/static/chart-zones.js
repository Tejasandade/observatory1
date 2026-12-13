"use strict";
// Independent chart timeframe observations. Never reads or modifies an A–B leg.
window.ChartZones = (() => {
  const byId=id=>document.getElementById(id), colors={bullish:'#71cbb1',bearish:'#ec8d8d'};
  let data=null, callbacks, selected=null, hidden=new Set(), key='',replayHidden=null;
  function preferences(){try{return JSON.parse(localStorage.getItem('gold-chart-zones-v1')||'{}');}catch{return {};}}
  function persist(){if(data?.replay_context)return;try{localStorage.setItem('gold-chart-zones-v1',JSON.stringify({version:2,fvg:byId('show-chart-fvg').checked,origin:byId('show-chart-origin').checked,filter:byId('chart-zone-filter').value,limit:Number(byId('chart-zone-limit').value),hidden:[...hidden].slice(-200)}));}catch{}}
  function layers(z){const all=byId('chart-zone-filter').value==='all';return {
    fvg:byId('show-chart-fvg').checked&&(all||z.gap_status!=='filled'),
    origin:byId('show-chart-origin').checked&&(all||z.origin_status!=='invalidated')
  };}
  function visible(){return (data?.chart_patterns?.zones||[]).filter(z=>!hidden.has(z.id)&&(layers(z).fvg||layers(z).origin)).slice(-Number(byId('chart-zone-limit').value||20));}
  function geometry(z,origin=false){const end=origin?z.origin_invalidated_us:z.gap_filled_us;return {
    x:callbacks.coordinate(z.confirmed_us), // Never project a newly known zone backward over its formation candles.
    right:callbacks.coordinate(end||data?.chart_patterns?.observed_through_us),
    top:callbacks.price(origin?z.origin_high:z.upper),bottom:callbacks.price(origin?z.origin_low:z.lower)
  };}
  function status(){
    const p=data?.chart_patterns,on=byId('show-chart-fvg').checked||byId('show-chart-origin').checked,count=visible().length;
    byId('chart-zone-summary').textContent=!on?'Chart zones off':!p?'Chart zones waiting': `Chart zones · ${data.timeframe} · ${count} ${count===1?'zone':'zones'}`;
    const asof=p?.observed_through_us?new Date(p.observed_through_us/1000).toISOString().replace('T',' ').slice(0,16)+' UTC':'unavailable';
    const filled=(p?.zones||[]).filter(z=>z.gap_status==='filled').length;
    byId('chart-zone-status').textContent=p?`${p.timeframe} only · ${p.bar_count}/${p.bar_limit} recent closed bars · ${p.candidate_count} detected · ${count} displayed${byId('chart-zone-filter').value==='open'&&filled?' · '+filled+' filled gaps hidden (choose All recent)':''}${p.gap_count?' · '+p.gap_count+' gaps':''}${p.truncated_count?' · '+p.truncated_count+' beyond zone cap':''} · through ${asof} · independent of A–B`:'Waiting for complete chart candles.';
    byId('chart-zone-status').title=(p?.message||'')+' '+(p?.history_basis||'');
    const hiddenCount=(p?.zones||[]).filter(z=>hidden.has(z.id)).length;
    byId('restore-chart-zones').disabled=!hiddenCount;
    byId('restore-chart-zones').textContent=hiddenCount?`Restore ${hiddenCount} hidden`:'Restore hidden';
  }
  function selectionText(z){return `${z.timeframe} chart ${z.direction} · FVG ${z.lower.toFixed(2)}–${z.upper.toFixed(2)} (${z.gap_status.replaceAll('_',' ')}) · Origin / OB proxy ${z.origin_low.toFixed(2)}–${z.origin_high.toFixed(2)} (${z.origin_status.replaceAll('_',' ')})${z.path_gap?' · incomplete path':''} · Delete hides locally; restore under Chart zones`;}
  function clearSelection(){selected=null;}
  function select(z){callbacks.clearDrawing();selected=z.id;byId('selection-name').textContent=`${z.timeframe} chart ${z.direction} zone`;byId('drawing-hint').textContent=selectionText(z);byId('drawing-hint').title=selectionText(z);byId('hide-mtl-zone').hidden=false;byId('delete-drawing').disabled=false;callbacks.dirty();}
  function hide(){if(!selected)return;hidden.add(selected);if(hidden.size>200)hidden.delete(hidden.values().next().value);callbacks.clearDrawing();byId('drawing-hint').textContent='Chart zone hidden locally · Restore under Chart zones · A–B unchanged';persist();status();callbacks.dirty();}
  function hit(p){return [...visible()].reverse().find(z=>{const l=layers(z);return [false,true].some(origin=>{if(origin?!l.origin:!l.fvg)return false;const g=geometry(z,origin);return Object.values(g).every(Number.isFinite)&&p.x>=g.x-5&&p.x<=g.right+5&&p.y>=g.top-5&&p.y<=g.bottom+5;});});}
  function draw(ctx,w,h){const slots=[];for(const z of visible())for(const origin of [false,true]){
    const l=layers(z);if(origin?!l.origin:!l.fvg)continue;const g=geometry(z,origin);
    if(!Object.values(g).every(Number.isFinite)||g.right<0||g.x>w||g.bottom<0||g.top>h)continue;
    const col=window.ChartAppearance?ChartAppearance.palette()[z.direction==='bullish'?'green':'red']:colors[z.direction],left=Math.max(0,g.x),right=Math.min(w,Math.max(g.x+3,g.right)),top=g.top,bottom=g.bottom,done=origin?z.origin_status==='invalidated':z.gap_status==='filled';
    ctx.lineWidth=selected===z.id?2:1;ctx.strokeStyle=col+(done?'80':'aa');ctx.fillStyle=col+(selected===z.id?'28':done?'0a':'12');ctx.setLineDash(origin||done?[4,3]:[]);ctx.fillRect(left,top,right-left,Math.max(1,bottom-top));ctx.strokeRect(left,top,right-left,Math.max(1,bottom-top));ctx.setLineDash([]);
    // Label only the selected box, or boxes wide enough to read. A bounded
    // recent set and a leader preserve the actual price when labels collide.
    if(selected!==z.id&&right-left<70)continue;
    let y=Math.max(15,Math.min(h-8,top-4)),x=Math.max(5,Math.min(left+5,w-195));const original=y;
    while(slots.some(v=>Math.abs(v-y)<15)&&y>20)y-=15;slots.push(y);
    if(y!==original){ctx.beginPath();ctx.moveTo(x,top);ctx.lineTo(x,y);ctx.stroke();}
    const text=`${z.timeframe} ${origin?'origin':'FVG'}${done?' · filled':selected===z.id?' · '+(origin?z.origin_status:z.gap_status).replaceAll('_',' '):''}`;
    ctx.font='10px Segoe UI, sans-serif';ctx.fillStyle=(window.ChartAppearance?.values().background||'#11191e')+'dc';ctx.fillRect(x-3,y-11,ctx.measureText(text).width+7,15);ctx.fillStyle=col;ctx.fillText(text,x,y);
  }}
  // Distant historical gaps must not squash the visible candles. A deliberately
  // selected zone may expand the scale so its bounds can be inspected.
  function scale(range,logical){const values=[];for(const z of visible().filter(z=>z.id===selected))for(const origin of [false,true]){const l=layers(z);if(origin?!l.origin:!l.fvg)continue;const g=geometry(z,origin);if(Object.values(g).every(Number.isFinite)&&logical(g.x)<=range.to&&logical(g.right)>=range.from)values.push(origin?z.origin_low:z.lower,origin?z.origin_high:z.upper);}return values;}
  function render(s){const next=s?`${s.instrument}/${s.timeframe}`:'';if(s?.replay_context&&!replayHidden){replayHidden=hidden;hidden=new Set(hidden);clearSelection();}else if(!s?.replay_context&&replayHidden){hidden=replayHidden;replayHidden=null;clearSelection();}data=s;if(next!==key){key=next;clearSelection();}if(selected){const z=visible().find(x=>x.id===selected);if(!z)callbacks.clearDrawing();else{byId('drawing-hint').textContent=selectionText(z);byId('drawing-hint').title=selectionText(z);}}status();}
  function init(cbs){callbacks=cbs;const p=preferences();hidden=new Set(Array.isArray(p.hidden)?p.hidden.filter(x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x)).slice(-200):[]);byId('show-chart-fvg').checked=p.fvg===true;byId('show-chart-origin').checked=p.origin===true;byId('chart-zone-filter').value=p.version===2&&p.filter==='open'?'open':'all';byId('chart-zone-limit').value=[10,20,40].includes(p.limit)?p.limit:20;
    for(const id of ['show-chart-fvg','show-chart-origin','chart-zone-filter','chart-zone-limit'])byId(id).onchange=()=>{if(selected&&!visible().some(z=>z.id===selected))callbacks.clearDrawing();persist();status();callbacks.dirty();};
    byId('restore-chart-zones').onclick=()=>{for(const z of data?.chart_patterns?.zones||[])hidden.delete(z.id);byId('drawing-hint').textContent='Chart zones restored · A–B unchanged';persist();status();callbacks.dirty();};status();
  }
  return {init,render,draw,scale,hit,select,hide,clearSelection,hasSelection:()=>!!selected};
})();
