"""Bounded public fee observations and conservative entry-cost checks. No orders."""
import asyncio
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
import threading
import urllib.request

from .models import digest, now_us

VERSION = 'entry-fee-review-v1'
MARKETS = {'delta:BTCUSD': 'BTCUSD', 'delta:PAXGUSD': 'PAXGUSD'}
BASE = 'https://api.india.delta.exchange/v2/products/'
GST_MULTIPLIER = 1.18
MAX_AGE_US = 3600_000_000
PATH = Path(__file__).resolve().parents[1] / 'data/execution-fees.json'


def number(value):
    if isinstance(value, bool):
        raise ValueError('Boolean is not a product number')
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('Non-finite product number')
    return value


def product_record(instrument, product, observed_us, raw_hash=None):
    if (instrument not in MARKETS or product.get('symbol') != MARKETS[instrument]
            or product.get('contract_type') != 'perpetual_futures'
            or product.get('state') != 'live' or product.get('trading_status') != 'operational'):
        raise ValueError('Product is not the operational execution contract')
    rate = number(product['taker_commission_rate'])
    tick = number(product['tick_size']); contract = number(product['contract_value'])
    if not 0 <= rate <= .02 or min(tick, contract) <= 0 or type(observed_us) is not int or observed_us <= 0:
        raise ValueError('Invalid fee/product observation')
    row = dict(version=VERSION, instrument=instrument, symbol=MARKETS[instrument],
               taker_rate=rate, tick_size=tick, contract_value=contract,
               observed_us=observed_us, source=BASE + MARKETS[instrument], raw_sha256=raw_hash)
    row['id'] = digest(row)
    return row


class FeeSchedule:
    """Two cached public products; network refresh never runs on the market actor."""
    def __init__(self, path=PATH):
        self.path = Path(path); self.lock = threading.Lock(); self.rows = {}; self.errors = {}
        try:
            if self.path.stat().st_size <= 32000:
                for instrument, row in json.loads(self.path.read_text())['products'].items():
                    if instrument not in MARKETS or row['id'] != digest({k:v for k,v in row.items() if k != 'id'}):
                        continue
                    canonical = product_record(instrument, dict(symbol=row['symbol'], contract_type='perpetual_futures',
                        state='live', trading_status='operational', taker_commission_rate=row['taker_rate'],
                        tick_size=row['tick_size'], contract_value=row['contract_value']), row['observed_us'], row.get('raw_sha256'))
                    if canonical == row: self.rows[instrument] = canonical
        except (OSError, ValueError, KeyError, TypeError):
            self.rows = {}

    def snapshot(self, instrument, now):
        with self.lock:
            row = copy.deepcopy(self.rows.get(instrument)); error = self.errors.get(instrument)
        fresh = bool(row and 0 <= now - row['observed_us'] < MAX_AGE_US)
        return {'status': 'current' if fresh else 'stale' if row else 'unavailable',
                'product': row, 'error': error, 'valid_until_us': row['observed_us'] + MAX_AGE_US if row else now}

    def refresh(self, fetch=None):
        for instrument, symbol in MARKETS.items():
            try:
                if fetch:
                    body = fetch(BASE + symbol)
                else:
                    req = urllib.request.Request(BASE + symbol, headers={'User-Agent':'CandlexEntryCostReview/1.0', 'Accept':'application/json'})
                    with urllib.request.urlopen(req, timeout=10) as response: body = response.read(262145)
                if len(body) > 262144: raise ValueError('Product response exceeds size budget')
                doc = json.loads(body)
                if not doc.get('success'): raise ValueError('Product lookup failed')
                row = product_record(instrument, doc['result'], now_us(), hashlib.sha256(body).hexdigest())
                with self.lock:
                    self.rows[instrument] = row; self.errors.pop(instrument, None)
            except Exception as error:
                with self.lock: self.errors[instrument] = type(error).__name__
        with self.lock: body = {'version':VERSION, 'products':copy.deepcopy(self.rows)}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=self.path.parent, prefix='fees-', suffix='.tmp')
        try:
            with os.fdopen(handle, 'w', encoding='utf-8') as stream: json.dump(body, stream, allow_nan=False)
            Path(name).replace(self.path)
        finally: Path(name).unlink(missing_ok=True)

    async def maintain(self):
        while True:
            try: await asyncio.to_thread(self.refresh)
            except asyncio.CancelledError: raise
            except Exception: pass  # Expired/absent observations block new entry eligibility.
            await asyncio.sleep(900)


def costs(source, snapshot, product, now):
    market = source.get('instrument'); g = source.get('geometry') or {}; plan = source.get('plan') or {}
    result = {'version':VERSION, 'status':'declared_only', 'reasons':[],
              'valid_until_us':now + 5_000_000,
              'basis':'Fee estimate is not a fill, a funding estimate or a probability of profit.'}
    if market not in MARKETS:
        result['basis'] = 'Broker fees are not observed for this demo source; the declared cost scenario remains explicit.'
        result['id'] = digest({'version':VERSION, 'instrument':market, 'status':'declared_only'})
        return result
    row = snapshot.get('product') or {}; result['status'] = 'blocked'
    result['valid_until_us'] = min(result['valid_until_us'], snapshot.get('valid_until_us', now))
    result['fee_observation_id'] = row.get('id')
    if (snapshot.get('status') != 'current' or row.get('instrument') != market
            or not 0 <= now - row.get('observed_us', 0) < MAX_AGE_US):
        result['reasons'].append('Current exchange fee observation is unavailable or older than one hour; new entry alerts are paused.')
    elif not g:
        # Before a post-confirmation quote, there is no executable entry price
        # to price. Keep eligibility blocked without inventing a contract fault.
        result['status']='pending'
        result['reasons'].append('Trading costs await a confirmed setup and its first assessed post-confirmation entry quote.')
    else:
        try:
            if any(number(product.get(k)) != row[k] for k in ('tick_size', 'contract_value')):
                raise ValueError('Feed product differs')
            entry, stop, target, declared = [number(v) for v in (g.get('entry'), plan.get('stop'), plan.get('target'), g.get('additional_cost'))]
            if min(entry, stop, target) <= 0 or declared < 0: raise ValueError('Invalid geometry')
            risk, reward = abs(entry-stop), abs(target-entry)
            if not (stop < entry < target if source.get('side') == 'long' else target < entry < stop):
                raise ValueError('Invalid trade direction')
            loss_fee = (entry + stop) * row['taker_rate'] * GST_MULTIPLIER
            gain_fee = (entry + target) * row['taker_rate'] * GST_MULTIPLIER
            floor = max(loss_fee, gain_fee)
            net_rr = (reward-max(declared, gain_fee)) / (risk+max(declared, loss_fee))
            result.update(fee_floor=floor, declared_cost=declared, stop_fee=loss_fee, target_fee=gain_fee,
                          remaining_cost_allowance=declared-floor, fee_adjusted_net_rr=net_rr,
                          required_win_rate=1/(1+net_rr) if net_rr > 0 else None,
                          fee_observed_us=row['observed_us'], taker_rate=row['taker_rate'], gst_multiplier=GST_MULTIPLIER)
            if declared + 1e-8 < floor:
                result['reasons'].append('Declared round-trip cost allowance is below the current taker-fee estimate including 18% GST; update the cost scenario before new entry alerts.')
            else: result['status'] = 'covered'
        except (TypeError, ValueError, KeyError):
            result['reasons'].append('Current fee estimate cannot be bound to this exact contract and assessed entry geometry.')
    result['id'] = digest({k:v for k,v in result.items() if k not in ('id','valid_until_us')})
    return result


def opportunity(source,snapshot,product,profile,now):
    """Necessary cost feasibility of a frozen band, never an entry prediction."""
    p=source.get('plan') or {};result={'status':'pending','basis':'A hypothetical best permitted entry, not an executable quote or a profit probability.'}
    if source.get('instrument') not in MARKETS:return result
    try:
        low,high,stop,target,cost,minimum=[number(v) for v in (p.get('entry_low'),p.get('entry_high'),p.get('stop'),p.get('target'),profile.get('allowance'),profile.get('minimum_rr'))]
        if not 0<low<=high or cost<0 or minimum<=0:raise ValueError()
    except (ValueError,TypeError):
        result['reason']='The held retest, permitted entry band or cost profile is not available yet.';return result
    long=source.get('side')=='long';entry=low if long else high
    hypothetical={**source,'geometry':{'entry':entry,'additional_cost':cost}}
    checked=costs(hypothetical,snapshot,product,now)
    if checked['status']!='covered':
        return {**result,'status':'blocked','reason':' '.join(checked['reasons']),'fee_check_id':checked['id']}
    rr=checked['fee_adjusted_net_rr'];tick=number(product.get('tick_size'))
    from .autonomous import grid
    limit=(target+minimum*stop)/(1+minimum)+(-cost if long else cost)
    economic_low=low if long else max(low,grid(limit,tick,True))
    economic_high=min(high,grid(limit,tick,False)) if long else high
    possible=rr>=minimum and economic_low<=economic_high
    return {**result,'status':'possible' if possible else 'infeasible','best_entry':entry,'best_net_rr':rr,'minimum_rr':minimum,
            'entry_low':economic_low if possible else None,'entry_high':economic_high if possible else None,
            'fee_check_id':checked['id'],'declared_cost':cost,
            'reason':f'Best permitted entry {entry:,.2f} yields {rr:.2f}R after the declared cost scenario; minimum {minimum:.2f}R. '+
                     ('Confirmation and all live entry checks are still required.' if possible else 'No price in this frozen entry band can currently qualify. Do not chase or widen the target to force it.')}
