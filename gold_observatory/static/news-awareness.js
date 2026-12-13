"use strict";
// Clock reminders and observed publications are deliberately separate states.
window.NewsAwareness={
 evaluate(payload,now,fresh){
  if(!fresh||!payload)return {state:'unavailable',label:'News · check source',notices:[]};
  const rows=new Map();
  for(const r of payload.notices||[]){
   if(r.kind==='published'&&now>=r.observed_us&&now<r.valid_until_us)rows.set(r.event_id,r);
   if(r.phase==='date_window'&&now>=r.at_us&&now<r.valid_until_us)rows.set(r.event_id,r);
  }
  // Include just-passed point times so the button changes at the release time,
  // without waiting for the next HTTP response.
  for(const r of [...(payload.upcoming||[]),...(payload.notices||[])]){
   if(r.kind!=='scheduled'||r.end_us>r.at_us||r.phase==='date_window')continue;
   if(now>=r.at_us-600e6&&now<r.at_us+300e6)rows.set(r.event_id,{...r,phase:now<r.at_us?'upcoming':'scheduled_now'});
  }
  const notices=[...rows.values()],live=notices.find(r=>r.phase==='scheduled_now'),next=notices.filter(r=>r.phase==='upcoming').sort((a,b)=>a.at_us-b.at_us)[0];
  if(live)return {state:'now',label:'News · scheduled now',notices};
  if(next)return {state:'soon',label:'News · '+Math.max(1,Math.ceil((next.at_us-now)/60e6))+'m',notices};
  if(notices.some(r=>r.phase==='published'))return {state:'published',label:'News · new release',notices};
  if(notices.length)return {state:'window',label:'News · date window',notices};
  return {state:'idle',label:'News',notices};
 }
};
