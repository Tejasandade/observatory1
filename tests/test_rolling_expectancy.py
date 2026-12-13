from gold_observatory.rolling_expectancy import admission_gate,optimism_upper,DAY


def test_no_trades_or_negative_calibration_never_passes():
    m={'admissions':0,'entry_days':0,'unknown_paths':0,'daily_sum_net_r_lower_97_5':0}
    assert not admission_gate(m,None)['allowed']
    m.update(admissions=30,entry_days=20,daily_sum_net_r_lower_97_5=-.01)
    assert not admission_gate(m,.5)['allowed']
    m['daily_sum_net_r_lower_97_5']=.01
    assert admission_gate(m,.5)['allowed']
    m['unknown_paths']=1
    assert not admission_gate(m,.5)['allowed']


def test_bias_correction_never_boosts_predictions_and_unknowns_block():
    rows=[{'entry_us':i*DAY,'predicted_net_r':.4,'net_r':-.1} for i in range(20)]
    assert abs(optimism_upper(rows)-.5)<1e-12
    for row in rows:row['net_r']=1.
    assert optimism_upper(rows)==0
    rows[-1]['net_r']=None
    assert optimism_upper(rows) is None
