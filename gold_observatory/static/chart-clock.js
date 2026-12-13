"use strict";
// Display-only formatting. Never shift candle timestamps or session boundaries.
window.ChartClock=(()=>{
  const key='observatory-chart-clock-v1';let prefs={zone:'UTC',hour12:false},cache=new Map();
  try{prefs={...prefs,...JSON.parse(localStorage.getItem(key)||'{}')};}catch{}
  if(!['UTC','Asia/Kolkata'].includes(prefs.zone))prefs.zone='UTC';prefs.hour12=prefs.hour12===true;
  const label=()=>prefs.zone==='UTC'?'UTC':'IST';
  function date(t){return typeof t==='number'?new Date(t*1000):typeof t==='string'?new Date(t+'T00:00:00Z'):new Date(Date.UTC(t.year,t.month-1,t.day));}
  function fmt(d,options){const key=JSON.stringify(options);let formatter=cache.get(key);if(!formatter){formatter=new Intl.DateTimeFormat('en-US',{timeZone:prefs.zone,...options});cache.set(key,formatter);}return formatter.format(d);}
  function shortTime(us,seconds=true){return fmt(new Date(us/1000),{hour:prefs.hour12?'numeric':'2-digit',minute:'2-digit',...(seconds?{second:'2-digit'}:{}),hourCycle:prefs.hour12?'h12':'h23'});}
  function format(us){if(!us)return '—';return fmt(new Date(us/1000),{year:'numeric',month:'short',day:'2-digit'})+' '+shortTime(us)+' '+label();}
  function range(start,end){const a=new Date(start/1000),b=new Date(end/1000),day={weekday:'short',month:'short',day:'2-digit'},date={year:'numeric',month:'2-digit',day:'2-digit'};return fmt(a,day)+' '+shortTime(start,false)+' – '+(fmt(a,date)===fmt(b,date)?'':fmt(b,day)+' ')+shortTime(end,false)+' '+label();}
  function tick(t,type){const d=date(t);return type===0?fmt(d,{year:'numeric'}):type===1?fmt(d,{month:'short'}):type===2?fmt(d,{day:'numeric',month:'short'}):shortTime(d.getTime()*1000,type===4);}
  const options=()=>({localization:{locale:'en-US',timeFormatter:t=>format(date(t).getTime()*1000)},timeScale:{tickMarkFormatter:tick,tickMarkMaxCharacterLength:12}});
  function update(){cache.clear();try{localStorage.setItem(key,JSON.stringify(prefs));}catch{}window.dispatchEvent(new Event('chart-clock-change'));}
  function mount(panel){const detail=document.createElement('details');detail.className='appearance-settings';detail.innerHTML='<summary>Time zone & clock</summary><label>Display time zone<select id="chart-time-zone"><option value="UTC">UTC</option><option value="Asia/Kolkata">India · IST (UTC+05:30)</option></select></label><label>Clock format<select id="chart-hour-format"><option value="24">24-hour</option><option value="12">12-hour · AM/PM</option></select></label><small>Applies to chart axes, crosshair, inspector and displayed timestamps. Candle boundaries, stored data and inputs labelled UTC stay in UTC.</small>';panel.append(detail);const zone=detail.querySelector('#chart-time-zone'),hour=detail.querySelector('#chart-hour-format');zone.value=prefs.zone;hour.value=prefs.hour12?'12':'24';zone.onchange=()=>{prefs.zone=zone.value;update();};hour.onchange=()=>{prefs.hour12=hour.value==='12';update();};}
  window.addEventListener?.('storage',event=>{if(event.key!==key)return;try{const saved=JSON.parse(event.newValue||'{}');prefs={zone:['UTC','Asia/Kolkata'].includes(saved.zone)?saved.zone:'UTC',hour12:saved.hour12===true};cache.clear();window.dispatchEvent(new Event('chart-clock-change'));}catch{}});
  return {format,range,shortTime,label,tick,options,mount,values:()=>({...prefs})};
})();
