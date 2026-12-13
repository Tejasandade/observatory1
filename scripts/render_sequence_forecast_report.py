"""Render aggregate results; no selected winning chart examples."""
import os
os.environ['MPLCONFIGDIR'] = str(__import__('pathlib').Path('tmp/matplotlib-sequence').resolve())
import json
from pathlib import Path


def main():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    root = Path('data/forecast-research/sequence-7df55a3c7123506b1342')
    report = json.loads((root/'report.json').read_text())
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10,
        'text.color': '#d6e1e8', 'axes.labelcolor': '#d6e1e8', 'xtick.color': '#b7c6cf',
        'ytick.color': '#b7c6cf', 'axes.edgecolor': '#384955', 'axes.facecolor': '#101b22',
        'figure.facecolor': '#101b22', 'savefig.facecolor': '#101b22'})
    fig, axes = plt.subplots(1, 3, figsize=(14, 5), gridspec_kw={'width_ratios': [1.45, 1, 1]})
    fig.subplots_adjust(top=.70, bottom=.26, left=.15, right=.98, wspace=.63)
    fig.text(.04, .94, 'CANDLEX  /  FORECAST RESEARCH', color='#d6b576', fontsize=10, weight='bold')
    fig.text(.04, .86, 'Better uncertainty bands. No established directional improvement.', fontsize=16, weight='bold')
    fig.text(.04, .79, '1,886 identical next-candle targets · 21 UTC dates · previously inspected history, not independent confirmation', fontsize=10, color='#a5b6c0')
    names = ['Existing live model', 'Aggregate-only control', 'New sequence model', 'Class-frequency baseline']
    keys = ['frozen_live', 'aggregate_control', 'sequence', 'training_frequency']
    values = [report['direction_metrics'][k]['accuracy']*100 for k in keys]
    axes[0].barh(names[::-1], values[::-1], color=['#6a7e8a', '#6fc7ad', '#7694a8', '#d6b576'], height=.55)
    for i, value in enumerate(values[::-1]): axes[0].text(value+.4, i, f'{value:.1f}%', va='center')
    axes[0].set_xlim(0, 57); axes[0].set_title('Next-candle colour accuracy', loc='left', pad=13)
    axes[0].set_xlabel('Percent correct; red / flat / green')
    p = report['path']
    for axis, key, title, unit in [(axes[1], 'mean_width', 'Average whole-grid band width', 'Price units'),
                                    (axes[2], 'joint_coverage', 'All six closes inside the band', 'Percent of forecasts')]:
        factor = 100 if key == 'joint_coverage' else 1
        vals = [p['mark_baseline'][key]*factor, p['sequence'][key]*factor]
        axis.bar(['Baseline', 'Sequence'], vals, color=['#6a7e8a', '#6fc7ad'], width=.55)
        axis.set_title(title, fontsize=10, pad=13); axis.set_ylabel(unit)
        axis.set_ylim(0, 100 if factor == 100 else 8)
        for i, value in enumerate(vals): axis.text(i, value+(.15 if factor == 1 else 2), f'{value:.2f}' if factor == 1 else f'{value:.1f}%', ha='center')
        if factor == 100: axis.axhline(80, color='#d6b576', linewidth=1, linestyle='--'); axis.text(-.4, 95, 'Nominal target: 80%', color='#d6b576', fontsize=9)
    for axis in axes:
        axis.spines[['top', 'right']].set_visible(False)
        axis.tick_params(axis='y', labelsize=9)
    fig.text(.04, .13, 'Sequence input: 24 completed minutes of price/volume detail + existing context. Fixed model; no test-period tuning.', fontsize=10)
    fig.text(.04, .075, 'The median line did not improve. Range coverage is not red/green accuracy or proof that price follows a projected path.', fontsize=10, color='#f4b4ac')
    fig.savefig('artifacts/sequence-forecast-corrected-20261023.png', dpi=160)


if __name__ == '__main__': main()
