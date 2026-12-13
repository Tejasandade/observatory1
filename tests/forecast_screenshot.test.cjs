const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const {environment}=require('./chart_ui_adapter.cjs');
test('PAXG 02:18 screenshot: red next target and green forming target remain visibly distinct',async()=>{
 const e=environment(),c=e.context,d=e.document;c.URLSearchParams=URLSearchParams;
 d.body.innerHTML=fs.readFileSync('gold_observatory/static/index.html','utf8').split('<body>')[1].split('</body>')[0];
 const P=1793133900000000,D=300e6,N=P+233e6,instrument='delta:PAXGUSD';
 c.ChartClock={format:us=>new Date((us+330*60e6)/1000).toISOString().replace('Z',' IST'),shortTime:us=>new Date((us+330*60e6)/1000).toISOString().slice(11,16),label:()=>'IST'};
 const minute={id:'02:18-issued',study_id:'audit',instrument,timeframe:'5m',model_version:'minute-multiscale-v2:audit',
  status:'experimental',parent_start_us:P,completed_minutes:3,as_of_us:P+180e6,issued_us:P+189081365,server_us:N,valid_until_us:P+270e6,
  targets:{forming:{start_us:P,end_us:P+D,probabilities:{down:.10817883898378299,flat:.03543987795875076,up:.8563812830574662}},
   next:{start_us:P+D,end_us:P+2*D,probabilities:{down:.48648961844776967,flat:.040530854328694486,up:.472979527223536}}}};
 const forecast={id:'path',status:'experimental',instrument,timeframe:'5m',issued_us:P+9e6,origin_end_us:P,reference_close:4060.7,first_unopened_step:2,valid_until_us:P+6*D,
  points:Array.from({length:6},(_,i)=>({step:i+1,start_us:P+i*D,end_us:P+(i+1)*D,unopened_at_issue:i>0,lower:4055,close:4060,upper:4065,
   probabilities:{up:.4,flat:.1,down:.5},candle_probabilities:{up:.48,flat:.02,down:.5}}))};
 c.fetch=async()=>({ok:true,json:async()=>({minute_model:minute,forecast,models:[],paper:{items:[]}})});
 for(const name of ['forecast-lens','forecast-outlook','forecast-plan','decision-outlook','quant-desk'])e.load(name);
 c.QuantDesk.context({instrument,timeframe:'5m',candles:[]});await e.flush();
 const button=d.getElementById('quant-open'),overview=d.getElementById('quant-outlook');
 assert.equal(button.querySelector('.quant-trigger-label').textContent,'Quant · Next ↓ 48.6%');
 assert.equal(button.querySelector('.quant-trigger-target').textContent,'Closes 02:25 IST · weak estimate');
 assert.match(button.title,/NEXT unopened 5m/);assert.match(button.title,/currently forming candle is a separate target/);
 const forming=overview.querySelector('.outlook-forming');
 assert.match(forming.textContent,/↑ Green lean/);assert.match(forming.textContent,/85.6%/);
 assert.match(forming.textContent,/02:20:00/);assert.doesNotMatch(forming.textContent,/02:25:00/);
 assert.match(forming.textContent,/does not replace or correct the forecast issued before/);
 const next=overview.querySelector('.outlook-next');assert.match(next.textContent,/02:25:00/);
 // The earlier checkpoint really did favour red; a later checkpoint must not mutate it.
 const early=structuredClone(minute);Object.assign(early,{completed_minutes:1,as_of_us:P+60e6,issued_us:P+69e6,valid_until_us:P+150e6,server_us:P+75e6});
 early.targets.forming.probabilities={down:.47309591156037284,flat:.11943472359185227,up:.407469364847775};
 const saved=JSON.stringify(early);
 const old=c.ForecastOutlook.build({minute_model:early},{instrument,timeframe:'5m',now:P+75e6});
 assert.equal(c.ForecastOutlook.modelLean(old.forming.probabilities).side,'down');
 assert.equal(JSON.stringify(early),saved);assert.equal(old.forming.start_us,P);assert.equal(old.forming.end_us,P+D);
});
