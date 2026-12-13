"use strict";
window.AutonomousDesk=(()=>{
 let market='',view=null,history=[],cursor=null,request=0,profileDirty=false,historyLoaded=false,historyBusy=false,historyLoadedAt=0,historySummary=null;
 const outlook=document.createElement('section');outlook.id='autonomous-outlook';$('autonomous-items').before(outlook);window.DecisionOutlook?.mount(outlook,()=>market);
 const form=$('autonomous-cost-form');
 const titles={break_retest:'Range break + held retest',failed_break_reclaim:'Failed break + reclaim',directional_pullback:'Directional pullback'};
 function draw(items,paused){
  return items.map(x=>{if(window.TradeTicket)return TradeTicket.render(x,{paused});const p=x.plan,g=x.geometry,paper=x.paper;
   return `<article class="auto-card ${esc(x.side)}"><div class="section-heading"><h3>${esc(x.side.toUpperCase())} · ${esc(x.timeframe)} · ${esc(titles[x.family]||human(x.family))}</h3><span class="badge ${x.stage==='paper_active'&&!paused?'ok':''}">${paused?'PAUSED':esc(human(x.stage).toUpperCase())}</span></div><p>${esc(x.reason)}</p>${window.SignalPolicyDesk?.note(x.id)||''}<dl class="entry-numbers"><div><dt>${x.phase==='awaiting_retest'?'Frozen break boundary':'Later close must cross'}</dt><dd>${num(x.phase==='awaiting_retest'?x.boundary:p.trigger)}</dd></div><div><dt>Permitted quote entry band</dt><dd>${p.entry_low!=null?num(p.entry_low)+'–'+num(p.entry_high):'After retest confirmation'}</dd></div><div><dt>Structural stop / objective</dt><dd>${num(p.stop)} / ${num(p.target)}</dd></div><div><dt>${paper?'Paper entry':'Last assessed entry'} · gross / scenario net R:R</dt><dd>${num(paper?.entry??g?.entry)} · ${num(g?.gross_rr)} / ${num(g?.scenario_net_rr)}</dd></div></dl>${!paused&&x.live_preview?`<p class="auto-live-preview"><b>Live ${x.side==='long'?'ask':'bid'} preview ${num(x.live_preview.entry)}</b> · gross ${num(x.live_preview.gross_rr)}R / scenario net ${num(x.live_preview.scenario_net_rr)}R · Unconfirmed preview, not an entry.${x.developing?` Forming price ${x.developing.crosses_trigger?'crosses the confirmation price':'has not confirmed this setup'} · ${num(x.developing.remaining_s,0)}s to scheduled close.`:''}</p>`:''}<p class="footnote">${esc(x.target_rationale)} Stop buffer: ${num(x.parameters.buffer_atr*100,0)}% of the frozen prior ATR.</p><p class="footnote">${esc(x.horizon)} experiment · Created ${esc(utc(x.created_us))}${x.entry_deadline_us?' · Entry expires '+esc(utc(x.entry_deadline_us)):''}${paper?' · Holding deadline '+esc(utc(paper.hold_deadline_us)):''} · ${x.bars_waited}/6 confirmation bars.</p>${paper?`<p class="footnote">Observed MFE / MAE: ${num(paper.mfe)} / ${num(paper.mae)} USD. ${esc(paper.cost_profile.label)}: ${num(paper.additional_cost)} USD additional cost. Sampled quotes; no broker fills.</p>`:''}<div class="entry-actions"><button data-auto-chart="${esc(x.id)}">Show conditional levels</button><button data-auto-evidence="${esc(x.last_evidence_id||x.evidence_id)}">Decision evidence</button></div></article>`;
   }).join('');
 }
 function render(s){
  window.SignalPolicyDesk?.render(s);
  view=s;const d=s.live?.autonomous;if(!d)return;
  if(market!==s.instrument){market=s.instrument;profileDirty=false;history=[];cursor=null;request++;historyLoaded=false;historyBusy=false;historySummary=null;$('autonomous-evidence').hidden=true;renderHistory();if($('autonomous-history').open)loadHistory();}else if($('autonomous-history').open&&!historyBusy&&history.length<=40&&Date.now()-historyLoadedAt>30000){loadHistory();}
  const paused=(Date.now()+serverOffset)*1000-d.server_us>10e6,blocked=paused||d.status==='data_blocked';
  $('autonomous-status').textContent=paused?'UPDATES PAUSED':d.supported?human(d.status).toUpperCase():'CONTEXT SOURCE';
  $('autonomous-status').className=`badge ${blocked?'stale':d.supported?'ok':''}`;
  $('autonomous-basis').textContent=paused?'Live updates paused. Displayed plans need fresh evidence.':d.block_reason||d.message||d.basis;
  $('autonomous-controls').hidden=!d.supported;
  $('autonomous-frames').innerHTML=(d.frames||[]).map(f=>`<article><b>${esc(f.timeframe)}</b><strong>${esc(human(f.stage))}</strong><small>${esc(f.horizon)} · ${f.contiguous_prior_bars}/20 prior bars · close ${esc(utc(f.event_us))}</small><span>${esc(f.reason)}</span></article>`).join('');
  paintItems(d,blocked);
  const p=d.cost_profile;
  if(p&&!profileDirty&&document.activeElement?.form!==form){form.elements.allowance.value=p.allowance??'';form.elements.minimum_rr.value=p.minimum_rr;form.elements.paper_enabled.checked=p.paper_enabled;form.elements.label.value=p.label;}
  $('autonomous-cost-state').textContent=p?`${p.allowance==null?'Costs unknown · paper admission blocked':`Additional-cost scenario $${num(p.allowance)} · minimum ${num(p.minimum_rr)}R`} · Paper ${p.paper_enabled?'enabled':'off'}${p.version?' · profile v'+p.version:''}`:'';
  const stats=d.statistics;
  $('autonomous-stats').textContent=stats?`${Object.values(stats.counts).reduce((a,b)=>a+b,0)} recorded setups · ${stats.resolved_paper} resolved paper paths · ${stats.unknown_paper_paths} unknown paper paths · mean scenario net ${num(stats.mean_scenario_net_r)}R. Descriptive research counts; no validated edge.`:'';
  const scenarios=(d.items||[]).filter(x=>!x.paper).slice(0,3);
  $('prediction-scenarios').innerHTML=paused?'<li>Updates paused; conditional levels are retained history.</li>':scenarios.length?scenarios.map(x=>`<li><b>${esc(x.side.toUpperCase())} · ${esc(x.timeframe)}</b> ${x.phase==='awaiting_retest'?`A held retest of ${num(x.boundary)} is required`:`A later close through ${num(x.plan.trigger)} is required`}; quote and risk checks follow. Invalidation ${num(x.plan.stop)}, conditional objective ${num(x.plan.target)}. ${esc(human(x.stage))}.</li>`).join(''):(s.live?.analysis?.scenarios||['No current measurable scenario.']).slice(0,3).map(x=>`<li>${esc(x)}</li>`).join('');
  $('prediction-updated').textContent=`Conditional hypotheses updated ${utc(d.server_us)}. Model validation: no calibrated forecast or success probability.`;
 }
 function paintItems(d,blocked){
  const root=$('autonomous-items'),open=new Set([...root.querySelectorAll('article[data-setup]')].filter(a=>a.querySelector('details')?.open).map(a=>a.dataset.setup));
  root.innerHTML=d.supported?draw(d.items,blocked)||(blocked?'<p class="auto-empty">Live entry checks are paused until quote and feed verification recover.</p>':'<p class="auto-empty">Scanning independently. No active setup currently passes the rules. New watches appear after eligible closes; drawings and a client thesis are optional.</p>'):'<p class="auto-empty">Use XM demo gold, Delta BTC or Delta PAXG for independent entry experiments. Keep this feed as its own evidence source.</p>';
  root.querySelectorAll('article').forEach((a,i)=>{a.dataset.setup=d.items?.[i]?.id||'';if(open.has(a.dataset.setup)&&a.querySelector('details'))a.querySelector('details').open=true;});
 }
 window.addEventListener('candlex-signal-decisions',()=>{const d=view?.live?.autonomous;if(d&&$('autonomous-items').getClientRects().length){paintItems(d,(Date.now()+serverOffset)*1000-d.server_us>10e6||d.status==='data_blocked');window.ResearchDesk?.explanations(view);}});
 function renderHistory(){
  $('autonomous-history-items').innerHTML=history.map(x=>`<article><time>${esc(utc(x.updated_us))}</time><strong>${esc(x.side.toUpperCase())} · ${esc(x.timeframe)} · ${esc(titles[x.family]||x.family)} · ${esc(human(x.stage))}</strong><p>${esc(x.reason)}</p><small>SL ${num(x.plan.stop)} · objective ${num(x.plan.target)}${x.paper?` · Paper entry ${num(x.paper.entry)} · ${x.history_outcome==='resolved'||!x.history_outcome&&['stopped','target_reached','time_exit'].includes(x.stage)&&Number.isFinite(x.paper.net_r)?'gross '+num(x.paper.gross_r)+'R · cost-scenario net '+num(x.paper.net_r)+'R':x.stage==='paper_active'?'Open paper path':'Outcome unknown — tracking interrupted or incomplete'} · MFE / MAE ${num(x.paper.mfe)} / ${num(x.paper.mae)} USD`:''}</small><button data-auto-evidence="${esc(x.last_evidence_id||x.evidence_id)}">Decision evidence</button><button data-auto-trace="${esc(x.id)}">Lifecycle</button></article>`).join('')||(historyLoaded?'<p>'+($('autonomous-history-scope').value==='paper'?'No recorded paper admissions for this market yet. Rejected and unfilled setups are available under All finished setups.':'No finished independent setups in this market yet.')+'</p>':'<p>Open or refresh history to load this market.</p>');
  $('autonomous-history-more').hidden=!cursor;
 }
 async function loadHistory(older=false){
  if(!market)return;
  const id=++request,m=market,scope=$('autonomous-history-scope').value;
  historyBusy=true;$('autonomous-history-message').textContent='Loading '+m+'…';$('autonomous-history-more').disabled=true;
  try{
   const r=await fetch(`/api/autonomous/history?instrument=${encodeURIComponent(m)}&before=${older?cursor||0:0}&scope=${encodeURIComponent(scope)}`,{cache:'no-store'});
   if(!r.ok)throw Error('History unavailable');const d=await r.json();
   if(d.scope!==scope||d.instrument!==m||!d.summary)throw Error('History update is loading; retry shortly.');
   if(request!==id||market!==m||$('autonomous-history-scope').value!==scope)return;
   history=older?[...history,...d.items]:d.items;cursor=d.next_cursor;historyLoaded=true;historyLoadedAt=Date.now();historySummary=d.summary;renderHistory();
   const counts=historySummary?`${historySummary.paper_trades} recorded paper trades · ${historySummary.resolved} resolved · ${historySummary.unknown} unknown / interrupted · ${historySummary.open} open. `:'';
   $('autonomous-history-message').textContent=m+' · '+counts+`${history.length} ${scope==='paper'?'paper trades':'finished setups'} loaded. Rejected setups are not filled trades.`;
  }catch(e){if(id===request){$('autonomous-history-message').textContent=e.message;historyLoadedAt=Date.now();}}
  finally{if(id===request){historyBusy=false;$('autonomous-history-more').disabled=false;}}
 }
 form.oninput=()=>{profileDirty=true;};
 form.onsubmit=async e=>{e.preventDefault();const data={instrument:market,allowance:form.elements.allowance.value===''?null:Number(form.elements.allowance.value),minimum_rr:Number(form.elements.minimum_rr.value),paper_enabled:form.elements.paper_enabled.checked,label:form.elements.label.value};const m=market,b=form.querySelector('button');b.disabled=true;try{const r=await fetch('/api/autonomous/cost-profile',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const d=await r.json();if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:(d.detail||[]).map(x=>x.msg).join('; '));if(market===m){profileDirty=false;$('autonomous-cost-message').textContent='Scenario saved. Already entered paper plans retain their original cost profile.';await refresh();}}catch(e){$('autonomous-cost-message').textContent=e.message;}finally{b.disabled=false;}};
 document.querySelector('a[href="#autonomous-history"]').onclick=()=>{$('autonomous-history').open=true;};
 $('autonomous-history').ontoggle=()=>{if($('autonomous-history').open)loadHistory();};
 $('autonomous-history-scope').onchange=()=>{history=[];cursor=null;historyLoaded=false;request++;renderHistory();loadHistory();};
 $('autonomous-history-refresh').onclick=()=>loadHistory();$('autonomous-history-more').onclick=()=>loadHistory(true);
 $('autonomous-assistant').onclick=async e=>{
  const id=e.target.dataset.autoChart,ref=e.target.dataset.autoEvidence,trace=e.target.dataset.autoTrace;
  if(id){const x=view.live.autonomous.items.find(x=>x.id===id);if(x)await ChartDesk.plan(null,{id:x.id,instrument:x.instrument,timeframe:x.timeframe,reference_entry:x.paper?.entry??x.geometry?.entry??x.plan.trigger??x.boundary,stop:x.plan.stop,target:x.plan.target,status:x.stage,autonomous:true});}
  if(trace){const m=market;$('autonomous-evidence').hidden=false;$('autonomous-evidence-body').textContent='Loading lifecycle…';try{const r=await fetch('/api/autonomous/trace/'+encodeURIComponent(trace));if(!r.ok)throw Error('Lifecycle unavailable');const d=await r.json();if(market===m)$('autonomous-evidence-body').textContent=d.items.map(x=>`${utc(x.updated_us)} · ${human(x.stage)}\n${x.reason}\n${x.geometry?'Assessed entry '+num(x.geometry.entry)+' · scenario net '+num(x.geometry.scenario_net_rr)+'R':''}`).join('\n\n')+(d.next_cursor?'\nOlder lifecycle states are available through the paged local API.':'');}catch(e){if(market===m)$('autonomous-evidence-body').textContent=e.message;}}
  if(ref){const m=market;$('autonomous-evidence').hidden=false;$('autonomous-evidence-body').textContent='Loading frozen evidence…';try{const r=await fetch('/api/autonomous/evidence/'+encodeURIComponent(ref));if(!r.ok)throw Error('Evidence unavailable');const d=await r.json();if(market===m)$('autonomous-evidence-body').textContent=JSON.stringify(d,null,2);}catch(e){if(market===m)$('autonomous-evidence-body').textContent=e.message;}}
 };
 $('autonomous-evidence-close').onclick=()=>{$('autonomous-evidence').hidden=true;};
 return {render};
})();
