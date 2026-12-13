import gzip
import json
import time

from gold_observatory.features import MarketEngine
from gold_observatory.models import Event,Book,canonical,digest
from gold_observatory.storage import Store
from gold_observatory.paper_candidate_service import CandidateService,source_boundary,verify
from test_paper_candidate import BASE,MIN,bar,protocol,context


def wait_for(check):
    until=time.monotonic()+8
    while time.monotonic()<until:
        value=check()
        if value:return value
        time.sleep(.05)
    raise AssertionError('Candidate worker did not reach the expected state')


def test_live_worker_reads_native_closes_and_archived_quotes_into_separate_reproducible_portfolio(tmp_path,monkeypatch):
    p,path=protocol(tmp_path);source=Store(p['source_database']);projection=MarketEngine()
    for i in range(20):source.ingest(bar(i,h=110,l=90),None,projection)
    for i in range(1,5):source.ingest(bar(i,'1h',o=100+i,h=106,l=99,c=100+i),None,projection)
    p.update(registered_us=BASE+5*60*MIN+1_000_000,source_boundary=source_boundary(source.db))
    p['requirements']['maximum_admissions']=1
    p['checksum']=digest({k:v for k,v in p.items() if k!='checksum'});path.write_text(json.dumps(p))
    clock=[p['registered_us']+1_000_000]
    monkeypatch.setattr('gold_observatory.paper_candidate_service.now_us',lambda:clock[0])
    def health():return {'runtime':{'state':'ready'},'candidate_source':context(clock[0])}
    service=CandidateService(p['source_database'],health,path,tmp_path/'paper.sqlite3');service.start()
    try:
        wait_for(lambda:service.snapshot().get('worker',{}).get('status')=='running')
        assert service.snapshot()['summary']['total']==0
        for event in (bar(20,o=90,h=93,l=88,c=92.5),bar(21,o=92.5,h=94,l=92,c=93.2)):
            clock[0]=event.received_us;source.ingest(event,None,projection)
            # Ensure each closed observation is consumed before the next arrives.
            wait_for(lambda:service.store and service.coach and service.coach.items)
            time.sleep(.6)
        def depth(bid):
            clock[0]+=6_000_000
            e=Event(instrument='delta:PAXGUSD',channel='book_full',event_us=clock[0],received_us=clock[0],
                payload=Book(bids=[{'price':bid,'size':1}],asks=[{'price':bid+.02,'size':1}],
                             coverage='full_book_checked',sequence=clock[0],checksum=0))
            raw=gzip.compress(canonical({'event':e.model_dump()}).encode())
            with source.db:source.db.execute('INSERT INTO compressed_depth(instrument,event_us,received_us,body) VALUES(?,?,?,?)',
                (e.instrument,e.event_us,e.received_us,raw))
        depth(93.2)
        wait_for(lambda:service.snapshot().get('summary',{}).get('total')==1)
        depth(110.1)
        wait_for(lambda:service.snapshot().get('summary',{}).get('resolved')==1)
        assert service.snapshot()['worker']['status']=='complete'
        assert source.db.execute('SELECT COUNT(*) FROM autonomous_updates').fetchone()[0]==0
        assert service.snapshot()['probability'] is None
    finally:service.stop();source.close()
    proof=verify(service.ledger_path,path)
    assert proof['verified'] and proof['updates_reproduced']>2 and not proof['source_journal_opened']
    # A completed experiment is read-only and does not need a fresh market
    # connection or start a second collection session after app restart.
    again=CandidateService(p['source_database'],lambda:{},path,service.ledger_path);again.start()
    try:
        wait_for(lambda:again.snapshot().get('worker',{}).get('status')=='complete')
        assert again.snapshot()['summary']['total']==1
    finally:again.stop()
