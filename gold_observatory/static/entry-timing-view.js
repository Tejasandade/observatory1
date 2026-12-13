"use strict";
(async()=>{
 const $=id=>document.getElementById(id),n=x=>Number.isFinite(x)?x.toFixed(2):'—';
 function table(headers,rows){const t=document.createElement('table'),head=t.createTHead().insertRow();for(const label of headers){const th=document.createElement('th');th.textContent=label;head.append(th);}const body=t.createTBody();for(const row of rows){const tr=body.insertRow();for(const value of row)tr.insertCell().textContent=value;}return t;}
 try{
  const response=await fetch('/api/entry-results');if(!response.ok)throw Error('Timing study unavailable');const data=(await response.json()).timing;
  if(data?.status!=='available'){$('timing-status').textContent='No verified entry-timing report is available yet.';return;}
  $('timing-cohort').replaceChildren(...data.cohorts.map((c,i)=>new Option(c.instrument+' · '+c.timeframe,String(i))));
  function render(){const c=data.cohorts[Number($('timing-cohort').value)];if(!c?.variants)return;
   $('timing-results').replaceChildren(table(['Timing','Resolved / admitted','Net mean R','Drawdown R','First 60%','Next 20%','Final 20%'],Object.entries(c.variants).map(([mode,r])=>[mode==='followthrough'?'Original later close':'Earlier structural close',r.summary.resolved+' / '+r.summary.total,n(r.summary.mean_net_r),n(r.summary.max_drawdown_r),...['development','validation','holdout'].map(k=>r.splits[k].resolved+' · '+n(r.splits[k].mean_net_r)+' R')])));
   const slices=[];for(const [mode,result] of Object.entries(c.variants))for(const [session,s] of Object.entries(result.sessions||{}))slices.push([mode,session.replaceAll('_',' '),s.resolved,n(s.mean_net_r),n(s.max_drawdown_r)]);
   $('timing-sessions').replaceChildren(table(['Timing','Sessions at entry','Resolved','Net mean R','Drawdown R'],slices));
   $('timing-reasons').textContent=c.promotion_reasons.join(' · ')+'. Original baseline reproduced: '+(c.baseline_reproduced?'yes':'unverified')+'.';
  }
  $('timing-cohort').onchange=render;render();$('timing-status').textContent='Completed historical experiment. Earlier timing remains research-only; live entry rules are unchanged.';
  $('timing-audit').textContent=JSON.stringify({checksum:data.checksum,current_core_matches:data.current_core_matches,definition:data.specification.definition,basis:data.basis},null,2);
 }catch(error){$('timing-status').textContent=error.message;}
})();
