"""Recompute Experiment 008 trial totals from published per-call records and render SVGs."""
import csv
import json
from pathlib import Path
from decimal import Decimal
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
        correct = int(bool(t.get('grader', {}).get('first_edit_correct')))
        rows.append([t['block'], t['depth'], t['task'], t['arm'], *values[:3],
                     sum(c['latency_seconds'] for c in records), values[3], correct])
    if len(rows) != 80:
        raise ValueError('Unexpected cohort')
    dest.mkdir(exist_ok=True)
    table = dest / 'trials.csv'
    with table.open('w', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['block', 'depth', 'task', 'arm', *charts.metrics, 'first_edit_correct'])
        writer.writerows(rows)
    charts.live(dest, table)
    print(f'{len(rows)} trials, {calls} calls, {len(charts.metrics) + 2} SVG figures in {dest}')


if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    render(root / '2026-12-20-live-results.json', root / 'charts')
