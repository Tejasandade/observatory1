"use strict";
window.DepthClient=(()=>{
 const consumers=new Set();let timer=null,controller=null,busy=false;
 async function poll(){if(busy)return;const grouped=new Map();for(const c of consumers){if(!c.active())continue;const market=c.market();if(!market?.startsWith('delta:'))continue;if(!grouped.has(market))grouped.set(market,[]);grouped.get(market).push(c);}busy=true;try{for(const [instrument,items] of grouped){controller=new AbortController();const timeout=setTimeout(()=>controller?.abort(),5000);try{const r=await fetch('/api/depth-snapshot?instrument='+encodeURIComponent(instrument),{signal:controller.signal});if(!r.ok)continue;const p=await r.json();for(const c of items)if(consumers.has(c)&&c.active()&&c.market()===instrument)c.receive(p);}catch{}finally{clearTimeout(timeout);}}}finally{controller=null;busy=false;if(consumers.size)timer=setTimeout(poll,2000);}}
 return {subscribe(c){consumers.add(c);if(consumers.size===1)poll();return ()=>{consumers.delete(c);if(!consumers.size){clearTimeout(timer);controller?.abort();}};}};
})();
