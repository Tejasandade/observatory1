const {test}=require('node:test'),assert=require('node:assert/strict');
const {build}=require('../gold_observatory/static/forecast-outlook.js');
const lens=require('../gold_observatory/static/forecast-lens.js');
const P=1792566900000000,D=300e6,N=P+130e6;
function fixture(){
 const p={step:2,start_us:P+D,end_us:P+2*D,unopened_at_issue:true,close:4101,lower:4098,upper:4104,candle_probabilities:{up:.492,flat:.025,down:.483}};
 const forecast={id:'old',instrument:'delta:PAXGUSD',timeframe:'5m',status:'experimental',issued_us:P+5e6,origin_end_us:P,valid_until_us:P+6*D,first_unopened_step:2,reference_close:4100,points:[p]};
 const price={...forecast,id:'price',parent_start_us:P,as_of_us:P+120e6,issued_us:P+125e6,input_last_received_us:P+121e6,completed_minutes:2,valid_until_us:P+210e6,
  target_kind:'closing_price_only',directional_accuracy_established:false,execution_eligible:false,evidence:{candidate:{coverage:.78}},points:[{...p,lower:4099,close:4102,upper:4105}]};
 delete price.points[0].candle_probabilities;
 return {forecast,price_projection:price};
}
const context={instrument:'delta:PAXGUSD',timeframe:'5m',now:N};
test('conditional price replaces only the range and never substitutes direction probabilities',()=>{
 const p=fixture(),o=build(p,context);
 assert.equal(o.projection.id,'price');assert.equal(o.scenario_projection.id,'old');
 assert.equal(o.range.conditional,true);assert.equal(o.range.median,4102);
 assert.equal(o.next.record_id,'old');assert.deepEqual(o.next.probabilities,p.forecast.points[0].candle_probabilities);
 assert.equal(o.next.side,'neutral');assert.equal(o.execution_eligible,false);
});
test('future, mismatched, expired or nonfinite conditional ranges fall back without disturbing colour',()=>{
 for(const change of [p=>p.input_last_received_us=N+1,p=>p.issued_us=N+1,p=>p.valid_until_us=N,
  p=>p.parent_start_us=P-D,p=>p.timeframe='15m',p=>p.execution_eligible=true,
  p=>p.points[0].end_us+=D,p=>p.points[0].upper=NaN,p=>p.points[0].close=9999]){
  const p=fixture();change(p.price_projection);const o=build(p,context);
  assert.equal(o.projection.id,'old');assert.equal(o.next.record_id,'old');
 }
 assert.equal(build(fixture(),{...context,replay:true}).projection,null);
 assert.equal(build(fixture(),{...context,stale:true}).projection,null);
});
test('next-close display draws a target bracket without scenario paths or fabricated candles',()=>{
 const p=fixture().price_projection,labels=[],lines=[];
 const ctx=new Proxy({},{get:(_,key)=>(...args)=>{if(key==='fillText')labels.push(args[0]);if(key==='lineTo')lines.push(args);},set:()=>true});
 lens.paint(ctx,800,450,p,{coordinate:t=>(t-P)/60e6*30,price:p=>450-(p-4090)*10},
  {palette:{blue:'#82b8ed',gold:'#d2b47b',green:'#71cbb1',red:'#ec8d8d'},now:N,nextOnly:true});
 assert.ok(labels.some(t=>t==='Next 5m close range'));assert.ok(labels.some(t=>t.startsWith('Closes ')));
 assert.equal(labels.some(t=>/up|down|Scenario/.test(t)),false);assert.equal(lines.length,6);
});
