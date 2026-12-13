"""Versioned Delta candle targets for offline research, never live model promotion.

Delta history carries the last price through zero-volume minutes. Those rows
are clock placeholders, not new executions defining a traded five-minute open.
The reconstruction is checked against saved native five-minute candles by the
audit runner. Do not generalize its semantics to another venue without checking.
"""
from decimal import Decimal

VERSION = 'delta-traded-minute-target-v1'
MINUTE = 60_000_000


def number(value):
    try:
        result = Decimal(str(value))
    except Exception as error:
        raise ValueError('Require a finite numeric value') from error
    if not result.is_finite():
        raise ValueError('Require a finite numeric value')
    return result


def colour(opening, close, neutral_band='0'):
    """0=red, 1=flat, 2=green. A nonzero neutral band is an explicit target choice."""
    band = number(neutral_band)
    if band < 0:
        raise ValueError('Neutral band cannot be negative')
    change = number(close) - number(opening)
    return 2 if change > band else 0 if change < -band else 1


def five_minute_target(minutes):
    """Require all five source rows; exclude empty placeholders from traded OHLC.

    Result values are Decimals. No absent volume is treated as zero and no
    missing minutes are filled. An entirely empty bar is valid only if every
    source price is the same carried price.
    """
    if len(minutes) != 5:
        raise ValueError('Require exactly five consecutive minutes')
    start = int(minutes[0]['start_us'])
    if start % (5 * MINUTE):
        raise ValueError('Target must start on a five-minute boundary')
    rows = []
    for index, minute in enumerate(minutes):
        if int(minute['start_us']) != start + index * MINUTE or int(minute['end_us']) != start + (index + 1) * MINUTE:
            raise ValueError('Missing, duplicate or unordered minute')
        row = {key: number(minute[key]) for key in ('open', 'high', 'low', 'close', 'volume')}
        if row['volume'] < 0 or row['low'] <= 0 or not row['low'] <= min(row['open'], row['close']) <= max(row['open'], row['close']) <= row['high']:
            raise ValueError('Invalid minute OHLC or volume')
        if row['volume'] == 0 and len({row[k] for k in ('open', 'high', 'low', 'close')}) != 1:
            raise ValueError('Zero-volume minute contains unexplained price movement')
        rows.append(row)
    traded = [row for row in rows if row['volume'] > 0]
    if not traded:
        if len({row['close'] for row in rows}) != 1:
            raise ValueError('Empty bar has inconsistent carried prices')
        traded = rows
    result = dict(start_us=start, end_us=start + 5 * MINUTE,
                  open=traded[0]['open'], high=max(r['high'] for r in traded),
                  low=min(r['low'] for r in traded), close=traded[-1]['close'],
                  volume=sum(r['volume'] for r in rows),
                  traded_minutes=sum(r['volume'] > 0 for r in rows),
                  version=VERSION)
    result['body_sign_label'] = colour(result['open'], result['close'])
    result['one_tick_label'] = colour(result['open'], result['close'], '.01')
    return result
