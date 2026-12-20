"""Deterministic, dependency-free SVG figures for Experiment 008 live results."""
import csv
import math
from statistics import median

depths = (1, 2, 4, 8)
tasks = ('repeat', 'invalidate')
arms = ('c', 'guarded')
metrics = {
    'prompt_tokens': 'Input tokens',
    'completion_tokens': 'Completion tokens',
    'total_tokens': 'Total tokens',
    'latency_seconds': 'API latency (s)',
    'cost_usd': 'Reported cost (USD)',
}
ARM_LABEL = {'c': 'C', 'guarded': 'ArcLoom guarded'}
ARM_COLOR = {'c': '#195ca9', 'guarded': '#b84913'}
INK = '#172b46'
MUTED = '#45566a'
GRID = '#dbe3eb'


def esc(text):
    return (str(text).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            .replace('"', '&quot;'))


def svg_document(width, height, title):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">',
            f'<rect width="100%" height="100%" fill="#ffffff"/>']


def xlog(value):
    return math.log2(value)


def panel(ax_x, ax_y, ax_w, ax_h, task, heading):
    lines = [
        f'<text x="{ax_x}" y="{ax_y - 16}" font-family="DejaVu Sans, sans-serif" font-size="12" '
        f'font-weight="bold" fill="{INK}">{esc(heading)}</text>',
    ]
    for d in depths:
        px = ax_x + (xlog(d) - xlog(0.78)) / (xlog(10.2) - xlog(0.78)) * ax_w
        lines.append(f'<line x1="{px:.2f}" y1="{ax_y}" x2="{px:.2f}" y2="{ax_y + ax_h}" '
                     f'stroke="{GRID}" stroke-width="1"/>')
        lines.append(f'<text x="{px:.2f}" y="{ax_y + ax_h + 20}" text-anchor="middle" '
                     f'font-family="DejaVu Sans, sans-serif" font-size="11" fill="{MUTED}">{d}</text>')
    return lines


def y_grid(ax_x, ax_y, ax_w, ax_h, ymax, ticks=5, fmt='{:.0f}'):
    lines = []
    for i in range(ticks + 1):
        value = ymax * i / ticks
        py = ax_y + ax_h - (value / ymax) * ax_h
        lines.append(f'<line x1="{ax_x}" y1="{py:.2f}" x2="{ax_x + ax_w}" y2="{py:.2f}" '
                     f'stroke="{GRID}" stroke-width="1"/>')
        lines.append(f'<text x="{ax_x - 8}" y="{py + 4:.2f}" text-anchor="end" '
                     f'font-family="DejaVu Sans, sans-serif" font-size="10" fill="{MUTED}">'
                     f'{esc(fmt.format(value))}</text>')
    return lines


def legend_items(items, x, y):
    lines = []
    for i, (label, color, dashed) in enumerate(items):
        offset = i * 150
        dash = ' stroke-dasharray="6 4"' if dashed else ''
        lines.append(f'<line x1="{x + offset}" y1="{y}" x2="{x + offset + 24}" y2="{y}" '
                     f'stroke="{color}" stroke-width="2.5"{dash}/>')
        lines.append(f'<text x="{x + offset + 30}" y="{y + 4}" font-family="DejaVu Sans, sans-serif" '
                     f'font-size="11" fill="{INK}">{esc(label)}</text>')
    return lines


def figure(out, name, title, data, subtitle, ratio=False):
    width, height = 1120, 500
    lines = svg_document(width, height, title)
    lines.append(f'<text x="55" y="34" font-family="DejaVu Sans, sans-serif" font-size="20" '
                 f'font-weight="bold" fill="{INK}">{esc(title)}</text>')
    lines.append(f'<text x="55" y="58" font-family="DejaVu Sans, sans-serif" font-size="11" '
                 f'fill="{MUTED}">{esc(subtitle)}</text>')
    panels = [('repeat', 'Repeat release · one handler'), ('invalidate', 'Invalidation · two handlers')]
    ax_y, ax_h, ax_w = 108, 285, 430
    for idx, (task, heading) in enumerate(panels):
        ax_x = 95 + idx * 525
        lines += panel(ax_x, ax_y, ax_w, ax_h, task, heading)
        if ratio:
            vals = list(data[task])
            ymin = min(0.5, min(vals) * 0.9)
            ymax = max(1.6, max(vals) * 1.1)
        else:
            vals = [v for arm in arms for v in data[task, arm]]
            ymin, ymax = 0, max(vals) * 1.12 if max(vals) > 0 else 1
        lines += y_grid(ax_x, ax_y, ax_w, ax_h, ymax - ymin, fmt='{:.3g}')
        # y_grid labels start at ymin; draw values shifted via custom y mapping below.
        lines = lines[:-2 * 6]
        ticks = 5
        for i in range(ticks + 1):
            value = ymin + (ymax - ymin) * i / ticks
            py = ax_y + ax_h - ((value - ymin) / (ymax - ymin)) * ax_h
            lines.append(f'<line x1="{ax_x}" y1="{py:.2f}" x2="{ax_x + ax_w}" y2="{py:.2f}" '
                         f'stroke="{GRID}" stroke-width="1"/>')
            lines.append(f'<text x="{ax_x - 8}" y="{py + 4:.2f}" text-anchor="end" '
                         f'font-family="DejaVu Sans, sans-serif" font-size="10" fill="{MUTED}">'
                         f'{esc("{:.3g}".format(value))}</text>')

        def ypos(value):
            return ax_y + ax_h - ((value - ymin) / (ymax - ymin)) * ax_h

        def xpos(d):
            return ax_x + (xlog(d) - xlog(0.78)) / (xlog(10.2) - xlog(0.78)) * ax_w

        if ratio:
            lines.append(f'<line x1="{ax_x}" y1="{ypos(1):.2f}" x2="{ax_x + ax_w}" y2="{ypos(1):.2f}" '
                         f'stroke="#596579" stroke-width="1.8" stroke-dasharray="7 5"/>')
            pts = ' '.join(f'{xpos(d):.2f},{ypos(v):.2f}' for d, v in zip(depths, data[task]))
            lines.append(f'<polyline points="{pts}" fill="none" stroke="#007b70" stroke-width="3"/>')
            for d, v in zip(depths, data[task]):
                lines.append(f'<circle cx="{xpos(d):.2f}" cy="{ypos(v):.2f}" r="5" fill="#007b70"/>')
        else:
            for arm in arms:
                pts = ' '.join(f'{xpos(d):.2f},{ypos(v):.2f}' for d, v in zip(depths, data[task, arm]))
                dash = ' stroke-dasharray="7 5"' if arm == 'guarded' else ''
                lines.append(f'<polyline points="{pts}" fill="none" stroke="{ARM_COLOR[arm]}" '
                             f'stroke-width="2.5"{dash}/>')
                for d, v in zip(depths, data[task, arm]):
                    lines.append(f'<circle cx="{xpos(d):.2f}" cy="{ypos(v):.2f}" r="4.5" '
                                 f'fill="{ARM_COLOR[arm]}"/>')
    lines.append(f'<text x="55" y="460" font-family="DejaVu Sans, sans-serif" font-size="11" '
                 f'fill="{MUTED}">Routing path depth in hops · log scale</text>')
    if ratio:
        items = [('Equal cost', '#596579', True), ('Guarded / C', '#007b70', False)]
    else:
        items = [('C', ARM_COLOR['c'], False), ('ArcLoom guarded', ARM_COLOR['guarded'], True)]
    lines += legend_items(items, 780, 455)
    lines.append('</svg>')
    (out / (name + '.svg')).write_text('\n'.join(lines) + '\n', encoding='utf-8')


def correctness(out, rows):
    width, height = 1120, 500
    title = 'First-edit correctness by depth and task'
    lines = svg_document(width, height, title)
    lines.append(f'<text x="55" y="34" font-family="DejaVu Sans, sans-serif" font-size="20" '
                 f'font-weight="bold" fill="{INK}">{esc(title)}</text>')
    lines.append(f'<text x="55" y="58" font-family="DejaVu Sans, sans-serif" font-size="11" '
                 f'fill="{MUTED}">{esc("Count of first-edit-correct trials out of five attempted per arm and depth (all-attempt denominator).")}</text>')
    panels = [('repeat', 'Repeat release · one handler'), ('invalidate', 'Invalidation · two handlers')]
    ax_y, ax_h, ax_w = 108, 285, 430
    for idx, (task, heading) in enumerate(panels):
        ax_x = 95 + idx * 525
        lines += panel(ax_x, ax_y, ax_w, ax_h, task, heading)
        for i in range(6):
            value = i
            py = ax_y + ax_h - (value / 5) * ax_h
            lines.append(f'<line x1="{ax_x}" y1="{py:.2f}" x2="{ax_x + ax_w}" y2="{py:.2f}" '
                         f'stroke="{GRID}" stroke-width="1"/>')
            lines.append(f'<text x="{ax_x - 8}" y="{py + 4:.2f}" text-anchor="end" '
                         f'font-family="DejaVu Sans, sans-serif" font-size="10" fill="{MUTED}">{i}</text>')
        for d_index, d in enumerate(depths):
            for arm_index, arm in enumerate(arms):
                subset = [r for r in rows if int(r['depth']) == d and r['task'] == task and r['arm'] == arm]
                if len(subset) != 5:
                    raise ValueError('incomplete correctness cell')
                correct = sum(int(r['first_edit_correct']) for r in subset)
                center = ax_x + (d_index + 0.5) / len(depths) * ax_w
                bw = ax_w / len(depths) * 0.30
                bx = center + (-bw / 2 if arm_index == 0 else bw / 2)
                bh = (correct / 5) * ax_h
                by = ax_y + ax_h - bh
                lines.append(f'<rect x="{bx - bw / 2:.2f}" y="{by:.2f}" width="{bw:.2f}" '
                             f'height="{bh:.2f}" fill="{ARM_COLOR[arm]}"/>')
                lines.append(f'<text x="{bx:.2f}" y="{by - 5:.2f}" text-anchor="middle" '
                             f'font-family="DejaVu Sans, sans-serif" font-size="11" fill="{INK}">{correct}</text>')
    lines.append(f'<text x="55" y="460" font-family="DejaVu Sans, sans-serif" font-size="11" '
                 f'fill="{MUTED}">Routing path depth in hops</text>')
    lines += legend_items([('C', ARM_COLOR['c'], False), ('ArcLoom guarded', ARM_COLOR['guarded'], False)], 780, 455)
    lines.append('</svg>')
    (out / 'correctness.svg').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def live(out, table):
    with table.open() as stream:
        rows = list(csv.DictReader(stream))
    expected = {(str(b), str(d), t, a) for b in range(5) for d in depths for t in tasks for a in arms}
    for r in rows:
        key = (r['block'], r['depth'], r['task'], r['arm'])
        if key not in expected:
            raise ValueError('Unexpected or duplicate cell: ' + str(key))
        expected.remove(key)
        for k in (*metrics, 'first_edit_correct'):
            x = float(r[k])
            if not math.isfinite(x) or x < 0:
                raise ValueError(k)
    if expected:
        raise ValueError('Incomplete cohort')
    data = {}
    for k in metrics:
        data = {(t, a): [median(float(r[k]) for r in rows if r['task'] == t and r['arm'] == a
                                and int(r['depth']) == d) for d in depths]
                for t in tasks for a in arms}
        figure(out, k, metrics[k] + ' per trial', data,
               'Median of five trials per point, including failed edits. All calls combined within each trial.')
    ratio = {t: [g / c for g, c in zip(data[t, 'guarded'], data[t, 'c'])] for t in tasks}
    figure(out, 'cost_ratio', 'Relative API cost: guarded / C', ratio,
           'Ratio of median trial costs. Below 1 favors guarded; above 1 favors C.', True)
    correctness(out, rows)
