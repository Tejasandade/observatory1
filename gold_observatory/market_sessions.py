"""Conventional liquidity windows, not exchange hours or holiday calendars."""
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo

DEFINITIONS=(
    {'id':'sydney','name':'Sydney','zone':'Australia/Sydney','start':8,'end':17,'color':'#ba9de0'},
    {'id':'tokyo','name':'Tokyo','zone':'Asia/Tokyo','start':9,'end':18,'color':'#82b8ed'},
    {'id':'london','name':'London','zone':'Europe/London','start':8,'end':17,'color':'#d2b47b'},
    {'id':'new_york','name':'New York','zone':'America/New_York','start':8,'end':17,'color':'#71cbb1'},
)


def snapshot(now):
    rows=[]
    for definition in DEFINITIONS:
        local=datetime.fromtimestamp(now/1e6,ZoneInfo(definition['zone']))
        start=local.replace(hour=definition['start'],minute=0,second=0,microsecond=0)
        end=start.replace(hour=definition['end'])
        active=local.weekday()<5 and start<=local<end
        upcoming=start
        if local>=start or local.weekday()>=5:
            upcoming+=timedelta(days=1)
        while upcoming.weekday()>=5:upcoming+=timedelta(days=1)
        rows.append({**definition,'active':active,'local_clock':local.strftime('%H:%M'),
                     'next_boundary_us':int((end if active else upcoming).timestamp()*1e6)})
    return {'asof_us':now,'sessions':rows,'active':[r['id'] for r in rows if r['active']],
            'basis':'Conventional weekday liquidity windows in each city local time; DST automatic. Holidays and venue trading hours are separate. Crypto markets can trade outside these windows.'}
