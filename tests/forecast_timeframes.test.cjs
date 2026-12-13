const assert=require('node:assert/strict'),fs=require('node:fs'),{test}=require('node:test');
const {environment}=require('./chart_ui_adapter.cjs');

test('timeframe context keeps horizons separate, exposes history shortfalls and cannot create a combined probability',async()=>{
 const e=environment(),c=e.context,d=e.document;c.URLSearchParams=URLSearchParams;
 d.body.innerHTML=fs.readFileSync('gold_observatory/static/index.html','utf8').split('<body>')[1].split('</body>')[0];
 e.load('forecast-outlook');e.load('quant-desk');const now=Date.now()*1000;
 const forecast=(timeframe,probabilities)=>{
  const a=c.ForecastOutlook.period(timeframe,now),b=c.ForecastOutlook.period(timeframe,a.end_us);
  return {status:'experimental',instrument:'delta:PAXGUSD',timeframe,issued_us:now,server_us:now,
   origin_end_us:a.start_us,valid_until_us:b.end_us,reference_close:100,sample_count:48,first_unopened_step:2,
   points:[{step:2,start_us:b.start_us,end_us:b.end_us,unopened_at_issue:true,open:100,high:102,low:98,close:100,
    lower:98,upper:102,candle_probabilities:probabilities,probabilities}]};
 };
 const f=forecast('3m',{up:.6,flat:.05,down:.35});let query='';
 f.market_context={as_of_us:f.origin_end_us,scales:[{bars:4,state:'rising',range_position:.8},{bars:16,state:'balanced',range_position:.5},{bars:64,state:'falling',range_position:.2}]};
 const items=[{timeframe:'3m',forecast:f},{timeframe:'4h',forecast:forecast('4h',{up:.3,flat:.05,down:.65})},
  {timeframe:'1M',forecast:{status:'insufficient_history',message:'Only 8 monthly bars available.',readiness:{available_bars:8,minimum_bars:165}}}];
 c.fetch=async url=>{query=String(url);return {ok:true,json:async()=>({forecast:f,models:[],paper:{items:[]},timeframe_outlook:{items,catalog:[{timeframe:'3m'},{timeframe:'4h'},{timeframe:'1M'}]}})};};
 let chosen;c.QuantDesk.init({selectFrame:f=>chosen=f,dirty(){}});c.QuantDesk.context({instrument:'delta:PAXGUSD',timeframe:'3m'});await e.flush();
 const box=d.getElementById('quant-timeframes');assert.equal(box.hidden,false);
 assert.match(box.textContent,/1 green · 1 red/);assert.match(box.textContent,/8 \/ 165 bars/);
 assert.match(box.textContent,/not a combined probability/);
 assert.match(box.textContent,/Target closes/);assert.match(query,/compare=/);
 assert.match(box.textContent,/Current market structure/);assert.match(box.textContent,/64 bars/);
 assert.match(box.textContent,/not a future direction vote/);assert.match(box.textContent,/Multiscale path model/);
 const table=box.querySelector('.quant-timeframe-table');table.scrollTop=80;
 await c.QuantDesk.refresh();assert.equal(box.querySelector('.quant-timeframe-table'),table);
 assert.equal(table.scrollTop,80);
 const buttons=box.querySelectorAll('[data-forecast-frame]');buttons.find(b=>b.dataset.forecastFrame==='4h').click();
 assert.equal(chosen,'4h');
 f.origin_end_us-=180e6;await c.QuantDesk.refresh();
 assert.doesNotMatch(box.textContent,/Current market structure/);
 c.QuantDesk.context({instrument:'delta:PAXGUSD',timeframe:'3m'},true);await c.QuantDesk.refresh();
 assert.equal(box.hidden,true);
});
