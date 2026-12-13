"use strict";
(function(root){
 async function classify(response){
  // A gateway's plain-text 401 is not a rejected Observatory password. An
  // expired gateway may also return a redirect/HTML page instead of our JSON.
  if(response.type==='opaqueredirect'||response.redirected)return 'gateway';
  const ours=response.headers.get('X-Observatory-Response')==='1';
  if(!ours)return response.status===401||response.status===403||response.status===0?'gateway':'unavailable';
  let body;try{body=await response.json();}catch{return 'unavailable';}
  if(response.status===200&&body.status==='signed_in')return 'signed_in';
  if(response.status===401&&body.detail==='Sign-in failed')return 'credentials';
  if(response.status===429)return 'limited';
  return 'unavailable';
 }
 root.LoginClient={classify};
 if(typeof module==='object')module.exports=root.LoginClient;
})(typeof window==='object'?window:globalThis);
