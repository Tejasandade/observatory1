"use strict";
(async()=>{
 const $=id=>document.getElementById(id),n=x=>Number.isFinite(x)?x.toFixed(2):'—';
 const pct=x=>Number.isFinite(x)?(x*100).toFixed(1)+'%':'—';
 function table(headers,rows){
  const t=document.createElement('table'),h=t.createTHead().insertRow();
  for(const label of headers){const th=document.createElement('th');th.textContent=label;h.append(th);}
  const b=t.createTBody();for(const row of rows){const tr=b.insertRow();for(const v of row)tr.insertCell().textContent=v;}
  return t;
 }
 try{
  const response=await fetch('/api/entry-results');if(!response.ok)throw Error('Entry-rule results unavailable');
  const data=await response.json(),v=data.variants;
  if(v?.status!=='available'){$('variant-status').textContent='No verified full-path entry-rule report is available yet.';return;}
  $('variant-basis').textContent='Each rule is tested as its own sequence of paper trades, including later setups after a rejected entry. Historical fills are modeled; current signals stay unchanged.';
  $('variant-scope').textContent=v.basis+' '+v.holdout_scope;
  $('variant-cohort').replaceChildren(...v.cohorts.map((c,i)=>new Option(c.instrument+' · '+c.timeframe,String(i))));
  function render(){
   const c=v.cohorts[Number($('variant-cohort').value)];if(!c?.policies)return;
   const rows=Object.entries(c.policies).map(([name,p])=>{
    const s=p.summary;return[name.replaceAll('_',' '),s.resolved+' / '+s.total,n(s.mean_net_r),
     ...['development','validation','holdout'].map(k=>p.splits[k].resolved+' · '+n(p.splits[k].mean_net_r)+' R'),n(p.double_cost_sensitivity?.mean_net_r)];
   });
   $('variant-results').replaceChildren(table(['Entry rule','Resolved / admitted','Net mean R','First 60%','Next 20%','Final 20%','Cost-stress mean R'],rows));
   const d=c.diagnostics||{},skips=Object.entries(d.skip_reasons||{}).sort((a,b)=>b[1]-a[1]);
   $('variant-diagnosis').replaceChildren(table(['Baseline next-open rejection','Attempts'],skips.length?skips:[['No rejected modeled entries',0]]));
   $('variant-outcomes').textContent='Baseline outcomes: '+(Object.entries(d.outcomes||{}).map(([k,v])=>k.replaceAll('_',' ')+' '+v).join(' · ')||'No admitted trades')+'. Mean additional cost / price risk '+pct(d.mean_additional_cost_to_price_risk)+'.';
   $('variant-reasons').textContent=(c.promotion_reasons||[]).join(' · ')+'. Original baseline reproduced: '+(c.baseline_reproduced?'yes':'unverified')+'.';
   $('variant-costs').textContent='Declared scenario · round-trip additional costs '+n(c.scenario?.costs)+' · spread '+n(c.scenario?.spread)+' · slippage per fill '+n(c.scenario?.slippage)+' quoted price units. Costs have not been reduced to generate more signals.';
  }
  $('variant-cohort').onchange=render;render();
  $('variant-stress').textContent=v.cost_sensitivity_basis;
  $('variant-audit').textContent=JSON.stringify({checksum:v.checksum,inputs_checksum:v.inputs_checksum,
   definitions:v.specification?.parameters,code_hashes:v.specification?.code_hashes,current_core_matches:v.current_core_matches,
   baseline_reproduced:v.cohorts.every(c=>c.baseline_reproduced),automatic_promotion:false},null,2);
  $('variant-status').textContent='Four complete modeled trade paths tested per cohort. Current signal rules remain active; research variants are recorded prospectively as checks only.';
 }catch(error){$('variant-status').textContent=error.message;}
})();
