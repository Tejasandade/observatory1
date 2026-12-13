"""Selected-interval coverage; absence of receipts is never labelled zero flow."""


def interval_coverage(store,instrument,start,end,total):
    db=store.db
    result={'start_us':start,'end_us':end,'total_volume':total,'total_status':'available' if total is not None else 'unavailable',
        'split_status':'unavailable','trade_count':0,'buy':None,'sell':None,'unknown':None,'depth_samples':0,'reasons':[]}
    if not instrument.startswith('delta:'):
        result['reasons'].append('This feed does not supply exchange aggressor-side trades or resting order-book depth.');return result
    row=db.execute('''SELECT COUNT(*),SUM(CASE WHEN side='buy' THEN size ELSE 0 END),
        SUM(CASE WHEN side='sell' THEN size ELSE 0 END),SUM(CASE WHEN side NOT IN ('buy','sell') THEN size ELSE 0 END)
        FROM chart_time_receipts WHERE instrument=? AND event_us>=? AND event_us<?''',(instrument,start,end)).fetchone()
    first=db.execute('SELECT MIN(event_us) FROM chart_time_receipts WHERE instrument=?',(instrument,)).fetchone()[0]
    result.update(trade_count=row[0],capture_start_us=first)
    if row[0]:
        result.update(buy=row[1],sell=row[2],unknown=row[3],split_status='captured_unverified')
        result['reasons'].append('Received trade-side quantities exist. Unsequenced receipts do not prove a complete or duplicate-free exchange tape.')
    elif first is None or end<=first:result['reasons'].append('This candle is before our available trade recording. Downloaded OHLC contains total volume only.')
    else:result['reasons'].append('No trade receipts are stored in this interval. This does not establish zero trading.')
    gaps=db.execute('SELECT received_us,reason FROM chart_flow_gaps WHERE instrument=? AND received_us>=? AND received_us<? ORDER BY received_us LIMIT 20',(instrument,start,end)).fetchall()
    result['gaps']=[{'time_us':g[0],'reason':g[1]} for g in gaps]
    if gaps:result['reasons'].append('The collector recorded an interruption in this interval.')
    for table in ('compressed_depth','events'):
        if table=='events':
            count=db.execute("SELECT COUNT(*) FROM events WHERE instrument=? AND kind='book' AND event_us>=? AND event_us<?",(instrument,start,end)).fetchone()[0]
        elif db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
            count=db.execute('SELECT COUNT(*) FROM compressed_depth WHERE instrument=? AND event_us>=? AND event_us<?',(instrument,start,end)).fetchone()[0]
        else:count=0
        result['depth_samples']+=count
    result['depth_status']='recorded_samples' if result['depth_samples'] else 'unavailable'
    if not result['depth_samples']:result['reasons'].append('No recorded depth snapshots for this interval. Old limit orders and hidden stops cannot be inferred from candles.')
    return result
