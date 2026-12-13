"use strict";
(function(root){
 const finite=Number.isFinite,escape=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const terminal=new Set(['expired','invalidated','target_reached','closed','cancelled','archived','paper_closed','paper_stopped','paper_target','suspended','stopped','time_exit']);
 function build({outlook,path,payload,chart,now,paused=false}={}){
  const instrument=chart?.instrument,timeframe=chart?.timeframe;
  const empty={instrument,timeframe,status:'waiting',label:'Waiting for fresh outlook',next:null,path:null,items:[],execution_eligible:false};
  if(paused||!instrument||outlook?.status!=='ready')return {...empty,message:outlook?.message||'Current estimates are unavailable.'};
  const lean=root.ForecastOutlook.modelLean(outlook.next?.probabilities),byFrame=new Map([[timeframe,outlook]]);
  for(const item of payload?.timeframe_outlook?.items||[]){if(item.timeframe===timeframe)continue;byFrame.set(item.timeframe,root.ForecastOutlook.build(item,{instrument,timeframe:item.timeframe,now}));}
  const next=lean?{...lean,timeframe,start_us:outlook.next.start_us,end_us:outlook.next.end_us,
   separation:Math.abs(outlook.next.probabilities.up-outlook.next.probabilities.down),source:outlook.next.source}:null;
  const frozen=path?.run?.instrument===instrument&&path.run.timeframe===timeframe&&path.end_us>now?path:null;
  const pathOdds=frozen?.run.points.at(-1)?.probabilities,pathLean=root.ForecastOutlook.modelLean(pathOdds);
  const pathView=pathLean?{...pathLean,end_us:frozen.end_us,issued_us:frozen.run.issued_us,status:frozen.status}:null;
  const entries=chart.live?.entry_assistant||chart.entry_assistant;
  const paper=payload?.paper;
  const items=[];
  function add(p,kind){
   const stage=p.assessment?.stage||p.stage;
   if(!p.id||p.instrument&&p.instrument!==instrument||terminal.has(stage)||!['long','short'].includes(p.side)
    ||finite(p.created_us)&&p.created_us>now)return;
   const target=byFrame.get(p.timeframe)?.next,estimate=root.ForecastOutlook.modelLean(target?.probabilities);
   const separation=estimate?Math.abs(target.probabilities.up-target.probabilities.down):0;
   const direction=p.side==='long'?'up':'down';
   const relation=!estimate?'unavailable':estimate.side==='flat'||estimate.side==='balanced'||separation<.1?'balanced':estimate.side===direction?'aligned':'opposed';
   const position=kind!=='client'&&!!p.paper;
   items.push({id:p.id,kind,side:p.side,timeframe:p.timeframe,horizon:p.horizon,stage,
    label:kind==='client'?(p.label||'Client watch'):kind==='legacy'?(position?'Open legacy paper position':'Conditional legacy paper setup'):position?'Open paper position':'Conditional paper setup',
    relation,estimate:estimate?{...estimate,start_us:target.start_us,end_us:target.end_us}:null,
    blocked:kind==='client'?!!entries?.unavailable:paper?.status==='data_blocked',
    explanation:!estimate?'No fresh forecast for this confirmation interval.':relation==='balanced'?'The candle model has little directional separation.':relation==='opposed'?'Opposes the next-candle estimate; the setup has a different target and its own confirmation rules.':'Same direction as the next-candle estimate; setup confirmation and risk checks still apply.'});
  }
  for(const p of paper?.items||[])add(p,'paper');
  for(const p of entries?.items||[])add(p,'client');
  for(const p of chart.paper?.items||[])add({...p,side:p.direction,stage:p.status,paper:p.status==='active'?{}:null},'legacy');
  const opposition=items.some(p=>p.relation==='opposed'),pathOpposes=next&&pathView&&next.separation>=.1
   &&['up','down'].includes(next.side)&&['up','down'].includes(pathView.side)&&next.side!==pathView.side;
  const status=opposition||pathOpposes?'mixed':!next?'waiting':next.separation<.1?'balanced':items.length?'context':'forecast_only';
  const label={mixed:'Mixed directions · review the windows',waiting:'Waiting for next-candle context',balanced:'Small directional separation',context:'Setup and forecast context',forecast_only:'Forecast only · no active setup'}[status];
  return {instrument,timeframe,status,label,next,path:pathView,items,path_opposes_next:!!pathOpposes,execution_eligible:false,
   message:opposition?'At least one setup faces an opposing candle estimate.':pathOpposes?'The next candle and the held window favour different directions.':items.length?'Forecast colour and trade setups answer different questions.':'A candle estimate alone does not confirm an entry.'};
 }
 let latest=null;const listeners=new Set();
 function publish(value){latest=value;for(const fn of listeners)fn(value);}
 function subscribe(fn){listeners.add(fn);if(latest)fn(latest);return ()=>listeners.delete(fn);}
 const pct=p=>(p*100).toFixed(1)+'%';
 function mount(element,market){
  const stamp=t=>root.ChartClock?.format(t)||new Date(t/1000).toISOString();
  return subscribe(state=>{
   element.hidden=!state||state.instrument!==market();if(element.hidden)return;
   const expanded=!!element.querySelector('details')?.open;
   element.className='decision-outlook decision-'+state.status;element.setAttribute('role','status');
   const n=state.next,p=state.path;
   element.innerHTML=`<strong>${escape(state.label)}</strong><p>${escape(state.message)}</p>${n?`<div class="decision-target"><b class="quant-${n.side}">Next ${escape(n.timeframe)} candle ${n.arrow} ${pct(n.probability)}</b><small>Closes ${escape(stamp(n.end_us))}</small></div>`:''}${p?`<div class="decision-target"><b>Held window ${p.arrow} ${pct(p.probability)} end-direction share</b><small>Ends ${escape(stamp(p.end_us))}${p.status==='outside_range'?' · OUTSIDE ISSUED RANGE':''}</small></div>`:''}${state.items.length?`<details><summary>${state.items.length} setup / forecast checks</summary>${state.items.slice(0,8).map(x=>`<div class="decision-check decision-${x.relation}"><b>${escape(x.side.toUpperCase())} · ${escape(x.timeframe)} · ${escape(x.label)}</b><small>${escape((x.stage||'watching').replaceAll('_',' '))}${x.blocked?' · feed blocked':''}${x.horizon?' · '+escape(x.horizon):''}</small><small>${x.estimate?`${x.relation==='opposed'?'Opposes':x.relation==='aligned'?'Matches':'Compare'} next ${escape(x.timeframe)} ${x.estimate.arrow} ${pct(x.estimate.probability)} · closes ${escape(stamp(x.estimate.end_us))}`:'Matching forecast unavailable'}</small><small>${escape(x.explanation)}</small></div>`).join('')}</details>`:''}`;
   if(element.querySelector('details'))element.querySelector('details').open=expanded;
  });
 }
 const api={build,publish,subscribe,mount};root.DecisionOutlook=api;if(typeof module==='object')module.exports=api;
})(typeof window==='object'?window:globalThis);
