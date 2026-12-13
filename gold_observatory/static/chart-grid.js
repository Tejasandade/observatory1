"use strict";
// Companion charts have independent subscriptions, scales and market selections.
window.ChartGrid=(()=>{
  const $=id=>document.getElementById(id),panes=[];
  let main=null,layout=1,maximized=null,splitX=.5,splitY=.5,paneIdentity=0,switching=false,stored='';
  const workspace=$('workspace'),primary=document.querySelector('.chart-panel');
  const host=document.createElement('div');host.id='chart-grid';primary.before(host);host.append(primary);
  const controls=document.createElement('div');controls.id='chart-layout';controls.className='chart-layout';
  controls.innerHTML='<span class="main-chart-label">Main chart</span><details id="layout-menu"><summary title="Add charts to the workspace" aria-label="Choose simultaneous chart layout">＋ <span>Charts</span></summary><div class="layout-choices"><strong>Watch charts together</strong><button data-layout="1">▣ Single chart</button><button data-layout="2">▥ Two side by side</button><button data-layout="3">▥ Three charts</button><button data-layout="4">▦ Four charts</button><small>Each pane has its own symbol and interval. Draw on every chart. Display settings and analysis belong to each chart.</small></div></details><span id="grid-analysis-note"></span>';
  primary.prepend(controls);
  const mobileTools=document.createElement('button');
  mobileTools.type='button';
  mobileTools.className='mobile-tools-toggle';
  mobileTools.textContent='Draw';
  mobileTools.setAttribute('aria-expanded','false');
  mobileTools.onclick=()=>{
    const open=workspace.classList.toggle('mobile-draw-open');
    mobileTools.textContent=open?'Close draw':'Draw';
    mobileTools.setAttribute('aria-expanded',String(open));
  };
  controls.querySelector('#layout-menu').after(mobileTools);
  function saved(){try{return JSON.parse(localStorage.getItem('observatory-chart-grid-v1'))||{};}catch{return {};}}
  const preferences=saved();
  const slot=panel=>Number(panel.dataset.chartSlot);
  const place=(panel,index)=>{panel.dataset.chartSlot=String(index);panel.style.order=String(index);};
  const ordered=()=>[primary,...panes.map(p=>p.panel)].sort((a,b)=>slot(a)-slot(b));
  place(primary,0);
  splitX=Math.max(.25,Math.min(.75,Number(preferences.splitX)||.5));splitY=Math.max(.3,Math.min(.7,Number(preferences.splitY)||.5));
  const expand=document.createElement('button');expand.id='maximize-main';expand.textContent='⛶ Maximize chart';expand.hidden=true;expand.title='Maximize main chart / restore layout';controls.append(expand);expand.onclick=()=>maximize(primary);
  const separators=['x','y'].map(axis=>{const el=document.createElement('div');el.className='chart-divider divider-'+axis;el.setAttribute('role','separator');el.tabIndex=0;el.setAttribute('aria-label',axis==='x'?'Resize chart columns':'Resize chart rows');el.setAttribute('aria-orientation',axis==='x'?'vertical':'horizontal');host.append(el);
    const set=(value)=>{if(axis==='x')splitX=Math.max(.25,Math.min(.75,value));else splitY=Math.max(.3,Math.min(.7,value));applyLayout();};
    el.onpointerdown=e=>{if(maximized||innerWidth<=800)return;e.preventDefault();el.setPointerCapture(e.pointerId);el.classList.add('dragging');};
    el.onpointermove=e=>{if(!el.hasPointerCapture(e.pointerId))return;const r=host.getBoundingClientRect();set(axis==='x'?(e.clientX-r.left)/r.width:(e.clientY-r.top)/r.height);};
    el.onpointerup=e=>{el.releasePointerCapture(e.pointerId);el.classList.remove('dragging');store();};el.onlostpointercapture=()=>el.classList.remove('dragging');
    el.onkeydown=e=>{const delta=['ArrowRight','ArrowDown'].includes(e.key)?.03:['ArrowLeft','ArrowUp'].includes(e.key)?-.03:0;if(delta){e.preventDefault();set((axis==='x'?splitX:splitY)+delta);store();}};el.ondblclick=()=>{set(.5);store();};return el;});
  function applyLayout(){host.style.setProperty('--chart-left',splitX+'fr');host.style.setProperty('--chart-right',(1-splitX)+'fr');host.style.setProperty('--chart-top',splitY+'fr');host.style.setProperty('--chart-bottom',(1-splitY)+'fr');host.style.setProperty('--split-x',(splitX*100)+'%');host.style.setProperty('--split-y',(splitY*100)+'%');}
  function maximize(panel){maximized=maximized===panel?null:panel;host.classList.toggle('chart-maximized',!!maximized);[primary,...panes.map(p=>p.panel)].forEach(p=>{p.classList.toggle('pane-maximized',p===maximized);const b=p===primary?expand:p.querySelector('.pane-expand');if(b){b.textContent=p===maximized?'↙ Restore layout':'⛶ Maximize chart';b.setAttribute('aria-pressed',String(p===maximized));}});window.ChartWorkspaceLayout?.changed();}
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&maximized)maximize(maximized);});
  const legacyDisplay={ema:'show-ema',day:'show-day-levels',strong:'show-strong-body',bubbles:'show-volume-bubbles',emaFirst:'ema-period-1',emaSecond:'ema-period-2'};
  const displayInputs=()=>[...($('chart-display-menu')?.querySelectorAll('input[id],select[id]')||[])].filter(el=>!el.closest('.appearance-settings'));
  function workbenchConfig(){
    const display=Object.fromEntries(displayInputs().map(el=>[el.id,el.type==='checkbox'?el.checked:el.value]));
    return {...Object.fromEntries(Object.entries(legacyDisplay).map(([key,id])=>[key,display[id]])),
      ...window.ChartDesk?.settings?.(),market:$('instrument').value,frame:$('timeframe-select').value,
      style:$('candle-style')?.value,activity:$('activity-select')?.value,display,quant:window.QuantDesk?.settings?.()};
  }
  function restoreWorkbench(value){
    const display={...defaultWorkbench.display};
    for(const [key,id] of Object.entries(legacyDisplay))if(value[key]!=null)display[id]=value[key];
    Object.assign(display,value.display);
    if(value.style)display['candle-style']=value.style;
    if(value.activity&&value.activity!=='off')display['activity-select']=value.activity;
    const inputs=displayInputs(),activity=inputs.find(el=>el.id==='activity-select');
    for(const el of [...inputs.filter(el=>el!==activity),...(activity?[activity]:[])]){
      const next=display[el.id],key=el.type==='checkbox'?'checked':'value';
      if(next==null||el[key]===next||el.tagName==='SELECT'&&![...el.options].some(o=>o.value===next&&!o.disabled))continue;
      el[key]=next;el.dispatchEvent(new Event('change',{bubbles:true}));
      if(el.type==='range')el.dispatchEvent(new Event('input',{bubbles:true}));
    }
    window.ChartDesk?.restoreSettings?.({...defaultWorkbench,...value,activityOn:value.activityOn??(value.activity!=='off'),hideAll:value.hideAll??(value.drawings===false),
      structure:{...defaultWorkbench.structure,...value.structure,sessions:{...defaultWorkbench.structure?.sessions,...value.structure?.sessions}}});
    window.QuantDesk?.restoreSettings?.(value.quant||{...defaultWorkbench.quant,enabled:value.projection??defaultWorkbench.quant?.enabled,style:value.projectionMode??defaultWorkbench.quant?.style});
  }
  let defaultWorkbench=null,pendingWorkbench=null;
  function snapshot(){
    return {layout,splitX,splitY,panes:ordered().map(panel=>panel===primary?workbenchConfig():paneFor(panel).config())};
  }
  function store(){
    if(switching||pendingWorkbench||!main)return;
    try{const value=JSON.stringify({...snapshot(),workbenchSlot:slot(primary)});
      if(value!==stored){localStorage.setItem('observatory-chart-grid-v1',value);stored=value;}
    }catch{}
  }
  window.addEventListener('pagehide',store);
  function create(index,savedConfig){
    let config=savedConfig||{market:main?.instrument||$('instrument').value,frame:index===1?'15m':index===2?'1h':'4h'};
    const panel=document.createElement('section');panel.className='companion-chart';panel.dataset.pane=++paneIdentity;
    place(panel,index);
    panel.innerHTML='<div class="companion-toolbar"><span class="pane-number"></span><select aria-label="Chart symbol" class="pane-market"></select><select aria-label="Chart interval" class="pane-frame"></select><select aria-label="Chart style" class="pane-style"><option value="standard">Candles</option><option value="footprint">Footprint</option><option value="volume">Volume width</option></select><button class="pane-main" title="Swap this market and interval with the main chart">Make main</button><button class="pane-close" title="Close this chart">×</button></div><div class="companion-canvas"><div class="pane-chart"></div><div class="pane-legend"></div><div class="pane-flow-legend"></div><div class="pane-empty">Loading chart…</div></div><div class="pane-footer"><button class="pane-older">Older candles</button><button class="pane-fit">Fit</button><select class="pane-activity" aria-label="Activity mode"><option value="pressure">Pressure estimate</option><option value="flow">Total + captured split</option><option value="volume">Venue total</option><option value="off">Hide activity</option></select><span class="pane-status"></span></div>';
    host.append(panel);const q=s=>panel.querySelector(s),L=LightweightCharts;
    const full=document.createElement('button');full.className='pane-expand';full.textContent='⛶ Maximize chart';full.title='Maximize this chart / restore layout';q('.pane-close').before(full);full.onclick=()=>maximize(panel);
    const latest=document.createElement('button');latest.className='pane-latest';latest.textContent='Latest';q('.pane-fit').after(latest);
    q('.pane-number').textContent=String(index+1);
    q('.pane-market').replaceChildren(...[...$('instrument').options].map(o=>new Option(o.text,o.value)));
    q('.pane-frame').replaceChildren(...[...$('timeframe-select').children].map(o=>o.cloneNode(true)));
    q('.pane-market').value=config.market;q('.pane-frame').value=config.frame;q('.pane-style').value=config.style||'standard';
    q('.pane-activity').value=config.activity||(config.market.startsWith('delta:')?'flow':'pressure');
    const chart=L.createChart(q('.pane-chart'),{autoSize:true,crosshair:{mode:L.CrosshairMode.Normal},layout:{background:{color:'#11191e'},textColor:'#93a5b2',fontSize:11},grid:{vertLines:{color:'#1c272f'},horzLines:{color:'#1c272f'}},timeScale:{timeVisible:true,rightOffset:5,barSpacing:7,lockVisibleTimeRangeOnResize:true},rightPriceScale:{minimumWidth:window.innerWidth<=650?0:70,scaleMargins:{top:.15,bottom:.1}}});
    const series=chart.addSeries(L.CandlestickSeries,{upColor:'#71cbb1',downColor:'#ec8d8d',borderVisible:false,wickUpColor:'#71cbb1',wickDownColor:'#ec8d8d'});
    const releaseAppearance=ChartAppearance.register(chart,series),appearanceChanged=()=>{activity();ChartFlow.candleStyle(series,q('.pane-style').value,chart.timeScale().options().barSpacing,bars.at(-1));update();};window.addEventListener('chart-appearance-change',appearanceChanged);
    let paneTools=null,paneWorkspace=null,paneDepth=null,paneReplay=null,recordsBusy=false,state=null,bars=[],flow=null,stream=null,controller=null,generation=0,closed=false,history=[],flowAt=0,flowBusy=false,closedReadAt=0,closedBusy=false,activitySeries=null,activityLayer=null,update=()=>{},timer='',lastQuote=0,historyBusy=false,historyCursor=null,historyEnd=false,historyRetry=0,pinned=false,visible=true,needsDraw=false,needsReset=false;
    const displayed=()=>paneReplay?.view()||state;
    const view=()=>{const s=displayed();return s?{...s,flow:s.replay_context?s.flow:flow}:null;};
    const primitive={attached:p=>update=p.requestUpdate,paneViews:()=>[{zOrder:()=> 'top',renderer:()=>({draw:t=>t.useMediaCoordinateSpace(s=>{if(!paneReplay?.active())paneDepth?.legend(s.context,s.mediaSize.width,s.mediaSize.height,{...state,...state?.live},series);paneWorkspace?.paint(s.context,s.mediaSize.width,s.mediaSize.height);if(q('.pane-style').value==='footprint'){ChartFlow.footprint(s.context,s.mediaSize.width,s.mediaSize.height,chart,series,view()?.flow,bars);ChartFlow.priceLine(s.context,s.mediaSize.width,s.mediaSize.height,series,bars);}paneTools?.paint(s.context,s.mediaSize.width,s.mediaSize.height);paneReplay?.paint(s.context,s.mediaSize.width,s.mediaSize.height);})})}],priceAxisViews:()=>[{coordinate:()=>series.priceToCoordinate(bars.at(-1)?.close||0)||0,fixedCoordinate:()=>(series.priceToCoordinate(bars.at(-1)?.close||0)||0)+20,text:()=>timer,textColor:()=>ChartAppearance.contrast(bars.at(-1)?.close>=bars.at(-1)?.open?ChartAppearance.palette().green:ChartAppearance.palette().red),backColor:()=>bars.at(-1)?.close>=bars.at(-1)?.open?ChartAppearance.palette().green:ChartAppearance.palette().red,visible:()=>!pinned&&!paneReplay?.active()&&!!timer&&ChartLive.priceFresh(state?.live,(state?.live?.server_us||0)+(Date.now()-lastQuote)*1000),tickVisible:()=>false}]};series.attachPrimitive(primitive);
    paneTools=CompanionTools.mount({panel,chart,series,read:view,bars:()=>bars,local:{put:(d,id)=>paneReplay?.put(d,id),remove:id=>paneReplay?.remove(id)},refresh:refreshRecords,update:()=>update(),config:()=>config,store});
    paneWorkspace=window.PaneWorkspace?.mount({panel,chart,series,read:view,bars:()=>bars,actions:paneTools.actions,config:()=>config,store,update:()=>update(),jump,pinned:()=>pinned||!!paneReplay?.active(),promote:async()=>{if(maximized)maximize(maximized);await q('.pane-main').onclick();}});
    paneReplay=window.PaneReplay?.mount({panel,chart,series,read:()=>state,render:draw,resetTools:()=>paneTools?.reset(),setFrame:async f=>{config.frame=f;q('.pane-frame').value=f;await load();}});
    paneDepth=window.ChartLiquidity?.create({key:'pane-'+panel.dataset.pane,dirty:()=>update()});
    paneDepth?.mount(q('.pane-display .pane-settings'));
    const depthPrimitive={paneViews:()=>[{zOrder:()=> 'bottom',renderer:()=>({draw:t=>t.useMediaCoordinateSpace(s=>{if(state&&!paneReplay?.active())paneDepth?.paint(s.context,s.mediaSize.width,s.mediaSize.height,chart,series,{...state,...state.live},bars);})})}]};series.attachPrimitive(depthPrimitive);
    async function refreshRecords(){if(closed||recordsBusy||!state)return;recordsBusy=true;const current=generation;try{const r=await fetch('/api/state?instrument='+encodeURIComponent(config.market)+'&timeframe='+config.frame,{signal:controller.signal});if(!r.ok)return;const s=await r.json();if(current!==generation||closed)return;const live=state.live;state=s;state.live=live;draw();}catch(e){if(e.name!=='AbortError')q('.pane-status').textContent='Saved data refresh paused';}finally{recordsBusy=false;}}
    function activity(){
      const current=view(),visible=q('.pane-activity').value!=='off'&&current?.metadata?.capabilities?.volume;
      if(visible&&!activitySeries){activitySeries=chart.addSeries(L.HistogramSeries,{priceFormat:{type:'volume'},lastValueVisible:false,priceLineVisible:false},1);activityLayer=ChartFlow.activity(chart,activitySeries,q('.pane-flow-legend'));chart.panes()[1].setHeight(85);}
      if(!visible&&activitySeries){activityLayer.destroy();chart.removeSeries(activitySeries);activitySeries=null;activityLayer=null;}
      q('.pane-flow-legend').hidden=!visible;
      if(activityLayer)activityLayer.set(bars,view()?.flow,q('.pane-activity').value);
      q('.pane-flow-legend').style.top=(chart.panes()[0]?.getHeight()+5)+'px';
    }
    function draw(reset=false){
      if(closed)return;const shown=view(),replaying=!!shown?.replay_context;if(!shown)return;
      if(!visible){needsDraw=true;needsReset||=reset;return;}
      const oldBars=bars,range=reset?null:chart.timeScale().getVisibleLogicalRange(),oldLength=bars.length,oldFirst=bars[0]?.start_us;
      const native=pinned?state.candles.filter(c=>c.start_us>=history[0]?.start_us&&c.start_us<=history.at(-1)?.start_us):state.candles;
      const map=new Map([...history,...native].map(c=>[c.start_us,c]));bars=replaying?shown.candles:ChartLive.bars([...map.values()].sort((a,b)=>a.start_us-b.start_us),pinned?null:state.live,reset||pinned?[]:oldBars);
      ChartLive.sync(series,oldBars,bars,reset);ChartFlow.candleStyle(series,q('.pane-style').value,chart.timeScale().options().barSpacing,bars.at(-1));
      const tick=Number(state.product?.tick_size)||.01;series.applyOptions({priceFormat:{type:'price',minMove:tick,precision:Math.max(0,(String(tick).split('.')[1]||'').length)}});
      chart.applyOptions({timeScale:{secondsVisible:/[st]$/.test(config.frame)}});
      if(reset&&q('.pane-style').value==='footprint'){const count=Math.max(3,Math.min(24,Math.floor(chart.timeScale().width()/110)-2));chart.timeScale().setVisibleLogicalRange({from:Math.max(0,bars.length-count),to:bars.length+1});}
      else if(reset)chart.timeScale().setVisibleLogicalRange(bars.length<20?{from:-1,to:bars.length+1}:{from:Math.max(0,bars.length-75),to:bars.length+5});
      else if(range){const first=bars.findIndex(c=>c.start_us===oldFirst),shift=first>0?first:range.to>=oldLength-1?bars.length-oldLength:0;chart.timeScale().setVisibleLogicalRange({from:range.from+shift,to:range.to+shift});}
      q('.pane-empty').hidden=!!bars.length;q('.pane-empty').textContent=/[st]$/.test(config.frame)?'Waiting for captured Delta trades · historical coverage begins with collection':'No candles available · check feed health';
      q('.pane-status').textContent=flow||q('.pane-style').value==='footprint'||q('.pane-activity').value==='flow'?'Captured Delta trades · coverage unverified':state.metadata.source==='mt5'?'XM broker tick activity':'Delta venue contracts';
      q('.pane-legend').textContent=(replaying?'REPLAY · ':'')+shown.metadata.symbol+' · '+config.frame+' · '+ChartLive.legend(bars.at(-1),state.metadata.symbol,config.frame);
      activity();paneTools?.changed();paneWorkspace?.changed();paneReplay?.observe(state);update();
    }
    const volumeLoader=ChartMath.flowLoader();
    async function readFlow(){
      if(!visible||flowBusy||!config.market.startsWith('delta:')||Date.now()-flowAt<750||closed)return;
      flowBusy=true;flowAt=Date.now();const current=generation;
      try{const body=await volumeLoader.read(config.market,config.frame,q('.pane-style').value==='footprint',controller.signal);if(body&&current===generation){flow=ChartMath.mergeFlow(flow,body);activity();update();}}catch{}finally{flowBusy=false;}
    }
    // Native forming snapshots do not contain newly confirmed candles. Refresh
    // only at a missing close, preserving history, viewport and newer live data.
    async function refreshClosed(){
      if(closedBusy||closed||!state||/[st]$/.test(config.frame)||!state.live?.forming||state.candles.at(-1)?.end_us>=state.live.forming.start_us||Date.now()-closedReadAt<5000)return;
      closedBusy=true;closedReadAt=Date.now();const current=generation;
      try{const r=await fetch('/api/state?instrument='+encodeURIComponent(config.market)+'&timeframe='+config.frame,{signal:controller.signal});if(!r.ok)return;const s=await r.json();if(current!==generation||closed)return;const live=state.live;state=s;state.live=live;draw();}catch{}finally{closedBusy=false;}
    }
    function receive(m){if(closed||!state||m.instrument!==config.market||m.timeframe!==config.frame)return;state.live=m;if(m.captured_bars)state.candles=m.captured_bars;if(m.flow)flow=ChartMath.mergeFlow(flow,m.flow);timer=ChartLive.countdown(m,m.server_us).replace('Closes in ','');lastQuote=Date.now();if(paneReplay?.active()){paneReplay.observe(state);refreshClosed();return;}draw();refreshClosed();if(q('.pane-style').value==='footprint'||q('.pane-activity').value==='flow')readFlow();}
    async function load(){
      paneTools?.reset();paneDepth?.reset();generation++;const current=generation;stream?.close();controller?.abort();controller=new AbortController();history=[];state=null;flow=null;flowAt=0;closedReadAt=0;historyBusy=false;historyCursor=null;historyEnd=false;historyRetry=0;pinned=false;
      bars=[];series.setData([]);activitySeries?.setData([]);q('.pane-legend').textContent='';q('.pane-flow-legend').textContent='';q('.pane-empty').textContent='Loading chart…';q('.pane-empty').hidden=false;
      if(!config.market.startsWith('delta:')&&/[st]$/.test(config.frame)){config.frame='1m';q('.pane-frame').value=config.frame;}
      for(const option of q('.pane-frame').options)option.disabled=/[st]$/.test(option.value)&&!config.market.startsWith('delta:');
      q('.pane-style').options[1].disabled=!config.market.startsWith('delta:');if(!config.market.startsWith('delta:'))q('.pane-style').value='standard';
      try{const r=await fetch('/api/state?instrument='+encodeURIComponent(config.market)+'&timeframe='+config.frame,{signal:controller.signal});if(!r.ok)throw Error('Chart unavailable');const s=await r.json();if(closed||current!==generation)return;state=s;flow=s.flow;draw(true);receive(s.live);if(s.view?.derived||s.candles.length<150)setTimeout(()=>{if(current===generation)older(true,true);},150);const transport=s.delivery?.live_transport||'poll';stream=LiveTransport.connect({transport,url:'/api/'+(transport==='poll'?'live-snapshot':'live')+'?instrument='+encodeURIComponent(config.market)+'&timeframe='+config.frame,onMessage:receive,onError:()=>{q('.pane-status').textContent='Updates paused';},onRevoked:()=>location.assign('/login')});store();}catch(e){if(e.name!=='AbortError'&&current===generation)q('.pane-empty').textContent=e.message;}
    }
    q('.pane-market').onchange=()=>{config.market=q('.pane-market').value;config.activity=config.market.startsWith('delta:')?'flow':'pressure';q('.pane-activity').value=config.activity;load();};q('.pane-frame').onchange=()=>{config.frame=q('.pane-frame').value;load();};
    q('.pane-style').onchange=()=>{config.style=q('.pane-style').value;store();if(q('.pane-style').value==='footprint'){q('.pane-activity').value='flow';config.activity='flow';store();activity();const count=Math.max(3,Math.min(24,Math.floor(chart.timeScale().width()/110)-2));chart.timeScale().setVisibleLogicalRange({from:Math.max(0,bars.length-count),to:bars.length+1});readFlow();}ChartFlow.candleStyle(series,q('.pane-style').value,chart.timeScale().options().barSpacing,bars.at(-1));update();};
    q('.pane-activity').onchange=()=>{config.activity=q('.pane-activity').value;activity();readFlow();store();};q('.pane-fit').onclick=()=>{chart.timeScale().fitContent();chart.priceScale('right').applyOptions({autoScale:true});};
    q('.pane-main').onclick=()=>window.ChartWorkspaceLayout?.select(panel);
    q('.pane-close').onclick=()=>setLayout(layout-1,panes.indexOf(api));
    async function older(automatic=false,bootstrap=false,retryEdge=null){
      if(paneReplay?.active()||!state||historyBusy||automatic&&!bootstrap&&(historyEnd||Date.now()<historyRetry))return;
      historyBusy=true;historyRetry=Date.now()+250;const current=generation,edge=retryEdge??historyCursor??bars[0]?.start_us??0,button=q('.pane-older');let retrySame=false,pageDelay=250;button.disabled=true;q('.pane-status').textContent='Loading history…';
      try{const r=await fetch('/api/chart-history?instrument='+encodeURIComponent(config.market)+'&timeframe='+config.frame+'&'+(bootstrap?'around='+state.server_us:'before='+edge)+'&limit='+(/[st]$/.test(config.frame)?300:600),{signal:controller.signal});if(!r.ok)throw Error('History unavailable');const result=await r.json();pageDelay=result.load_delay_ms??250;historyRetry=Date.now()+pageDelay;if(current!==generation)return;retrySame=['busy','timeout','error'].includes(result.provider_history?.status);if(!retrySame)historyCursor=result.next_before;historyEnd=!historyCursor&&!retrySame;
        const windowed=history.length+result.candles.length>10000;if(windowed){history=result.candles;pinned=true;}else history=ChartMath.merge({candles:history},result).candles;
        if(result.flow)flow=ChartMath.mergeFlow(flow,result.flow);
        if(config.market.startsWith('delta:')&&!/[st]$/.test(config.frame)&&(q('.pane-style').value==='footprint'||q('.pane-activity').value==='flow')){fetch('/api/order-flow?instrument='+encodeURIComponent(config.market)+'&timeframe='+config.frame+'&before='+edge+'&limit=600',{signal:controller.signal}).then(r=>r.ok?r.json():null).then(f=>{if(f&&current===generation&&!closed){flow=ChartMath.mergeFlow(flow,f);activity();update();}}).catch(()=>{});}
        if(current!==generation)return;draw(bootstrap||windowed);q('.pane-status').textContent=result.candles.length?bars.length.toLocaleString()+' loaded · '+(result.view?.partial_periods?'partial periods labelled': 'paged history'):result.provider_history?.message||'End of available history';
      }catch(e){if(e.name!=='AbortError')q('.pane-status').textContent=e.message;}finally{if(current===generation){historyBusy=false;if(retrySame)historyRetry=Date.now()+10000;button.disabled=false;const r=chart.timeScale().getVisibleLogicalRange();if(!historyEnd&&(retrySame||bars.length<20||r?.from<15))setTimeout(()=>{if(current===generation)older(true,retrySame&&bootstrap,retrySame?edge:null);},retrySame?10500:pageDelay+50);}}
    }
    q('.pane-older').onclick=()=>older();latest.onclick=()=>{history=[];historyCursor=null;historyEnd=false;pinned=false;draw(true);};
    async function jump(around){if(paneReplay?.active()||!state||historyBusy)return;historyBusy=true;const current=generation;q('.pane-status').textContent='Loading selected date…';try{const r=await fetch('/api/chart-history?instrument='+encodeURIComponent(config.market)+'&timeframe='+encodeURIComponent(config.frame)+'&around='+around+'&limit=600',{signal:controller.signal});if(!r.ok)throw Error('Selected history unavailable');const result=await r.json();if(current!==generation||closed)return;if(!result.candles?.length)throw Error(result.provider_history?.message||'No candles at this date');history=result.candles;historyCursor=result.next_before;historyEnd=!historyCursor;pinned=true;if(result.flow)flow=ChartMath.mergeFlow(flow,result.flow);draw(true);q('.pane-status').textContent='Historical window · Latest returns to live';}catch(e){if(e.name!=='AbortError'&&current===generation)q('.pane-status').textContent=e.message;}finally{if(current===generation)historyBusy=false;}}
    chart.timeScale().subscribeVisibleLogicalRangeChange(r=>{ChartFlow.candleStyle(series,q('.pane-style').value,chart.timeScale().options().barSpacing,bars.at(-1));if(r?.from<15)older(true);});
    chart.subscribeCrosshairMove(p=>{const c=bars.find(c=>c.start_us===Math.round(p.time*1e6));q('.pane-legend').textContent=state?state.metadata.symbol+' · '+config.frame+' · '+ChartLive.legend(c,state.metadata.symbol,config.frame):'';activityLayer?.show(c?.start_us);paneWorkspace?.inspect(c);});
    const placeLegend=()=>{if(!closed)q('.pane-flow-legend').style.top=(chart.panes()[0]?.getHeight()+5)+'px';};
    const sizeActivity=()=>{if(closed||!visible)return;const height=q('.pane-chart').getBoundingClientRect().height;if(height<=0)return;if(activitySeries){const target=Math.max(55,Math.min(110,Math.round(height*.2))),pane=chart.panes()[1];if(pane&&Math.abs(pane.getHeight()-target)>1)pane.setHeight(target);}requestAnimationFrame(placeLegend);};
    const resize=new ResizeObserver(()=>requestAnimationFrame(()=>requestAnimationFrame(sizeActivity)));resize.observe(q('.pane-chart'));
    const releaseDepth=window.DepthClient?.subscribe({market:()=>config.market,active:()=>visible&&!closed&&!paneReplay?.active()&&!!state,receive:p=>{if(!state||p.instrument!==config.market)return;state.book=p.book;state.server_us=p.server_us;paneDepth?.observe({...state,server_us:p.server_us});update();}});
    const releaseLinks=window.ChartLinks?.attach({panel,element:q('.pane-chart'),chart,bars:()=>bars});
    const toolbar=q('.companion-toolbar');
    const sharedOrder=['.pane-market','.pane-frame','.pane-quant-menu','.replay-launch','.pane-fit',
      '.pane-focus','.pane-inspect-menu','.pane-analysis-button','.pane-display','.pane-alerts','.pane-entry',
      '.pane-latest','.chart-history-menu','.pane-main','.pane-expand','.pane-close'];
    for(const selector of sharedOrder){const control=toolbar.querySelector(selector);if(control)toolbar.append(control);}
    const api={panel,replaying:()=>!!paneReplay?.active(),
      viewport:()=>visible?chart.timeScale().getVisibleRange():config.viewport,
      restore:async value=>{
        config={...value};q('.pane-market').value=config.market;q('.pane-frame').value=config.frame;
        q('.pane-style').value=config.style||'standard';
        q('.pane-activity').value=config.activityOn===false?'off':['oi','oi-change'].includes(config.activity)?'volume':config.activity||(config.market.startsWith('delta:')?'flow':'pressure');
        paneWorkspace?.configure?.();await load();paneTools?.configure();
        if(visible&&state&&config.viewport)chart.timeScale().setVisibleRange?.(config.viewport);
      },config:()=>({...config}),visibility(value){if(visible===value)return;visible=value;paneDepth?.visibility?.(visible);paneWorkspace?.visibility?.(visible);if(visible){if(needsDraw){const reset=needsReset;needsDraw=needsReset=false;draw(reset);if(state&&config.viewport)chart.timeScale().setVisibleRange?.(config.viewport);}if(q('.pane-style').value==='footprint'||q('.pane-activity').value==='flow')readFlow();}},close(){closed=true;releaseLinks?.();releaseDepth?.();paneReplay?.destroy();paneDepth?.destroy();series.detachPrimitive(depthPrimitive);generation++;paneWorkspace?.destroy();paneTools.destroy();stream?.close();controller?.abort();resize.disconnect();releaseAppearance();window.removeEventListener('chart-appearance-change',appearanceChanged);chart.remove();panel.remove();}};load();return api;
  }
  function setLayout(count,remove){
    if(switching)return;
    count=Math.max(1,Math.min(4,count));if(remove!=null){panes.splice(remove,1)[0]?.close();}
    if(maximized)maximize(maximized);
    while(panes.length>count-1){const last=ordered().filter(p=>p!==primary).at(-1);panes.splice(panes.indexOf(paneFor(last)),1)[0].close();}
    ordered().forEach(place);
    while(panes.length<count-1)panes.push(create(panes.length+1));
    renderLayout(count);store();
  }
  function renderLayout(count){
    layout=count;expand.hidden=count===1;
    host.dataset.layout=count;applyLayout();workspace.classList.toggle('multi-chart',count>1);$('layout-menu').open=false;document.querySelectorAll('[data-layout]').forEach(b=>b.classList.toggle('active',Number(b.dataset.layout)===count));store();window.ChartWorkspaceLayout?.changed();
  }
  const savedSlot=Number.isInteger(preferences.workbenchSlot)?preferences.workbenchSlot:null;
  const initialConfig=()=>savedSlot==null?null:preferences.panes?.[savedSlot];
  function changed(s){
    main=s;
    if(!host.dataset.layout){
      defaultWorkbench=workbenchConfig();
      const count=Math.max(1,Math.min(4,Number(preferences.layout)||1));
      place(primary,Math.max(0,Math.min(count-1,savedSlot??0)));
      for(let index=0;index<count;index++)if(index!==slot(primary))panes.push(create(index,preferences.panes?.[savedSlot==null?index-1:index]));
      const initial=initialConfig();
      if(initial?.market===s.instrument&&initial.frame===s.timeframe)restoreWorkbench(initial);
      renderLayout(count);
    }
    if(pendingWorkbench&&(pendingWorkbench.config.market!==$('instrument').value||pendingWorkbench.config.frame!==$('timeframe-select').value))pendingWorkbench=null;
    if(pendingWorkbench?.config.market===s.instrument&&pendingWorkbench.config.frame===s.timeframe){
      const {config,view}=pendingWorkbench;pendingWorkbench=null;
      restoreWorkbench(config);
      if(view)window.ChartDesk?.viewport?.(view);
    }
    $('grid-analysis-note').textContent=s.analysis_frame?'Analysis below: '+s.analysis_frame+' confirmed candles · this chart: captured '+s.timeframe:'';store();window.ChartWorkspaceLayout?.changed();
  }
  function replays(){return window.ChartDesk?.replay?.active?.()||panes.some(p=>p.replaying());}
  async function activate(panel){
    const pane=paneFor(panel);
    if(!pane||switching)return false;
    if(replays())throw Error('Return to live before switching charts.');
    const incoming=pane.config(),outgoing=workbenchConfig(),view=pane.viewport();
    outgoing.viewport=window.ChartDesk?.viewport?.();
    outgoing.projection=outgoing.quant?.enabled;outgoing.projectionMode=outgoing.quant?.style;
    switching=true;
    try{
      const previous=slot(primary);place(primary,slot(panel));place(panel,previous);
      $('instrument').value=incoming.market;pendingWorkbench={config:incoming,view};
      const scope=window.setFrame(incoming.frame);
      void pane.restore(outgoing);
      window.ChartWorkspaceLayout?.changed();
      await scope;
      return true;
    }finally{switching=false;store();}
  }
  async function restore(saved){
    if(replays())throw Error('Return all charts to live before opening a layout.');
    if(switching)return;
    if(!Array.isArray(saved.panes)||!saved.panes.length||saved.panes.length>4)throw Error('Invalid chart layout');
    setLayout(saved.panes.length);
    switching=true;
    try{
      splitX=Math.max(.25,Math.min(.75,saved.splitX||.5));splitY=Math.max(.3,Math.min(.7,saved.splitY||.5));applyLayout();
      const selected=Math.max(0,Math.min(saved.panes.length-1,Number(saved.selected)||0));
      place(primary,selected);
      const value=saved.panes[selected],rest=saved.panes.map((config,index)=>({config,index})).filter(x=>x.index!==selected);
      $('instrument').value=value.market;pendingWorkbench={config:value};
      const scope=window.setFrame(value.frame);
      const previews=panes.map((pane,i)=>{place(pane.panel,rest[i].index);return pane.restore(rest[i].config);});
      await scope;
      await Promise.all(previews);
    }finally{switching=false;store();window.ChartWorkspaceLayout?.changed();}
  }
  document.querySelectorAll('[data-layout]').forEach(b=>b.onclick=()=>setLayout(Number(b.dataset.layout)));
  const paneFor=panel=>panes.find(p=>p.panel===panel);
  return {changed,setLayout,ordered,activate,initialConfig,snapshot,restore,busy:()=>switching,
    ready:()=>!!main&&main.instrument===$('instrument').value&&main.timeframe===$('timeframe-select').value,
    close(panel){const index=panes.indexOf(paneFor(panel));if(index>=0)setLayout(layout-1,index);},
    visibilityChanged:fn=>panes.forEach(p=>p.visibility(fn(p.panel)))};
})();
