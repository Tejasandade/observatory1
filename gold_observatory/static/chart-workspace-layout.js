"use strict";
// The full workbench follows the selected tile. Tabs are keyed by tile position.
window.ChartWorkspaceLayout=(()=>{
 const workspace=document.getElementById('workspace'),grid=document.getElementById('chart-grid'),layout=document.getElementById('chart-layout'),primary=document.querySelector('.chart-panel');
 const shell=document.createElement('div');shell.className='workspace-chart-shell';grid.before(shell);shell.append(layout);
 const tabs=document.createElement('nav');tabs.className='workspace-chart-tabs';tabs.setAttribute('aria-label','Select chart for controls and drawing tools');layout.querySelector('#layout-menu').after(tabs);
 const mode=document.createElement('select');mode.className='workspace-view-mode';mode.setAttribute('aria-label','Multiple chart view');for(const [value,text] of [['tiles','Tiles'],['tabs','Tabs · full chart']])mode.append(new Option(text,value));layout.append(mode);
 const dock=document.createElement('div');dock.className='workspace-control-dock';dock.setAttribute('aria-label','Selected chart controls');shell.append(dock,grid);
 let scheduled=false,saved={};try{saved=JSON.parse(localStorage.getItem('candlex-workspace-view-v1')||'{}');}catch{}mode.value=saved.mode==='tabs'?'tabs':'tiles';
 const panels=()=>window.ChartGrid.ordered();
 const activeIndex=()=>panels().indexOf(primary);
 const tabButtons=[];
 const status=document.createElement('span');status.className='workspace-switch-status';status.setAttribute('role','status');status.hidden=true;dock.append(status);
 const editing=e=>e.target.closest?.('input,textarea,select,[contenteditable=true]');
 function persist(){try{localStorage.setItem('candlex-workspace-view-v1',JSON.stringify({mode:mode.value,selected:activeIndex()}));}catch{}}
 function identity(panel){const main=panel===primary,market=main?document.getElementById('instrument'):panel.querySelector('.pane-market'),frame=main?document.getElementById('timeframe-select'):panel.querySelector('.pane-frame'),symbol=market?.value?.split(':').slice(1).join(':')||'Chart';return {symbol,instrument:market?.value||'',frame:frame?.value||'',main};}
 function install(panel){if(panel.__workspaceCaption)return;panel.id=panel.id||'chart-pane-'+(panel===primary?'main':panel.dataset.pane);const caption=document.createElement('div');caption.className='workspace-pane-caption';const title=document.createElement('button');title.type='button';title.className='workspace-pane-name';title.onclick=()=>select(panel);title.ondblclick=()=>expand(panel);const full=document.createElement('button');full.type='button';full.className='workspace-pane-expand';full.title='Expand this chart / restore grid';full.setAttribute('aria-label',full.title);full.textContent='⛶';full.onclick=()=>expand(panel);
  const close=document.createElement('button');close.type='button';close.className='workspace-pane-expand';close.title='Close this chart';close.setAttribute('aria-label',close.title);close.textContent='×';
  close.onclick=async()=>{const all=panels(),index=all.indexOf(panel);if(panel!==primary){window.ChartGrid.close(panel);return;}if(await select(all[index+1]||all[index-1]))window.ChartGrid.close(panels()[index]);};
  caption.append(title,full,close);panel.prepend(caption);panel.__workspaceCaption=caption;
  if(panel===primary){
   const inspector=document.getElementById('toggle-inspector');
   if(inspector){const analysis=document.createElement('button');analysis.type='button';
    analysis.textContent='Analysis';analysis.title='Read setups and evidence for this chart';
    analysis.onclick=()=>openAnalysis(analysis);inspector.after(analysis);}
  }
 }
 async function expand(panel){
  const wasExpanded=grid.classList.contains('chart-maximized'),wasSelected=panel===primary;
  if(await select(panel)&&(!wasExpanded||wasSelected))document.getElementById('maximize-main')?.click();
 }
 async function select(panel){
  if(!panels().includes(panel)||window.ChartGrid.busy())return false;
  window.ChartFocus=primary.querySelector('#chart');
  status.hidden=true;
  if(panel===primary)return true;
  try{
   const next=identity(panel);
   for(const d of shell.querySelectorAll(menuSelector+',.chart-history-menu'))d.open=false;
   window.DeskPanels?.close?.(false);
   shell.setAttribute('aria-busy','true');primary.inert=true;
   status.textContent='Opening '+next.symbol+' · '+next.frame+'…';status.hidden=false;
   const switched=await window.ChartGrid.activate(panel);
   status.hidden=true;paint();persist();
   return switched;
  }catch(error){status.textContent=error.message;return false;}
  finally{primary.inert=false;shell.removeAttribute('aria-busy');}
 }
 function openAnalysis(source){
  if(window.ChartGrid.busy())return;
  if(!window.ChartGrid.ready()){status.textContent='Waiting for the selected chart’s market data.';status.hidden=false;return;}
  window.DeskPanels?.open('auto',source);
 }
 async function showSignal(instrument,frame){
  if(window.ChartGrid.busy())throw Error('Wait for the selected chart to load.');
  if(window.ChartDesk?.replay?.active?.()||window.ReplayWorkbench?.active?.())throw Error('Return this chart to live before opening a signal.');
  const market=document.getElementById('instrument');
  if(![...market.options].some(o=>o.value===instrument))throw Error('This market is unavailable.');
  if(market.value===instrument&&document.getElementById('timeframe-select').value===frame)return;
  market.value=instrument;await window.setFrame(frame);
 }
 function isVisible(panel){return !shell.classList.contains('workspace-tabs-view')&&!grid.classList.contains('chart-maximized')||panel===primary;}
 function paint(){const all=panels(),multi=all.length>1,tabbed=multi&&(mode.value==='tabs'||innerWidth<=800);
  shell.classList.toggle('workspace-multiple',multi);shell.classList.add('workspace-main-selected');shell.classList.toggle('workspace-tabs-view',tabbed);mode.hidden=!multi;tabs.hidden=!multi;dock.hidden=!multi;
  while(tabButtons.length>all.length)tabButtons.pop().remove();
  for(let i=0;i<all.length;i++){const p=all[i];install(p);const x=identity(p),selected=p===primary,caption=p.__workspaceCaption,text=(i+1)+' · '+x.symbol+' · '+x.frame;
   if(!tabButtons[i]){const tab=document.createElement('button');tab.type='button';tab.className='workspace-chart-tab';tab.onclick=()=>select(panels()[i]);tab.ondblclick=()=>expand(panels()[i]);tabs.append(tab);tabButtons.push(tab);}
   const tab=tabButtons[i];tab.setAttribute('aria-controls',p.id);
   p.classList.toggle('workspace-selected',selected);caption.querySelector('.workspace-pane-name').textContent=text;caption.querySelector('.workspace-pane-name').title=x.instrument+' · '+x.frame+' · Select chart; double-click to expand';caption.querySelector('.workspace-pane-expand').textContent=p.classList.contains('pane-maximized')?'↙':'⛶';if(tab.textContent!==text)tab.textContent=text;tab.title=x.instrument+' · '+x.frame;tab.setAttribute('aria-pressed',String(selected));tab.tabIndex=selected?0:-1;
   p.querySelector('.pane-number')?.replaceChildren(document.createTextNode(String(i+1)));p.__workspaceVisible=isVisible(p);
  }
  document.querySelector('.main-chart-label').textContent=multi?'Charts':'Main chart';document.getElementById('maximize-main').hidden=true; // Multi-chart captions own expand / restore; single charts already fill the workspace.
  if(!multi)for(const box of shell.querySelectorAll('.workspace-floating-menu')){box.classList.remove('workspace-floating-menu');for(const key of ['position','maxHeight','overflowY','left','right','top'])box.style[key]='';}
  geometry();window.ChartGrid?.visibilityChanged?.(isVisible);window.QuantDesk?.visibility?.(isVisible(primary));window.ChartLiquidity?.visibility?.(isVisible(primary));window.dispatchEvent(new Event('chart-workspace-layout'));requestAnimationFrame(geometry);
 }
 function geometry(){if(!shell.isConnected)return;const r=dock.getBoundingClientRect();workspace.style.setProperty('--chart-dock-left',r.left+'px');workspace.style.setProperty('--chart-dock-top',r.top+'px');workspace.style.setProperty('--chart-dock-width',r.width+'px');positionMenus();}
 const menuSelector='details.workbench-menu,details.tool-group,#drawing-controls,#chart-zone-controls';
 function positionMenus(){if(!shell.classList.contains('workspace-multiple'))return;for(const d of primary.querySelectorAll(menuSelector)){if(!d.open)continue;const summary=d.querySelector('summary'),box=d.querySelector('.display-settings,.tool-menu,.drawing-options,.zone-settings');if(!summary||!box)continue;const r=summary.getBoundingClientRect();box.classList.add('workspace-floating-menu');box.style.position='fixed';box.style.maxHeight=Math.max(100,innerHeight-24)+'px';box.style.overflowY='auto';box.style.left=Math.max(8,Math.min(r.left,innerWidth-box.offsetWidth-8))+'px';box.style.right='auto';const h=box.offsetHeight;box.style.top=(r.bottom+h+8<innerHeight?r.bottom+5:Math.max(8,r.top-h-5))+'px';}}
 function schedule(){if(scheduled)return;scheduled=true;requestAnimationFrame(()=>{scheduled=false;paint();});}
 document.addEventListener('pointerdown',e=>{const p=e.target.closest?.('.companion-canvas')?.closest('.companion-chart');if(p&&grid.contains(p)){e.preventDefault();e.stopImmediatePropagation();select(p);}},true);
 document.addEventListener('click',e=>{if(e.target.closest?.('#fullscreen-chart'))schedule();},true);
 document.addEventListener('change',e=>{if(e.target.matches?.('#instrument,#timeframe-select,.pane-market,.pane-frame'))schedule();},true);
 document.addEventListener('toggle',e=>{if(e.target.open&&e.target.matches?.(menuSelector))requestAnimationFrame(positionMenus);},true);
 document.addEventListener('scroll',geometry,true);window.addEventListener('resize',schedule);window.addEventListener('chart-space-change',schedule);
 document.addEventListener('keydown',e=>{if(editing(e))return;if(e.altKey&&!e.ctrlKey&&!e.metaKey&&/^[1-4]$/.test(e.key)){const i=Number(e.key)-1,panel=panels()[i];if(panel){e.preventDefault();select(panel);tabButtons[i]?.focus();}}else if(e.shiftKey&&e.key==='Enter'&&workspace.contains(document.activeElement)){e.preventDefault();expand(primary);}});
 tabs.addEventListener('keydown',e=>{if(!['ArrowLeft','ArrowRight'].includes(e.key))return;e.preventDefault();const all=panels(),i=(activeIndex()+(e.key==='ArrowRight'?1:-1)+all.length)%all.length;select(all[i]);tabButtons[i].focus();});
 mode.onchange=()=>{paint();persist();};new ResizeObserver(geometry).observe(dock);
 // ChartGrid calls changed after it has created or closed all requested panes.
 function changed(){schedule();}
 changed();return {changed,select,openAnalysis,showSignal,active:()=>primary,visible:isVisible,geometry,snapshot:()=>({mode:mode.value,selected:activeIndex()}),restore:value=>{mode.value=value.mode==='tabs'?'tabs':'tiles';paint();persist();}};
})();
