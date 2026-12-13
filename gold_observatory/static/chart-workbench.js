"use strict";
// Build controls before ChartDesk.init; preserve existing IDs and event bindings.
window.ChartWorkbench=(()=>{
  const $=id=>document.getElementById(id);
  document.body.classList.add('chart-first');
  $('workspace').classList.add('inspector-hidden');
  $('toggle-inspector').setAttribute('aria-expanded','false');
  const rail=document.querySelector('.drawing-toolbar'),old=[...rail.children];
  const groups=[
    ['╱','Lines',[['horizontal','Horizontal line'],['vertical','Vertical line'],['trend','Trend line'],['arrow','Arrow'],['channel','Parallel channel'],['regression','Regression channel']]],
    ['T','Notes & paths',[['text','Text'],['price_note','Price note'],['path','Path · Enter to finish'],['curve','Curve · start, control, end']]],
    ['▱','Zones & MTL',[['rectangle','Rectangle'],['leg','A–B MTL leg'],['fib','Fibonacci retracement']]],
    ['↔','Measure & plan',[['measure','Ruler'],['price_range','Price range'],['date_range','Date range'],['position','Long plan','long'],['position','Short plan','short']]],
    ['▥','Activity profiles',[['fixed_profile','Fixed range profile · estimate'],['anchored_profile','Anchored profile · estimate']]]
  ];
  const cursor=old.find(x=>x.dataset.tool==='select');cursor.textContent='↖';cursor.title='Cursor · click to select · drag to move · Esc';
  rail.replaceChildren(cursor);
  for(const [icon,name,tools] of groups){
    const group=document.createElement('details');group.className='tool-group';
    const summary=document.createElement('summary');summary.textContent=icon;summary.title=name;summary.setAttribute('aria-label',name);
    const menu=document.createElement('div');menu.className='tool-menu';
    for(const [kind,label,side] of tools){const button=document.createElement('button');button.dataset.tool=kind;if(side)button.dataset.side=side;button.textContent=label;button.title=label;button.onclick=()=>group.open=false;menu.append(button);}
    group.append(summary,menu);rail.append(group);
  }
  function button(id,text,title){const b=document.createElement('button');b.id=id;b.textContent=text;b.title=title;rail.append(b);return b;}
  button('magnet-mode','⊂','Magnet off · click for weak / strong snap to candle OHLC');
  button('lock-all-drawings','♙','Lock / unlock drawing interactions in this browser');
  button('hide-all-drawings','◉','Hide / show all drawings in this browser');
  button('drawing-manager','☷','Drawing list · restore hidden drawings');
  const clear=old.find(x=>x.id==='clear-ruler');clear.textContent='⌫';clear.title='Clear ruler';rail.append(clear);
  const overlayLabels=old.filter(x=>x.tagName==='LABEL');
  const toolbar=document.querySelector('.chart-panel>.toolbar');
  const activity=document.querySelector('.activity-toolbar'),menu=document.createElement('details');
  menu.className='workbench-menu';menu.id='chart-display-menu';
  const summary=document.createElement('summary');summary.textContent='Display';
  const panel=document.createElement('div');panel.className='display-settings';
  panel.append(activity);menu.append(summary,panel);toolbar.insertBefore(menu,$('chart-live-quote'));
  const options=document.createElement('div');options.className='workbench-options';
  options.innerHTML='<label><input id="show-strong-body" type="checkbox"> 90% body candles · closed only</label><label><input id="show-volume-bubbles" type="checkbox"> Candle activity bubbles</label><label>Chart style<select id="candle-style"><option value="standard">Standard candles</option><option value="volume">Volume-width candles</option><option value="footprint">Captured Delta footprint</option></select></label><small id="chart-data-semantics">Activity is source specific.</small><details><summary>Trade capture & coverage</summary><p>Seconds, received-trade tick charts and footprint cells use captured Delta websocket trades. Coverage is unverified; unknown side remains separate. They do not reconstruct missing history or replace provider candle volume. Footprint cells show aggressive sell × buy quantities, not resting depth.</p></details>';
  panel.append(options);ChartAppearance.mount(panel);ChartLiquidity.mount(options);
  overlayLabels.forEach(x=>options.prepend(x));
  $('activity-select').append(new Option('Candle buy/sell pressure · estimate','pressure'),new Option('Total volume + captured buy / sell','flow'));
  $('activity-select').value='pressure';
  const alertButton=document.createElement('button');alertButton.id='chart-alerts-button';alertButton.textContent='Alerts';toolbar.insertBefore(alertButton,$('chart-live-quote'));
  const style=document.createElement('div');style.className='drawing-extra-settings';
  style.innerHTML='<label>Text<textarea id="drawing-text" rows="3" maxlength="500" placeholder="Your note"></textarea></label><label>Font size<input id="drawing-font-size" type="number" min="9" max="28" value="12"></label><label>Line width<select id="drawing-line-width"><option>1</option><option>2</option><option>3</option><option>4</option></select></label><label>Line style<select id="drawing-line-style"><option value="solid">Solid</option><option value="dashed">Dashed</option><option value="dotted">Dotted</option></select></label><label>Profile bins<input id="profile-bins" type="number" min="8" max="80" value="32"></label><small>Profiles allocate each closed bar’s reported activity across its high–low range. They use loaded bars only and are estimates, not executed volume at price.</small>';
  $('drawing-controls').append(style);const oldColour=$('drawing-color'),colour=document.createElement('input');colour.type='color';colour.id='drawing-color';colour.className='drawing-colour-picker';colour.value=ChartAppearance.resolve('gold');oldColour.replaceWith(colour);
  const hide=document.createElement('button');hide.id='hide-drawing';hide.textContent='Hide';hide.disabled=true;$('delete-drawing').before(hide);
  for(const [id,text] of [['drawing-alert','Set alert'],['drawing-add-level','Add level']]){const b=document.createElement('button');b.id=id;b.textContent=text;b.disabled=true;$('use-drawing-thesis').before(b);}
  const addLevel=button('chart-add-level','＋','Add client level directly on the chart');
  const close=document.createElement('button');close.id='close-drawing-settings';close.textContent='Close';$('drawing-controls').prepend(close);
  close.onclick=()=>{$('drawing-controls').open=false;};
  $('drawing-controls').addEventListener('toggle',()=>$('workspace').classList.toggle('properties-open',$('drawing-controls').open));
  const manager=document.createElement('aside');manager.id='chart-object-list';manager.className='chart-side-sheet';manager.hidden=true;
  manager.innerHTML='<div class="section-heading"><strong>Chart drawings</strong><button id="close-object-list">Close</button></div><div id="chart-object-items"></div><small>Hidden drawings remain saved. Delete archives one drawing and preserves its audit trail.</small>';
  document.querySelector('.chart-panel').append(manager);
  $('drawing-manager').onclick=()=>{manager.hidden=!manager.hidden;};$('close-object-list').onclick=()=>{manager.hidden=true;};
  const alertSheet=document.createElement('aside');alertSheet.id='chart-alert-sheet';alertSheet.className='chart-side-sheet';alertSheet.hidden=true;
  alertSheet.innerHTML='<div class="section-heading"><strong>Alerts</strong><button id="close-alerts">Close</button></div><p class="drawer-description">Watch a price crossing in this market. Right-click an empty spot on the chart to set its price.</p><form id="chart-alert-form"><label>Name<input name="label" maxlength="80" required value="Price watch"></label><label>Price<input name="price" type="number" step="any" min="0.000001" required></label><label>Quote side<select name="basis"><option value="bid">Bid</option><option value="ask">Ask</option><option value="mid">Midpoint</option></select></label><label>Crossing<select name="direction"><option value="either">Either direction</option><option value="up">Upward</option><option value="down">Downward</option></select></label><button type="submit">Create alert</button></form><p id="chart-alert-message" role="status"></p><div id="chart-alert-items"></div><small>Uses fresh same-market bid/ask observations. Alerts run while the local collector and server run. Desktop delivery needs this browser open; price crossings during a feed gap are not reconstructed. No orders or email messages.</small>';
  document.querySelector('.chart-panel').append(alertSheet);
  const pickAlert=document.createElement('button');pickAlert.type='button';pickAlert.id='chart-pick-alert';pickAlert.textContent='Choose price on chart';$('chart-alert-form').before(pickAlert);
  ChartPopovers.register({element:alertSheet,visible:()=>!alertSheet.hidden,triggers:()=>[alertButton],close:()=>alertSheet.hidden=true});
  ChartPopovers.register({element:manager,visible:()=>!manager.hidden,triggers:()=>[$('drawing-manager')],close:()=>manager.hidden=true});
  ChartNotifications.mount(alertSheet);
  alertSheet.querySelector('.drawer-description').textContent='One-shot bid/ask crossing after arming. Delta uses displayed top of book; its last-trade candle may differ. A feed gap resets the starting side. Drawing a line alone does not create an alert.';
  alertSheet.querySelector(':scope > small').textContent='Price watches run on the server, even with this page closed. Sound/desktop need this page open and browser permission. Telegram needs an approved linked chat. No order is sent.';
  alertButton.onclick=()=>{alertSheet.hidden=!alertSheet.hidden;};$('close-alerts').onclick=()=>{alertSheet.hidden=true;};
  document.querySelectorAll('.tool-group').forEach(d=>d.addEventListener('toggle',()=>{if(d.open)document.querySelectorAll('.tool-group').forEach(x=>{if(x!==d)x.open=false;});}));
  let seenAlerts;try{seenAlerts=new Set(JSON.parse(localStorage.getItem('observatory-alerts-seen')||'[]'));}catch{seenAlerts=new Set();}
  const volumeLoader=ChartMath.flowLoader();
  let alertMarket='',alertBusy=false,alertReadAt=0,flowRequest=null,flowTimer=null,flowMarket='',flowFrame='',flowGeneration=0,flowSeeded=false,flowBusy=false,flowFailures=0;
  $('instrument').value='delta:PAXGUSD';
  const inspector=document.querySelector('.inspector'),closeInspector=document.createElement('button');
  closeInspector.textContent='×';closeInspector.title='Close candle inspector';closeInspector.className='close-inspector';
  const inspectorHead=inspector.querySelector('.inspector-heading');inspectorHead.classList.add('section-heading');
  inspectorHead.append(closeInspector);closeInspector.onclick=()=>$('toggle-inspector').click();
  ChartPopovers.register({element:inspector,visible:()=>$('toggle-inspector').getAttribute('aria-expanded')==='true',triggers:()=>[$('toggle-inspector')],close:()=>{$('workspace').classList.add('inspector-hidden');$('toggle-inspector').setAttribute('aria-expanded','false');}});
  new IntersectionObserver(entries=>inspector.classList.toggle('outside-workspace',!entries[0].isIntersecting)).observe($('workspace'));
  $('chart-countdown').hidden=true;
  const activityLegend=document.createElement('div');activityLegend.id='activity-legend';activityLegend.className='activity-legend';document.querySelector('.chart-wrap').append(activityLegend);
  const flowNote=document.createElement('details');flowNote.id='footprint-note';flowNote.hidden=true;
  const flowSummary=document.createElement('summary');flowSummary.textContent='Trade capture · details';
  const flowDetail=document.createElement('p');flowDetail.id='footprint-detail';flowNote.append(flowSummary,flowDetail);document.querySelector('.chart-wrap').append(flowNote);
  const audit=document.createElement('details'),auditTitle=document.createElement('summary'),auditButton=document.createElement('button'),auditResult=document.createElement('div');
  audit.className='candle-audit';audit.id='candle-audit';auditTitle.textContent='Candle data & revisions';auditButton.textContent='Check selected closed candle';auditButton.id='audit-candle';auditResult.id='candle-audit-result';auditResult.textContent='Select a closed candle, then check its saved provider values. Forming volume changes until close. Pressure estimates do not measure trade sides.';audit.append(auditTitle,auditButton,auditResult);inspector.append(audit);
  let auditState=null;
  auditButton.onclick=async()=>{if(!auditState)return;const market=auditState.instrument,frame=auditState.timeframe,start=Number($('candle-select').value);if(!start)return;auditButton.disabled=true;auditResult.textContent='Reading saved closed-candle observations…';try{const r=await fetch('/api/candle-audit?instrument='+encodeURIComponent(market)+'&timeframe='+frame+'&start='+start);if(!r.ok)throw Error();const d=await r.json();auditResult.replaceChildren();const intro=document.createElement('p');intro.textContent=ChartClock.format(start)+' · '+(d.distinct_values==null?'Aggregated interval':d.distinct_values+' distinct OHLC/volume values in '+d.revisions.length+' stored observations.');auditResult.append(intro);for(const row of d.revisions){const p=document.createElement('p');p.textContent=row.source+' · '+ChartClock.format(row.receipt_us)+' · O '+row.open+' H '+row.high+' L '+row.low+' C '+row.close+' · Total '+(row.volume==null?'unavailable':Number(row.volume).toLocaleString('en-US'))+' '+(row.volume_unit||'');auditResult.append(p);}const note=document.createElement('small');note.textContent=d.message;auditResult.append(note);}catch{auditResult.textContent='Stored candle audit unavailable. Choose a closed native interval such as 1m, 1h or 4h.';}finally{auditButton.disabled=false;}};
  function changed(s){
    auditState=s;
    ChartGrid.changed(s);ChartLiquidity.observe(s);
    $('chart-data-semantics').textContent=s.metadata.volume_unit==='ticks'?'XM broker tick activity, not traded gold volume. Pressure is an OHLC estimate.':s.metadata.volume_unit==='contracts'?'Delta venue contracts. Candle pressure is estimated; captured buy/sell flow is measured from received trades with unverified coverage.':'This reference feed has no verified activity volume.';
    if(alertMarket!==s.instrument){alertMarket=s.instrument;alertReadAt=0;}loadAlerts(s.instrument);
    if(flowMarket!==s.instrument||flowFrame!==s.timeframe){flowGeneration++;flowRequest?.abort();clearTimeout(flowTimer);flowSeeded=false;flowBusy=false;flowFailures=0;flowMarket=s.instrument;flowFrame=s.timeframe;fetchFlow();}
  }
  async function fetchFlow(){
    clearTimeout(flowTimer);const current=flowGeneration;
    if(!flowMarket.startsWith('delta:'))return;
    if(window.ReplayWorkbench?.active()){flowTimer=setTimeout(fetchFlow,1500);return;}
    if(flowBusy)return;
    if(['flow'].includes($('activity-select').value)||$('candle-style').value==='footprint'){
      flowBusy=true;const request=new AbortController();flowRequest=request;const timeout=setTimeout(()=>request.abort(),flowFrame.endsWith('M')?25000:8000);
      try{const body=await volumeLoader.read(flowMarket,flowFrame,$('candle-style').value==='footprint',request.signal);if(!body)return;if(current===flowGeneration){ChartDesk.flow(body);flowSeeded=true;flowFailures=0;}}catch{if(current===flowGeneration){flowFailures++;ChartDesk.flow({instrument:flowMarket,timeframe:flowFrame,error:'Trade history is temporarily unavailable. Retrying automatically.'});}}finally{clearTimeout(timeout);if(current===flowGeneration)flowBusy=false;}
    }
    if(current===flowGeneration)flowTimer=setTimeout(fetchFlow,flowFailures?Math.min(15000,1000*2**Math.min(flowFailures,4)):750);
  }
  $('activity-select').addEventListener('change',fetchFlow);$('candle-style').addEventListener('change',fetchFlow);
  function alertAt(price){alertSheet.hidden=false;$('chart-alert-form').elements.price.value=price.toFixed(2);$('chart-alert-form').elements.label.focus();}
  async function loadAlerts(market){
    if(alertBusy||Date.now()-alertReadAt<3000)return;alertBusy=true;alertReadAt=Date.now();
    try{const r=await fetch('/api/chart-alerts?instrument=all');if(!r.ok)return;const body=await r.json();if(market!==alertMarket)return;
      ChartNotifications.status(body.telegram);const box=$('chart-alert-items');box.replaceChildren();
      for(const a of body.items){const row=document.createElement('article'),text=document.createElement('p');row.className='alert-card';const title=document.createElement('strong');title.textContent=a.label;const badge=document.createElement('span');badge.className='alert-state '+a.status;badge.textContent=a.status;const detail=document.createElement('small');detail.textContent=a.instrument+' · '+a.direction+' crossing · '+a.basis; text.textContent=Number(a.price).toLocaleString('en-US',{minimumFractionDigits:2});row.append(title,badge,text,detail);
        if(a.status==='armed'){const b=document.createElement('button');b.textContent='Cancel';b.onclick=async()=>{await fetch('/api/chart-alerts/'+a.id+'/archive',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});alertReadAt=0;loadAlerts(market);};row.append(b);}
        const watch=body.watches?.[a.id],info=document.createElement('small');
        info.textContent=a.status==='armed'?(watch?.baseline_ready?`Watching ${a.basis} ${Number(watch.price).toFixed(2)} · waiting for ${a.direction} crossing`:'Waiting for a fresh starting quote; a later crossing fires once'):`Triggered ${window.ChartClock.format(a.updated_us)} · Telegram: ${(body.deliveries?.[a.id]||[]).map(d=>d.status).join(', ')||'no delivery record'}`;
        if(a.status==='cancelled')info.textContent='Cancelled · no further triggers';row.append(info);
        if(a.status==='triggered'&&!seenAlerts.has(a.id)&&Date.now()-a.updated_us/1000<600000)ChartNotifications.notify(a);
        if(a.status==='triggered')seenAlerts.add(a.id);if(a.instrument===market)box.append(row);
      }try{localStorage.setItem('observatory-alerts-seen',JSON.stringify([...seenAlerts].slice(-500)));}catch{}
    }catch{}finally{alertBusy=false;}
  }
  $('chart-alert-form').onsubmit=async e=>{e.preventDefault();const button=e.target.querySelector('button');button.disabled=true;
    try{const body=Object.fromEntries(new FormData(e.target));body.price=Number(body.price);body.instrument=$('instrument').value;const r=await fetch('/api/chart-alerts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!r.ok)throw Error(r.status===403?'Your account is read only.':'Could not save alert.');$('chart-alert-message').textContent='Alert armed. The next fresh quote establishes its starting side; a later crossing triggers once.';alertReadAt=0;loadAlerts(body.instrument);}catch(error){$('chart-alert-message').textContent=error.message;}finally{button.disabled=false;}
  };
  window.addEventListener('chart-records-change',e=>{if(e.detail.mode==='alert'){alertReadAt=0;loadAlerts(alertMarket);}});
  return {changed,alertAt};
})();
