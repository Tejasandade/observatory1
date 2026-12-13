"use strict";
// Persistent canvas space controls. History remains reachable in every layout.
window.ChartSpace=(()=>{
 const layout=document.getElementById('chart-layout'),header=document.querySelector('header.app-header'),workspace=document.getElementById('workspace');
 function history(panel,container,selector){const contents=panel.querySelector(selector);if(!contents)return;const menu=document.createElement('details');menu.className='workbench-menu chart-history-menu';menu.innerHTML='<summary title="Load older candles or jump to a date">History</summary>';menu.append(contents);container.append(menu);}
 history(document.querySelector('.chart-panel'),layout,'.history-navigation');
 const settings=document.createElement('a');settings.href='/settings';settings.textContent='Settings';settings.className='chart-settings-link';settings.title='All Candlex settings';layout.append(settings);
 const toggle=document.createElement('button');toggle.id='toggle-app-header';toggle.type='button';layout.append(toggle);
 const restore=document.createElement('button');restore.id='restore-app-header';restore.type='button';restore.textContent='▤ Show header';restore.title='Restore navigation and account controls · Alt+H';document.body.append(restore);
 let hidden=false;try{hidden=localStorage.getItem('candlex-header-hidden-v1')==='true';}catch{}
 function resize(){const top=workspace.getBoundingClientRect().top,r=layout.getBoundingClientRect();document.body.style.setProperty('--workspace-height',Math.max(240,innerHeight-Math.max(0,top)-10)+'px');restore.hidden=!hidden||(r.top<innerHeight&&r.bottom>0);window.dispatchEvent(new Event('chart-space-change'));}
 function apply(){document.body.classList.toggle('app-header-hidden',hidden);header.hidden=hidden;toggle.textContent=hidden?'Show header':'Hide header';toggle.title='Toggle navigation header · Alt+H';toggle.setAttribute('aria-expanded',String(!hidden));restore.hidden=!hidden;try{localStorage.setItem('candlex-header-hidden-v1',String(hidden));}catch{}requestAnimationFrame(resize);}
 toggle.onclick=restore.onclick=()=>{hidden=!hidden;apply();};
 document.addEventListener('keydown',e=>{if(e.altKey&&!e.ctrlKey&&!e.metaKey&&e.key.toLowerCase()==='h'&&!e.target.closest('input,textarea,select,[contenteditable=true]')){e.preventDefault();hidden=!hidden;apply();}});
 window.addEventListener('resize',resize);window.addEventListener('scroll',resize);window.addEventListener('runtime-status-change',()=>requestAnimationFrame(resize));window.addEventListener('hashchange',()=>requestAnimationFrame(resize));new ResizeObserver(resize).observe(header);
 apply();return {resize,history};
})();
