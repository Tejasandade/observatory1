// Static page/controller initialization against synthetic DOM, not a browser.
const assert=require('node:assert/strict'),fs=require('node:fs'),{environment}=require('./chart_ui_adapter.cjs');
const e=environment(),{document,context:c}=e;
const html=fs.readFileSync('gold_observatory/static/index.html','utf8');document.body.innerHTML=html.split('<body>')[1].split('</body>')[0];
c.$=id=>document.getElementById(id);c.ChartAppearance.mount=()=>{};c.ChartLiquidity={mount(){},observe(){}};c.ChartNotifications={mount(){},status(){}};c.ChartGrid={changed(){}};c.IntersectionObserver=class{observe(){}};
for(const f of ['chart-math','chart-tools','chart-popovers','chart-actions','chart-flow','chart-workbench'])e.load(f);
assert.equal(document.querySelectorAll('#chart-add-level').length,1);assert.equal(document.querySelectorAll('#drawing-alert').length,1);assert.equal(document.querySelectorAll('#chart-pick-alert').length,1);
assert.equal(document.querySelector('#chart-display-menu #activity-select')!=null,true);
// Outside dismissal works on the real page's generated sheets.
document.getElementById('chart-alerts-button').click();assert.equal(document.getElementById('chart-alert-sheet').hidden,false);e.emit(document.body,'pointerdown');assert.equal(document.getElementById('chart-alert-sheet').hidden,true);
document.getElementById('drawing-manager').click();assert.equal(document.getElementById('chart-object-list').hidden,false);e.emit(document.body,'pointerdown');assert.equal(document.getElementById('chart-object-list').hidden,true);
assert.equal(e.requests.length,0);console.log('Actual page controls initialize once, and generated Alerts/object panels dismiss outside without requests.');
