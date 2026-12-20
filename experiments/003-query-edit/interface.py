"""Experimental, typed, transactional query/edit API; standard library only."""
import copy
import hashlib
import json
from collections import deque

FIELDS = ("width", "height", "selected", "active_control", "pointer_id", "touch_active")
INPUTS = FIELDS + ("pointer", "x", "y")
HANDLERS = ("init", "resize", "clear", "cancel", "down", "move", "up", "touch_cancel")
OPS = {
    "eq": (("i", "i"), "b"), "ne": (("i", "i"), "b"),
    "lt": (("i", "i"), "b"), "ge": (("i", "i"), "b"),
    "and": (("b", "b"), "b"), "or": (("b", "b"), "b"),
    "not": (("b",), "b"), "select": (("b", "i", "i"), "i"),
    "add": (("i", "i"), "i"), "sub": (("i", "i"), "i"),
    "div3": (("i",), "i"), "hit": (("i", "i", "i", "i"), "i"),
}
# The edit API deliberately excludes arithmetic and calls: no arbitrary code,
# overflow-prone new calculations or changes to the hit-test implementation.
EDIT_OPS = frozenset(("eq", "ne", "lt", "ge", "and", "or", "not", "select"))


def compact(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True)


class Graph:
    def __init__(self, parameters):
        self.nodes = {}
        self.roots = {}
        self.params = tuple(parameters)
        self.next_id = 1

    def add(self, op, *args):
        if op == "param":
            if len(args) != 1 or args[0] not in self.params:
                raise ValueError("unknown parameter")
            typ = "i"
        elif op == "const":
            if len(args) != 1 or type(args[0]) is not int or not -(2**31) <= args[0] < 2**31:
                raise ValueError("expected i32 literal")
            typ = "i"
        else:
            if op not in OPS:
                raise ValueError("unknown operation")
            signature, typ = OPS[op]
            if len(args) != len(signature) or any(
                type(a) is not int or a not in self.nodes or self.nodes[a]["type"] != t
                for a, t in zip(args, signature)
            ):
                raise ValueError("missing or mistyped operand")
        ident = self.next_id
        self.next_id += 1
        self.nodes[ident] = {"op": op, "type": typ, "args": list(args)}
        return ident

    def reachable(self, roots):
        seen = set()
        queue = deque(roots)
        while queue:
            ident = queue.popleft()
            if ident in seen:
                continue
            seen.add(ident)
            node = self.nodes[ident]
            if node["op"] not in ("param", "const"):
                queue.extend(node["args"])
        return seen

    def prune(self):
        live = self.reachable(self.roots.values())
        self.nodes = {i: n for i, n in self.nodes.items() if i in live}

    def revision(self):
        payload = [self.params, self.roots, self.nodes, self.next_id]
        return hashlib.sha256(compact(payload).encode()).hexdigest()

    def query(self, roots, depth=2, limit=32):
        if not isinstance(roots, list) or not roots or len(roots) > len(self.roots):
            raise ValueError("invalid roots")
        if type(depth) is not int or not 0 <= depth <= 8 or type(limit) is not int or not 1 <= limit <= 64:
            raise ValueError("invalid query bound")
        if any(not isinstance(r, str) or r not in self.roots for r in roots):
            raise ValueError("unknown root")
        queue = deque((self.roots[r], 0) for r in roots)
        return self._walk(queue, depth, limit, {"roots": {r: self.roots[r] for r in roots}})

    def inspect(self, ids, depth=1, limit=32):
        if not isinstance(ids, list) or not ids or len(ids) > 64 or any(type(i) is not int or i not in self.nodes for i in ids):
            raise ValueError("unknown node")
        if type(depth) is not int or not 0 <= depth <= 8 or type(limit) is not int or not 1 <= limit <= 64:
            raise ValueError("invalid query bound")
        return self._walk(deque((i, 0) for i in ids), depth, limit, {})

    def _walk(self, queue, depth, limit, header):
        found = {}
        frontier = set()
        while queue:
            ident, level = queue.popleft()
            if ident in found:
                continue
            if len(found) >= limit or level > depth:
                frontier.add(ident)
                continue
            node = self.nodes[ident]
            found[ident] = copy.deepcopy(node)
            if node["op"] not in ("param", "const"):
                queue.extend((i, level + 1) for i in node["args"])
        return {**header, "revision": self.revision(), "nodes": found,
                "frontier": sorted(frontier - found.keys())}

    def replace_roots(self, expected, changes):
        """Apply nested typed expressions atomically; tool allocates IDs."""
        if expected != self.revision():
            raise ValueError("stale revision")
        if not isinstance(changes, dict) or not changes or not set(changes) <= self.roots.keys():
            raise ValueError("unknown or empty root edits")
        trial = copy.deepcopy(self)
        existing = set(self.nodes)
        count = 0

        def build(expr, level=0):
            nonlocal count
            count += 1
            if count > 128 or level > 16 or not isinstance(expr, dict):
                raise ValueError("expression bound or invalid expression")
            if set(expr) == {"ref"}:
                ident = expr["ref"]
                if type(ident) is not int or ident not in existing:
                    raise ValueError("reference must be an existing node")
                return ident
            if set(expr) == {"const"}:
                return trial.add("const", expr["const"])
            if set(expr) != {"op", "args"} or not isinstance(expr["op"], str) or expr["op"] not in EDIT_OPS or not isinstance(expr["args"], list):
                raise ValueError("unsupported edit expression")
            return trial.add(expr["op"], *(build(e, level + 1) for e in expr["args"]))

        for root, expr in sorted(changes.items()):
            ident = build(expr)
            if trial.nodes[ident]["type"] != self.nodes[self.roots[root]]["type"]:
                raise ValueError("root type mismatch")
            trial.roots[root] = ident
        trial.prune()
        self.nodes, self.roots, self.next_id = trial.nodes, trial.roots, trial.next_id
        return {"revision": self.revision(), "roots": dict(self.roots)}

    def evaluate(self, values, hit):
        result = {}
        for ident, n in self.nodes.items():
            op = n["op"]
            if op == "param":
                v = values[n["args"][0]]
            elif op == "const":
                v = n["args"][0]
            else:
                a = [result[i] for i in n["args"]]
                if op == "hit":
                    v = hit(*a)
                elif op == "select":
                    v = a[1] if a[0] else a[2]
                elif op == "div3":
                    v = a[0] // 3 if a[0] >= 0 else -((-a[0]) // 3)
                elif op == "not":
                    v = not a[0]
                else:
                    x, y = a
                    v = {"eq": lambda: x == y, "ne": lambda: x != y,
                         "lt": lambda: x < y, "ge": lambda: x >= y,
                         "and": lambda: x and y, "or": lambda: x or y,
                         "add": lambda: x + y, "sub": lambda: x - y}[op]()
            result[ident] = v
        return {k: result[v] for k, v in self.roots.items()}

    def c_lines(self):
        lines = []
        for ident, n in self.nodes.items():
            op = n["op"]
            a = [f"n{i}" for i in n["args"]]
            if op == "param":
                expr = n["args"][0]
            elif op == "const":
                expr = str(n["args"][0])
            elif op == "select":
                expr = f"{a[0]} ? {a[1]} : {a[2]}"
            elif op == "div3":
                expr = f"{a[0]} / 3"
            elif op == "not":
                expr = f"!{a[0]}"
            elif op == "hit":
                expr = "arc_hit(" + ", ".join(a) + ")"
            else:
                token = {"eq": "==", "ne": "!=", "lt": "<", "ge": ">=",
                         "and": "&&", "or": "||", "add": "+", "sub": "-"}[op]
                expr = f"{a[0]} {token} {a[1]}"
            typ = "bool" if n["type"] == "b" else "int64_t"
            lines.append(f"{typ} n{ident} = {expr};")
        return lines


def make_hit():
    g = Graph(("width", "height", "x", "y"))
    p = {n: g.add("param", n) for n in g.params}
    w, h, x, y = (p[n] for n in g.params)
    c = lambda n: g.add("const", n)
    op = g.add
    edge, none = c(8), c(-1)
    each = op("div3", op("sub", h, c(32)))
    valid = op("and", op("ge", w, c(17)), op("ge", h, c(35)))
    for pred in (op("ge", x, edge), op("lt", x, op("sub", w, edge)),
                 op("ge", y, edge), op("lt", y, op("sub", h, edge))):
        valid = op("and", valid, pred)
    top = edge
    result = none
    for i in range(3):
        bottom = op("add", top, each)
        inside = op("and", op("ge", y, top), op("lt", y, bottom))
        result = op("select", inside, c(i), result)
        top = op("add", bottom, edge)
    g.roots = {"hit": op("select", valid, result, none)}
    g.prune()
    return g


def make_handler(name):
    g = Graph(INPUTS)
    p = {n: g.add("param", n) for n in INPUTS}
    op = g.add
    c = lambda n: g.add("const", n)
    none, zero, one = c(-1), c(0), c(1)
    active = op("ne", p["touch_active"], zero)
    match = op("eq", p["pointer"], p["pointer_id"])
    hit = op("hit", p["width"], p["height"], p["x"], p["y"])
    roots = {f: p[f] for f in FIELDS}
    roots["event"] = none

    def clear_gesture(cond=None):
        for f, v in (("active_control", none), ("pointer_id", none), ("touch_active", zero)):
            roots[f] = v if cond is None else op("select", cond, v, p[f])

    if name in ("init", "resize"):
        for f, val in (("width", "x"), ("height", "y")):
            roots[f] = op("select", op("lt", p[val], zero), zero, p[val])
        clear_gesture()
        if name == "init":
            roots["selected"] = none
    elif name == "clear":
        roots["selected"] = none
    elif name == "cancel":
        clear_gesture()
    elif name == "down":
        for f, new, old in (("active_control", hit, none), ("pointer_id", p["pointer"], none),
                            ("touch_active", one, zero)):
            roots[f] = op("select", active, old, new)
    elif name == "move":
        wrong = op("and", active, op("not", match))
        clear_gesture(wrong)
        invalid = op("and", active, op("or", op("not", match), op("ne", p["active_control"], hit)))
        roots["active_control"] = op("select", invalid, none, p["active_control"])
    elif name == "up":
        eligible = op("and", op("and", active, match),
                      op("and", op("ne", p["active_control"], none), op("eq", p["active_control"], hit)))
        changed = op("and", eligible, op("ne", p["selected"], hit))
        roots["selected"] = op("select", changed, hit, p["selected"])
        roots["event"] = op("select", changed, hit, none)
        clear_gesture(active)
    elif name == "touch_cancel":
        clear_gesture(op("or", op("eq", p["pointer"], none), match))
    else:
        raise ValueError("unknown handler")
    g.roots = roots
    g.prune()
    return g


class Program:
    def __init__(self):
        self.hit_graph = make_hit()
        self.handlers = {name: make_handler(name) for name in HANDLERS}

    def catalog(self):
        return {name: {"outputs": list(g.roots), "nodes": len(g.nodes)}
                for name, g in {"hit": self.hit_graph, **self.handlers}.items()}

    def hit(self, width, height, x, y):
        return self.hit_graph.evaluate(dict(zip(self.hit_graph.params, (width, height, x, y))), None)["hit"]

    def step(self, handler, state, pointer=0, x=0, y=0):
        values = {**state, "pointer": pointer, "x": x, "y": y}
        result = self.handlers[handler].evaluate(values, self.hit)
        event = result.pop("event")
        return result, event

    def emit_c(self):
        out = ["#include <stdint.h>", "#include <stdbool.h>",
               "typedef struct { int32_t " + ", ".join(FIELDS) + "; } State;",
               "int64_t arc_hit(int64_t width, int64_t height, int64_t x, int64_t y) {"]
        out += ["    " + line for line in self.hit_graph.c_lines()]
        out += [f"    return n{self.hit_graph.roots['hit']};", "}",
                "int32_t arc_step(int32_t handler, State *s, int32_t pointer, int32_t x, int32_t y) {"]
        out += [f"    int64_t {f} = s->{f};" for f in FIELDS]
        out += ["    switch (handler) {"]
        for i, (name, graph) in enumerate(self.handlers.items()):
            out += [f"    case {i}: {{ /* {name} */"]
            out += ["        " + line for line in graph.c_lines()]
            out += [f"        s->{f} = (int32_t)n{graph.roots[f]};" for f in FIELDS]
            out += [f"        return (int32_t)n{graph.roots['event']};", "    }"]
        out += ["    default: return -1;", "    }", "}"]
        return "\n".join(out) + "\n"
