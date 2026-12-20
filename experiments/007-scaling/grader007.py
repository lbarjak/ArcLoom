"""Experiment 007 task cases, C scope checks and isolated grading."""
import pathlib
import random
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "006-compact"))
sys.path.insert(0, str(HERE.parent / "005-comparison"))
import scaling
import sandbox_grader as sgrader

old = sgrader.old
FIELDS = sgrader.FIELDS
scaling_module = sgrader  # explicit alias for shared helpers

TASK_ALLOWED_HANDLERS = {"repeat": ("up",), "invalidate": ("down", "move")}
TASK_ALLOWED_C_FUNCTIONS = {
    "repeat": ("hmi_model_touch_up",),
    "invalidate": ("hmi_model_touch_down", "hmi_model_touch_move"),
}


def task_expected(oracle, task, state, action):
    if task == "repeat":
        return sgrader.changed_oracle(oracle.base, oracle.hit, state, action)
    if task != "invalidate":
        raise ValueError("unknown task")
    h, ptr, x, y = action
    out, event = oracle.base(h, state, ptr, x, y)
    if state["touch_active"] and (h == "down" or (h == "move" and ptr != state["pointer_id"])):
        out["selected"], event = -1, -2
    return out, event


def extra_cases(oracle, task):
    """Independent additional held-out traces beyond scaling.cases."""
    if task not in TASK_ALLOWED_HANDLERS:
        raise ValueError("unknown task")
    seen = set()

    def emit(state, action):
        want = task_expected(oracle, task, state, action)
        return (state, action, want)

    # Targeted multi-step traces (selection, second down, wrong-pointer move,
    # same-pointer move-out/back, cancel/resize/clear).
    geometries = ((100, 100), (1440, 2560), (33, 35), (200, 60))
    for w, h in geometries:
        ys = sorted(set((8, h // 3, h // 2, max(8, h - 8))))
        for y in ys:
            local = []

            def play(actions, initial=None):
                state = dict(initial or dict.fromkeys(FIELDS, 0))
                for action in actions:
                    row = emit(state, action)
                    local.append(row)
                    state = row[2][0]

            other_y = next((yy for yy in ys if yy != y), y)
            play([("init", 0, w, h), ("down", 0, 10, y), ("up", 0, 10, y),
                  ("down", 0, 10, y), ("up", 0, 10, y),
                  ("down", 0, 10, y), ("up", 0, 10, y),
                  ("down", 1, 10, y), ("down", 0, 10, y)])
            play([("init", 0, w, h), ("down", 0, 10, y), ("up", 0, 10, y),
                  ("down", 0, 10, y), ("move", 1, 10, y), ("up", 0, 10, y),
                  ("down", 0, 10, y), ("move", 0, 10, other_y),
                  ("move", 0, 10, y), ("up", 0, 10, y)])
            play([("init", 0, w, h), ("down", 0, 10, y), ("resize", 0, w, h),
                  ("up", 0, 10, y), ("down", 0, 10, y), ("touch_cancel", 1, 0, 0),
                  ("up", 0, 10, y), ("clear", 0, 0, 0),
                  ("down", 0, 10, y), ("cancel", 0, 0, 0)])
            for row in local:
                key = (tuple(sorted(row[0].items())), row[1])
                if key in seen:
                    continue
                seen.add(key)
                yield row

    # Deterministic random held-out traces over all handlers.
    rng = random.Random(88071)
    for _ in range(60):
        w, h = rng.choice(geometries)
        state = dict.fromkeys(FIELDS, 0)
        seq = [("init", 0, w, h)]
        for _ in range(rng.randint(10, 22)):
            name = rng.choice(tuple(sgrader.HANDLERS))
            pointer = rng.choice((-1, 0, 1, 2, 3))
            x = rng.choice((-10, 0, 8, 9, 10, w // 2, w - 1, w, 1440))
            y = rng.choice((-10, 0, 8, 9, h // 2, h - 1, h, 2560))
            seq.append((name, pointer, x, y))
        for action in seq:
            want = task_expected(oracle, task, state, action)
            key = (tuple(sorted(state.items())), action)
            if key not in seen:
                seen.add(key)
                yield state, action, want
            state = want[0]


def all_cases(oracle, task):
    scaling_rows = list(scaling.cases(oracle, task))
    extra_rows = list(extra_cases(oracle, task))
    return scaling_rows, extra_rows


def _function_spans(source, names):
    spans = {}
    for name in names:
        start, end = sgrader._scan_function_span(source, name)
        open_index = source.index("{", start)
        spans[name] = (start, open_index, end)
    return spans


def validate_c_scope_functions(original_source, edited_source, allowed_functions):
    """Only the named task handlers may change; everything else must be exact."""
    all_names = list(old.CSession.NAMES)
    allowed = set(allowed_functions)
    if not allowed <= set(all_names):
        raise ValueError("unknown allowed C function")
    original_spans = _function_spans(original_source, all_names)
    edited_spans = _function_spans(edited_source, all_names)
    for name, (o_start, o_open, o_end) in original_spans.items():
        e_start, e_open, e_end = edited_spans[name]
        # Signatures of all functions must stay exact.
        if original_source[o_start:o_open + 1] != edited_source[e_start:e_open + 1]:
            raise ValueError("function signature changed")
        if name not in allowed and original_source[o_start:o_end] != edited_source[e_start:e_end]:
            raise ValueError("edit changes code outside allowed functions")
    original_residual = original_source
    edited_residual = edited_source
    for name in sorted(allowed, key=lambda n: original_spans[n][0], reverse=True):
        o_start, _, o_end = original_spans[name]
        e_start, _, e_end = edited_spans[name]
        original_residual = original_residual[:o_start] + original_residual[o_end:]
        edited_residual = edited_residual[:e_start] + edited_residual[e_end:]
    if original_residual != edited_residual:
        raise ValueError("edit changes code outside allowed functions")
    for name in allowed:
        e_start, e_open, e_end = edited_spans[name]
        body = edited_source[e_open:e_end]
        if re.search(r"(?m)^\s*#", body):
            raise ValueError("preprocessor directive not allowed in scoped edit")
    return edited_source


def grade_c_task(candidate_source, task, oracle, scaling_count=None):
    scaling_rows, extra_rows = all_cases(oracle, task)
    if scaling_count is None:
        scaling_count = len(scaling_rows)
    rows = scaling_rows + extra_rows
    run = sgrader.run_sandboxed(candidate_source, sgrader.C_HARNESS, rows, is_c=True,
                                header_source=oracle.header, pilot_count=len(scaling_rows))
    result = {
        "kind": "c", "task": task, "compiled": run["compiled"],
        "compile_diagnostic": run["compile_diagnostic"],
        "run_returncode": run["run_returncode"], "run_timed_out": run["run_timed_out"],
        "runtime_error": run["runtime_error"], "total_cases": len(rows),
        "passed_cases": run["passed"], "failed_cases": len(rows) - run["passed"],
        "scaling_cases": len(scaling_rows), "scaling_passed": run["pilot_passed"],
        "extra_cases": len(extra_rows), "extra_passed": run["held_out_passed"],
        "first_counterexample": run["first_counterexample"],
        "evaluator_mismatches": None, "evaluator_generated_c_mismatches": None,
        "evaluator_first_counterexample": None,
    }
    result["first_edit_correct"] = (
        result["compiled"] and result["run_returncode"] == 0
        and result["runtime_error"] is None and result["passed_cases"] == result["total_cases"]
    )
    return result


def grade_guarded_task(snapshot, task, oracle):
    scaling_rows, extra_rows = all_cases(oracle, task)
    rows = scaling_rows + extra_rows
    try:
        program = sgrader.program_from_snapshot(snapshot)
    except Exception as exc:
        return {
            "kind": "guarded", "task": task, "compiled": False,
            "compile_diagnostic": "snapshot error: " + str(exc),
            "run_returncode": None, "run_timed_out": False, "runtime_error": None,
            "total_cases": len(rows), "passed_cases": 0, "failed_cases": len(rows),
            "scaling_cases": len(scaling_rows), "scaling_passed": 0,
            "extra_cases": len(extra_rows), "extra_passed": 0,
            "first_counterexample": None, "evaluator_mismatches": len(rows),
            "evaluator_generated_c_mismatches": None,
            "evaluator_first_counterexample": None, "first_edit_correct": False,
        }
    ev_results = []
    ev_mismatch = 0
    ev_first = None
    for state, action, want in rows:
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
    run = sgrader.run_sandboxed(program.emit_c(), sgrader.GRAPH_HARNESS, rows, is_c=False,
                                pilot_count=len(scaling_rows))
    ev_c_mismatch = None
    if run.get("actual") is not None:
        actual = run.pop("actual")
        ev_c_mismatch = sum(1 for ev, got in zip(ev_results, actual) if ev != got)
    result = {
        "kind": "guarded", "task": task, "compiled": run["compiled"],
        "compile_diagnostic": run["compile_diagnostic"],
        "run_returncode": run["run_returncode"], "run_timed_out": run["run_timed_out"],
        "runtime_error": run["runtime_error"], "total_cases": len(rows),
        "passed_cases": run["passed"], "failed_cases": len(rows) - run["passed"],
        "scaling_cases": len(scaling_rows), "scaling_passed": run["pilot_passed"],
        "extra_cases": len(extra_rows), "extra_passed": run["held_out_passed"],
        "first_counterexample": run["first_counterexample"] or ev_first,
        "evaluator_mismatches": ev_mismatch,
        "evaluator_generated_c_mismatches": ev_c_mismatch,
        "evaluator_first_counterexample": ev_first,
    }
    result["first_edit_correct"] = (
        result["compiled"] and result["run_returncode"] == 0
        and result["runtime_error"] is None and ev_mismatch == 0
        and result["passed_cases"] == result["total_cases"]
    )
    return result
