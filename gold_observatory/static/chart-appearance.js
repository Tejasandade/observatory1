"use strict";
window.ChartAppearance=(()=>{
  const key='observatory-appearance-v1',charts=new Set();
  const defaults={dark:{background:'#11191e',grid:'#1c272f',text:'#93a5b2',up:'#71cbb1',down:'#ec8d8d',wickUp:'#71cbb1',wickDown:'#ec8d8d',gold:'#d2b47b',blue:'#82b8ed'},light:{background:'#ffffff',grid:'#e3e9ee',text:'#425567',up:'#16886c',down:'#d44755',wickUp:'#16886c',wickDown:'#d44755',gold:'#92620e',blue:'#2569a5'}};
  let prefs={theme:'dark',custom:{}};try{prefs={...prefs,...JSON.parse(localStorage.getItem(key)||'{}')};}catch{}
  if(!['dark','light'].includes(prefs.theme))prefs.theme='dark';
  if(!prefs.custom||typeof prefs.custom!=='object'||Array.isArray(prefs.custom))prefs.custom={};
  const valid=v=>typeof v==='string'&&/^#[0-9a-f]{6}$/i.test(v);
  function values(){const base=defaults[prefs.theme],saved=prefs.custom?.[prefs.theme]||{};return Object.fromEntries(Object.entries(base).map(([k,v])=>[k,valid(saved[k])?saved[k]:v]));}
  function palette(){const v=values();return {green:v.up,red:v.down,gold:v.gold,blue:v.blue};}
  function resolve(v){return valid(v)?v:palette()[v]||palette().gold;}
  function contrast(col){const rgb=resolve(col).slice(1).match(/../g).map(v=>parseInt(v,16));return rgb[0]*.299+rgb[1]*.587+rgb[2]*.114>150?'#10191e':'#ffffff';}
  function applyChart(chart,series){const v=values();chart.applyOptions({...ChartClock.options(),layout:{background:{color:v.background},textColor:v.text},grid:{vertLines:{color:v.grid},horzLines:{color:v.grid}},crosshair:{vertLine:{labelBackgroundColor:prefs.theme==='light'?'#435568':'#34434f'},horzLine:{labelBackgroundColor:prefs.theme==='light'?'#435568':'#34434f'}}});series.applyOptions({upColor:v.up,downColor:v.down,wickUpColor:v.wickUp,wickDownColor:v.wickDown});}
  function apply(){document.documentElement.dataset.theme=prefs.theme;document.documentElement.style.colorScheme=prefs.theme;for(const [chart,series] of charts)applyChart(chart,series);try{localStorage.setItem(key,JSON.stringify(prefs));}catch{}window.dispatchEvent(new Event('chart-appearance-change'));}
  function register(chart,series){const item=[chart,series];charts.add(item);applyChart(chart,series);return ()=>charts.delete(item);}
  function mount(panel){const detail=document.createElement('details');detail.className='appearance-settings';detail.innerHTML='<summary>Theme & colours</summary><label>Workspace theme<select id="workspace-theme"><option value="dark">Dark</option><option value="light">Light</option></select></label><div class="appearance-colours"></div><button type="button" id="appearance-reset">Reset this theme</button><small>Saved on this browser. Drawing colours can also be chosen individually in Settings.</small>';
    panel.append(detail);const theme=detail.querySelector('select');theme.value=prefs.theme;
    const labels={up:'Up candle',down:'Down candle',wickUp:'Up wick',wickDown:'Down wick',background:'Chart background',grid:'Grid lines',text:'Axis text',gold:'Gold / levels',blue:'Blue / references'};
    const fill=()=>{const box=detail.querySelector('.appearance-colours');box.replaceChildren();for(const [name,label] of Object.entries(labels)){const row=document.createElement('label'),picker=document.createElement('input');picker.type='color';picker.value=values()[name];picker.dataset.appearance=name;picker.setAttribute('aria-label',label);row.append(document.createTextNode(label),picker);picker.oninput=()=>{prefs.custom||={};prefs.custom[prefs.theme]||={};prefs.custom[prefs.theme][name]=picker.value;apply();};box.append(row);}};
    theme.onchange=()=>{prefs.theme=theme.value;fill();apply();};detail.querySelector('button').onclick=()=>{prefs.custom[prefs.theme]={};fill();apply();};fill();ChartClock.mount(panel);
  }
  window.addEventListener('chart-clock-change',apply);apply();return {values,palette,resolve,contrast,register,mount,theme:()=>prefs.theme};
})();
