"use strict";
(()=>{
 document.body.classList.add('settings-shell');
 const nav=document.createElement('aside');nav.id='candlex-settings-nav';nav.setAttribute('aria-label','Candlex settings');
 const title=document.createElement('strong');title.textContent='Settings';nav.append(title);
 const entries=[['general','General','/settings#general'],['signals','Signal mode','/settings#signals'],['prop','Prop accounts','/settings#prop'],['news','News protection','/settings#news'],['telegram','Telegram alerts','/notifications'],['paper','Paper trading','/settings#paper'],['access','Access & accounts','/owner']];
 for(const [key,label,url] of entries){const a=document.createElement('a');a.href=url;a.textContent=label;a.dataset.settingsKey=key;if(key==='access')a.hidden=true;nav.append(a);}
 const back=document.createElement('a');back.href='/';back.textContent='← Back to chart';back.className='settings-back';nav.append(back);document.querySelector('header').after(nav);
 function current(){const key=location.pathname==='/notifications'?'telegram':location.pathname==='/owner'?'access':(location.hash.slice(1)||(location.pathname==='/signal-settings'?'signals':'general'));for(const a of nav.querySelectorAll('[data-settings-key]')){if(a.dataset.settingsKey===key)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');}}
 nav.addEventListener('click',e=>{const a=e.target.closest('a[data-settings-key]');if(a&&document.getElementById('settings-hub')&&a.pathname==='/settings'){e.preventDefault();location.hash=a.hash;}});
 window.addEventListener('hashchange',current);current();
 fetch('/api/access/me').then(r=>r.ok?r.json():null).then(u=>{const owner=nav.querySelector('[data-settings-key=access]');owner.hidden=!!u?.enabled&&u.role!=='owner';}).catch(()=>{});
})();