"use strict";
window.SignalCenterState={
 create(){
  let initialized=false,previousWatch=false;const seen=new Set();
  return {update(items,policy,now,watchEnabled=false){
   const result=[];
   for(const item of items){
    if(item.origin==='client_thesis')continue;
    const p=policy(item.id),step=item.readiness?.step,stage=item.stage==='paper_active'?'paper':p?.paper_entry_eligible?'eligible':watchEnabled?({retest:'watch',confirmation:'confirmation',entry_checks:'confirmed'}[step]||null):null;
    if(!stage)continue;
    const watch=['watch','confirmation','confirmed'].includes(stage);
    const economics=item.readiness?.economics?.status;
    if(watch&&(economics==='infeasible'||economics==='blocked'))continue;
    const key=item.id+':'+stage,known=seen.has(key);seen.add(key);
    if(initialized&&(!watch||previousWatch)&&!known&&Number.isFinite(item.updated_us)&&now-item.updated_us>=0&&now-item.updated_us<15e6&&p&&!p.assessment_stale)result.push({...item,notice_stage:stage});
   }
   // Limit session memory. Entries cannot be resurrected by a quote revision.
   if(seen.size>1000)for(const key of [...seen].slice(0,500))seen.delete(key);
   initialized=true;previousWatch=watchEnabled;return result;
  }};
 }
};
