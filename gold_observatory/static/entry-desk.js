"use strict";
window.EntryDesk=(()=>{
 let view=null;
 const outlook=document.createElement('section');outlook.id='entry-outlook';$('entry-readiness').before(outlook);window.DecisionOutlook?.mount(outlook,()=>view?.instrument);
 const form=$('thesis-form'),fields=form.elements;
 function clear(){form.reset();fields.id.value='';fields.drawing_id.value='';$('thesis-editor-title').textContent='Add an entry thesis · or select a level / zone on the chart';$('thesis-message').textContent='';}
 function fromDrawing(d){clear();fields.label.value=d.label;const prices=d.anchors.map(x=>x.price);fields.lower.value=Math.min(...prices);fields.upper.value=Math.max(...prices);fields.drawing_id.value=d.id;fields.timeframe.value=['1m','5m','15m','1h','4h','1d'].includes(d.timeframe)?d.timeframe:'5m';$('thesis-editor').open=true;$('entry-assistant').scrollIntoView({behavior:'smooth'});$('thesis-message').textContent='Zone copied for this market. Add your direction, target and hard invalidation. Geometry is frozen until you explicitly edit this thesis.';}
 function render(s){
  window.SignalPolicyDesk?.render();
  view=s;const desk=s.entry_assistant;if(!desk)return;
  const analyst=s.live?.analysis,clockNow=(Date.now()+serverOffset)*1000;
  const paused=!analyst||clockNow-analyst.server_us>10e6;
  const active=desk.items.filter(t=>!['expired','invalidated','target_reached'].includes(t.assessment.stage));
  const stages=active.map(t=>t.assessment.stage);
  const ready=[['Quote & feed',paused?'Updates paused':desk.unavailable?'Blocked':analyst.status==='live'?'Live measurements':'Quote / candle limited'],
   ['Market context',paused?'Retained history':analyst.closed_assessment?.quality.ready?'Confirmed references available':'Background / warmup; confirmation incomplete'],
   ['Client entry test',active.length?`${active.length} watch(es) · ${stages.map(human).join(' · ')}`:'Context only · no active thesis'],
   ['Risk & account',active.length?active.some(t=>t.cost_allowance==null)?'Cost allowance missing':active.some(t=>window.SignalPolicyDesk?.thesisPolicy(t.id,t.version)?.watch_conditions_eligible)&&!paused&&!desk.unavailable?'Watch conditions pass · experimental':'Per-watch entry and account checks below':'Define direction, invalidation and target']];
  $('entry-readiness').innerHTML=ready.map(([k,v])=>`<article><small>${esc(k)}</small><strong>${esc(v)}</strong></article>`).join('');
  $('entry-readiness-basis').textContent=`${paused?'Live updates paused. ':''}A developing reaction is not a confirmed entry. The watch uses contact → closed reclaim → later follow-through, then quote, chase, spread and cost checks. No validated success probability. Updated ${esc(utc(analyst?.server_us))}.`;
  document.querySelector('.entry-feed-note').textContent=s.metadata.source==='mt5'?'XM demo feed: draw levels on this chart. This is not the client account. Broker clock mapping is estimated; closed admission waits 30s, quote freshness uses local observation time. Rules are experimental; cash sizing and funded limits are not connected.':"This is not the client execution feed. Keep levels in the selected market. Risk distances are price units; cash sizing and funded limits are not connected.";
  const terminal=new Set(['expired','invalidated','target_reached']);
  $('entry-items').innerHTML=desk.items.filter(t=>!terminal.has(t.assessment.stage)).map(t=>{
   const a=t.assessment,p=a.plan,live=paused?null:t.live_context,preview=paused?null:t.live_plan,developing=paused?null:t.developing,linked=t.drawing_id?s.drawings.find(d=>d.id===t.drawing_id):null;
   const policy=window.SignalPolicyDesk?.thesisPolicy(t.id,t.version),eligible=policy?.watch_conditions_eligible&&!paused&&!desk.unavailable;
   const label=paused||desk.unavailable?'FEED PAUSED':policy?.account_status==='blocked'?'ACCOUNT BLOCKED':eligible?'WATCH CHECKS PASS':a.stage==='entry_candidate'?'ENTRY CHECKS PENDING':human(a.stage).toUpperCase();
   const accountNote=policy?.reasons?.join(' · ')||(eligible?'Rule conditions fit the declared account scenario. This watch does not admit a paper trade or reserve capital.':'Current entry and account eligibility is unconfirmed.');
   const changed=linked&&([Math.min(...linked.anchors.map(x=>x.price)),Math.max(...linked.anchors.map(x=>x.price))].some((v,i)=>v!==[t.lower,t.upper][i]));
   return `<article class="entry-card"><div class="section-heading"><h3>${esc(t.label)} · ${esc(t.side.toUpperCase())}</h3><span class="badge ${eligible?'ok':paused||desk.unavailable||policy?.account_status==='blocked'||a.stage==='entry_candidate'?'stale':''}">${esc(label)}</span></div><p>${esc(a.reason)}</p><p class="footnote">${esc(accountNote)} <a href="/settings#signals">Account controls</a></p><p class="footnote">${live?`Live bid ${num(live.bid)} / ask ${num(live.ask)} · ${esc(human(live.zone_state))} · midpoint distance ${num(live.midpoint_distance_to_zone)} USD${live.clock_ahead_s>0?` · Quote clock ahead ${num(live.clock_ahead_s,1)}s; entry checks blocked`:``}`:`Live quote unavailable / stale`} · Live proximity is observation, not confirmation.</p>${developing?`<p class="entry-developing"><b>${esc(human(developing.state))}</b> · ${num(developing.remaining_s,0)}s to scheduled close. ${esc(developing.text)}</p>`:''}${preview?`<dl class="entry-numbers live-risk"><div><dt>Live ${t.side==='long'?'ask':'bid'} entry preview</dt><dd>${num(preview.entry)}</dd></div><div><dt>Live gross / estimated net R:R</dt><dd>${num(preview.gross_rr)} / ${num(preview.estimated_net_rr)}</dd></div></dl><p class="footnote">${esc(preview.basis)} Quote ${esc(utc(preview.quote_event_us))}. ${preview.cost_allowance==null?'Net R:R unavailable until costs are supplied.':'Cost allowance is user supplied, not measured future slippage.'}</p>`:''}<div class="entry-checks">${[['Contact',a.touch],['Closed reclaim',a.reaction],['Follow-through',a.confirmation]].map(([k,v])=>`<span class="${v?'up':''}">${v?'✓':'○'} ${k}</span>`).join('')}</div><dl class="entry-numbers"><div><dt>Zone</dt><dd>${num(t.lower)}–${num(t.upper)}</dd></div><div><dt>Client stop / target</dt><dd>${num(t.invalidation)} / ${num(t.target)}</dd></div><div><dt>Last assessed quote entry</dt><dd>${num(p?.entry)}</dd></div><div><dt>Gross / estimated net R:R</dt><dd>${num(p?.gross_rr)} / ${num(p?.estimated_net_rr)}</dd></div></dl><p class="footnote">${esc(t.horizon)} thesis · ${esc(t.timeframe)} confirmation · Watch expires ${esc(utc(t.expires_us))} · Version ${t.version}${p?' · Plan quote '+esc(utc(p.quote_event_us)):''}</p>${changed?'<p class="down">Linked drawing has moved. Thesis geometry remains unchanged; edit and re-arm explicitly.</p>':''}<div class="entry-actions"><button data-thesis-edit="${esc(t.id)}">Edit / re-arm</button>${p?`<button data-thesis-chart="${esc(t.id)}">Show conditional plan</button>`:''}<button data-thesis-archive="${esc(t.id)}">Archive</button></div></article>`;
  }).join('')||'<p class="footnote">No active entry watch. Select your price level / zone and click “Use for entry”, or add a thesis below. Observation and autonomous research continue independently.</p>';
  $('entry-history').innerHTML=desk.items.filter(t=>terminal.has(t.assessment.stage)).map(t=>`<p><strong>${esc(t.label)}</strong> · ${esc(human(t.assessment.stage))} <button data-thesis-edit="${esc(t.id)}">Edit / re-arm</button> <button data-thesis-archive="${esc(t.id)}">Archive</button></p>`).join('')+(desk.history||[]).map(a=>`<div><time>${esc(utc(a.assessed_us))}</time><strong>${esc(human(a.stage))} · ${esc(a.thesis_label||"Thesis")} v${a.thesis_version}</strong><span>${esc(a.reason)}</span>${a.plan?`<small>Recorded entry ${num(a.plan.entry)} · SL ${num(a.plan.stop)} · TP ${num(a.plan.target)} · estimated net ${num(a.plan.estimated_net_rr)}R</small>`:''}</div>`).join('');
 }
 form.onsubmit=async event=>{
  event.preventDefault();if(!view)return;const data=Object.fromEntries(new FormData(form)),id=data.id;delete data.id;
  data.instrument=view.instrument;data.drawing_id=data.drawing_id||null;
  for(const k of ['lower','upper','target','invalidation','minimum_rr','watch_hours'])data[k]=Number(data[k]);data.cost_allowance=data.cost_allowance===''?null:Number(data.cost_allowance);data.maximum_hold_minutes=data.maximum_hold_minutes?Number(data.maximum_hold_minutes):null;
  const b=form.querySelector('[type=submit]');b.disabled=true;
  try{const r=await fetch('/api/theses'+(id?'/'+encodeURIComponent(id):''),{method:id?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}),body=await r.json();if(!r.ok)throw Error(typeof body.detail==='string'?body.detail:(body.detail||[]).map(x=>x.msg).join('; '));clear();$('thesis-editor').open=false;await refresh();$('thesis-message').textContent='Thesis armed from now; earlier candles cannot create a retrospective entry.';}catch(e){$('thesis-message').textContent=e.message;}finally{b.disabled=false;}
 };
 $('cancel-thesis-edit').onclick=clear;
 $('entry-assistant').onclick=async event=>{
  const edit=event.target.dataset.thesisEdit,archive=event.target.dataset.thesisArchive,chart=event.target.dataset.thesisChart,id=edit||archive||chart;if(!id||!view)return;
  const t=view.entry_assistant.items.find(x=>x.id===id);if(!t)return;
  if(edit){clear();for(const k of [...Object.keys(t),'id'])if(fields[k])fields[k].value=t[k]??'';$('thesis-editor-title').textContent='Edit thesis · changes reset confirmation';$('thesis-editor').open=true;$('thesis-editor').scrollIntoView({behavior:'smooth'});}
  if(chart){const p=t.assessment.plan;await ChartDesk.plan(null,{...p,reference_entry:p.entry,id:t.id,thesis_version:t.version,instrument:t.instrument,timeframe:t.timeframe,status:human(t.assessment.stage),client_thesis:true});}
  if(archive){try{const r=await fetch(`/api/theses/${encodeURIComponent(id)}/archive`,{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});if(!r.ok)throw Error('Archive failed');await refresh();}catch(e){$('thesis-message').textContent=e.message;$('thesis-editor').open=true;}}
 };
 window.addEventListener('candlex-signal-decisions',()=>{if(view&&$('entry-items').getClientRects().length){render(view);window.ResearchDesk?.explanations(view);}});
 return {render,fromDrawing,clear};
})();


