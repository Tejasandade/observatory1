"use strict";
window.WorkspaceClient=(()=>{
 async function request(path,options={}){const r=await fetch('/api/workspace/'+path,{...options,headers:{'Content-Type':'application/json',...options.headers}});const p=await r.json();if(!r.ok)throw Error(typeof p.detail==='string'?p.detail:'Saved item could not be processed.');return p;}
 return {list:kind=>request(kind).then(p=>p.items),get:(kind,id)=>request(kind+'/'+encodeURIComponent(id)),save:(kind,name,payload,current)=>request(kind+(current?'/'+current.id:''),{method:current?'PUT':'POST',body:JSON.stringify({name,payload,revision:current?.revision??null})}),archive:(kind,current)=>request(kind+'/'+current.id+'/archive',{method:'POST',body:JSON.stringify({revision:current.revision})})};
})();
