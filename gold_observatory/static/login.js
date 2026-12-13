"use strict";
const form=document.getElementById('login-form'),status=document.getElementById('login-status'),renew=document.getElementById('login-renew');
renew.addEventListener('click',()=>location.replace('/login?verify='+Date.now()));
form.addEventListener('submit',async event=>{
 event.preventDefault();const button=form.querySelector('button');button.disabled=true;status.textContent='Signing in…';
 try{
  const response=await fetch('/api/access/login',{method:'POST',credentials:'same-origin',redirect:'manual',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:form.elements.username.value,password:form.elements.password.value})});
  form.elements.password.value='';
  const result=await LoginClient.classify(response);
  renew.hidden=result!=='gateway';
  if(result==='signed_in'){location.replace('/');return;}
  status.textContent=result==='limited'?'Too many attempts. Please wait before trying again.':result==='credentials'?'Sign-in failed. Check your username and passphrase.':result==='gateway'?'An upstream access check rejected this request before Observatory could check your credentials. Reload sign-in and retry; contact the owner if this continues.':'Unable to sign in. Contact the workspace owner.';
 }catch{status.textContent='The workspace is unavailable. Please try again.';}
 finally{form.elements.password.value='';button.disabled=false;}
});
