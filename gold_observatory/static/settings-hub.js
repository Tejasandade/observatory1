"use strict";
window.SettingsHub=(()=>{
 const $=id=>document.getElementById(id),form=$('profile-form');let step=0,hasProfile=false,overview=null;
 const descriptions={general:['General','Appearance, clock and workspace preferences.'],signals:['Signal mode','Choose Normal mode or an account profile. No rule setup is needed for Normal mode.'],prop:['Prop accounts','Add a firm account when you have one. Set it up one step at a time.'],news:['News protection','Manage scheduled-event protection separately from account setup.'],paper:['Paper trading','Workspace-wide cost assumptions and paper capture. Owner managed.']};
 function tab(){const key=location.hash.slice(1);return descriptions[key]?key:location.pathname==='/signal-settings'?'signals':'general';}
 function show(){const key=tab();for(const p of document.querySelectorAll('[data-settings-panel]'))p.hidden=p.dataset.settingsPanel!==key;$('settings-title').textContent=descriptions[key][0];$('settings-description').textContent=descriptions[key][1];if(key==='prop')wizard(step);if(key==='paper'||key==='general')loadOverview();window.scrollTo(0,0);}
 window.addEventListener('hashchange',show);
 // Keep the full rule schema, showing only the current task.
 const save=form.querySelector('button[type=submit]'),confirm=form.querySelector('[name=rules_confirmed]').closest('label');
 const pages=Array.from({length:3},(_,i)=>{const d=document.createElement('div');d.className='prop-page';d.dataset.propPage=i;d.hidden=i!==0;return d;});
 pages[0].innerHTML='<h3>Which account are you setting up?</h3><p class="note">Start with its name, firm and size. Saving a draft does not turn on Prop mode.</p>';
 const basics=$('profile-basics'),reference=basics.querySelector('[name=rules_url]').closest('label');form.elements.rules_url.required=false;reference.remove();pages[0].append(basics);
 pages[1].innerHTML='<h3>What are its main risk limits?</h3><p class="note">These draft values are examples. Replace them with the rules for your exact firm, account and phase.</p><div id="prop-simple-rules" class="fields"></div>';
 for(const name of ['daily_loss_percent','total_loss_percent','risk_percent','minimum_rr'])pages[1].querySelector('.fields').append(form.elements[name].closest('label'));
 const details=[...form.querySelectorAll(':scope > details')];for(const detail of details.slice(0,3)){detail.open=false;pages[1].append(detail);}
 pages[2].innerHTML='<h3>Review before using this profile</h3><p class="note">You can save this as a draft now. Before using Prop mode, verify the firm rules, complete contract values and provide a current account update. A saved profile is not automatically active.</p><div id="prop-reference" class="fields"></div>';
 pages[2].querySelector('.fields').append(reference);if(details[3])pages[2].append(details[3]);pages[2].append(confirm);
 form.replaceChildren(...pages);
 const footer=document.createElement('div');footer.className='wizard-footer';const back=document.createElement('button'),next=document.createElement('button');back.type=next.type='button';back.textContent='Back';next.textContent='Continue';next.className='wizard-primary';footer.append(back,save,next);form.append(footer);
 const account=$('prop-account-section');account.querySelector('h2').textContent='Update this account';
 function wizard(index){step=Math.max(0,Math.min(3,index));form.hidden=!hasProfile||step===3;$('prop-guide').hidden=!hasProfile;$('prop-empty').hidden=hasProfile;$('delete-profile').hidden=!hasProfile;pages.forEach((p,i)=>p.hidden=i!==step);for(const b of $('prop-steps').children){if(Number(b.dataset.propStep)===step)b.setAttribute('aria-current','step');else b.removeAttribute('aria-current');}account.hidden=!(hasProfile&&step===3&&tab()==='prop');back.hidden=step===0;next.hidden=step>=2;save.textContent=form.elements.rules_confirmed.checked?'Save profile':'Save draft';}
 function validPage(index){const controls=[...pages[index].querySelectorAll('input,select')];const invalid=controls.find(e=>!e.checkValidity());if(invalid){wizard(index);invalid.reportValidity();return false;}return true;}
 function ensureVisible(el){const page=el.closest('[data-prop-page]');if(page)wizard(Number(page.dataset.propPage));for(let d=el.closest('details');d;d=d.parentElement?.closest('details'))d.open=true;}
 function navigateStep(index){wizard(index);const target=step===3?account:pages[step];target.style.scrollMarginTop='110px';target.scrollIntoView({block:'start',behavior:'smooth'});}
 next.onclick=()=>{if(validPage(step))navigateStep(step+1);};back.onclick=()=>navigateStep(step-1);
 $('prop-steps').onclick=e=>{const b=e.target.closest('[data-prop-step]');if(b)navigateStep(Number(b.dataset.propStep));};
 form.elements.rules_confirmed.addEventListener('change',()=>wizard(step));
 $('new-profile').addEventListener('click',()=>{hasProfile=true;wizard(0);});
 function profileChanged(){hasProfile=true;wizard(0);loadOverview();}
 function profileRemoved(){hasProfile=false;$('prop-empty').textContent=$('profile-list').options.length>1?'Choose a saved account above, or add another.':'No prop account yet? You can leave this page empty. Normal mode keeps working with no firm setup required.';wizard(0);loadOverview();}
 function modeChanged(){const prop=$('mode').value==='prop';$('active-profile').closest('label').hidden=!prop;}
 $('mode').addEventListener('change',modeChanged);
 // Reuse the chart's actual preference controls and storage keys.
 ChartAppearance.mount($('general-appearance'));
 const theme=$('workspace-theme').closest('label'),zone=$('chart-time-zone').closest('label'),clock=$('chart-hour-format').closest('label');$('general-controls').append(theme,zone,clock);
 const clockDetail=[...$('general-appearance').querySelectorAll('details')].find(x=>x.querySelector('summary')?.textContent==='Time zone & clock');clockDetail?.remove();
 const colours=$('general-appearance').querySelector('summary');if(colours)colours.textContent='Chart colours · optional';
 const hide=$('settings-hide-header');try{hide.checked=localStorage.getItem('candlex-header-hidden-v1')==='true';}catch{}hide.onchange=()=>{try{localStorage.setItem('candlex-header-hidden-v1',String(hide.checked));}catch{}};
 const paper=$('settings-paper-form');let profiles=[];
 function fillPaper(){const p=profiles.find(x=>x.instrument===paper.elements.instrument.value);if(!p)return;for(const key of ['allowance','minimum_rr','label'])paper.elements[key].value=p[key]??'';paper.elements.paper_enabled.checked=p.paper_enabled;}
 paper.elements.instrument.onchange=fillPaper;for(const e of paper.elements)e.disabled=true;
 async function loadOverview(){try{const r=await fetch('/api/settings/overview');if(!r.ok)return;overview=await r.json();profiles=overview.cost_profiles;const identity=overview.can_configure_paper;for(const e of paper.elements)e.disabled=!identity;$('settings-paper-status').textContent=identity?'Changes here affect the shared paper engine.':'Read only · the owner manages shared paper settings.';fillPaper();$('settings-overview').textContent=(overview.mode==='normal'?'Normal signal mode is active.':'Prop profile filtering is active.')+' '+(overview.profiles?overview.profiles+' saved account profile'+(overview.profiles===1?'':'s')+'.':'No prop account setup is required.');}catch{}}
 paper.onsubmit=async e=>{e.preventDefault();const b=paper.querySelector('button');b.disabled=true;try{const payload={instrument:paper.elements.instrument.value,allowance:Number(paper.elements.allowance.value),minimum_rr:Number(paper.elements.minimum_rr.value),paper_enabled:paper.elements.paper_enabled.checked,label:paper.elements.label.value};const r=await fetch('/api/autonomous/cost-profile',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const p=await r.json();if(!r.ok)throw Error(typeof p.detail==='string'?p.detail:'Check the cost scenario values');profiles=profiles.filter(x=>x.instrument!==p.instrument).concat(p);$('settings-paper-status').textContent='Paper settings saved. Existing entries keep their original scenario.';}catch(err){$('settings-paper-status').textContent=err.message;}finally{b.disabled=!overview?.can_configure_paper;}};
 fetch('/api/workspace/layouts').then(r=>r.ok?r.json():null).then(d=>{if(d)$('settings-layouts').textContent=d.items.length?d.items.map(x=>x.name).join(' · '):'No saved chart layouts yet.';}).catch(()=>{});
 wizard(0);modeChanged();show();
 return {profileChanged,profileRemoved,modeChanged,ensureVisible};
})();