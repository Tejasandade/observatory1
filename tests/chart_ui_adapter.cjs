// Synthetic DOM/chart adapters for controller unit tests. No browser is used.
const fs=require('node:fs'),vm=require('node:vm');
function environment(){
 const requests=[],charts=[],events={},storage=new Map();let context;
 class Node {
  constructor(tag='div',attrs={}){this.tagName=tag.toUpperCase();this.attrs={};this.children=[];this.listeners={};this.style={setProperty(k,v){this[k]=v;}};this.dataset=new Proxy({},{set:(target,key,value)=>{target[key]=String(value);this.attrs['data-'+key.replace(/[A-Z]/g,c=>'-'+c.toLowerCase())]=String(value);return true;}});this.hidden=false;this.open=false;this.disabled=false;this.checked=false;this.capture=new Set();this._value=null;this._text='';Object.entries(attrs).forEach(([k,v])=>this.setAttribute(k,v));}
  setAttribute(k,v){this.attrs[k]=String(v);if(k==='id')this.id=v;if(k==='class')this.className=v;if(k==='name')this.name=v;if(k==='value')this._value=String(v);if(k.startsWith('data-'))this.dataset[k.slice(5).replace(/-([a-z])/g,(_,c)=>c.toUpperCase())]=String(v);if(['hidden','disabled','checked','open','selected'].includes(k))this[k]=true;}
  getAttribute(k){return this.attrs[k]??null;}
  removeAttribute(k){delete this.attrs[k];}
  get type(){return this.getAttribute('type')||'';}
  set type(v){this.setAttribute('type',v);}
  get classList(){const self=this;return {contains:k=>(self.className||'').split(/\s+/).includes(k),add(...keys){const v=new Set((self.className||'').split(/\s+/).filter(Boolean));keys.forEach(k=>v.add(k));self.className=[...v].join(' ');},remove(k){self.className=(self.className||'').split(/\s+/).filter(v=>v!==k).join(' ');},toggle(k,v){v=v??!this.contains(k);v?this.add(k):this.remove(k);return v;}};}
  get options(){return this.children.filter(n=>n.tagName==='OPTION');}
  get value(){if(this._value!=null)return this._value;if(this.tagName==='SELECT')return (this.options.find(x=>x.selected)||this.options[0])?.value||'';if(this.tagName==='OPTION')return this._text;return '';}
  set value(v){this._value=String(v);}
  get textContent(){return this._text+this.children.map(n=>n.textContent).join('');}
  set textContent(v){this._text=String(v);this.children=[];}
  set innerHTML(html){this.children=[];parse(html,this);}
  get elements(){return Object.fromEntries(this.querySelectorAll('input,select,textarea').filter(n=>n.name).map(n=>[n.name,n]));}
  append(...nodes){for(let n of nodes){if(typeof n!=='object')n=text(String(n));n.remove();n.parent=this;this.children.push(n);}}
  prepend(...nodes){for(const n of [...nodes].reverse()){n.remove();n.parent=this;this.children.unshift(n);}}
  before(...nodes){if(!this.parent)return;for(const n of nodes){n.remove();const i=this.parent.children.indexOf(this);n.parent=this.parent;this.parent.children.splice(i,0,n);}}
  after(...nodes){if(!this.parent)return;for(const n of [...nodes].reverse()){n.remove();const i=this.parent.children.indexOf(this);n.parent=this.parent;this.parent.children.splice(i+1,0,n);}}
  replaceWith(n){this.before(n);this.remove();}
  insertBefore(n,next){if(next)next.before(n);else this.append(n);}
  replaceChildren(...nodes){this.children.forEach(n=>n.parent=null);this.children=[];this.append(...nodes);}
  remove(){if(this.parent){this.parent.children=this.parent.children.filter(n=>n!==this);this.parent=null;}}
  contains(n){return n===this||this.children.some(c=>c.contains(n));}
  get isConnected(){return document.body.contains(this);}
  matches(selector){return selector.split(',').some(s=>match(this,s.trim()));}
  querySelectorAll(selector){const out=[];function walk(n){for(const c of n.children){if(c.matches(selector))out.push(c);walk(c);}}walk(this);return out;}
  querySelector(s){return this.querySelectorAll(s)[0]||null;}
  closest(s){for(let n=this;n;n=n.parent)if(n.matches(s))return n;return null;}
  addEventListener(k,fn,capture=false){(this.listeners[k]??=[]).push({fn,capture});}
  removeEventListener(k,fn){this.listeners[k]=(this.listeners[k]||[]).filter(x=>x.fn!==fn);}
  focus(){document.activeElement=this;}
  click(){emit(this,'click');}
  dispatchEvent(e){emit(this,e.type);}
  getBoundingClientRect(){return {left:120,top:80,right:720,bottom:480,width:600,height:400};}
  get offsetWidth(){return 300;}get offsetHeight(){return 300;}
  setPointerCapture(id){this.capture.add(id);}hasPointerCapture(id){return this.capture.has(id);}releasePointerCapture(id){this.capture.delete(id);}
  scrollIntoView(){} cloneNode(){const n=new Node(this.tagName.toLowerCase(),this.attrs);n._text=this._text;n.children=this.children.map(c=>c.cloneNode());n.children.forEach(c=>c.parent=n);return n;}
  get parentElement(){return this.parent;}
  show(){this.open=true;}showModal(){this.open=true;}reportValidity(){return true;}close(){this.open=false;}
 }
 function match(node,selector){selector=selector.replace(/^:scope\s*>\s*/,'').replace(/\s*>\s*/g,' ');const parts=selector.split(/\s+(?![^\[]*\])/);if(parts.length>1){if(!match(node,parts.pop()))return false;const prefix=parts.join(' ');for(let p=node.parent;p;p=p.parent)if(match(p,prefix))return true;return false;}
  const attrs=[...selector.matchAll(/\[([\w-]+)(?:=["']?([^\]"']+)["']?)?\]/g)];for(const [,k,v] of attrs){if(k==='open'){if(!node.open)return false;}else if(node.getAttribute(k)==null)return false;else if(v!=null&&node.getAttribute(k)!==v)return false;}
  selector=selector.replace(/\[[^\]]*\]/g,'');const id=selector.match(/#([\w-]+)/)?.[1];if(id&&node.id!==id)return false;for(const [,cl] of selector.matchAll(/\.([\w-]+)/g))if(!node.classList.contains(cl))return false;const tag=selector.match(/^[\w-]+/)?.[0];return !tag||node.tagName===tag.toUpperCase();
 }
 const text=t=>{const n=new Node('#text');n._text=t;return n;};
 function parse(html,root){const stack=[root],voids=new Set(['INPUT','BR','HR','LINK','META']);for(const token of html.match(/<[^>]+>|[^<]+/g)||[]){if(token.startsWith('</')){stack.pop();continue;}if(token.startsWith('<')){const tag=token.match(/^<([\w-]+)/)?.[1];if(!tag)continue;const attrs={};const rest=token.slice(tag.length+1,-1);for(const m of rest.matchAll(/([\w-]+)(?:=(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g))attrs[m[1]]=m[2]??m[3]??m[4]??'';const n=new Node(tag,attrs);stack.at(-1).append(n);if(!voids.has(n.tagName)&&!token.endsWith('/>'))stack.push(n);}else if(token.trim())stack.at(-1).append(text(token));}}
 const document={body:new Node('body'),activeElement:null,createElement:t=>new Node(t),createTextNode:text,getElementById:id=>document.body.querySelector('#'+id),querySelector:s=>document.body.querySelector(s),querySelectorAll:s=>document.body.querySelectorAll(s),addEventListener(k,fn,capture=false){(events[k]??=[]).push({fn,capture});},removeEventListener(k,fn){events[k]=(events[k]||[]).filter(x=>x.fn!==fn);}};
 function emit(target,type,data={}){const path=[];for(let n=target;n;n=n.parent)path.push(n);let stopped=false;const e={type,target,currentTarget:target,button:0,pointerId:1,clientX:200,clientY:100,composedPath:()=>path,preventDefault(){this.defaultPrevented=true;},stopImmediatePropagation(){stopped=true;},...data};for(const x of events[type]||[])if(x.capture)x.fn(e);for(const n of path){e.currentTarget=n;for(const x of n.listeners[type]||[]){x.fn(e);if(stopped)return e;}n['on'+type]?.(e);if(stopped)return e;}for(const x of events[type]||[])if(!x.capture)x.fn(e);return e;}
 function createChart(el,opts){const listeners={click:[],crosshair:[]},series=[],panes=[];let range={from:0,to:40};const options={timeScale:{barSpacing:20},...opts};
  const time={width:()=>530,options:()=>options.timeScale,coordinateToLogical:x=>x/20,logicalToCoordinate:x=>x*20,timeToCoordinate:t=>{const rows=series[0]?.rows||[],i=rows.findIndex(c=>c.time===t);return i<0?null:i*20;},getVisibleLogicalRange:()=>range,setVisibleLogicalRange:r=>range=r,getVisibleRange:()=>({from:0,to:1e12}),fitContent(){},scrollToRealTime(){},subscribeVisibleLogicalRangeChange(){}};
  const scales={left:{width:()=>0,applyOptions(){}},right:{width:()=>70,applyOptions(){}}};
  const chart={el,options,series,panes:()=>panes,timeScale:()=>time,priceScale:n=>scales[n],applyOptions(o){if(o.timeScale)Object.assign(options.timeScale,o.timeScale);Object.assign(options,o);},addSeries(type,opts={},index=0){while(panes.length<=index)panes.push({getHTMLElement:()=>el,getHeight:()=>400,setHeight(){}});const primitives=[];const s={rows:[],settings:{...opts},primitives,setData:r=>s.rows=r,update(r){s.rows.push(r);},priceToCoordinate:p=>p==null?null:400-(p-100)*2,coordinateToPrice:y=>100+(400-y)/2,priceScale:()=>scales.right,applyOptions:o=>Object.assign(s.settings,o),options:()=>s.settings,attachPrimitive(p){primitives.push(p);p.attached?.({requestUpdate(){}});},detachPrimitive(p){const i=primitives.indexOf(p);if(i>=0)primitives.splice(i,1);}};series.push(s);return s;},removeSeries(s){const i=series.indexOf(s);if(i>=0)series.splice(i,1);},subscribeClick(fn){listeners.click.push(fn);},unsubscribeClick(fn){listeners.click=listeners.click.filter(x=>x!==fn);},subscribeCrosshairMove(fn){listeners.crosshair.push(fn);},fireClick:p=>listeners.click.forEach(fn=>fn(p)),remove(){this.removed=true;}};charts.push(chart);return chart;
 }
 context={document,window:null,innerWidth:1200,innerHeight:800,performance,structuredClone,Option:class extends Node{constructor(t,v){super('option',{value:v});this._text=t;}},localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)},addEventListener(k,fn){(events['window:'+k]??=[]).push({fn});},removeEventListener(k,fn){events['window:'+k]=(events['window:'+k]||[]).filter(x=>x.fn!==fn);},dispatchEvent(e){for(const x of events['window:'+e.type]||[])x.fn(e);},CustomEvent:class{constructor(type,o){this.type=type;this.detail=o?.detail;}},Event:class{constructor(type){this.type=type;}},requestAnimationFrame:fn=>fn(),ResizeObserver:class{observe(){}disconnect(){}},setInterval:()=>1,clearInterval(){},setTimeout:()=>0,clearTimeout(){},AbortController,URLSearchParams,location:{assign(){}},fetch:async(url,opts)=>{requests.push({url,opts});return {ok:true,json:async()=>({id:'saved-id'})};},LightweightCharts:{createChart,CrosshairMode:{Normal:0},LineSeries:'Line',CandlestickSeries:'Candle',HistogramSeries:'Histogram'},ChartAppearance:{palette:()=>({gold:'#d2b47b',blue:'#82b8ed',green:'#71cbb1',red:'#ec8d8d'}),values:()=>({background:'#11191e',text:'#93a5b2'}),resolve:c=>c.startsWith('#')?c:'#d2b47b',register:()=>()=>{},contrast:()=> '#11191e'},FormData:class{constructor(form){this.rows=Object.entries(form.elements).map(([name,el])=>[name,el.value]);}[Symbol.iterator](){return this.rows[Symbol.iterator]();}}};context.window=context;vm.createContext(context);
 return {context,document,Node,emit,requests,charts,load(name){vm.runInContext(fs.readFileSync('gold_observatory/static/'+name+'.js','utf8'),context,{filename:name+'.js'});},flush:async()=>{for(let i=0;i<8;i++)await Promise.resolve();}};
}
module.exports={environment};
