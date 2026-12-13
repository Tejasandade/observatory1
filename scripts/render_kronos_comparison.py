"""Render the completed fixed external-model screen; never invent missing scores."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def render(directory,output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    from gold_observatory.forecast_study import temperature
    from gold_observatory.historical_direction import iso_us
    directory=Path(directory);report=json.loads((directory/'report.json').read_text())
    plan=json.loads((directory/'plan.json').read_text());config=plan['config']
    raw=(directory/'predictions.jsonl').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=report['predictions_sha256']:
        raise ValueError('Prediction hash mismatch')
    rows=[json.loads(line) for line in raw.decode().splitlines()]
    lo,hi=iso_us(config['test_start']),iso_us(config['test_end'])
    rows=[r for r in rows if lo<=r['origin_us'] and r['target_end_us']<hi]
    actual=np.asarray([r['truth'] for r in rows]);n=len(rows)
    candidate=temperature(np.asarray([r['probabilities'] for r in rows]),report['calibration']['temperature'])
    ensemble=np.asarray([r['ensemble'] for r in rows]);freq=np.asarray([r['frequency'] for r in rows])
    values=[(freq.argmax(axis=1)==actual).mean(),(ensemble.argmax(axis=1)==actual).mean(),
        (candidate.argmax(axis=1)==actual).mean()]
    expected=[report['matched_frequency']['accuracy'],report['matched_global_ensemble']['accuracy'],report['primary']['accuracy']]
    if n!=report['primary']['targets'] or not np.allclose(values,expected):raise ValueError('Metric mismatch')
    bg='#0d181e';panel='#14232b';text='#e2e9eb';grid='#2c414b'
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'text.color':text,
        'axes.labelcolor':text,'xtick.color':text,'ytick.color':text,'axes.edgecolor':grid})
    fig,axes=plt.subplots(1,2,figsize=(13,5.5),facecolor=bg)
    fig.subplots_adjust(left=.07,right=.97,bottom=.23,top=.70,wspace=.3)
    for ax in axes:
        ax.set_facecolor(panel);ax.spines[['top','right']].set_visible(False)
        ax.grid(axis='y',color=grid,alpha=.6);ax.set_axisbelow(True)
    fig.text(.07,.94,'CANDLEX / EXTERNAL MODEL SCREEN',color='#d4b475',fontsize=11,weight='bold')
    fig.text(.07,.865,f'Next unopened 5m candle: {n:,} matching targets',fontsize=19,weight='bold')
    fig.text(.07,.805,config['test_start'][:10]+' to '+config['test_end'][:10]+' | PAXGUSD | historical only',
        fontsize=10,color='#a5b9c3')
    axes[0].bar(range(3),np.asarray(values)*100,color=['#7892a0','#65bda8','#d4b475'],width=.6)
    axes[0].set_xticks(range(3),['Frequency\nbaseline','Earlier research\nensemble','Kronos-mini\ncalibrated'])
    axes[0].set_ylim(0,100);axes[0].set_ylabel('Correct red / flat / green (%)')
    axes[0].set_title('Forced choice on all test targets',loc='left',pad=16)
    for i,v in enumerate(values):axes[0].text(i,v*100+3,f'{v:.1%}',ha='center',weight='bold')
    axes[1].plot([0,1],[0,1],color='#9aaeb7',linestyle='--',linewidth=1,label='Perfect calibration')
    for name,p,color in [('Earlier research ensemble',ensemble,'#65bda8'),('Kronos-mini',candidate,'#d4b475')]:
        confidence=p.max(axis=1);correct=p.argmax(axis=1)==actual
        bins=np.minimum(9,(confidence*10).astype(int));xs=[];ys=[]
        for b in range(10):
            mask=bins==b
            if mask.sum()>=10:xs.append(confidence[mask].mean());ys.append(correct[mask].mean())
        axes[1].plot(xs,ys,'o-',color=color,label=name,linewidth=1.5)
    axes[1].set(xlim=(0,1),ylim=(0,1),xlabel='Mean predicted confidence',ylabel='Observed correct fraction')
    axes[1].set_title('Confidence bins with at least 10 targets',loc='left',pad=16)
    axes[1].legend(facecolor=panel,edgecolor=grid,labelcolor=text,fontsize=9,loc='upper left')
    calls=report['primary']['selected_calls'];hit=report['primary']['selected_accuracy']
    detail=f'At >=60% confidence: {calls} calls'+(f', {hit:.1%} correct.' if calls else '.')
    verdict='Historical criteria passed; live reliability still unproven.' if report['primary']['historical_criteria_passed'] else 'Reliable next-candle direction NOT established.'
    fig.text(.07,.11,verdict+'  '+detail,fontsize=11,weight='bold')
    fig.text(.07,.055,'Hourly sampling | 7 earlier calibration days | 32 paths per origin | final-revision history | no trading/profit claim',
        fontsize=9,color='#a5b9c3')
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(output,dpi=150,facecolor=bg);plt.close(fig)
    return {'image':str(output),'targets':n,'accuracies':dict(zip(('frequency','ensemble','kronos'),values))}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--study',required=True);p.add_argument('--output',required=True)
    args=p.parse_args();print(json.dumps(render(args.study,args.output)))
