const assert=require('node:assert/strict'),fs=require('node:fs'),{test}=require('node:test');
const {environment}=require('./chart_ui_adapter.cjs');

async function panel(report,failed=false){
 const e=environment(),c=e.context,d=e.document;c.URLSearchParams=URLSearchParams;
 d.body.innerHTML=fs.readFileSync('gold_observatory/static/index.html','utf8').split('<body>')[1].split('</body>')[0];
 const now=Date.now()*1000,parent=Math.floor(now/300e6)*300e6;
 const point={step:2,start_us:parent+300e6,end_us:parent+600e6,unopened_at_issue:true,open:100,high:102,low:98,close:100,lower:98,upper:102,
  candle_probabilities:{up:.5,down:.45,flat:.05},probabilities:{up:.5,down:.45,flat:.05}};
 const forecast={status:'experimental',instrument:'delta:PAXGUSD',timeframe:'5m',issued_us:now,origin_end_us:parent,valid_until_us:now+600e6,reference_close:100,first_unopened_step:2,points:[point]};
 let staticReads=0;c.fetch=async url=>{if(String(url).startsWith('/static/')){staticReads++;if(failed)throw Error('Offline report');return {ok:true,json:async()=>report};}return {ok:true,json:async()=>({forecast,models:[],paper:{items:[]}})};};
 e.load('forecast-outlook');e.load('quant-desk');c.QuantDesk.context({instrument:'delta:PAXGUSD',timeframe:'5m'});await e.flush();
 d.getElementById('quant-open').click();await e.flush();return {...e,staticReads:()=>staticReads};
}

const report={schema:'candlex-historical-summary-v1',instrument:'delta:PAXGUSD',heads:[
 {key:'next_colour',targets:1000,accuracy:.99,baseline_accuracy:.45},
 {key:'move_15m',targets:400,accuracy:.4,baseline_accuracy:.38},
 {key:'move_30m',targets:200,accuracy:.39,baseline_accuracy:.37}]};

test('historical comparison is scoped to its market and cannot grant directional support',async()=>{
 const e=await panel(report),d=e.document,c=e.context,box=d.getElementById('quant-outlook');
 assert.match(box.textContent,/Historical model comparison/);assert.match(box.textContent,/99.0%/);
 assert.match(box.textContent,/different task from candle colour/);
 assert.match(box.textContent,/↑ Green lean/);assert.equal(d.getElementById('quant-open').querySelector('.quant-trigger-label').textContent,'Quant · Next ↑ 50.0%');
 assert.match(box.textContent,/not a validated trade signal/);assert.doesNotMatch(box.textContent,/No clear edge/);
 d.getElementById('quant-close').click();d.getElementById('quant-open').click();await e.flush();assert.equal(e.staticReads(),1);
 c.QuantDesk.context({instrument:'delta:BTCUSD',timeframe:'5m'});await e.flush();
 assert.doesNotMatch(box.textContent,/Historical model comparison/);
});

test('missing or malformed historical reports cannot interrupt normal forecasts',async()=>{
 for(const [value,failed] of [[report,true],[{...report,heads:[...report.heads.slice(0,2),{...report.heads[2],accuracy:NaN}]},false]]){
  const e=await panel(value,failed),box=e.document.getElementById('quant-outlook');
  assert.match(box.textContent,/↑ Green lean/);assert.doesNotMatch(box.textContent,/Historical model comparison/);
  assert.equal(e.document.getElementById('quant-auto').textContent,'Auto · 3s');
 }
});
