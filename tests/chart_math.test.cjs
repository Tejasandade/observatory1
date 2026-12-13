const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const ctx={window:{}};vm.createContext(ctx);vm.runInContext(fs.readFileSync('gold_observatory/static/chart-math.js','utf8'),ctx);
const M=ctx.window.ChartMath;
const bars=Array.from({length:60},(_,i)=>({start_us:i*60e6,end_us:(i+1)*60e6,close:i+1}));
const first=M.ema(bars.slice(0,30),20),longer=M.ema(bars,20);
assert.equal(first[18].value,undefined);assert.equal(first[19].value,10.5);
assert.deepEqual(JSON.parse(JSON.stringify(first)),JSON.parse(JSON.stringify(longer.slice(0,30)))); // no future repaint
const gap=[...bars.slice(0,25),...bars.slice(26)];assert.equal(M.ema(gap,20)[25].value,undefined);
assert.equal(M.position(4000,3990,2).target,4020);assert.equal(M.position(4000,4010,3).target,3970);
const merged=M.merge({candles:bars,features:bars.map(c=>({bar_start_us:c.start_us,old:true})),open_interest:[]},{candles:[{...bars[59],close:123}],features:[{bar_start_us:bars[59].start_us,corrected:true}]},40);
assert.equal(merged.candles.length,40);assert.equal(merged.candles.at(-1).close,123);assert.equal(merged.features.at(-1).corrected,true);assert.equal(merged.candles[0].start_us,bars[20].start_us);
// Calendar summaries and imported price pages have no analytical features.
// They must survive both the second history merge and later live polling.
const priceOnly=M.merge({}, {candles:bars.slice(0,4),features:[]});
const pricePoll=M.merge(priceOnly,{candles:[],features:[]});
assert.equal(pricePoll.candles.length,4);assert.equal(pricePoll.features[0],undefined);
const withEvidence=M.merge(pricePoll,{candles:[bars[3]],features:[{bar_start_us:bars[3].start_us,confirmed:true}]});
assert.equal(withEvidence.features[3].confirmed,true);
assert.equal(M.merge(withEvidence,{candles:[],features:[]}).candles.length,4);
const measured=M.measurement({time_us:bars[0].start_us,price:100},{time_us:bars[5].start_us,price:110},bars);
assert.equal(measured.bars,6);assert.equal(measured.seconds,300);assert.ok(Math.abs(measured.percent-10)<1e-10);
assert.equal(measured.pips,100);assert.equal(measured.ticks,null);
const units=M.measurement({time_us:0,price:4000},{time_us:60e6,price:3999},bars,.01,.1);
assert.equal(units.pips,-100);assert.equal(units.ticks,-10);
const manual=M.position(4000,3990,2,4030,'long');assert.equal(manual.multiple,3);assert.equal(manual.valid,true);
assert.equal(M.position(4000,3995,2,4030,'long').target,4030); // stop changes independently
assert.equal(M.position(4001,3990,2,4030,'long').target,4030); // entry changes independently
assert.equal(M.position(4000,4010,2,3975,'short').multiple,2.5);
assert.equal(M.position(4000,3990,2,3980,'long').valid,false);
assert.equal(M.position(4000,3990,2,4030,'short').valid,false);
const fib=M.fib({price:100},{price:200},[0,.5,1,1.618]);
assert.deepEqual(JSON.parse(JSON.stringify(fib)),[{ratio:0,price:200},{ratio:.5,price:150},{ratio:1,price:100},{ratio:1.618,price:38.19999999999999}]);
assert.equal(M.fib({price:200},{price:100},[.5])[0].price,150);
assert.equal(M.segmentDistance({x:5,y:3},{x:0,y:0},{x:10,y:0}),3);
assert.equal(M.segmentDistance({x:11,y:0},{x:0,y:0},{x:10,y:0}),1);
assert.equal(M.segmentDistance({x:0,y:0},{x:0,y:0},{x:0,y:0}),0);
assert.equal(M.ema(bars,1)[0].value,bars[0].close);
assert.throws(()=>M.ema(bars,2.5));assert.throws(()=>M.ema(bars,0));assert.throws(()=>M.ema(bars,501));
console.log('Chart math checks passed: causal custom EMA, gaps, bounded history, plans, Fib anchors and hit geometry.');
const flow=M.mergeFlow({bars:[{start_us:1,volume:10},{start_us:2,volume:20}],gaps:[]},{bars:[{start_us:2,volume:21},{start_us:3,volume:30}],gaps:[]});
assert.equal(flow.bars.length,3);assert.equal(flow.bars[0].volume,10);assert.equal(flow.bars[1].volume,21);
assert.equal(M.mergeFlow(flow,{bars:[{start_us:4,volume:40}],gaps:[]},2).bars[0].start_us,3);
