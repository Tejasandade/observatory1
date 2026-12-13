"""Fixed sub-minute spot-trade inputs; no Delta flow or order-book claims."""
import numpy as np

SECOND = 1_000_000
BIN = 10*SECOND
MINUTE = 60*SECOND
PARENT = 5*MINUTE
LOOKBACKS = (30, 60, 180)
ACTIVITY_NAMES = [f'{name}_{s}s' for s in LOOKBACKS for name in
                  ('spot_trade_return_bps', 'spot_log_quantity', 'spot_log_aggregate_count')]
SIDE_NAMES = [f'{name}_{s}s' for s in LOOKBACKS for name in
              ('spot_taker_quantity_imbalance', 'spot_aggregate_size_concentration')]


def feature_month(bins, spot):
    """Checkpoint parent+4m, ten-second event-time embargo (not receipt proof).

    Price/activity and side features use identical source windows. Only the first
    three complete spot minutes may determine volume-reconciliation eligibility.
    """
    if not len(bins) or len(bins) % 30 or not (np.diff(bins['start_us']) == BIN).all():
        raise ValueError('Incomplete ten-second month grid')
    if bins['start_us'][0] % PARENT:
        raise ValueError('Unaligned monthly trade grid')
    n = len(bins)//30
    origin = bins['start_us'][::30]
    groups = bins.reshape(n, 30)
    activities, sides = [], []
    for seconds in LOOKBACKS:
        w = groups[:, 23-seconds//10:23]  # Ends at parent+3m50s, excluding later data.
        quantity = w['quantity'].sum(axis=1)
        count = w['aggregate_count'].sum(axis=1)
        nonempty = w['aggregate_count'] > 0
        have = nonempty.any(axis=1)
        first = w['first_price'][np.arange(n), nonempty.argmax(axis=1)]
        last_index = w.shape[1]-1-nonempty[:, ::-1].argmax(axis=1)
        last = w['last_price'][np.arange(n), last_index]
        change = np.zeros(n)
        change[have] = (last[have]/first[have]-1)*10000
        activities.extend((change, np.log1p(quantity), np.log1p(count)))
        imbalance = np.divide(2*w['buy_quantity'].sum(axis=1), quantity,
                              out=np.ones(n), where=quantity>0)-1
        concentration = np.divide(w['square_quantity'].sum(axis=1), quantity**2,
                                   out=np.zeros(n), where=quantity>0)
        sides.extend((imbalance, concentration))
    if len(spot) < 3:
        raise ValueError('No spot minute context')
    positions = np.searchsorted(spot['start_us'], origin)
    safe = np.minimum(positions, len(spot)-3)
    minutes = spot[safe[:, None]+np.arange(3)]
    aligned = (minutes['start_us'] == origin[:, None]+np.arange(3)*MINUTE).all(axis=1)
    aligned &= positions+3 <= len(spot)
    prefix = groups[:, :18]
    reconciled = aligned.copy()
    mismatches = {}
    for field, other, atol in [('quantity', 'volume', 1e-5),
                               ('buy_quantity', 'taker_buy_base', 1e-5),
                               ('quote_quantity', 'quote_volume', .01)]:
        observed = prefix[field].sum(axis=1)
        venue = minutes[other].sum(axis=1)
        match = np.isfinite(venue) & (venue >= 0) & np.isclose(observed, venue, rtol=1e-5, atol=atol)
        reconciled &= match
        mismatches[field] = int((aligned & ~match).sum())
    gap = groups['sequence_gaps'][:, :23].sum(axis=1) > 0
    activity = np.column_stack(activities)
    side = np.column_stack(sides)
    if not np.isfinite(activity).all() or not np.isfinite(side).all():
        raise ValueError('Nonfinite trade features')
    eligible = reconciled & ~gap
    return dict(origins=origin, activity=activity, side=side, eligible=eligible), dict(
        origins=n, eligible=int(eligible.sum()), missing_spot_minutes=int((~aligned).sum()),
        prefix_volume_mismatches=mismatches, prefix_sequence_gap_origins=int(gap.sum()),
        checkpoint_seconds=240, data_end_seconds=230,
        semantics='Final Binance aggregate executions, microsecond event time; receipt availability unknown. No Delta book or trade reconstruction.')
