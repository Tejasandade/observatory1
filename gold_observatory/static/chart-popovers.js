"use strict";
// Temporary menus only: content accordions keep their own open state.
window.ChartPopovers=(()=>{
 const entries=new Set(),menus='details.workbench-menu, details.tool-group, details.nav-more, #layout-menu, #drawing-controls, #chart-zone-controls, #footprint-note';
 const contains=(el,e)=>!!el&&(e.composedPath?.().includes(el)||el.contains(e.target));
 function register(entry){entries.add(entry);return ()=>entries.delete(entry);}
 function outside(e){
  const chartSwitch=e.target.closest?.('.workspace-chart-tab,.workspace-pane-name');
  for(const d of document.querySelectorAll(menus))if(d.open&&!(chartSwitch&&d.matches('.pane-quant-menu'))&&!contains(d,e)&&!contains(document.querySelector(d.id==='drawing-controls'?'#drawing-properties':d.id==='chart-zone-controls'?'#drawing-properties':'[data-popover-trigger="'+d.id+'"]'),e))d.open=false;
  for(const x of entries)if(x.visible()&&!(chartSwitch&&x.preserveOnChartSwitch)&&!contains(x.element,e)&&!(x.triggers?.()||[]).some(el=>contains(el,e))&&!(x.owners?.()||[]).some(el=>contains(el,e)))x.close();
 }
 document.addEventListener('pointerdown',outside,true);
 document.addEventListener('keydown',e=>{if(e.key!=='Escape')return;for(const d of document.querySelectorAll(menus))d.open=false;for(const x of entries)if(x.visible())x.close();});
 document.addEventListener('toggle',e=>{const d=e.target;if(!d.matches?.(menus)||!d.open)return;for(const other of document.querySelectorAll(menus))if(other!==d&&!other.contains(d)&&!d.contains(other))other.open=false;},true);
 return {register};
})();
