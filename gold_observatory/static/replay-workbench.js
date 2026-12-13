"use strict";
// Main-chart adapter to the same controller used by companion charts.
window.ReplayWorkbench=ReplayController.create({
 panel:document.querySelector('#chart-grid>.chart-panel'),
 toolbar:document.querySelector('.chart-panel .toolbar'),
 before:document.getElementById('fit-chart'),
 body:document.querySelector('.chart-panel .chart-body'),
 footer:document.querySelector('.chart-panel .chart-footer'),
 element:document.getElementById('chart'),desk:ChartDesk,
 openMarket:async(market,frame)=>{document.getElementById('instrument').value=market;await window.setFrame(frame);},
 setFrame:frame=>window.setFrame(frame),restore:()=>window.renderLive(),
 disable:()=>document.querySelectorAll('#instrument,#timeframe-select,[data-frame],#load-older,#jump-chart,#jump-date,#clear-history,#reset-view,#show-liquidity-heatmap,#show-mtl,[data-tool="leg"],#use-drawing-thesis,#chart-alerts-button,#inspect-live,#inspect-closed,#toggle-inspector')
});
