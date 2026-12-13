"use strict";
// Session cookies stay HttpOnly. Never copy credentials into browser storage.
(()=>{
 const originalFetch=window.fetch.bind(window);let identity=null,redirecting=false;
 function signedOut(){if(redirecting)return;redirecting=true;location.replace('/login');}
 window.WorkspaceSessionExpired=signedOut;
 window.fetch=async(...args)=>{const response=await originalFetch(...args);if(response.status===401)signedOut();return response;};
 async function refreshIdentity(){
  try{
   const response=await window.fetch('/api/access/me');if(!response.ok)return;
   identity=await response.json();window.WorkspaceAccess=identity;
   const controls=document.getElementById('workspace-access');if(!controls)return;
   controls.hidden=!identity.enabled;
   const ownerLink=document.getElementById('workspace-owner');if(ownerLink)ownerLink.hidden=!identity.enabled||identity.role!=='owner';
   if(identity.enabled){document.getElementById('workspace-identity').textContent=`${identity.username} · ${identity.role}`;controls.title=identity.workspace;}
   const costs=document.getElementById('autonomous-cost-form');
   if(costs&&identity.enabled&&identity.role!=='owner'){
    for(const el of costs.elements)el.disabled=true;
    costs.title='Cost and paper settings are managed by the workspace owner.';
   }
  }catch{/* The existing feed banner handles transport loss; it is not logout. */}
 }
 window.addEventListener('DOMContentLoaded',()=>{
  document.getElementById('workspace-signout')?.addEventListener('click',async()=>{
   try{const response=await originalFetch('/api/access/logout',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});if(response.ok||response.status===401)signedOut();}catch{}
  });
  refreshIdentity();setInterval(refreshIdentity,30000);
 });
})();
