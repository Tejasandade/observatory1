"use strict";
(function(root){
 const finite=Number.isFinite;
 function period(frame,now){
  if(!finite(now))return null;
  const m=/^(\d+)([mhdM])$/.exec(frame||'');let start,end;
  if(frame==='1w'){
   const d=new Date(now/1000);d.setUTCHours(0,0,0,0);
   start=(d.getTime()-((d.getUTCDay()+6)%7)*86400e3)*1000;end=start+7*86400e6;
  }else if(m){
   const n=Number(m[1]),unit=m[2];if(n<1||n>({m:59,h:23,d:6,M:12})[unit])return null;
   if(unit==='M'){
    const d=new Date(now/1000),index=(d.getUTCFullYear()-1970)*12+d.getUTCMonth(),first=Math.floor(index/n)*n;
    start=Date.UTC(1970+Math.floor(first/12),first%12,1)*1000;
    const next=first+n;end=Date.UTC(1970+Math.floor(next/12),next%12,1)*1000;
   }else{const duration=n*({m:60e6,h:3600e6,d:86400e6})[unit];start=Math.floor(now/duration)*duration;end=start+duration;}
  }else return null;
  return {start_us:start,end_us:end};
 }
 function odds(p){return p&&['up','flat','down'].every(k=>finite(p[k])&&p[k]>=0&&p[k]<=1)&&Math.abs(p.up+p.flat+p.down-1)<1e-6;}
 function lead(p){return ['up','flat','down'].reduce((a,b)=>p[b]>p[a]?b:a,'flat');}
 // Presentation only: the largest model estimate is distinct from the
 // evidence-gated directional call returned by build().
 function modelLean(p){
  if(!odds(p))return null;
  const maximum=Math.max(p.up,p.flat,p.down),leaders=['up','flat','down'].filter(k=>Math.abs(p[k]-maximum)<1e-12);
  const side=leaders.length===1?leaders[0]:'balanced';
  return {side,probability:maximum,arrow:side==='up'?'↑':side==='down'?'↓':'↔',
   label:side==='up'?'Green lean':side==='down'?'Red lean':side==='flat'?'Flat lean':'Balanced'};
 }
 function build(payload,{instrument,timeframe,now,stale=false,replay=false,pinned=false}={}){
  const window=period(timeframe,now),following=window&&period(timeframe,window.end_us);
  const duration=window&&window.end_us-window.start_us;
  const empty=message=>({status:'waiting',message,projection:null,next:null,forming:null,execution_eligible:false,policy:'automatic-outlook-v1'});
  if(replay||pinned)return empty(replay?'Live outlook is hidden during replay.':'Return to the latest candles to see the current outlook.');
  if(stale)return empty('Update delayed. Waiting for fresh forecast inputs; retrying automatically.');
  if(!payload||!duration||!finite(now))return empty('Waiting for current forecast context.');
  const parent=window.start_us,nextStart=window.end_us,nextEnd=following.end_us;
  function fresh(r){return r?.status==='experimental'&&r.instrument===instrument&&r.timeframe===timeframe&&finite(r.issued_us)&&r.issued_us<=now&&finite(r.valid_until_us)&&r.valid_until_us>now&&r.origin_end_us===parent&&(!finite(r.input_last_received_us)||r.input_last_received_us<=now);}
  function target(r){const p=r?.points?.find(p=>p.step===r.first_unopened_step);return p&&p.start_us===nextStart&&p.end_us===nextEnd&&p.unopened_at_issue!==false&&odds(p.candle_probabilities)?p:null;}
  const research=fresh(payload.research)?payload.research:null,closed=fresh(payload.forecast)?payload.forecast:null;
  const m=payload.minute_model;
  const minute=m?.status==='experimental'&&m.instrument===instrument&&m.timeframe===timeframe&&timeframe==='5m'
   &&m.parent_start_us===parent&&Number.isInteger(m.completed_minutes)&&m.completed_minutes>=1&&m.completed_minutes<=4
   &&m.as_of_us===parent+m.completed_minutes*60e6&&m.as_of_us<=now&&now-m.as_of_us<=90e6
   &&finite(m.issued_us)&&m.issued_us<=now&&finite(m.valid_until_us)&&m.valid_until_us>now&&(!finite(m.input_last_received_us)||m.input_last_received_us<=now)?m:null;
  const q=payload.forward_quality?.by_model||{};
  const j=payload.joint_model;
  const joint=fresh(j)&&timeframe==='5m'&&j.target_kind==='literal_candle_colour_and_joint_path'
   &&j.execution_eligible===false&&j.directional_accuracy_established===false&&target(j)
   &&Number.isInteger(j.completed_minutes)&&j.completed_minutes>=0&&j.completed_minutes<=4
   &&j.as_of_us===parent+j.completed_minutes*60e6&&j.as_of_us<=now&&now-j.as_of_us<=90e6
   &&finite(j.history_end_us)&&j.history_end_us<parent?j:null;
  function fromPoint(r,source){const p=target(r);if(!p)return null;const raw=q[r.model_version]?.[String(p.step)];
   const forward=raw?{...raw,brier:raw.candle_brier,baseline_brier:raw.baseline_candle_brier,accuracy:raw.candle_accuracy}:null;
   return {source,model_id:r.model_version,record_id:r.id,
    start_us:p.start_us,end_us:p.end_us,issued_us:r.issued_us,probabilities:p.candle_probabilities,
    evidence:p.candle_evidence,history_supported:!!p.candle_research_gate_passed,
    completed_minutes:r.completed_minutes,as_of_us:r.as_of_us,
    forward};}
  function fromMinute(name){const t=minute?.targets?.[name],start=name==='forming'?parent:nextStart;
   if(!t||t.start_us!==start||t.end_us!==start+duration||!odds(t.probabilities))return null;
   return {source:minute.feature_count===65?'Multi-scale minute model':'Completed-minute model',model_id:minute.model_version,record_id:minute.id,
    start_us:t.start_us,end_us:t.end_us,issued_us:minute.issued_us,as_of_us:minute.as_of_us,
    completed_minutes:minute.completed_minutes,probabilities:t.probabilities,evidence:t.evidence,
    history_supported:!!t.evidence?.research_gate_passed,
    forward:minute.forward_quality?.items?.find(v=>v.study_id===minute.study_id&&v.target===name&&v.phase===minute.completed_minutes)||null};
  }
  function fromFlow(){
   const r=payload.flow_model,c=r?.directional_proof,fields=['loss_gain_control','loss_gain_frozen','loss_gain_frequency','hit_gain_control','hit_gain_frozen'];
   // A challenger cannot enter the automatic outlook on a retrospective score or a boolean flag alone.
   const supported=c?.supported===true&&c.status==='supported_for_research_direction'&&c.model_id===r.study_id&&c.plan_id===r.plan_id
    &&finite(c.window_end_us)&&c.window_end_us<=now&&finite(c.valid_until_us)&&c.valid_until_us>now
    &&c.days>=20&&c.targets>=1000&&c.selected_calls>=100&&c.selected_days>=8
    &&c.confidence_threshold===.6&&c.selected_accuracy_lower>.55&&c.selected_accuracy_day_block_lower>.55&&c.selected_ece<=.08
    &&fields.every(k=>Array.isArray(c.family_adjusted_day_block_intervals?.[k])&&c.family_adjusted_day_block_intervals[k].length===2
     &&c.family_adjusted_day_block_intervals[k].every(finite)&&c.family_adjusted_day_block_intervals[k][0]>0);
   if(!supported||r.status!=='experimental'||timeframe!=='5m'||r.instrument!==instrument||r.timeframe!==timeframe
    ||r.parent_start_us!==parent||r.as_of_us!==parent+240e6||r.as_of_us>now||now-r.as_of_us>60e6
    ||!finite(r.issued_us)||r.issued_us>now||r.issued_us<r.as_of_us||!finite(r.valid_until_us)||r.valid_until_us<=now
    ||r.target_start_us!==nextStart||r.target_end_us!==nextStart+duration||r.issued_us>=r.target_start_us
    ||!finite(r.input_last_received_us)||r.input_last_received_us>r.issued_us||!odds(r.probabilities))return null;
   return {source:'Forward-tested flow model',model_id:r.study_id,record_id:r.id,start_us:r.target_start_us,end_us:r.target_end_us,
    issued_us:r.issued_us,probabilities:r.probabilities,forward_supported:true,threshold:.6,
    forward:{count:c.targets},certificate:c};
  }
  // Fixed, target-specific priority. No averaging or picking the largest probability.
  const flow=fromFlow();
  const closedSource=closed?.market_context?'Multiscale path model':'Historical scenarios';
  const next=flow||fromPoint(joint,'Joint minute / path model')||fromMinute('next')||fromPoint(research,'Fitted close model')||fromPoint(closed,closedSource);
  const jp=joint?.points?.find(p=>p.step===1);
  const forming=joint?.completed_minutes>0&&jp?.start_us===parent&&jp?.end_us===nextStart&&odds(jp.candle_probabilities)
   ?{source:'Joint minute / path model',model_id:joint.model_version,record_id:joint.id,start_us:parent,end_us:nextStart,
     issued_us:joint.issued_us,as_of_us:joint.as_of_us,completed_minutes:joint.completed_minutes,probabilities:jp.candle_probabilities,
     history_supported:false}:fromMinute('forming');
  const scenario_projection=joint||(target(research)?research:target(closed)?closed:null);
  const pr=payload.price_projection,pt=pr?.points?.[0];
  const priceProjection=pr?.status==='experimental'&&pr.instrument===instrument&&pr.timeframe===timeframe&&timeframe==='5m'
   &&pr.parent_start_us===parent&&pr.origin_end_us===parent&&Number.isInteger(pr.completed_minutes)&&pr.completed_minutes>=1&&pr.completed_minutes<=4
   &&pr.as_of_us===parent+pr.completed_minutes*60e6&&pr.as_of_us<=now&&now-pr.as_of_us<=90e6
   &&finite(pr.issued_us)&&pr.issued_us>=pr.as_of_us&&pr.issued_us<=now&&pr.valid_until_us>now
   &&finite(pr.input_last_received_us)&&pr.input_last_received_us<=pr.issued_us
   &&pr.target_kind==='closing_price_only'&&pr.execution_eligible===false&&pr.directional_accuracy_established===false
   &&pt?.start_us===nextStart&&pt.end_us===nextEnd&&pt.unopened_at_issue===true
   &&[pt.lower,pt.close,pt.upper].every(finite)&&pt.lower>0&&pt.lower<=pt.close&&pt.close<=pt.upper?pr:null;
  const projection=joint||priceProjection||scenario_projection;
  const alternatives=[flow,fromMinute('next'),fromPoint(research,'Fitted close model')].filter(Boolean);
  const disagreement=alternatives.some((a,i)=>alternatives.slice(i+1).some(b=>lead(a.probabilities)!==lead(b.probabilities)
    &&[a,b].every(t=>Math.max(t.probabilities.up,t.probabilities.down)>=.55)));
  function assess(t,isNext){
   if(!t)return null;const p=t.probabilities,e=t.evidence,f=t.forward,side=lead(p);
   const count=f?.count??f?.scored_targets??0;
   const brier=f?.brier??f?.candle_brier,base=f?.baseline_brier??f?.baseline_candle_brier;
   const accuracy=f?.accuracy??f?.candle_accuracy;
   const record=Number.isSafeInteger(count)&&count>0&&finite(accuracy)&&accuracy>=0&&accuracy<=1
    &&finite(brier)&&brier>=0&&brier<=2&&finite(base)&&base>=0&&base<=2
    ?{count,accuracy,brier,baseline_brier:base,beats_baseline:brier<base,
      correct:Math.abs(count*accuracy-Math.round(count*accuracy))<1e-6?Math.round(count*accuracy):null,
      checkpoint:t.completed_minutes??null}:null;
   const enough=count>=200,underperforming=enough&&finite(brier)&&finite(base)&&brier>=base;
   const supports=t.forward_supported||t.history_supported&&e?.origins>=300&&finite(e.accuracy)&&finite(e.baseline_accuracy)&&e.accuracy>e.baseline_accuracy;
   const threshold=t.forward_supported?t.threshold:.7;
   const favoured=supports&&!underperforming&&side!=='flat'&&p[side]>=threshold&&!(isNext&&disagreement);
   let reason=isNext&&disagreement?'Fitted estimates disagree for this same candle.':underperforming?'Recent forward probability scores do not beat the baseline.':!supports?'No established directional advantage over the baseline.':side==='flat'||p[side]<threshold?'The probabilities do not support a clear directional call.':t.forward_supported?'Directional support in the registered forward window; current conditions can change.':'Historical support; forward confirmation is still pending.';
   return {...t,record,side: favoured?side:'neutral',label:favoured?(side==='up'?'Green favoured':'Red favoured'):'No clear edge',
    status:favoured?'experimental':'insufficient_edge',reason,forward_count:count,
    reliability:t.forward_supported?'Research direction · fixed forward test passed; no profit claim':'Experimental · '+(enough?'forward validation incomplete':'limited forward evidence')};
  }
  const range=projection?.points?.find(p=>p.step===projection.first_unopened_step);
  return {status:next||forming||projection?'ready':'waiting',message:next||forming?'Sources selected automatically for each target.':payload.forecast?.message||payload.research?.message||'Waiting for fresh completed input.',
   next:assess(next,true),forming:assess(forming,false),projection,scenario_projection,joint_model:joint,
   range:range&&finite(range.lower)&&finite(range.upper)&&range.lower>0&&range.lower<=range.upper?{lower:range.lower,upper:range.upper,end_us:range.end_us,
    source:joint?'Joint trajectory model':priceProjection?'Completed-minute close quantiles':projection===research?'Fitted close model':closedSource,
    issued_us:projection.issued_us,as_of_us:projection.as_of_us,reference:projection.reference_close,
    median:range.close,evidence:joint?null:priceProjection?.evidence,forward_quality:joint?null:priceProjection?.forward_quality,conditional:!!joint||!!priceProjection,joint:!!joint}:null,
   disagreement,execution_eligible:false,policy:'automatic-outlook-v1'};
 }
 const api={build,modelLean,period};root.ForecastOutlook=api;if(typeof module==='object')module.exports=api;
})(typeof window==='object'?window:globalThis);
