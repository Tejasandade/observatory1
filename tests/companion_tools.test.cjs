const assert=require('node:assert/strict'),{environment}=require('./chart_ui_adapter.cjs');
(async()=>{
 const e=environment(),{context:c,document,emit}=e;for(const f of ['chart-math','chart-tools','chart-popovers','chart-actions','companion-tools'])e.load(f);
 const panel=document.createElement('section');panel.innerHTML='<div class="companion-toolbar"><select class="pane-style"><option value="standard">Candles</option><option value="footprint">Footprint</option><option value="volume">Volume width</option></select><button class="pane-main">Make main</button></div><div class="companion-canvas"><div class="pane-chart"></div></div><div class="pane-footer"><select class="pane-activity"><option value="flow">Flow</option><option value="pressure">Pressure</option></select></div>';document.body.append(panel);
 const el=panel.querySelector('.pane-chart'),chart=c.LightweightCharts.createChart(el,{}),series=chart.addSeries('Candle');
 const rows=Array.from({length:60},(_,i)=>({start_us:(100+i)*60e6,end_us:(101+i)*60e6,open:110,high:115,low:108,close:112+i/100,volume:100+i,complete:true}));series.setData(rows.map(r=>({...r,time:r.start_us/1e6})));
 let state={instrument:'delta:BTCUSD',timeframe:'4h',product:{tick_size:.5},metadata:{ruler_size:1},drawings:[],levels:[],candles:rows},refreshes=0,config={},updates=0;
 c.fetch=async(url,opts)=>{const body=JSON.parse(opts.body);e.requests.push({url,body});if(url==='/api/drawings')state.drawings.push({...body,id:'btc-line'});if(opts.method==='PUT')state.drawings[0]={...body,id:'btc-line'};return {ok:true,json:async()=>({id:'btc-line'})};};
 const tools=c.CompanionTools.mount({panel,chart,series,read:()=>state,bars:()=>rows,refresh:async()=>refreshes++,update:()=>updates++,config:()=>config,store(){}});
 assert.equal(panel.querySelector('.pane-display .pane-style'),panel.querySelector('.pane-style'),'the chart style control is scoped inside this pane Display');
 assert.equal(panel.querySelectorAll('[data-pane-tool]').length>=20,true,'shared drawing groups are available without making the pane main');
 panel.querySelector('[data-pane-tool=horizontal]').click();const xy=price=>({clientX:220,clientY:80+series.priceToCoordinate(price)});emit(el,'pointerdown',xy(120.2));emit(el,'pointerup',xy(120.2));await e.flush();
 assert.equal(e.requests[0].url,'/api/drawings');assert.equal(e.requests[0].body.instrument,'delta:BTCUSD');assert.equal(e.requests[0].body.timeframe,'4h');assert.equal(e.requests[0].body.anchors[0].price,120);assert.equal(panel.querySelector('.pane-selection').hidden,false);
 // After creation the tool returns to selection; dragging preserves identity.
 emit(el,'pointerdown',xy(120));emit(el,'pointermove',xy(123.2));emit(el,'pointerup',xy(123.2));await e.flush();assert.equal(e.requests[1].url,'/api/drawings/btc-line');assert.equal(e.requests[1].body.anchors[0].price,123);assert.equal(e.requests[1].body.instrument,'delta:BTCUSD');
 panel.querySelector('[data-pane-action=alert]').click();const ticket=document.querySelector('.chart-action-ticket');assert.match(ticket.querySelector('.action-market').textContent,/BTC/);assert.match(ticket.querySelector('.action-price-summary').textContent,/123/);c.ChartActions.close();
 panel.querySelector('.pane-ema').checked=true;panel.querySelector('.pane-ema').onchange();assert.equal(config.ema,true);assert.equal(chart.series[1].rows.length,60);assert.equal(chart.series[1].settings.visible,true);
 panel.querySelector('.pane-style').value='volume';const ctx=new Proxy({measureText:t=>({width:t.length*6})},{get:(t,k)=>k in t?t[k]:(...args)=>{if(['fillRect','strokeRect','moveTo','lineTo','rect','arc'].includes(k))assert.equal(args.every(Number.isFinite),true,k+' gets finite pane coordinates');},set:(t,k,v)=>(t[k]=v,true)});tools.paint(ctx,530,400);assert.equal(updates>0,true);
 // Switching this pane's market resets local selection and cancels its draft.
 c.ChartActions.open('level',tools.actions,state.drawings[0]);tools.reset();assert.equal(document.querySelector('.chart-action-ticket'),null);assert.equal(panel.querySelector('.pane-selection').hidden,true);
 tools.destroy();assert.equal(series.primitives.length,0,'scoped action listeners/primitives are released on close');assert.equal(refreshes>0,true);
 console.log('Companion tools create, select and drag drawings in the pane market; settings, draft actions and cleanup stay scoped.');
})().catch(e=>{console.error(e);process.exitCode=1;});
