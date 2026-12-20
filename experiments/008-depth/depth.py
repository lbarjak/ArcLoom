"""Fixed-size routing benchmark. Only trusted fixtures reach the host compiler."""
import itertools
from pathlib import Path
import random
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '007-scaling'))
import scaling as base

DEPTHS = (1, 2, 4, 8)
SEED = 80853


def schedule():
    rng = random.Random(SEED)
    for block in range(5):
        cells = list(itertools.product(DEPTHS, base.TASKS, base.ARMS))
        rng.shuffle(cells)
        for depth, task, arm in cells:
            yield block, depth, task, arm


def layout(block):
    """Eight disjoint paths. Every relay and source is externally reachable."""
    if type(block) is not int or block not in range(5):
        raise ValueError('bad block')
    rng = random.Random(SEED + block)
    relays = rng.sample(range(30), 30)
    sources = rng.sample(range(8), 8)
    sinks = rng.sample(range(8), 8)
    edges, targets = {}, {}
    for i, depth in enumerate(DEPTHS * 2):
        sink = 'out%d' % sinks[i]
        if i < 4:
            targets[depth] = sink
        previous = 'src%d' % sources[i]
        for _ in range(depth):
            name = 'r%02d' % relays.pop()
            edges[name] = previous
            previous = name
        edges[sink] = previous
    return dict(sorted(edges.items())), targets


def resolve(edges, sink):
    seen = set()
    while sink in edges:
        if sink in seen:
            raise ValueError('cycle')
        seen.add(sink)
        sink = edges[sink]
    if sink not in {f'src{i}' for i in range(8)}:
        raise ValueError('dangling edge')
    return sink, len(seen) - 1


def c_routes(edges):
    """C representation of the same forwarding table, compiled in the self-test."""
    return '\n'.join(f'#define {k} {v}' for k, v in edges.items())


class Trial:
    def __init__(self, source, block, depth, arm):
        self.edges, targets = layout(block)
        self.sink = targets[depth]
        self.ws = base.Workspace(source, 1, block, arm)
        self.ws.modules = {f'src{i}': base.Program() if arm == 'guarded'
                           else base.old.CSession(source) for i in range(8)}
        self.ws.catalog = None
        self.closed = False
        self.edited = None

    def context(self):
        return dict(target=self.sink, routing=self.edges.copy() if self.ws.arm == 'guarded'
                    else c_routes(self.edges))

    def query(self, key, handler):
        if self.closed:
            raise ValueError('closed')
        return self.ws.query(key, handler)

    def edit(self, key, edits):
        if self.closed:
            raise ValueError('closed')
        self.closed = True
        self.ws.edit(key, edits)
        self.edited = key

    def correct_target(self):
        return self.edited == resolve(self.edges, self.sink)[0]


def verify_routes(block, tmp):
    edges, targets = layout(block)
    assert len(edges) == 38
    assert sorted(resolve(edges, 'out%d' % i)[0] for i in range(8)) == sorted('src%d' % i for i in range(8))
    assert all(resolve(edges, s)[1] == d for d, s in targets.items())
    src = 'enum { ' + ', '.join('src%d' % i for i in range(8)) + ' };\n'
    src += c_routes(edges) + '\n'
    for i in range(8):
        out = 'out%d' % i
        src += f'_Static_assert({out} == {resolve(edges, out)[0]}, "routing");\n'
    base.old.build('cc', tmp, 'routes%d' % block, src)


def test(path):
    oracle = base.grader.Oracle(path)
    rows = {task: list(base.cases(oracle, task)) for task in base.TASKS}
    assert [len(rows[t]) for t in base.TASKS] == [5769, 6317]
    assert len(set(schedule())) == 80
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        for block in range(5):
            verify_routes(block, tmp)
        for i, (block, depth, task, arm) in enumerate(schedule()):
            trial = Trial(oracle.source, block, depth, arm)
            key = resolve(trial.edges, trial.sink)[0]
            before = trial.ws.modules.copy()
            # Translate the existing trusted fixture's panel label at the test boundary.
            fixture = trial.ws
            fixture.catalog = [('panel00', key)]
            module = base.fixture(fixture, task)
            assert all(before[k] is trial.ws.modules[k] for k in before if k != key)
            if arm == 'c':
                lib = base.old.build('cc', tmp, 'cell%d' % i, module.source, oracle.header)
                step = base.old.native_ref(lib)[0]
            else:
                lib = base.old.build('cc', tmp, 'cell%d' % i, module.emit_c())
                step = base.old.native_graph(lib)[0]
            for state, (h, *args), expected in rows[task]:
                assert step(h, state, *args) == expected
                if arm == 'guarded':
                    assert module.step(h, state, *args) == expected
        print('PASS 5 layouts, 40 compiled routes, 80 trusted controls')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    test(sys.argv[1])
