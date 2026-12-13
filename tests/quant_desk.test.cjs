// Deterministic DOM/canvas unit test; no browser or account is automated.
const assert=require('node:assert/strict'),fs=require('node:fs'),{environment}=require('./chart_ui_adapter.cjs');
(async()=>{
 const e=environment(),c=e.context,d=e.document;
 c.URLSearchParams=URLSearchParams;
 d.body.innerHTML=fs.readFileSync('gold_observatory/static/index.html','utf8').split('<body>')[1].split('</body>')[0];
 e.load('chart-popovers');
 const now=Date.now()*1000,parent=Math.floor(now/60e6)*60e6,points=[2,3,6].map(step=>({step,start_us:parent+(step-1)*60e6,end_us:parent+step*60e6,unopened_at_issue:true,open:100,high:103,low:98,close:102,lower:97,upper:104,probabilities:{up:.6,flat:.1,down:.3},candle_probabilities:{up:.55,flat:.05,down:.4}}));
 const forecast={instrument:'delta:PAXGUSD',timeframe:'1m',status:'experimental',issued_us:now,origin_end_us:parent,valid_until_us:now+600e6,reference_close:100,sample_count:30,first_unopened_step:2,points};
 c.fetch=async()=>({ok:true,json:async()=>({forecast,models:[],paper:{status:'live',items:[]}})});
 e.load('forecast-lens');e.load('forecast-outlook');e.load('quant-desk');let dirty=0;
 c.QuantDesk.init({coordinate:t=>(t-now)/60e6*25,price:p=>400-p*2,value:y=>100+y,logical:x=>x/25,dirty:()=>dirty++,jump(){}});
 const s={instrument:'delta:PAXGUSD',timeframe:'1m'};c.QuantDesk.context(s);await e.flush();
 assert.equal(d.getElementById('quant-open').querySelector('.quant-trigger-label').textContent,'Quant · Next ↑ 55.0%');
 assert.equal(d.getElementById('quant-outlook').hidden,false);
 assert.match(d.getElementById('quant-outlook').textContent,/↑ Green lean/);
 assert.doesNotMatch(d.getElementById('quant-outlook').textContent,/No clear edge/);
 assert.match(d.getElementById('quant-open').title,/Experimental/);
 // Presentation follows fresh next-candle probabilities even without an edge
 // certificate. A tied or flat-leading estimate must not imply red or green.
 for(const [probabilities,buttonText,label] of [
  [{up:.411,flat:.017,down:.572},'Quant · Next ↓ 57.2%','↓ Red lean'],
  [{up:.1,flat:.8,down:.1},'Quant · Next ↔ 80.0%','↔ Flat lean'],
  [{up:.48,flat:.04,down:.48},'Quant · Next ↔','↔ Balanced']]){
  c.fetch=async()=>({ok:true,json:async()=>({forecast:{...forecast,points:points.map(p=>({...p,candle_probabilities:probabilities}))},models:[],paper:{items:[]}})});
  await c.QuantDesk.refresh();assert.equal(d.getElementById('quant-open').querySelector('.quant-trigger-label').textContent,buttonText);
  assert.ok(d.getElementById('quant-outlook').textContent.includes(label));
  assert.match(d.getElementById('quant-outlook').textContent,/Experimental/);
 }
 c.fetch=async()=>({ok:true,json:async()=>({forecast,models:[],paper:{items:[]}})});await c.QuantDesk.refresh();
 const jointParent=Math.floor(now/300e6)*300e6,phase=Math.min(4,Math.floor((now-jointParent)/60e6));
 const joint={...forecast,instrument:'delta:BTCUSD',timeframe:'5m',id:'joint',model_version:'joint-trajectory-v1:test',
  origin_end_us:jointParent,issued_us:now,as_of_us:jointParent+phase*60e6,completed_minutes:phase,
  valid_until_us:jointParent+300e6,history_end_us:jointParent-86400e6,execution_eligible:false,directional_accuracy_established:false,
  target_kind:'literal_candle_colour_and_joint_path',
  points:[{...points[0],start_us:jointParent+300e6,end_us:jointParent+600e6}]};
 c.fetch=async()=>({ok:true,json:async()=>({joint_model:joint,models:[],paper:{items:[]}})});
 c.QuantDesk.context({instrument:'delta:BTCUSD',timeframe:'5m'});await e.flush();
 assert.match(d.getElementById('quant-outlook').textContent,/Minute-conditioned forecast/);
 assert.match(d.getElementById('quant-outlook').textContent,/share one distribution/);
 assert.match(d.getElementById('quant-outlook').textContent,/Calibrated path envelope/);
 assert.match(d.getElementById('quant-open').title,/Experimental/);
 c.fetch=async()=>({ok:true,json:async()=>({forecast,models:[],paper:{items:[]}})});
 c.QuantDesk.context(s);await e.flush();
 assert.equal(d.getElementById('quant-diagnostics').open,false);
 d.getElementById('quant-mode-close').click();
 d.getElementById('quant-open').click();await e.flush();assert.equal(d.getElementById('quant-panel').hidden,false);
 assert.match(d.getElementById('quant-current').textContent,/unopened/);
 assert.match(d.getElementById('quant-current').textContent,/Uncalibrated historical scenario/);
 e.emit(d.body,'pointerdown');assert.equal(d.getElementById('quant-panel').hidden,true);
 let paint=0;const ctx=new Proxy({},{get:(_,key)=>()=>{paint++;},set:()=>true});
 c.QuantDesk.draw(ctx,600,400,s);assert.ok(paint>0);
 c.QuantDesk.context(s,true);paint=0;c.QuantDesk.draw(ctx,600,400,s);assert.equal(paint,0);
 c.QuantDesk.context({...s,chart_pinned:true});paint=0;c.QuantDesk.draw(ctx,600,400,{...s,chart_pinned:true});assert.equal(paint,0);
 assert.ok(dirty>0);
 // Live values change automatically while the closed forecast stays frozen.
 let liveValue=.7;
 c.fetch=async()=>({ok:true,json:async()=>({forecast,nowcast:{...forecast,mark:100,mark_received_us:now,phase:.5,points:points.map(p=>({...p,candle_probabilities:{up:liveValue,flat:.05,down:.95-liveValue}}))},models:[],paper:{items:[]}})});
 await c.QuantDesk.refresh();d.getElementById('quant-mode-live').click();
 assert.match(d.getElementById('quant-current').textContent,/70.0%/);
 liveValue=.6;await c.QuantDesk.refresh();assert.match(d.getElementById('quant-current').textContent,/60.0%/);
 d.getElementById('quant-pick-level').click();assert.ok(c.QuantDesk.pick({x:40,y:5},s));await e.flush();
 assert.equal(d.getElementById('quant-levels').value,'105');
 d.getElementById('quant-pick-stop').click();assert.ok(c.QuantDesk.pick({x:40,y:-5},s));await e.flush();
 d.getElementById('quant-mode-close').click();assert.match(d.getElementById('quant-current').textContent,/55.0%/);
 // Review uses the saved projection and compares it with a matching actual close.
 const oldPoints=points.map(p=>({...p,start_us:p.start_us-900e6,end_us:p.end_us-900e6}));
 const oldForecast={...forecast,issued_us:now-1000e6,origin_end_us:now-910e6,points:oldPoints};
 c.fetch=async()=>({ok:true,json:async()=>({items:[{forecast:oldForecast}],metrics_by_model:{},note:'Frozen history'})});
 d.getElementById('quant-history-load').click();await e.flush();
 d.getElementById('quant-history').querySelector('button').click();
 c.QuantDesk.hover({x:(oldPoints[0].start_us-now)/60e6*25,y:100},{...s,candles:[{start_us:oldPoints[0].start_us,end_us:oldPoints[0].end_us,close:101}]});
 assert.match(d.getElementById('quant-lens').textContent,/actual 101 · error 1/);
 d.getElementById('quant-latest').click();
 // A transient network error retains the previous record and advertises retry.
 c.fetch=async()=>{throw Error('Temporary network interruption');};await c.QuantDesk.refresh();
 assert.match(d.getElementById('quant-current').textContent,/55.0%/);
 assert.equal(d.getElementById('quant-auto').textContent,'Retrying…');
 c.fetch=async()=>({ok:true,json:async()=>({forecast,nowcast:{status:'paused',message:'Too few comparable historical paths'},models:[],paper:{items:[]}})});
 await c.QuantDesk.refresh();d.getElementById('quant-mode-live').click();
 assert.equal(d.getElementById('quant-open').textContent,'Quant · paused');
 assert.match(c.QuantDesk.status(),/Too few comparable/);
 // Minute-prefix probabilities stay distinct from scenario paths and hide in replay.
 const s5={...s,timeframe:'5m'},evidence={origins:400,accuracy:.7,baseline_accuracy:.72,brier:.4,baseline_brier:.39,research_gate_passed:false,selective:{calls:120,coverage:.3,accuracy:.75}};
 const parent5=Math.floor(now/300e6)*300e6;
 const minuteModel={id:'minute',instrument:s.instrument,timeframe:'5m',status:'experimental',study_id:'qa',parent_start_us:parent5,issued_us:parent5+125e6,server_us:parent5+130e6,completed_minutes:2,as_of_us:parent5+120e6,valid_until_us:parent5+210e6,targets:{forming:{start_us:parent5,end_us:parent5+300e6,probabilities:{up:.8,flat:.02,down:.18},evidence},next:{start_us:parent5+300e6,end_us:parent5+600e6,probabilities:{up:.5,flat:.02,down:.48},evidence}}};
 const forecast5={...forecast,timeframe:'5m',origin_end_us:parent5,issued_us:parent5+1,valid_until_us:parent5+1800e6,points:points.map(p=>({...p,start_us:parent5+(p.step-1)*300e6,end_us:parent5+p.step*300e6}))};
 c.fetch=async()=>({ok:true,json:async()=>({forecast:forecast5,minute_model:minuteModel,models:[],paper:{items:[]}})});
 c.QuantDesk.context(s5);await e.flush();d.getElementById('quant-mode-live').click();
 assert.equal(d.getElementById('quant-minute').hidden,false);
 assert.match(d.getElementById('quant-minute').textContent,/2\/5 min complete/);
 assert.match(d.getElementById('quant-minute').textContent,/No validated directional call/);
 assert.match(d.getElementById('quant-minute').textContent,/no price-path forecast/);
 const detail=d.getElementById('quant-minute').querySelector('details');detail.open=true;
 await c.QuantDesk.refresh();assert.equal(d.getElementById('quant-minute').querySelector('details').open,true);
 d.getElementById('quant-style-scenarios').click();assert.equal(d.getElementById('quant-style-scenarios').getAttribute('aria-pressed'),'true');
 d.getElementById('quant-return-outlook').click();
 assert.equal(d.getElementById('quant-outlook').hidden,false);assert.equal(d.getElementById('quant-minute').hidden,true);
 assert.match(d.getElementById('quant-outlook').textContent,/↑ Green lean/);
 assert.equal(d.getElementById('quant-return-outlook').hidden,true);
  minuteModel.forward_quality={items:[
   {study_id:'qa',target:'forming',phase:2,count:196,accuracy:.9,brier:.2,baseline_brier:.3},
   {study_id:'qa',target:'next',phase:2,count:196,accuracy:91/196,brier:.519,baseline_brier:.512}]};
  await c.QuantDesk.refresh();
  const record=d.getElementById('quant-outlook').querySelector('.outlook-record');
  assert.match(record.textContent,/46.4%/);assert.match(record.textContent,/91 \/ 196 correct/);
  assert.match(record.textContent,/minute 2 checkpoint/);
  assert.match(record.textContent,/does not beat the checkpoint baseline/);
  assert.doesNotMatch(record.textContent,/90.0%/);
 d.getElementById('quant-outlook').querySelector('details').open=true;
 await c.QuantDesk.refresh();assert.equal(d.getElementById('quant-outlook').querySelector('details').open,true);
 c.QuantDesk.context(s5,true);assert.equal(d.getElementById('quant-minute').hidden,true);
 assert.doesNotMatch(d.getElementById('quant-outlook').textContent,/80.0%/);
 c.QuantDesk.context(s5,false);await c.QuantDesk.refresh();
 // Progress reports the fixed window and settling time, never a reliability percentage.
 const end=minuteModel.server_us+30*86400e6;
 let proof={status:'collecting',supported:false,targets:22,days:1,selected_calls:6,selected_days:1,window_end_us:end};
 let quality={eligible:true,reasons:[],cutoff_us:minuteModel.server_us-10e6};
 const studyResponse=()=>({forecast:forecast5,minute_model:minuteModel,flow_model:{status:'collecting',directional_proof:proof,data_quality:quality},models:[],paper:{items:[]}});
 c.fetch=async()=>({ok:true,json:async()=>studyResponse()});await c.QuantDesk.refresh();
 let progress=d.getElementById('quant-outlook').querySelector('.quant-study');
 assert.ok(progress);assert.match(progress.textContent,/Collecting future results/);
 assert.match(progress.textContent,/Earliest final assessment/);
 assert.match(progress.textContent,new RegExp(new Date((end+600e6)/1000).toISOString().replace(/[.*+?^${}()|[\]\\]/g,'\\$&')));
 assert.match(progress.textContent,/Qualifying UTC days/);assert.match(progress.textContent,/At least 20 scored targets per day/);
 assert.match(progress.textContent,/Latest sample passed input checks/);
 assert.equal(progress.querySelector('progress').getAttribute('value'),'22');
 assert.match(d.getElementById('quant-outlook').textContent,/↑ Green lean/);
 // Counts alone must not replace the model's experimental status or claim a pass.
 proof={...proof,targets:2000,days:25,selected_calls:500,selected_days:10};
 await c.QuantDesk.refresh();progress=d.getElementById('quant-outlook').querySelector('.quant-study');
 assert.match(progress.textContent,/Reaching these counts does not establish reliability/);
 assert.equal(progress.querySelector('progress').getAttribute('value'),'1000');
 assert.match(d.getElementById('quant-outlook').textContent,/↑ Green lean/);
 // Capture health comes from a fresh checked sample, not an old successful sample.
 quality={...quality,cutoff_us:minuteModel.server_us-361e6};await c.QuantDesk.refresh();
 assert.match(d.getElementById('quant-outlook').textContent,/Waiting for fresh input checks/);
 quality={eligible:false,reasons:['insufficient_fresh_depth','ambiguous_trade_receipts'],cutoff_us:minuteModel.server_us-10e6};
 await c.QuantDesk.refresh();assert.match(d.getElementById('quant-outlook').textContent,/Order-book coverage or freshness is insufficient; Trade receipts are delayed or ambiguous/);
 proof={...proof,window_end_us:minuteModel.server_us-300e6};await c.QuantDesk.refresh();
 assert.match(d.getElementById('quant-outlook').textContent,/Waiting for final receipts/);
 proof={...proof,window_end_us:minuteModel.server_us-601e6};await c.QuantDesk.refresh();
 assert.match(d.getElementById('quant-outlook').textContent,/Final assessment pending/);
 proof={...proof,status:'not_supported'};await c.QuantDesk.refresh();
 assert.match(d.getElementById('quant-outlook').textContent,/Direction not established by this test/);
 assert.doesNotMatch(d.getElementById('quant-outlook').textContent,/Earliest final assessment|Latest sample passed/);
 proof={...proof,status:'expired',supported:false};await c.QuantDesk.refresh();
 assert.match(d.getElementById('quant-outlook').textContent,/Directional support expired/);
 proof={...proof,status:'supported_for_research_direction',supported:true,valid_until_us:end+7*86400e6};await c.QuantDesk.refresh();
 assert.match(d.getElementById('quant-outlook').textContent,/Support expires/);
 assert.match(d.getElementById('quant-outlook').textContent,/↑ Green lean/); // The arrow remains the price model's lean.
 // A delayed response for the previous market cannot leak its forecast onto BTC.
 const pending=[];c.fetch=()=>new Promise(resolve=>pending.push(resolve));
 c.QuantDesk.context({...s,timeframe:'15m'});c.QuantDesk.context({instrument:'delta:BTCUSD',timeframe:'1m'});
 pending[1]({ok:true,json:async()=>({forecast:{status:'warming_up',message:'BTC waiting'},models:[],paper:{items:[]}})});await e.flush();
 pending[0]({ok:true,json:async()=>({forecast,models:[],paper:{items:[]}})});await e.flush();
 assert.match(d.getElementById('quant-message').textContent,/BTCUSD/);
 assert.match(d.getElementById('quant-outlook').textContent,/BTC waiting/);
 assert.equal(d.getElementById('quant-outlook').querySelector('.quant-study'),null);
 paint=0;c.QuantDesk.draw(ctx,600,400,s);assert.equal(paint,0);
 c.QuantDesk.visibility(false);const hiddenReads=pending.length;await c.QuantDesk.refresh();assert.equal(pending.length,hiddenReads,'hidden main chart pauses forecast polling');c.QuantDesk.visibility(true);assert.equal(pending.length,hiddenReads+1,'returning to main chart requests fresh data');pending.at(-1)({ok:true,json:async()=>({forecast:{status:'warming_up',message:'BTC waiting'},models:[],paper:{items:[]}})});await e.flush();
 console.log('Quant popup, projection, replay/history isolation, hidden polling and stale market responses passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
