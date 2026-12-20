"""Recompute all-trial figures from the published per-call records."""
import csv
import json
from pathlib import Path
from decimal import Decimal
from statistics import median
import charts


def render(source, dest):
    trials = json.loads(source.read_text(), parse_float=Decimal)['trials']
    rows = []
    calls = 0
    for t in trials:
        records = t['calls']
        calls += len(records)
        usage = [c['response']['usage'] for c in records]
        values = [sum(u[k] for u in usage) for k in ('prompt_tokens', 'completion_tokens', 'total_tokens', 'cost')]
        totals = t['totals']['all_turns']
        if values != [totals[k] for k in ('prompt_tokens', 'completion_tokens', 'total_tokens', 'reported_cost_usd')]:
            raise ValueError(t['trial_id'])
        rows.append([t['block'], 152*t['size'], t['task'], t['arm'], *values[:3],
                     sum(c['latency_seconds'] for c in records), values[3]])
    if calls != 285 or sum(r[-1] for r in rows) != Decimal('0.016457064'):
        raise ValueError('Unexpected cohort')
    dest.mkdir(exist_ok=True)
    table = dest / 'trials.csv'
    with table.open('w', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['block','nodes','task','arm',*charts.metrics])
        writer.writerows(rows)
    charts.live(dest, table)
    for task in charts.tasks:
        for n in charts.sizes:
            c, g = [[median(r[i] for r in rows if r[1:4] == [n, task, arm])
                     for i in (6, 8)] for arm in charts.arms]
            print(task, n, c[0], g[0], round(g[1]/c[1], 3))


if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    render(root / '2026-12-20-live-results.json', root / 'charts')
