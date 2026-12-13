from gold_observatory.central_paper import select


def test_selector_excludes_unresolved_future_evidence_and_abstains_on_conflict():
    market = 'delta:BTCUSD'
    a = {'market':market, 'regime':'range_normal', 'strategy':'breakout', 'side':1}
    b = {**a, 'strategy':'failed_break', 'side':-1}
    def outcomes(candidate, end):
        return [{**candidate,'exit_us':end,'net_r':.4,'conservative_r':.4} for _ in range(12)]
    history = outcomes(a, 100) + outcomes(b, 102)
    winner, reason, checks = select([a,b], history, 101)
    assert winner == a and reason == 'selected_for_paper'
    assert checks[1]['resolved'] == 0
    winner, reason, _ = select([a,b], history, 102)
    assert winner is None and reason == 'opposing_qualified_proposals'
