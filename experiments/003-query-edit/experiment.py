"""Offline demonstration and reference-based differential test of query/edit."""
import argparse
import ctypes as C
import hashlib
import itertools
import json
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile

from interface import FIELDS, HANDLERS, Program, compact

EXPECTED = {"hmi_model.h": "01fbd09d22dae3468568f92d38c981dea79afce0",
            "hmi_model.c": "ae47b2cb23071899b5ca421c4ecc8489a61c4745"}


def dispatch(program, request):
    method = request["method"]
    if method == "catalog":
        return program.catalog()
    graph = program.hit_graph if request["handler"] == "hit" else program.handlers[request["handler"]]
    if method == "query":
        return graph.query(request["roots"], request.get("depth", 2), request.get("limit", 32))
    if method == "inspect":
        return graph.inspect(request["ids"], request.get("depth", 1), request.get("limit", 32))
    if method == "edit":
        return graph.replace_roots(request["revision"], request["changes"])
    raise ValueError("unknown method")


def session(program, handler):
    for line in sys.stdin:
        try:
            if len(line) > 65536:
                raise ValueError("request too large")
            request = json.loads(line)
            result = handler(program, request)
            print(compact({"ok": True, "result": result}), flush=True)
        except (ValueError, KeyError, TypeError, RecursionError) as exc:
            print(compact({"ok": False, "error": str(exc)}), flush=True)


def fixture_transaction(program):
    # Authored example, not an independent LLM response. The query contains
    # only roots and bounded upstream dependencies of the chosen handler.
    request = {"method": "query", "handler": "up", "roots": ["selected", "event"], "depth": 2}
    view = dispatch(program, request)
    ref = lambda ident: {"ref": ident}
    const = lambda value: {"const": value}
    select = lambda cond, yes, no: {"op": "select", "args": [cond, yes, no]}
    # The query shows the original condition is AND(eligibility, different).
    changed, hit, selected = view["nodes"][view["roots"]["selected"]]["args"]
    eligible, different = view["nodes"][changed]["args"]
    _, _, no_event = view["nodes"][view["roots"]["event"]]["args"]
    request2 = {"method": "edit", "handler": "up", "revision": view["revision"],
                "changes": {"selected": select(ref(eligible), select(ref(different), ref(hit), const(-1)), ref(selected)),
                            "event": select(ref(eligible), select(ref(different), ref(hit), const(-2)), ref(no_event))}}
    response = dispatch(program, request2)
    return request, view, request2, response


class State(C.Structure):
    _fields_ = [(name, C.c_int32) for name in FIELDS]

    def values(self):
        return {f: getattr(self, f) for f in FIELDS}


def build(cc, directory, name, source, header=None):
    sub = directory / name
    sub.mkdir()
    src = sub / "candidate.c"
    src.write_text(source, encoding="utf-8")
    if header is not None:
        (sub / "hmi_model.h").write_text(header, encoding="utf-8")
    dst = sub / "candidate.so"
    subprocess.run([cc, "-std=c17", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    "-shared", "-fPIC", str(src), "-o", str(dst)], check=True, timeout=30)
    return C.CDLL(str(dst))


def native_graph(lib):
    func = lib.arc_step
    func.argtypes = [C.c_int32, C.POINTER(State)] + [C.c_int32] * 3
    func.restype = C.c_int32
    hit = lib.arc_hit
    hit.argtypes = [C.c_int64] * 4
    hit.restype = C.c_int64

    def step(name, state, pointer, x, y):
        s = State(**state)
        event = func(HANDLERS.index(name), C.byref(s), pointer, x, y)
        return s.values(), event
    return step, hit


def native_ref(lib):
    hit = lib.hmi_model_hit
    hit.argtypes = [C.POINTER(State), C.c_int32, C.c_int32]
    hit.restype = C.c_int
    names = {"init": "init", "resize": "resize", "clear": "clear_selection", "cancel": "cancel_touch",
             "down": "touch_down", "move": "touch_move", "up": "touch_up", "touch_cancel": "touch_cancel"}
    funcs = {}
    for name in HANDLERS:
        f = getattr(lib, "hmi_model_" + names[name])
        n = 2 if name in ("init", "resize") else 0 if name in ("clear", "cancel") else 1 if name == "touch_cancel" else 3
        f.argtypes = [C.POINTER(State)] + [C.c_int32] * n
        f.restype = None if name in ("init", "resize", "clear", "cancel") else C.c_int
        funcs[name] = f

    def step(name, state, pointer, x, y):
        s = State(**state)
        args = (x, y) if name in ("init", "resize") else () if name in ("clear", "cancel") else (pointer,) if name == "touch_cancel" else (pointer, x, y)
        result = funcs[name](C.byref(s), *args)
        return s.values(), -1 if result is None else result

    def point(w, h, x, y):
        return hit(C.byref(State(width=w, height=h)), x, y)
    return step, point


def blob(path):
    raw = path.read_bytes()
    h = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    if h != EXPECTED[path.name]:
        raise ValueError("reference blob mismatch: " + path.name)
    return raw.decode("utf-8")


class CSession:
    """Scoped source query/edit on a private in-memory copy, never executed here."""
    NAMES = ("hmi_model_init", "hmi_model_resize", "hmi_model_clear_selection",
             "hmi_model_cancel_touch", "hmi_model_hit", "hmi_model_touch_down",
             "hmi_model_touch_move", "hmi_model_touch_up", "hmi_model_touch_cancel",
             "hmi_control_name")

    def __init__(self, source):
        self.source = source

    def span(self, name):
        if name not in self.NAMES:
            raise ValueError("unknown function")
        pattern = r"(?m)^[^\n;{}]*\b" + re.escape(name) + r"\([^\n]*\) \{"
        match = re.search(pattern, self.source)
        if not match:
            raise ValueError("function not found")
        end = self.source.index("\n}", match.end()) + 2
        return match.start(), end

    def dispatch(self, request):
        method = request["method"]
        if method == "catalog":
            return {"functions": list(self.NAMES)}
        name = request["function"]
        start, end = self.span(name)
        fragment = self.source[start:end]
        revision = hashlib.sha256(fragment.encode()).hexdigest()
        if method == "query":
            return {"function": name, "source": fragment, "revision": revision}
        if method == "edit":
            if request["revision"] != revision:
                raise ValueError("stale C fragment")
            old, new = request["old"], request["new"]
            if not isinstance(old, str) or not isinstance(new, str) or not old or len(new) > 4096 or fragment.count(old) != 1:
                raise ValueError("edit must match exactly once within the selected function")
            updated = fragment.replace(old, new, 1)
            self.source = self.source[:start] + updated + self.source[end:]
            return {"function": name, "revision": hashlib.sha256(updated.encode()).hexdigest()}
        raise ValueError("unknown method")


def negative_tests(p):
    graph = p.handlers["up"]
    rev = graph.revision()
    root = graph.roots["event"]
    bad = [
        ("stale", {"event": {"ref": root}}),
        (rev, {"event": {"ref": 999999}}),
        (rev, {"event": {"const": 2**31}}),
        (rev, {"event": {"op": "add", "args": [{"const": 1}, {"const": 2}]}}),
        (rev, {"event": {"op": "eq", "args": [{"const": 1}, {"const": 2}]}}),
        (rev, {"event": {"const": 0}, "selected": {"ref": 999999}}),
        (rev, {"nonexistent": {"const": -1}}),
        (rev, {"event": {"const": True}}),
    ]
    for expected, edits in bad:
        try:
            graph.replace_roots(expected, edits)
        except ValueError:
            assert graph.revision() == rev
        else:
            raise AssertionError("invalid edit accepted")
    return len(bad)


def test(reference_dir, cc):
    source, header = (blob(reference_dir / name) for name in ("hmi_model.c", "hmi_model.h"))
    original, edited = Program(), Program()
    invalid = negative_tests(edited)
    revisions = {name: g.revision() for name, g in edited.handlers.items()}
    roots = dict(edited.handlers["up"].roots)
    req, view, tx, ack = fixture_transaction(edited)
    assert all(edited.handlers[n].revision() == revisions[n] for n in HANDLERS if n != "up")
    assert all(edited.handlers["up"].roots[k] == v for k, v in roots.items() if k not in tx["changes"])
    c_session = CSession(source)
    c_req = {"method": "query", "function": "hmi_model_touch_up"}
    c_view = c_session.dispatch(c_req)
    change = "    m->selected = HMI_SELECTION_NONE;\n    return -2;"
    c_tx = {"method": "edit", "function": c_req["function"], "revision": c_view["revision"],
            "old": "\n    return -1;\n}", "new": "\n" + change + "\n}"}
    c_ack = c_session.dispatch(c_tx)
    changed_source = c_session.source
    try:
        c_session.dispatch(c_tx)
    except ValueError:
        assert c_session.source == changed_source
    else:
        raise AssertionError("stale C edit accepted")
    assert original.emit_c() == Program().emit_c()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        base_ref, oracle_hit = native_ref(build(cc, tmp, "reference", source, header))
        changed_ref, _ = native_ref(build(cc, tmp, "c_control", changed_source, header))
        base_native, base_hit = native_graph(build(cc, tmp, "original_graph", original.emit_c()))
        changed_native, changed_hit = native_graph(build(cc, tmp, "edited_graph", edited.emit_c()))

        hit_cases = 0
        for w, h in itertools.product((-2**31, -1, 0, 16, 17, 33, 34, 35, 40, 100, 1440, 2560, 2**31-1), repeat=2):
            for x, y in itertools.product((-2**31, -1, 0, 7, 8, 9, 16, 33, 34, 35, 63, 64, 99, 500, 1400, 2550, 2**31-1), repeat=2):
                wanted = oracle_hit(w, h, x, y)
                assert wanted == original.hit(w, h, x, y) == edited.hit(w, h, x, y) == base_hit(w, h, x, y) == changed_hit(w, h, x, y), (w,h,x,y,wanted)
                hit_cases += 1

        def expected(name, state, pointer, x, y, changed):
            out, event = base_ref(name, state, pointer, x, y)
            if (changed and name == "up" and state["touch_active"] and pointer == state["pointer_id"]
                    and state["active_control"] != -1 and state["active_control"] == oracle_hit(state["width"], state["height"], x, y)
                    and state["selected"] == state["active_control"]):
                out["selected"] = -1
                event = -2
            return out, event

        def check(name, state, pointer, x, y, changed):
            want = expected(name, state, pointer, x, y, changed)
            p, native = (edited, changed_native) if changed else (original, base_native)
            assert p.step(name, state, pointer, x, y) == want, (name, state, pointer, x, y, want)
            assert native(name, state, pointer, x, y) == want
            if changed:
                assert changed_ref(name, state, pointer, x, y) == want
            return want

        finite = differences = 0
        for selected, active_control, active, saved_pointer, pointer, y in itertools.product(
                range(-1, 3), range(-1, 3), (0, 1), (0, 1), (0, 1), (0, 8, 40, 80, 99)):
            state = dict(width=100, height=100, selected=selected, active_control=active_control,
                         pointer_id=saved_pointer, touch_active=active)
            baseline = check("up", state, pointer, 10, y, False)
            changed = check("up", state, pointer, 10, y, True)
            differences += baseline != changed
            finite += 1

        trace_steps = 0
        for changed in (False, True):
            rng = random.Random(30519)
            state = dict(width=0, height=0, selected=-1, active_control=-1, pointer_id=-1, touch_active=0)
            for _ in range(5000):
                name = rng.choice(HANDLERS)
                ptr = rng.choice((-1, 0, 1, 2))
                x = rng.choice((-10, 0, 8, 10, 50, 100, 1440))
                y = rng.choice((-10, 0, 8, 40, 80, 100, 2560))
                state, _ = check(name, state, ptr, x, y, changed)
                trace_steps += 1

    graph_full = {name: {"roots": g.roots, "nodes": g.nodes}
                  for name, g in {"hit": original.hit_graph, **original.handlers}.items()}
    report = {
        "graph_functions": len(graph_full), "graph_nodes": sum(x["nodes"] for x in original.catalog().values()),
        "query_nodes": len(view["nodes"]), "full_graph_bytes": len(compact(graph_full).encode()),
        "graph_query_request_bytes": len(compact(req).encode()), "graph_query_response_bytes": len(compact(view).encode()),
        "graph_edit_request_bytes": len(compact(tx).encode()), "graph_edit_response_bytes": len(compact(ack).encode()),
        "c_source_bytes": len(source.encode()), "c_query_request_bytes": len(compact(c_req).encode()),
        "c_query_response_bytes": len(compact(c_view).encode()), "c_edit_request_bytes": len(compact(c_tx).encode()),
        "c_edit_response_bytes": len(compact(c_ack).encode()),
        "hit_cases": hit_cases, "release_cases_per_version": finite, "changed_cases_in_release_grid": differences,
        "trace_steps_both_versions": trace_steps, "rejected_edits": invalid,
        "limitations": "Authored fixture edits; no independent model calls or token measurements. Raw byte sizes omit transport/tool framing and are not matched model costs."
    }
    print(json.dumps(report, indent=2))
    print("PASS: baseline and changed graphs (evaluator and C17 backend), pinned C oracle, targeted C edit.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--session", action="store_true")
    cli.add_argument("--c-session", action="store_true")
    cli.add_argument("--reference-dir", type=Path)
    cli.add_argument("--cc", default="cc")
    args = cli.parse_args()
    if args.session:
        session(Program(), dispatch)
    elif args.c_session:
        if not args.reference_dir:
            cli.error("--c-session requires --reference-dir")
        session(CSession(blob(args.reference_dir / "hmi_model.c")), lambda s, r: s.dispatch(r))
    elif args.reference_dir:
        if not __debug__:
            raise RuntimeError("Run self-test without -O")
        test(args.reference_dir, args.cc)
    else:
        cli.error("--session or --reference-dir is required")
