const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
global.window=global;global.dispatchEvent=()=>{};global.fetch=undefined;
const nodes=[];global.document={createTextNode:text=>({text}),createElement:tag=>{const n={tag,append(){}};nodes.push(n);return n;}};
vm.runInThisContext(fs.readFileSync('gold_observatory/static/chart-liquidity.js','utf8'));
ChartLiquidity.mount({append(){}});const toggle=nodes.find(n=>n.id==='show-liquidity-heatmap');toggle.checked=true;toggle.onchange();
const start=1791288000000000,book={event_us:start,received_us:start,bids:[{price:4000,size:10}],asks:[{price:4001,size:20}],coverage:'top_15_snapshot'};
const state={instrument:'delta:PAXGUSD',timeframe:'1m',server_us:start,book};
ChartLiquidity.observe({...state,server_us:start+11e6});assert.equal(ChartLiquidity.samples(state.instrument).length,0);
ChartLiquidity.observe(state);ChartLiquidity.observe(state);assert.equal(ChartLiquidity.samples(state.instrument).length,1);
ChartLiquidity.observe({...state,instrument:'mt5:GOLD.i#'});assert.equal(ChartLiquidity.samples('mt5:GOLD.i#').length,0);
for(let i=1;i<650;i++)ChartLiquidity.observe({...state,server_us:start+i*1e6,book:{...book,event_us:start+i*1e6,received_us:start+i*1e6}});
assert.equal(ChartLiquidity.samples(state.instrument).length,600);
assert.equal(ChartLiquidity.samples('delta:BTCUSD').length,0);
global.ChartAppearance={palette:()=>({green:'#16886c',red:'#c93749'}),values:()=>({background:'#ffffff',text:'#203342',grid:'#d5dee6'})};
const current={...state,timeframe:'1h',server_us:start+649e6};
const view=ChartLiquidity.insetData(current);assert(view.fresh);assert.equal(view.samples.length,600);assert(view.high>4001&&view.low<4000);assert.equal(ChartLiquidity.insetData({...current,instrument:'delta:BTCUSD'}),null);
assert.equal(ChartLiquidity.insetData({...current,server_us:current.server_us+11e6}).fresh,false);
const rects=[],labels=[],ctx={save(){},restore(){},beginPath(){},rect(){},clip(){},strokeRect(){},setLineDash(){},fillRect(...r){rects.push(r);},fillText(t){labels.push(t);}};
// Hundreds of hourly bars compress all recent depth samples into a few pixels.
// The independently scaled inset must still render a readable 230+ pixel view.
ChartLiquidity.configure({showInset:true});
ChartLiquidity.paint(ctx,1600,600,{timeScale:()=>({options:()=>({barSpacing:3}),timeToCoordinate:()=>1200})},{priceToCoordinate:()=>400},current,[{start_us:start,end_us:start+3600e6}]);
ChartLiquidity.legend(ctx,1600,600,current);
assert(labels.some(t=>t.includes('Delta resting depth · LIVE')));assert(rects.some(r=>r[2]>=230&&r[3]>=190));assert(rects.filter(r=>r[0]>1280&&r[1]<240&&r[3]>=2&&r[3]<=8).length>=1000);
console.log('Sampled depth freshness, market isolation, deduplication and memory bound passed.');

(async()=>{
  toggle.checked=false;toggle.onchange();
  ChartLiquidity.observe({...state,server_us:start+650e6,book:{...book,event_us:start+650e6,received_us:start+650e6}});
  assert(ChartLiquidity.samples(state.instrument).some(b=>b.event_us===start+650e6)); // visibility does not gate collection.
  let calls=0;global.fetch=async()=>{calls++;return {ok:true,json:async()=>({samples:[{...book,event_us:start-86400e6,received_us:start-86400e6}],recent_samples:[],sampling_us:30e6})};};
  toggle.checked=true;toggle.onchange();
  const bars=[{start_us:start-86400e6,end_us:start-86340e6}];
  ChartLiquidity.requestHistory(state,bars,{from:0,to:0});
  await new Promise(r=>setImmediate(r));
  assert(ChartLiquidity.samples(state.instrument).some(b=>b.event_us===start-86400e6));
  ChartLiquidity.requestHistory({...state,server_us:start+1e6},bars,{from:0,to:0});assert.equal(calls,1);
  console.log('Recorded depth hydrates historical windows without requiring a new live book.');
})().catch(e=>{console.error(e);process.exitCode=1;});

ChartLiquidity.configure({minimum:21,showInset:false});
const before=rects.length;ChartLiquidity.paint(ctx,1600,600,{timeScale:()=>({options:()=>({barSpacing:3}),timeToCoordinate:()=>1200})},{priceToCoordinate:()=>400},current,[{start_us:start,end_us:start+3600e6}]);
assert.equal(rects.length,before); // orders smaller than explicit contract threshold are filtered.
assert.notEqual(ChartLiquidity.colour(10,20),ChartLiquidity.colour(20,20));
ChartLiquidity.configure({minimum:0});
// A missing price outside a top-15 window is unknown, not an absent order.
// Full-book absence inside its explicit display scope counts as an observation.
const full=(t,bids,extra={})=>({event_us:t,received_us:t,coverage:'full_book_checked',bids,asks:[{price:101,size:5}],...extra});
const earlier=full(start,[{price:100,size:10}]),later=full(start+5e6,[{price:100,size:15},{price:99.5,size:20},{price:90,size:1000}]);
let ranks=ChartLiquidity.rankedLevels([earlier,later],later.event_us);
const existing=ranks.find(l=>l.price===100),added=ranks.find(l=>l.price===99.5);
assert.equal(existing.seen,2);assert.equal(existing.samples,2);assert.equal(existing.delta,5);
assert.equal(added.seen,1);assert.equal(added.samples,2);assert.equal(added.delta,20);
assert(!ranks.some(l=>l.price===90));assert.equal(ChartLiquidity.rankedLevels([later],later.event_us+11e6).length,0);
ranks=ChartLiquidity.rankedLevels([{...earlier,coverage:'top_15_snapshot'},later],later.event_us);
assert.equal(ranks.find(l=>l.price===99.5).samples,1);
ranks=ChartLiquidity.rankedLevels([{...earlier,display_price_min:99.8,display_price_max:102},later],later.event_us);
assert.equal(ranks.find(l=>l.price===99.5).samples,1);
assert.equal(ChartLiquidity.rankedLevels([full(start,[])],start).length,0);
console.log('Liquidity ranking respects freshness, full versus sampled scope and net displayed changes.');
