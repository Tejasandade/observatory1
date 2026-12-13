"""Conservative price-grid correction; original v1 artifacts stay reproducible."""
from .breakout_admission import *
from . import breakout_admission as original

VERSION='closed-break-admission-v1.1'


def proposals(bars,frame,tick):
    for p in original.proposals(bars,frame,tick):
        i=p['index'];prior=bars[i-20:i];hi=max(b['high'] for b in prior);lo=min(b['low'] for b in prior)
        long=p['side']==1
        # Original producer references round structural stops away from entry,
        # and objectives toward entry. Never gain reward through rounding.
        p['stop']=grid(bars[i]['low']-.1*p['atr'],tick,False) if long else grid(bars[i]['high']+.1*p['atr'],tick,True)
        p['target']=grid(hi+(hi-lo),tick,False) if long else grid(lo-(hi-lo),tick,True)
        yield p
