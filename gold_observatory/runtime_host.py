"""One market-runtime loop, isolated from HTTP serving and authentication.

All endpoint work which touches mutable market state is dispatched to its owning
loop. Published live views are detached copies; a blocked journal cannot freeze
the HTTP loop or make an old observation acquire a new observation timestamp.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import copy
import functools
import inspect
import logging
import threading
import time
import json
import os
from pathlib import Path

from fastapi import HTTPException
from fastapi.routing import APIRoute

from .models import now_us

log = logging.getLogger(__name__)


class RuntimeHost:
    def __init__(self, factory, publish=None, max_pending=32, telemetry_path=None):
        self.factory, self.publish_runtime = factory, publish
        self.max_pending = max_pending
        self.runtime = self.loop = self.thread = None
        self.started = time.monotonic()
        self.ready = concurrent.futures.Future()
        self.closed = threading.Event()
        self.lock = threading.Lock()
        self.pending = 0
        self.wanted = {}
        self.live_views = {}
        self.initial_tasks = {}
        self.health_view = None
        self.heartbeat = None
        self.error = None
        self.telemetry_path=Path(telemetry_path) if telemetry_path else None
        self.telemetry_at=0
        self.continuity={'heartbeat_gaps':0,'gap_seconds':0.,'longest_gap_s':0.}
        self.previous_publish=None

    def start(self):
        self.thread = threading.Thread(target=self._thread, name='candlex-market-runtime', daemon=True)
        self.thread.start()

    def _thread(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._serve())
        except BaseException:
            self.error = 'Market runtime stopped; inspect the application log.'
            if not self.ready.done():
                self.ready.set_exception(RuntimeError(self.error))
            log.exception('Market runtime host failed')
        finally:
            tasks = asyncio.all_tasks(self.loop)
            for task in tasks:
                task.cancel()
            if tasks:
                self.loop.run_until_complete(asyncio.gather(*tasks, return_exceptions=True))
            self.loop.run_until_complete(self.loop.shutdown_default_executor())
            self.loop.close()

    async def _serve(self):
        self.runtime = self.factory()
        if self.publish_runtime:
            self.publish_runtime(self.runtime)
        await self.runtime.start()
        # Readiness includes the first detached health/context publication.
        # Otherwise a caller can observe ready before any heartbeat exists.
        self._publish()
        self.ready.set_result(True)
        try:
            while not self.closed.is_set():
                self._publish()
                await asyncio.sleep(.5)
        finally:
            await self.runtime.stop()

    def _publish(self):
        rt = self.runtime
        now = now_us()
        mono=time.monotonic()
        if self.previous_publish is not None:
            gap=mono-self.previous_publish
            if gap>5:
                self.continuity['heartbeat_gaps']+=1
                self.continuity['gap_seconds']=round(self.continuity['gap_seconds']+gap,2)
                self.continuity['longest_gap_s']=round(max(gap,self.continuity['longest_gap_s']),2)
        self.previous_publish=mono
        with self.lock:
            wanted = list(self.wanted.items())
        views = {}
        for key, requested_at in wanted:
            if time.monotonic() - requested_at > 25:
                continue
            instrument, frame = key
            rt.live_chart.touch(instrument, '1m' if frame.endswith(('s', 't')) else frame)
            try:
                views[key] = copy.deepcopy(rt.snapshot_live(instrument, frame))
            except Exception:
                log.exception('Live view publication failed for %s %s', instrument, frame)
        health = copy.deepcopy({'status': 'capture_failed' if rt.fatal else 'running',
            'offline': rt.offline, 'feeds': rt.health_snapshot(now),
            'queue_depth': rt.queue.qsize(), 'performance': rt.performance,
            'continuity':{**self.continuity,'basis':'Market heartbeat gaps over 5 seconds during this process; not external uptime or an SLA.'}})
        if hasattr(rt,'products'):
            from .paper_candidate import source_context
            health['candidate_source']=source_context(rt,now)
        if hasattr(rt,'engine') and hasattr(rt,'broker_blocks'):
            from .reliability import market_readiness
            health['entry_readiness']=market_readiness(rt,now)
        with self.lock:
            self.wanted = {k: t for k, t in self.wanted.items() if time.monotonic() - t < 25}
            self.live_views = views
            self.health_view = health
            self.heartbeat = time.monotonic()
        if self.telemetry_path and time.monotonic()-self.telemetry_at>10:
            self.telemetry_at=time.monotonic()
            value={'pid':os.getpid(),'updated_us':now,'capture_failed':bool(rt.fatal),'queue_depth':rt.queue.qsize(),
                   'entry_gate':rt.performance.get('entry_gate'),
                   'candidate_source':health.get('candidate_source'),
                   'startup':rt.performance.get('startup'),'checkpoint':rt.performance.get('checkpoint'),
                   'raw_archive':rt.performance.get('raw_archive'),'loop_lag_ms':rt.performance.get('loop_lag_ms'),
                   'loop_lag_max_ms':rt.performance.get('loop_lag_max_ms')}
            try:
                self.telemetry_path.parent.mkdir(parents=True,exist_ok=True)
                temporary=self.telemetry_path.with_suffix('.tmp')
                temporary.write_text(json.dumps(value),encoding='utf-8');temporary.replace(self.telemetry_path)
            except OSError:log.warning('Local runtime telemetry file unavailable')

    async def wait_ready(self):
        return await asyncio.wrap_future(self.ready)

    async def call(self, fn, *args, **kwargs):
        if not self.ready.done() or self.error or self.closed.is_set():
            raise HTTPException(503, self.error or 'Market archive is loading; retry shortly.', headers={'Retry-After': '2'})
        with self.lock:
            if self.pending >= self.max_pending:
                raise HTTPException(503, 'Market request queue is full; retry shortly.', headers={'Retry-After': '2'})
            self.pending += 1
        async def invoke():
            value = fn(*args, **kwargs)
            return await value if inspect.isawaitable(value) else value
        try:
            future = asyncio.run_coroutine_threadsafe(invoke(), self.loop)
        except BaseException:
            with self.lock:
                self.pending -= 1
            raise
        def finished(_):
            with self.lock:
                self.pending -= 1
        future.add_done_callback(finished)
        # A disconnected HTTP client must not cancel an already accepted write.
        return await asyncio.shield(asyncio.wrap_future(future))

    def health(self):
        with self.lock:
            value = copy.deepcopy(self.health_view)
            heartbeat, pending = self.heartbeat, self.pending
        age = time.monotonic() - heartbeat if heartbeat is not None else None
        state = 'failed' if self.error or value and value.get('status')=='capture_failed' else 'starting' if not self.ready.done() else 'delayed' if age is None or age > 5 else 'ready'
        if value is None:
            value = {'status': 'starting', 'feeds': [], 'performance': {}, 'queue_depth': 0}
        value['runtime'] = {'state': state, 'heartbeat_age_s': round(age, 2) if age is not None else None,
                            'pending_requests': pending, 'uptime_s': round(time.monotonic() - self.started, 1)}
        if state in ('failed', 'starting', 'delayed'):
            value['status'] = state
        if self.error:
            value['message'] = self.error
        return value

    async def live(self, instrument, frame):
        key = instrument, frame
        with self.lock:
            self.wanted[key] = time.monotonic()
            if len(self.wanted) > 32:
                self.wanted.pop(min(self.wanted, key=self.wanted.get))
            value = copy.deepcopy(self.live_views.get(key))
        if value is None:
            def initial():
                with self.lock:
                    published = copy.deepcopy(self.live_views.get(key))
                if published is not None:
                    return published
                self.runtime.live_chart.touch(instrument, '1m' if frame.endswith(('s', 't')) else frame)
                return copy.deepcopy(self.runtime.snapshot_live(instrument, frame))
            # Identical pane subscriptions share the initial owner-loop read.
            # The caller's cancellation cannot cancel another pane's request.
            task = self.initial_tasks.get(key)
            if task is None:
                task = self.initial_tasks[key] = asyncio.create_task(self.call(initial))
                def done(future):
                    if self.initial_tasks.get(key) is future:
                        self.initial_tasks.pop(key, None)
                    if not future.cancelled(): future.exception()
                task.add_done_callback(done)
            value = copy.deepcopy(await asyncio.shield(task))
            with self.lock:
                self.live_views[key] = copy.deepcopy(value)
        observed = value['server_us']
        current = now_us()
        value['server_us'] = current
        value['runtime'] = {'snapshot_us': observed, 'snapshot_age_s': max(0, (current-observed)/1e6)}
        if current-observed > 5e6:
            value['runtime']['state'] = 'delayed'
            # Leave quote/trade/analysis receipts unchanged: clients age them.
            value['fatal'] = value.get('fatal') or 'Market processing delayed; observations may be stale.'
        return value

    async def stop(self):
        self.closed.set()
        if self.thread:
            # The owner loop finishes a synchronous in-flight transaction first.
            await asyncio.to_thread(self.thread.join, 30)
            if self.thread.is_alive():
                log.error('Market runtime still stopping after 30 seconds')


def route_class(app):
    """Keep HTTP parsing/security on the HTTP loop, domain work on its owner."""
    direct = {'/api/health', '/api/readiness', '/api/instruments', '/api/live', '/api/live-snapshot', '/api/reliability', '/api/paper-candidate'}
    class MarketRoute(APIRoute):
        def __init__(self, path, endpoint, *args, **kwargs):
            if path.startswith('/api/') and path not in direct and not path.startswith('/api/access/'):
                original = endpoint
                @functools.wraps(original)
                async def endpoint(*values, **named):
                    return await app.state.runtime_host.call(original, *values, **named)
                # Resolve forward annotations in the original module namespace.
                endpoint.__signature__ = inspect.signature(original, eval_str=True)
            super().__init__(path, endpoint, *args, **kwargs)
    return MarketRoute
