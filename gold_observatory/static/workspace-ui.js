"use strict";
// Group secondary destinations without changing their URLs or existing hooks.
(()=>{
 const nav=document.querySelector('.desk-nav'),links=[...nav.querySelectorAll('a')],more=document.createElement('details');more.className='nav-more';more.innerHTML='<summary>More ⌄</summary><div class="nav-more-links"></div>';
 const primary=new Set(['#workspace','#decision-context','#autonomous-assistant','#replay-workspace']),labels={'#workspace':'Chart','#decision-context':'Context','#autonomous-assistant':'Entry assistant','#replay-workspace':'Replay & review'};
 for(const a of links){const hash=a.getAttribute('href');if(primary.has(hash))a.textContent=labels[hash];else more.querySelector('div').append(a);}nav.append(more);
 const update=()=>{for(const a of links)a.classList.toggle('current',a.hash===(location.hash||'#workspace'));};window.addEventListener('hashchange',update);update();
 nav.addEventListener('click',e=>{const a=e.target.closest('a');if(a){more.open=false;const panels={'#autonomous-assistant':'auto','#entry-assistant':'client','#autonomous-history':'auto','#paper-desk':'paper'};if(panels[a.hash]){e.preventDefault();window.DeskPanels?.open(panels[a.hash],a);return;}if(!['#workspace','#replay-workspace'].includes(a.hash)&&window.ReplayWorkbench?.active())ReplayWorkbench.exit();}});document.querySelector('.analyst-source-details').open=false;
 for(const [formId,mode,label] of [['level-form','level','Add on chart'],['thesis-form','entry','Plan on chart']]){const f=document.getElementById(formId),b=document.createElement('button');b.type='button';b.className='chart-form-launch';b.textContent=label;b.onclick=()=>{window.DeskPanels?.close();window.ChartActions?.open(mode,ChartDesk.actions());document.getElementById('workspace').scrollIntoView({behavior:'smooth'});};f.before(b);}
 // Float flyouts outside the scrollable tool rail, including on short screens.
 const positionMenus=()=>{for(const group of document.querySelectorAll('.tool-group[open]')){const r=group.getBoundingClientRect(),menu=group.querySelector('.tool-menu');menu.style.left=Math.max(8,Math.min(r.right+6,innerWidth-menu.offsetWidth-8))+'px';menu.style.top=Math.max(70,Math.min(r.top,innerHeight-menu.offsetHeight-12))+'px';}};
 document.addEventListener('toggle',e=>{if(e.target.matches?.('.tool-group')&&e.target.open)requestAnimationFrame(positionMenus);},true);
 window.addEventListener('resize',positionMenus);document.addEventListener('scroll',positionMenus,true);
})();
