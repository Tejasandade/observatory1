"""Shared minute-prefix features. Only explicitly supplied closed minutes are used."""
import math

from .research_features import FEATURE_NAMES as CLOSED_NAMES, features, label

MINUTE = 60_000_000
PARENT = 5 * MINUTE
FEATURE_NAMES = CLOSED_NAMES + ['elapsed_fraction', 'prefix_body', 'prefix_range',
    'prefix_location', 'prefix_relative_volume', 'prefix_volume_missing',
    'opening_gap', 'last_minute_body']


def prefix_features(context, prefix, tick):
    if not 1 <= len(prefix) <= 4 or len(context) < 60:
        return None
    context = context[-60:]
    start = int(prefix[0]['start_us'])
    if start % PARENT or int(context[-1]['end_us']) != start:
        return None
    rows = list(context) + list(prefix)
    for i, row in enumerate(rows):
        if int(row['end_us']) - int(row['start_us']) != MINUTE:
            return None
        if i and int(rows[i-1]['end_us']) != int(row['start_us']):
            return None
        o,h,l,c = (float(row[k]) for k in ('open','high','low','close'))
        if not all(math.isfinite(v) and v > 0 for v in (o,h,l,c)) or not l <= min(o,c) <= max(o,c) <= h:
            return None
    f = features(context, tick)
    if not f:
        return None
    scale = f['scale'];opening = float(prefix[0]['open']);close = float(prefix[-1]['close'])
    high = max(float(r['high']) for r in prefix);low = min(float(r['low']) for r in prefix)
    volumes = [float(r['volume']) if r['volume'] is not None else float('nan') for r in rows[-(20+len(prefix)):]]
    known = all(math.isfinite(v) and v >= 0 for v in volumes)
    mean = sum(volumes[:-len(prefix)])/20 if known else 0
    relative = sum(volumes[-len(prefix):])/(mean*len(prefix)) if mean > 0 else 0
    values = f['values'] + [len(prefix)/5, (close-opening)/scale, (high-low)/scale,
        (close-low)/max(tick,high-low)-.5, min(10,relative), float(not known or mean <= 0),
        (opening-f['reference'])/scale, (close-float(prefix[-1]['open']))/scale]
    return {'values':values,'scale':scale,'parent_start_us':start,'prefix_end_us':int(prefix[-1]['end_us']),
        'completed_minutes':len(prefix),'prefix_class':label(close-opening,tick),'mark':close,
        'opening':opening,'baseline_key':(len(prefix)-1)*3+label(close-opening,tick)}
