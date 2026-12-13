"""A new execution contract, with unchanged slow signals and no financing debt."""
from datetime import datetime,timezone
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from gold_observatory import funded_spot_swing as model
from gold_observatory.defensive_swing import features,score
from scripts.study_defensive_swing import checked,sha,digest,write,read_data,canonical

DEST=ROOT/'artifacts/funded-spot-swing-20261102'
PARENT=ROOT/'artifacts/defensive-swing-20261102'
CODE=['gold_observatory/funded_spot_swing.py','gold_observatory/defensive_swing.py',
      'gold_observatory/persistent_portfolio.py','scripts/study_funded_spot_swing.py']


def main():
    DEST.mkdir(exist_ok=True);parent=checked(PARENT/'protocol.json');report=checked(PARENT/'report.json');inputs=checked(PARENT/'inputs.json')
    metadata=ROOT/'artifacts/watch-audit-20261102/spot-product-metadata.json'
    meta=json.loads(metadata.read_text());symbols={s['symbol']:s for s in meta['response']['symbols']}
    products={}
    for old,new in zip(model.ORIGINAL_MARKETS,model.MARKETS):
        p=dict(parent['products'][old]);s=symbols[new.split(':')[1]];filters={f['filterType']:f for f in s['filters']}
        if s['status']!='TRADING':raise ValueError('Spot market not trading')
        if abs(p['tick']/float(filters['PRICE_FILTER']['tickSize'])-round(p['tick']/float(filters['PRICE_FILTER']['tickSize'])))>1e-6:raise ValueError('Conservative price grid is not compatible')
        if abs(p['contract_value']/float(filters['LOT_SIZE']['stepSize'])-round(p['contract_value']/float(filters['LOT_SIZE']['stepSize'])))>1e-6:raise ValueError('Conservative quantity grid is not compatible')
        p.update(taker_rate=.002,min_notional=max(10.,float(filters['NOTIONAL']['minNotional'])),metadata_scope='Current Binance spot filters, coarser quantity/price grid; historical schedules not verified')
        products[new]=p
    c=report['cohorts']['spot_transfer'];spec={'version':model.VERSION,'registered_utc':datetime.now(timezone.utc).isoformat(),
        'parent_protocol':parent['checksum'],'parent_report':report['checksum'],'input_manifest':inputs['checksum'],
        'spot_product_metadata_sha256':sha(metadata),'code_sha256':{n:sha(ROOT/n) for n in CODE},'products':products,
        'policies':model.POLICIES,'primary':'defensive','scenarios':model.SCENARIOS,
        'start_us':c['evaluation_start_us'],'end_us':c['end_us'],
        'signal_change':'None: same 63/126/252-day votes, 60-day volatility, 0.60 asset cap and weekly 0.05 buffer. No threshold tuning.',
        'economic_change':'Actual fully paid spot cash/inventory ledger, no perpetual contract, shorts, leverage, borrowed cash, funding or assumed cash income. A buy is clipped to available cash including full fill notional and fees; reductions execute first.',
        'costs':'0.20% per leg plus explicit 18% fee buffer, adverse original sampled spread/slippage and coarse tick/quantity rounding. Current regular published fee is 0.10% per leg; no promotion/BNB/VIP discount assumed. Double and quadruple these modeled costs with two/three full-day lags. Min trade notional at least 10 USDT. Historical spreads, schedules and fills remain assumptions.',
        'qualification':'Same absolute-profit checks as the prior economic test: >=36 months, both assets >=730 context-ready days, zero missing held paths, all three net returns positive, base and double-cost-delay 95% lower three-month-block mean positive, stress close DD<25%, base prior-close-peak daily-low DD<30%, >=60% years positive, nonnegative cash and independent lot reconciliation. Excess over matched always-long reported separately; no predictive alpha claim unless paired lower bound positive.',
        'limits':'Previously inspected price history; new economic contract is not certified untouched. Personal income/capital taxes, withholding, deposits/withdrawals, custody failure and USDT/USD conversion are not modeled. Returns are USDT before personal taxes. All spot-derived research stays isolated; no publication into client Delta signals, no auto-promotion, no orders.',
        'official_sources':['https://www.binance.com/en/fee/trading','https://www.binance.com/en/support/faq/detail/360033525031'],
        'promotion_allowed':False,'execution_enabled':False}
    plan_path=DEST/'protocol.json'
    if not plan_path.exists():spec['checksum']=digest(spec);write(plan_path,spec)
    plan=checked(plan_path)
    for f,h in plan['code_sha256'].items():
        if sha(ROOT/f)!=h:raise ValueError('Frozen funded spot producer changed')
    data={new:read_data(PARENT,inputs['cohorts']['spot_transfer'][old]) for old,new in zip(model.ORIGINAL_MARKETS,model.MARKETS)}
    coverage={m:sum(plan['start_us']<t<=plan['end_us'] for t in features(b)) for m,b in data.items()}
    result={'protocol_checksum':plan['checksum'],'coverage':coverage,'results':{},'promotion_allowed':False,'execution_enabled':False}
    for name,settings in plan['scenarios'].items():
        control=model.simulate(data,products,'vol_long_control',settings,plan['start_us'],plan['end_us'])
        for policy in plan['policies']:
            path=control if policy=='vol_long_control' else model.simulate(data,products,policy,settings,plan['start_us'],plan['end_us'])
            metrics=score(path,control if policy=='defensive' else None);file=policy+'-'+name+'.json.gz'
            with gzip.open(DEST/file,'xt') as f:f.write(canonical(path))
            result['results'].setdefault(policy,{})[name]={'score':metrics,'file':file,'path_checksum':digest(path),'minimum_cash':path['minimum_cash']}
            print(canonical({'policy':policy,'scenario':name,'net':metrics['net_return'],'lower':metrics['monthly_log_mean_lower_95']}),flush=True)
    base=result['results']['defensive']['base']['score'];stress=result['results']['defensive']['double_cost_delay']['score'];extreme=result['results']['defensive']['quadruple_cost_delay']['score']
    cases=[base,stress,extreme];checks={'36_months':base['months']>=36,'730_ready_days_both':all(v>=730 for v in coverage.values()),
        'no_unknown':all(v['unknown_intervals']==0 for v in cases),'all_net_positive':all(v['net_return']>0 for v in cases),
        'base_month_block_lower_positive':(base['monthly_log_mean_lower_95'] or -1)>0,
        'double_cost_month_block_lower_positive':(stress['monthly_log_mean_lower_95'] or -1)>0,
        'stress_drawdown_under_25pct':stress['max_close_drawdown']<.25,'base_daily_low_bound_under_30pct':base['max_daily_low_drawdown_bound']<.30,
        '60pct_years_positive':sum(v>0 for v in base['year_returns'].values())>=.6*len(base['year_returns']),
        'lot_reconciliation':all(abs(v['reconciliation_error'])<1e-6 for v in cases),
        'cash_never_borrowed':all(v['minimum_cash']>=0 for v in result['results']['defensive'].values())}
    result['checks']=checks;result['historical_absolute_profit_gate_passed']=all(checks.values())
    result['benchmark_relative_evidence']=(base['paired_excess_monthly_log_lower_95'] or -1)>0
    result['forward_execution_validated']=False;result['checksum']=digest(result);write(DEST/'report.json',result)
    print(canonical({'complete':True,'checks':checks,'historical_gate_passed':result['historical_absolute_profit_gate_passed'],'checksum':result['checksum']}),flush=True)


if __name__=='__main__':main()
