"""Isolated grading for Experiment 005. Trusted oracle stays in-process; untrusted
candidate C is compiled and executed inside a bwrap sandbox without network,
secrets or host writes, under CPU/memory/file bounds.
"""
import argparse
import json
import os
import pathlib
import random
import resource
import shutil
import signal
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pilot
old = pilot.old
from interface import FIELDS, HANDLERS, Graph, Program, compact

ISOLATION_PREFIX = "/home"
MAX_CANDIDATE_BYTES = 200_000


class IsolationError(RuntimeError):
    pass


def changed_oracle(reference, hit, state, action):
    name, pointer, x, y = action
    out, event = reference(name, state, pointer, x, y)
    if (name == "up" and state["touch_active"] and state["pointer_id"] == pointer
            and state["selected"] == state["active_control"] != -1
            and hit(state["width"], state["height"], x, y) == state["selected"]):
        out["selected"], event = -1, -2
    return out, event


def held_out_cases(reference, hit):
    # Independent held-out boundary grid and seeded traces, distinct from pilot.traces().
    geometries = ((33, 35), (100, 100), (1440, 2560))
    for w, h in geometries:
        ys = sorted(set((0, 7, 8, 9, h // 3, h // 2, h - 1, h, -1)))
        for selected in (-1, 0, 1, 2):
            for active_control in (-1, 0, 1, 2):
                for active in (0, 1):
                    for saved_pointer in (0, 1):
                        for pointer in (0, 1):
                            state = dict(width=w, height=h, selected=selected,
                                         active_control=active_control,
                                         pointer_id=saved_pointer, touch_active=active)
                            for y in ys:
                                action = ("up", pointer, 10, y)
                                yield state, action, changed_oracle(reference, hit, state, action)

    rng = random.Random(70513)
    geoms = ((100, 100), (1440, 2560), (33, 35), (200, 60), (17, 35), (0, 0))
    for _ in range(80):
        w, h = rng.choice(geoms)
        state = dict.fromkeys(FIELDS, 0)
        seq = [("init", 0, w, h)]
        for _ in range(rng.randint(10, 25)):
            name = rng.choice(HANDLERS)
            pointer = rng.choice((-1, 0, 1, 2, 3))
            x = rng.choice((-10, 0, 7, 8, 9, 10, w // 2, w - 1, w, 1440))
            y = rng.choice((-10, 0, 7, 8, 9, h // 2, h - 1, h, 2560))
            seq.append((name, pointer, x, y))
        for action in seq:
            want = changed_oracle(reference, hit, state, action)
            yield state, action, want
            state = want[0]


class Oracle:
    def __init__(self, reference_dir, cc="cc"):
        reference_dir = pathlib.Path(reference_dir)
        self.source, self.header = (old.blob(reference_dir / name)
                                    for name in ("hmi_model.c", "hmi_model.h"))
        self._tmp = tempfile.TemporaryDirectory(prefix="arcloom005-oracle-")
        base = old.native_ref(old.build(cc, pathlib.Path(self._tmp.name), "reference",
                                       self.source, self.header))
        self.base, self.hit = base
        self.pilot_cases = list(pilot.cases(self.base, self.hit))
        self.held_out = list(held_out_cases(self.base, self.hit))
        self.all_cases = self.pilot_cases + self.held_out

    def close(self):
        self._tmp.cleanup()


def _scan_function_span(source, name):
    import re
    pattern = re.compile(r"(?m)^[^\n;{}]*\b" + re.escape(name) + r"\([^\n]*\)\s*\{")
    match = pattern.search(source)
    if not match:
        raise ValueError("function not found")
    open_index = source.index("{", match.start())
    depth = 0
    state = "normal"
    i = open_index
    while i < len(source):
        c = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if state == "normal":
            if c == "/" and nxt == "/":
                state = "line"; i += 2; continue
            if c == "/" and nxt == "*":
                state = "block"; i += 2; continue
            if c == '"':
                state = "string"; i += 1; continue
            if c == "'":
                state = "char"; i += 1; continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return match.start(), i + 1
        elif state == "line":
            if c == "\n":
                state = "normal"
        elif state == "block":
            if c == "*" and nxt == "/":
                state = "normal"; i += 2; continue
        elif state in ("string", "char"):
            if c == "\\":
                i += 2; continue
            if (state == "string" and c == '"') or (state == "char" and c == "'"):
                state = "normal"
        i += 1
    raise ValueError("unbalanced function body")


def validate_c_scope(original_source, edited_source):
    """Accept only a change inside the hmi_model_touch_up function body."""
    o_start, o_end = _scan_function_span(original_source, "hmi_model_touch_up")
    e_start, e_end = _scan_function_span(edited_source, "hmi_model_touch_up")
    if original_source[:o_start] != edited_source[:e_start]:
        raise ValueError("edit changes code outside hmi_model_touch_up")
    if original_source[o_end:] != edited_source[e_end:]:
        raise ValueError("edit changes code outside hmi_model_touch_up")
    if "\n#" in edited_source[e_start:e_end] or edited_source[e_start:e_end].startswith("#"):
        raise ValueError("preprocessor directive not allowed in scoped edit")
    return edited_source


C_HARNESS = r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "hmi_model.h"
int main(void) {
    char name[24];
    int32_t w, h, sel, ac, pid, ta, pointer, x, y;
    while (scanf("%23s %d %d %d %d %d %d %d %d %d",
                 name, &w, &h, &sel, &ac, &pid, &ta, &pointer, &x, &y) == 10) {
        HmiModel m;
        m.width = w; m.height = h; m.selected = sel; m.active_control = ac;
        m.pointer_id = pid; m.touch_active = ta;
        int event = -1;
        if (!strcmp(name, "init")) hmi_model_init(&m, x, y);
        else if (!strcmp(name, "resize")) hmi_model_resize(&m, x, y);
        else if (!strcmp(name, "clear")) hmi_model_clear_selection(&m);
        else if (!strcmp(name, "cancel")) hmi_model_cancel_touch(&m);
        else if (!strcmp(name, "down")) event = hmi_model_touch_down(&m, pointer, x, y);
        else if (!strcmp(name, "move")) event = hmi_model_touch_move(&m, pointer, x, y);
        else if (!strcmp(name, "up")) event = hmi_model_touch_up(&m, pointer, x, y);
        else if (!strcmp(name, "touch_cancel")) event = hmi_model_touch_cancel(&m, pointer);
        else { fprintf(stderr, "bad action\n"); return 2; }
        printf("%d %d %d %d %d %d %d\n", m.width, m.height, m.selected,
               m.active_control, m.pointer_id, m.touch_active, event);
    }
    return 0;
}
'''

GRAPH_HARNESS = r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef struct { int32_t width, height, selected, active_control, pointer_id, touch_active; } State;
int32_t arc_step(int32_t handler, State *s, int32_t pointer, int32_t x, int32_t y);
int main(void) {
    static const char *names[8] = {"init", "resize", "clear", "cancel",
                                   "down", "move", "up", "touch_cancel"};
    char name[24];
    int32_t w, h, sel, ac, pid, ta, pointer, x, y;
    while (scanf("%23s %d %d %d %d %d %d %d %d %d",
                 name, &w, &h, &sel, &ac, &pid, &ta, &pointer, &x, &y) == 10) {
        int handler = -1;
        for (int i = 0; i < 8; ++i) if (!strcmp(name, names[i])) handler = i;
        if (handler < 0) { fprintf(stderr, "bad action\n"); return 2; }
        State m;
        m.width = w; m.height = h; m.selected = sel; m.active_control = ac;
        m.pointer_id = pid; m.touch_active = ta;
        int32_t event = arc_step(handler, &m, pointer, x, y);
        printf("%d %d %d %d %d %d %d\n", m.width, m.height, m.selected,
               m.active_control, m.pointer_id, m.touch_active, event);
    }
    return 0;
}
'''


def _bwrap_base():
    if not shutil.which("bwrap"):
        raise IsolationError("bwrap not available")
    if not shutil.which("gcc"):
        raise IsolationError("gcc not available")
    args = ["bwrap", "--unshare-all", "--die-with-parent", "--disable-userns",
            "--clearenv", "--unshare-user", "--uid", str(os.getuid()),
            "--gid", str(os.getgid()), "--cap-drop", "ALL"]
    for path in ("/usr", "/bin", "/lib", "/lib64"):
        if pathlib.Path(path).exists():
            args += ["--ro-bind", path, path]
    args += ["--dev", "/dev", "--setenv", "PATH", "/usr/bin:/bin",
             "--setenv", "LC_ALL", "C"]
    return args


def _run_bwrap(args, input_bytes=None, timeout=30):
    proc = subprocess.Popen(args, stdin=subprocess.PIPE if input_bytes is not None else subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            start_new_session=True)
    timed_out = False
    try:
        out, err = proc.communicate(input=input_bytes, timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, err = proc.communicate()
    return proc.returncode, out, err, timed_out


def case_payload(cases):
    lines = []
    for state, action, _ in cases:
        name, pointer, x, y = action
        lines.append(f"{name} {state['width']} {state['height']} {state['selected']} "
                     f"{state['active_control']} {state['pointer_id']} {state['touch_active']} "
                     f"{pointer} {x} {y}")
    return ("\n".join(lines) + "\n").encode("ascii")


def parse_run_output(out_bytes, cases):
    lines = out_bytes.decode("ascii", errors="replace").splitlines()
    if len(lines) != len(cases):
        raise ValueError(f"expected {len(cases)} result lines, got {len(lines)}")
    results = []
    for line in lines:
        parts = line.split()
        if len(parts) != 7:
            raise ValueError("malformed result line")
        vals = [int(v) for v in parts]
        state = dict(zip(FIELDS, vals[:6]))
        results.append((state, vals[6]))
    return results


def run_sandboxed(candidate_source, harness_source, cases, *, is_c, header_source=None,
                  pilot_count=0, compile_timeout=30, run_timeout=30):
    if len(candidate_source.encode("utf-8")) > MAX_CANDIDATE_BYTES:
        raise IsolationError("candidate source too large")
    if not pathlib.Path("/usr/bin/gcc").exists():
        raise IsolationError("gcc missing in sandbox path")
    total = len(cases)
    root = pathlib.Path(tempfile.mkdtemp(prefix="arcloom005-sandbox-"))
    try:
        src = root / "src"; out = root / "out"
        src.mkdir(); out.mkdir()
        (src / "candidate.c").write_text(candidate_source, encoding="utf-8")
        (src / "harness.c").write_text(harness_source, encoding="utf-8")
        if is_c and header_source is not None:
            (src / "hmi_model.h").write_text(header_source, encoding="utf-8")
        compile_cmd = _bwrap_base() + [
            "--ro-bind", str(src), "/src", "--bind", str(out), "/out",
            "--tmpfs", "/work", "--chdir", "/work",
            "/bin/sh", "-c",
            "ulimit -v 1048576; ulimit -t 15; ulimit -f 4096; "
            "gcc -std=c17 -Wall -Wextra -Werror -pedantic -O0 -I/src "
            "/src/candidate.c /src/harness.c -o /out/test"
        ]
        rc, cout, cerr, timed = _run_bwrap(compile_cmd, timeout=compile_timeout)
        if timed:
            return {"compiled": False, "compile_returncode": None, "compile_timed_out": True,
                    "compile_diagnostic": "compile timeout", "run_returncode": None,
                    "run_timed_out": False, "cases": total, "passed": 0,
                    "pilot_passed": 0, "held_out_passed": 0,
                    "first_counterexample": None, "runtime_error": "compile timeout"}
        if rc != 0:
            return {"compiled": False, "compile_returncode": rc, "compile_timed_out": False,
                    "compile_diagnostic": (cerr.decode("utf-8", errors="replace") + cout.decode("utf-8", errors="replace"))[-2000:],
                    "run_returncode": None, "run_timed_out": False, "cases": total,
                    "passed": 0, "pilot_passed": 0, "held_out_passed": 0,
                    "first_counterexample": None, "runtime_error": None}
        run_cmd = _bwrap_base() + [
            "--ro-bind", str(out), "/out", "--tmpfs", "/work", "--chdir", "/work",
            "/bin/sh", "-c",
            "ulimit -v 262144; ulimit -t 10; ulimit -f 4096; "
            "/out/test > /work/out 2> /work/err; rc=$?; cat /work/out; cat /work/err >&2; exit $rc"
        ]
        rc, rout, rerr, timed = _run_bwrap(run_cmd, input_bytes=case_payload(cases), timeout=run_timeout)
        if timed:
            return {"compiled": True, "compile_returncode": 0, "compile_timed_out": False,
                    "compile_diagnostic": "", "run_returncode": None, "run_timed_out": True,
                    "cases": total, "passed": 0, "pilot_passed": 0, "held_out_passed": 0,
                    "first_counterexample": None, "runtime_error": "run timeout"}
        if rc != 0:
            return {"compiled": True, "compile_returncode": 0, "compile_timed_out": False,
                    "compile_diagnostic": "", "run_returncode": rc, "run_timed_out": False,
                    "cases": total, "passed": 0, "pilot_passed": 0, "held_out_passed": 0,
                    "first_counterexample": None, "runtime_error": rerr.decode("utf-8", errors="replace")[-2000:]}
        try:
            actual = parse_run_output(rout, cases)
        except Exception as exc:
            return {"compiled": True, "compile_returncode": 0, "compile_timed_out": False,
                    "compile_diagnostic": "", "run_returncode": rc, "run_timed_out": False,
                    "cases": total, "passed": 0, "pilot_passed": 0, "held_out_passed": 0,
                    "first_counterexample": None, "runtime_error": "result parse error: " + str(exc)}
        passed = pilot_passed = held_passed = 0
        first = None
        for index, ((state, action, want), got) in enumerate(zip(cases, actual)):
            if got == want:
                passed += 1
                if index < pilot_count:
                    pilot_passed += 1
                else:
                    held_passed += 1
            elif first is None:
                first = {"state": state, "action": action,
                         "expected_state": want[0], "expected_event": want[1],
                         "actual_state": got[0], "actual_event": got[1]}
        return {"compiled": True, "compile_returncode": 0, "compile_timed_out": False,
                "compile_diagnostic": "", "run_returncode": rc, "run_timed_out": False,
                "cases": total, "passed": passed, "pilot_passed": pilot_passed,
                "held_out_passed": held_passed, "first_counterexample": first,
                "runtime_error": None, "actual": actual}
    finally:
        shutil.rmtree(root, ignore_errors=True)


def graph_snapshot(graph):
    return {
        "params": list(graph.params),
        "roots": dict(graph.roots),
        "nodes": {str(i): {"op": n["op"], "type": n["type"], "args": list(n["args"])}
                  for i, n in sorted(graph.nodes.items())},
        "next_id": graph.next_id,
    }


def program_snapshot(program):
    return {"hit": graph_snapshot(program.hit_graph),
            "handlers": {name: graph_snapshot(g) for name, g in program.handlers.items()}}


def graph_from_snapshot(data):
    g = Graph(tuple(data["params"]))
    g.roots = {k: int(v) for k, v in data["roots"].items()}
    g.nodes = {int(i): {"op": n["op"], "type": n["type"], "args": list(n["args"])}
               for i, n in sorted(data["nodes"].items(), key=lambda kv: int(kv[0]))}
    g.next_id = data["next_id"]
    return g


def program_from_snapshot(data):
    p = Program()
    p.hit_graph = graph_from_snapshot(data["hit"])
    p.handlers = {name: graph_from_snapshot(data["handlers"][name]) for name in HANDLERS}
    return p


def grade_c_source(candidate_source, oracle):
    run = run_sandboxed(candidate_source, C_HARNESS, oracle.all_cases, is_c=True,
                        header_source=oracle.header, pilot_count=len(oracle.pilot_cases))
    result = {
        "kind": "c", "compiled": run["compiled"], "compile_diagnostic": run["compile_diagnostic"],
        "run_returncode": run["run_returncode"], "run_timed_out": run["run_timed_out"],
        "runtime_error": run["runtime_error"], "total_cases": len(oracle.all_cases),
        "passed_cases": run["passed"], "failed_cases": len(oracle.all_cases) - run["passed"],
        "pilot_cases": len(oracle.pilot_cases), "pilot_passed": run["pilot_passed"],
        "held_out_cases": len(oracle.held_out),
        "held_out_passed": run["held_out_passed"],
        "first_counterexample": run["first_counterexample"],
        "evaluator_mismatches": None, "evaluator_generated_c_mismatches": None,
    }
    result["first_edit_correct"] = (result["compiled"] and result["run_returncode"] == 0
                                    and result["runtime_error"] is None
                                    and result["passed_cases"] == result["total_cases"])
    return result


def grade_graph_snapshot(snapshot, oracle):
    try:
        program = program_from_snapshot(snapshot)
    except Exception as exc:
        return {"kind": "graph", "compiled": False, "compile_diagnostic": "snapshot error: " + str(exc),
                "run_returncode": None, "run_timed_out": False, "runtime_error": None,
                "total_cases": len(oracle.all_cases), "passed_cases": 0,
                "failed_cases": len(oracle.all_cases), "pilot_cases": len(oracle.pilot_cases),
                "pilot_passed": 0, "held_out_cases": len(oracle.held_out),
                "held_out_passed": 0, "first_counterexample": None,
                "evaluator_mismatches": len(oracle.all_cases),
                "evaluator_generated_c_mismatches": None, "first_edit_correct": False}
    ev_results = []
    ev_mismatch = 0
    ev_first = None
    for state, action, want in oracle.all_cases:
        name, pointer, x, y = action
        try:
            got = program.step(name, state, pointer, x, y)
        except Exception as exc:
            got = (None, "evaluator error: " + str(exc))
        ev_results.append(got)
        if got != want:
            ev_mismatch += 1
            if ev_first is None:
                ev_first = {"state": state, "action": action,
                            "expected_state": want[0], "expected_event": want[1],
                            "actual_state": got[0], "actual_event": got[1]}
    run = run_sandboxed(program.emit_c(), GRAPH_HARNESS, oracle.all_cases, is_c=False,
                        pilot_count=len(oracle.pilot_cases))
    ev_c_mismatch = None
    if run.get("actual") is not None:
        actual = run.pop("actual")
        ev_c_mismatch = sum(1 for ev, got in zip(ev_results, actual) if ev != got)
    result = {
        "kind": "graph", "compiled": run["compiled"],
        "compile_diagnostic": run["compile_diagnostic"],
        "run_returncode": run["run_returncode"], "run_timed_out": run["run_timed_out"],
        "runtime_error": run["runtime_error"], "total_cases": len(oracle.all_cases),
        "passed_cases": run["passed"], "failed_cases": len(oracle.all_cases) - run["passed"],
        "pilot_cases": len(oracle.pilot_cases), "pilot_passed": run["pilot_passed"],
        "held_out_cases": len(oracle.held_out), "held_out_passed": run["held_out_passed"],
        "first_counterexample": run["first_counterexample"] or ev_first,
        "evaluator_mismatches": ev_mismatch,
        "evaluator_generated_c_mismatches": ev_c_mismatch,
        "evaluator_first_counterexample": ev_first,
    }
    result["first_edit_correct"] = (result["compiled"] and result["run_returncode"] == 0
                                    and result["runtime_error"] is None
                                    and ev_mismatch == 0
                                    and result["passed_cases"] == result["total_cases"])
    return result


def fixture_controls(reference_dir):
    """Offline self-test: authored controls + unchanged baseline through isolated grader."""
    oracle = Oracle(reference_dir)
    try:
        source = oracle.source
        c = old.CSession(source)
        q = c.dispatch({"method": "query", "function": "hmi_model_touch_up"})
        c.dispatch({"method": "edit", "function": q["function"], "revision": q["revision"],
                    "old": "\n    return -1;\n}",
                    "new": "\n    m->selected = HMI_SELECTION_NONE;\n    return -2;\n}"})
        c_result = grade_c_source(c.source, oracle)
        graph_program = Program()
        old.fixture_transaction(graph_program)
        graph_result = grade_graph_snapshot(program_snapshot(graph_program), oracle)
        semantic_program = Program()
        pilot.semantic_fixture(semantic_program)
        semantic_result = grade_graph_snapshot(program_snapshot(semantic_program), oracle)
        baseline_program = Program()
        baseline_result = grade_graph_snapshot(program_snapshot(baseline_program), oracle)
        return {"total_cases": len(oracle.all_cases),
                "pilot_cases": len(oracle.pilot_cases),
                "held_out_cases": len(oracle.held_out),
                "c": c_result, "graph": graph_result, "semantic": semantic_result,
                "baseline": baseline_result}
    finally:
        oracle.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-dir", type=pathlib.Path, required=True)
    parser.add_argument("--controls", action="store_true")
    args = parser.parse_args()
    if args.controls:
        print(json.dumps(fixture_controls(args.reference_dir), indent=2))


if __name__ == "__main__":
    main()
