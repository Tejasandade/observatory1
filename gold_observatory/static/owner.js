"use strict";
(()=>{
 const $=id=>document.getElementById(id),escape=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 let busy=false;
 async function load(){
  try{const response=await fetch('/api/access/admin/users');if(!response.ok)throw Error(response.status===403?'Owner access is required.':'Access page unavailable.');const data=await response.json();
   $('workspace-label').textContent=data.workspace;
   $('owner-users').innerHTML=data.users.map(u=>`<tr><td>${escape(u.username)}</td><td>${escape(u.role)}</td><td>${u.enabled?'Enabled':'Disabled'}</td><td><button data-user="${escape(u.username)}" data-role="${escape(u.role)}" data-action="reset">Reset</button><button data-user="${escape(u.username)}" data-action="revoke">Sign out sessions</button><button data-user="${escape(u.username)}" data-action="disable" ${!u.enabled?'disabled':''}>Disable</button></td></tr>`).join('');
   $('owner-audit').innerHTML=data.audit.map(a=>`<tr><td>${new Date(a.at*1000).toISOString().slice(0,19).replace('T',' ')}</td><td>${escape(a.subject)}</td><td>${escape(a.action)}</td><td>${escape(a.result)}</td></tr>`).join('');
  }catch(e){$('owner-status').textContent=e.message;}
 }
 async function write(url,method,body){
  if(busy)return;busy=true;$('owner-status').textContent='Applying access change…';
  try{const response=await fetch(url,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const result=await response.json();if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'Access change failed.');$('owner-status').textContent='Access updated. Existing sessions were revoked.';await load();}
  catch(e){$('owner-status').textContent=e.message;}finally{busy=false;}
 }
 $('owner-grant').addEventListener('submit',e=>{e.preventDefault();const f=e.currentTarget.elements,body={username:f.username.value,role:f.role.value,password:f.password.value},method=f.action.value==='reset'?'PUT':'POST';f.password.value='';write('/api/access/admin/users',method,body);});
 $('owner-users').addEventListener('click',e=>{const b=e.target.closest('button[data-user]');if(!b)return;const name=b.dataset.user,action=b.dataset.action;
  if(action==='reset'){const f=$('owner-grant').elements;f.action.value='reset';f.username.value=name;f.role.value=b.dataset.role;f.password.focus();return;}
  if(action==='disable'&&!confirm(`Disable ${name} and sign out its sessions?`))return;
  write('/api/access/admin/action','POST',{username:name,action});
 });
 load();setInterval(()=>{if(!busy)load();},30000);
})();
