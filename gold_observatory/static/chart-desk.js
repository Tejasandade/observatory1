"use strict";
window.ChartDesk = (() => {
  const byId=id=>document.getElementById(id), colors=ChartAppearance.palette();
  let chart, series, activitySeries, ema20, ema50, markers, data=null, plotBars=[], callbacks, key='', signature='', tool='select', anchors=[], hover=null, selected=null, editing=null, shownPlan=null, ruler=null, dirty;
  const seconds=t=>t/1e6, fmt=n=>Number(n).toFixed(2);
  let emaSignature='', drag=null, draft=null, zoneSelected=null, suppressClick=0, activityOn=true, rulerSizes=preferences().rulerSizes||{}, rulerMarket=null, priceFormatKey='', saving=false, positionSide='long', activityKey='';
  let magnet='off',hideAll=false,lockAll=false,pressureSeries=null,axisTimer='',axisFresh=false,objectsSignature='',activityLayer=null,activityHover=null;
  let actionSource=null,replayMode=null,replaySaved=null,replayPicker=null,pickerTime=null;
  let flowReadError=null,structure=null,evidence=null;
  const fibDefault=[0,.236,.382,.5,.618,.786,1],mtlFrames=['12M','6M','3M','1M','1w','1d','4h','3h','2h','1h','45m','30m','15m','10m','5m','3m','2m','1m'];
  function preferences(){try{return JSON.parse(localStorage.getItem('gold-chart-preferences-v1')||'{}');}catch{return {};}}
  function storePreferences(){if(replayMode)return;try{const modes=preferences().activityModes||{};if(data)modes[data.instrument]=byId('activity-select').value;localStorage.setItem('gold-chart-preferences-v1',JSON.stringify({activityModes:modes,activityOn,strongBody:byId('show-strong-body').checked,bubbles:byId('show-volume-bubbles').checked,candleStyle:byId('candle-style').value,activity:byId('activity-select').value,ema:byId('show-ema').checked,periods:[1,2].map(i=>Number(byId('ema-period-'+i).value)),colors:[1,2].map(i=>byId('ema-color-'+i).value),day:byId('show-day-levels').checked,origin:byId('show-origin').checked,pipSize:Number(byId('pip-size').value),rulerSizes}));}catch{}}
  function advance(t,steps){const f=data?.timeframe||'1m';if(f.endsWith('M')){const d=new Date(t/1000);return Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+parseInt(f)*steps,1)*1000;}if(f.endsWith('t'))return t+steps*Math.max(1,(plotBars.at(-1)?.start_us-plotBars.at(-2)?.start_us)||1e6);const unit={s:1,m:60,h:3600,d:86400,w:604800}[f.at(-1)];return t+steps*parseInt(f)*unit*1e6;}
  function distance(t,edge){const f=data?.timeframe||'1m';if(f.endsWith('M')){const a=new Date(t/1000),b=new Date(edge/1000);return ((a.getUTCFullYear()-b.getUTCFullYear())*12+a.getUTCMonth()-b.getUTCMonth())/parseInt(f);}return (t-edge)/(advance(edge,1)-edge);}
  function coordinate(t){
    const direct=chart.timeScale().timeToCoordinate(seconds(t));
    if(direct!=null)return direct;
    const bars=plotBars; if(!bars.length)return null;
    const i=bars.findIndex(c=>c.start_us>=t);
    const logical=i===-1?bars.length-1+distance(t,bars.at(-1).start_us):i===0?distance(t,bars[0].start_us):i;
    return chart.timeScale().logicalToCoordinate(logical);
  }
  const point=a=>({x:coordinate(a.time_us),y:series.priceToCoordinate(a.price)});
  function anchor(p){
    if(!p||!data?.candles.length)return null;
    const logical=chart.timeScale().coordinateToLogical(p.x),price=series.coordinateToPrice(p.y);
    if(logical==null||price==null||price<=0)return null;
    const i=Math.round(logical),bars=plotBars;
    const time=bars[i]?.start_us??(i<0?advance(bars[0].start_us,i):advance(bars.at(-1).start_us,i-bars.length+1));
    const snapped=ChartTools.snap(price,bars[i],v=>series.priceToCoordinate(v),p.y,magnet),tick=tickSize()||.01;return {time_us:Math.round(time),price:Number((Math.round(snapped/tick)*tick).toFixed(8))};
  }
  let paintLineStyle='solid';
  function line(ctx,x1,y1,x2,y2,color,dashed=false){ctx.strokeStyle=color;ctx.setLineDash(dashed==='dotted'?[2,3]:dashed?[5,4]:paintLineStyle==='dashed'?[6,4]:paintLineStyle==='dotted'?[2,3]:[]);ctx.beginPath();ctx.moveTo(x1,y1);ctx.lineTo(x2,y2);ctx.stroke();ctx.setLineDash([]);}
  let compactLabelSlots=null;
  function label(ctx,text,x,y,color){
    ctx.font='11px Segoe UI, sans-serif';
    if(compactLabelSlots){
      const {width,height,rows}=compactLabelSlots;
      if(x<0||y<13||y>height-4)return;
      const available=width-x-5;
      if(available<40)return;
      if(ctx.measureText(text).width>available){
        while(text.length&&ctx.measureText(text+'…').width>available)text=text.slice(0,-1);
        text+='…';
      }
      const right=x+ctx.measureText(text).width;
      if(rows.some(row=>Math.abs(row.y-y)<17&&x<row.right+5&&right>row.x-5))return;
      rows.push({x,y,right});
    }
    ctx.fillStyle=ChartAppearance.values().background+'e6';
    ctx.fillRect(x-3,y-12,ctx.measureText(text).width+8,17);
    ctx.fillStyle=color;
    ctx.fillText(text,x,y);
  }
  function planFor(d){return ChartMath.position(d.anchors[0].price,d.anchors[1].price,d.reward_multiple||2,d.target_price??null,d.position_side||'auto');}
  function pipSize(){const n=Number(byId('pip-size').value);return Number.isFinite(n)&&n>0?n:.1;}
  function tickSize(){const n=Number(data?.product?.tick_size);return Number.isFinite(n)&&n>0?n:null;}
  function planPreview(){const e=Number(byId('position-entry').value),stop=Number(byId('position-stop').value),target=Number(byId('position-target').value),side=byId('position-side').value,p=ChartMath.position(e,stop,2,target,side);byId('position-summary').textContent=p.valid?`${fmt(p.multiple)}R before costs · risk distance $${fmt(p.risk)} / ${fmt(p.risk/pipSize())} ${data?.metadata.ruler_unit||'pips'} · Save properties to apply`:'Invalid prices for this direction; saved plan is preserved.';}
  function handles(d){const points=d.anchors.map(point);if(d.kind==='position'){const p=points[0],q=points[1];points.push({x:Math.max(p.x,q.x,Math.min(p.x,q.x)+70),y:series.priceToCoordinate(planFor(d).target)});}return points;}
  function planFields(d){const p=planFor(d);byId('position-side').value=p.direction;byId('position-entry').value=fmt(p.entry);byId('position-stop').value=fmt(p.stop);byId('position-target').value=fmt(p.target);byId('position-summary').textContent=`${fmt(p.multiple)}R before costs · risk distance $${fmt(p.risk)} / ${fmt(p.risk/pipSize())} ${data?.metadata.ruler_unit||'pips'}`;}
  function paintDrawing(ctx,d,w,h){
    if(hideAll||d.hidden||!d.all_frames&&d.timeframe!==data.timeframe)return;
    const p=point(d.anchors[0]),q=d.anchors[1]?point(d.anchors[1]):null,col=ChartAppearance.resolve(d.color);
    if(p.x==null||p.y==null||q&&(q.x==null||q.y==null))return;
    paintLineStyle=d.line_style||'solid';ctx.lineWidth=d.id===selected?Math.max(2,d.line_width||1):d.line_width||1;
    const extra=ChartTools.draw(ctx,d,w,h,{point,price:v=>series.priceToCoordinate(v),candles:data.candles,color:col,line,label,pip:pipSize(),tick:tickSize()});
    if(extra){}else if(d.kind==='horizontal'){line(ctx,0,p.y,w,p.y,col);label(ctx,`${d.label} · ${fmt(d.anchors[0].price)}`,8,p.y-5,col);}
    else if(d.kind==='trend'){line(ctx,p.x,p.y,q.x,q.y,col);label(ctx,d.label,p.x+5,p.y-6,col);}
    else if(d.kind==='rectangle'){
      const x=Math.min(p.x,q.x),y=Math.min(p.y,q.y),right=d.extend_right?w:Math.max(p.x,q.x);
      ctx.fillStyle=col+'18';ctx.fillRect(x,y,right-x,Math.abs(q.y-p.y));ctx.strokeStyle=col;ctx.strokeRect(x,y,right-x,Math.abs(q.y-p.y));label(ctx,d.label,x+5,y-5,col);
    }else if(d.kind==='fib'){
      line(ctx,p.x,p.y,q.x,q.y,col,true);const left=Math.min(p.x,q.x),right=d.extend_right?w:Math.max(p.x,q.x);
      for(const f of ChartMath.fib(d.anchors[0],d.anchors[1],d.fib_levels||fibDefault)){const y=series.priceToCoordinate(f.price);if(y==null)continue;line(ctx,left,y,right,y,col,f.ratio!==0&&f.ratio!==1);label(ctx,`${f.ratio} · ${fmt(f.price)}`,Math.max(5,left+5),y-4,col);}
      label(ctx,d.label,Math.max(5,left+5),Math.min(p.y,q.y)-23,col);
    }else if(d.kind==='leg'){
      ctx.fillStyle=col+'0d';ctx.fillRect(Math.min(p.x,q.x),0,Math.abs(q.x-p.x),h);
      line(ctx,p.x,0,p.x,h,col,true);line(ctx,q.x,0,q.x,h,col,true);label(ctx,'A',p.x+5,35,col);label(ctx,'B · '+d.label,q.x+5,35,col);
    }else if(d.kind==='position'){
      const plan=planFor(d),yt=series.priceToCoordinate(plan.target),left=Math.min(p.x,q.x),right=Math.max(p.x,q.x,left+70);
      if(yt==null)return;ctx.fillStyle=colors.red+'23';ctx.fillRect(left,Math.min(p.y,q.y),right-left,Math.abs(p.y-q.y));ctx.fillStyle=colors.green+'23';ctx.fillRect(left,Math.min(p.y,yt),right-left,Math.abs(p.y-yt));
      for(const [name,y,value,c] of [['Entry',p.y,plan.entry,colors.blue],['Stop',q.y,plan.stop,colors.red],['Target',yt,plan.target,colors.green]]){line(ctx,left,y,right,y,c);label(ctx,`${name} ${fmt(value)}`,right+5,y-3,c);}
      label(ctx,`MANUAL ${plan.direction.toUpperCase()} · ${fmt(plan.multiple)}R before costs · risk distance $${fmt(plan.risk)}`,left,Math.min(p.y,q.y,yt)-24,col);
    }else if(d.kind==='measure'){
      const m=ChartMath.measurement(d.anchors[0],d.anchors[1],data.candles,pipSize(),tickSize());line(ctx,p.x,p.y,q.x,q.y,colors.blue,true);line(ctx,p.x,q.y,q.x,q.y,colors.blue,true);line(ctx,p.x,p.y,p.x,q.y,colors.blue,true);
      label(ctx,`${m.change>=0?'+':''}$${fmt(m.change)} · ${fmt(m.percent)}% · ${fmt(m.seconds/60)} min · ${m.bars} bars · ${fmt(m.pips)} ${data?.metadata.ruler_unit||'pips'}${m.ticks==null?'':` · ${fmt(m.ticks)} ticks`}`,Math.max(5,Math.min(p.x,q.x)),Math.min(p.y,q.y)-7,colors.blue);
    }
    if(d.id===selected){for(const z of handles(d)){ctx.fillStyle=d.locked?'#11191e':col;ctx.strokeStyle=col;const y=d.kind==='leg'?35:z.y;ctx.fillRect(z.x-5,y-5,10,10);ctx.strokeRect(z.x-5,y-5,10,10);}}paintLineStyle='solid';
  }
  function paint(ctx,w,h){
    if(!data)return;
    compactLabelSlots=window.innerWidth<=650
      ? {width:w,height:h,rows:[]} : null;ctx.save();ctx.beginPath();ctx.rect(0,0,w,h);ctx.clip();
    structure?.paint(ctx,w,h);
    if(replayMode){
      paintVolume(ctx,w,h);
      if(byId('candle-style').value==='footprint'){ChartFlow.footprint(ctx,w,h,chart,series,data.flow,plotBars);ChartFlow.priceLine(ctx,w,h,series,plotBars);}
      for(const l of hideAll?[]:data.levels||[]){const y=series.priceToCoordinate(l.upper);if(y!=null){line(ctx,0,y,w,y,colors.gold,true);label(ctx,l.label,8,y-4,colors.gold);}}
      if(!hideAll)ChartZones.draw(ctx,w,h);
      for(const d of data.drawings||[])paintDrawing(ctx,draft?.id===d.id?draft:d,w,h);
      if(ruler)paintDrawing(ctx,ruler,w,h);replayMode.paint?.(ctx,w,h);paintPreview(ctx,w,h);ctx.restore();return;
    }
    if(replayPicker&&pickerTime!=null){const x=coordinate(pickerTime);if(x!=null){line(ctx,x,0,x,h,colors.gold,true);label(ctx,'Start replay here',Math.min(w-120,Math.max(8,x+8)),58,colors.gold);}}
    ChartLiquidity.legend(ctx,w,h,data,series,chart,plotBars);paintVolume(ctx,w,h);
    window.QuantDesk?.draw(ctx,w,h,data);
    if(byId('candle-style').value==='footprint'){ChartFlow.footprint(ctx,w,h,chart,series,data.flow,plotBars);ChartFlow.priceLine(ctx,w,h,series,plotBars);}
    for(const l of hideAll?[]:data.levels||[]){const y1=series.priceToCoordinate(l.upper),y2=series.priceToCoordinate(l.lower);if(y1==null||y2==null)continue;ctx.fillStyle='#d2b47b15';ctx.fillRect(0,y1,w,Math.max(1,y2-y1));line(ctx,0,y1,w,y1,colors.gold,true);label(ctx,l.label,8,y1-4,colors.gold);}
    for(const d of [...(data.drawings||[])].reverse())paintDrawing(ctx,draft?.id===d.id?draft:d,w,h);
    if(ruler)paintDrawing(ctx,ruler,w,h);
    if(byId('show-day-levels').checked&&data.daily_reference){const day=data.daily_reference,x=coordinate(day.end_us);if(x!=null)for(const [name,value] of [[data.metadata.source==='mt5'?'Previous broker-day high':'Previous UTC-day high',day.high],[data.metadata.source==='mt5'?'Previous broker-day low':'Previous UTC-day low',day.low]]){const y=series.priceToCoordinate(value);if(y!=null){line(ctx,Math.max(0,x),y,w,y,colors.blue,true);if(x<w)label(ctx,`${name} · ${fmt(value)}`,Math.max(5,x+5),y-4,colors.blue);}}}
    if(!hideAll&&byId('show-mtl').checked&&data.methodology&&!data.drawings.find(d=>d.id===data.methodology.leg_id)?.hidden){
      const slots=[];
      paintLineStyle='solid';
      const tag=(text,x,y,col)=>{if(y<0||y>h)return;ctx.font='10px Segoe UI, sans-serif';const width=ctx.measureText(text).width+8;x=Math.max(5,Math.min(x,w-width-5));const original=y;let yy=Math.max(17,Math.min(h-8,y)),tries=0;while(slots.some(v=>x<v.x+v.width&&x+width>v.x&&Math.abs(v.y-yy)<14)&&tries++<6)yy=original+(tries%2?1:-1)*Math.ceil(tries/2)*15;if(yy<17||yy>h-8)return;slots.push({x,y:yy,width});if(Math.abs(yy-original)>5)line(ctx,x,original,x,yy,col+'80',true);ctx.fillStyle=ChartAppearance.values().background+'dc';ctx.fillRect(x-3,yy-11,width,15);ctx.fillStyle=col;ctx.fillText(text,x,yy);};
      for(const z of data.methodology.zones){
        const x=coordinate(z.start_us),right=data.methodology.extend_boxes?w:coordinate(z.confirmed_us),end=data.methodology.extend_boxes?w:coordinate(data.methodology.line_end_us||data.candles.at(-1)?.start_us),hi=series.priceToCoordinate(z.upper),lo=series.priceToCoordinate(z.lower),col=colors[z.direction==='bullish'?'green':'red'];
        if([x,right,end,hi,lo].some(v=>v==null)||Math.max(right,end)<0||x>w)continue;
        ctx.fillStyle=col+(zoneSelected===z.id?'28':'12');ctx.fillRect(x,hi,right-x,Math.max(1,lo-hi));ctx.strokeStyle=col+'aa';ctx.lineWidth=zoneSelected===z.id?2:1;ctx.strokeRect(x,hi,right-x,Math.max(1,lo-hi));
        const mid=series.priceToCoordinate(z.midpoint),text=`${z.timeframe} ${z.outside?'OUT ':' '}FVG · ${z.number||1}`;
        line(ctx,x,mid,right,mid,col+'aa','dotted');tag(text,Math.max(5,Math.min((Math.max(0,x)+Math.min(w,right))/2-35,w-120)),hi-5,col);
        if(!z.outside)for(const [name,value,dashed] of [['C1',z.c1,false],['C2',z.c2,true]]){const y=series.priceToCoordinate(value);line(ctx,x,y,end,y,col,dashed);tag(`${z.timeframe} ${name} #${z.number||1}`,Math.max(5,Math.min(end-100,w-110)),y-3,col);}
        if(byId('show-origin').checked){const top=series.priceToCoordinate(z.origin_high),bottom=series.priceToCoordinate(z.origin_low);ctx.fillStyle=z.origin_status==='invalidated'?'#81919c19':col+'18';ctx.fillRect(x,top,right-x,bottom-top);line(ctx,x,top,right,top,col,true);line(ctx,x,bottom,right,bottom,col,true);if(zoneSelected===z.id)tag(`Origin / OB proxy · ${z.origin_status.replaceAll('_',' ')}`,Math.max(5,Math.min(x+5,w-250)),top-4,col);}
      }
    }
    if(!hideAll)ChartZones.draw(ctx,w,h);
      if(shownPlan){
        let p=data.paper?.items.find(x=>x.id===shownPlan.id)||shownPlan;
        if(shownPlan.autonomous){
          const x=data.live?.autonomous?.items.find(x=>x.id===shownPlan.id);
          if(!x||data.live.autonomous.status!=='live'){shownPlan=null;p=null;}
          else p={...x.plan,reference_entry:x.paper?.entry??x.geometry?.entry??x.plan.trigger??x.boundary,instrument:x.instrument,timeframe:x.timeframe,autonomous:true,
            reference_label:x.paper?'Recorded paper entry':x.geometry?.entry!=null?'Assessed quote':x.plan.trigger!=null?'Confirmation trigger':'Retest boundary',
            objective_label:x.paper?'Target':'Watch objective',status:window.SignalPolicyDesk?.policy(x.id)?.readiness?.watch_observation?'objective_before_entry':x.stage};
        }
      if(shownPlan.client_thesis){
        const t=data.entry_assistant?.items.find(x=>x.id===shownPlan.id),a=t?.assessment;
        if(!a?.plan||t.version!==shownPlan.thesis_version||data.entry_assistant.unavailable||['invalidated','expired','target_reached'].includes(a.stage)){shownPlan=null;p=null;}
        else p={...a.plan,reference_entry:a.plan.entry,instrument:t.instrument,timeframe:t.timeframe,client_thesis:true,status:a.stage};
      }
      if(p&&p.instrument===data.instrument&&p.timeframe===data.timeframe){for(const [name,value,col] of [[p.reference_label||'Entry reference',p.reference_entry,colors.blue],['Stop / invalidation',p.stop,colors.red],[p.objective_label||'Target',p.target,colors.green]]){const y=series.priceToCoordinate(value);if(y==null)continue;line(ctx,0,y,w,y,col,true);label(ctx,`${name} ${fmt(value)} · ${p.client_thesis?'THESIS / EXPERIMENTAL':p.autonomous?'CONDITIONAL / EXPERIMENTAL':'PAPER'} ${p.status}`,Math.max(5,w-300),y-4,col);}}
    }
    paintPreview(ctx,w,h);
    ctx.restore();
  }
  function paintPreview(ctx,w,h){
    if(!anchors.length)return;let preview=[...anchors];if(hover&&!['horizontal','vertical','text','price_note','anchored_profile'].includes(tool))preview.push(hover);while(preview.length<ChartTools.count(tool)&&tool!=='path')preview.push(preview.at(-1));paintDrawing(ctx,{kind:tool,anchors:preview,color:byId('drawing-color').value,label:'Preview',all_frames:true,extend_right:true,reward_multiple:Number(byId('reward-multiple').value)||2,fib_levels:fibDefault},w,h);
  }
  function setTool(next,side=positionSide){if(replayMode&&next==='leg')next='select';cancelDrag();tool=next;positionSide=side;anchors=[];hover=null;editing=null;byId('drawing-controls').open=false;byId('fib-settings').hidden=next!=='fib';byId('mtl-settings').hidden=next!=='leg';byId('position-settings').hidden=true;byId('rr-setting').hidden=next!=='position';byId('extend-setting').hidden=!['rectangle','fib'].includes(next);
    if(next==='leg'&&!selected){document.querySelectorAll('[data-mtl-frame]').forEach(x=>x.checked=['1d','4h','1h',data?.timeframe].includes(x.dataset.mtlFrame));byId('mtl-extend-boxes').checked=false;byId('show-mtl').checked=true;}
    document.querySelectorAll('[data-tool]').forEach(b=>b.classList.toggle('active',b.dataset.tool===next&&(!b.dataset.side||b.dataset.side===positionSide)));
    byId('selection-name').textContent=next==='select'?'Cursor':next==='position'?positionSide.toUpperCase()+' plan':document.querySelector(`[data-tool="${next}"]`)?.textContent||next;
    byId('drawing-hint').textContent=next==='select'?'Click to select · Drag to move · Delete removes':next==='horizontal'?'Click a price to save a level':next==='position'?'Click ENTRY once · Then drag entry / stop / target · Settings for exact prices':next==='measure'?'Click two points · Pips use your configured price unit':next==='fib'?'Click A, then B · 0 = B, 1 = A':next==='path'?'Click path points · Enter to finish · Esc cancels':ChartTools.count(next)===1?'Click to place · Double-click drawing for settings':ChartTools.count(next)===3?'Click three points · Start, second point, then width/control/end':'Click two points · Drag handles to adjust';
    chart.applyOptions({handleScroll:next==='select',handleScale:next==='select'});workspaceUI();mtlStatus();dirty?.();
  }

  async function saveDrawing(d,id){
    if(replayMode){const saved={...d,id:id||'replay-'+crypto.randomUUID()};data.drawings=[saved,...data.drawings.filter(x=>x.id!==saved.id)];objects(data);setTool('select');select(saved.id);byId('drawing-hint').textContent='Replay annotation · saved in this session only';return;}
    if(saving)return;saving=true;
    try{const r=await fetch('/api/drawings'+(id?'/'+encodeURIComponent(id):''),{method:id?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)});if(!r.ok)throw Error(r.status===422?'Invalid geometry or settings; the saved drawing was preserved.':'Drawing could not be saved.');const saved=await r.json();setTool('select');await callbacks.refresh();if(window.ChartActions)window.dispatchEvent(new CustomEvent('chart-records-change',{detail:{instrument:saved.instrument,mode:'drawing',source:actionSource}}));if(data?.instrument===saved.instrument){data.drawings=[saved,...data.drawings.filter(x=>x.id!==saved.id)];select(saved.id);}byId('drawing-hint').textContent='Saved · Drag to move · Handles adjust anchors · Delete removes';}catch(e){byId('drawing-hint').textContent=e.message;anchors=[];dirty?.();}finally{saving=false;draft=null;dirty?.();}
  }
  function clean(d){return {...Object.fromEntries(['instrument','timeframe','kind','label','anchors','color','all_frames','extend_right'].map(k=>[k,d[k]])),reward_multiple:d.reward_multiple||2,locked:d.locked||false,fib_levels:d.fib_levels||fibDefault,mtl_frames:d.mtl_frames??null,mtl_outside:d.mtl_outside||false,mtl_hidden:d.mtl_hidden||[],mtl_extend_boxes:d.mtl_extend_boxes||false,position_side:d.position_side||'auto',target_price:d.target_price??null,hidden:d.hidden||false,text:d.text||'',font_size:d.font_size||12,line_width:d.line_width||1,line_style:d.line_style||'solid',profile_bins:d.profile_bins||32};}
  function select(id){ChartZones.clearSelection();selected=id;zoneSelected=null;byId('use-drawing-thesis').disabled=!!replayMode||!data?.drawings.some(x=>x.id===id&&['horizontal','rectangle'].includes(x.kind));for(const k of ['drawing-alert','drawing-add-level'])if(byId(k))byId(k).disabled=byId('use-drawing-thesis').disabled;const d=data?.drawings.find(x=>x.id===id);byId('drawing-label').value=d?.label||'';if(d){for(const [id,value] of [['drawing-text',d.text||''],['drawing-font-size',d.font_size||12],['drawing-line-width',d.line_width||1],['drawing-line-style',d.line_style||'solid'],['profile-bins',d.profile_bins||32]])byId(id).value=value;byId('drawing-color').value=ChartAppearance.resolve(d.color);byId('reward-multiple').value=d.reward_multiple||2;byId('fib-levels').value=(d.fib_levels||fibDefault).join(', ');byId('drawing-extend').checked=d.extend_right;byId('drawing-all-frames').checked=d.all_frames;byId('mtl-outside').checked=d.mtl_outside||false;const frames=d.mtl_frames??[...mtlFrames,d.timeframe];byId('mtl-extend-boxes').checked=d.mtl_extend_boxes||false;if(d.kind==='position')planFields(d);if(d.kind==='leg'&&!replayMode){for(const [i,k] of ['mtl-time-a','mtl-time-b'].entries())byId(k).value=new Date(d.anchors[i].time_us/1000).toISOString().slice(0,16);callbacks.analyse?.(d.id);}document.querySelectorAll('[data-mtl-frame]').forEach(x=>x.checked=frames.includes(x.dataset.mtlFrame));byId('selection-name').textContent=d.label+(d.locked?' · locked':'');byId('drawing-hint').textContent=d.locked?'Unlock to move or resize':'Drag body to move · Drag handles to adjust · Delete removes';}else{byId('selection-name').textContent='Cursor';byId('drawing-controls').open=false;}byId('fib-settings').hidden=(d?.kind||tool)!=='fib';byId('mtl-settings').hidden=(d?.kind||tool)!=='leg';byId('position-settings').hidden=d?.kind!=='position';byId('rr-setting').hidden=d?.kind!=='position';byId('extend-setting').hidden=!['rectangle','fib'].includes(d?.kind);for(const k of ['save-drawing-label','redraw-drawing','delete-drawing','lock-drawing'])byId(k).disabled=!d;byId('redraw-drawing').disabled=!d||d.locked;byId('lock-drawing').textContent=d?.locked?'Unlock':'Lock';byId('hide-mtl-zone').hidden=true;byId('hide-drawing').disabled=!d;byId('hide-drawing').textContent=d?.hidden?'Show':'Hide';workspaceUI();dirty?.();}
  function selectZone(z){select(data.methodology.leg_id);zoneSelected=z.id;byId('selection-name').textContent=`${z.timeframe} ${z.direction} ${z.outside?'outside ':''}FVG`;byId('drawing-hint').textContent=`${fmt(z.lower)}–${fmt(z.upper)} · EQ ${fmt(z.midpoint)}${z.outside?'':` · C1 ${fmt(z.c1)} · C2 ${fmt(z.c2)}`} · Origin ${z.origin_status.replaceAll('_',' ')} ${fmt(z.origin_low)}–${fmt(z.origin_high)}${z.origin_path_gap?' · incomplete path':''} · Delete hides this zone; select A/B to delete its leg`;byId('drawing-hint').title=byId('drawing-hint').textContent;byId('hide-mtl-zone').hidden=false;dirty?.();}
  function hit(p){
    return (data?.drawings||[]).find(d=>{
      if(hideAll||d.hidden||!d.all_frames&&d.timeframe!==data.timeframe)return false;
      const a=point(d.anchors[0]),b=d.anchors[1]?point(d.anchors[1]):a;
      if(a.x==null||a.y==null||b.x==null||b.y==null)return false;
      if(ChartTools.kinds.has(d.kind))return ChartTools.hit(d,p,{point,candles:data.candles});
      if(d.kind==='horizontal')return Math.abs(p.y-a.y)<7;
      if(d.kind==='leg')return Math.abs(p.x-a.x)<8||Math.abs(p.x-b.x)<8;
      if(d.kind==='fib')return ChartMath.segmentDistance(p,a,b)<8||p.x>=Math.min(a.x,b.x)-5&&(d.extend_right||p.x<=Math.max(a.x,b.x)+5)&&ChartMath.fib(d.anchors[0],d.anchors[1],d.fib_levels||fibDefault).some(f=>Math.abs(p.y-series.priceToCoordinate(f.price))<8);
      if(d.kind==='rectangle'||d.kind==='position'){const target=d.kind==='position'?series.priceToCoordinate(planFor(d).target):a.y;return p.x>=Math.min(a.x,b.x)-5&&(d.kind==='rectangle'&&d.extend_right||p.x<=Math.max(a.x,b.x,Math.min(a.x,b.x)+70)+5)&&p.y>=Math.min(a.y,b.y,target)-5&&p.y<=Math.max(a.y,b.y,target)+5;}
      return ChartMath.segmentDistance(p,a,b)<8;
    });
  }
  function zoneHit(p){if(hideAll||!byId('show-mtl').checked)return null;return [...(data?.methodology?.zones||[])].reverse().find(z=>{const x=coordinate(z.start_us),right=data.methodology.extend_boxes?chart.timeScale().width():coordinate(z.confirmed_us),end=data.methodology.extend_boxes?chart.timeScale().width():coordinate(data.methodology.line_end_us||data.candles.at(-1)?.start_us);if(x==null||p.x<x-5)return false;const hi=series.priceToCoordinate(z.upper),lo=series.priceToCoordinate(z.lower),origin=byId('show-origin').checked&&p.y>=series.priceToCoordinate(z.origin_high)-5&&p.y<=series.priceToCoordinate(z.origin_low)+5;return p.x<=right+5&&(origin||p.y>=hi-5&&p.y<=lo+5)||!z.outside&&p.x<=end+5&&[z.c1,z.c2].some(v=>Math.abs(p.y-series.priceToCoordinate(v))<7);});}

  function legInside(p){return (data?.drawings||[]).find(d=>!hideAll&&!d.hidden&&d.kind==='leg'&&(d.all_frames||d.timeframe===data.timeframe)&&p.x>=Math.min(coordinate(d.anchors[0].time_us),coordinate(d.anchors[1].time_us))&&p.x<=Math.max(coordinate(d.anchors[0].time_us),coordinate(d.anchors[1].time_us)));}
  function handleHit(d,p){if(!d||d.hidden||hideAll||lockAll||d.locked)return -1;return handles(d).findIndex(z=>d.kind==='leg'?Math.abs(p.x-z.x)<10:Math.hypot(p.x-z.x,p.y-z.y)<11);}

  function pointerPoint(e){const pane=chart.panes()[0],el=pane.getHTMLElement();if(!el)return null;const r=el.getBoundingClientRect();const p={x:e.clientX-r.left-chart.priceScale('left').width(),y:e.clientY-r.top};return p.x>=0&&p.x<=chart.timeScale().width()&&p.y>=0&&p.y<=pane.getHeight()?p:null;}
  function cancelDrag(){if(drag){const id=drag.pointer;drag=null;draft=null;if(byId('chart').hasPointerCapture(id))byId('chart').releasePointerCapture(id);chart.applyOptions({handleScroll:tool==='select',handleScale:tool==='select'});dirty?.();}}
  function installEditing(){const el=byId('chart');
    el.addEventListener('pointerdown',e=>{if(e.button!==0||tool!=='select'||saving||replayPicker||window.ChartActions?.owns(actionSource))return;const p=pointerPoint(e);if(!p)return;const current=data?.drawings.find(d=>d.id===selected),handle=handleHit(current,p),d=handle>=0?current:hit(p)||(!zoneSelected&&current?.kind==='leg'&&legInside(p)?.id===current.id&&!zoneHit(p)&&!ChartZones.hit(p)?current:null);if(!d)return;select(d.id);suppressClick=performance.now()+350;e.preventDefault();e.stopImmediatePropagation();if(lockAll||d.locked)return;const start=anchor(p);if(!start)return;drag={pointer:e.pointerId,origin:p,start,original:structuredClone(d),handle:handle>=0?handle:-1,moved:false,logical:chart.timeScale().coordinateToLogical(p.x),anchorLogical:d.anchors.map(a=>chart.timeScale().coordinateToLogical(coordinate(a.time_us)))};el.setPointerCapture(e.pointerId);chart.applyOptions({handleScroll:false,handleScale:false});},true);
    el.addEventListener('pointermove',e=>{const p=pointerPoint(e);if(!drag){if(tool==='select'&&p){const current=data?.drawings.find(d=>d.id===selected);el.style.cursor=handleHit(current,p)>=0?'crosshair':hit(p)?'grab':ChartZones.hit(p)||zoneHit(p)?'pointer':'default';}return;}e.preventDefault();e.stopImmediatePropagation();if(!p||e.pointerId!==drag.pointer)return;if(Math.hypot(p.x-drag.origin.x,p.y-drag.origin.y)<3&&!drag.moved)return;const dest=anchor(p);if(!dest)return;drag.moved=true;draft=structuredClone(drag.original);if(drag.handle>=0){if(draft.kind==='position'){if(drag.handle===2)draft.target_price=dest.price;else draft.anchors[drag.handle].price=dest.price;}else draft.anchors[drag.handle]=draft.kind==='leg'?{...draft.anchors[drag.handle],time_us:dest.time_us}:dest;}else{const shift=Math.round(chart.timeScale().coordinateToLogical(p.x)-drag.logical),price=dest.price-drag.start.price;draft.anchors=draft.anchors.map((a,i)=>{const j=Math.round(drag.anchorLogical[i]+shift),bars=data.candles,time=bars[j]?.start_us??(j<0?advance(bars[0].start_us,j):advance(bars.at(-1).start_us,j-bars.length+1));return {time_us:draft.kind==='horizontal'?a.time_us:Math.round(time),price:draft.kind==='leg'?a.price:Math.round((a.price+price)*100)/100};});if(draft.kind==='position'&&draft.target_price!=null)draft.target_price=Math.round((draft.target_price+price)*100)/100;}dirty?.();},true);
    el.addEventListener('pointerup',e=>{if(!drag||e.pointerId!==drag.pointer)return;e.preventDefault();e.stopImmediatePropagation();const changed=drag.moved,edit=draft;drag=null;el.releasePointerCapture(e.pointerId);chart.applyOptions({handleScroll:true,handleScale:true});suppressClick=performance.now()+350;if(changed&&edit)saveDrawing(clean(edit),edit.id);else draft=null;dirty?.();},true);
    el.addEventListener('pointercancel',()=>cancelDrag(),true);
    el.addEventListener('contextmenu',e=>{if(window.ChartActions?.owns(actionSource)){e.preventDefault();return;}if(tool!=='select')return;const p=pointerPoint(e);if(!p)return;const d=hit(p),cz=hideAll?null:ChartZones.hit(p),z=zoneHit(p);if(d){e.preventDefault();select(d.id);if(!replayMode)window.ChartActions?.context(actionSource,e,d,series.coordinateToPrice(p.y));byId('drawing-hint').textContent='Selected · Drag to move · Right-click for chart actions';}else if(cz){e.preventDefault();ChartZones.select(cz);}else if(z){e.preventDefault();selectZone(z);}else{const leg=legInside(p);if(leg){e.preventDefault();select(leg.id);}else{e.preventDefault();if(!replayMode){if(window.ChartActions)ChartActions.context(actionSource,e,null,series.coordinateToPrice(p.y));else ChartWorkbench.alertAt(series.coordinateToPrice(p.y));}}}});
  }

  function axisCoordinate(){return series?.priceToCoordinate(plotBars.at(-1)?.close)||0;}
  function workspaceUI(){byId('workspace').classList.toggle('drawing-active',!!selected||tool!=='select');byId('workspace').classList.toggle('mtl-active',tool==='leg'||data?.drawings.find(d=>d.id===selected)?.kind==='leg');}
  function finishPath(){if(tool!=='path'||anchors.length<2)return;const old=data.drawings.find(d=>d.id===editing);saveDrawing({...clean(old||{instrument:data.instrument,timeframe:data.timeframe,kind:'path',label:'Path',color:byId('drawing-color').value,all_frames:true,extend_right:false}),anchors:[...anchors]},editing);}
  function objects(s){const sig=JSON.stringify(s.drawings);if(sig===objectsSignature)return;objectsSignature=sig;const box=byId('chart-object-items');box.replaceChildren();for(const d of s.drawings){const row=document.createElement('article'),title=document.createElement('button');title.textContent=d.label+(d.hidden?' · hidden':'')+(d.locked?' · locked':'');title.onclick=()=>{select(d.id);byId('drawing-controls').open=true;};row.append(title);const show=document.createElement('button');show.textContent=d.hidden?'Show':'Hide';show.onclick=()=>saveDrawing({...clean(d),hidden:!d.hidden},d.id);const remove=document.createElement('button');remove.textContent='Delete';remove.onclick=()=>{select(d.id);byId('delete-drawing').click();};row.append(show,remove);box.append(row);}}
  function paintVolume(ctx,w,h){
    const bubbles=byId('show-volume-bubbles').checked,weighted=byId('candle-style').value==='volume';if(!bubbles&&!weighted)return;
    const range=chart.timeScale().getVisibleLogicalRange();if(!range)return;const rows=plotBars.slice(Math.max(0,Math.floor(range.from)-1),Math.ceil(range.to)+2),valid=rows.filter(c=>Number.isFinite(c.volume)&&c.volume>0),mean=valid.reduce((s,c)=>s+c.volume,0)/(valid.length||1)||1;
    const spacing=chart.timeScale().options().barSpacing;
    for(const c of rows){const x=coordinate(c.start_us);if(x<0||x>w)continue;const col=c.close>=c.open?colors.green:colors.red,ratio=Number.isFinite(c.volume)?Math.sqrt(c.volume/mean):1;
      if(weighted){const y1=series.priceToCoordinate(c.open),y2=series.priceToCoordinate(c.close),width=Math.max(1,Math.min(spacing*.9,spacing*.65*Math.max(.2,Math.min(2,ratio))));line(ctx,x,series.priceToCoordinate(c.high),x,series.priceToCoordinate(c.low),col);ctx.fillStyle=col;ctx.fillRect(x-width/2,Math.min(y1,y2),width,Math.max(1,Math.abs(y1-y2)));}
      if(bubbles&&valid.length&&Number.isFinite(c.volume)&&c.volume>0){ctx.fillStyle=col+'40';ctx.strokeStyle=col+'90';ctx.beginPath();ctx.arc(x,series.priceToCoordinate((c.high+c.low)/2),Math.max(2,Math.min(22,5*ratio)),0,Math.PI*2);ctx.fill();ctx.stroke();}
    }
  }

  function init(cbs){
    callbacks=cbs;byId('use-drawing-thesis').onclick=()=>{const d=data?.drawings.find(x=>x.id===selected);if(d&&['horizontal','rectangle'].includes(d.kind))window.ChartActions?ChartActions.open('entry',actionSource,d):callbacks.thesis?.(d);};const L=window.LightweightCharts;
    chart=L.createChart(byId('chart'),{autoSize:true,layout:{background:{color:'#11191e'},textColor:'#93a5b2',fontFamily:'Segoe UI, sans-serif',attributionLogo:true},grid:{vertLines:{color:'#1c272f'},horzLines:{color:'#1c272f'}},crosshair:{mode:L.CrosshairMode.Normal},timeScale:{timeVisible:true,secondsVisible:false,rightOffset:10,barSpacing:9,borderColor:'#33434d',lockVisibleTimeRangeOnResize:true},rightPriceScale:{minimumWidth:window.innerWidth<=650?0:85,borderColor:'#33434d',scaleMargins:{top:0.14,bottom:0.12}},handleScale:{axisPressedMouseMove:true,mouseWheel:true,pinch:true},handleScroll:true});
    series=chart.addSeries(L.CandlestickSeries,{upColor:'#71cbb1',downColor:'#ec8d8d',borderVisible:false,wickUpColor:'#71cbb1',wickDownColor:'#ec8d8d',priceFormat:{type:'price',precision:2,minMove:0.01}});
    ChartAppearance.register(chart,series);
    evidence=window.ChartEvidence?.mount({panel:document.querySelector('.chart-panel'),toolbar:document.querySelector('.chart-panel .toolbar'),read:()=>data,bars:()=>plotBars,viewport:()=>chart.timeScale().getVisibleRange()});
    window.addEventListener('chart-appearance-change',()=>{Object.assign(colors,ChartAppearance.palette());emaSignature='';render(data);});
    window.addEventListener('chart-overlay-change',()=>dirty?.());
    ema20=chart.addSeries(L.LineSeries,{color:colors.blue,lineWidth:1,lastValueVisible:false,priceLineVisible:false,crosshairMarkerVisible:false});ema50=chart.addSeries(L.LineSeries,{color:colors.gold,lineWidth:1,lastValueVisible:false,priceLineVisible:false,crosshairMarkerVisible:false});
    const prefs=preferences();byId('show-strong-body').checked=prefs.strongBody===true;byId('show-volume-bubbles').checked=prefs.bubbles===true;byId('candle-style').value=['volume','footprint'].includes(prefs.candleStyle)?prefs.candleStyle:'standard';
    for(const id of ['show-strong-body','show-volume-bubbles','candle-style'])byId(id).onchange=()=>{render(data);if(id==='candle-style'&&byId(id).value==='footprint'){byId('activity-select').value='flow';renderActivity();requestAnimationFrame(zoomFootprint);}storePreferences();};
    byId('magnet-mode').onclick=()=>{magnet=({off:'weak',weak:'strong',strong:'off'})[magnet];byId('magnet-mode').textContent=magnet==='off'?'⊂':magnet==='weak'?'⊂¹':'⊂²';byId('magnet-mode').title='Magnet '+magnet+' · snaps to candle OHLC';};
    byId('hide-all-drawings').onclick=()=>{hideAll=!hideAll;select(null);byId('hide-all-drawings').classList.toggle('active',hideAll);dirty?.();};
    byId('lock-all-drawings').onclick=()=>{lockAll=!lockAll;byId('lock-all-drawings').classList.toggle('active',lockAll);};
    byId('hide-drawing').onclick=()=>{const d=data?.drawings.find(x=>x.id===selected);if(d)saveDrawing({...clean(d),hidden:!d.hidden},d.id);};
    activityOn=prefs.activityOn!==false;byId('activity-select').value=['oi','oi-change','pressure','flow'].includes(prefs.activity)?prefs.activity:'pressure';byId('show-ema').checked=prefs.ema===true;byId('show-day-levels').checked=prefs.day===true;byId('show-origin').checked=prefs.origin===true;byId('show-origin').onchange=()=>{if(byId('show-origin').checked)byId('show-mtl').checked=true;mtlStatus();dirty?.();storePreferences();};byId('pip-size').value=Number.isFinite(prefs.pipSize)&&prefs.pipSize>0?prefs.pipSize:.1;byId('pip-size').onchange=()=>{const n=Number(byId('pip-size').value);if(!Number.isFinite(n)||n<=0){byId('pip-size').value=data?.metadata.ruler_size||.1;}if(data)rulerSizes[data.instrument]=Number(byId('pip-size').value);dirty?.();storePreferences();};
    for(const i of [1,2]){const n=prefs.periods?.[i-1];if(Number.isInteger(n)&&n>=1&&n<=500)byId('ema-period-'+i).value=n;const c=prefs.colors?.[i-1];if(colors[c])byId('ema-color-'+i).value=c;}
    ChartZones.init({coordinate,price:v=>series.priceToCoordinate(v),dirty:()=>dirty?.(),clearDrawing:()=>select(null)});
    structure=window.ChartStructure?.mount({container:byId('chart-display-menu').querySelector('.display-settings'),read:()=>data,bars:()=>plotBars,coordinate,price:v=>series.priceToCoordinate(v),dirty:()=>dirty?.(),key:'main',viewport:()=>chart.timeScale().getVisibleRange(),focus:t=>{const scale=chart.timeScale(),i=scale.coordinateToLogical(coordinate(t)),r=scale.getVisibleLogicalRange(),span=Math.max(20,(r?.to??90)-(r?.from??0));if(Number.isFinite(i))scale.setVisibleLogicalRange({from:i-span*.4,to:i+span*.6});dirty?.();},history:()=>{byId('chart-display-menu').open=false;const menu=document.querySelector('.chart-layout .chart-history-menu');if(menu)menu.open=true;}});
    const phoneScale=window.matchMedia('(max-width: 650px)');
    phoneScale.addEventListener('change',event=>{
      chart.priceScale('right').applyOptions({minimumWidth:event.matches?0:85});
      dirty?.();
    });
    window.QuantDesk?.init({coordinate,selectFrame:f=>callbacks.setFrame(f),value:y=>series.coordinateToPrice(y),price:v=>series.priceToCoordinate(v),logical:x=>chart.timeScale().coordinateToLogical(x),dirty:()=>dirty?.(),jump:t=>{const i=chart.timeScale().coordinateToLogical(coordinate(t));chart.timeScale().setVisibleLogicalRange({from:i-35,to:i+10});dirty?.();},focus:f=>{const i=chart.timeScale().coordinateToLogical(coordinate(f.origin_end_us));chart.timeScale().setVisibleLogicalRange({from:i-35,to:i+Math.max(10,(f.points?.at(-1)?.step||6)+4)});chart.priceScale('right').applyOptions({autoScale:true});dirty?.();}});
    toggleActivity();
    window.ChartLinks?.attach({panel:document.querySelector('.chart-panel'),element:byId('chart'),chart,bars:()=>plotBars});
    byId('toggle-activity').onclick=()=>{if(drag)return;activityOn=!activityOn;toggleActivity();storePreferences();};
    byId('activity-select').onchange=()=>{renderActivity();storePreferences();};
    byId('show-ema').onchange=()=>{render(data);storePreferences();};byId('show-day-levels').onchange=()=>{dirty?.();storePreferences();};
    for(const i of [1,2]){byId('ema-period-'+i).onchange=()=>{const n=Number(byId('ema-period-'+i).value);if(!Number.isInteger(n)||n<1||n>500){byId('ema-status').textContent='Use whole periods from 1 to 500';return;}render(data);storePreferences();};byId('ema-color-'+i).onchange=()=>{render(data);storePreferences();};}
    byId('mtl-frames').replaceChildren(...[...new Set([...mtlFrames,'2d','3d','6h','8h','12h'])].map(f=>{const label=document.createElement('label'),input=document.createElement('input');input.type='checkbox';input.dataset.mtlFrame=f;input.checked=mtlFrames.includes(f);label.append(input,document.createTextNode(f));return label;}));
    byId('drawing-properties').onclick=()=>{if(ChartZones.hasSelection()){const display=byId('chart-display-menu');if(display)display.open=true;byId('chart-zone-controls').open=true;return;}byId('drawing-controls').open=!byId('drawing-controls').open;};
    byId('mtl-start-leg').onclick=()=>{select(null);setTool('leg');};
    byId('mtl-edit-leg').onclick=()=>{const id=data?.methodology?.leg_id||data?.drawings.find(d=>d.kind==='leg')?.id;if(id){select(id);byId('drawing-controls').open=true;}};
    byId('fit-mtl-leg').onclick=()=>{const d=data?.drawings.find(d=>d.id===data.methodology?.leg_id)||data?.drawings.find(d=>d.kind==='leg');if(!d||!data.candles.length)return;const times=d.anchors.map(a=>a.time_us).sort((a,b)=>a-b),range=times.map(t=>chart.timeScale().coordinateToLogical(coordinate(t)));chart.timeScale().setVisibleLogicalRange({from:range[0]-8,to:Math.max(range[1]+8,range[0]+20)});chart.priceScale('right').applyOptions({autoScale:true});if(times[0]<data.candles[0].start_us)byId('drawing-hint').textContent='Earlier candles are outside the loaded chart; Older candles / Go loads them on demand. MTL uses the separate archive.';};
    byId('mtl-all-frames').onclick=()=>document.querySelectorAll('[data-mtl-frame]').forEach(x=>x.checked=true);
    byId('mtl-pine-defaults').onclick=()=>document.querySelectorAll('[data-mtl-frame]').forEach(x=>x.checked=['1d','4h','1h',data?.drawings.find(d=>d.id===selected)?.timeframe||data?.timeframe].includes(x.dataset.mtlFrame));
    byId('apply-plan-rr').onclick=()=>{const e=Number(byId('position-entry').value),stop=Number(byId('position-stop').value),r=Number(byId('reward-multiple').value);byId('position-target').value=fmt(e+(e-stop)*r);planPreview();};
    byId('position-side').onchange=()=>{const e=Number(byId('position-entry').value),sign=byId('position-side').value==='long'?1:-1;byId('position-stop').value=fmt(e-sign*Math.abs(e-Number(byId('position-stop').value)));byId('position-target').value=fmt(e+sign*Math.abs(e-Number(byId('position-target').value)));planPreview();};
    for(const k of ['position-entry','position-stop','position-target'])byId(k).oninput=()=>planPreview();
    byId('clear-ruler').onclick=()=>{ruler=null;setTool('select');};
    byId('toggle-inspector').onclick=()=>{const hidden=byId('workspace').classList.toggle('inspector-hidden');byId('toggle-inspector').setAttribute('aria-expanded',String(!hidden));};
    markers=L.createSeriesMarkers(series,[]);
    const axisView={coordinate:()=>axisCoordinate(),fixedCoordinate:()=>axisCoordinate()+20,text:()=>axisTimer,textColor:()=>ChartAppearance.contrast(plotBars.at(-1)?.close>=plotBars.at(-1)?.open?colors.green:colors.red),backColor:()=>plotBars.at(-1)?.close>=plotBars.at(-1)?.open?colors.green:colors.red,visible:()=>!data?.chart_pinned&&axisFresh&&axisCoordinate()>0&&axisCoordinate()<chart.panes()[0].getHeight()-25,tickVisible:()=>false};
    const view={zOrder:()=> 'top',renderer:()=>({draw:target=>target.useMediaCoordinateSpace(scope=>paint(scope.context,scope.mediaSize.width,scope.mediaSize.height))})};
    const depthView={zOrder:()=> 'bottom',renderer:()=>({draw:t=>t.useMediaCoordinateSpace(s=>{if(data&&!replayMode)ChartLiquidity.paint(s.context,s.mediaSize.width,s.mediaSize.height,chart,series,data,plotBars);})})};
    series.attachPrimitive({attached:p=>{dirty=p.requestUpdate;},paneViews:()=>[depthView,view],autoscaleInfo:()=>annotationScale(),priceAxisViews:()=>[axisView]});
    chart.timeScale().subscribeVisibleLogicalRangeChange(r=>{ChartFlow.candleStyle(series,byId('candle-style').value,chart.timeScale().options().barSpacing,plotBars.at(-1));if(!replayMode&&!replayPicker&&r?.from<15&&tool==='select')callbacks.older?.();});
    byId('chart').addEventListener('dblclick',()=>{if(tool==='path'){finishPath();return;}if(selected&&!zoneSelected)byId('drawing-properties').click();});
    chart.subscribeCrosshairMove(p=>{window.QuantDesk?.hover?.((p.paneIndex||0)===0?p.point:null,data);if(replayPicker){pickerTime=typeof p.time==='number'?Math.round(p.time*1e6):null;dirty?.();}const a=(p.paneIndex||0)===0?anchor(p.point):null;if(anchors.length){hover=a;dirty?.();}const c=plotBars.find(c=>c.start_us===Math.round(p.time*1e6));activityHover=c?.start_us;evidence?.inspect(c);activityLayer?.show(activityHover);byId('chart-legend').textContent=data?(replayMode?(c?'REPLAY · '+ChartLive.legend(c,data.metadata.symbol,data.timeframe):data.metadata.symbol+' · '+data.timeframe+' · REPLAY · revealed closed candles'):ChartLive.legend(c,data.metadata.symbol,data.timeframe)):'';const f=data?.features.find(f=>f?.bar_start_us===p.time*1e6),tip=byId('chart-event-tip');tip.hidden=!byId('show-patterns').checked||!f?.interpretation.patterns.length;if(!tip.hidden)tip.textContent='Yellow flag · '+f.interpretation.patterns.map(x=>x.replaceAll('_',' ')).join(' / ')+' · descriptive, not a trade signal';});
    const handleChartClick=p=>{if(window.ChartActions?.owns(actionSource))return;if(replayPicker&&typeof p.time==='number'){const fn=replayPicker;replayPicker=null;pickerTime=null;dirty?.();fn(Math.round(p.time*1e6));return;}if(replayMode&&(p.paneIndex||0)===0&&tool==='select'){if(typeof p.time==='number')replayMode.inspect?.(Math.round(p.time*1e6));}if(saving||!p.placement&&performance.now()<suppressClick||!p.point||!data?.candles.length)return;if((p.paneIndex||0)!==0){if(tool==='select'&&typeof p.time==='number')!replayMode&&callbacks.inspect(Math.round(p.time*1e6));return;}if(window.QuantDesk?.pick?.(p.point,data))return;if(tool==='select'){const d=hit(p.point),cz=hideAll?null:ChartZones.hit(p.point),z=zoneHit(p.point);if(d)select(d.id);else if(cz)ChartZones.select(cz);else if(z)selectZone(z);else select(legInside(p.point)?.id||null);if(typeof p.time==='number')!replayMode&&callbacks.inspect(Math.round(p.time*1e6));return;}const a=anchor(p.point);if(!a)return;if(tool==='position'&&!editing){const step=Math.max(data.latest?.observation?.prior_atr14||a.price*.002,(tickSize()||.01)*2,Math.abs(series.coordinateToPrice(p.point.y+35)-a.price)),stop=Math.max(.01,a.price+(positionSide==='long'?-step:step)),multiple=Number(byId('reward-multiple').value)||2,target=a.price+(a.price-stop)*multiple;saveDrawing({...clean({instrument:data.instrument,timeframe:data.timeframe,kind:'position',label:positionSide.toUpperCase()+' manual plan',anchors:[a,{time_us:advance(a.time_us,12),price:Number(stop.toFixed(2))}],color:positionSide==='long'?'green':'red',all_frames:true,extend_right:false}),position_side:positionSide,reward_multiple:multiple,target_price:Number(target.toFixed(2))});return;}anchors.push(a);if(anchors.length===ChartTools.count(tool)){if(tool==='measure'){ruler={kind:'measure',anchors:[...anchors],color:'blue',all_frames:true};setTool('select');const m=ChartMath.measurement(ruler.anchors[0],ruler.anchors[1],data.candles,pipSize(),tickSize());byId('drawing-hint').textContent=`Ruler: ${fmt(m.change)} USD · ${fmt(m.pips)} ${data?.metadata.ruler_unit||'pips'} (unit size = ${pipSize()} USD) · ${m.bars} bars · ${fmt(m.seconds/60)} min`;return;}const id=editing,old=data.drawings.find(x=>x.id===id);try{saveDrawing({...properties(old||{instrument:data.instrument,timeframe:data.timeframe,kind:tool,label:({horizontal:'Price level',trend:'Trend line',rectangle:'Context zone',leg:'Selected leg',position:'Manual trade plan',fib:'Fib retracement',text:'Text note',price_note:'Price note'}[tool]||tool.replaceAll('_',' ')),anchors:[...anchors],color:byId('drawing-color').value,all_frames:true,extend_right:true}),anchors:[...anchors]},id);}catch(e){byId('drawing-hint').textContent=e.message;anchors=[];}}else{byId('drawing-hint').textContent=tool==='path'?anchors.length+' points · Enter to finish':anchors.length+' points set · Click point '+(anchors.length+1)+'.';dirty?.();}};
    chart.subscribeClick(p=>{if(tool==='select')handleChartClick(p);});
    byId('chart').addEventListener('pointerup',e=>{if(e.button!==0||tool==='select'||saving)return;const p=pointerPoint(e);if(p){e.preventDefault();handleChartClick({point:p,paneIndex:0,placement:true});}},true);
    new ResizeObserver(positionActivityLegend).observe(byId('chart'));
    if(window.ChartActions){actionSource=ChartActions.source({chart,series,element:byId('chart'),read:()=>data,bars:()=>plotBars,refresh:()=>callbacks.refresh(),enabled:()=>!replayMode&&!replayPicker,activate:()=>setTool('select'),triggers:()=>[byId('use-drawing-thesis'),byId('drawing-alert'),byId('drawing-add-level'),byId('chart-pick-alert'),byId('chart-add-level')]});}
    document.querySelector('.chart-panel').addEventListener('pointerdown',()=>window.ChartFocus=byId('chart'),true);
    window.addEventListener('chart-records-change',e=>{if(!replayMode&&e.detail.source!==actionSource&&e.detail.instrument===data?.instrument)callbacks.refresh()?.catch?.(()=>{});});
    for(const [id,mode] of [['drawing-alert','alert'],['drawing-add-level','level']])if(byId(id))byId(id).onclick=()=>{const d=data?.drawings.find(d=>d.id===selected);if(d&&!replayMode)ChartActions.open(mode,actionSource,d);};
    if(byId('chart-add-level'))byId('chart-add-level').onclick=()=>ChartActions.open('level',actionSource);
    if(byId('chart-pick-alert'))byId('chart-pick-alert').onclick=()=>{byId('chart-alert-sheet').hidden=true;ChartActions.open('alert',actionSource);};
    installEditing();
    document.querySelectorAll('[data-tool]').forEach(b=>b.addEventListener('click',()=>{select(null);setTool(b.dataset.tool,b.dataset.side||positionSide);}));
    byId('fit-chart').onclick=()=>{chart.timeScale().fitContent();chart.priceScale('right').applyOptions({autoScale:true});};
    byId('fullscreen-chart').onclick=()=>{byId('workspace').classList.toggle('focused');byId('fullscreen-chart').textContent=byId('workspace').classList.contains('focused')?'Exit focus':'Focus';};
    byId('show-patterns').onchange=()=>render(data);byId('show-mtl').onchange=()=>{mtlStatus();dirty?.();};
    byId('save-drawing-label').onclick=()=>{const d=data.drawings.find(x=>x.id===selected);if(d)try{saveDrawing(properties(d),d.id);}catch(e){byId('drawing-hint').textContent=e.message;}};
    byId('lock-drawing').onclick=()=>{const d=data.drawings.find(x=>x.id===selected);if(d)saveDrawing({...clean(d),locked:!d.locked},d.id);};
    byId('hide-mtl-zone').onclick=()=>{if(ChartZones.hasSelection()){ChartZones.hide();return;}const d=data.drawings.find(x=>x.id===selected);if(d&&zoneSelected)saveDrawing({...clean(d),mtl_hidden:[...(d.mtl_hidden||[]),zoneSelected]},d.id);};
    byId('restore-mtl-zones').onclick=()=>{const d=data.drawings.find(x=>x.id===selected);if(d)saveDrawing({...clean(d),mtl_hidden:[]},d.id);};
    byId('redraw-drawing').onclick=()=>{const d=data.drawings.find(x=>x.id===selected);if(d){setTool(d.kind);editing=d.id;}};
    byId('delete-drawing').onclick=async()=>{if(ChartZones.hasSelection()){ChartZones.hide();return;}if(!selected||saving)return;if(zoneSelected){byId('hide-mtl-zone').click();return;}cancelDrag();const id=selected,instrument=data.instrument;if(replayMode){data.drawings=data.drawings.filter(d=>d.id!==id);objects(data);select(null);dirty?.();return;}saving=true;try{const r=await fetch(`/api/drawings/${id}/archive`,{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});if(!r.ok)throw Error('Remove failed');select(null);await callbacks.refresh();if(window.ChartActions)window.dispatchEvent(new CustomEvent('chart-records-change',{detail:{instrument,mode:'drawing',source:actionSource}}));byId('drawing-hint').textContent='Removed from chart · Audit history preserved';}catch(e){byId('drawing-hint').textContent=e.message;}finally{saving=false;}};
    document.addEventListener('keydown',e=>{if(e.key==='Escape'){setTool('select');select(null);byId('drawing-controls').open=false;if(byId('workspace').classList.contains('focused'))byId('fullscreen-chart').click();}if(window.ChartActions?.owns(actionSource)||window.ChartFocus&&window.ChartFocus!==byId('chart'))return;if(e.target.closest('input,select,textarea,[contenteditable=true]'))return;if((e.key==='Delete'||e.key==='Backspace')&&(selected||ChartZones.hasSelection())){e.preventDefault();byId('delete-drawing').click();}if(e.key==='Enter'&&tool==='path'){e.preventDefault();finishPath();}if(e.key==='End'){e.preventDefault();latest();}if(e.key==='Home'&&data?.candles.length){e.preventDefault();jump(data.candles[0].start_us);}if(e.key==='+'||e.key==='-'){e.preventDefault();const r=chart.timeScale().getVisibleLogicalRange();if(r){const mid=(r.from+r.to)/2,span=(r.to-r.from)*(e.key==='+'?.8:1.25);chart.timeScale().setVisibleLogicalRange({from:mid-span/2,to:mid+span/2});}}});
  }
  function render(s){
    Promise.resolve().then(()=>evidence?.changed());
    if(replayMode){if(s===data)replayUpdate(s);else if(s)replaySaved.latest=s;return;}
    const previous=data,oldBars=plotBars;if(s&&previous?.instrument===s.instrument&&previous?.timeframe===s.timeframe)s.flow=ChartMath.mergeFlow(previous.flow,s.flow);data=s;actionSource?.changed();plotBars=s?ChartLive.bars(s.candles,s.chart_pinned?null:s.live,previous?.instrument===s.instrument&&previous?.timeframe===s.timeframe&&!s.chart_pinned?oldBars:[]):[];structure?.changed();if(!chart)return;ChartZones.render(s);if(!s){series.setData([]);ema20.setData([]);ema50.setData([]);emaSignature='';activitySeries?.setData([]);markers.setMarkers([]);byId('chart-event-tip').hidden=true;dirty?.();return;}
    window.QuantDesk?.context(s);
    const nextKey=s.instrument+'/'+s.timeframe,change=key!==nextKey;
    if(previous?.instrument!==s.instrument)byId('activity-select').value=preferences().activityModes?.[s.instrument]||(s.instrument.startsWith('delta:')?'flow':'volume');
    // A manually stretched gold scale must not survive a BTC market switch.
    if(change)series.priceScale().applyOptions({autoScale:true});
    byId('activity-select').querySelector('[value="volume"]').textContent=s.metadata.volume_unit==='ticks'?'Broker tick activity':'Venue volume';
    byId('activity-select').title=s.metadata.volume_unit==='ticks'?'XM broker tick counts, not traded gold volume. Bar colour follows candle direction.':'Venue-reported traded contracts. Bar colour follows candle direction, not trade aggressor side.';
    for(const option of byId('activity-select').options)option.disabled=option.value==='flow'?!s.instrument.startsWith('delta:'):['volume','pressure'].includes(option.value)?!s.metadata.capabilities.volume:!s.metadata.capabilities.open_interest;
    byId('candle-style').querySelector('[value=footprint]').disabled=!s.instrument.startsWith('delta:');
    if(!s.instrument.startsWith('delta:')&&byId('candle-style').value==='footprint')byId('candle-style').value='standard';
    if(!s.instrument.startsWith('delta:')&&byId('activity-select').value==='flow')byId('activity-select').value='pressure';
    chart.applyOptions({timeScale:{secondsVisible:/[st]$/.test(s.timeframe)}});
    byId('candle-style').querySelector('[value=volume]').disabled=!s.metadata.capabilities.volume;
    byId('show-volume-bubbles').disabled=!s.metadata.capabilities.volume;
    if(!s.metadata.capabilities.volume){byId('candle-style').value='standard';byId('show-volume-bubbles').checked=false;}
    if(!s.metadata.capabilities.open_interest&&!['volume','pressure','flow'].includes(byId('activity-select').value))byId('activity-select').value='volume';
    if(rulerMarket!==s.instrument){rulerMarket=s.instrument;byId('pip-size').value=rulerSizes[s.instrument]||(s.metadata.asset_class!=='crypto'?preferences().pipSize:null)||s.metadata.ruler_size; }
    const tick=tickSize()||.01,formatKey=s.instrument+'/'+tick;
    if(priceFormatKey!==formatKey){priceFormatKey=formatKey;const precision=Math.max(0,(String(tick).split('.')[1]||'').length);series.applyOptions({priceFormat:{type:'price',precision,minMove:tick}});}
    const sig=JSON.stringify(plotBars.map(c=>[c.start_us,c.open,c.high,c.low,c.close]));
    if(sig!==signature||change){const range=!change&&oldBars[0]?.start_us!==plotBars[0]?.start_us?chart.timeScale().getVisibleLogicalRange():null;const shift=range?plotBars.findIndex(c=>c.start_us===oldBars[0]?.start_us):0;ChartLive.sync(series,oldBars,plotBars,change);signature=sig;if(range&&shift>=0)chart.timeScale().setVisibleLogicalRange({from:range.from+shift,to:range.to+shift});}
    const flags=byId('show-patterns').checked?s.features.filter(f=>f?.interpretation.patterns.length).map(f=>({time:seconds(f.bar_start_us),position:'aboveBar',color:colors.gold,shape:'circle',size:0.4})):[];
    const bodies=byId('show-strong-body').checked?s.candles.filter(ChartTools.strongBody).map(c=>({time:seconds(c.start_us),position:c.close>c.open?'belowBar':'aboveBar',color:c.close>c.open?colors.green:colors.red,shape:c.close>c.open?'arrowUp':'arrowDown',text:'90%',size:.5})):[];
    markers.setMarkers([...flags,...bodies].sort((a,b)=>a.time-b.time));
    const volumeStyle=byId('candle-style').value==='volume';footprintStatus();ChartFlow.candleStyle(series,byId('candle-style').value,chart.timeScale().options().barSpacing,plotBars.at(-1));objects(s);
    const periods=[1,2].map(i=>Number(byId('ema-period-'+i).value)),emaColors=[1,2].map(i=>byId('ema-color-'+i).value),emaSig=JSON.stringify(s.candles.map(c=>[c.start_us,c.close]))+JSON.stringify([periods,emaColors,byId('show-ema').checked]);
    if(emaSignature!==emaSig&&periods.every(n=>Number.isInteger(n)&&n>=1&&n<=500)){[ema20,ema50].forEach((e,i)=>{e.applyOptions({color:colors[emaColors[i]]});e.setData(byId('show-ema').checked?ChartMath.ema(s.candles,periods[i]):[]);});emaSignature=emaSig;byId('ema-status').textContent=`EMA ${periods.join(' / ')} · Close prices · Gaps reset warmup`;}
    renderActivity();mtlStatus();
    key=nextKey;if(change){byId('chart-legend').textContent=ChartLive.legend(plotBars.at(-1),s.metadata.symbol,s.timeframe);chart.timeScale().setVisibleLogicalRange({from:Math.max(0,plotBars.length-100),to:plotBars.length+8});select(null);if(byId('candle-style').value==='footprint')requestAnimationFrame(zoomFootprint);}else if(selected&&!s.drawings.some(d=>d.id===selected))select(null);if(s.chart_pinned||s.candles.some(c=>c.chart_only))byId('chart-legend').textContent=ChartLive.legend(plotBars.at(-1),s.metadata.symbol,s.timeframe);dirty?.();
  }
  function live(message){
    if(replayMode)return;
    if(!data||message.instrument!==data.instrument||message.timeframe!==data.timeframe)return;
    const oldBars=plotBars,previous=plotBars.at(-1);data.live=message;if(message.captured_bars)data.candles=message.captured_bars;if(message.flow)data.flow=ChartMath.mergeFlow(data.flow,message.flow);plotBars=ChartLive.bars(data.candles,data.chart_pinned?null:message,data.chart_pinned?[]:oldBars);const last=plotBars.at(-1);structure?.changed();
    if(!last)return;
    const update=ChartLive.canUpdate(previous,plotBars);
    ChartLive.sync(series,oldBars,plotBars);ChartFlow.candleStyle(series,byId('candle-style').value,chart.timeScale().options().barSpacing,plotBars.at(-1));
    signature=JSON.stringify(plotBars.map(c=>[c.start_us,c.open,c.high,c.low,c.close]));
    if(['pressure','flow'].includes(byId('activity-select').value))renderActivity();footprintStatus();
    dirty?.();
    if(activitySeries&&byId('activity-select').value==='volume'&&last.volume!=null){if(update)activitySeries.update({time:seconds(last.start_us),value:last.volume,color:last.close>=last.open?colors.green:colors.red});else renderActivity();}
  }
  function zoomFootprint(){const captured=new Set((data?.flow?.bars||[]).map(b=>b.start_us)),available=plotBars.filter(b=>captured.has(b.start_us)).length;const count=Math.max(3,Math.min(available||24,24,Math.floor(chart.timeScale().width()/110)-2));chart.timeScale().setVisibleLogicalRange({from:Math.max(0,plotBars.length-count),to:plotBars.length+1});}
  function positionActivityLegend(){const box=byId('activity-legend');box.hidden=!activitySeries||['oi','oi-change'].includes(byId('activity-select').value);box.style.top=(chart.panes()[0]?.getHeight()+5)+'px';}
  function footprintStatus(){
    const box=byId('footprint-note'),on=byId('candle-style').value==='footprint';
    const failure=flowReadError?.instrument===data?.instrument&&flowReadError?.timeframe===data?.timeframe?flowReadError.error:null;
    box.hidden=!on&&!failure;box.querySelector('summary').textContent=failure?'Trade capture · retrying':'Trade capture · details';
    if(failure){byId('footprint-detail').textContent=failure+' Previously received trades remain visible; missing buy/sell data is not zero.';box.title=failure;return;}
    const flow=data?.flow,age=flow?.last_receipt_us?(Date.now()*1000-flow.last_receipt_us)/1e6:null;
    byId('footprint-detail').textContent=!flow?.bars.length?'No captured trades in this period. Price candles are retained.':`Received trades · coverage unverified. Last receipt ${age==null?'unavailable':Math.max(0,age).toFixed(1)+'s ago'}.${age>15?' No recent trades received; check feed health.':''}${flow.gaps.length?' Collector gaps recorded.':''}${flow.bars.some(b=>b.clipped)?' Some intervals are partially captured.':''}${flow.truncated?' Receipt window is bounded.':''} Candles without saved trades use ordinary bodies; — means an unobserved price row, not zero trades. Sell left / buy right are aggressor contracts; Δ = buy − sell. These totals cannot prove complete exchange coverage.`;
    box.title=flow?.capture_start_us?'Trade capture starts '+new Date(flow.capture_start_us/1000).toISOString()+'. Rows combine price ticks for legibility. Delta = captured buy minus captured sell; unknown volume stays separate.':'Footprints require stored trade receipts; older OHLC does not contain price-level buy/sell executions.';
  }
  function toggleActivity(){
    if(activityOn&&!activitySeries){activitySeries=chart.addSeries(LightweightCharts.HistogramSeries,{priceFormat:{type:'volume'},lastValueVisible:false,priceLineVisible:false},1);activitySeries.priceScale().applyOptions({autoScale:true,scaleMargins:{top:.22,bottom:.03}});chart.panes()[1].setPreserveEmptyPane(false);chart.panes()[1].setHeight(130);activityLayer=ChartFlow.activity(chart,activitySeries,byId('activity-legend'));activityKey='';}
    else if(!activityOn&&activitySeries){activityLayer?.destroy();activityLayer=null;chart.removeSeries(activitySeries);activitySeries=null;activityKey='';}
    byId('toggle-activity').setAttribute('aria-pressed',String(activityOn));byId('activity-select').disabled=!activityOn;renderActivity();positionActivityLegend();
  }
  function renderActivity(){
    positionActivityLegend();if(!activitySeries){byId('activity-note').textContent='Activity hidden · Click Activity bars to restore';return;}if(!data)return;
    if(replayMode&&!['volume','pressure','flow'].includes(byId('activity-select').value))byId('activity-select').value='volume';
    const mode=byId('activity-select').value,nextKey=data.instrument+'/'+data.timeframe+'/'+mode;
    if(activityKey!==nextKey){activitySeries.priceScale().applyOptions({autoScale:true});activityKey=nextKey;}
    if(['pressure','flow'].includes(mode)){
      activityLayer.set(plotBars,data.flow,mode);activityLayer.show(activityHover);
      byId('activity-note').textContent=mode==='pressure'?'ESTIMATED buy / sell pressure · volume × close location · NOT actual buy/sell trades':'Background: candle total volume · Sell / buy: captured only · missing splits unavailable · coverage UNVERIFIED';return;
    }
    activityLayer.set(plotBars,null,mode);
    const oi=new Map((data.open_interest||[]).map(x=>[x.start_us,x]));
    const rows=plotBars.map(c=>{const x=oi.get(c.start_us),value=mode==='volume'?c.volume:mode==='oi'?x?.close:x?x.close-x.open:null;return value==null?{time:seconds(c.start_us)}:{time:seconds(c.start_us),value,color:mode==='volume'?(c.close>=c.open?colors.green:colors.red):mode==='oi'?colors.blue:value>=0?colors.green:colors.red};});activitySeries.setData(rows);
    byId('activity-note').textContent=mode==='volume'?data.metadata.volume_label+' · '+data.metadata.volume_unit:'Provider OI units · not buying / selling direction';
  }
  function flow(snapshot){if(replayMode)return;if(!data||snapshot.instrument!==data.instrument||snapshot.timeframe!==data.timeframe)return;if(snapshot.error){flowReadError=snapshot;footprintStatus();return;}flowReadError=null;const first=!data.flow?.bars.length&&snapshot.bars.length;data.flow=ChartMath.mergeFlow(data.flow,snapshot);renderActivity();footprintStatus();if(first&&byId('candle-style').value==='footprint')requestAnimationFrame(zoomFootprint);dirty?.();}
  function properties(d){
    const ratios=byId('fib-levels').value.split(',').map(x=>Number(x.trim()));if(d.kind==='fib'&&(ratios.length<2||ratios.length>16||ratios.some(x=>!Number.isFinite(x)||x<0||x>4)||new Set(ratios).size!==ratios.length))throw Error('Use 2–16 unique Fib ratios from 0 to 4');
    let result={...clean(d),text:byId('drawing-text').value,font_size:Number(byId('drawing-font-size').value)||12,line_width:Number(byId('drawing-line-width').value)||1,line_style:byId('drawing-line-style').value,profile_bins:Number(byId('profile-bins').value)||32,label:byId('drawing-label').value.trim()||d.label,color:byId('drawing-color').value,reward_multiple:Number(byId('reward-multiple').value)||2,all_frames:byId('drawing-all-frames').checked,extend_right:byId('drawing-extend').checked,fib_levels:d.kind==='fib'?ratios:d.fib_levels||fibDefault,mtl_frames:d.kind==='leg'?[...document.querySelectorAll('[data-mtl-frame]:checked')].map(x=>x.dataset.mtlFrame):d.mtl_frames??null,mtl_outside:byId('mtl-outside').checked,mtl_extend_boxes:byId('mtl-extend-boxes').checked};
    if(d.kind==='position'&&d.id&&!editing){result.anchors=d.anchors.map((a,i)=>({...a,price:Number(byId(i?'position-stop':'position-entry').value)}));result.target_price=Number(byId('position-target').value);result.position_side=byId('position-side').value;if(!planFor(result).valid)throw Error('Long: stop < entry < target. Short: target < entry < stop. Saved plan preserved.');}
    if(d.kind==='leg'&&d.id&&!editing){const times=['mtl-time-a','mtl-time-b'].map(k=>Date.parse(byId(k).value+'Z')*1000);if(times.some(t=>!Number.isFinite(t)||t<=0)||times[0]===times[1])throw Error('Choose two different A–B times in UTC.');result.anchors=d.anchors.map((a,i)=>({...a,time_us:times[i]}));}
    return result;
  }
  function mtlStatus(){
    if(!byId('mtl-chart-status'))return;const m=data?.methodology,enabled=byId('show-mtl').checked,legs=data?.drawings.filter(d=>d.kind==='leg')||[];
    byId('mtl-chart-status').textContent=!enabled?'MTL hidden · Turn MTL on to show leg FVGs':!legs.length?'A–B MTL: draw a leg for highest-frame FVG / C1 / C2. Current chart zones are separate.':!m?'Reading selected leg from the local archives…':!m.zones.length?`${m.leg_label||'Selected leg'} · 0 visible zones · ${m.message}${m.hidden_count?' · '+m.hidden_count+' hidden (restore in Settings)':''}`:`${m.leg_label||'Selected leg'} · ${m.zones.length} FVGs · winners ${[...new Set(m.zones.map(z=>z.timeframe+' '+z.direction))].join(' / ')}${m.provisional?' · B in future; C1 developing':''}${m.analysed_us?' · analysed '+new Date(m.analysed_us/1000).toISOString().slice(11,19)+' UTC':''}`;
    for(const input of document.querySelectorAll('[data-mtl-frame]')){const f=input.dataset.mtlFrame,n=m?.frame_coverage?.[f];input.parentElement.title=n==null?'Not included in this scan':`${n} complete closed bars · ${m.frame_gaps?.[f]||0} gaps reset state`;}
    byId('mtl-coverage').textContent=m?.frame_coverage?Object.entries(m.frame_coverage).map(([f,n])=>`${f}: ${n} bars${n<3?' (insufficient)':''}${m.frame_gaps?.[f]?' / '+m.frame_gaps[f]+' gaps':''}`).join(' · '):'Select a leg to inspect frame coverage.';
    if(m?.frame_coverage&&enabled){const insufficient=Object.entries(m.frame_coverage).filter(([f,n])=>n<3).map(([f])=>f);if(insufficient.length)byId('mtl-chart-status').textContent+=' · incomplete history: '+insufficient.join(', ');}
    byId('mtl-chart-status').title=(m?.message||'')+' '+(m?.history_basis||'');byId('mtl-start-leg').hidden=!enabled||!!legs.length;byId('mtl-edit-leg').hidden=!enabled||!legs.length;byId('fit-mtl-leg').hidden=!enabled||!legs.length;
  }
  function annotationScale(){
    if(replayMode){const p=replayMode.scale?.();return p?{priceRange:{minValue:p.min,maxValue:p.max}}:null;}
    if(!data||drag)return null;const range=chart.timeScale().getVisibleLogicalRange();if(!range)return null;const values=hideAll?[]:ChartZones.scale(range,x=>chart.timeScale().coordinateToLogical(x));
    if(!hideAll&&byId('show-mtl').checked)for(const z of data.methodology?.zones||[]){const x=chart.timeScale().coordinateToLogical(coordinate(z.start_us)),end=chart.timeScale().coordinateToLogical(coordinate(data.methodology.extend_boxes?advance(data.candles.at(-1).start_us,20):data.methodology.line_end_us||data.candles.at(-1).start_us));if(x<=range.to&&end>=range.from)values.push(z.lower,z.upper,z.c1,z.c2,...(byId('show-origin').checked?[z.origin_low,z.origin_high]:[]));}
    for(const d of data.drawings||[])if(!hideAll&&!d.hidden&&d.kind==='position'&&(d.all_frames||d.timeframe===data.timeframe)){const points=d.anchors.map(a=>chart.timeScale().coordinateToLogical(coordinate(a.time_us)));if(Math.min(...points)<=range.to&&Math.max(...points)>=range.from){const p=planFor(d);values.push(p.entry,p.stop,p.target);}}
    if(!replayMode)values.push(...(window.QuantDesk?.scale(data,range)||[]));
    return values.length?{priceRange:{minValue:Math.min(...values),maxValue:Math.max(...values)}}:null;
  }

  function latest(){if(data){chart.timeScale().setVisibleLogicalRange(plotBars.length<20?{from:-1,to:plotBars.length+1}:{from:Math.max(0,plotBars.length-100),to:plotBars.length+8});chart.priceScale('right').applyOptions({autoScale:true});}}
  function replayStart(s,hooks){if(window.ChartActions?.owns(actionSource))ChartActions.close();
    if(!chart)return false;if(!replayMode)replaySaved={latest:data,range:chart.timeScale().getVisibleRange(),logical:chart.timeScale().getVisibleLogicalRange(),style:byId('candle-style').value,activity:byId('activity-select').value,activityOn};
    replayPicker=null;pickerTime=null;replayMode=hooks;setTool('select');select(null);shownPlan=null;ruler=null;axisFresh=false;
    byId('chart-alert-sheet').hidden=true;byId('chart-object-list').hidden=true;byId('chart-event-tip').hidden=true;
    byId('chart-object-list').querySelector('small').textContent='Current chart annotations copied as manual references, not historical records. Replay edits remain in this session only.';
    if(!['volume','pressure','flow'].includes(byId('activity-select').value))byId('activity-select').value='volume';
    for(const option of byId('activity-select').options)if(!['volume','pressure','flow'].includes(option.value))option.disabled=true;
    toggleActivity();replayUpdate(s,true);return true;
  }
  function replayUpdate(s,reset=false){
    if(!replayMode)return;const old=plotBars,cutoff=s.candles.at(-1)?.end_us||0;
    const drawings=reset?structuredClone((replaySaved.latest?.drawings||[]).filter(d=>d.instrument==null||d.instrument===s.instrument)).map(d=>({...d,id:'replay-copy-'+d.id})):data?.drawings||[];
    const levels=reset?structuredClone(replaySaved.latest?.levels||[]):data?.levels||[];
    data={...s,latest:null,entry_assistant:null,drawings,levels,features:s.replay_context?(s.features||[]).filter(f=>f.event_us<=cutoff):[],chart_patterns:s.replay_context?s.chart_patterns:{zones:[]},methodology:null,daily_reference:null,flow:s.replay_context?s.flow:null,live:null,chart_pinned:true,open_interest:[],paper:{items:[]}};plotBars=data.candles;structure?.changed();
    window.QuantDesk?.context(data,true);
    ChartZones.render(data);ChartLive.sync(series,old,plotBars,reset);ChartFlow.candleStyle(series,byId('candle-style').value,chart.timeScale().options().barSpacing,plotBars.at(-1));
    markers.setMarkers(byId('show-patterns').checked?data.features.filter(f=>f.interpretation.patterns.length).map(f=>({time:seconds(f.bar_start_us),position:'aboveBar',color:colors.gold,shape:'circle',size:.4})):[]);
    const tick=Number(s.product?.tick_size)||.01;series.applyOptions({priceFormat:{type:'price',minMove:tick,precision:(String(tick).split('.')[1]||'').length}});
    [ema20,ema50].forEach((e,i)=>e.setData(byId('show-ema').checked?ChartMath.ema(plotBars,Number(byId('ema-period-'+(i+1)).value)):[]));
    renderActivity();objects(data);byId('chart-legend').textContent='REPLAY · '+ChartLive.legend(plotBars.at(-1),data.metadata.symbol,data.timeframe);byId('chart-empty').classList.add('hidden');byId('footprint-note').hidden=true;
    if(reset){const span=replaySaved.logical?replaySaved.logical.to-replaySaved.logical.from:100;chart.timeScale().setVisibleLogicalRange({from:plotBars.length-span,to:plotBars.length+8});chart.priceScale('right').applyOptions({autoScale:true});}dirty?.();
  }
  function replayExit(){
    if(!replayMode)return;const saved=replaySaved;replayMode=null;replaySaved=null;cancelDrag();setTool('select');select(null);ruler=null;
    byId('chart-object-list').querySelector('small').textContent='Hidden drawings remain saved. Delete archives one drawing and preserves its audit trail.';
    byId('chart-object-list').hidden=true;byId('candle-style').value=saved.style;byId('activity-select').value=saved.activity;activityOn=saved.activityOn;toggleActivity();key='';signature='';data=null;plotBars=[];render(saved.latest);
    if(saved.latest&&saved.range)try{chart.timeScale().setVisibleRange(saved.range);}catch{}byId('chart-empty').classList.toggle('hidden',!!saved.latest?.candles?.length);
  }
  const replay={restoreAnnotations:value=>{if(!replayMode||!value)return;data.drawings=structuredClone(value.drawings||[]);data.levels=structuredClone(value.levels||[]);objects(data);dirty?.();},annotations:()=>structuredClone({drawings:data?.drawings||[],levels:data?.levels||[]}),start:replayStart,update:replayUpdate,exit:replayExit,active:()=>!!replayMode,pick:fn=>{replayPicker=fn;pickerTime=null;setTool('select');select(null);dirty?.();},cancelPick:()=>{replayPicker=null;pickerTime=null;dirty?.();},surface:()=>({chart,series,point:pointerPoint,price:y=>series.coordinateToPrice(y),y:p=>series.priceToCoordinate(p),x:t=>coordinate(t),dirty:()=>dirty?.(),pane:()=>chart.panes()[0].getHTMLElement()})};
  function jump(t){if(!data?.candles.length)return;let i=data.candles.findIndex(c=>c.start_us>=t);if(i<0)i=data.candles.length-1;chart.timeScale().setVisibleLogicalRange({from:i-45,to:i+45});chart.priceScale('right').applyOptions({autoScale:true});if(!replayMode)callbacks.inspect(data.candles[i].start_us);}
  function settings(){return {structure:{...structure?.settings},activityOn,magnet,hideAll,lockAll,drawings:!hideAll};}
  function restoreSettings(value){
    structure?.configure(value.structure);
    if(typeof value.activityOn==='boolean'&&activityOn!==value.activityOn){activityOn=value.activityOn;toggleActivity();}
    if(['off','weak','strong'].includes(value.magnet)){
      magnet=value.magnet;byId('magnet-mode').textContent=magnet==='off'?'⊂':magnet==='weak'?'⊂¹':'⊂²';
      byId('magnet-mode').title='Magnet '+magnet+' · snaps to candle OHLC';
    }
    if(typeof value.hideAll==='boolean'){hideAll=value.hideAll;byId('hide-all-drawings').classList.toggle('active',hideAll);}
    if(typeof value.lockAll==='boolean'){lockAll=value.lockAll;byId('lock-all-drawings').classList.toggle('active',lockAll);}
    dirty?.();
  }
  return {init,settings,restoreSettings,render,live,flow,select,jump,replay,actions:()=>actionSource,needsHistory:()=>{if(replayMode)return false;const r=chart?.timeScale().getVisibleLogicalRange();return !!r&&r.from<15;},countdown:(m,now)=>{if(replayMode){axisFresh=false;return;}axisTimer=m?.timeframe?.endsWith('t')?(m.forming?.prints_remaining??0)+' trades left':ChartLive.countdown(m,now).replace('Closes in ','').replace(' · awaiting bar','');axisFresh=ChartLive.priceFresh(m,now);dirty?.();},viewport:value=>{if(value){try{chart.timeScale().setVisibleRange(value);}catch{}return;}return chart?.timeScale().getVisibleRange();},reset:()=>{key='';signature='';shownPlan=null;ruler=null;setTool('select');select(null);render(null);},latest,plan:async(id,record)=>{if(replayMode)return;const p=record||data.paper.items.find(x=>x.id===id);if(!p)return;if(p.timeframe!==data.timeframe)await callbacks.setFrame(p.timeframe);shownPlan=p;dirty?.();document.getElementById('workspace').scrollIntoView({behavior:'smooth'});}};
})();
