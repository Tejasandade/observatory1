const test=require('node:test'),assert=require('node:assert/strict');
const {build,modelLean,period}=require('../gold_observatory/static/forecast-outlook.js');
const D=300e6,P=1792566900000000,N=P+130e6;
const supported={origins:4448,accuracy:.73,baseline_accuracy:.71,research_gate_passed:true};
function fixture(){
 const point={step:2,start_us:P+D,end_us:P+2*D,unopened_at_issue:true,close:4101,lower:4098,upper:4104,
  candle_probabilities:{up:.4,flat:.05,down:.55},candle_evidence:supported,candle_research_gate_passed:true};
 const research={id:'research',model_version:'research-v1',instrument:'delta:PAXGUSD',timeframe:'5m',status:'experimental',
  issued_us:P+5e6,origin_end_us:P,valid_until_us:P+6*D,first_unopened_step:2,reference_close:4100,points:[point]};
 const minute={id:'minute',study_id:'study',model_version:'minute-v1',instrument:'delta:PAXGUSD',timeframe:'5m',status:'experimental',
  parent_start_us:P,as_of_us:P+120e6,issued_us:P+125e6,valid_until_us:P+210e6,completed_minutes:2,
  targets:{forming:{start_us:P,end_us:P+D,probabilities:{up:.75,flat:.05,down:.2},evidence:supported},
   next:{start_us:P+D,end_us:P+2*D,probabilities:{up:.45,flat:.05,down:.5},evidence:{...supported,accuracy:.46,baseline_accuracy:.47}}},forward_quality:{items:[]}};
 return {minute_model:minute,research,forecast:{...research,id:'closed'},nowcast:{...research,id:'bridge',points:[{...point,candle_probabilities:{up:.97,flat:.01,down:.02}}]}};
}
const context={instrument:'delta:PAXGUSD',timeframe:'5m',now:N};

test('joint model selects one fresh checkpoint for colour, range and paths without inheriting reliability',()=>{
 const p=fixture(),r=p.research;
 p.joint_model={...structuredClone(r),id:'joint',model_version:'joint-trajectory-v1:fixture:m2',
  completed_minutes:2,as_of_us:P+120e6,history_end_us:P-86400e6,
  target_kind:'literal_candle_colour_and_joint_path',execution_eligible:false,directional_accuracy_established:false,
  points:r.points.map(v=>({...v,candle_evidence:undefined,candle_research_gate_passed:false}))};
 const o=build(p,context);
 assert.equal(o.next.source,'Joint minute / path model');assert.equal(o.projection.id,'joint');
 assert.equal(o.scenario_projection.id,'joint');assert.equal(o.range.source,'Joint trajectory model');
 assert.equal(o.next.side,'neutral');assert.equal(o.next.completed_minutes,2);
 assert.equal(o.execution_eligible,false);
 p.forward_quality={by_model:{[p.joint_model.model_version]:{'2':{scored_targets:40,candle_accuracy:.55,
  candle_brier:.5,baseline_candle_brier:.51,brier:.9,baseline_brier:.2}}}};
 const record=build(p,context).next.record;
 assert.equal(record.brier,.5);assert.equal(record.baseline_brier,.51);assert.equal(record.beats_baseline,true);
 for(const bad of [{as_of_us:N+1},{completed_minutes:5},{history_end_us:N+1},{execution_eligible:true}]){
  const copy=structuredClone(p);Object.assign(copy.joint_model,bad);
  assert.equal(build(copy,context).next.source,'Completed-minute model');
 }
 p.joint_model.valid_until_us=N-1;
 assert.equal(build(p,context).next.source,'Completed-minute model');
});

test('display lean exposes the leading estimate without changing evidence or inventing a tied direction',()=>{
 const p=fixture(),o=build(p,context),before=JSON.stringify(o);
 assert.deepEqual(modelLean(o.next.probabilities),{side:'down',probability:.5,arrow:'↓',label:'Red lean'});
 assert.equal(o.next.status,'insufficient_edge');assert.equal(o.next.side,'neutral');
 assert.equal(o.execution_eligible,false);assert.equal(JSON.stringify(o),before);
 assert.equal(modelLean({up:.6,flat:.1,down:.3}).arrow,'↑');
 assert.equal(modelLean({up:.1,flat:.8,down:.1}).label,'Flat lean');
 assert.equal(modelLean({up:.48,flat:.04,down:.48}).label,'Balanced');
 assert.equal(modelLean({up:NaN,flat:.1,down:.9}),null);
});

test('calendar and derived intervals match real target boundaries, including leap months and weekly Mondays',()=>{
 const now=Date.UTC(2024,1,15,12)*1000;
 assert.deepEqual(period('1M',now),{start_us:Date.UTC(2024,1,1)*1000,end_us:Date.UTC(2024,2,1)*1000});
 assert.deepEqual(period('1w',Date.UTC(2026,9,21,12)*1000),{start_us:Date.UTC(2026,9,19)*1000,end_us:Date.UTC(2026,9,26)*1000});
 const frames=[...Array.from({length:59},(_,i)=>(i+1)+'m'),...Array.from({length:23},(_,i)=>(i+1)+'h'),...Array.from({length:6},(_,i)=>(i+1)+'d'),'1w',...Array.from({length:12},(_,i)=>(i+1)+'M')];
 for(const frame of frames){
  const a=period(frame,now),b=period(frame,a.end_us);
  const point={step:2,start_us:b.start_us,end_us:b.end_us,unopened_at_issue:true,candle_probabilities:{up:.4,flat:.05,down:.55},lower:90,upper:110};
  const forecast={instrument:'delta:PAXGUSD',timeframe:frame,status:'experimental',issued_us:now,origin_end_us:a.start_us,valid_until_us:b.end_us,first_unopened_step:2,points:[point]};
  const o=build({forecast},{instrument:'delta:PAXGUSD',timeframe:frame,now});
  assert.equal(o.next.end_us,b.end_us,frame);assert.equal(o.execution_eligible,false);
  const wrong=structuredClone(forecast);wrong.points[0].end_us++;
  assert.equal(build({forecast:wrong},{instrument:'delta:PAXGUSD',timeframe:frame,now}).next,null);
 }
 assert.equal(period('1s',now),null);assert.equal(period('60m',now),null);
});
test('one outlook keeps the two colour targets and the range separate without confidence shopping',()=>{
 const p=fixture(),before=JSON.stringify(p),o=build(p,context);
 assert.equal(o.next.source,'Completed-minute model');assert.equal(o.next.probabilities.up,.45);
 assert.equal(o.next.label,'No clear edge');assert.equal(o.forming.label,'Green favoured');
 assert.equal(o.projection.id,'research');assert.equal(o.range.source,'Fitted close model');assert.equal(o.range.lower,4098);
 assert.equal(o.execution_eligible,false);assert.equal(JSON.stringify(p),before);
});
test('observed record uses matching next checkpoint and cannot borrow forming results',()=>{
 const p=fixture();p.minute_model.forward_quality.items=[
  {study_id:'study',target:'forming',phase:2,count:200,accuracy:.9,brier:.1,baseline_brier:.2},
  {study_id:'study',target:'next',phase:4,count:210,accuracy:.5,brier:.51,baseline_brier:.52},
  {study_id:'study',target:'next',phase:2,count:196,accuracy:91/196,brier:.5188,baseline_brier:.512}];
 const o=build(p,context);
 assert.equal(o.next.record.correct,91);assert.equal(o.next.record.count,196);
 assert.equal(o.next.record.checkpoint,2);assert.equal(o.next.record.beats_baseline,false);
 assert.equal(o.forming.record.correct,180);assert.equal(o.next.side,'neutral');
 p.minute_model.forward_quality.items[2].accuracy=NaN;
 assert.equal(build(p,context).next.record,null);
});
test('first-minute waiting and stale prefixes fall back to fitted closes; live bridge is never automatic confirmation',()=>{
 const p=fixture();p.minute_model.valid_until_us=N-1;
 assert.equal(build(p,context).next.source,'Fitted close model');
 p.research.status='input_stale';assert.equal(build(p,context).next.source,'Historical scenarios');
 p.forecast.status='input_stale';const o=build(p,context);assert.equal(o.status,'waiting');assert.equal(o.projection,null);
});
test('mismatched markets, future inputs, wrong target intervals and stale range origins are rejected',()=>{
 for(const field of ['instrument','as_of_us','parent_start_us','issued_us']){
  const p=fixture();p.minute_model[field]=field==='instrument'?'delta:BTCUSD':N+1;
  assert.equal(build(p,context).next.source,'Fitted close model');
 }
 const p=fixture();p.minute_model.targets.next.start_us=P;
 assert.equal(build(p,context).next.source,'Fitted close model');
 p.research.origin_end_us=P-D;assert.equal(build(p,context).projection.id,'closed');
 p.forecast.instrument='delta:BTCUSD';assert.equal(build(p,context).projection,null);
});
test('conflicting same-candle fitted estimates and adverse forward scores withhold a call',()=>{
 const p=fixture();p.minute_model.targets.next.probabilities={up:.75,flat:.05,down:.2};p.minute_model.targets.next.evidence=supported;
 p.research.points[0].candle_probabilities={up:.2,flat:.05,down:.75};
 assert.equal(build(p,context).disagreement,true);assert.equal(build(p,context).next.label,'No clear edge');
 p.research.points[0].candle_probabilities={up:.7,flat:.05,down:.25};
 assert.equal(build(p,context).next.label,'Green favoured');
 p.minute_model.forward_quality.items=[{study_id:'study',target:'next',phase:2,count:210,brier:.7,baseline_brier:.6}];
 assert.equal(build(p,context).next.label,'No clear edge');
 assert.match(build(p,context).next.reason,/Recent forward/);
});
test('replay, pinned history, delayed updates and invalid probabilities mask current predictions',()=>{
 for(const state of [{replay:true},{pinned:true},{stale:true}])assert.equal(build(fixture(),{...context,...state}).projection,null);
 const p=fixture();p.minute_model.targets.next.probabilities={up:NaN,flat:.05,down:.5};
 assert.equal(build(p,context).next.source,'Fitted close model');
});
test('richer model keeps the same evidence gates and separate range source',()=>{
 const p=fixture();p.minute_model.feature_count=65;p.minute_model.model_version='minute-multiscale-v2:fixture';
 p.minute_model.targets.next.probabilities={up:.81,flat:.02,down:.17};p.research.points[0].candle_probabilities={up:.6,flat:.05,down:.35};
 const o=build(p,context);assert.equal(o.next.source,'Multi-scale minute model');assert.equal(o.next.label,'No clear edge');
 assert.equal(o.forming.label,'Green favoured');assert.equal(o.range.source,'Fitted close model');assert.equal(o.execution_eligible,false);
});
function flowFixture(){
 const p=fixture(),parent=P,proofEnd=P-3600e6;
 Object.assign(p.minute_model,{completed_minutes:4,as_of_us:P+240e6,issued_us:P+245e6,valid_until_us:P+D});
 p.research.points[0].candle_probabilities={up:.5,flat:.05,down:.45};
 p.minute_model.targets.next.probabilities={up:.5,flat:.05,down:.45};
 p.flow_model={status:'experimental',instrument:'delta:PAXGUSD',timeframe:'5m',study_id:'flow',plan_id:'proof',id:'flow-issue',
  parent_start_us:parent,as_of_us:parent+240e6,issued_us:parent+245e6,valid_until_us:parent+D,
  target_start_us:parent+D,target_end_us:parent+2*D,input_last_received_us:parent+243e6,probabilities:{up:.65,flat:.05,down:.3},
  directional_proof:{supported:true,status:'supported_for_research_direction',model_id:'flow',plan_id:'proof',window_end_us:proofEnd,
   valid_until_us:proofEnd+7*86400e6,days:30,targets:3000,selected_calls:1200,selected_days:30,confidence_threshold:.6,
   selected_accuracy_lower:.65,selected_accuracy_day_block_lower:.65,selected_ece:.03,family_adjusted_day_block_intervals:Object.fromEntries(
    ['loss_gain_control','loss_gain_frozen','loss_gain_frequency','hit_gain_control','hit_gain_frozen'].map(k=>[k,[.01,.1]]))}};
 return p;
}
test('flow candidate needs completed forward proof, matching phase, model and fresh inputs',()=>{
 const ctx={...context,now:P+250e6},p=flowFixture();
 const o=build(p,ctx);assert.equal(o.next.source,'Forward-tested flow model');assert.equal(o.next.label,'Green favoured');
 assert.equal(o.projection.id,'research');assert.equal(o.execution_eligible,false);
 for(const mutate of [q=>q.flow_model.directional_proof.supported=false,q=>q.flow_model.directional_proof.status='collecting',
  q=>q.flow_model.directional_proof.days=2,q=>q.flow_model.directional_proof.plan_id='other',
  q=>q.flow_model.directional_proof.selected_accuracy_day_block_lower=.4,
  q=>q.flow_model.directional_proof.valid_until_us=ctx.now,q=>q.flow_model.directional_proof.family_adjusted_day_block_intervals.loss_gain_control=[-.01,.02],
  q=>q.flow_model.as_of_us=P+120e6,q=>q.flow_model.input_last_received_us=ctx.now+1]){
  const bad=flowFixture();mutate(bad);assert.equal(build(bad,ctx).next.source,'Completed-minute model');
 }
});
test('an uncertified high-confidence flow candidate cannot replace the automatic forecast',()=>{
 const p=flowFixture();p.flow_model.probabilities={up:.99,flat:.005,down:.005};p.flow_model.directional_proof.supported=false;
 const o=build(p,{...context,now:P+250e6});assert.equal(o.next.source,'Completed-minute model');assert.equal(o.next.label,'No clear edge');
});
