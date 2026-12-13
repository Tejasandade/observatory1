const {test}=require('node:test');const assert=require('node:assert/strict');
const {connect}=require('../gold_observatory/static/live-transport.js');
const flush=()=>new Promise(resolve=>setImmediate(resolve));
test('polls never overlap, closes discard late data, and session denial ends polling',async()=>{
 let calls=0,resolve,aborted=false,updates=[],revoked=0;const timers=new Map();let next=0;
 const schedule=(fn,ms)=>{timers.set(++next,{fn,ms});return next;},cancel=id=>timers.delete(id);
 const run=ms=>{const [id,t]=[...timers].find(([_,t])=>t.ms===ms);timers.delete(id);t.fn();};
 const fetcher=(_url,{signal})=>{calls++;signal.addEventListener('abort',()=>{aborted=true;});return new Promise(r=>resolve=r);};
 const live=connect({transport:'poll',url:'/snapshot',fetcher,schedule,cancel,onMessage:m=>updates.push(m),onRevoked:()=>revoked++});
 assert.equal(calls,1);assert.equal([...timers.values()].filter(t=>t.ms===1000).length,0);
 resolve({ok:true,json:async()=>({server_us:1})});await flush();assert.equal(updates.length,1);
 run(1000);assert.equal(calls,2);live.close();assert.ok(aborted);
 resolve({ok:true,json:async()=>({server_us:2})});await flush();assert.equal(updates.length,1);assert.equal(timers.size,0);
 connect({transport:'poll',url:'/snapshot',fetcher,schedule,cancel,onMessage:m=>updates.push(m),onRevoked:()=>revoked++});
 resolve({status:401,ok:false});await flush();assert.equal(revoked,1);assert.equal(timers.size,0);
});
test('SSE remains supported and closes on access revocation',()=>{
 let fake,updates=[],revoked=0;class Source{constructor(url){fake=this;this.url=url;}addEventListener(event,callback){this[event]=callback;}close(){this.closed=true;}}
 const live=connect({url:'/stream',Source,onMessage:m=>updates.push(m),onRevoked:()=>revoked++});
 fake.onmessage({data:'{"x":1}'});assert.deepEqual(updates,[{x:1}]);fake['access-revoked']();assert.equal(revoked,1);assert.ok(fake.closed);live.close();
});

test('reconnection aborts a stalled poll and discards its late response',async()=>{
 const pending=[],timers=new Map();let id=0,updates=[];
 const live=connect({transport:'poll',url:'/snapshot',fetcher:(_url,{signal})=>new Promise(resolve=>pending.push({resolve,signal})),schedule:(fn,ms)=>{timers.set(++id,{fn,ms});return id;},cancel:key=>timers.delete(key),onMessage:m=>updates.push(m)});
 live.reconnect();assert.equal(pending.length,2);assert.ok(pending[0].signal.aborted);
 pending[0].resolve({ok:true,json:async()=>({server_us:1})});await flush();assert.equal(updates.length,0);
 pending[1].resolve({ok:true,json:async()=>({server_us:2})});await flush();assert.deepEqual(updates,[{server_us:2}]);
 assert.equal([...timers.values()].filter(t=>t.ms===1000).length,1);live.close();
});

test('hidden tabs keep receiving snapshots and reconnect when visible', async () => {
 const document = new EventTarget();
 document.visibilityState = 'visible';
 globalThis.document = document;
 const pending = [], updates = [];
 const live = connect({
  transport: 'poll', url: '/snapshot',
  fetcher: (_url, {signal}) => new Promise(resolve => pending.push({resolve, signal})),
  onMessage: message => updates.push(message)
 });
 try {
  document.visibilityState = 'hidden';
  document.dispatchEvent(new Event('visibilitychange'));
  assert.equal(pending[0].signal.aborted, false);
  assert.equal(pending.length, 1);
  pending[0].resolve({ok: true, json: async () => ({server_us: 1})});
  await flush();
  assert.deepEqual(updates, [{server_us: 1}]);
  document.visibilityState = 'visible';
  document.dispatchEvent(new Event('visibilitychange'));
  assert.equal(pending.length, 2);
  pending[1].resolve({ok: true, json: async () => ({server_us: 2})});
  await flush();
  assert.deepEqual(updates, [{server_us: 1}, {server_us: 2}]);
 } finally {
  live.close();
  delete globalThis.document;
 }
});
