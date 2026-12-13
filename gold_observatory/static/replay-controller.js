"use strict";
// Replay owns only the chart presentation and local paper tickets. Live capture
// and account watches continue; no drawing/order/thesis write API is used here.
window.ReplayController=(()=>{
 function create(options){
 const nodes=new Map(),scope=options.scope||"",panel=options.panel,ChartDesk=options.desk;
 const adopt=node=>{for(const el of [node,...node.querySelectorAll("[id]")])if(el.id){const id=el.id;nodes.set(id,el);el.classList.add(id);if(scope)el.id=scope+"-"+id;}return node;};
 const num=(v,p=2)=>Number.isFinite(v)?v.toLocaleString("en-US",{maximumFractionDigits:p}):"—",utc=t=>window.ChartClock?.format?.(t)||new Date(t/1000).toISOString();
 let disposed=false,fetchController=null;
 const $=id=>nodes.get(id)||(id==='chart'?options.element:id==='workspace'?panel:document.getElementById(id)),native=['1m','5m','15m','1h','4h','1d'];
 let view=null,report=null,lastExport=null,index=0,initial=20,timer=null,serial=0,picking=false,loading=false,manual=[],pending=null,ticket=null,closing=false,drag=null,disabled=[],lastNote='',liveSettingsKey='',recordedFlow=null,flowNote='',metadata=null,inspected=null;
 const toolbar=options.toolbar;
 const launch=document.createElement('button');launch.id='start-chart-replay';launch.className='replay-launch';launch.textContent='↶ Replay';launch.title='Replay saved candles on this chart';adopt(launch);options.before.before(launch);
 const dialog=document.createElement('dialog');dialog.id='replay-launch-dialog';dialog.className='replay-dialog';
 dialog.innerHTML=`<div class="replay-dialog-head"><div><span class="eyebrow">BAR REPLAY</span><h2>Choose a replay start</h2></div><button type="button" id="replay-dialog-close" aria-label="Close replay settings">×</button></div><p id="replay-current-market"></p><div class="replay-start-choices"><button id="replay-pick" type="button"><b>⌖ Pick a candle</b><small>Choose your starting point on the chart</small></button><button id="replay-recent" type="button"><b>↶ Recent session</b><small>Start about 100 closes back</small></button></div><p id="replay-unsupported" hidden>Replay supports saved 1m, 5m, 15m, 1h, 4h and 1d candles. <button id="replay-native" type="button">Switch to 5m</button></p><p id="replay-scenario-preview" class="replay-scenario"></p>
 <details id="replay-advanced"><summary>Costs, date & rule settings <span>Optional</span></summary><form id="replay-form" class="replay-form"><input type="hidden" name="instrument" id="replay-market"><input type="hidden" name="timeframe"><label>Jump to a date · UTC<input name="before" type="datetime-local"></label><label>Session length<select name="limit"><option value="150">150 candles</option><option value="300">300 candles</option><option value="600" selected>600 candles</option></select></label><label>Additional round-trip cost<input name="costs" type="number" min="0" step="any" value="0" required></label><label>Assumed spread<input name="spread" type="number" min="0" step="any" value="0" required></label><label>Slippage per fill<input name="slippage" type="number" min="0" step="any" value="0" required></label><label>Price tick · from market<input name="tick_size" type="number" min="0.00000001" step="any" required></label><label>Minimum net R:R<input name="minimum_rr" type="number" min="0.5" max="10" step="0.1" value="1.5" required></label><label>Rule source<select name="thesis" id="replay-thesis"><option value="">Independent entry rules</option></select></label><button type="submit" class="primary">Start at this date</button><small>Costs use price units. Saved settings are assumptions, not verified fills.</small></form></details><p id="replay-launch-message" role="status"></p>`;
 adopt(dialog);document.body.append(dialog);
 const picker=document.createElement('div');picker.className='replay-pick-banner';picker.hidden=true;picker.innerHTML='<span>⌖ Click the candle where you want to start replay</span><button id="replay-cancel-pick" type="button">Cancel</button>';adopt(picker);options.body.before(picker);
 const dock=document.createElement('div');dock.id='replay-session';dock.hidden=true;dock.className='chart-replay-dock';
 dock.innerHTML=`<div class="replay-dock-top"><span class="replay-mode-pill">REPLAY</span><button id="replay-reset" title="Restart and clear paper trades" aria-label="Restart replay">↶</button><button id="replay-play" aria-label="Play replay">▶ Play</button><button id="replay-step" title="Reveal one more closed candle · Right arrow">▸│ Next candle</button><select id="replay-speed" aria-label="Replay speed"><option value="1200">1×</option><option value="400">3×</option><option value="100">10×</option></select><strong id="replay-clock"></strong><button id="replay-buy" class="paper-buy">Buy</button><button id="replay-sell" class="paper-sell">Sell</button><button id="replay-exit">Back to live ↗</button></div><div class="replay-dock-bottom"><input id="replay-progress" type="range" min="0" max="600" value="20" aria-label="Revealed replay candle" title="Rewinding clears manual paper trades"><button id="replay-cost-chip" title="Change costs for the next session"></button><a href="#replay-workspace" id="replay-review-link">Results ↗</a></div><p id="replay-message" role="status"></p>`;
 adopt(dock);options.footer.before(dock);
 const order=document.createElement('aside');order.id='replay-ticket';order.className='replay-ticket';order.hidden=true;
 order.innerHTML=`<div class="ticket-heading"><div><span class="eyebrow">PAPER TICKET</span><h3 id="replay-ticket-title"></h3></div><button id="replay-ticket-close" aria-label="Close paper ticket">×</button></div><p id="replay-ticket-state"></p><label>Entry type<select id="replay-order-type"><option value="market">Market · next open</option><option value="limit">Limit · price touch</option></select></label><div id="replay-ticket-prices"></div><p id="replay-ticket-rr"></p><button id="replay-place" class="primary">Place paper order</button><button id="replay-close" hidden>Close at next close</button><button id="replay-cancel-order" hidden>Cancel pending order</button><small>Drag the chart lines. Drag Entry to make a limit order. Prices snap to the market tick. Paper simulation only.</small><p id="replay-manual-note" role="status"></p>`;
 adopt(order);options.body.before(order);
 const handles=document.createElement('div');handles.id='replay-order-handles';handles.hidden=true;handles.innerHTML=['entry','stop','target'].map(k=>`<button type="button" role="slider" tabindex="0" data-order-level="${k}" aria-label="Paper ${k} price" aria-valuemin="0" aria-valuemax="100000000" title="Drag to adjust ${k}; arrow keys move one tick"></button>`).join('');adopt(handles);$('chart').append(handles);
 const form=$('replay-form'),surface=()=>ChartDesk.replay.surface(),active=()=>!!report;
 function stop(){clearInterval(timer);timer=null;$('replay-play').textContent='▶ Play';$('replay-play').setAttribute('aria-label','Play replay');}
 function publish(ended=false){const detail=report?{report,index,manual,initial,ended,inspected,flow:ReplayContext.flow(recordedFlow,report.bars.slice(0,index+1)),flowNote}:null;if(options.publish)options.publish(detail);else window.dispatchEvent(new CustomEvent('replay-session-change',{detail}));}
 function cancelPick(){picking=false;picker.hidden=true;panel.classList.remove('replay-picking');ChartDesk.replay.cancelPick();}
 function scenario(s){return `${s.costs===0&&s.spread===0&&s.slippage===0?'Zero-cost practice':'Cost scenario'} · cost ${num(s.costs)} · spread ${num(s.spread)} · slip ${num(s.slippage)} / fill`;}
 function settings(){const raw=Object.fromEntries(new FormData(form));return {...raw,...Object.fromEntries(['limit','costs','spread','slippage','tick_size','minimum_rr'].map(k=>[k,Number(raw[k])]))};}
 function configure(){
  if(!view)return;const f=form.elements;f.instrument.value=view.instrument;f.timeframe.value=view.timeframe;
  const key=view.instrument;if(liveSettingsKey!==key){liveSettingsKey=key;let saved={};try{saved=JSON.parse(localStorage.getItem('candlex-replay-settings-v1')||'{}')[key]||{};}catch{}
   const profile=view.live?.autonomous?.cost_profile,q=view.live?.quote,now=(Date.now()+(options.offset?.()||(typeof serverOffset==='number'?serverOffset:0)))*1000,fresh=q&&now-q.event_us>=0&&now-q.event_us<15e6;
   const defaults={costs:profile?.allowance??0,spread:fresh?Math.max(0,q.ask-q.bid):0,slippage:0,tick_size:Number(view.product?.tick_size)||Number(view.metadata?.tick_size)||.01,minimum_rr:profile?.minimum_rr??1.5,limit:600};
   for(const [k,v] of Object.entries(defaults))f[k].value=Number.isFinite(Number(saved[k]))&&Number(saved[k])>=0?saved[k]:v;
  }
  const chosen=f.thesis.value;f.thesis.replaceChildren(new Option('Independent entry rules',''),...(view.entry_assistant?.items||[]).filter(t=>t.timeframe===view.timeframe).map(t=>new Option(t.label,t.id)));f.thesis.value=chosen;
  $('replay-current-market').textContent=`${view.metadata.symbol} · ${view.timeframe} · ${scope?"this chart":"the main chart"}`;
  const supported=native.includes(view.timeframe);$('replay-unsupported').hidden=supported;$('replay-pick').disabled=loading||!supported;$('replay-recent').disabled=loading||!supported;
  $('replay-scenario-preview').textContent=scenario(settings())+'. Tick size is filled automatically; open Costs, date & rule settings to edit assumptions.';
 }
 function open(){if(!view)return;configure();$('replay-launch-message').textContent=active()?'Changing settings starts a new session and clears its paper trades.':'';dialog.showModal();}
 launch.onclick=open;$('replay-dialog-close').onclick=()=>dialog.close();dialog.addEventListener('click',e=>{if(e.target===dialog)dialog.close();});
 form.addEventListener('input',()=>{$('replay-scenario-preview').textContent=scenario(settings());});
 $('replay-native').onclick=async()=>{dialog.close();await options.setFrame('5m');open();};
 $('replay-pick').onclick=()=>{dialog.close();if(active())exit();picking=true;picker.hidden=false;panel.classList.add('replay-picking');if(!scope)$('workspace').scrollIntoView({behavior:'smooth'});ChartDesk.replay.pick(t=>{cancelPick();load(t);});};
 $('replay-cancel-pick').onclick=cancelPick;
 $('replay-recent').onclick=()=>{const bars=view.candles,start=bars[Math.max(0,bars.length-101)]?.start_us;load(start);};
 form.onsubmit=e=>{e.preventDefault();const t=Date.parse(form.elements.before.value+'Z');if(!Number.isFinite(t)){$('replay-launch-message').textContent='Choose a date, or use Pick a candle.';return;}load(t*1000);};
 async function load(start){
  if(disposed||loading||!view||!form.reportValidity())return;const id=++serial,s=settings(),snapshot=view;
  if(!native.includes(snapshot.timeframe))return;loading=true;fetchController?.abort();fetchController=new AbortController();const request=fetchController,timeout=setTimeout(()=>request.abort(),30000);stop();$('replay-launch-message').textContent='Reading your saved candles…';launch.disabled=true;$('replay-recent').disabled=$('replay-pick').disabled=true;
  const duration=parseInt(s.timeframe)*({m:60,h:3600,d:86400}[s.timeframe.at(-1)])*1e6,now=Math.min(Date.now()*1000,snapshot.server_us||Date.now()*1000);
  const contextBars=Math.min(120,Math.max(21,Math.floor(s.limit*.3)));
  const before=Math.min(now,start?start+(s.limit-contextBars)*duration:now),t=snapshot.entry_assistant?.items?.find(t=>t.id===s.thesis);
  const data={...s,before,thesis:t?Object.fromEntries(['instrument','label','side','horizon','timeframe','lower','upper','invalidation','target','minimum_rr','cost_allowance','watch_hours','notes','drawing_id'].map(k=>[k,t[k]])):null};
  try{const r=await fetch('/api/replay',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data),signal:request.signal}),p=await r.json();if(!r.ok)throw Error(typeof p.detail==='string'?p.detail:'Check the cost settings and saved-history date.');if(disposed||id!==serial)return;if(!p.bars.length)throw Error('No saved candles near that date. Try a more recent candle.');
   const match=start?p.bars.findIndex(b=>b.start_us>=start):-1;if(start&&match<0)throw Error('That candle is outside the saved replay window. Try a more recent start.');
   let receipts=null,note='Saved aggressor splits are unavailable for this source.';
   if(p.instrument.startsWith('delta:')){
    $('replay-launch-message').textContent='Reading recorded buy/sell executions…';
    try{const query=new URLSearchParams({instrument:p.instrument,timeframe:p.timeframe,start:p.bars[0].start_us,end:p.bars.at(-1).end_us,limit:p.bars.length});const response=await fetch('/api/replay-flow?'+query,{signal:request.signal});if(!response.ok)throw Error('Saved splits could not be loaded');receipts=await response.json();note=receipts.bars.length?'Final saved buy/sell executions · gaps remain unavailable.':'No saved buy/sell executions in this window. OHLC pressure estimates are available.';}
    catch{note='Saved splits could not be loaded. Venue volume and OHLC pressure remain available; reopen replay to retry.';}
   }
   if(disposed||id!==serial)return;if(view.instrument!==snapshot.instrument||view.timeframe!==snapshot.timeframe)throw Error('Market changed while replay was loading. Start again on your selected chart.');if(active())exit(false);library?.reset();report=p;recordedFlow=receipts;flowNote=note;metadata={...snapshot.metadata};inspected=null;index=match>=0?match:Math.min(20,p.bars.length-1);initial=index;manual=[];pending=null;ticket=null;closing=false;lastNote='';dialog.close();cancelPick();
   try{const all=JSON.parse(localStorage.getItem('candlex-replay-settings-v1')||'{}');all[s.instrument]=Object.fromEntries(['costs','spread','slippage','tick_size','minimum_rr','limit'].map(k=>[k,s[k]]));localStorage.setItem('candlex-replay-settings-v1',JSON.stringify(all));}catch{}
   disabled=[...options.disable()].map(el=>[el,el.disabled]);disabled.forEach(([el])=>el.disabled=true);
   panel.classList.add('pane-replay-mode');if(!scope)document.body.classList.add('replay-mode');dock.hidden=false;launch.textContent='↶ New replay';$('replay-progress').max=p.bars.length-1;
   ChartDesk.replay.start(chartData(),{paint:paintOrder,scale:orderScale,inspect:t=>{const i=report.bars.findIndex(b=>b.start_us===t);if(i<0||i>index)return;inspected=i;publish();if(!scope)window.DeskPanels?.open('conditions');}});paint();if(!scope)$('workspace').scrollIntoView({behavior:'smooth'});
  }catch(e){if(!disposed&&id===serial){$('replay-launch-message').textContent=e.message;dialog.showModal();}}finally{clearTimeout(timeout);loading=false;launch.disabled=false;$('replay-recent').disabled=$('replay-pick').disabled=!native.includes(view?.timeframe);}
 }
 function chartData(){return ReplayContext.snapshot(report,index,metadata,recordedFlow);}
 function paint(){
  if(!active())return;const b=report.bars[index];ChartDesk.replay.update(chartData());$('replay-progress').value=index;$('replay-clock').textContent=utc(b.end_us);
  $('replay-message').textContent=lastNote||`${index+1}/${report.bars.length} closes · future candles hidden${report.gaps?' · '+report.gaps+' gaps':''} · Paper only`;
  $('replay-cost-chip').textContent=scenario(report.settings);if(!scope)$('chart-live-quote').textContent=`Replay close ${num(b.close)} · ${report.timeframe}`;if(!scope)$('chart-live-quote').classList.remove('down');
  if(!scope)$('chart-live-status').textContent='REPLAY · '+(report.bars.length-index-1)+' unrevealed closes · Live capture continues in the background';
  $('replay-step').disabled=index>=report.bars.length-1;$('replay-buy').disabled=$('replay-sell').disabled=!!pending||manual.some(t=>t.outcome==='open')||index>=report.bars.length-1;
  ticketView();publish();
 }
 function step(draw=true){
  if(!active()||index>=report.bars.length-1){stop();return;}index++;inspected=null;const b=report.bars[index];let filled=null;
  if(pending){try{if(report.bars[index-1].end_us!==b.start_us)throw Error('Missing interval: pending paper order cancelled.');filled=ReplayMath.fillOrder(pending,b,report.settings);if(filled){manual.push(filled.trade);pending=null;lastNote='Paper entry filled at '+num(filled.trade.entry);}}catch(e){lastNote=e.message;pending=null;}}
  for(const t of manual)if(t===filled?.trade)ReplayMath.advanceFill(filled,b,report.settings);else ReplayMath.advance(t,b,report.settings,closing);
  const latest=manual.at(-1);if(latest&&latest.outcome!=='open'&&latest.exit_us===b.end_us)lastNote=`Paper ${latest.outcome.replaceAll('_',' ')}${Number.isFinite(latest.net_r)?' · '+num(latest.net_r)+'R net':''}`;
  closing=false;ticket=null;if(draw){paint();surface().chart.timeScale().scrollToRealTime();}if(index>=report.bars.length-1)stop();
 }
 function play(){if(timer){stop();return;}if(index>=report.bars.length-1)return;timer=setInterval(step,Number($('replay-speed').value));$('replay-play').textContent='Ⅱ Pause';$('replay-play').setAttribute('aria-label','Pause replay');}
 $('replay-step').onclick=step;$('replay-play').onclick=play;$('replay-speed').onchange=()=>{if(timer){stop();play();}};
 function rewind(to){stop();index=to;inspected=null;manual=[];pending=null;ticket=null;closing=false;lastNote='Rewound · paper trades cleared';paint();ChartDesk.latest();}
 $('replay-reset').onclick=()=>rewind(initial);$('replay-progress').oninput=()=>{stop();const to=Number($('replay-progress').value);if(to<index)rewind(to);else{while(index<to)step(false);paint();}};
 function exit(clear=true){stop();cancelPick();if(clear){serial++;fetchController?.abort();}if(!active())return;lastExport=exportSession();publish(true);ChartDesk.replay.exit();report=null;disabled.forEach(([el,was])=>el.disabled=was);disabled=[];panel.classList.remove('pane-replay-mode');if(!scope)document.body.classList.remove('replay-mode');panel.classList.remove('replay-ticket-open');dock.hidden=true;order.hidden=true;handles.hidden=true;launch.textContent='↶ Replay';options.restore?.();}
 $('replay-exit').onclick=()=>exit();$('replay-cost-chip').onclick=open;
 function newTicket(side){stop();if(pending||manual.some(t=>t.outcome==='open'))return;ticket=ReplayMath.draft(side,report.bars.slice(0,index+1),report.settings.tick_size);closing=false;lastNote='Drag stop and target, then place the paper order';ticketView();surface().dirty();if(!scope)$('workspace').scrollIntoView({behavior:'smooth'});}
 $('replay-buy').onclick=()=>newTicket('long');$('replay-sell').onclick=()=>newTicket('short');
 function orderModel(){return ticket||pending||manual.findLast(t=>t.outcome==='open')&&(()=>{const t=manual.findLast(t=>t.outcome==='open');return {side:t.side,type:'filled',entry:t.entry,stop:t.plan.stop,target:t.plan.target};})();}
 function ticketView(){const model=orderModel();order.hidden=!model;handles.hidden=!model;panel.classList.toggle('replay-ticket-open',!!model);if(!model)return;
  $('replay-ticket-close').hidden=!ticket;$('replay-ticket-title').textContent=model.side==='long'?'Buy · '+report.instrument.split(':').at(-1):'Sell · '+report.instrument.split(':').at(-1);
  $('replay-ticket-state').textContent=ticket?'Drag to plan your paper trade':pending?'Pending · '+(pending.type==='limit'?'waiting for a price touch':'next revealed open'):closing?'Exit queued for the next close':'Open paper position';
  $('replay-order-type').value=model.type==='filled'?'market':model.type;$('replay-order-type').disabled=!ticket;$('replay-order-type').parentElement.hidden=model.type==='filled';
  $('replay-ticket-prices').innerHTML=['entry','stop','target'].map(k=>`<div><span>${k==='entry'?(model.type==='market'?'Entry estimate':model.type==='filled'?'Filled entry':'Limit entry'):k==='stop'?'Stop loss':'Take profit'}</span><strong>${num(model[k],precision())}</strong></div>`).join('');
  const d=model.side==='long'?1:-1,s=report.settings,b=report.bars[index],offset=model.type==='market'?(b.price_basis==='broker_bid'?(d===1?s.spread:0):d*s.spread/2):0,entry=model.entry+(model.type==='market'?offset+d*s.slippage:0),risk=d*(entry-model.stop),reward=d*(model.target-entry)-s.slippage,rr=(reward-s.costs)/(risk+s.costs);
  $('replay-ticket-rr').textContent=ReplayMath.validOrder(model)&&risk>0&&reward>0?`${model.type==='filled'?'':'Est. '}${num(rr)}R with costs · risk ${num(risk)} price units`:'Move stop and target farther from entry to allow for costs';
  $('replay-place').hidden=!ticket;$('replay-place').disabled=!ticket||!ReplayMath.validOrder(ticket);$('replay-place').textContent='Place paper '+(model.side==='long'?'buy':'sell');
  $('replay-close').hidden=model.type!=='filled';$('replay-close').disabled=closing;$('replay-cancel-order').hidden=!pending;$('replay-manual-note').textContent=lastNote;
  positionHandles();
 }
 $('replay-order-type').onchange=()=>{if(ticket){ticket.type=$('replay-order-type').value;ticketView();surface().dirty();}};
 $('replay-place').onclick=()=>{if(!ticket||!ReplayMath.validOrder(ticket))return;pending={...ticket};ticket=null;lastNote=pending.type==='limit'?'Paper limit waiting for a future price touch':'Paper entry queued for the next open';paint();};
 $('replay-cancel-order').onclick=()=>{pending=null;ticket=null;lastNote='Pending paper order cancelled';paint();};
 $('replay-ticket-close').onclick=()=>{if(ticket){ticket=null;lastNote='Draft dismissed';paint();}else{order.hidden=true;}};
 $('replay-close').onclick=()=>{closing=true;lastNote='Exit at next revealed close; stop/target checks take precedence';ticketView();};
 function precision(){return Math.min(8,(String(report?.settings.tick_size||.01).split('.')[1]||'').length);}
 function adjust(k,price){if(!ticket||!Number.isFinite(price)||price<=0)return;const tick=report.settings.tick_size,next=Number((Math.round(price/tick)*tick).toFixed(8));if(k==='entry'){const delta=next-ticket.entry;ticket.stop+=delta;ticket.target+=delta;ticket.type='limit';}ticket[k]=next;ticketView();surface().dirty();}
 function positionHandles(){const model=orderModel();if(!model||!active())return;const api=surface(),pane=api.pane(),root=$('chart').getBoundingClientRect(),r=pane?.getBoundingClientRect();if(!r)return;
  const rows=[...handles.children].map(el=>({el,k:el.dataset.orderLevel,y:api.y(model[el.dataset.orderLevel])})).sort((a,b)=>a.y-b.y);let previous=-18;
  for(const row of rows){row.label=Math.max(14,row.y,previous+30);previous=row.label;}const overflow=previous-(r.height-14);if(overflow>0)for(const row of rows)row.label-=overflow;
  for(const {el,k,y,label} of rows){el.hidden=y==null||y<0||y>r.height;el.dataset.labelOffset=label-y;el.style.top=(r.top-root.top+label-13)+'px';el.style.right='76px';el.disabled=!ticket;el.setAttribute('aria-valuenow',model[k]);el.textContent=(k==='entry'?model.type==='market'?'↕ Entry ≈':'↕ Entry':k==='stop'?'↕ Stop':'↕ Target')+' '+num(model[k],precision());}
 }
 for(const el of handles.children){
  el.addEventListener('pointerdown',e=>{if(!ticket)return;e.preventDefault();e.stopPropagation();stop();const api=surface(),p=api.point(e);drag={id:e.pointerId,key:el.dataset.orderLevel,el,offset:p.y-api.y(ticket[el.dataset.orderLevel])};el.setPointerCapture(e.pointerId);api.chart.applyOptions({handleScroll:false,handleScale:false});});
  el.addEventListener('pointermove',e=>{if(drag?.id!==e.pointerId)return;e.preventDefault();e.stopPropagation();const p=surface().point(e);if(p)adjust(drag.key,surface().price(p.y-drag.offset));});
  const release=e=>{if(drag?.id!==e.pointerId)return;e.preventDefault();e.stopPropagation();if(el.hasPointerCapture(e.pointerId))el.releasePointerCapture(e.pointerId);drag=null;surface().chart.applyOptions({handleScroll:true,handleScale:true});};
  el.addEventListener('pointerup',release);el.addEventListener('pointercancel',release);el.addEventListener('lostpointercapture',()=>{drag=null;if(active())surface().chart.applyOptions({handleScroll:true,handleScale:true});});
  el.addEventListener('keydown',e=>{if(!ticket||!['ArrowUp','ArrowDown','ArrowRight','ArrowLeft'].includes(e.key))return;e.preventDefault();e.stopPropagation();const sign=['ArrowUp','ArrowRight'].includes(e.key)?1:-1;adjust(el.dataset.orderLevel,ticket[el.dataset.orderLevel]+sign*report.settings.tick_size*(e.shiftKey?10:1));});
 }
 function orderScale(){const m=orderModel();return m?{min:Math.min(m.entry,m.stop,m.target),max:Math.max(m.entry,m.stop,m.target)}:null;}
 function paintOrder(ctx,w,h){const m=orderModel();if(!m)return;const api=surface(),palette=ChartAppearance.palette(),x=Math.max(0,(api.x(report.bars[index].start_us)||w-280)-60),entry=api.y(m.entry),stopY=api.y(m.stop),targetY=api.y(m.target);if([entry,stopY,targetY].some(y=>y==null))return;
  ctx.save();ctx.fillStyle=palette.red+'14';ctx.fillRect(x,Math.min(entry,stopY),w-x,Math.abs(entry-stopY));ctx.fillStyle=palette.green+'14';ctx.fillRect(x,Math.min(entry,targetY),w-x,Math.abs(entry-targetY));ctx.lineWidth=1.5;ctx.setLineDash([5,4]);
  for(const [y,c] of [[entry,palette.blue],[stopY,palette.red],[targetY,palette.green]]){ctx.strokeStyle=c;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(w,y);ctx.stroke();}ctx.restore();positionHandles();
  ctx.save();ctx.setLineDash([]);ctx.lineWidth=1;for(const el of handles.children){const k=el.dataset.orderLevel,y=api.y(m[k]),offset=Number(el.dataset.labelOffset);if(el.hidden||!offset)continue;ctx.strokeStyle=k==='stop'?palette.red:k==='target'?palette.green:palette.blue;ctx.beginPath();ctx.moveTo(w-215,y);ctx.lineTo(w-200,y+offset);ctx.lineTo(w-185,y+offset);ctx.stroke();}ctx.restore();
 }
 const keyboard=e=>{if(window.ChartFocus&&window.ChartFocus!==options.element)return;if(e.key==='Escape'&&picking)cancelPick();if(!active()||e.target.closest('input,select,textarea,button,summary,[contenteditable=true]'))return;if(e.code==='Space'){e.preventDefault();play();}if(e.key==='ArrowRight'){e.preventDefault();step();}};document.addEventListener('keydown',keyboard);
 const appearance=()=>{if(active())surface().dirty();},clock=()=>{if(active())paint();};window.addEventListener('chart-appearance-change',appearance);window.addEventListener('chart-clock-change',clock);
 function observe(s){if(active()&&s&&(s.instrument!==view?.instrument||s.timeframe!==view?.timeframe))exit();view=s;if(active())return;if(dialog.open)configure();}
 function checkpoint(){return report?{input:report.settings,checksum:report.checksum,state:{index,manual:structuredClone(manual),pending:structuredClone(pending),ticket:structuredClone(ticket),annotations:ChartDesk.replay.annotations()}}:null;}
 async function resume(item){
  if(disposed||loading)throw Error('Wait for the current replay load.');const p=item.payload.report,s=item.payload.state;
  if(!p?.bars?.length||!Number.isInteger(s.index)||s.index<0||s.index>=p.bars.length)throw Error('Saved replay state is incomplete.');
  stop();if(active())exit();
  if(view?.instrument!==p.instrument||view?.timeframe!==p.timeframe){if(options.openMarket)await options.openMarket(p.instrument,p.timeframe);else throw Error('Select '+p.instrument+' · '+p.timeframe+' before resuming this study.');}
  if(view?.instrument!==p.instrument||view?.timeframe!==p.timeframe)throw Error('Wait for this chart to finish changing market.');
  report=structuredClone(p);metadata={...view.metadata};index=s.index;initial=index;manual=structuredClone(s.manual||[]);pending=structuredClone(s.pending||null);ticket=structuredClone(s.ticket||null);closing=false;inspected=null;recordedFlow=null;flowNote='Frozen OHLC session. Buy/sell splits are read again from the current saved receipt archive.';
  disabled=[...options.disable()].map(el=>[el,el.disabled]);disabled.forEach(([el])=>el.disabled=true);panel.classList.add('pane-replay-mode');if(!scope)document.body.classList.add('replay-mode');dock.hidden=false;launch.textContent='↶ New replay';$('replay-progress').max=p.bars.length-1;
  ChartDesk.replay.start(chartData(),{paint:paintOrder,scale:orderScale,inspect:t=>{const i=report.bars.findIndex(b=>b.start_us===t);if(i>=0&&i<=index){inspected=i;publish();}}});
  ChartDesk.replay.restoreAnnotations?.(s.annotations);paint();
  if(p.instrument.startsWith('delta:')){const token=serial;try{const query=new URLSearchParams({instrument:p.instrument,timeframe:p.timeframe,start:p.bars[0].start_us,end:p.bars.at(-1).end_us,limit:p.bars.length});const r=await fetch('/api/replay-flow?'+query,{signal:AbortSignal.timeout(15000)});if(r.ok&&active()&&token===serial){recordedFlow=await r.json();paint();}}catch{}}
 }
 const library=window.ReplayLibrary?.mount({dialog,dock,checkpoint,resume,active});
 function exportSession(){return report?{instrument:report.instrument,timeframe:report.timeframe,settings:report.settings,checksum:report.checksum,basis:report.basis,revealed_end_us:report.bars[index].end_us,rule_version:report.version,trades:ReplayMath.visibleTrades(report.trades,report.bars[index].end_us),manual:structuredClone(manual),annotations:ChartDesk.replay.annotations(),reference_basis:'Current chart annotations copied as manual references, not historical levels.'}:lastExport;}
  return {observe,open,active,exit,step,load,checkpoint,resume,destroy(){disposed=true;library?.destroy();exit();fetchController?.abort();document.removeEventListener('keydown',keyboard);window.removeEventListener('chart-appearance-change',appearance);window.removeEventListener('chart-clock-change',clock);for(const el of [launch,dialog,picker,dock,order,handles])el.remove();},backtest:()=>{if(!report)return;stop();while(index<report.bars.length-1)step(false);paint();ChartDesk.latest();},export:exportSession};
 }
 return {create};
})();
