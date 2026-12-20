"""Offline preflight. Run only trusted, authored fixtures through native builds."""
from collections import Counter
import itertools
from pathlib import Path
import random
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '003-query-edit'))
import experiment as old
from interface import Program, FIELDS, EDIT_OPS

ARMS = ['c', 'graph', 'semantic']
SEED = 51023


def schedule():
    rng = random.Random(SEED)
    return [rng.sample(ARMS, 3) for _ in range(5)]


def semantic(program, request):
    """Expose named expressions over the existing DAG. IDs stay private."""
    if request['method'] == 'catalog':
        return {k: list(g.roots) for k, g in program.handlers.items()}
    graph = program.handlers[request['handler']]
    if request['method'] == 'query':
        def expr(i):
            node = graph.nodes[i]
            op, args = node['op'], node['args']
            if op in ('param', 'const'):
                return args[0]
            return [op, *(expr(a) for a in args)]
        return {'revision': graph.revision(),
                'outputs': {r: expr(graph.roots[r]) for r in request['roots']}}
    if request['method'] != 'edit':
        raise ValueError('unknown method')
    params = {n['args'][0]: i for i, n in graph.nodes.items() if n['op'] == 'param'}

    def lower(e):
        if type(e) is int:
            return {'const': e}
        if isinstance(e, str) and e in params:
            return {'ref': params[e]}
        if not isinstance(e, list) or not e:
            raise ValueError('invalid expression')
        op, *args = e
        if op == 'hit':
            ids = [params[a] for a in args]
            for i, node in graph.nodes.items():
                if node['op'] == 'hit' and node['args'] == ids:
                    return {'ref': i}
        if op not in EDIT_OPS:
            raise ValueError('unsupported operation')
        return {'op': op, 'args': [lower(a) for a in args]}

    result = graph.replace_roots(request['revision'],
                                 {r: lower(e) for r, e in request['changes'].items()})
    return {'revision': result['revision']}


def semantic_fixture(p):
    q = semantic(p, dict(method='query', handler='up', roots=['selected', 'event']))
    _, condition, hit, selected = q['outputs']['selected']
    _, eligible, different = condition
    changes = {name: ['select', eligible, ['select', different, hit, repeat], other]
               for name, repeat, other in [('event', -2, -1), ('selected', -1, selected)]}
    semantic(p, dict(method='edit', handler='up', revision=q['revision'], changes=changes))


def traces():
    for y, other in [(8, 40), (40, 80), (80, 8)]:
        def ev(name, row=y, ptr=1):
            return name, ptr, 10, row
        tap = [ev('down'), ev('up')]
        for tail in [tap, [ev('up')], [ev('down'), ev('up', other)],
                     [ev('down'), ev('move', other), ev('move'), ev('up')],
                     [ev('down'), ev('up', ptr=2)],
                     [ev('down'), ev('touch_cancel'), ev('up')],
                     [ev('down'), ev('down', ptr=2), ev('up')],
                     [ev('down'), ('resize', 0, 100, 100), ev('up')],
                     [ev('clear'), *tap], [ev('down', other), ev('up', other)],
                     [ev('down'), ev('move', ptr=2), ev('up')],
                     [ev('down'), ev('move'), ev('up')]]:
            yield [('init', 0, 100, 100), *tap, *tail]


def cases(reference, hit):
    def oracle(state, action):
        name, pointer, x, y = action
        out, event = reference(name, state, pointer, x, y)
        if (name == 'up' and state['touch_active'] and state['pointer_id'] == pointer
                and state['selected'] == state['active_control'] != -1
                and hit(state['width'], state['height'], x, y) == state['selected']):
            out['selected'], event = -1, -2
        return out, event

    for trace in traces():
        state = dict.fromkeys(FIELDS, 0)
        for action in trace:
            want = oracle(state, action)
            yield state, action, want
            state = want[0]
    for s, d, a, saved, ptr, y in itertools.product(range(-1, 3), range(-1, 3),
                                                  (0, 1), (0, 1), (0, 1), (0, 8, 40, 80, 99)):
        state = dict(zip(FIELDS, (100, 100, s, d, saved, a)))
        action = 'up', ptr, 10, y
        yield state, action, oracle(state, action)


def test(path):
    source, header = [old.blob(path / ('hmi_model.' + ext)) for ext in ('c', 'h')]
    with tempfile.TemporaryDirectory() as tmp:
        def native(label, src):
            return old.native_ref(old.build('cc', Path(tmp), label, src, header))
        base, hit = native('base', source)
        rows = list(cases(base, hit))
        events = Counter(w[1] for _, _, w in rows[:-640])
        assert set(events) == {-2, -1, 0, 1, 2}
        print('schedule', schedule(), 'trace events', events, 'total checks per arm', len(rows))
        c = old.CSession(source)
        q = c.dispatch(dict(method='query', function='hmi_model_touch_up'))
        c.dispatch(dict(method='edit', function=q['function'], revision=q['revision'],
                        old='\n    return -1;\n}',
                        new='\n    m->selected = HMI_SELECTION_NONE;\n    return -2;\n}'))
        funcs = {'baseline': base, 'c': native('control', c.source)[0]}
        for label, fixture in [('graph', old.fixture_transaction), ('semantic', semantic_fixture)]:
            p = Program()
            fixture(p)
            funcs[label] = old.native_graph(old.build('cc', Path(tmp), label, p.emit_c()))[0]
            funcs[label + '_evaluator'] = p.step
        for label, run in funcs.items():
            bad = sum(run(a[0], s, *a[1:]) != w for s, a, w in rows)
            print(label, 'mismatches', bad)
            assert bad > 0 if label == 'baseline' else bad == 0


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    test(Path(sys.argv[1]))
