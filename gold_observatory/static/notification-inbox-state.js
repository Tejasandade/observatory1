"use strict";
// Bounded page-local activity; never an entry authority or account ledger.
window.NotificationInboxState={
 create(clock=()=>Date.now()){
  let items=[];const seen=new Set(),clean=v=>String(v??'').slice(0,2400);
  function push(a,test=false){
   const phase=a.notice_stage||a.stage||a.kind||'price',key=clean(a.id)+':'+phase;
   if(!test&&seen.has(key))return null;
   seen.add(key);if(seen.size>500)seen.delete(seen.values().next().value);
   const watch=a.kind==='setup'||a.kind==='signal'&&!['eligible','paper'].includes(a.notice_stage);
   const group=(a.kind==='signal'||a.kind==='setup')?(a.source==='thesis'?'thesis:':'setup:')+(a.source_id||a.id):'price:'+a.id,old=items.find(i=>i.group===group);
   const row={key,group,id:clean(a.id),source_id:clean(a.source_id||a.id),source:clean(a.source),kind:a.kind||'price',instrument:clean(a.instrument),timeframe:clean(a.timeframe),label:clean(a.label),reason:clean(a.reason),price:Number.isFinite(a.price)?a.price:null,basis:clean(a.basis),phase,watch,test,priority:test||!watch?'important':'watch',received:clock(),read:false,updates:(old?.updates||0)+1};
   items=[row,...items.filter(i=>i.group!==group&&clock()-i.received<86400000)].slice(0,60);return row;
  }
  return {push,items:()=>items.map(i=>({...i})),unread:()=>items.filter(i=>!i.read).length,read(key){const r=items.find(i=>i.key===key);if(r)r.read=true;},markAllRead(){items.forEach(i=>i.read=true);},clear(){items=[];}};
 }
};
