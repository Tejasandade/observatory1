const test=require('node:test'),assert=require('node:assert/strict');
require('../gold_observatory/static/forecast-outlook.js');
const {create}=require('../gold_observatory/static/forecast-plan.js');
const P=1792566900000000,D=300e6,N=P+30e6;
function fixture(parent=P,id='issue-a',instrument='delta:PAXGUSD',frame='5m'){
 const points=Array.from({length:6},(_,i)=>({step:i+1,start_us:parent+i*D,end_us:parent+(i+1)*D,
  lower:95,close:100+i,upper:110,probabilities:{up:.6,flat:.1,down:.3},unopened_at_issue:i>0}));
 return {id,status:'experimental',instrument,timeframe:frame,issued_us:parent+1e6,origin_end_us:parent,
  valid_until_us:parent+6*D,reference_close:100,input_last_received_us:parent,points};
}
function setup(){const map=new Map(),storage={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v)},chart={instrument:'delta:PAXGUSD',timeframe:'5m',candles:[]};return {map,storage,chart,manager:create(storage)};}
test('held issue survives new candles, quote changes, reloads and mutated source objects',()=>{
 const {chart,manager,storage}=setup(),run=fixture(),before=JSON.stringify(run);
 const first=manager.update({run,chart,now:N});assert.equal(first.total,5);assert.equal(first.run.points[0].step,2);
 assert.equal(JSON.stringify(run),before);run.points[2].close=999;
 const newer=fixture(P+D,'issue-b');
 const next=manager.update({run:newer,chart,now:P+D+40e6});assert.deepEqual(next.run,first.run);
 const loaded=create(storage).update({run:newer,chart,now:P+D+50e6});assert.deepEqual(loaded.run,first.run);
 assert.equal(loaded.execution_eligible,false);
});
test('a missed range persists through revisions, future receipts and refreshes; missing candles stay unknown',()=>{
 const {chart,manager,storage}=setup(),run=fixture();manager.update({run,chart,now:N});
 chart.candles=[{start_us:P+D,end_us:P+2*D,complete:true,close:120,received_us:P+2*D+5e6}];
 let held=manager.update({run,chart,now:P+2*D+1e6});assert.equal(held.observed,0);assert.equal(held.missing,1);
 held=manager.update({run,chart,now:P+2*D+6e6});assert.equal(held.status,'outside_range');assert.equal(held.breach.close,120);
 chart.candles[0].close=101;
 held=create(storage).update({run,chart,now:P+3*D+6e6});assert.equal(held.breach.close,120);assert.equal(held.missing,1);
 assert.equal(held.observations[0].error,19);assert.equal(held.inside,0);
});
test('replay, historical pinning, delayed inputs and other assets cannot borrow a held path',()=>{
 const {chart,manager}=setup(),run=fixture();const first=manager.update({run,chart,now:N});
 assert.equal(manager.update({run,chart,now:N,paused:true}),null);
 assert.equal(manager.update({run,chart:{...chart,chart_pinned:true},now:N}),null);
 assert.equal(manager.update({run,chart:{...chart,replay_context:{}},now:N}),null);
 assert.equal(manager.update({run,chart:{...chart,instrument:'delta:BTCUSD'},now:N}).run,null);
 assert.equal(manager.update({run:fixture(P,'btc','delta:BTCUSD'),chart:{...chart,instrument:'delta:BTCUSD'},now:N}).run.id,'btc');
 assert.equal(manager.update({run,chart,now:N}).run.id,first.run.id);
});
test('renewal occurs only at the end and stale or invalid source issues cannot create a path',()=>{
 const {chart,manager}=setup(),run=fixture();manager.update({run,chart,now:N});
 assert.equal(manager.update({run:fixture(P+5*D,'too-early'),chart,now:P+5*D+1e6}).run.id,'issue-a');
 assert.equal(manager.update({run,chart,now:P+6*D+1e6}).status,'completed');
 assert.equal(manager.update({run:fixture(P+6*D,'new-window'),chart,now:P+6*D+2e6}).run.id,'new-window');
 for(const change of [{issued_us:N+1},{origin_end_us:P-D},{input_last_received_us:N+1},{reference_close:-1},{status:'input_stale'}]){
  assert.equal(create().update({run:{...fixture(),...change},chart,now:N}).run,null);
 }
 const bad=fixture();bad.points[2].lower=111;assert.equal(create().update({run:bad,chart,now:N}).run,null);
});
test('storage remains bounded and unavailable or corrupted browser storage does not break forecasts',()=>{
 const {manager,chart,map,storage}=setup();
 for(let i=0;i<20;i++){const market='asset:'+i;manager.update({run:fixture(P,'id'+i,market),chart:{...chart,instrument:market},now:N});}
 assert.equal(JSON.parse([...map.values()][0]).length,8);
 storage.getItem=()=>'{broken';assert.doesNotThrow(()=>create(storage).update({run:fixture(),chart,now:N}));
 const blocked={getItem(){throw Error('denied');},setItem(){throw Error('full');}};
 assert.equal(create(blocked).update({run:fixture(),chart,now:N}).run.id,'issue-a');
});

test('window renewal records the last result before adopting the next issue',()=>{
 const {chart,manager}=setup(),run=fixture();manager.update({run,chart,now:N});
 chart.candles=run.points.slice(1).map(p=>({start_us:p.start_us,end_us:p.end_us,close:120,complete:true}));
 const held=manager.update({run:fixture(P+6*D,'replacement'),chart,now:P+6*D+2e6});
 assert.deepEqual(held.previous,{id:'issue-a',end_us:P+6*D,total:5,observed:5,inside:0});
 assert.equal(held.run.id,'replacement');
});

test('all 101 chart interval definitions retain real calendar endpoints',()=>{
 const frames=[...Array.from({length:59},(_,i)=>(i+1)+'m'),...Array.from({length:23},(_,i)=>(i+1)+'h'),...Array.from({length:6},(_,i)=>(i+1)+'d'),'1w',...Array.from({length:12},(_,i)=>(i+1)+'M')];
 for(const frame of frames){
  const periods=[];let period=globalThis.ForecastOutlook.period(frame,N);
  for(let i=0;i<6;i++){periods.push(period);period=globalThis.ForecastOutlook.period(frame,period.end_us);}
  const run={...fixture(),timeframe:frame,issued_us:N-1,origin_end_us:periods[0].start_us,valid_until_us:periods.at(-1).end_us,input_last_received_us:N-1,
   points:periods.map((p,i)=>({step:i+1,...p,lower:95,close:100,upper:105,unopened_at_issue:i>0}))};
  const held=create().update({run,chart:{instrument:run.instrument,timeframe:frame},now:N});
  assert.equal(held.total,5,frame);assert.equal(held.end_us,periods.at(-1).end_us,frame);
 }
});
