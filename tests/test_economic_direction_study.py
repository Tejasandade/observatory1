from gold_observatory.economic_direction_study import arrays,subset,CONFIG,PRICE_NAMES,FLOW_NAMES,PERIOD,iso_us


def test_asset_identity_does_not_leak_flow_into_price_ablation_and_paths_are_purged():
    cut=iso_us(CONFIG['fit_end'])
    def row(parent):
        return dict(parent=parent,x=[1.]*len(PRICE_NAMES)+[9.]*len(FLOW_NAMES),path=[0.]*7,
                    label=1,scale=1,previous=0)
    records=[[row(cut-7*PERIOD),row(cut-6*PERIOD),row(cut)],
             [row(cut-7*PERIOD),row(cut)]]
    result=arrays(records)
    assert result['fit']['origins'].tolist()==[cut-7*PERIOD,cut-7*PERIOD]
    assert result['fit']['assets'].tolist()==[0,1]
    assert result['probability']['origins'].tolist()==[cut,cut]
    a=subset(result['fit'],1,len(PRICE_NAMES)+1)
    assert a['x'].shape==(1,len(PRICE_NAMES)+1)
    assert a['x'][0,-1]==1 and 9 not in a['x']
    b=subset(result['fit'],0,len(CONFIG['feature_names']))
    assert b['x'][0,len(PRICE_NAMES)]==0 and b['x'][0,-1]==9
