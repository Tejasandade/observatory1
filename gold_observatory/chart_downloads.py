"""One bounded Delta history page into the research journal, separate from live decisions."""
import time
import asyncio
import os
from pathlib import Path
from starlette.concurrency import run_in_threadpool

from .models import FRAMES, now_us
from .instruments import INSTRUMENTS
from .providers import DELTA_REST, get_json, Packet, normalize, FeedError
from .features import MarketEngine
from .storage import Store


def persist_page(path, packet):
    store=Store(path)
    try:
        raw=store.raw('delta',packet.channel,packet.received_us,packet.body,packet.instrument)
        engine=MarketEngine()
        events=normalize(packet)
        for event in events:
            store.ingest(event,raw,engine)
        return len(events)
    finally:store.close()


async def download_page(runtime,instrument,base,cutoff,count):
    if runtime.offline or runtime.fatal:
        return {'status':'unavailable','message':'Offline: only saved history is available.'}
    if base not in FRAMES:
        return {'status':'unavailable','message':'No native provider interval.'}
    async with runtime._delta_history_lock:
        if time.monotonic()<runtime._delta_history_next:
            return {'status':'busy','message':'History rate budget: retry in a few seconds.'}
        runtime._delta_history_next=time.monotonic()+2
        duration=FRAMES[base]
        end=min(cutoff,now_us())//1_000_000
        # Public API supports up to 2000 rows. Calendar views request daily
        # inputs rather than trying to derive years from a short minute buffer.
        end=end//duration*duration
        start=max(0,end-duration*min(2000,count))
        path=os.getenv('GOLD_RESEARCH_DB','data/research.sqlite3')
        live=runtime.store.db.execute('PRAGMA database_list').fetchone()[2]
        if live and Path(path).resolve()==Path(live).resolve():
            return {'status':'unavailable','message':'Research archive must be separate from the live journal.'}
        try:
            cache=getattr(runtime,'_chart_download_cache',None)
            if cache is None:cache={};runtime._chart_download_cache=cache
            key=(instrument,base,start,end)
            if key in cache and time.monotonic()-cache[key][0]<300:
                return {**cache[key][1],'cached':True}
            body=await get_json(runtime.client,DELTA_REST+'/history/candles',
                {'symbol':INSTRUMENTS[instrument]['symbol'],'resolution':base,'start':start,'end':end})
            packet=Packet('delta','candles:'+base,body,now_us(),historical=True,instrument=instrument)
            count=await run_in_threadpool(persist_page,path,packet)
            result={'status':'complete' if count else 'empty','rows':count,
                    'requested_start_us':start*1_000_000,
                    'message':'Provider page archived.' if count else 'No candles returned for this requested period; provider coverage may end here.'}
            if len(cache)>64:cache.clear()
            cache[key]=(time.monotonic(),result)
            return result
        except asyncio.CancelledError:raise
        except FeedError as error:
            runtime._delta_history_next=time.monotonic()+max(10,error.delay)
            return {'status':'error','message':'Provider history is paused or rate limited. Existing saved candles are retained.'}
        except Exception:
            runtime._delta_history_next=time.monotonic()+10
            return {'status':'error','message':'Provider history unavailable. Existing saved candles are retained.'}
