"""One conditional override on a queried set of outputs. Offline self-test only."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "005-comparison"))
import sandbox_grader as grader
from sandbox_grader import pilot, old, Program, compact

DOMAINS = {"selected": range(-1, 3), "event": range(-2, 3)}


class Guarded:
    def __init__(self, program):
        self.graph = program.handlers["up"]
        self.view = None

    def query(self, roots):
        self.view = None
        if (type(roots) is not list or not roots or len(roots) > 2
                or any(type(r) is not str or r not in DOMAINS for r in roots)
                or len(set(roots)) != len(roots)):
            raise ValueError("invalid outputs")
        g = self.graph
        live = g.reachable(g.roots[r] for r in roots)
        names, defs = {}, {}
        for i in sorted(live):
            n = g.nodes[i]
            op, args = n["op"], n["args"]
            if op in ("const", "param"):
                names[i] = args[0]
            else:
                key = "v" + str(len(defs))
                defs[key] = [op, *(names[j] for j in args)]
                names[i] = key
        rev = g.revision()
        self.view = rev, tuple(roots), {names[i]: i for i in live if g.nodes[i]["type"] == "b"}
        return dict(revision=rev, definitions=defs, outputs={r: names[g.roots[r]] for r in roots})

    def edit(self, revision, when, assign):
        if self.view is None or self.view[0] != revision:
            raise ValueError("query required or stale revision")
        _, roots, predicates = self.view
        if type(assign) is not dict or not assign or not set(assign) <= set(roots):
            raise ValueError("invalid assignment scope")
        if any(type(v) is not int or v not in DOMAINS[r] for r, v in assign.items()):
            raise ValueError("invalid output literal")

        def guard(e, depth=0):
            if depth > 4:
                raise ValueError("guard too deep")
            if type(e) is str and e in predicates:
                return {"ref": predicates[e]}
            if (type(e) is not list or not e or type(e[0]) is not str
                    or e[0] not in ("and", "or", "not")
                    or len(e) != (2 if e[0] == "not" else 3)):
                raise ValueError("invalid predicate")
            return {"op": e[0], "args": [guard(x, depth+1) for x in e[1:]]}

        condition = guard(when)
        changes = {r: {"op": "select", "args": [condition, {"const": v},
                                                {"ref": self.graph.roots[r]}]}
                   for r, v in assign.items()}
        result = self.graph.replace_roots(revision, changes)
        self.view = None
        return {"revision": result["revision"]}


def self_test(reference):
    p = Program()
    api = Guarded(p)
    view = api.query(["selected", "event"])
    print(compact(view))
    defs = view["definitions"]
    _, cond, _, _ = defs[view["outputs"]["selected"]]
    _, valid, different = defs[cond]
    edit = dict(revision=view["revision"], when=["and", valid, ["not", different]],
                assign={"selected": -1, "event": -2})
    print(compact(edit), len(compact(edit).encode()), "bytes")
    for bad in [dict(revision="old"), dict(when="unknown"), dict(when=["and", valid]),
                dict(when=view["outputs"]["event"]), dict(assign={"selected": -2}),
                dict(assign={"event": True}), dict(assign={"pointer_id": 0}),
                dict(assign={"event": -2, "selected": 2147483647})]:
        try:
            api.edit(**{**edit, **bad})
        except ValueError:
            assert api.graph.revision() == view["revision"]
        else:
            raise AssertionError(bad)
    api.edit(**edit)
    try:
        api.edit(**edit)
    except ValueError:
        pass
    else:
        raise AssertionError("replay accepted")
    oracle = grader.Oracle(reference)
    rows = oracle.pilot_cases + oracle.held_out
    assert len(rows) == 5769
    # Only the trusted fixture above reaches this host compiler.
    with tempfile.TemporaryDirectory() as tmp:
        native, _ = old.native_graph(old.build("cc", Path(tmp), "fixture", p.emit_c()))
        baseline = Program()
        differences = 0
        for state, (name, *args), expected in rows:
            assert p.step(name, state, *args) == native(name, state, *args) == expected
            differences += baseline.step(name, state, *args) != expected
        assert differences == 28
        print("PASS 5769 cases, 28 baseline differences, 9 rejected edits")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    self_test(sys.argv[1])
