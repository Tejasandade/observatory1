import copy

from gold_observatory.economic_direction_development import boundaries,datasets,CONFIG,PRICE_NAMES,PERIOD,iso_us


def test_development_boundaries_use_only_input_availability_and_keep_assets_together():
    start=iso_us(CONFIG['start'])
    records=[[dict(parent=start+i*PERIOD,input_eligible=True,label=i%3,path=[0.]*7)
              for i in range(150)],[dict(parent=start+i*PERIOD,input_eligible=True,label=2,path=[99.]*7)
                                       for i in range(0,150,2)]]
    a=boundaries(records)
    changed=copy.deepcopy(records)
    for asset in changed:
        for row in asset:row.update(label=1,path=[-999.]*7)
    assert boundaries(changed)==a
    assert a[:3]==[start+60*PERIOD,start+90*PERIOD,start+120*PERIOD]


def test_development_fit_purges_full_paths_and_never_crosses_chronological_boundaries():
    start=iso_us(CONFIG['start']);cuts=[start+60*PERIOD,start+90*PERIOD,start+120*PERIOD,start+150*PERIOD]
    records=[]
    for asset in range(2):
        records.append([dict(parent=start+i*PERIOD,input_eligible=True,label=1,path=[0.]*7,
                             x=[0.]*len(CONFIG['feature_names'][:-1]),scale=1,previous=0) for i in range(150)])
    data=datasets(records,cuts)
    previous=start
    for name,cut in zip(('fit','probability','band','test'),cuts):
        assert (data[name]['origins']>=previous).all()
        assert (data[name]['origins']+6*PERIOD<cut).all()
        assert set(data[name]['assets'])=={0,1}
        previous=cut
