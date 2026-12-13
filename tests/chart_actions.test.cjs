const assert=require('node:assert/strict'),{environment}=require('./chart_ui_adapter.cjs');
(async()=>{
 const e=environment(),{context:c,document,emit}=e;e.load('chart-popovers');e.load('chart-actions');
 const el=document.createElement('div');document.body.append(el);const chart=c.LightweightCharts.createChart(el,{}),series=chart.addSeries('Candle');let state={instrument:'delta:BTCUSD',timeframe:'4h',metadata:{symbol:'BTCUSD'},product:{tick_size:.5}},enabled=true,refreshes=0;
 const source=c.ChartActions.source({chart,series,element:el,read:()=>state,refresh:async()=>refreshes++,enabled:()=>enabled});
 const line={id:'line-id',label:'BTC reference',anchors:[{time_us:1e6,price:120.5}]};
 c.ChartActions.open('alert',source,line);let ticket=document.querySelector('.chart-action-ticket'),form=ticket.querySelector('form');
 assert.equal(form.elements.label.value,'BTC reference');assert.equal(e.requests.length,0);
 // Pointer movement adjusts the draft, never a saved record.
 const xy=price=>({clientX:200,clientY:80+series.priceToCoordinate(price)});
 emit(el,'pointerdown',xy(120.5));emit(el,'pointermove',xy(122.2));emit(el,'pointerup',xy(122.2));assert.equal(e.requests.length,0);
 await form.onsubmit({preventDefault(){}});assert.equal(e.requests.length,1);const alert=JSON.parse(e.requests[0].opts.body);
 assert.deepEqual(alert,{instrument:'delta:BTCUSD',label:'BTC reference',price:122,basis:'bid',direction:'either'});assert.equal(refreshes,1);
 await form.onsubmit({preventDefault(){}});assert.equal(e.requests.length,1,'Enter cannot duplicate a saved watch');
 c.ChartActions.close();assert.equal(document.querySelector('.chart-action-ticket'),null);
 // Chart picking uses pane coordinates, excludes the volume pane/price scale.
 c.ChartActions.open('level',source);ticket=document.querySelector('.chart-action-ticket');form=ticket.querySelector('form');
 emit(el,'pointerdown',xy(125.1));emit(el,'pointerup',xy(125.1));assert.match(ticket.querySelector('.action-price-summary').textContent,/125/);
 await form.onsubmit({preventDefault(){}});const level=JSON.parse(e.requests.at(-1).opts.body);assert.equal(level.instrument,'delta:BTCUSD');assert.equal(level.timeframe,'4h');assert.equal(level.lower,125);assert.equal(level.upper,125);
 assert.equal(c.ChartActions.geometry.point(source,{clientX:710,clientY:100}),null,'price-axis clicks do not pick prices');assert.equal(c.ChartActions.geometry.point(source,{clientX:200,clientY:500}),null,'activity-pane clicks do not pick prices');
 // A zone is not silently converted to a midpoint alarm.
 const rect={label:'BTC zone',anchors:[{price:130},{price:120}],id:'rectangle-id'};c.ChartActions.open('alert',source,rect);form=document.querySelector('.chart-action-ticket form');form.elements.boundary.value='lower';await form.onsubmit({preventDefault(){}});assert.equal(JSON.parse(e.requests.at(-1).opts.body).price,120);
 // Client owns stop/target choices; missing costs remain unknown.
 c.ChartActions.open('entry',source,line);ticket=document.querySelector('.chart-action-ticket');form=ticket.querySelector('form');assert.equal(ticket.querySelector('.action-save').disabled,true);
 for(const [pick,price] of [['invalidation',118],['target',130]]){ticket.querySelector('[data-pick="'+pick+'"]').click();emit(el,'pointerdown',xy(price));emit(el,'pointerup',xy(price));}
 assert.equal(ticket.querySelector('.action-save').disabled,false);await form.onsubmit({preventDefault(){}});const entry=JSON.parse(e.requests.at(-1).opts.body);assert.equal(entry.invalidation,118);assert.equal(entry.target,130);assert.equal(entry.cost_allowance,null);assert.equal(entry.drawing_id,'line-id');assert.equal(entry.side,'long');
 assert.notEqual(c.ChartActions.geometry.validate({...entry,mode:'entry',side:'short'}),'','invalid direction geometry blocks saving');
 // Changing markets or starting replay invalidates an open live draft.
 c.ChartActions.open('alert',source,line);state={...state,instrument:'delta:PAXGUSD'};source.changed();assert.equal(document.querySelector('.chart-action-ticket'),null);
 enabled=false;c.ChartActions.open('alert',source,line);assert.equal(document.querySelector('.chart-action-ticket'),null,'replay cannot arm a live watch');
 enabled=true;c.ChartActions.open('level',source,line);const before=e.requests.length;emit(document.body,'pointerdown');assert.equal(document.querySelector('.chart-action-ticket'),null);assert.equal(e.requests.length,before,'outside dismissal never writes');source.destroy();
 console.log('Chart-picked watches and levels use scoped markets, tick prices, explicit saves, valid geometry, and no replay writes.');
})().catch(e=>{console.error(e);process.exitCode=1;});
