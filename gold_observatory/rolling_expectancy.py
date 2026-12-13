"""Prior-month evidence and forecast-optimism correction for isolated research."""
import math
import random
from collections import defaultdict

VERSION='rolling-expectancy-v1'
DAY=86_400_000_000
SETTINGS={'training_days':90,'calibration_months':1,'minimum_calibration_trades':12,
          'minimum_calibration_dates':10,'block_days':7,'draws':4000,'seed':20261103}


def optimism_upper(rows):
    """Dependence-aware upper estimate of prediction minus realized payoff.

    Uses only prior calibration admissions. Resamples days, keeping related
    trades together; the result is uncertainty about bias, not future PnL.
    """
    groups=defaultdict(list)
    for row in rows:
        if row.get('net_r') is None:return None
        groups[row['entry_us']//DAY].append(row['predicted_net_r']-row['net_r'])
    days=sorted(groups)
    if len(days)<10:return None
    values=[groups.get(d,[]) for d in range(days[0],days[-1]+1)]
    rng=random.Random(SETTINGS['seed']);draws=[];n=len(values)
    for _ in range(SETTINGS['draws']):
        sample=[]
        while len(sample)<n:
            i=rng.randrange(n);sample.extend(values[(i+j)%n] for j in range(7))
        errors=[e for day in sample[:n] for e in day]
        if errors:draws.append(sum(errors)/len(errors))
    if not draws:return None
    draws.sort();return max(0.,draws[min(len(draws)-1,int(.975*len(draws)))])


def admission_gate(metrics,bias):
    checks={'enough_trades':metrics['admissions']>=12,'enough_dates':metrics['entry_days']>=10,
            'known_paths':metrics['unknown_paths']==0,
            'positive_net_evidence':(metrics.get('daily_sum_net_r_lower_97_5') or -1)>0,
            'bias_available':bias is not None and math.isfinite(bias)}
    return {'allowed':all(checks.values()),'checks':checks}
