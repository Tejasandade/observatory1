const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
(async()=>{
 const elements=new Map();
 function element(id){if(!elements.has(id))elements.set(id,{id,innerHTML:'',textContent:'',hidden:false,disabled:false,open:false,value:'',before(){},querySelectorAll:()=>[],getClientRects:()=>[{}]});return elements.get(id);}
 const form=element('autonomous-cost-form');form.elements={allowance:{},minimum_rr:{},paper_enabled:{},label:{}};
 element('autonomous-history').open=true;element('autonomous-history-scope').value='paper';
 let now=10000;const pending=[];
 const escape=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const ctx={window:{addEventListener(){},SignalPolicyDesk:{render(){}}},document:{activeElement:null,createElement:()=>element('outlook'),querySelector:()=>element('history-link')},
  $:element,serverOffset:0,Date:{now:()=>now},esc:escape,num:x=>x==null?'—':String(x),human:x=>String(x??'').replaceAll('_',' '),utc:x=>String(x??''),
  fetch:url=>new Promise(resolve=>pending.push({url,resolve}))};
 vm.createContext(ctx);vm.runInContext(fs.readFileSync('gold_observatory/static/autonomous-desk.js','utf8'),ctx);
 const api=ctx.window.AutonomousDesk;
 function render(m){api.render({instrument:m,live:{autonomous:{server_us:now*1000,status:'live',supported:true,frames:[],items:[]}}});}
 function answer(i,items,summary={paper_trades:1,resolved:0,unknown:1,open:0}){const q=new URL(pending[i].url,'http://fixture').searchParams;pending[i].resolve({ok:true,json:async()=>({items,summary,next_cursor:null,instrument:q.get('instrument'),scope:q.get('scope')})});}
 const btc={id:'btc-old',instrument:'delta:BTCUSD',side:'long',timeframe:'1h',family:'break_retest',stage:'suspended',updated_us:1,reason:'<img src=x> tracking interrupted',plan:{stop:99,target:103},paper:{entry:100}};
 render('delta:BTCUSD');assert.equal(pending.length,1);assert.ok(pending[0].url.includes('delta%3ABTCUSD')&&pending[0].url.includes('scope=paper'));
 assert.ok(!element('autonomous-history-items').innerHTML.includes('No recorded paper admissions'),'Unloaded history must not claim an empty archive');
 render('delta:PAXGUSD');assert.equal(pending.length,2,'Switching with history open starts the new asset request');
 answer(0,[btc]);await new Promise(setImmediate);assert.ok(!element('autonomous-history-items').innerHTML.includes('btc-old'),'Old asset response must be discarded');
 answer(1,[{...btc,id:'paxg-old',instrument:'delta:PAXGUSD'}]);await new Promise(setImmediate);
 render('delta:BTCUSD');assert.equal(pending.length,3);
 answer(2,[btc]);await new Promise(setImmediate);
 assert.ok(element('autonomous-history-items').innerHTML.includes('Outcome unknown — tracking interrupted'));
 assert.ok(element('autonomous-history-items').innerHTML.includes('&lt;img')&&!element('autonomous-history-items').innerHTML.includes('<img'));
 assert.ok(element('autonomous-history-message').textContent.includes('0 resolved · 1 unknown'));
 element('autonomous-history-scope').value='all';element('autonomous-history-scope').onchange();assert.ok(pending[3].url.includes('scope=all')&&pending[3].url.includes('before=0'));
 answer(3,[{...btc,id:'rejected',paper:undefined,stage:'cancelled'}]);await new Promise(setImmediate);
 now+=31000;render('delta:BTCUSD');assert.equal(pending.length,5,'An open first page refreshes without toggling the panel');
 console.log('Paper journal reloads on asset/scope changes, discards stale responses, displays interrupted BTC trades, escapes text and refreshes an open first page.');
})().catch(error=>{console.error(error);process.exitCode=1;});
