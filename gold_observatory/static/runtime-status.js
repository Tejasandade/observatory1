"use strict";
// Readiness is separate from sign-in and venue market-data freshness.
(()=>{
 const el=document.createElement('p');el.id='runtime-status';el.setAttribute('role','status');el.hidden=true;
 const login=document.querySelector('.login-card');if(login)login.append(el);else document.querySelector('header.app-header')?.after(el);
 const messages={starting:'Market archive is loading. Sign-in remains available; charts will reconnect automatically.',delayed:'Market processing is delayed. The service is online; displayed observations may be stale.',failed:'Market capture has stopped. The service is online; the owner should check the application log.'};
 let timer,closed=false,pending=null;
 function show(message,hidden){if(el.textContent===message&&el.hidden===hidden)return;el.textContent=message;el.hidden=hidden;window.dispatchEvent(new Event('runtime-status-change'));}
 async function update(){clearTimeout(timer);if(closed||pending)return;const controller=pending=new AbortController(),timeout=setTimeout(()=>controller.abort(),4000);try{const r=await fetch('/status',{signal:controller.signal,cache:'no-store'});if(!r.ok)throw Error();const value=await r.json();if(value.state!=='ready'&&!messages[value.state])throw Error();if(!closed)show(messages[value.state]||'',value.state==='ready');}catch{if(!closed)show('Connection to the workspace is interrupted. Retrying automatically.',false);}finally{clearTimeout(timeout);if(pending===controller)pending=null;if(!closed)timer=setTimeout(update,5000);}}
 window.addEventListener('pagehide',()=>{closed=true;clearTimeout(timer);pending?.abort();});window.addEventListener('pageshow',()=>{closed=false;update();});update();
})();
