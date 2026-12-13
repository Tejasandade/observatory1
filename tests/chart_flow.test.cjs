const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
global.window=global;
vm.runInThisContext(fs.readFileSync('gold_observatory/static/chart-tools.js','utf8'));
vm.runInThisContext(fs.readFileSync('gold_observatory/static/chart-flow.js','utf8'));
const bars=Array.from({length:22},(_,i)=>({start_us:i*60000000,open:100,high:110,low:90,close:105,volume:100}));
let rows=ChartFlow.rows(bars,null,'pressure');
assert.equal(rows[0].up,75);assert.equal(rows[0].down,25);
assert.equal(rows[18].avg,null);assert.equal(rows[19].avg,100);
assert(rows.every(r=>r.up>=0&&r.down>=0&&r.up+r.down===r.total));
const flow={bars:[{start_us:bars[0].start_us,buy:3,sell:7,unknown:2,volume:12}]};
rows=ChartFlow.rows(bars,flow,'flow');
assert.equal(rows[0].up,3);assert.equal(rows[0].down,7);assert.equal(rows[0].unknown,2);assert.equal(rows[0].total,12);
assert.equal(rows[1].total,undefined);assert.equal(rows[19].avg,null);
assert.equal(rows[1].up,undefined); // never substitutes total candle volume for a missing tape bucket
assert.equal(rows[1].reported_total,100);
assert.equal(rows[1].display_total,100); // older total volume remains visible, separately
assert.equal(rows[19].display_avg,100);
assert.equal(rows[0].reported_total,100);
assert.equal(rows[0].total,12); // never replaces the measured subtotal with provider volume
rows=ChartFlow.rows([{...bars[0],volume:100,price_basis:'captured_trade_receipts'}],flow,'flow');
assert.equal(rows[0].reported_total,undefined); // receipt bars have no independently reported venue total
assert.equal(rows[0].display_total,12);
rows=ChartFlow.rows([{...bars[0],volume:null}],null,'flow');
assert.equal(rows[0].display_total,undefined);
rows=ChartFlow.rows([{...bars[0],volume:1}],flow,'flow');
assert.equal(rows[0].display_total,12); // mismatched captured quantities remain within scale
assert.equal(rows[0].reported_total,1);
rows=ChartFlow.rows([{...bars[0],volume:45,price_basis:'captured_trade_receipts'}],null,'flow');
assert.equal(rows[0].total,45);assert.equal(rows[0].up,undefined);
// Historical provider totals must be native visible histogram samples even
// when the trade tape has no coverage, and retain their exact quantities.
let histogram,primitive;
const nativeSeries={attachPrimitive:p=>{primitive=p;},setData:v=>{histogram=v;},priceToCoordinate:v=>v};
const activityChart={timeScale:()=>({getVisibleRange:()=>({from:0,to:22*60}),options:()=>({barSpacing:10}),timeToCoordinate:t=>t}),
  addSeries:()=>({setData(){},applyOptions(){}}),removeSeries(){}};
global.LightweightCharts={LineSeries:{}};
const activity=ChartFlow.activity(activityChart,nativeSeries,null);
activity.set(bars,flow,'flow');
assert(histogram.every(v=>v.value===100&&v.color!=='#00000000'));
activity.set([{...bars[0],volume:1}],flow,'flow');
assert.equal(histogram[0].value,1);assert.equal(primitive.autoscaleInfo(0,1).priceRange.maxValue,12);
activity.set([{...bars[0],volume:null}],null,'flow');
assert.deepEqual(histogram,[{time:0}]);
console.log('Chart flow conservation, positive split, unknown side and missing-window checks passed.');

// Detailed footprints hide full candle bodies; zooming out restores price candles.
let style={};const series={applyOptions:o=>Object.assign(style,o),options:()=>style};
ChartFlow.candleStyle(series,'footprint',110);assert.equal(style.upColor,'transparent');
ChartFlow.candleStyle(series,'footprint',30);assert.notEqual(style.upColor,'transparent');
ChartFlow.candleStyle(series,'footprint',110);
style.upColor='#abcdef';ChartFlow.candleStyle(series,'footprint',110);assert.equal(style.upColor,'transparent');
const painted=[],labels=[],ctx={save(){},restore(){},beginPath(){},rect(){},clip(){},moveTo(){},lineTo(){},stroke(){},setLineDash(){},strokeRect(){},fillRect(...r){painted.push(r)},fillText(t){labels.push(t)}};
const chart={timeScale:()=>({options:()=>({barSpacing:150}),timeToCoordinate:()=>150})},prices={priceToCoordinate:p=>500-p*30};
ChartFlow.footprint(ctx,500,500,chart,prices,{bars:[{start_us:1,bin_step:1,high:10,low:8,delta:5,cells:[{price:8,buy:5,sell:0,unknown:0}]}]},[{start_us:1,high:10,low:8,open:8,close:10},{start_us:2,high:10,low:8,open:10,close:8}]);
assert(painted.some(r=>r[3]===30)); // row fills its actual bin; no exposed candle body.
assert(!labels.includes('Split unavailable'));assert(labels.includes('—')); // unknown rows are distinct from captured zeros.
assert(painted.some(r=>r[2]===30)); // no-tape intervals retain a filled ordinary candle.

assert.equal(style.priceLineVisible,true);assert.notEqual(style.priceLineColor,'transparent');
const lines=[];const lineCtx={...ctx,moveTo:(x,y)=>lines.push([x,y]),lineTo:(x,y)=>lines.push([x,y])};
ChartFlow.priceLine(lineCtx,500,500,prices,[{close:10}]);assert.deepEqual(lines,[[0,200],[500,200]]);

ChartFlow.candleStyle(series,'footprint',110,{open:10,close:11});assert.equal(style.priceLineColor,ChartFlow.priceColour({open:10,close:11}));
const up=style.priceLineColor;ChartFlow.candleStyle(series,'footprint',110,{open:10,close:9});assert.notEqual(style.priceLineColor,up);
ChartFlow.priceLine(lineCtx,500,500,prices,[{open:11,close:10}]);assert.equal(lineCtx.strokeStyle,style.priceLineColor);
