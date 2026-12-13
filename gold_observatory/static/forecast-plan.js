"use strict";
(function(root){
 const finite=Number.isFinite,SCHEMA='candlex-fixed-path-v1',KEY='candlex-fixed-paths-v1',LIMIT=8;
 const copy=x=>JSON.parse(JSON.stringify(x));
 function valid(run,market,frame,now){
  return run?.status==='experimental'&&run.instrument===market&&run.timeframe===frame&&typeof run.id==='string'
   &&finite(run.issued_us)&&run.issued_us<=now&&finite(run.origin_end_us)&&run.origin_end_us<=run.issued_us
   &&(!finite(run.input_last_received_us)||run.input_last_received_us<=run.issued_us)
   &&finite(run.reference_close)&&run.reference_close>0&&Array.isArray(run.points)&&run.points.length>=2&&run.points.length<=12
   &&run.points.every((p,i)=>p&&Number.isSafeInteger(p.step)&&finite(p.start_us)&&finite(p.end_us)&&p.start_us<p.end_us
    &&root.ForecastOutlook?.period(frame,p.start_us)?.start_us===p.start_us&&root.ForecastOutlook.period(frame,p.start_us).end_us===p.end_us
    &&[p.lower,p.close,p.upper].every(finite)&&p.lower>0&&p.lower<=p.close&&p.close<=p.upper
    &&(!i||p.step>run.points[i-1].step&&p.start_us===run.points[i-1].end_us));
 }
 function create(storage){
  let records=[];
  try{const raw=storage?.getItem(KEY);if(raw&&raw.length<750000){const parsed=JSON.parse(raw);if(Array.isArray(parsed))records=parsed.filter(r=>r&&typeof r==='object').slice(-LIMIT);}}catch{}
  const persist=()=>{try{storage?.setItem(KEY,JSON.stringify(records));}catch{}};
  function observe(record,chart,now){
   let changed=false;
   for(const p of record.run.points){
    if(p.end_us>now||record.observations.some(o=>o.step===p.step))continue;
    const bar=chart.candles?.find(b=>b.start_us===p.start_us&&b.end_us===p.end_us&&b.complete!==false
     &&finite(b.close)&&b.close>0&&(!finite(b.received_us)||b.received_us<=now));
    if(bar){record.observations.push({step:p.step,end_us:p.end_us,close:bar.close,observed_us:now,
     inside:bar.close>=p.lower&&bar.close<=p.upper,error:Math.abs(bar.close-p.close)});changed=true;}
   }
   return changed;
  }
  function update({run,chart,now,paused=false}={}){
   if(paused||!chart||chart.chart_pinned||chart.replay_context||!finite(now))return null;
   const market=chart.instrument,frame=chart.timeframe;
   let record=records.find(r=>r.schema===SCHEMA&&r.market===market&&r.frame===frame&&finite(r.adopted_us)&&r.adopted_us<=now
    &&valid(r.run,market,frame,now)&&r.run.points.every(p=>p.unopened_at_issue===true&&p.start_us>=r.adopted_us)
    &&Array.isArray(r.observations)&&r.observations.length<=12&&r.observations.every((o,i)=>o&&finite(o.close)&&o.close>0
     &&finite(o.observed_us)&&o.observed_us>=o.end_us&&o.observed_us<=now&&!r.observations.slice(0,i).some(a=>a.step===o.step)
     &&r.run.points.some(p=>p.step===o.step&&p.end_us===o.end_us)));
   let changed=false;
   if(record)changed=observe(record,chart,now);
   if(!record||record.run.points.at(-1).end_us<=now){
    const current=root.ForecastOutlook?.period(frame,now);
    if(valid(run,market,frame,now)&&run.origin_end_us===current?.start_us){
     const points=run.points.filter(p=>p.start_us>=now&&p.unopened_at_issue===true);
     if(points.length>=2&&(!record||record.run.id!==run.id)){
      // Store the original issued values, never the live bridge or a blend of issues.
      const held={id:run.id,model_version:run.model_version,status:'experimental',instrument:market,timeframe:frame,
       issued_us:run.issued_us,origin_end_us:run.origin_end_us,reference_close:run.reference_close,
       input_last_received_us:run.input_last_received_us,valid_until_us:points.at(-1).end_us,
       first_unopened_step:points[0].step,points:copy(points),scenarios:[],execution_eligible:false};
      const previous=record?{id:record.run.id,end_us:record.run.points.at(-1).end_us,total:record.run.points.length,
       observed:record.observations.length,inside:record.observations.filter(o=>o.inside).length}:null;
      record={schema:SCHEMA,market,frame,adopted_us:now,run:held,observations:[],previous};
      records=records.filter(r=>!(r.market===market&&r.frame===frame));records.push(record);records=records.slice(-LIMIT);changed=true;
     }
    }
   }
   if(!record)return {status:'waiting',message:'Waiting for a fresh issued path with at least two unopened candles.',run:null};
   // First chart observation is retained. Later revisions cannot erase a miss.
   changed=observe(record,chart,now)||changed;
   if(changed)persist();
   const points=record.run.points,end=points.at(-1).end_us,elapsed=points.filter(p=>p.end_us<=now).length;
   const observations=record.observations.filter(o=>points.some(p=>p.step===o.step&&p.end_us===o.end_us)&&o.observed_us<=now);
   const breach=observations.find(o=>!o.inside),missing=elapsed-observations.length;
   const status=end<=now?'completed':breach?'outside_range':missing>0?'missing_observations':'tracking';
   return {status,run:copy(record.run),adopted_us:record.adopted_us,end_us:end,remaining_us:Math.max(0,end-now),
    observations:copy(observations),observed:observations.length,total:points.length,missing,breach:breach?copy(breach):null,
    inside:observations.filter(o=>o.inside).length,previous:record.previous?copy(record.previous):null,execution_eligible:false,
    message:status==='completed'?'Window completed. Waiting for a fresh issue for the next window.':breach?'A completed close left the issued range. Reassess this outlook.':missing?'Some completed candles are unavailable; results stay unknown.':'Original path retained until the window ends.',
    basis:'First chart observations, including candles reloaded after a browser gap. This is a local path check, not an independent accuracy test.'};
  }
  return {update};
 }
 const api={create};root.ForecastPlan=api;if(typeof module==='object')module.exports=api;
})(typeof window==='object'?window:globalThis);
