const test=require('node:test'),assert=require('node:assert/strict'),{environment}=require('./chart_ui_adapter.cjs');
function fixture(){const e=environment(),{context:c,document:d}=e;for(const f of ['chart-math','chart-tools','chart-popovers','chart-actions','chart-structure','companion-tools','forecast-lens','forecast-outlook','forecast-plan','pane-workspace'])e.load(f);
 const panel=d.createElement('section');panel.dataset.pane=2;panel.innerHTML='<div class="companion-toolbar"><select class="pane-style"><option value="standard">Candles</option><option value="footprint">Footprint</option></select><button class="pane-main">Make main</button></div><div class="companion-canvas"><div class="pane-chart"></div></div><div class="pane-footer"><button class="pane-older">Older candles</button><button class="pane-fit">Fit</button><button class="pane-latest">Latest</button><select class="pane-activity"><option value="flow">Flow</option></select></div>';d.body.append(panel);
 const chart=c.LightweightCharts.createChart(panel.querySelector('.pane-chart'),{}),series=chart.addSeries('Candle'),now=Date.now()*1000,P=Math.floor(now/300e6)*300e6;
 const rows=Array.from({length:80},(_,i)=>({start_us:P-(80-i)*300e6,end_us:P-(79-i)*300e6,open:110,high:115,low:108,close:112,volume:100,complete:true}));series.setData(rows.map(c=>({...c,time:c.start_us/1e6})));
 let state={instrument:'delta:PAXGUSD',timeframe:'5m',server_us:now,product:{tick_size:.01},metadata:{symbol:'PAXGUSD'},candles:rows,drawings:[],levels:[]},config={},jumps=[];
 const tools=c.CompanionTools.mount({panel,chart,series,read:()=>state,bars:()=>rows,refresh:async()=>{},update(){},config:()=>config,store(){}});
 c.fetch=async(url,opts)=>{e.requests.push({url,opts});return {ok:true,json:async()=>({forecast:{status:'waiting',message:'No fresh study'}})};};
 const workspace=c.PaneWorkspace.mount({panel,chart,series,read:()=>state,bars:()=>rows,actions:tools.actions,config:()=>config,store(){},update(){},jump:async t=>jumps.push(t),pinned:()=>false});
 return {...e,panel,chart,series,tools,workspace,rows,jumps,config,state};}
test('pane controls, history popup and UTC jump stay in their own pane',async()=>{const f=fixture(),{panel,emit,flush}=f;
 assert.equal(panel.querySelector('.chart-history-menu .pane-footer')!=null,true);assert.equal(panel.querySelector('.chart-history-menu .pane-fit'),null);assert.equal(panel.querySelector('.companion-toolbar .pane-fit')!=null,true);
 for(const name of ['Focus','Alerts','Entry'])assert.equal(panel.querySelectorAll('button').some(b=>b.textContent===name),true);
 panel.querySelector('.pane-jump-date').value='2026-10-10T09:00';panel.querySelectorAll('button').find(b=>b.textContent==='Go to UTC').click();await flush();assert.equal(f.jumps[0],Date.UTC(2026,9,10,9)*1000);
 panel.querySelectorAll('button').find(b=>b.textContent==='Alerts').click();assert.match(f.document.querySelector('.action-market').textContent,/PAXG/);f.context.ChartActions.close();
 const inspector=panel.querySelector('.pane-inspect-menu');inspector.open=true;emit(inspector,'toggle');assert.match(inspector.textContent,/PAXGUSD/);assert.match(inspector.textContent,/Open · 110/);
 const structure=panel.querySelector('.structure-settings');structure.querySelector('button').click();assert.equal(f.config.structure.bos,true);f.workspace.destroy();f.tools.destroy();
});
test('secondary outlook is lazy, scoped, supports cancellation, and resets on market change',async()=>{const f=fixture(),{panel,emit,flush,workspace}=f;workspace.changed();await flush();assert.equal(f.requests.length,0,'closed inactive pane outlook costs no requests');
 const menu=panel.querySelector('.pane-quant-menu');menu.open=true;emit(menu,'toggle');await flush();assert.match(f.requests.at(-1).url,/instrument=delta%3APAXGUSD&timeframe=5m&compare=5m/);assert.match(panel.querySelector('.pane-outlook-status').textContent,/No fresh study/);
 f.state.instrument='delta:BTCUSD';workspace.changed();await flush();assert.match(f.requests.at(-1).url,/BTCUSD/);
 const original=f.context.fetch;let resolve,aborted=false;f.context.fetch=(u,o)=>new Promise(r=>{resolve=r;o.signal.addEventListener('abort',()=>aborted=true);});emit(menu,'toggle');await flush();workspace.destroy();assert.equal(aborted,true);resolve({ok:true,json:async()=>({forecast:{message:'late'}})});await flush();assert.doesNotMatch(panel.querySelector('.pane-outlook-status').textContent,/late/);f.context.fetch=original;f.tools.destroy();
});
test('pane projections use the same automatic selection and preserve their held issue',async()=>{const f=fixture(),{context:c,panel,emit,flush,workspace}=f;const D=300e6,P=Math.floor(Date.now()*1000/D)*D,now=Date.now()*1000;
 // Hold the clock inside this issued window; crossing a real 5m boundary while
 // the test runs legitimately expires the original path.
 c.Date=class extends Date{static now(){return now/1000;}};
 let forecast={status:'experimental',instrument:'delta:PAXGUSD',timeframe:'5m',id:'initial',model_version:'common',issued_us:P+1e6,origin_end_us:P,valid_until_us:P+D,reference_close:112,first_unopened_step:2,server_us:now,points:Array.from({length:6},(_,i)=>({step:i+1,start_us:P+i*D,end_us:P+(i+1)*D,close:112+i,lower:105,upper:125,unopened_at_issue:i>0,candle_probabilities:{up:.6,flat:.05,down:.35}}))};
 c.fetch=async()=>({ok:true,json:async()=>({forecast})});const menu=panel.querySelector('.pane-quant-menu');menu.open=true;emit(menu,'toggle');await flush();assert.match(panel.querySelector('.pane-outlook-body').textContent,/Green lean/);assert.match(panel.querySelector('.pane-outlook-body').textContent,/Held window/);
 let painted; c.ForecastLens.paint=(ctx,w,h,run,hooks,options)=>painted={run,options};const toggle=panel.querySelector('.pane-projection');toggle.checked=true;toggle.onchange();await flush();workspace.paint({},600,400);assert.equal(painted.run.id,'initial');assert.equal(painted.options.fixed,true);
 forecast={...forecast,id:'later'};emit(menu,'toggle');await flush();workspace.paint({},600,400);assert.equal(painted.run.id,'initial');const mode=panel.querySelector('.pane-projection-mode');mode.value='range';mode.onchange();workspace.paint({},600,400);assert.equal(painted.run.id,'later');assert.equal(painted.options.nextOnly,true);workspace.destroy();f.tools.destroy();
});

test('a hidden pane pauses forecast requests and resumes when it becomes visible',async()=>{const f=fixture(),{panel,emit,flush,workspace}=f;workspace.changed();const menu=panel.querySelector('.pane-quant-menu');menu.open=true;emit(menu,'toggle');await flush();const reads=f.requests.length;workspace.visibility(false);emit(menu,'toggle');await flush();assert.equal(f.requests.length,reads);workspace.visibility(true);await flush();assert.equal(f.requests.length,reads+1);assert.match(panel.querySelector('.pane-outlook-status').textContent,/No fresh study/);workspace.destroy();f.tools.destroy();});
test('header can be hidden and restored after preferences survive reload; history nodes retain identity',()=>{const e=environment(),{document:d,context:c,emit}=e;d.body.innerHTML='<header class="app-header">Navigation</header><section id="workspace"><div id="chart-layout"></div><section class="chart-panel"><div class="history-navigation"><button id="load-older">Older candles</button></div></section></section>';const older=d.getElementById('load-older');let loads=0;older.onclick=()=>loads++;
 c.localStorage.setItem('candlex-header-hidden-v1','true');e.load('chart-space');assert.equal(d.querySelector('header').hidden,true);assert.equal(d.getElementById('restore-app-header').hidden,true,'the visible workspace header button avoids a duplicate floating button');assert.equal(d.querySelector('.chart-history-menu #load-older'),older);older.click();assert.equal(loads,1);
 d.getElementById('toggle-app-header').click();assert.equal(d.querySelector('header').hidden,false);assert.equal(c.localStorage.getItem('candlex-header-hidden-v1'),'false');emit(d.body,'keydown',{altKey:true,key:'h'});assert.equal(d.querySelector('header').hidden,true);
 const input=d.createElement('input');d.body.append(input);emit(input,'keydown',{altKey:true,key:'h'});assert.equal(d.querySelector('header').hidden,true,'typing does not trigger the workspace shortcut');
});

test('companion analysis uses its own symbol, interval and setup evidence',()=>{
 const f=fixture(),{workspace,state,document:d}=f;
 state.live={analysis:{headline:'PAXG companion context'},autonomous:{items:[
  {id:'this',instrument:state.instrument,timeframe:state.timeframe,side:'long',reason:'This setup'},
  {id:'other',instrument:'delta:BTCUSD',timeframe:state.timeframe,side:'short',reason:'Other market'},
  {id:'other-frame',instrument:state.instrument,timeframe:'1h',side:'short',reason:'Other timeframe'}
 ]}};
 workspace.openAnalysis();
 const dialog=d.querySelector('.pane-analysis-dialog');
 assert.equal(dialog.open,true);
 assert.match(dialog.textContent,/PAXGUSD · 5m/);
 assert.match(dialog.textContent,/PAXG companion context/);
 assert.match(dialog.textContent,/This setup/);
 assert.doesNotMatch(dialog.textContent,/Other market|Other timeframe/);
 workspace.destroy();
 assert.equal(d.querySelector('.pane-analysis-dialog'),null);
 f.tools.destroy();
});
