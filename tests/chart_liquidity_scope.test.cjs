const test=require('node:test'),assert=require('node:assert/strict');
const {environment}=require('./chart_ui_adapter.cjs');
const base=1700000000000000;
function sample(t){return {event_us:t,received_us:t,coverage:'full_book_checked',bids:[{price:100,size:2000}],asks:[{price:101,size:1000}]};}
function setup(){const e=environment();e.load('chart-liquidity');const container=e.document.createElement('div');e.document.body.append(container);return {...e,container};}
function canvas(){const labels=[];return {labels,ctx:new Proxy({measureText:t=>({width:t.length*5}),fillText:t=>labels.push(t)},{get:(o,k)=>o[k]||(()=>{}),set:(o,k,v)=>(o[k]=v,true)})};}

test('current resting-order markers disappear when panning into old candles, even without pinned mode',()=>{
 const e=setup(),depth=e.context.ChartLiquidity;depth.mount(e.container);const toggle=e.container.querySelector('#show-liquidity-heatmap');toggle.checked=true;toggle.onchange();
 const s={instrument:'delta:PAXGUSD',timeframe:'1m',server_us:base+10e6};for(const offset of [0,5e6,10e6])depth.observe({...s,server_us:base+offset,book:sample(base+offset)});
 let view={from:base/1e6,to:base/1e6+60};const chart={timeScale:()=>({getVisibleRange:()=>view})},bars=[{start_us:base,end_us:base+60e6}],series={priceToCoordinate:p=>400-(p-100)*40};
 let c=canvas();depth.legend(c.ctx,1000,600,s,series,chart,bars);assert(c.labels.some(t=>t.startsWith('Bid resting ')));assert(c.labels.some(t=>t.startsWith('Ask resting ')));
 view={from:base/1e6-3600,to:base/1e6-1800};c=canvas();depth.legend(c.ctx,1000,600,s,series,chart,bars);assert(c.labels.some(t=>t.includes('current markers hidden')));assert(!c.labels.some(t=>/^(Bid|Ask) resting /.test(t)));
 view={from:base/1e6,to:base/1e6+60};c=canvas();depth.legend(c.ctx,1000,600,{...s,live:{server_us:base+30e6}},series,chart,bars);assert(!c.labels.some(t=>t.startsWith('Bid resting ')),'freshness uses the newer live clock');
 assert.equal(depth.rankedLevels([sample(base+30e6)],base).length,0,'future-clock books cannot look fresh');
});

test('depth controls and caches are scoped; a slow response cannot repopulate after cancellation',async()=>{
 const e=setup(),main=e.context.ChartLiquidity,pane=main.create({key:'pane-1',dirty(){}});main.mount(e.container);pane.mount(e.container);
 const a=e.container.querySelector('#show-liquidity-heatmap'),b=e.container.querySelector('#pane-1-show-liquidity-heatmap');a.checked=true;a.onchange();assert.equal(b.checked,false);
 let resolve,signal;e.context.fetch=(_,o)=>{signal=o.signal;return new Promise(r=>resolve=r);};
 const s={instrument:'delta:PAXGUSD',timeframe:'1m',server_us:base+60e6},rows=[{start_us:base,end_us:base+60e6,low:99,high:102}];
 main.requestHistory(s,rows,{from:0,to:0});assert(signal&&!signal.aborted);a.checked=false;a.onchange();assert(signal.aborted);resolve({ok:true,json:async()=>({samples:[sample(base)],recent_samples:[]})});await e.flush();assert.equal(main.samples(s.instrument).length,0);
 b.checked=true;b.onchange();assert.equal(a.checked,false);pane.configure({minimum:500});assert.equal(main.settings().minimum,0);assert.equal(pane.settings().minimum,500);pane.destroy();
});

test('hung recorded-depth requests have a deadline and become retryable',async()=>{
 const e=setup(),depth=e.context.ChartLiquidity;depth.mount(e.container);const toggle=e.container.querySelector('#show-liquidity-heatmap');toggle.checked=true;toggle.onchange();let timeout,signal,calls=0,clock=Date.now();e.context.Date=class extends Date{static now(){return clock;}};
 e.context.setTimeout=(fn,ms)=>{assert.equal(ms,12000);timeout=fn;return 1;};e.context.fetch=(_,o)=>{calls++;signal=o.signal;return new Promise((resolve,reject)=>signal.addEventListener('abort',()=>reject(Error('aborted'))));};
 const s={instrument:'delta:PAXGUSD',timeframe:'1m',server_us:base+60e6},rows=[{start_us:base,end_us:base+60e6,low:99,high:102}];depth.requestHistory(s,rows,{from:0,to:0});timeout();await e.flush();assert(signal.aborted);clock+=6000;depth.requestHistory(s,rows,{from:0,to:0});assert.equal(calls,2);depth.destroy();await e.flush();
});

test('disabled heatmaps release large samples while another visible consumer retains its history',()=>{
 const e=setup(),main=e.context.ChartLiquidity,pane=main.create({key:'other',dirty(){}});main.mount(e.container);pane.mount(e.container);const a=e.container.querySelector('#show-liquidity-heatmap'),b=e.container.querySelector('#other-show-liquidity-heatmap');a.checked=true;a.onchange();b.checked=true;b.onchange();
 const state={instrument:'delta:PAXGUSD',timeframe:'1m',server_us:base,book:sample(base)};pane.observe(state);for(let n=0;n<650;n++)main.observe({...state,server_us:base+n*1e6,book:sample(base+n*1e6)});assert.equal(main.samples(state.instrument).length,600);assert.equal(pane.samples(state.instrument).length,600);
 a.checked=false;a.onchange();assert.equal(main.samples(state.instrument).length,600,'another enabled consumer owns the full cache');b.checked=false;b.onchange();assert.equal(main.samples(state.instrument).length,12);assert.equal(pane.samples(state.instrument).length,12,'cached merged lists cannot retain discarded books');
 main.observe({...state,server_us:base+650e6,book:sample(base+650e6)});assert.equal(main.samples(state.instrument).length,12);assert.equal(main.samples(state.instrument).at(-1).event_us,base+650e6);pane.destroy();main.destroy();
});

test('hidden heatmaps release retained books and stop archive reads until visible',()=>{
 const e=setup(),depth=e.context.ChartLiquidity;depth.mount(e.container);const toggle=e.container.querySelector('#show-liquidity-heatmap');toggle.checked=true;toggle.onchange();
 const state={instrument:'delta:PAXGUSD',timeframe:'1m',server_us:base,book:sample(base)};
 for(let n=0;n<30;n++)depth.observe({...state,server_us:base+n*1e6,book:sample(base+n*1e6)});
 assert.equal(depth.samples(state.instrument).length,30);depth.visibility(false);assert.equal(depth.samples(state.instrument).length,12);
 let requests=0;e.context.fetch=()=>{requests++;throw Error('Hidden archive request');};depth.requestHistory(state,[{start_us:base,end_us:base+60e6,low:99,high:102}],{from:0,to:0});assert.equal(requests,0);
 depth.visibility(true);depth.observe({...state,server_us:base+30e6,book:sample(base+30e6)});assert.equal(depth.samples(state.instrument).length,13);depth.destroy();
});
