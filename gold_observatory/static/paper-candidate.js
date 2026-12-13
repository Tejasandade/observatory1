"use strict";
(()=>{
 const $=id=>document.getElementById(id),n=x=>Number.isFinite(x)?x.toFixed(3):'—';
 const time=x=>Number.isFinite(x)?new Date(x/1000).toISOString().replace('T',' ').replace('.000Z',' UTC'):'—';
 let busy=false;
 function table(headers,rows){const t=document.createElement('table'),h=t.createTHead().insertRow();for(const v of headers){const c=document.createElement('th');c.textContent=v;h.append(c);}const b=t.createTBody();for(const row of rows){const tr=b.insertRow();for(const v of row)tr.insertCell().textContent=v;}return t;}
 function card(label,value){const a=document.createElement('article'),s=document.createElement('span'),b=document.createElement('b');s.textContent=label;b.textContent=value;a.append(s,b);return a;}
 async function refresh(){if(busy||document.hidden)return;busy=true;try{
  const response=await fetch('/api/paper-candidate');if(!response.ok)throw Error('Candidate evidence unavailable');const d=await response.json(),s=d.summary||{},w=d.worker||{};
  $('candidate-status').textContent=d.reason||('Experiment: '+d.status.replaceAll('_',' ')+(w.status?' · worker '+w.status:'')+(w.reason?' · '+w.reason:''));
  $('candidate-summary').replaceChildren(card('Resolved / admitted',(s.resolved??0)+' / '+(s.total??0)),card('Recorded mean net R',n(s.mean_net_r)),card('Recorded drawdown R',n(s.max_drawdown_r)),card('Double-cost sensitivity R',n(d.double_cost_mean_r)));
  $('candidate-coverage').textContent='Distinct entry days '+(d.entry_days??0)+' · runtime observation '+(Number.isFinite(d.runtime_observed_fraction)?(100*d.runtime_observed_fraction).toFixed(1)+'%':'—')+' · worker observed '+time(w.heartbeat_us)+'. Runtime coverage and trade resolution are separate measures.';
  const active=d.active||[];$('candidate-active').replaceChildren(...active.map(x=>{const a=document.createElement('article'),p=document.createElement('p');p.textContent=x.side.toUpperCase()+' · '+x.stage.replaceAll('_',' ')+' · '+x.reason;a.append(p);if(x.plan){const q=document.createElement('p');q.textContent='Entry band '+n(x.plan.entry_low)+'–'+n(x.plan.entry_high)+' · stop '+n(x.plan.stop)+' · target '+n(x.plan.target);a.append(q);}return a;}));
  $('candidate-next').textContent=active.length?'Frozen paper plan; no account or broker position is implied.':'No active candidate setup. The worker waits for a fresh completed 15m confirmation and qualifying quote.';
  $('candidate-validation').textContent='Research evidence: '+(d.validation?.status||'not established').replaceAll('_',' ')+'. No automatic promotion or live execution.';
  $('candidate-reasons').textContent=(d.validation?.reasons||[]).join(' · ');
  $('candidate-rules').textContent=JSON.stringify({rules:d.rules,requirements:d.requirements,registered_utc:time(d.registered_us),maximum_window_end_utc:time(d.entry_window_end_us),protocol:d.protocol_checksum},null,2);
  $('candidate-scope').textContent=d.scope||'Collection begins only after a create-only protocol is registered.';
  $('candidate-recent').replaceChildren(table(['Observed UTC','Side','State','Reason'],(d.recent||[]).map(x=>[time(x.updated_us),x.side,x.stage.replaceAll('_',' '),x.reason])));
  $('candidate-trades').replaceChildren(table(['Entry UTC','Side','Entry','Stop','Target','Outcome','Net R'],(d.trades||[]).slice().reverse().map(x=>[time(x.entry_us),x.side,n(x.entry),n(x.stop),n(x.target),x.outcome,n(x.net_r)])));
 }catch(e){$('candidate-status').textContent=e.message+'; displayed evidence may be stale.';}finally{busy=false;}}
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});setInterval(refresh,5000);refresh();
})();
