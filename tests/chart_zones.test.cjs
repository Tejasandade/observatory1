const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
// Exercise independent layers, causal geometry, local hiding and bounded
// selection against a minimal DOM. Actual canvas interaction is checked in IAB.
const ids=['show-chart-fvg','show-chart-origin','chart-zone-filter','chart-zone-limit','chart-zone-summary','chart-zone-status','restore-chart-zones','selection-name','drawing-hint','hide-mtl-zone','delete-drawing'];
const els=Object.fromEntries(ids.map(id=>[id,{checked:false,value:'',textContent:'',title:'',disabled:false,hidden:false}]));
let saved=null,clears=0;const ctx={window:{},document:{getElementById:id=>els[id]},localStorage:{getItem:()=>saved,setItem:(k,v)=>saved=v}};
vm.createContext(ctx);vm.runInContext(fs.readFileSync('gold_observatory/static/chart-zones.js','utf8'),ctx);const Z=ctx.window.ChartZones;
Z.init({coordinate:x=>x,price:y=>200-y,clearDrawing:()=>{clears++;Z.clearSelection();},dirty:()=>{}});
const leg=Object.freeze({id:'client-leg',mtl_hidden:Object.freeze([])});
const zone={id:'a'.repeat(64),timeframe:'1m',direction:'bullish',start_us:0,confirmed_us:3,lower:102,upper:103,origin_low:100,origin_high:102,gap_status:'untouched',origin_status:'untouched'};
const state={instrument:'delta:PAXGUSD',timeframe:'1m',drawings:[leg],methodology:Object.freeze({leg_id:leg.id}),chart_patterns:{zones:[zone],timeframe:'1m',bar_count:30,bar_limit:600,candidate_count:1,observed_through_us:50,gap_count:0,truncated_count:0}};
Z.render(state);assert.equal(Z.hit({x:25,y:97.5}),undefined); // Toggles off.
els['show-chart-fvg'].checked=true;els['show-chart-fvg'].onchange();
assert.equal(Z.hit({x:25,y:97.5}).id,zone.id);
assert.equal(Z.hit({x:-3,y:97.5}),undefined); // Before confirmation, beyond hit tolerance.
assert.equal(Z.scale({from:0,to:50},x=>x).length,0); // Unselected gaps do not stretch candle scale.
Z.select(zone);assert.equal(Z.hasSelection(),true);assert.equal(els['delete-drawing'].disabled,false);
assert.deepEqual(Array.from(Z.scale({from:0,to:50},x=>x)),[102,103]); // Explicit selection reveals bounds.
Z.hide();assert.equal(Z.hasSelection(),false);assert.equal(Z.hit({x:25,y:97.5}),undefined);
assert.equal(els['restore-chart-zones'].disabled,false);assert.deepEqual(leg.mtl_hidden,[]);
els['restore-chart-zones'].onclick();assert.equal(Z.hit({x:25,y:97.5}).id,zone.id);
const filled={...zone,gap_status:'filled',gap_filled_us:20,origin_status:'untouched'};
els['chart-zone-filter'].value='open';els['chart-zone-filter'].onchange();
Z.render({...state,chart_patterns:{...state.chart_patterns,zones:[filled]}});
assert.equal(Z.hit({x:25,y:97.5}),undefined); // Filled FVG hidden in open mode.
els['show-chart-origin'].checked=true;els['show-chart-origin'].onchange();
assert.equal(Z.hit({x:25,y:99}).id,zone.id); // Origin remains independently open.
els['chart-zone-filter'].value='all';els['chart-zone-filter'].onchange();
els['show-chart-origin'].checked=false;els['show-chart-origin'].onchange();
assert.equal(Z.hit({x:15,y:97.5}).id,zone.id);assert.equal(Z.hit({x:27,y:97.5}),undefined); // Stop at fill.
assert.ok(els['chart-zone-status'].textContent.includes('independent of A–B'));
Z.select(filled);Z.render({...state,timeframe:'5m',chart_patterns:{...state.chart_patterns,zones:[]}});assert.equal(Z.hasSelection(),false);
assert.ok(clears>=2);assert.equal(JSON.parse(saved).origin,false);
// Hiding an historical replay zone must not change the live chart preferences.
Z.render(state);const persisted=saved;Z.render({...state,replay_context:true});Z.select(zone);Z.hide();
assert.equal(saved,persisted);assert.equal(Z.hit({x:25,y:97.5}),undefined);
Z.render(state);assert.equal(Z.hit({x:25,y:97.5}).id,zone.id);
console.log('Chart zone checks passed: independent layers, confirmation geometry, local hide/restore, lifecycle filters and timeframe selection.');
