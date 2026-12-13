"use strict";
// Pane-owned view controls and forecast requests; never changes the main market.
window.PaneWorkspace=(()=>{
 function mount({panel,chart,series,read,bars,actions,config,store,update,jump,pinned,promote}){
  const q=s=>panel.querySelector(s),toolbar=q('.companion-toolbar'),footer=q('.pane-footer'),before=q('.pane-main');
  const add=(text,title,fn)=>{const b=document.createElement('button');b.type='button';b.textContent=text;b.title=title;b.onclick=fn;before.before(b);return b;};
  // The history drawer owns the original controls; paging-on-scroll stays active.
  const history=document.createElement('details');history.className='workbench-menu chart-history-menu';history.innerHTML='<summary>History</summary>';history.append(footer);before.before(history);
  const date=document.createElement('input');date.type='datetime-local';date.className='pane-jump-date';date.setAttribute('aria-label','Go to UTC date and time on this chart');
  const go=document.createElement('button');go.textContent='Go to UTC';go.type='button';footer.prepend(date,go);go.onclick=async()=>{if(!date.value)return;const time=Date.parse(date.value+'Z');if(!Number.isFinite(time))return;go.disabled=true;try{await jump(time*1000);}finally{go.disabled=false;}};
  for(const selector of ['.pane-fit','.pane-latest']){const b=q(selector);if(b)before.before(b);}
  const focus=add('Focus','Focus the latest 60 candles on this chart',()=>{const n=bars().length;chart.timeScale().setVisibleLogicalRange({from:Math.max(0,n-60),to:n+8});chart.priceScale('right').applyOptions({autoScale:true});});
  focus.className='pane-focus';
  add('Alerts','Choose an alert price directly on this chart',()=>ChartActions.open('alert',actions)).className='pane-alerts';
  add('Entry','Plan an entry on this chart',()=>ChartActions.open('entry',actions)).className='pane-entry';
  if(promote&&!window.PaneReplay){const advanced=document.createElement('details');advanced.className='workbench-menu pane-advanced';advanced.innerHTML='<summary>Workbench</summary><div class="pane-inspector"><p>Open this market and interval in the main workbench. The previous main chart moves into this pane.</p></div>';before.before(advanced);for(const [label,action] of [['Replay this chart','replay'],['A–B MTL analyser','mtl'],['Liquidity & workspace appearance','display']]){const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=async()=>{advanced.open=false;await promote();if(action==='replay')window.ReplayWorkbench?.open();else if(action==='mtl')document.getElementById('mtl-start-leg')?.click();else{document.getElementById('chart-display-menu').open=true;document.getElementById('workspace').scrollIntoView({behavior:'smooth'});}};advanced.querySelector('div').append(b);}}
  const inspector=document.createElement('details');inspector.className='workbench-menu pane-inspect-menu';inspector.innerHTML='<summary>Inspector</summary><div class="pane-inspector"></div>';before.before(inspector);
  const detail=inspector.querySelector('div');let inspected=null;
  const evidence=window.ChartEvidence?.mount({panel,toolbar,read,bars,viewport:()=>chart.timeScale().getVisibleRange()});
  let analysis=null,analysisSource=null,releaseAnalysis=null,analysisKey='';
  const analysisButton=add('Analysis','Read setups and evidence for this chart',()=>openAnalysis(analysisButton));
  analysisButton.className='pane-analysis-button';
  function closeAnalysis(){if(analysis?.open){analysis.close();analysisSource?.focus?.();}}
  function openAnalysis(source){
   if(!analysis){
    analysis=document.createElement('dialog');analysis.className='desk-dialog pane-analysis-dialog';
    analysis.setAttribute('aria-label','Selected chart analysis');
    analysis.innerHTML='<div class="desk-panel-heading"><div><small class="pane-analysis-scope"></small><h2>Chart setups &amp; entry checks</h2></div><button type="button" aria-label="Close analysis">×</button></div><div class="pane-analysis-body"></div>';
    analysis.querySelector('button').onclick=closeAnalysis;document.body.append(analysis);
    releaseAnalysis=window.ChartPopovers?.register({element:analysis,visible:()=>analysis.open,triggers:()=>[analysisButton],close:closeAnalysis});
   }
   analysisSource=source||analysisButton;
   if(!analysis.open){analysisKey='';analysis.show();}
   renderAnalysis();analysis.querySelector('button').focus();
  }
  function renderAnalysis(){
   if(!analysis?.open)return;
   const s=read(),body=analysis.querySelector('.pane-analysis-body'),nodes=[];
   analysis.querySelector('.pane-analysis-scope').textContent=(s?.instrument?.split(':').at(-1)||'Chart')+' · '+(s?.timeframe||'');
   const addText=(parent,tag,value)=>{const node=document.createElement(tag);node.textContent=value;parent.append(node);return node;};
   const data=s?.live?.analysis||s?.analysis;
   const items=(s?.live?.autonomous?.items||s?.autonomous?.items||[])
     .filter(item=>item.instrument===s?.instrument&&item.timeframe===s?.timeframe);
   const headline=data?.headline||data?.reason||(pinned()?'Historical chart window':'Waiting for this chart’s observations.');
   const key=JSON.stringify([s?.instrument,s?.timeframe,headline,items.map(x=>[x.id,x.stage,x.reason,x.last_evidence_id])]);
   if(key===analysisKey)return;
   analysisKey=key;
   const context=document.createElement('section');
   addText(context,'h3','Market context');
   addText(context,'p',headline);nodes.push(context);
   const setups=document.createElement('section');
   addText(setups,'h3','Setups on this timeframe');
   if(!items.length)addText(setups,'p','No active setup on this chart and timeframe.');
   for(const item of items){
    const card=addText(setups,'article','');card.className='signal-center-row';
    addText(card,'strong',String(item.side||'').toUpperCase()+' · '+String(item.stage||'watch').replaceAll('_',' '));
    addText(card,'p',item.reason||'Waiting for entry checks.');
    if(item.plan){
     if(Number.isFinite(item.plan.entry_low)&&Number.isFinite(item.plan.entry_high))
      addText(card,'p','Entry band '+format(item.plan.entry_low)+'–'+format(item.plan.entry_high));
     addText(card,'p','Stop '+format(item.plan.stop)+' · Target '+format(item.plan.target));
    }
    const id=item.last_evidence_id||item.evidence_id;
    if(id){
     const details=addText(card,'details','');
     addText(details,'summary','Decision evidence');
     details.addEventListener('toggle',async()=>{
      if(!details.open||details.querySelector('pre'))return;
      const output=addText(details,'pre','Loading recorded evidence…');
      try{
       const response=await fetch('/api/autonomous/evidence/'+encodeURIComponent(id));
       if(!response.ok)throw Error();
       output.textContent=JSON.stringify(await response.json(),null,2);
      }catch{output.textContent='Recorded evidence is unavailable.';}
     });
    }
   }
   nodes.push(setups);body.replaceChildren(...nodes);
  }
  const format=v=>Number.isFinite(v)?v.toLocaleString('en-US',{maximumFractionDigits:8}):'Unavailable';
  function inspect(c){inspected=c||inspected||bars().at(-1);evidence?.inspect(inspected);if(!inspector.open)return;const s=read();detail.replaceChildren();const title=document.createElement('strong');title.textContent=(s?.metadata?.symbol||s?.instrument||'Chart')+' · '+(s?.timeframe||'');detail.append(title);if(!inspected)return;
   const stamp=document.createElement('p');stamp.textContent=(window.ChartClock?.format?.(inspected.start_us)||new Date(inspected.start_us/1000).toISOString())+' · '+(inspected.complete===false?'Forming':'Closed');detail.append(stamp);
   for(const [name,value] of [['Open',inspected.open],['High',inspected.high],['Low',inspected.low],['Close',inspected.close],['Venue activity',inspected.volume]]){const p=document.createElement('p');p.textContent=name+' · '+format(value);detail.append(p);}
   const flow=s?.flow?.bars?.find(b=>b.start_us===inspected.start_us),p=document.createElement('p');p.textContent=flow?'Captured buy '+format(flow.buy)+' · sell '+format(flow.sell)+' · unknown side '+format(flow.unknown):'Captured buy/sell is available only where trades were recorded.';detail.append(p);
   const audit=document.createElement('button');audit.textContent='Audit saved candle revisions';audit.onclick=()=>evidence?.audit(inspected);detail.append(audit);
  }
  inspector.addEventListener('toggle',()=>{if(inspector.open)inspect(inspected);});
  const quant=document.createElement('details');quant.className='workbench-menu pane-quant-menu';quant.innerHTML='<summary>Quant</summary><div class="pane-inspector"><strong>Market outlook</strong><p class="pane-outlook-status">Open to load this chart’s outlook.</p><label><input class="pane-projection" type="checkbox"> Chart projection</label><label>Chart view<select class="pane-projection-mode"><option value="path">Held window</option><option value="range">Next close range</option><option value="scenarios">Latest scenarios</option></select></label><button class="pane-focus-forecast">Focus outlook</button><div class="pane-outlook-body"></div></div>';before.before(quant);
  const projection=q('.pane-projection'),mode=q('.pane-projection-mode');
  function configure(){projection.checked=config().projection===true;mode.value=['range','scenarios'].includes(config().projectionMode)?config().projectionMode:'path';}
  configure();
  let payload=null,received=0,error='',timer=null,request=null,market='',generation=0,closed=false,busy=false,offset=0,held=null,visible=true;
  const fixed=window.ForecastPlan?.create({getItem:()=>{try{return localStorage.getItem('candlex-pane-path-'+panel.dataset.pane);}catch{return null;}},setItem:(k,v)=>{try{localStorage.setItem('candlex-pane-path-'+panel.dataset.pane,v);}catch{}}});
  const now=()=>Date.now()*1000+offset;
  function outlook(){const s=read();return window.ForecastOutlook?.build(payload,{instrument:s?.instrument,timeframe:s?.timeframe,now:now(),stale:!!error||!received||Date.now()-received>12000,pinned:pinned()});}
  function run(){const o=outlook();if(o?.status!=='ready')return null;return mode.value==='path'?held?.run:mode.value==='range'?o.projection:o.scenario_projection;}
  function render(){const o=outlook(),s=read(),body=q('.pane-outlook-body');
   const lean=o?.next&&window.ForecastOutlook?.modelLean(o.next.probabilities);
   quant.querySelector('summary').textContent=lean?'Quant · Next '+lean.arrow+' '+(lean.probability*100).toFixed(1)+'%':'Quant';q('.pane-outlook-status').textContent=error||o?.message||'Waiting for inputs';body.replaceChildren();
   if(o?.status==='ready')held=fixed?.update({run:payload?.forecast,chart:{...s,candles:bars()},now:now(),paused:pinned()});else held=null;
   for(const [label,t] of [['Next candle',o?.next],['Forming candle',o?.forming]])if(t){const lean=ForecastOutlook.modelLean(t.probabilities),p=document.createElement('p');p.textContent=label+' · '+lean.arrow+' '+lean.label+' · '+(lean.probability*100).toFixed(1)+'% · closes '+(window.ChartClock?.format?.(t.end_us)||new Date(t.end_us/1000).toISOString());body.append(p);const note=document.createElement('p');note.textContent=t.reliability+' · '+t.reason;body.append(note);}
   if(held?.run){const p=document.createElement('p');p.textContent='Held window · issued '+(window.ChartClock?.format?.(held.run.issued_us)||new Date(held.run.issued_us/1000).toISOString());body.append(p);}
  }
  function cancel(){generation++;request?.abort();clearTimeout(timer);busy=false;}
  async function refresh(){clearTimeout(timer);const s=read();if(closed||!visible||!s||busy||!quant.open&&!projection.checked)return;const token=generation;busy=true;request=new AbortController();const timeout=setTimeout(()=>request.abort(),8000);
   try{const r=await fetch('/api/quant?instrument='+encodeURIComponent(s.instrument)+'&timeframe='+encodeURIComponent(s.timeframe)+'&compare='+encodeURIComponent(s.timeframe),{signal:request.signal});if(!r.ok)throw Error('Forecast update unavailable');const value=await r.json();if(closed||token!==generation)return;payload=value;received=Date.now();error='';offset=(value.forecast?.server_us||Date.now()*1000)-Date.now()*1000;render();update();}catch(e){if(token===generation&&!closed){error='Outlook updates paused · retrying';render();update();}}finally{clearTimeout(timeout);if(token===generation&&!closed){busy=false;if(quant.open||projection.checked)timer=setTimeout(refresh,3000);}}
  }
  quant.addEventListener('toggle',()=>{if(quant.open)refresh();else if(!projection.checked)cancel();});projection.onchange=()=>{config().projection=projection.checked;store();update();if(projection.checked)refresh();else if(!quant.open)cancel();};mode.onchange=()=>{config().projectionMode=mode.value;store();render();update();};
  q('.pane-focus-forecast').onclick=()=>{const f=run();if(!f)return;const x=coordinate(f.origin_end_us),index=chart.timeScale().coordinateToLogical(x);if(!Number.isFinite(index))return;chart.timeScale().setVisibleLogicalRange({from:index-40,to:index+(f.points?.length||6)+8});chart.priceScale('right').applyOptions({autoScale:true});};
  // A bottom-row pane must open its popup within the viewport, above the
  // trigger when necessary. Do not make the document wider/taller to fit it.
  const popupMenus='.pane-display,.pane-properties,.pane-inspect-menu,.pane-quant-menu,.pane-advanced,.chart-history-menu';
  function positionOpen(){if(panel.closest('.workspace-multiple'))return;for(const menu of panel.querySelectorAll(popupMenus)){if(!menu.open)continue;const box=menu.querySelector('.pane-settings,.pane-inspector,.pane-footer');if(!box)continue;const r=menu.querySelector('summary').getBoundingClientRect();box.style.position='fixed';box.style.maxHeight=Math.max(130,Math.min(550,innerHeight-30))+'px';box.style.overflowY='auto';box.style.left=Math.max(8,Math.min(r.left,innerWidth-box.offsetWidth-8))+'px';box.style.right='auto';const height=box.offsetHeight;box.style.top=(r.bottom+height+8<innerHeight?r.bottom+5:Math.max(8,r.top-height-5))+'px';}}
  const positionToggle=e=>{if(e.target.matches?.(popupMenus)&&e.target.open)requestAnimationFrame(positionOpen);};panel.addEventListener('toggle',positionToggle,true);window.addEventListener('resize',positionOpen);document.addEventListener('scroll',positionOpen,true);
  function coordinate(t){const direct=chart.timeScale().timeToCoordinate(t/1e6),rows=bars();if(direct!=null)return direct;if(!rows.length)return null;const frame=read()?.timeframe,edge=rows.at(-1),period=window.ForecastOutlook?.period(frame,edge.start_us),delta=frame?.endsWith('M')?(()=>{const a=new Date(t/1000),b=new Date(edge.start_us/1000);return ((a.getUTCFullYear()-b.getUTCFullYear())*12+a.getUTCMonth()-b.getUTCMonth())/parseInt(frame);})():(t-edge.start_us)/Math.max(1,period?period.end_us-period.start_us:edge.end_us-edge.start_us);return chart.timeScale().logicalToCoordinate(rows.length-1+delta);}
  function setQuant(value){
   quant.open=value;
   if(value){render();refresh();}
   else if(!projection.checked)cancel();
  }
  return {inspect,openAnalysis,closeAnalysis,quantOpen:()=>quant.open,setQuant,configure,visibility(value){if(visible===value)return;visible=value;if(!visible)cancel();else if(quant.open||projection.checked)refresh();},changed(){evidence?.changed();renderAnalysis();const s=read(),key=s?.instrument+'/'+s?.timeframe;if(key!==market){cancel();market=key;payload=null;held=null;received=0;error='';inspected=null;render();if(quant.open||projection.checked)refresh();}if(inspector.open)inspect(inspected&&bars().find(c=>c.start_us===inspected.start_us));},paint(ctx,w,h){if(!visible||!projection.checked)return;const f=run();if(f)window.ForecastLens?.paint(ctx,w,h,f,{coordinate,price:v=>series.priceToCoordinate(v)},{palette:ChartAppearance.palette(),now:now(),nextOnly:mode.value==='range',fixed:mode.value==='path',observations:held?.observations||[]});},destroy(){closed=true;releaseAnalysis?.();analysis?.remove();evidence?.destroy();cancel();panel.removeEventListener('toggle',positionToggle,true);window.removeEventListener('resize',positionOpen);document.removeEventListener('scroll',positionOpen,true);}};
 }
 return {mount};
})();
