const {test}=require('node:test'),assert=require('node:assert/strict');
const lens=require('../gold_observatory/static/forecast-lens.js');
test('future hover selects a horizon and chart levels preserve market context',()=>{
 const run={points:[{start_us:10},{start_us:20},{start_us:30}]};
 assert.equal(lens.nearest(run,21,t=>t).start_us,20);
 const values=lens.levels({levels:[{id:'a',label:'support',lower:100,upper:100}],drawings:[{id:'b',kind:'horizontal',anchors:[{price:105}],label:'watch'},{id:'c',kind:'trend',anchors:[{price:200}]}]});
 assert.deepEqual(values.map(v=>v.price),[100,105]);
});
test('paint keeps full scenario paths distinct and does not require synthetic OHLC points',()=>{
 let lines=0;const ctx=new Proxy({},{get:(_,key)=>()=>{if(key==='lineTo')lines++;},set:()=>true});
 const points=[1,2,3].map(step=>({step,start_us:step*10,end_us:step*10+10,close:100+step,lower:98,upper:105,inner_lower:99,inner_upper:104,unopened_at_issue:step>=2}));
 const run={origin_end_us:10,reference_close:100,issued_us:11,points,scenarios:[{id:'up',share:.5,points:points.map(p=>({...p,open:100,high:105,low:98}))}]};
 lens.paint(ctx,600,400,run,{coordinate:t=>t,price:p=>400-p},{palette:{blue:'#82b8ed',gold:'#d2b47b',green:'#71cbb1',red:'#ec8d8d'},now:12,ghosts:true});
 assert.ok(lines>10);
});
test('projected closes use interval ends while the current anchor uses the completed-minute cutoff',()=>{
 const moves=[],lines=[];
 const ctx=new Proxy({},{get:(_,k)=>(...args)=>{if(k==='moveTo')moves.push(args);if(k==='lineTo')lines.push(args);},set:()=>true});
 const run={origin_end_us:10,as_of_us:14,mark:100,issued_us:14,
  points:[{step:2,start_us:20,end_us:30,close:103,lower:98,upper:110,unopened_at_issue:true}],scenarios:[]};
 lens.paint(ctx,600,400,run,{coordinate:t=>t,price:p=>p},{palette:{blue:'#123456',gold:'#123456'},now:14});
 assert.ok(moves.some(([x,y])=>x===14&&y===100));
 assert.ok(lines.some(([x,y])=>x===30&&y===103));
 assert.ok(!lines.some(([x,y])=>x===20&&y===103));
 assert.equal(lens.nearest({points:[{start_us:10,end_us:20},{start_us:20,end_us:30}]},21,t=>t).end_us,20);
});

test('held windows keep the issued curve behind elapsed candles and mark observed misses at their actual close',()=>{
 const lines=[],arcs=[],labels=[];
 const ctx=new Proxy({},{get:(_,k)=>(...args)=>{if(k==='lineTo')lines.push(args);if(k==='arc')arcs.push(args);if(k==='fillText')labels.push(args[0]);},set:()=>true});
 const run={issued_us:11,origin_end_us:10,reference_close:100,points:[
  {step:2,start_us:20,end_us:30,close:103,lower:98,upper:110,unopened_at_issue:true},
  {step:3,start_us:30,end_us:40,close:105,lower:98,upper:112,unopened_at_issue:true}]};
 lens.paint(ctx,600,400,run,{coordinate:t=>t,price:p=>p},{palette:{blue:'#123456',gold:'#abcdef',red:'#ff0000'},now:35,fixed:true,scenario:'none',observations:[{step:2,end_us:30,close:115,inside:false}]});
 assert.ok(lines.some(([x,y])=>x===30&&y===103));assert.ok(arcs.some(([x,y])=>x===30&&y===115));
 assert.ok(labels.some(t=>t.startsWith('Held window · issued')));
});
