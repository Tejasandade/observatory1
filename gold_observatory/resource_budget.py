"""Admission limits for optional historical work; live feeds keep priority.

No process killing or invented memory readings. Compact profile is opt-in.
"""
import os
import sys
import threading
from pathlib import Path

from starlette.responses import JSONResponse

MIB=1024**2


def available_memory(proc_root=Path('/proc'),cgroup_root=Path('/sys/fs/cgroup')):
    """Available host bytes, constrained by a Linux cgroup where readable."""
    values=[]
    try:
        info=dict(line.split(':',1) for line in (proc_root/'meminfo').read_text().splitlines() if ':' in line)
        values.append(int(info['MemAvailable'].split()[0])*1024)
    except (OSError,ValueError,KeyError):pass
    try:
        # The cgroup namespace normally exposes the container's own root here.
        limit=(cgroup_root/'memory.max').read_text().strip()
        current=int((cgroup_root/'memory.current').read_text().strip())
        if limit!='max':values.append(max(0,int(limit)-current))
    except (OSError,ValueError):pass
    if not values and sys.platform=='win32':
        try:
            import ctypes
            class Memory(ctypes.Structure):
                _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(k,ctypes.c_ulonglong) for k in ('total','available','page_total','page_available','virtual_total','virtual_available','extended')]
            m=Memory();m.length=ctypes.sizeof(m)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):values.append(m.available)
        except (AttributeError,OSError):pass
    return min(values) if values else None


class ResourceBudget:
    def __init__(self,profile=None,memory=available_memory):
        self.profile=profile or os.getenv('GOLD_DEPLOY_PROFILE','standard')
        if self.profile not in ('standard','compact','balanced'):raise ValueError('Unknown GOLD_DEPLOY_PROFILE')
        self.enabled=self.profile!='standard';self.maximum=1 if self.profile=='compact' else 2
        self.reserve=(256 if self.profile=='compact' else 160)*MIB
        self.memory=memory;self.active=0;self.lock=threading.Lock()

    def enter(self):
        if not self.enabled:return None
        with self.lock:
            free=self.memory()
            if free is not None and free<self.reserve:return (503,'Historical work paused for memory headroom; live capture remains active.')
            if self.active>=self.maximum:return (429,'Another historical task is running; retry shortly.')
            self.active+=1
        return None

    def leave(self):
        if self.enabled:
            with self.lock:self.active=max(0,self.active-1)


class ResourceBudgetMiddleware:
    paths={'/api/chart-history','/api/replay','/api/replay-flow','/api/depth-history','/api/candle-audit','/api/methodology','/api/workspace/sessions'}
    def __init__(self,app,budget=None):self.app=app;self.budget=budget or ResourceBudget()

    async def __call__(self,scope,receive,send):
        selected=scope['type']=='http' and scope.get('path') in self.paths
        if not selected:return await self.app(scope,receive,send)
        rejected=self.budget.enter()
        if rejected:
            status,message=rejected
            return await JSONResponse({'detail':message,'retryable':True},status_code=status,
                headers={'Retry-After':'5'})(scope,receive,send)
        try:await self.app(scope,receive,send)
        finally:self.budget.leave()
