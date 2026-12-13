"use strict";
window.SignalInbox=(()=>{
 const actionable=new Set(['entry_candidate','confirmed','qualified','paper_active','target_reached','stopped','stop_reached','time_exit','ambiguous','unknown_gap']);
 function create(){const markets=new Map();
  function update(market,category,rows){
   const key=market+'/'+category,box=markets.get(key)||{seen:new Map(),unread:new Map()};
   for(const r of rows){const stage=r.stage||r.status||'',version=String(r.version||'')+':'+stage;
    const previous=box.seen.get(r.id);
    if(previous!==version&&(previous!==undefined||actionable.has(stage)))box.unread.set(r.id,{id:r.id,stage});
    box.seen.set(r.id,version);
   }
   markets.set(key,box);return box.unread.size;
  }
  function read(market,category){markets.get(market+'/'+category)?.unread.clear();}
  function count(market,category){return markets.get(market+'/'+category)?.unread.size||0;}
  return {update,read,count};
 }
 return {create};
})();
