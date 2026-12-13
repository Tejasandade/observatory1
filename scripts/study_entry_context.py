"""Freeze inputs and study entry filters without writing to live journals."""
import argparse,gzip,json,math,sys,time,urllib.request,urllib.parse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gold_observatory.models import FRAMES,now_us,digest
from gold_observatory.chart_history import download_cache_page,archive_page
from gold_observatory.entry_research import study
from gold_observatory.entry_baseline import build
from gold_observatory.economic_calendar import refresh

ROOT=Path(__file__).resolve().parents[1]

def get(path,params=None):
 url='https://api.india.delta.exchange/v2/'+path
 if params:url+='?'+urllib.parse.urlencode(params)
 request=urllib.request.Request(url,headers={'User-Agent':'CandlexResearch/1.0'})
 with urllib.request.urlopen(request,timeout=18) as response:
  body=response.read(4000000)
  if len(body)>=4000000:raise ValueError('Public research response too large')
  data=json.loads(body)
 if not data.get('success'):raise ValueError('Public market data rejected')
 time.sleep(.15)
 return data['result']

def eth_bars(frame,count,cutoff):
 duration=FRAMES[frame];before=int(cutoff/1e6);result={}
 for _ in range((count+899)//900):
  rows=get('history/candles',dict(symbol='ETHUSD',resolution=frame,start=before-duration*900,end=before))
  if not rows:break
  for row in rows:
   start=int(row['time']);end=start+duration
   if end*1000000>cutoff:continue
   result[start]=dict(timeframe=frame,start_us=start*1000000,end_us=end*1000000,
    open=float(row['open']),high=float(row['high']),low=float(row['low']),close=float(row['close']),
    volume=float(row['volume']) if row.get('volume') is not None else None,volume_unit='contracts',price_basis='venue_trades',complete=True)
  edge=min(int(r['time']) for r in rows)
  if edge>=before:break
  before=edge
 return [result[k] for k in sorted(result)][-count:]

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--bars',type=int,default=1800);parser.add_argument('--with-eth',action='store_true');parser.add_argument('--frozen');parser.add_argument('--destination',default='artifacts/entry-study-20261101');args=parser.parse_args()
 if not 300<=args.bars<=3600:raise ValueError('Use 300–3600 candles per timeframe')
 out=ROOT/args.destination;out.mkdir(parents=True,exist_ok=True);cutoff=now_us()-10_000_000
 if args.frozen:
  with gzip.open(args.frozen,'rt',encoding='utf-8') as f:frozen=json.load(f)
  saved=frozen.pop('checksum');assert digest(frozen)==saved;frozen['checksum']=saved
  return run_study(frozen,out)
 baseline=build(ROOT/'data/observatory.sqlite3',include_records=True)
 (out/'forward-baseline.json').write_text(json.dumps(baseline,indent=2),encoding='utf-8')
 print(json.dumps({'forward_paper_entries':baseline['summary']['total'],'forward_resolved':baseline['summary']['resolved']}),flush=True)
 datasets={};scenarios={};metadata={};source_info={}
 for market in ['delta:PAXGUSD','delta:BTCUSD']+(['delta:ETHUSD'] if args.with_eth else []):
  symbol=market.split(':')[1];datasets[market]={}
  product=get('products/'+symbol);ticker=get('tickers/'+symbol);tick=float(product['tick_size']);mark=float(ticker['mark_price'])
  fee=2*mark*float(product['taker_commission_rate'])*1.18
  costs=math.ceil((fee+2*tick)*1.25/tick)*tick
  costs=max(costs,1.25 if symbol=='PAXGUSD' else 120 if symbol=='BTCUSD' else costs)
  bid,ask=ticker.get('quotes',{}).get('best_bid'),ticker.get('quotes',{}).get('best_ask')
  spread=max(tick,float(ask)-float(bid)) if bid and ask else 2*tick
  scenarios[market]=dict(costs=costs,tick=tick,spread=spread,slippage=tick)
  source_info[market]={'product':{k:product.get(k) for k in ('symbol','state','tick_size','contract_value','taker_commission_rate')},'observed_us':now_us(),'scenario_basis':'Current public fee/spread snapshot plus 18% fee-tax assumption and 25% buffer, applied to past candles as a declared sensitivity scenario; historical execution costs unknown.'}
  if symbol=='ETHUSD':metadata[market]={'volume_label':'Delta ETHUSD contracts · isolated research'}
  for frame in FRAMES:
   if symbol=='ETHUSD':bars=eth_bars(frame,args.bars,cutoff)
   else:
    rows={}
    for e in download_cache_page(ROOT/'data/candle-downloads/history-cache.sqlite3',market,frame,cutoff,args.bars):rows[e.payload.start_us]=e
    for e in archive_page(ROOT/'data/observatory.sqlite3',market,frame,cutoff,args.bars):
     old=rows.get(e.payload.start_us)
     if old is None or e.received_us>old.received_us:rows[e.payload.start_us]=e
    bars=[e.payload.model_dump() for _,e in sorted(rows.items())][-args.bars:]
   datasets[market][frame]=bars
   print(json.dumps({'instrument':market,'frame':frame,'frozen_bars':len(bars)}),flush=True)
 frozen={'cutoff_us':cutoff,'datasets':datasets,'scenarios':scenarios,'metadata':metadata,'sources':source_info}
 frozen['checksum']=digest(frozen)
 with gzip.open(out/'frozen-inputs.json.gz','wt',encoding='utf-8') as f:json.dump(frozen,f,separators=(',',':'))
 run_study(frozen,out)

def run_study(frozen,out):
 datasets=frozen['datasets'];scenarios=frozen['scenarios'];metadata=frozen['metadata'];cutoff=frozen['cutoff_us']
 report={'version':'entry-context-study-v1','cohorts':[]}
 for market in datasets:
  for frame in FRAMES:
   from gold_observatory.entry_research import cohort_study,HIGHER,FILTERS
   peer='delta:BTCUSD' if market!='delta:BTCUSD' else 'delta:PAXGUSD'
   row=cohort_study(market,frame,datasets[market][frame],datasets[market].get(HIGHER[frame],[]),**scenarios[market],
        metadata={market:metadata[market]} if market in metadata else None,
        own_hourly=datasets[market]['1h'],peer_hourly=datasets.get(peer,{}).get('1h',[]))
   report['cohorts'].append(row)
   print(json.dumps({'instrument':market,'frame':frame,'status':row['status'],'resolved':row.get('summary',{}).get('resolved'),'winner':row.get('selected_on_first_60_percent')}),flush=True)
 report.update(holdout_scope='Holdout is excluded from filter choice within this run; prior reuse of these market periods is possible. This is not an independently collected validation cohort.',filters=list(FILTERS),created_us=now_us(),inputs_checksum=frozen['checksum'],cutoff_us=cutoff,promotion_allowed=False,
  basis='Frozen final-revision candles; existing entry rules, explicit current-cost next-open scenarios. 60/20/20 chronological partitions, crossing outcomes purged, one-bar boundary embargo. Filters subset frozen baseline entries. Historical news/depth not reconstructed. No live performance or broker fills claimed.',
  code_hashes={name:digest((ROOT/'gold_observatory'/name).read_text(encoding='utf-8')) for name in ['entry_research.py','autonomous.py','replay.py','features.py']})
 report['checksum']=digest(report)
 (out/'historical-study.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
 (ROOT/'artifacts/entry-study-latest.json').write_text(json.dumps({'report':(out/'historical-study.json').relative_to(ROOT).as_posix(),'baseline':(out/'forward-baseline.json').relative_to(ROOT).as_posix(),'checksum':report['checksum']}),encoding='utf-8')
 print(json.dumps({'report':str(out/'historical-study.json'),'checksum':report['checksum'],'promoted':False}),flush=True)
if __name__=='__main__':main()
