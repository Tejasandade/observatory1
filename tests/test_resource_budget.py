import asyncio
import json
from pathlib import Path

from gold_observatory.resource_budget import ResourceBudget, ResourceBudgetMiddleware, available_memory, MIB
from deploy.check_host import inspect


def test_compact_admission_releases_without_changing_live_paths():
    b=ResourceBudget('compact',lambda:512*MIB)
    assert b.enter() is None
    assert b.enter()[0]==429
    b.leave();assert b.enter() is None;b.leave()
    low=ResourceBudget('compact',lambda:100*MIB);assert low.enter()[0]==503;assert low.active==0
    async def run():
        calls=[];messages=[]
        async def app(scope,receive,send):calls.append(scope['path'])
        async def send(message):messages.append(message)
        async def receive():return {'type':'http.request','body':b''}
        gate=ResourceBudgetMiddleware(app,low)
        await gate({'type':'http','path':'/api/live-snapshot'},receive,send)
        await gate({'type':'http','path':'/api/replay'},receive,send)
        assert calls==['/api/live-snapshot'];assert messages[0]['status']==503
        assert json.loads(messages[1]['body'])['retryable'] is True
    asyncio.run(run())


def test_cgroup_headroom_limits_host_memory(tmp_path):
    proc=tmp_path/'proc';group=tmp_path/'cgroup';proc.mkdir();group.mkdir()
    (proc/'meminfo').write_text('MemAvailable: 5000000 kB\n')
    (group/'memory.max').write_text(str(1024*MIB));(group/'memory.current').write_text(str(900*MIB))
    assert available_memory(proc,group)==124*MIB
    (group/'memory.max').write_text('max');assert available_memory(proc,group)==5000000*1024


def test_preflight_distinguishes_arm_host_readiness_from_real_quota(tmp_path):
    good=inspect(tmp_path,'Linux','aarch64',2048*MIB,100*1024*MIB)
    assert good['host_checks_pass'];assert not good['oracle_quota_verified']
    small=inspect(tmp_path,'Linux','x86_64',300*MIB,100*1024*MIB)
    assert not small['host_checks_pass']
