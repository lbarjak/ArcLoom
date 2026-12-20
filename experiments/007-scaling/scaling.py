"""Offline scale controls and common module discovery for Experiment 007."""
import copy
import itertools
from pathlib import Path
import random
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '006-compact'))
from guarded import Guarded, Program, compact, grader, old

SIZES = (1, 3, 10, 33)
TASKS = ('repeat', 'invalidate')
ARMS = ('c', 'guarded')
SEED = 70731


def schedule():
    rng = random.Random(SEED)
    for block in range(5):
        cells = list(itertools.product(SIZES, TASKS, ARMS))
        rng.shuffle(cells)
        for size, task, arm in cells:
            yield block, size, task, arm


def catalog(size, block):
    """Both arms receive the same shuffled routing table and handler vocabulary."""
    if size not in SIZES or block not in range(5):
        raise ValueError('bad cell')
    rng = random.Random(SEED + 100 * block + size)
    keys = rng.sample(range(1000, 10000), size)
    entries = [(f'panel{i:02}', str(key)) for i, key in enumerate(keys)]
    rng.shuffle(entries)
    return entries


def view(graph):
    names, defs, predicates = {}, {}, {}
    for i, node in graph.nodes.items():
        op, args = node['op'], node['args']
        if op in ('param', 'const'):
            names[i] = args[0]
        else:
            name = 'v' + str(len(defs))
            names[i] = name
            defs[name] = [op, *(names[j] for j in args)]
            if node['type'] == 'b':
                predicates[name] = i
    outputs = {r: names[i] for r, i in graph.roots.items()}
    return dict(revision=graph.revision(), definitions=defs, outputs=outputs), predicates


class Workspace:
    """One independent instance per panel. Only latest queried targets may be edited."""
    def __init__(self, source, size, block, arm):
        if arm not in ARMS:
            raise ValueError('invalid arm')
        self.arm = arm
        self.catalog = catalog(size, block)
        self.modules = {k: Program() if arm == 'guarded' else old.CSession(source)
                        for _, k in self.catalog}
        self.queries = {}

    def query(self, key, handler):
        module = self.modules[key]
        if handler not in ('down', 'move', 'up'):
            raise ValueError('unknown handler')
        if self.arm == 'c':
            out = module.dispatch(dict(method='query', function='hmi_model_touch_' + handler))
        else:
            out, _ = view(module.handlers[handler])
        self.queries[key, handler] = out['revision']
        return out

    def edit(self, key, edits):
        if not edits or type(edits) is not dict or len(edits) > 3:
            raise ValueError('bad edit set')
        trial = copy.deepcopy(self.modules[key])
        for h, e in edits.items():
            rev = self.queries.get((key, h))
            if not rev or type(e) is not dict or e.get('revision') != rev:
                raise ValueError('missing or stale query')
            if self.arm == 'c':
                if set(e) != {'revision', 'old', 'new'}:
                    raise ValueError('unexpected C fields')
                trial.dispatch(dict(method='edit', function='hmi_model_touch_' + h, **e))
            else:
                if set(e) != {'revision', 'when', 'assign'}:
                    raise ValueError('unexpected graph fields')
                api = Guarded(trial)
                api.graph = trial.handlers[h]
                _, predicates = view(api.graph)
                api.view = rev, ('selected', 'event'), predicates
                api.edit(**e)
        self.modules[key] = trial
        self.queries.clear()


def cases(oracle, task):
    if task == 'repeat':
        yield from oracle.pilot_cases
        yield from oracle.held_out
        return
    if task != 'invalidate':
        raise ValueError(task)

    def expected(state, action):
        h, ptr, x, y = action
        out, event = oracle.base(h, state, ptr, x, y)
        if state['touch_active'] and (h == 'down' or (h == 'move' and ptr != state['pointer_id'])):
            out['selected'], event = -1, -2
        return out, event

    for state, action, _ in oracle.pilot_cases + oracle.held_out:
        yield state, action, expected(state, action)
    for s, d, active, ptr, h, y in itertools.product(
            range(-1, 3), range(-1, 3), (0, 1), (0, 1), ('down', 'move'), (0, 8, 40, 80)):
        state = dict(width=100, height=100, selected=s, active_control=d,
                     touch_active=active, pointer_id=0 if active else -1)
        action = h, ptr, 10, y
        yield state, action, expected(state, action)
    for y, h in itertools.product((8, 40, 80), ('down', 'move')):
        state = dict.fromkeys(grader.FIELDS, 0)
        for action in [('init', 0, 100, 100), ('down', 0, 10, y), ('up', 0, 10, y),
                       ('down', 0, 10, y), (h, 1, 10, y), ('up', 0, 10, y)]:
            want = expected(state, action)
            yield state, action, want
            state = want[0]


def fixture(ws, task):
    # Trusted examples only. Never include these in agent contexts.
    key = dict(ws.catalog)['panel00']
    edits = {}
    for h in (['up'] if task == 'repeat' else ['down', 'move']):
        q = ws.query(key, h)
        e = {'revision': q['revision']}
        if ws.arm == 'c':
            if h == 'up':
                e.update(old='\n    return -1;\n}', new='\n    m->selected = -1;\n    return -2;\n}')
            else:
                e.update(old='hmi_model_cancel_touch(m);\n        return -1;',
                         new='hmi_model_cancel_touch(m);\n        m->selected = -1;\n        return -2;')
        else:
            defs = q['definitions']
            if h == 'up':
                cond = defs[q['outputs']['event']][1]
                _, valid, different = defs[cond]
                when = ['and', valid, ['not', different]]
            else:
                when = defs[q['outputs']['pointer_id']][1]
            e.update(when=when, assign={'selected': -1, 'event': -2})
        edits[h] = e
    before = ws.modules.copy()
    bad = copy.deepcopy(edits)
    bad[list(bad)[-1]]['revision'] = 'stale'
    try:
        ws.edit(key, bad)
    except ValueError:
        assert ws.modules == before
    else:
        raise AssertionError('stale edit accepted')
    ws.edit(key, edits)
    assert all(ws.modules[k] is v for k, v in before.items() if k != key)
    return ws.modules[key]


def test(path):
    oracle = grader.Oracle(path)
    rows = {task: list(cases(oracle, task)) for task in TASKS}
    for task, tests in rows.items():
        misses = sum(oracle.base(a[0], s, *a[1:]) != w for s, a, w in tests)
        assert misses > 0
        print(task, len(tests), 'baseline differences', misses)
    assert len(set(schedule())) == 80
    with tempfile.TemporaryDirectory() as tmp:
        for size in SIZES:
            for task, arm in itertools.product(TASKS, ARMS):
                ws = Workspace(oracle.source, size, 0, arm)
                if arm == 'guarded':
                    count = sum(x['nodes'] for p in ws.modules.values() for x in p.catalog().values())
                    assert count == size * 152
                module = fixture(ws, task)
                label = f'{arm}_{size}_{task}'
                if arm == 'c':
                    lib = old.build('cc', Path(tmp), label, module.source, oracle.header)
                    step = old.native_ref(lib)[0]
                else:
                    lib = old.build('cc', Path(tmp), label, module.emit_c())
                    step = old.native_graph(lib)[0]
                for state, (h, *args), want in rows[task]:
                    assert step(h, state, *args) == want
                    if arm == 'guarded':
                        assert module.step(h, state, *args) == want
            print(size, count, len(compact(ws.catalog)), 'PASS')
    print('16 offline cells passed')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    test(sys.argv[1])
