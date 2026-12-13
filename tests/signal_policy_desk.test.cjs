const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
(async()=>{
 let now=10000,resolve,calls=0,tick;const box={getClientRects:()=>[{}]},document={hidden:false,createElement:()=>box,getElementById:()=>({before(){}})};
 const context={window:{dispatchEvent(){}},document,Date:{now:()=>now},AbortController,Event,
  fetch:()=>{calls++;return new Promise(r=>resolve=r);},setTimeout:()=>1,clearTimeout(){},setInterval:f=>tick=f};
 vm.createContext(context);vm.runInContext(fs.readFileSync('gold_observatory/static/signal-policy-desk.js','utf8'),context);
 const api=context.window.SignalPolicyDesk,p=api.render();now=14000;
 resolve({ok:true,json:async()=>({server_us:1e9,assessment:{mode:'normal',reasons:[]},items:[{id:'s',policy:{status:'normal',paper_entry_eligible:true,watch_conditions_eligible:true,valid_until_us:1e9+5e6}}]})});await p;
 assert.equal(api.policy('s').paper_entry_eligible,true);
 now=16000;const retry=api.render();assert.equal(api.policy('s').paper_entry_eligible,false,'An in-flight refresh cannot rejuvenate the old assessment');
 assert.equal(api.policy('s').watch_conditions_eligible,false);resolve({ok:false});await retry;assert.equal(api.policy('s'),null);
 document.hidden=true;tick();assert.equal(calls,2,'Background tabs do not poll account checks');
 console.log('Delayed responses count transit time; expired approvals stay blocked during refresh; failure clears approval; background polling pauses.');
})().catch(e=>{console.error(e);process.exitCode=1;});
