const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const context={window:{}};vm.runInNewContext(fs.readFileSync('gold_observatory/static/chart-live.js','utf8'),context);
const live=context.window.ChartLive,closed={start_us:0,end_us:60e6,complete:true,open:100,high:101,low:99,close:100,volume:0,volume_unit:'contracts'};
const forming={...closed,start_us:60e6,end_us:120e6,complete:false,volume:4};
assert.equal(live.bars([closed],{forming,server_us:90e6}).length,2);
assert.equal(live.bars([closed],{forming,server_us:120e6}).length,1);
assert.equal(live.bars([{...closed,start_us:60e6}],{forming,server_us:90e6}).length,1);
assert.equal(live.canUpdate(forming,[closed,{...forming,start_us:120e6,end_us:180e6}]),false);
assert.equal(live.canUpdate(forming,[closed,{...forming,complete:true},{...forming,start_us:120e6,end_us:180e6}]),true);
assert.equal(live.canUpdate(forming,[closed,forming]),true);
assert.match(live.legend(closed,'BTCUSD','1m'),/Vol 0 contracts/);
assert.match(live.legend(forming,'BTCUSD','1m'),/FORMING/);
assert.match(live.legend({...closed,volume_unit:'ticks',volume:143},'GOLD.i#','1m'),/Broker ticks 143/);
assert.match(live.legend({...closed,volume:null},'XAUUSD','1m'),/unavailable/);
assert.equal(live.countdown({forming,server_us:90e6},90e6),'Closes in 00:30');
assert.equal(live.countdown({forming,server_us:119e6},120e6),'Confirming next interval…');
assert.equal(live.countdown({forming,server_us:90e6},96e6),'Live updates paused');
assert.match(live.countdown({status:'offline'},90e6),/Archive/);
// Fresh trade updates to a forming price can coexist with an older REST volume
// seed; a price timer must not falsely treat that price as stale or volume as fresh.
assert.equal(live.priceFresh({forming:{...forming,received_us:89e6},server_us:90e6,rest_age_s:40},90e6),true);
assert.equal(live.priceFresh({forming:{...forming,received_us:70e6},server_us:90e6,rest_age_s:40},90e6),false);
assert.equal(live.priceFresh({forming,server_us:90e6,rest_age_s:1},90e6),true);
assert.equal(live.priceFresh({forming,server_us:90e6,rest_age_s:1,status:'offline'},90e6),false);
assert.equal(live.priceFresh({forming,server_us:90e6},90e6),false);
console.log('Live chart display invariants passed');
const partial={...closed,start_us:0,end_us:1000,complete:false,chart_preview:true,coverage_complete:false,chart_only:true,coverage_end_us:100,volume:10};
const calendarLive={server_us:400,chart_base_forming:{start_us:100,end_us:500,open:101,high:120,low:95,close:117,volume:6,received_us:400}};
const displayed=live.bars([partial],calendarLive);
assert.equal(displayed.length,1);assert.equal(displayed[0].volume,16);assert.equal(displayed[0].close,117);
assert.equal(partial.volume,10);assert.ok(live.legend(displayed[0],'PAXG','12M').includes('PARTIAL native history'));
// A short finalization gap must not remove the preview or move the price axis
// backward; only the separately confirmed candle can replace it.
const closing=live.bars([closed],{server_us:121e6},[closed,forming]);
assert.equal(closing.length,2);assert.equal(closing[1].awaiting_close,true);
assert.match(live.legend(closing[1],'PAXG','1m'),/AWAITING CONFIRMED CLOSE/);
const nextForming={...forming,start_us:120e6,end_us:180e6};
const nextBars=live.bars([closed],{forming:nextForming,server_us:122e6},closing);
assert.equal(nextBars.length,3);
const final=live.bars([closed,{...forming,complete:true,close:102}],{forming:nextForming,server_us:126e6},nextBars);
assert.equal(final.length,3);assert.equal(final[1].complete,true);assert.equal(final[1].close,102);
assert.equal(live.bars([closed],{server_us:181e6},closing).length,1); // bounded preview retention
const writes=[],fake={setData:x=>writes.push(['replace',x]),update:(x,historical)=>writes.push(['update',x,historical])};
assert.equal(live.sync(fake,nextBars,final),'update');
assert.equal(writes.length,1);assert.equal(writes[0][0],'update');assert.equal(writes[0][2],true);
