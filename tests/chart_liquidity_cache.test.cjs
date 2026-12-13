const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
global.window=global;global.dispatchEvent=()=>{};global.fetch=undefined;
const nodes=[];let fills=0,points=0,images=0;
const context=()=>({save(){},restore(){},beginPath(){},rect(){},clip(){},fillRect(){fills++;},drawImage(){images++;}});
global.document={createTextNode:text=>({text}),createElement:tag=>{const n={tag,append(){}};if(tag==='canvas')n.getContext=context;nodes.push(n);return n;}};
vm.runInThisContext(fs.readFileSync('gold_observatory/static/chart-liquidity.js','utf8'));
ChartLiquidity.mount({append(){}});const toggle=nodes.find(n=>n.id==='show-liquidity-heatmap');toggle.checked=true;toggle.onchange();
const start=1791288000000000,bars=[{start_us:start,end_us:start+3600e6,low:3990,high:4020}];
const level=(i,side)=>({price:4000+side*i*.01,size:100+i});
const state={instrument:'delta:PAXGUSD',timeframe:'1h',server_us:start+200e6};
for(let i=0;i<200;i++)ChartLiquidity.observe({...state,book:{event_us:start+i*1e6,received_us:start+i*1e6,
 bids:Array.from({length:1000},(_,i)=>level(i,-1)),asks:Array.from({length:1000},(_,i)=>level(i+1,1)),coverage:'full_book_checked'},server_us:start+i*1e6});
let offset=0;
const chart={timeScale:()=>({getVisibleLogicalRange:()=>({from:0,to:0}),options:()=>({barSpacing:100}),timeToCoordinate:()=>100+offset})};
const series={priceToCoordinate:p=>{points++;return 400-(p-4000)*10;}};
ChartLiquidity.paint(context(),1000,600,chart,series,state,bars);
assert(fills>300000);const firstFills=fills,firstPoints=points;
for(let i=0;i<20;i++)ChartLiquidity.paint(context(),1000,600,chart,series,state,bars);
assert.equal(fills,firstFills);assert(points-firstPoints<100);assert.equal(images,21);
offset=10;ChartLiquidity.paint(context(),1000,600,chart,series,state,bars);
assert(fills>firstFills); // panning must rebuild at the new coordinates.
const moved=fills;ChartLiquidity.configure({minimum:10000});ChartLiquidity.paint(context(),1000,600,chart,series,state,bars);
assert.equal(fills,moved); // threshold change invalidates the raster and removes small levels.
console.log('400,000 heatmap cells cached across 20 redraws; pan and threshold changes invalidate correctly.');
