const test=require('node:test'),assert=require('node:assert/strict'),{environment}=require('./chart_ui_adapter.cjs');

test('risk card uses the conservative zone edge and retains cash-contract assumptions',()=>{
 const e=environment();e.load('chart-risk-card');const profile={equity:10000,contract_multiplier:.001,round_trip_cost_per_unit:.12};
 const d={instrument:'delta:PAXGUSD',side:'long',lower:100,upper:102,invalidation:98,target:108};
 const p=e.context.ChartRiskCard.scenario(profile,d);assert.equal(p.entry,102);assert.equal(p.stop,98);assert.equal(p.contract_multiplier,.001);
 d.side='short';d.invalidation=105;d.target=94;assert.equal(e.context.ChartRiskCard.scenario(profile,d).entry,100);
});

test('time links map to the other interval and never copy pointer prices',()=>{
 const e=environment(),c=e.context;e.load('chart-links');const base=1790000100;
 function mount(seconds){const panel=e.document.createElement('section'),element=e.document.createElement('div');panel.append(element);e.document.body.append(panel);const chart=c.LightweightCharts.createChart(element,{}),series=chart.addSeries('Candle'),bars=Array.from({length:4},(_,i)=>({start_us:(base+i*seconds)*1e6,end_us:(base+(i+1)*seconds)*1e6}));series.setData(bars.map(b=>({time:b.start_us/1e6,open:1,high:2,low:1,close:2})));let fn;chart.subscribeCrosshairMove=f=>fn=f;chart.setCrosshairPosition=()=>{throw Error('Cross-market pointer price must not be propagated');};const release=c.ChartLinks.attach({panel,element,chart,bars:()=>bars});return {panel,element,move:p=>fn(p),release};}
 const a=mount(300),b=mount(900);c.ChartLinks.configure({time:true});a.move({time:base+300,seriesData:new Map()});const cursor=b.element.querySelector('.chart-linked-cursor');assert.equal(cursor.hidden,false);assert.equal(cursor.style.left,'0px');
 a.move({time:base-1});assert.equal(cursor.hidden,true);c.ChartLinks.configure({time:false});a.move({time:base+300});assert.equal(cursor.hidden,true);a.release();b.release();
});

test('workspace requests use explicit revisions and server scoped IDs',async()=>{
 const e=environment(),c=e.context;const calls=[];c.fetch=async(url,opts)=>{calls.push({url,opts});return {ok:true,json:async()=>({id:'owned',revision:2})};};e.load('workspace-client');
 await c.WorkspaceClient.save('layouts','Gold',{panes:[]},{id:'owned',revision:1});assert.equal(calls[0].url,'/api/workspace/layouts/owned');assert.equal(calls[0].opts.method,'PUT');assert.equal(JSON.parse(calls[0].opts.body).revision,1);assert.equal('owner' in JSON.parse(calls[0].opts.body),false);
});
