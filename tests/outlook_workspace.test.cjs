const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const {environment}=require('./chart_ui_adapter.cjs');
test('chart, entry and paper panels share conflict context and keep the original path through candle updates',async()=>{
 const e=environment(),c=e.context,d=e.document;c.URLSearchParams=URLSearchParams;
 d.body.innerHTML=fs.readFileSync('gold_observatory/static/index.html','utf8').split('<body>')[1].split('</body>')[0];
 // These controls are normally created by ChartWorkbench and ReplayWorkbench.
 for(const id of ['maximize-main','replay-speed'])if(!d.getElementById(id)){const b=d.createElement('button');b.id=id;d.body.append(b);}
 c.$=id=>d.getElementById(id);c.esc=s=>String(s??'');c.num=x=>String(x??'—');c.utc=x=>String(x??'');c.human=s=>String(s??'').replaceAll('_',' ');c.serverOffset=0;
 for(const module of ['chart-popovers','signal-inbox','forecast-lens','forecast-outlook','forecast-plan','decision-outlook','quant-desk','entry-desk','autonomous-desk','desk-panels'])e.load(module);
 const now=Date.now()*1000,D=300e6,P=Math.floor(now/D)*D;
 const run={id:'original',model_version:'test',instrument:'delta:PAXGUSD',timeframe:'5m',status:'experimental',issued_us:P+1,
  origin_end_us:P,reference_close:100,valid_until_us:P+6*D,first_unopened_step:2,
  points:Array.from({length:6},(_,i)=>({step:i+1,start_us:P+i*D,end_us:P+(i+1)*D,unopened_at_issue:i>0,
   lower:95,close:100,upper:110,probabilities:{up:.7,flat:.1,down:.2},candle_probabilities:{up:.2,flat:.05,down:.75}}))};
 const setup={id:'setup',instrument:run.instrument,timeframe:'5m',side:'long',stage:'awaiting_confirmation',horizon:'intraday'};
 let response={forecast:run,paper:{items:[setup]},models:[]};
 c.fetch=async()=>({ok:true,json:async()=>response});
 const s={instrument:run.instrument,timeframe:'5m',candles:[],drawings:[],metadata:{source:'delta'},
  entry_assistant:{items:[]},live:{analysis:{server_us:now,status:'live'},autonomous:{items:[],frames:[],supported:true,server_us:now}}};
 c.EntryDesk.render(s);c.AutonomousDesk.render(s);c.DeskPanels.render(s);
 c.QuantDesk.init({coordinate:t=>100+(t-P)/D*30,price:p=>400-p*2,logical:x=>x/30,dirty(){}});
 c.QuantDesk.context(s);await e.flush();
 assert.equal(d.getElementById('quant-style-path').getAttribute('aria-pressed'),'true');
 for(const id of ['quant-decision','entry-outlook','autonomous-outlook','desk-shared-outlook']){
  assert.match(d.getElementById(id).textContent,/Mixed directions/);assert.match(d.getElementById(id).textContent,/Opposes next 5m/);
 }
 assert.match(d.getElementById('quant-held-path').textContent,/Original path retained/);
 assert.match(d.getElementById('quant-held-path').textContent,/Upward end estimate/);
 let painted;
 const originalPaint=c.ForecastLens.paint;c.ForecastLens.paint=(ctx,w,h,f,hooks,opts)=>{painted={run:f,opts};};
 c.QuantDesk.draw({},600,400,s);assert.equal(painted.run.id,'original');assert.equal(painted.opts.fixed,true);
 response={...response,forecast:{...run,id:'revised',points:run.points.map(p=>({...p,close:105}))}};
 await c.QuantDesk.refresh();c.QuantDesk.draw({},600,400,s);assert.equal(painted.run.id,'original');assert.equal(painted.run.points[0].close,100);
 d.getElementById('entry-outlook').querySelector('details').open=true;
 await c.QuantDesk.refresh();assert.equal(d.getElementById('entry-outlook').querySelector('details').open,true);
 d.getElementById('quant-style-range').click();c.QuantDesk.draw({},600,400,s);assert.equal(painted.run.id,'revised');assert.equal(painted.opts.nextOnly,true);
 c.fetch=async()=>{throw Error('network unavailable');};await c.QuantDesk.refresh();
 assert.equal(d.getElementById('entry-outlook').querySelector('.decision-target'),null);
 assert.match(d.getElementById('entry-outlook').textContent,/Waiting for fresh/);
 painted=null;c.QuantDesk.draw({},600,400,s);assert.equal(painted,null);
 c.fetch=async()=>({ok:true,json:async()=>response});await c.QuantDesk.refresh();
 c.QuantDesk.context(s,true);assert.equal(d.getElementById('quant-held-path').hidden,true);
 assert.equal(d.getElementById('entry-outlook').querySelector('.decision-target'),null);
 c.ForecastLens.paint=originalPaint;
});
