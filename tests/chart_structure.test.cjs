const test=require('node:test'),assert=require('node:assert/strict');
const {analyse,stateAt,poolsAt,rangeAt}=require('../gold_observatory/static/chart-structure.js');
const {environment}=require('./chart_ui_adapter.cjs');
const M=60e6,base=1700000000000000;
function candles(values){return values.map((p,i)=>({start_us:base+i*M,end_us:base+(i+1)*M,open:p-.2,close:p+.2,high:p+.5,low:p-.5,complete:true}));}
test('structure waits for both pivot confirmation sides and ignores future / forming bars',()=>{
 const rows=candles([100,102,106,103,101,98,100,102,108,104,102,100,95]);
 assert.equal(analyse(rows.slice(0,4),{length:2}).pivots.length,0);
 const r=analyse(rows,{length:2,asof:rows[4].end_us});assert.equal(r.pivots.length,1);assert.equal(r.pivots[0].start_us,rows[2].start_us);assert.equal(r.pivots[0].known_us,rows[4].end_us);
 const a=analyse(rows.slice(0,8),{length:2}),b=analyse([...rows.slice(0,8),{...rows[8],complete:false}],{length:2});assert.deepEqual(a.events,b.events);assert.deepEqual(a.zones,b.zones);
});
test('initial break, continuation and opposite CHoCH are distinguished',()=>{
 const rows=candles([100,102,106,103,101,98,100,102,108,104,102,100,95]);
 const r=analyse(rows,{length:2});assert.equal(r.events.find(e=>e.kind==='Break').direction,'up');assert.equal(r.events.some(e=>e.kind==='CHoCH'&&e.direction==='down'),true);
 assert.equal(r.events.every(e=>e.known_us===rows.find(c=>c.start_us===e.start_us).end_us),true);
 assert.equal(r.events.filter(e=>e.kind==='Break').length,1,'the same swing cannot repeatedly break');
 const more=candles([100,102,106,103,101,98,100,102,108,104,102,104,110]);assert.equal(analyse(more,{length:2}).events.some(e=>e.kind==='BOS'),true);
});
test('MSS requires displacement on an opposite close break; wick alone is a sweep',()=>{
 const rows=candles([100,102,106,103,101,98,100,102,108,104,102,100,95]);
 rows[12]={...rows[12],open:106,high:107,low:94,close:95};assert.equal(analyse(rows,{length:2}).events.some(e=>e.kind==='MSS'),true);
 const wick=rows.slice(0,8);wick.push({...rows[8],open:104,close:105,high:110,low:103});const events=analyse(wick,{length:2}).events;assert.equal(events.at(-1).kind,'BSL sweep');assert.equal(events.some(e=>e.kind==='Break'),false);
});
test('FVG starts at confirmation and retires after full fill; gaps reset structure',()=>{
 const rows=candles([100,101,104,105,100]);const r=analyse(rows,{length:2}),z=r.zones.find(z=>z.kind==='FVG');assert.equal(z.start_us,rows[2].start_us);assert.equal(z.known_us,rows[2].end_us);assert.equal(z.status,'filled');assert.equal(z.end_us,rows[4].start_us);
 const gap=candles([100,102,106,103,101,98,100,102,108]);gap.splice(7,1);const g=analyse(gap,{length:2});assert.equal(g.gaps,1);assert.equal(g.events.some(e=>e.kind==='Break'),false);
});
test('appending later candles cannot change earlier event records',()=>{
 const rows=candles([100,102,106,103,101,98,100,102,108,104,102,100,95,98,96,93,100]);
 for(let n=3;n<rows.length;n++){const early=analyse(rows.slice(0,n),{length:2}),late=analyse(rows,{length:2});assert.deepEqual(late.events.filter(e=>e.known_us<=rows[n-1].end_us),early.events);}
});
test('equal adjacent highs select the last plateau candle, not a future hindsight peak',()=>{const rows=candles([100,102,106,106,103,101]);const r=analyse(rows,{length:2});assert.equal(r.pivots.length,1);assert.equal(r.pivots[0].start_us,rows[3].start_us);assert.equal(r.pivots[0].known_us,rows[5].end_us);});
test('equal highs use tick tolerance; invalidated order blocks become labelled breaker proxies',()=>{
 const eq=candles([100,102,106,102,100,98,100,102,106.01,103,101]);assert.equal(analyse(eq,{length:2,tick:.01}).events.some(e=>e.kind==='EQH'),true);
 const rows=candles([100,102,106,103,101,98,100,102,108,104,102,100,95]);rows[7]={...rows[7],open:103,close:101,high:103.5,low:100.5};const r=analyse(rows,{length:2});const ob=r.zones.find(z=>z.kind==='OB proxy'&&z.origin_us===rows[7].start_us);assert.equal(ob.status,'invalidated');assert.equal(ob.known_us,rows[8].end_us);assert.equal(r.zones.some(z=>z.kind==='Breaker proxy'&&z.start_us===ob.end_us&&z.direction==='down'),true);
});
test('chart-local settings, replay as-of, bounded rendering, and cleanup',()=>{
 const e=environment(),c=e.context; e.load('chart-structure');const container=e.document.createElement('div');e.document.body.append(container);let saved,updates=0;
 let rows=candles([100,102,106,103,101,98,100,102,108,104,102,100,95]);let s={instrument:'delta:PAXGUSD',timeframe:'1m',product:{tick_size:.01},replay_context:true};
 const instance=c.ChartStructure.mount({container,read:()=>s,bars:()=>rows,coordinate:t=>(t-base)/M*30,price:p=>600-p*4,dirty:()=>updates++,preferences:()=>({length:2}),save:v=>saved=v});
 container.querySelector('.structure-presets button').click();assert.equal(saved.bos,true);assert.equal(saved.fvg,false);assert.equal(instance.current().events.length>0,true);
 const labels=[];const ctx=new Proxy({measureText:t=>({width:t.length*6}),fillText:t=>labels.push(t)},{get:(o,k)=>k in o?o[k]:(...args)=>{if(['rect','fillRect','moveTo','lineTo'].includes(k))assert.equal(args.every(Number.isFinite),true);},set:(o,k,v)=>(o[k]=v,true)});instance.paint(ctx,500,300);assert.equal(labels.length>0,true);
 rows=rows.slice(0,4);instance.changed();assert.equal(instance.current().events.length,0,'rewinding replay discards future structure');instance.destroy();assert.equal(container.children.length,0);assert.equal(updates>0,true);
});

test('historical zones, range and untaken liquidity match what was known at each earlier close',()=>{
 const rows=candles([100,102,106,103,101,98,100,102,108,104,102,100,95,98,96,93,100]),full=analyse(rows,{length:2});
 for(let n=3;n<=rows.length;n++){
  const asof=rows[n-1].end_us,prefix=analyse(rows.slice(0,n),{length:2});
  const states=r=>r.zones.filter(z=>z.known_us<=asof).map(z=>[z.kind,z.known_us,z.lower,z.upper,stateAt(z,asof)]);
  const pools=r=>poolsAt(r,asof,rows[n-1].close).map(p=>[p.side,p.price,p.start_us,p.count]);
  assert.deepEqual(states(full),states(prefix));assert.deepEqual(pools(full),pools(prefix));assert.deepEqual(rangeAt(full.pivots,asof,full.interruptions),rangeAt(prefix.pivots,asof,prefix.interruptions));
 }
 const pool=full.liquidity.find(p=>p.pivot_us===rows[2].start_us);assert(pool);assert.equal(pool.status,'traded_through');assert.equal(pool.end_known_us,rows[8].end_us);
 assert.equal(poolsAt(full,rows[3].end_us,103).length,0,'no pivot liquidity before right-side closes');
 const gapRows=rows.slice(0,8).concat(rows.slice(9)),gap=analyse(gapRows,{length:2}),cut=gapRows[8].end_us;
 assert.equal(rangeAt(gap.pivots,cut,gap.interruptions),null,'a gap invalidates the old dealing range');
 assert(!poolsAt(gap,cut,gapRows[8].close).some(p=>p.known_us<cut),'old pools become unknown across a gap');
 const forming=analyse([...rows.slice(0,8),{...rows[8],complete:false}],{length:2});assert(!forming.liquidity.some(p=>p.end_known_us===rows[8].end_us));
});

test('an old viewport retains its annotations after thousands of newer candles; cap applies inside the window',()=>{
 const e=environment(),c=e.context;e.load('chart-structure');const container=e.document.createElement('div');e.document.body.append(container);
 let rows=candles(Array.from({length:4000},(_,i)=>100+5*Math.sin(i*1.3)+2*Math.sin(i*.17))),v={from:rows[40].start_us/1e6,to:rows[400].start_us/1e6};const asof=rows.at(-1).end_us;
 const instance=c.ChartStructure.mount({container,read:()=>({instrument:'delta:PAXGUSD',timeframe:'1m',server_us:asof}),bars:()=>rows,coordinate:t=>(t-base)/M,price:p=>400-p*2,dirty(){},preferences:()=>({length:2,bos:true,mss:true,equal:true,sweeps:true,fvg:true,ob:true,breaker:true,limit:15}),viewport:()=>v});
 const full=instance.current();assert(full.events.length>240);assert(full.pivots.length>120);assert(full.zones.length>120);
 const before=JSON.parse(JSON.stringify(instance.view()));assert(before.eventCount>15);assert.equal(before.events.length,15);assert(before.events.every(x=>x.start_us<rows[401].start_us));
 rows=rows.slice(0,500);instance.changed();const prefix=instance.view();assert.deepEqual(JSON.parse(JSON.stringify(prefix.events)),before.events);assert.deepEqual(JSON.parse(JSON.stringify(prefix.zones)),before.zones,'future zone retirement must not remove past visible zones');
 instance.settings.history=false;const without=instance.view();assert(without.zones.every(z=>!z.end_known_us||z.end_known_us>without.asof));
 v={from:rows[10].start_us/1e6,to:rows[35].start_us/1e6};assert(instance.view().events.every(x=>x.start_us>=rows[10].start_us&&x.start_us<rows[36].start_us));
});

test('10,000 loaded bars remain bounded and old-structure navigation uses the selected chart',()=>{
 const rows=candles(Array.from({length:10500},(_,i)=>100+5*Math.sin(i*.4))),r=analyse(rows,{length:10});assert.equal(r.bars,10000);assert(r.truncated);assert(r.pivots.every(p=>p.start_us>=rows[500].start_us));
 const e=environment(),c=e.context;e.load('chart-structure');const container=e.document.createElement('div');e.document.body.append(container);let focused=null,history=0;
 const instance=c.ChartStructure.mount({container,read:()=>({server_us:rows.at(-1).end_us}),bars:()=>rows.slice(-400),coordinate:t=>(t-base)/M,price:p=>400-p*2,dirty(){},preferences:()=>({length:2,liquidity:true}),viewport:()=>({from:rows.at(-80).start_us/1e6,to:rows.at(-1).start_us/1e6}),focus:t=>focused=t,history:()=>history++});
 container.querySelector('.structure-navigation button').click();assert(focused<rows.at(-80).start_us);assert.equal(history,0);container.querySelectorAll('.structure-navigation button').at(-1).click();assert.equal(history,1);instance.destroy();
});

test('swing help distinguishes fixed-time confirmation from trade and calendar bars',()=>{
 const e=environment(),c=e.context;e.load('chart-structure');const container=e.document.createElement('div');e.document.body.append(container);let frame='5m';const rows=candles([100,101,102]).map(x=>({...x,end_us:x.start_us+300e6}));
 const instance=c.ChartStructure.mount({container,read:()=>({timeframe:frame,server_us:Infinity}),bars:()=>rows,coordinate:()=>0,price:()=>0,dirty(){},preferences:()=>({length:2,swings:true})}),select=container.querySelector('[data-structure="length"]'),help=container.querySelector('.structure-swing-help');assert(help.textContent.includes('10 minutes'));
 frame='100t';select.onchange();assert(help.textContent.includes('completed trade bars; elapsed time varies'));assert(!help.textContent.includes('minutes'));
 frame='1M';select.onchange();assert(help.textContent.includes('calendar bars'));instance.destroy();
});
