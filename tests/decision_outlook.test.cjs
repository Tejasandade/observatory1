const test=require('node:test'),assert=require('node:assert/strict');
const forecast=require('../gold_observatory/static/forecast-outlook.js');
const {build}=require('../gold_observatory/static/decision-outlook.js');
const P=1792566900000000,D=300e6,N=P+130e6,market='delta:PAXGUSD';
function fixture(){
 const run={id:'a',model_version:'multiscale',instrument:market,timeframe:'5m',status:'experimental',issued_us:P+1,origin_end_us:P,
  reference_close:100,valid_until_us:P+6*D,first_unopened_step:2,points:[{step:2,start_us:P+D,end_us:P+2*D,
   lower:95,close:100,upper:110,unopened_at_issue:true,candle_probabilities:{up:.2,flat:.05,down:.75}}]};
 const payload={forecast:run,paper:{status:'live',items:[{id:'auto',instrument:market,timeframe:'5m',side:'long',stage:'awaiting_confirmation',horizon:'scalp'}]}};
 const chart={instrument:market,timeframe:'5m',entry_assistant:{items:[]}};
 return {payload,chart,now:N,outlook:forecast.build(payload,{instrument:market,timeframe:'5m',now:N})};
}
test('opposing same-frame plans are explicit without changing models, stages or execution eligibility',()=>{
 const input=fixture(),before=JSON.stringify(input),result=build(input);
 assert.equal(result.status,'mixed');assert.equal(result.items[0].relation,'opposed');
 assert.match(result.items[0].label,/Conditional/);assert.equal(result.items[0].stage,'awaiting_confirmation');
 assert.equal(result.next.side,'down');assert.equal(result.execution_eligible,false);assert.equal(JSON.stringify(input),before);
});
test('next candle and end-of-window direction stay separate; a range breach remains visible',()=>{
 const input=fixture();input.payload.paper.items=[];
 input.path={status:'outside_range',end_us:P+6*D,run:{...input.payload.forecast,points:[{probabilities:{up:.7,flat:.1,down:.2}}]}};
 const result=build(input);assert.equal(result.status,'mixed');assert.equal(result.path_opposes_next,true);
 assert.equal(result.next.side,'down');assert.equal(result.path.side,'up');assert.equal(result.path.status,'outside_range');
});
test('different confirmation frames use their own fresh forecast and missing frames cannot imply agreement',()=>{
 const input=fixture();input.payload.paper.items[0].timeframe='15m';
 assert.equal(build(input).items[0].relation,'unavailable');
 const parent=Math.floor(N/900e6)*900e6,run=structuredClone(input.payload.forecast);
 Object.assign(run,{timeframe:'15m',origin_end_us:parent});Object.assign(run.points[0],{start_us:parent+900e6,end_us:parent+1800e6,candle_probabilities:{up:.8,flat:.05,down:.15}});
 input.payload.timeframe_outlook={items:[{timeframe:'15m',forecast:run}]};
 assert.equal(build(input).items[0].relation,'aligned');assert.equal(build(input).items[0].estimate.end_us,parent+1800e6);
 run.valid_until_us=N-1;assert.equal(build(input).items[0].relation,'unavailable');
});
test('weak probability splits, terminal entries, wrong markets, future plans and blocked quotes are handled honestly',()=>{
 const input=fixture();input.outlook.next.probabilities={up:.49,flat:.02,down:.49};
 input.payload.paper.status='data_blocked';input.payload.paper.items[0].paper={entry:100};
 input.chart.entry_assistant.items=[{id:'stop',stage:'stopped',side:'long',timeframe:'5m'},
  {id:'wrong',instrument:'delta:BTCUSD',side:'long',timeframe:'5m'},
  {id:'future',created_us:N+1,side:'long',timeframe:'5m'},
  {id:'watch',side:'short',timeframe:'5m',assessment:{stage:'watching'}}];
 const result=build(input);assert.equal(result.status,'balanced');assert.equal(result.items.length,2);
 assert.equal(result.items[0].blocked,true);assert.equal(result.items[0].label,'Open paper position');
 assert.equal(result.items[1].relation,'balanced');
 for(const change of [{paused:true},{outlook:{status:'waiting',message:'Feed stale'}}]){
  const r=build({...input,...change});assert.equal(r.next,null);assert.equal(r.items.length,0);
 }
});

test('legacy paper positions use their direction string and exclude terminal history',()=>{
 const input=fixture();input.payload.paper.items=[];
 input.chart.paper={items:[{id:'legacy',direction:'short',side:-1,timeframe:'5m',status:'active'},
  {id:'finished',direction:'long',side:1,timeframe:'5m',status:'stopped'}]};
 const result=build(input);assert.equal(result.items.length,1);assert.equal(result.items[0].relation,'aligned');
 assert.equal(result.items[0].label,'Open legacy paper position');
});
