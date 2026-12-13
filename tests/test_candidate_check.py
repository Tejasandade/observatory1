from pathlib import Path

from scripts.check_forecast_candidate import check
from gold_observatory.historical_direction import DAY
from gold_observatory.minute_features import MINUTE


def plan():
    return {'study_id':'fixture','later_window':{'start_us':5*DAY,'end_us':19*DAY}}


def test_future_period_never_starts_download_or_training(tmp_path):
    def forbidden(*a,**k): raise AssertionError('No network or training is needed before later data exists')
    result=check(tmp_path,plan(),download=True,clock=lambda:4*DAY,downloader=forbidden,evaluator=forbidden)
    assert result['status']=='awaiting_new_candles' and not result['refitted']
    assert list(tmp_path.iterdir())==[]


def test_local_check_requests_download_only_when_later_dates_exist(tmp_path):
    result=check(tmp_path,plan(),clock=lambda:6*DAY)
    assert result['status']=='download_required'


def test_public_download_is_bounded_to_window_plus_context_and_never_refits(tmp_path):
    received=[]
    async def downloader(destination,instrument,frames,start,end,progress):
        received.append((instrument,frames,start,end));directory=Path(destination);directory.mkdir()
        (directory/'history-cache.sqlite3').write_bytes(b'test fixture')
    def evaluator(directory,caches,output):
        assert caches==[str(tmp_path/'later-candles/history-cache.sqlite3')]
        return {'heads':{'next_colour':{'primary':{'status':'collecting_later_candles'}}}}
    result=check(tmp_path,plan(),download=True,clock=lambda:6*DAY,
        downloader=downloader,evaluator=evaluator)
    assert received==[('delta:PAXGUSD',['1m'],(5*DAY-240*MINUTE)//1_000_000,(6*DAY-MINUTE)//1_000_000)]
    assert result['refitted'] is False and result['heads']['next_colour']=='collecting_later_candles'
