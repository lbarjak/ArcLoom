"""Generate the offline figure or the six live figures from verified trial totals."""
import argparse
import csv
import math
from pathlib import Path
from statistics import median
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator

plt.rcParams.update({'svg.fonttype': 'none', 'svg.hashsalt': '007', 'font.family': 'DejaVu Sans'})
sizes = (152, 456, 1520, 5016)
tasks = ('repeat', 'invalidate')
arms = ('c', 'guarded')
metrics = dict(prompt_tokens='Input tokens', completion_tokens='Completion tokens',
               total_tokens='Total tokens', latency_seconds='API latency (s)',
               cost_usd='Reported cost (USD)')


def figure(out, name, title, data, subtitle, ratio=False):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)
    fig.subplots_adjust(left=.105, right=.97, top=.73, bottom=.22, wspace=.12)
    fig.text(.055, .90, title, fontsize=17, weight='bold', color='#172b46')
    fig.text(.055, .83, subtitle, fontsize=10, color='#45566a')
    for ax, task, heading in zip(axes, tasks, ('Repeat release · one handler', 'Invalidation · two handlers')):
        ax.set_title(heading, fontsize=11, loc='left', pad=10)
        ax.set_xscale('log')
        ax.xaxis.set_major_locator(FixedLocator(sizes))
        ax.set_xticks(sizes, [str(s) for s in sizes])
        ax.minorticks_off()
        ax.set_xlim(115, 6600)
        ax.grid(axis='y', color='#dbe3eb')
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6, labelsize=9)
        if ratio:
            ax.axhline(1, color='#596579', ls='--', label='Equal cost')
            ax.plot(sizes, data[task], 'o-', color='#007b70', lw=2.5, label='ArcLoom / C')
        else:
            for arm, label, style, color in zip(arms, ('C', 'ArcLoom guarded'), ('o-', 's--'), ('#195ca9', '#b84913')):
                ax.plot(sizes, data[task, arm], style, color=color, label=label, lw=2, ms=6)
    if not ratio:
        axes[0].set_ylim(bottom=0)
    fig.text(.055, .055, 'Program size in graph nodes · log scale', fontsize=10)
    fig.legend(*axes[0].get_legend_handles_labels(), loc='lower right', bbox_to_anchor=(.97,.018), ncol=2, frameon=False)
    fig.savefig(out / (name + '.svg'), metadata={'Date': None})
    plt.close(fig)


def offline(out, reference):
    import scaling as s
    src = s.old.blob(reference / 'hmi_model.c')
    data = {}
    for task in tasks:
        for arm in arms:
            values = data[task, arm] = []
            for n in s.SIZES:
                w = s.Workspace(src, n, 0, arm)
                handlers = ['up'] if task == 'repeat' else ['down', 'move']
                payloads = [w.catalog] + [w.query(dict(w.catalog)['panel00'], h) for h in handlers]
                values.append(sum(len(s.compact(x).encode()) for x in payloads))
    figure(out, 'offline', 'Offline · catalog and query response bytes', data,
           'Fixed query paths. Excludes requests, edits, tool definitions and transport framing.')


def live(out, table):
    with table.open() as stream:
        rows = list(csv.DictReader(stream))
    expected = {(str(b), str(n), t, a) for b in range(5) for n in sizes for t in tasks for a in arms}
    for r in rows:
        key = tuple(r[k] for k in ('block','nodes','task','arm'))
        if key not in expected:
            raise ValueError('Unexpected or duplicate cell: ' + str(key))
        expected.remove(key)
        for k in metrics:
            x = float(r[k])
            if not math.isfinite(x) or x < 0:
                raise ValueError(k)
    if expected:
        raise ValueError('Incomplete cohort')
    for k, title in metrics.items():
        data = {(t,a): [median(float(r[k]) for r in rows if r['task']==t and r['arm']==a
                                and int(r['nodes'])==n) for n in sizes] for t in tasks for a in arms}
        figure(out, k, title + ' per trial', data, 'Median of five trials per point, including failed edits. All calls combined within each trial.')
    ratio = {t: [g/c for g,c in zip(data[t,'guarded'],data[t,'c'])] for t in tasks}
    figure(out, 'cost_ratio', 'Relative API cost', ratio,
           'Ratio of median trial costs. Below 1 favors ArcLoom. Above 1 favors C.', True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--reference-dir', type=Path)
    mode.add_argument('--trials', type=Path)
    parser.add_argument('--out', type=Path, default=Path(__file__).parent / 'charts')
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    if args.trials:
        live(args.out, args.trials)
    else:
        offline(args.out, args.reference_dir)
