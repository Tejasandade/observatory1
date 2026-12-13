const {test}=require('node:test');const assert=require('node:assert/strict');
const {classify}=require('../gold_observatory/static/login-client.js');
const response=(status,body,ours=true,extra={})=>({status,type:'basic',redirected:false,headers:{get:()=>ours?'1':null},json:async()=>body,...extra});
test('gateway denial is never reported as wrong app credentials',async()=>{
 assert.equal(await classify(response(401,null,false)),'gateway');
 assert.equal(await classify(response(0,null,false,{type:'opaqueredirect'})),'gateway');
 assert.equal(await classify(response(200,null,false,{redirected:true})),'gateway');
 assert.equal(await classify(response(200,null,false)),'unavailable');
});
test('only identified application responses report sign-in success or credential rejection',async()=>{
 assert.equal(await classify(response(200,{status:'signed_in'})),'signed_in');
 assert.equal(await classify(response(401,{detail:'Sign-in failed'})),'credentials');
 assert.equal(await classify(response(401,{detail:'Sign in required'})),'unavailable');
 assert.equal(await classify(response(429,{})),'limited');
 assert.equal(await classify(response(403,{})),'unavailable');
});
