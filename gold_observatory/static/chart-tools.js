"use strict";
// Geometry and bar-based estimates only. Nothing here infers executed order flow.
window.ChartTools=(()=>{
  const single=new Set(['horizontal','vertical','text','price_note','anchored_profile']);
  const kinds=new Set(['vertical','arrow','text','price_note','path','curve','channel','regression','price_range','date_range','fixed_profile','anchored_profile']);
  function count(kind){return single.has(kind)?1:['curve','channel'].includes(kind)?3:kind==='path'?64:2;}
  function strongBody(c){return c.complete!==false&&c.high>c.low&&Math.abs(c.close-c.open)/(c.high-c.low)>=.9&&c.close!==c.open;}
  function pressure(c){if(c.volume==null)return null;const fraction=c.high>c.low?Math.max(0,Math.min(1,(c.close-c.low)/(c.high-c.low))):.5;return {up:c.volume*fraction,down:c.volume*(1-fraction)};}
  function regression(candles,a,b){
    const rows=candles.filter(c=>c.start_us>=Math.min(a.time_us,b.time_us)&&c.start_us<=Math.max(a.time_us,b.time_us)&&c.complete!==false);
    if(rows.length<3)return null;
    const n=rows.length,mx=(n-1)/2,my=rows.reduce((s,c)=>s+c.close,0)/n;
    let xx=0,xy=0;rows.forEach((c,i)=>{xx+=(i-mx)**2;xy+=(i-mx)*(c.close-my);});
    const slope=xy/xx,intercept=my-slope*mx,sigma=Math.sqrt(rows.reduce((s,c,i)=>s+(c.close-intercept-slope*i)**2,0)/n);
    return {rows,slope,intercept,sigma,start:intercept,end:intercept+slope*(n-1)};
  }
  function profile(candles,a,b,bins=32){
    const rows=candles.filter(c=>c.complete!==false&&c.start_us>=Math.min(a,b)&&c.start_us<=Math.max(a,b)&&Number.isFinite(c.volume));
    if(!rows.length)return null;
    const low=Math.min(...rows.map(c=>c.low)),high=Math.max(...rows.map(c=>c.high)),step=(high-low)/bins||Math.max(low*1e-6,.01),values=Array(bins).fill(0);
    // Allocate each bar uniformly across its recorded high-low range. Explicit approximation.
    for(const c of rows){const first=Math.max(0,Math.min(bins-1,Math.floor((c.low-low)/step))),last=Math.max(first,Math.min(bins-1,Math.floor((c.high-low)/step)));
      if(c.high===c.low)values[first]+=c.volume;
      else for(let i=first;i<=last;i++)values[i]+=c.volume*Math.max(0,Math.min(c.high,low+(i+1)*step)-Math.max(c.low,low+i*step))/(c.high-c.low);
    }
    const total=values.reduce((s,v)=>s+v,0),poc=values.indexOf(Math.max(...values));
    return {low,high,step,values,total,poc,rows:rows.length,unit:rows[0].volume_unit};
  }
  function snap(price,candle,coordinate,y,mode){if(!candle||mode==='off')return price;const value=[candle.open,candle.high,candle.low,candle.close].sort((a,b)=>Math.abs(coordinate(a)-y)-Math.abs(coordinate(b)-y))[0];return mode==='strong'||Math.abs(coordinate(value)-y)<=12?value:price;}
  function segments(d,point,candles){
    const p=d.anchors.map(point),a=p[0],b=p[1];
    if(d.kind==='path')return p.slice(1).map((x,i)=>[p[i],x]);
    if(d.kind==='curve'&&p[2]){const c=p[1],end=p[2],points=Array.from({length:25},(_,i)=>{const t=i/24;return {x:(1-t)**2*a.x+2*(1-t)*t*c.x+t*t*end.x,y:(1-t)**2*a.y+2*(1-t)*t*c.y+t*t*end.y};});return points.slice(1).map((v,i)=>[points[i],v]);}
    if(d.kind==='channel'&&p[2]){const offset=p[2].y-(a.y+(p[2].x-a.x)*(b.y-a.y)/(b.x-a.x||1));return [[a,b],[{x:a.x,y:a.y+offset},{x:b.x,y:b.y+offset}],[{x:a.x,y:a.y+offset/2},{x:b.x,y:b.y+offset/2}]];}
    return b?[[a,b]]:[];
  }
  function draw(ctx,d,w,h,env){
    if(!kinds.has(d.kind))return false;
    const {point,price,candles,color,line,label}=env,p=d.anchors.map(point),a=p[0],b=p[1];
    if(p.some(v=>v.x==null||v.y==null))return true;
    ctx.lineWidth=d.line_width||1;ctx.setLineDash(d.line_style==='dashed'?[6,4]:d.line_style==='dotted'?[2,3]:[]);
    const stroke=(u,v,dash=false)=>line(ctx,u.x,u.y,v.x,v.y,color,dash);
    if(d.kind==='vertical'){stroke({x:a.x,y:0},{x:a.x,y:h});label(ctx,d.label,a.x+6,24,color);}
    else if(d.kind==='text'){ctx.font=(d.font_size||12)+'px Segoe UI';ctx.fillStyle=color;(d.text||d.label).split('\n').slice(0,12).forEach((t,i)=>ctx.fillText(t,a.x,a.y+i*(d.font_size||12)*1.35));}
    else if(d.kind==='price_note'){ctx.fillStyle=color;ctx.beginPath();ctx.arc(a.x,a.y,3,0,7);ctx.fill();label(ctx,(d.text||d.label)+' · '+d.anchors[0].price.toFixed(2),a.x+10,a.y-5,color);}
    else if(['path','curve','channel','arrow'].includes(d.kind)){
      for(const [u,v] of segments(d,point,candles))stroke(u,v);
      if(d.kind==='arrow'){const angle=Math.atan2(b.y-a.y,b.x-a.x);stroke({x:b.x-12*Math.cos(angle-.45),y:b.y-12*Math.sin(angle-.45)},b);stroke({x:b.x-12*Math.cos(angle+.45),y:b.y-12*Math.sin(angle+.45)},b);}
      if(d.kind==='channel')label(ctx,d.label,Math.min(a.x,b.x)+5,Math.min(a.y,b.y)-8,color);
    }else if(d.kind==='regression'){
      const r=regression(candles,...d.anchors);if(!r){label(ctx,'Regression needs 3 closed candles',a.x,24,color);return true;}
      const x1=point({time_us:r.rows[0].start_us,price:r.start}).x,x2=point({time_us:r.rows.at(-1).start_us,price:r.end}).x;
      for(const k of [-2,0,2])stroke({x:x1,y:price(r.start+k*r.sigma)},{x:x2,y:price(r.end+k*r.sigma)},k!==0);
      label(ctx,'Close regression · ±2 residual σ · fit, not forecast',Math.max(4,x1),Math.min(price(r.start),price(r.end))-7,color);
    }else if(d.kind==='price_range'||d.kind==='date_range'){
      ctx.fillStyle=color+'18';ctx.fillRect(Math.min(a.x,b.x),Math.min(a.y,b.y),Math.abs(a.x-b.x)||1,Math.abs(a.y-b.y)||1);
      stroke(a,{x:a.x,y:b.y});stroke({x:a.x,y:b.y},b);
      const m=ChartMath.measurement(...d.anchors,candles,env.pip,env.tick),text=d.kind==='date_range'?m.bars+' bars · '+(m.seconds/60).toFixed(1)+' min':m.change.toFixed(2)+' USD · '+m.percent.toFixed(2)+'% · '+m.pips.toFixed(1)+' units';
      label(ctx,text,Math.max(5,Math.min(a.x,b.x)),Math.min(a.y,b.y)-8,color);
    }else if(d.kind.endsWith('profile')){
      const last=candles.at(-1);if(!last)return true;const end=d.kind==='anchored_profile'?last.start_us:d.anchors[1].time_us,r=profile(candles,d.anchors[0].time_us,end,d.profile_bins||32);
      if(!r){label(ctx,'No reported activity in loaded range',a.x,24,color);return true;}
      const right=point({time_us:end,price:r.high}).x,left=Math.max(0,Math.min(a.x,right)),max=Math.max(...r.values)||1,width=Math.min(160,Math.max(60,Math.abs(right-a.x)*.3));
      for(let i=0;i<r.values.length;i++){const y1=price(r.low+(i+1)*r.step),y2=price(r.low+i*r.step);ctx.fillStyle=i===r.poc?color+'bb':color+'45';ctx.fillRect(left,Math.min(y1,y2),width*r.values[i]/max,Math.max(1,Math.abs(y2-y1)));}
      stroke({x:left,y:price(r.low+(r.poc+.5)*r.step)},{x:right,y:price(r.low+(r.poc+.5)*r.step)},true);
      label(ctx,'ESTIMATED '+(r.unit==='ticks'?'tick-activity':'volume')+' profile · '+r.rows+' loaded bars',left+4,price(r.high)-8,color);
    }
    ctx.setLineDash([]);return true;
  }
  function hit(d,p,env){const a=env.point(d.anchors[0]),points=d.anchors.map(env.point);if(points.some(v=>v.x==null||v.y==null))return false;
    if(d.kind==='vertical')return Math.abs(p.x-a.x)<7;
    if(['text','price_note'].includes(d.kind)){const lines=(d.text||d.label).split('\n');return p.x>=a.x-5&&p.x<a.x+Math.min(360,Math.max(...lines.map(s=>s.length))*((d.font_size||12)*.62))+12&&p.y>=a.y-22&&p.y<a.y+lines.length*(d.font_size||12)*1.35;}
    if(['price_range','date_range'].includes(d.kind)){const b=points[1];return p.x>=Math.min(a.x,b.x)-7&&p.x<=Math.max(a.x,b.x)+7&&p.y>=Math.min(a.y,b.y)-7&&p.y<=Math.max(a.y,b.y)+7;}
    if(d.kind.endsWith('profile')){const b=d.kind==='anchored_profile'?env.point({time_us:env.candles.at(-1)?.start_us||d.anchors[0].time_us,price:d.anchors[0].price}):points[1];return Math.abs(p.x-a.x)<8||p.x>=Math.min(a.x,b.x)&&p.x<=Math.min(a.x,b.x)+160;}
    if(d.kind==='regression'){const r=regression(env.candles,...d.anchors);return !!r&&[-2,0,2].some(k=>ChartMath.segmentDistance(p,env.point({time_us:r.rows[0].start_us,price:r.start+k*r.sigma}),env.point({time_us:r.rows.at(-1).start_us,price:r.end+k*r.sigma}))<8);}
    return segments(d,env.point,env.candles).some(([u,v])=>ChartMath.segmentDistance(p,u,v)<8);
  }
  return {kinds,count,strongBody,pressure,regression,profile,snap,draw,hit};
})();
