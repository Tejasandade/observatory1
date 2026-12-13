"use strict";
// Finite requests allow live browser previews through tunnels without SSE.
(function(root){
 function connect({transport='sse',url,onMessage,onRevoked,onState,fetcher=root.fetch.bind(root),Source=root.EventSource,schedule=root.setTimeout.bind(root),cancel=root.clearTimeout.bind(root)}){
  let closed=false,timer=null,controller=null,stream=null,generation=0,reconnect=()=>{};
  const hidden=()=>root.document?.visibilityState==='hidden';
  function suspend(){generation++;cancel(timer);timer=null;controller?.abort();controller=null;stream?.close();stream=null;}
  if(transport==='poll'){
   async function poll(){
    if(closed)return;
    const requestGeneration=++generation,requestController=new AbortController();controller=requestController;
    const timeout=schedule(()=>requestController.abort(),8000);
    try{
     const response=await fetcher(url,{signal:controller.signal,cache:'no-store'});
     if(closed||requestGeneration!==generation)return;
     if(response.status===401){closed=true;onState?.({state:'revoked'});onRevoked?.();return;}
     if(response.ok){const message=await response.json();if(!closed&&requestGeneration===generation){onState?.({state:'healthy'});onMessage(message);}}
     else onState?.({state:'retrying',reason:'http',status:response.status});
    }catch{if(!closed&&requestGeneration===generation)onState?.({state:'retrying',reason:root.navigator?.onLine===false?'offline':'network_or_timeout'});}
    finally{cancel(timeout);if(requestGeneration===generation){controller=null;if(!closed)timer=schedule(poll,1000);}}
   }
   reconnect=()=>{if(closed)return;suspend();poll();};
   poll(); // Schedule again only after completion: never overlap requests.
  }else{
   reconnect=()=>{if(closed)return;const streamGeneration=++generation;stream?.close();stream=new Source(url);
    stream.onmessage=e=>{try{if(!closed&&streamGeneration===generation){onState?.({state:'healthy'});onMessage(JSON.parse(e.data));}}catch{}};
    stream.addEventListener('access-revoked',()=>{if(streamGeneration!==generation)return;stream.close();closed=true;onRevoked?.();});};
   reconnect();
  }
  const visibilityChanged=()=>{if(!hidden())reconnect();};
  root.addEventListener?.('online',reconnect);root.document?.addEventListener?.('visibilitychange',visibilityChanged);
  return {reconnect,close(){closed=true;suspend();root.removeEventListener?.('online',reconnect);root.document?.removeEventListener?.('visibilitychange',visibilityChanged);}};
 }
 root.LiveTransport={connect};
 if(typeof module==='object')module.exports=root.LiveTransport;
})(typeof window==='object'?window:globalThis);
