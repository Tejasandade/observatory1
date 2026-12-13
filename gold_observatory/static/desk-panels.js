"use strict";
// One modeless terminal panel keeps the price chart usable. Existing sections
// keep their IDs and event handlers; no duplicate forms or write endpoints.
window.DeskPanels=(()=>{
 const $=id=>document.getElementById(id),inbox=SignalInbox.create();
 let view=null,replay=null,tab='auto',opener=null,moving=null;
 const dialog=document.createElement('dialog');dialog.id='desk-inbox-dialog';dialog.className='desk-dialog';dialog.setAttribute('aria-labelledby','desk-panel-title');
 dialog.innerHTML=`<div class="desk-panel-heading"><div><span id="desk-panel-scope" class="eyebrow">LIVE WORKSPACE</span><h2 id="desk-panel-title">Entry assistant</h2></div><button id="desk-panel-close" aria-label="Close panel">×</button></div><nav class="desk-panel-tabs" aria-label="Information panels"><button data-desk-tab="auto">Entry</button><button data-desk-tab="client">My levels</button><button data-desk-tab="paper">Paper trades</button><button data-desk-tab="conditions" hidden>Replay conditions</button></nav><p id="desk-panel-note" class="footnote"></p><div id="desk-panel-auto"></div><div id="desk-panel-client" hidden></div><div id="desk-panel-paper" hidden><div id="desk-paper-current"></div><details id="desk-legacy-paper"><summary>Archived engine · separate legacy plans & history</summary></details></div><div id="desk-panel-conditions" hidden></div>`;
 document.body.append(dialog);
 const outlook=document.createElement('section');outlook.id='desk-shared-outlook';$('desk-panel-note').after(outlook);window.DecisionOutlook?.mount(outlook,()=>view?.instrument);
 ChartPopovers.register({element:dialog,visible:()=>dialog.open,triggers:()=>[$('desk-entry-icon'),$('desk-paper-icon'),$('replay-conditions'),document.querySelector('.desk-nav a[href="#autonomous-assistant"]'),document.querySelector('.desk-nav a[href="#entry-assistant"]')],close});
 for(const [id,target] of [['autonomous-assistant','desk-panel-auto'],['entry-assistant','desk-panel-client'],['paper-desk','desk-legacy-paper']])$(target).append($(id));
 const frames=$('autonomous-frames'),fold=document.createElement('details');fold.className='desk-frame-details';fold.innerHTML='<summary>All timeframe checks</summary>';frames.before(fold);fold.append(frames);
 const launches=document.createElement('div');launches.className='desk-launches';
 launches.innerHTML=`<button id="desk-entry-icon" aria-label="Open entry assistant" title="Entry assistant · new setup updates"><span aria-hidden="true">⌁</span> Entry <b hidden aria-live="polite"></b></button><button id="desk-paper-icon" aria-label="Open paper signals" title="Paper signals · new paper updates"><span aria-hidden="true">▤</span> Paper <b hidden aria-live="polite"></b></button>`;
 $('maximize-main').before(launches);
 const conditions=document.createElement('button');conditions.id='replay-conditions';conditions.textContent='Conditions';conditions.onclick=()=>open('conditions');$('replay-speed').after(conditions);
 function badge(id,category){if(category==='paper'&&window.SignalCenter?.ownsPaper)return;const n=inbox.count(view?.instrument,category),b=$(id).querySelector('b');b.hidden=!n;b.textContent=n>99?'99+':n;$(id).setAttribute('aria-label',`Open ${category==='entry'?'entry assistant':'paper signals'}${n?' · '+n+' unread updates':''}`);}
 function read(){if(!view||replay)return;if(tab==='auto'||tab==='client')inbox.read(view.instrument,'entry');if(tab==='paper')inbox.read(view.instrument,'paper');badges();}
 function badges(){badge('desk-entry-icon','entry');badge('desk-paper-icon','paper');}
 function select(next){tab=replay?'conditions':next;
  for(const k of ['auto','client','paper','conditions']){const b=dialog.querySelector(`[data-desk-tab="${k}"]`);b.hidden=k==='conditions'&&!replay;b.disabled=!!replay&&k!=='conditions';b.setAttribute('aria-pressed',String(k===tab));$('desk-panel-'+k).hidden=k!==tab;}
  $('desk-panel-title').textContent={auto:'Chart setups & entry checks',client:'Client level watches',paper:'Legacy paper tools · separate engine',conditions:'Conditions at this candle'}[tab];
  $('desk-panel-scope').textContent=replay?'REPLAY · '+(view?.metadata?.symbol||'')+' · '+replay.report.timeframe:'LIVE · '+(view?.metadata?.symbol||'');
  $('desk-panel-note').textContent=replay?'This panel uses revealed candles only. Live signals continue separately; return to live to read their notifications.':'New setup stages and paper outcomes appear on the chart icons. These are experimental paper rules.';
  read();
 }
 function open(next='auto',source){opener=source||document.activeElement;select(next);if(!dialog.open){dialog.style.left='';dialog.style.top='';dialog.style.right='';dialog.show();}$('desk-panel-close').focus();}
 function close(restoreFocus=true){if(!dialog.open)return;dialog.close();if(restoreFocus)opener?.focus?.();}
 $('desk-panel-close').onclick=close;$('desk-entry-icon').onclick=e=>{if(window.ChartWorkspaceLayout?.openAnalysis)window.ChartWorkspaceLayout.openAnalysis(e.currentTarget);else open('auto',e.currentTarget);};$('desk-paper-icon').onclick=e=>open('paper',e.currentTarget);
 dialog.querySelector('.desk-panel-tabs').onclick=e=>{const k=e.target.closest('[data-desk-tab]')?.dataset.deskTab;if(k)select(k);};
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&dialog.open){e.preventDefault();close();}});
 // Opening an editor from a selected chart level uses the same compact panel.
 document.addEventListener('click',e=>{if(e.target.closest('#use-drawing-thesis')&&!replay&&!window.ChartActions)open('client',e.target);});
 function render(s){view=s;
  const auto=s.live?.autonomous?.items||[],theses=s.entry_assistant?.items||[];
  inbox.update(s.instrument,'entry',[...auto.map(x=>({id:'auto:'+x.id,stage:x.stage})),...theses.map(x=>({id:'thesis:'+x.id,stage:x.assessment?.stage,version:x.version}))]);
  const paper=[...auto.filter(x=>x.paper).map(x=>({...x,id:'auto:'+x.id})),...(s.paper?.items||[]).map(x=>({...x,id:'legacy:'+x.id}))];
  inbox.update(s.instrument,'paper',paper);if(dialog.open)read();else badges();
  if(dialog.open&&!replay)select(tab);
  const plans=auto.filter(x=>x.paper),html=plans.map(x=>`<article class="desk-paper-card"><div><b>${esc(x.side.toUpperCase())} · ${esc(x.timeframe)}</b><span class="badge">${esc(human(x.stage))}</span></div><p>${esc(x.reason)}</p><dl><div><dt>Paper entry</dt><dd>${num(x.paper.entry)}</dd></div><div><dt>Stop</dt><dd>${num(x.plan.stop)}</dd></div><div><dt>Target</dt><dd>${num(x.plan.target)}</dd></div><div><dt>Net R · cost scenario</dt><dd>${num(x.paper.net_r)}</dd></div></dl><button data-open-paper="${esc(x.id)}">Open setup & evidence</button></article>`).join('');
  $('desk-paper-current').innerHTML=html||'<p class="desk-empty">No active independent paper position. Paper admission needs a confirmed setup, fresh quotes and configured costs.</p>';
 }
 $('desk-paper-current').onclick=e=>{const id=e.target.closest('[data-open-paper]')?.dataset.openPaper;if(!id)return;select('auto');const button=[...$('autonomous-items').querySelectorAll('[data-auto-evidence]')].find(b=>b.closest('article').querySelector('[data-auto-chart]')?.dataset.autoChart===id);button?.click();};
 function renderConditions(){if(!replay)return;const {report,index,inspected,flow,flowNote}=replay,i=inspected==null?index:Math.min(index,inspected),b=report.bars[i],t=report.timeline[i]||{},o=t.feature?.observation||{},f=(flow?.bars||[]).find(x=>x.start_us===b.start_us),pressure=ChartTools.pressure(b),plan=t.plan;
  const facts=[['Prior contiguous candles',`${t.prior_bars??0}/20`],['Prior ATR 14',num(o.prior_atr14)],['Range / ATR',num(o.range_to_prior_atr)],['Relative volume',num(o.relative_volume20)],['Prior range high',num(o.prior_high20)],['Prior range low',num(o.prior_low20)],['Venue volume',num(b.volume,0)],['OHLC sell / buy estimate',`${num(pressure.down,0)} / ${num(pressure.up,0)}`],['Saved sell / buy',f?`${num(f.sell,0)} / ${num(f.buy,0)}`:'Unavailable'],['Saved unknown side',f?num(f.unknown,0):'Unavailable']];
  $('desk-panel-conditions').innerHTML=`<div class="desk-candle-time">${esc(utc(b.end_us))}${i<index?' · selected past close':' · latest revealed close'}</div><article class="desk-rule-state"><small>${esc(human(t.context||'warming_up'))}</small><h3>${esc(human(t.stage||'warming_up'))}</h3><p>${esc(t.reason||'Waiting for a saved close.')}</p></article><div class="desk-patterns">${(t.feature?.interpretation.patterns||[]).map(p=>`<span>${esc(human(p))}</span>`).join('')||'No descriptive pattern at this close'}</div>${plan?`<p class="desk-plan">Next-open candidate · stop ${num(plan.stop)} · target ${num(plan.target)}${plan.trigger!=null?' · trigger '+num(plan.trigger):''}</p>`:''}<dl class="desk-facts">${facts.map(([k,v])=>`<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl><details><summary>Replay data & references</summary><p>${esc(flowNote)}</p><p>Your current annotations are copied as manual references. They are not an archive of levels known at this date. Replay edits do not change live levels.</p><p>Conditions and FVGs are recalculated from final saved candles, using revealed closes. OHLC pressure is a close-location estimate, not aggressor volume. Quotes, intrabar paths and original historical notifications are not reproduced.</p><p>${esc(report.basis)}</p></details>`;
 }
 window.addEventListener('replay-session-change',e=>{replay=e.detail&&!e.detail.ended?e.detail:null;if(replay)renderConditions();if(dialog.open)select(replay?'conditions':'auto');});
 const head=dialog.querySelector('.desk-panel-heading');
 head.addEventListener('pointerdown',e=>{if(e.target.closest('button')||e.button!==0)return;const r=dialog.getBoundingClientRect();moving={id:e.pointerId,x:e.clientX-r.left,y:e.clientY-r.top};head.setPointerCapture(e.pointerId);e.preventDefault();});
 head.addEventListener('pointermove',e=>{if(moving?.id!==e.pointerId)return;dialog.style.left=Math.max(6,Math.min(innerWidth-dialog.offsetWidth-6,e.clientX-moving.x))+'px';dialog.style.top=Math.max(6,Math.min(innerHeight-dialog.offsetHeight-6,e.clientY-moving.y))+'px';dialog.style.right='auto';});
 const release=()=>{moving=null;};head.addEventListener('pointerup',release);head.addEventListener('pointercancel',release);head.addEventListener('lostpointercapture',release);
 window.addEventListener('resize',()=>{dialog.style.left='';dialog.style.top='';dialog.style.right='';});
 const destinations={'#autonomous-assistant':'auto','#entry-assistant':'client','#autonomous-history':'auto','#paper-desk':'paper'};const route=()=>{const target=destinations[location.hash];if(target){open(target);if(location.hash==='#autonomous-history')$('autonomous-history').open=true;}};window.addEventListener('hashchange',route);route();
 return {open,close,render};
})();
