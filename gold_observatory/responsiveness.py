"""Bounded timing diagnostics. No query strings, cookies, bodies or frame locals."""
import logging
import sys
import threading
import time
import traceback
from pathlib import Path

log = logging.getLogger(__name__)


class LoopWatchdog:
    def __init__(self, performance, threshold=2.5, clock=time.monotonic):
        self.performance, self.threshold, self.clock = performance, threshold, clock
        self.heartbeat = clock()
        self.thread_id = threading.get_ident()
        self.last_report = float('-inf')
        self.closed = threading.Event()
        self.thread = None

    def beat(self):
        self.heartbeat = self.clock()

    def check(self):
        now = self.clock()
        lag = now-self.heartbeat
        if lag < self.threshold or now-self.last_report < 20:
            return None
        frame = sys._current_frames().get(self.thread_id)
        stack = [f'{Path(f.filename).name}:{f.lineno}:{f.name}'
                 for f in traceback.extract_stack(frame,limit=14)] if frame else []
        event = {'at_us':time.time_ns()//1000,'unresponsive_ms':round(lag*1000,1),'stack':stack}
        self.performance['last_stall'] = event
        self.last_report = now
        log.warning('Event loop heartbeat missing %.0fms; stack=%s',lag*1000,' > '.join(stack))
        return event

    def start(self):
        def watch():
            while not self.closed.wait(1):
                self.check()
        self.beat()
        self.thread = threading.Thread(target=watch,name='candlex-loop-watchdog',daemon=True)
        self.thread.start()

    def stop(self):
        self.closed.set()
        if self.thread:
            self.thread.join(timeout=1.5)


class RequestTiming:
    def __init__(self,app,clock=time.monotonic):
        self.app,self.clock=app,clock

    async def __call__(self,scope,receive,send):
        if scope['type']!='http' or scope.get('path')=='/api/live':
            return await self.app(scope,receive,send)
        started=self.clock();status=None
        async def measured_send(message):
            nonlocal status
            if message['type']=='http.response.start':status=message['status']
            await send(message)
        try:
            await self.app(scope,receive,measured_send)
        finally:
            elapsed=round((self.clock()-started)*1000,1)
            runtime=getattr(getattr(scope.get('app'),'state',None),'runtime',None)
            if runtime and elapsed>=1000:
                row={'at_us':time.time_ns()//1000,'path':scope.get('path','')[:160],
                     'method':scope.get('method'),'status':status,'elapsed_ms':elapsed}
                runtime.performance['slow_requests']=(runtime.performance.get('slow_requests',[])+[row])[-12:]
                log.warning('Slow response %s %s status=%s %.0fms',row['method'],row['path'],status,elapsed)
