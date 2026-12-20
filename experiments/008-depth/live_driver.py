"""Experiment 008 live driver: dependency traversal at fixed workspace size.

Uses depth.schedule()/layout/Trial, the 007 isolated differential grader and an
independent 008 claim/ledger/run state. Never starts an earlier live driver.
"""
import argparse
import copy
import datetime
import hashlib
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "007-scaling"))
sys.path.insert(0, str(HERE.parent / "006-compact"))
sys.path.insert(0, str(HERE.parent / "005-comparison"))
import depth
import scaling
import grader007
import sandbox_grader as sgrader

old = sgrader.old
compact = sgrader.compact
Program = scaling.Program

ARMS = ("c", "guarded")
TASKS = ("repeat", "invalidate")
DEPTHS = (1, 2, 4, 8)
BLOCKS = 5
SEED = 80853
SYSTEM_MESSAGE = (
    "You modify a small HMI state-transition model using only the provided tools. "
    "Use strict JSON tool arguments and stop after your one final edit."
)
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash-1214"
DEFAULT_ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
PIN = "relace/prime"
EXPECTED_PROVIDER = "Relace"
EXPECTED_TIER = "priority"
MAX_CALLS_PER_TRIAL = 6
MAX_TOTAL_SUBMISSIONS = 480
MAX_TOKENS = 2048
TEMPERATURE = 0.0
REASONING_EFFORT = "low"
MAX_REQUEST_CONTEXT_BYTES = 24576
COMPLETION_SAFETY = 2
FEE_TAX_SAFETY = 2
BUDGET_USD = 1.0

BEHAVIOR = {
    "repeat": (
        "Behavior requirement for task repeat: On an eligible repeat release (an eligible release on the "
        "already selected control), clear the selection to -1 and emit event -2. On an eligible release on "
        "a different control, behavior is unchanged: select that control and emit its control value. On an "
        "ineligible release, behavior is unchanged: emit -1 and preserve baseline state behavior. Preserve "
        "all other behavior and the ABI."
    ),
    "invalidate": (
        "Behavior requirement for task invalidate: When a second down occurs during an active gesture, retain "
        "gesture cancellation, clear the selection to -1 and emit event -2 even if already unselected. When a "
        "move uses the wrong pointer during an active gesture, retain gesture cancellation, clear the selection "
        "to -1 and emit event -2 even if already unselected. Preserve all other behavior, including same-pointer "
        "move-out, and the ABI."
    ),
}


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def context_for(block, depth_value, arm):
    edges, targets = depth.layout(block)
    routing = edges.copy() if arm == "guarded" else depth.c_routes(edges)
    return {"target": targets[depth_value], "routing": routing}


def user_message(arm, task, context):
    routing_text = context["routing"] if arm == "c" else compact(context["routing"])
    syntax = ("Each `#define NAME VALUE` line maps NAME to the next name/VALUE in its chain"
              if arm == "c" else
              "Each routing-table object entry maps a NAME to the next name/VALUE in its chain")
    return (
        "Goal: implement one benchmark behavior change in a synthetic HMI workspace.\n"
        "Requested output: " + context["target"] + "\n"
        "Routing table:\n" + routing_text + "\n\n"
        "Routing meaning: " + syntax + ". Terminal values are the src0..src7 source keys. "
        "Choose the source module key and the handlers yourself from this routing table and the task.\n\n"
        + BEHAVIOR[task] + "\n\n"
        "Shared ABI and domain facts:\n"
        "- Handler vocabulary available for query/edit: down, move, up. Signatures: down(state,pointer_id,x,y), "
        "move(state,pointer_id,x,y), up(state,pointer_id,x,y).\n"
        "- State fields (all i32): width, height, selected, active_control, pointer_id, touch_active. "
        "Control values: -1 none, 0 red, 1 yellow, 2 green.\n"
        "- A handler returns an i32 event; preserve baseline selected/event behavior unless changed by the task.\n"
        "- Use the query tool for one handler per call, then make one final atomic edit transaction with the "
        "handlers you need. A trial stops at the first edit attempt or after six model calls. Queries and "
        "edits must use a source key from the routing table and handler names down/move/up; edits must use "
        "the revisions returned by queries. There is no filesystem access; use only tools."
    )


def c_tools():
    return [
        {"type": "function", "function": {
            "name": "query",
            "description": ("Read one handler of one source module. Supply a source key from the routing table "
                            "(terminal src0..src7 key) and a handler name from down/move/up."),
            "parameters": {"type": "object", "properties": {
                "key": {"type": "string"}, "handler": {"type": "string", "enum": ["down", "move", "up"]}},
                "required": ["key", "handler"], "additionalProperties": False}}},
        {"type": "function", "function": {
            "name": "edit",
            "description": ("Final atomic edit: apply scoped exact-substring edits inside C functions "
                            "hmi_model_touch_<handler> of the source module key and end the trial. edits maps "
                            "handler to {revision, old, new}. Use only handlers allowed by the task; revision must "
                            "come from a query of that handler/key; old must match exactly once inside that "
                            "function; new must be strict C17, contain no preprocessor directives, keep code only "
                            "inside the function, be at most 4096 characters, and preserve the ABI and all other "
                            "functions/behavior."),
            "parameters": {"type": "object", "properties": {
                "key": {"type": "string"},
                "edits": {"type": "object", "properties": {
                    h: {"type": "object", "properties": {
                        "revision": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}},
                        "required": ["revision", "old", "new"], "additionalProperties": False}
                    for h in ("down", "move", "up")}, "additionalProperties": False}},
                "required": ["key", "edits"], "additionalProperties": False}}},
    ]


def guarded_tools():
    return [
        {"type": "function", "function": {
            "name": "query",
            "description": ("Read one handler of one source module as shared definitions with view-local names. "
                            "Supply a source key from the routing table (terminal src0..src7 key) and a handler "
                            "name from down/move/up."),
            "parameters": {"type": "object", "properties": {
                "key": {"type": "string"}, "handler": {"type": "string", "enum": ["down", "move", "up"]}},
                "required": ["key", "handler"], "additionalProperties": False}}},
        {"type": "function", "function": {
            "name": "edit",
            "description": ("Final atomic edit: apply one conditional override per edited handler and end the "
                            "trial. edits maps handler to {revision, when, assign}. `when` is a guard expression "
                            "using view-local predicate names from the latest query of that handler or boolean "
                            "operators [\"and\",A,B], [\"or\",A,B], [\"not\",A] nested to depth 4. When true, each "
                            "assign root gets its literal, otherwise the old output is retained. assign may contain "
                            "only selected and/or event; literal domains: selected in [-1,0,1,2], event in "
                            "[-2,-1,0,1,2]. Use only handlers allowed by the task and revisions returned by queries."),
            "parameters": {"type": "object", "properties": {
                "key": {"type": "string"},
                "edits": {"type": "object", "properties": {
                    h: {"type": "object", "properties": {
                        "revision": {"type": "string"}, "when": {},
                        "assign": {"type": "object", "properties": {
                            "selected": {"type": "integer", "minimum": -1, "maximum": 2},
                            "event": {"type": "integer", "minimum": -2, "maximum": 2}},
                            "additionalProperties": False}},
                        "required": ["revision", "when", "assign"], "additionalProperties": False}
                    for h in ("down", "move", "up")}, "additionalProperties": False}},
                "required": ["key", "edits"], "additionalProperties": False}}},
    ]


def tools_for(arm):
    return {"c": c_tools, "guarded": guarded_tools}[arm]()


def _require_keys(obj, required, optional=()):
    if type(obj) is not dict:
        raise ValueError("arguments must be an object")
    keys = set(obj)
    if not set(required) <= keys or not keys <= set(required) | set(optional):
        raise ValueError("unexpected or missing arguments")


def _strict_json(text):
    def no_dups(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise ValueError("duplicate JSON key")
            out[k] = v
        return out
    return json.loads(text, object_pairs_hook=no_dups)


def new_trial_state(arm, source, block, depth_value, task):
    trial = depth.Trial(source, block, depth_value, arm)
    correct_source = depth.resolve(trial.edges, trial.sink)[0]
    return {
        "trial": trial, "arm": arm, "task": task, "block": block, "depth": depth_value,
        "correct_source": correct_source,
        "allowed_handlers": set(grader007.TASK_ALLOWED_HANDLERS[task]),
        "allowed_c_functions": list(grader007.TASK_ALLOWED_C_FUNCTIONS[task]),
        "edit": None, "candidate": None, "closed": False, "query_log": [],
        "wrong_target": False, "correct_target": None, "other_modules_unchanged": True,
    }


def dispatch_tool(arm, state, name, args):
    trial = state["trial"]
    ws = trial.ws
    if name == "query":
        _require_keys(args, ("key", "handler"))
        key, handler = args["key"], args["handler"]
        if not isinstance(key, str) or handler not in ("down", "move", "up"):
            raise ValueError("invalid query arguments")
        record = {"key": key, "handler": handler,
                  "key_matches_source": key == state["correct_source"]}
        state["query_log"].append(record)
        if state["closed"] or trial.closed:
            raise ValueError("trial closed")
        if key not in ws.modules:
            raise ValueError("unknown module key")
        return trial.query(key, handler)
    if name != "edit":
        raise ValueError("unknown tool")
    _require_keys(args, ("key", "edits"))
    key, edits = args["key"], args["edits"]
    if not isinstance(key, str) or key not in ws.modules:
        raise ValueError("unknown module key")
    if state["closed"] or trial.closed:
        raise ValueError("trial closed")
    if type(edits) is not dict or not edits or len(edits) > 3:
        raise ValueError("bad edit set")
    if not set(edits) <= state["allowed_handlers"]:
        raise ValueError("out-of-scope handler edit")
    for handler, edit in edits.items():
        if arm == "c":
            _require_keys(edit, ("revision", "old", "new"))
            if not all(isinstance(edit[k], str) for k in ("revision", "old", "new")):
                raise ValueError("invalid edit field type")
            if not edit["old"] or len(edit["new"]) > 4096:
                raise ValueError("invalid edit strings")
        else:
            _require_keys(edit, ("revision", "when", "assign"))
            if not isinstance(edit["revision"], str):
                raise ValueError("invalid revision type")
    # Reject stale/missing revisions before any commit.
    for handler, edit in edits.items():
        rev = ws.queries.get((key, handler))
        if not rev or edit["revision"] != rev:
            raise ValueError("missing or stale query")
    before_queries = dict(ws.queries)
    before_others = {k: id(v) for k, v in ws.modules.items() if k != key}
    if arm == "c":
        before_source = ws.modules[key].source
        temp = old.CSession(before_source)
        try:
            for handler, edit in edits.items():
                temp.dispatch({"method": "edit", "function": "hmi_model_touch_" + handler,
                               "revision": edit["revision"], "old": edit["old"], "new": edit["new"]})
            grader007.validate_c_scope_functions(before_source, temp.source, state["allowed_c_functions"])
        except Exception:
            ws.queries = before_queries
            raise
    try:
        trial.edit(key, edits)
    except Exception:
        ws.queries = before_queries
        raise
    state["other_modules_unchanged"] = all(id(ws.modules[k]) == ident for k, ident in before_others.items())
    state["correct_target"] = trial.correct_target()
    state["wrong_target"] = not state["correct_target"]
    if state["correct_target"]:
        state["candidate"] = (ws.modules[key].source if arm == "c"
                              else sgrader.program_snapshot(ws.modules[key]))
    state["edit_info"] = {
        "key": key, "handlers": sorted(edits.keys()),
        "correct_target": state["correct_target"], "wrong_target": state["wrong_target"],
        "other_modules_unchanged": state["other_modules_unchanged"],
    }
    return {"edited_handlers": sorted(edits.keys())}


def execute_tool(arm, state, name, args_obj):
    is_edit = (name == "edit")
    if is_edit:
        state["edit"] = {"attempted": True, "accepted": False, "error": None}
    try:
        result = dispatch_tool(arm, state, name, args_obj)
        if is_edit:
            state["edit"]["accepted"] = True
            state["edit"].update(state.get("edit_info") or {})
        return {"ok": True, "result": result}
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        error = str(exc)[:500]
        if is_edit:
            state["edit"]["error"] = error
            state["correct_target"] = False
        return {"ok": False, "error": error}
    finally:
        if is_edit:
            state["closed"] = True


def sanitize_args(name, raw_args):
    try:
        args = _strict_json(raw_args)
    except Exception:
        return {"parse_error": True, "arguments_sha256": sha256_text(raw_args)}
    if name == "edit" and isinstance(args, dict):
        edits = args.get("edits")
        sanitized_edits = {}
        if isinstance(edits, dict):
            for h, e in edits.items():
                if isinstance(e, dict) and "old" in e:
                    old_text = e.get("old", "")
                    sanitized_edits[h] = {
                        "revision": e.get("revision"),
                        "old_bytes": len(old_text.encode("utf-8")) if isinstance(old_text, str) else None,
                        "old_sha256": sha256_text(old_text) if isinstance(old_text, str) else None,
                        "new": e.get("new"),
                    }
                else:
                    sanitized_edits[h] = {"revision": e.get("revision"), "when": e.get("when"),
                                          "assign": e.get("assign")}
        return {"key": args.get("key"), "edits": sanitized_edits}
    return args


def sanitize_result(result):
    if not isinstance(result, dict) or not result.get("ok", False):
        return result
    body = compact(result)
    return {"ok": True, "result_bytes": len(body.encode("utf-8")),
            "result_sha256": sha256_text(body)}


def durable_write_json(path, obj):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        f.write(json.dumps(obj, indent=2) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def append_ledger(path, entry):
    path = pathlib.Path(path)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, separators=(",", ":")) + "\n")
        f.flush()
        os.fsync(f.fileno())


def fetch_endpoint_snapshot(meta_path, model_id):
    meta = json.loads(pathlib.Path(meta_path).read_text(encoding="utf-8"))
    data = meta.get("data", meta)
    if data.get("id") != model_id:
        raise ValueError("endpoint metadata model mismatch")
    endpoints = data.get("endpoints")
    if not isinstance(endpoints, list):
        raise ValueError("endpoint metadata missing endpoints")
    matches = [e for e in endpoints if e.get("tag") == PIN]
    if len(matches) != 1:
        raise ValueError("expected exactly one pinned endpoint")
    endpoint = matches[0]
    if (endpoint.get("provider_name") != EXPECTED_PROVIDER
            or endpoint.get("service_tier") != EXPECTED_TIER or endpoint.get("status") != 0):
        raise ValueError("pinned endpoint state mismatch")
    params = set(endpoint.get("supported_parameters", []))
    required = {"tools", "tool_choice", "max_tokens", "temperature", "reasoning", "reasoning_effort"}
    if not required <= params:
        raise ValueError("pinned endpoint lacks required parameters")
    if (endpoint.get("supports_tool_choice") or {}).get("required") is not True:
        raise ValueError("pinned endpoint lacks required tool_choice support")
    return {
        "endpoint_count": len(endpoints), "provider_name": endpoint["provider_name"],
        "tag": endpoint["tag"], "service_tier": endpoint["service_tier"],
        "pricing_prompt_per_token": float(endpoint["pricing"]["prompt"]),
        "pricing_completion_per_token": float(endpoint["pricing"]["completion"]),
        "pricing_cache_read_per_token": float(endpoint["pricing"].get("input_cache_read", 0)),
        "max_completion_tokens": endpoint.get("max_completion_tokens"),
        "context_length": endpoint.get("context_length"), "status": endpoint.get("status"),
        "supported_parameters": sorted(params),
    }


def call_bound(settings):
    core = (settings["max_request_context_bytes"] * settings["prompt_price_per_token"]
            + settings["completion_safety_factor"] * settings["max_tokens"]
            * settings["completion_price_per_token"])
    return settings["fee_tax_safety_factor"] * core


def build_settings(endpoint_snapshot):
    settings = {
        "endpoint": DEFAULT_ENDPOINT, "model": DEFAULT_MODEL,
        "provider_routing": {"order": [PIN], "allow_fallbacks": False},
        "pinned_endpoint_slug": PIN, "expected_provider": EXPECTED_PROVIDER,
        "expected_service_tier": EXPECTED_TIER, "system_message": SYSTEM_MESSAGE,
        "temperature": TEMPERATURE, "reasoning_effort": REASONING_EFFORT,
        "max_tokens": MAX_TOKENS, "stream": False, "tool_choice": "required",
        "parallel_tool_calls": False, "max_calls_per_trial": MAX_CALLS_PER_TRIAL,
        "max_total_submissions": MAX_TOTAL_SUBMISSIONS,
        "max_request_context_bytes": MAX_REQUEST_CONTEXT_BYTES, "budget_usd": BUDGET_USD,
        "prompt_price_per_token": endpoint_snapshot["pricing_prompt_per_token"],
        "completion_price_per_token": endpoint_snapshot["pricing_completion_per_token"],
        "completion_safety_factor": COMPLETION_SAFETY, "fee_tax_safety_factor": FEE_TAX_SAFETY,
        "child_tokens_policy": "no truncation; context-cap trial failure without another call",
    }
    bound = call_bound(settings)
    settings["conservative_per_call_bound_usd"] = round(bound, 10)
    settings["conservative_all_480_calls_bound_usd"] = round(bound * MAX_TOTAL_SUBMISSIONS, 10)
    if settings["conservative_all_480_calls_bound_usd"] > BUDGET_USD:
        raise ValueError("conservative budget bound exceeds approved cap")
    return settings


def build_schedule():
    raw = list(depth.schedule())
    if len(raw) != 80 or len(set(raw)) != 80:
        raise ValueError("unexpected schedule")
    rows = []
    for index, (block, depth_value, task, arm) in enumerate(raw, 1):
        context = context_for(block, depth_value, arm)
        msg = user_message(arm, task, context)
        rows.append({
            "trial": index, "trial_id": f"trial-{index:03d}", "block": block,
            "depth": depth_value, "task": task, "arm": arm,
            "target": context["target"], "context_sha256": sha256_text(compact(context)),
            "user_message_sha256": sha256_text(msg),
        })
    return rows


def preflight_controls(reference_dir):
    oracle = sgrader.Oracle(reference_dir)
    try:
        out = {"tasks": {}, "controls": {}, "layouts": {}, "routing_assertions": 0}
        for task in TASKS:
            scaling_rows, extra_rows = grader007.all_cases(oracle, task)
            base = Program()
            scaling_misses = sum(base.step(a[0], s, *a[1:]) != w for s, a, w in scaling_rows)
            extra_misses = sum(base.step(a[0], s, *a[1:]) != w for s, a, w in extra_rows)
            out["tasks"][task] = {
                "scaling_cases": len(scaling_rows), "scaling_baseline_differences": scaling_misses,
                "extra_cases": len(extra_rows), "extra_baseline_differences": extra_misses,
                "total_cases": len(scaling_rows) + len(extra_rows),
            }
        import tempfile
        with tempfile.TemporaryDirectory(prefix="arcloom008-routes-") as tmp:
            for block in range(BLOCKS):
                depth.verify_routes(block, pathlib.Path(tmp))
            out["routing_assertions"] = 40
        for block in range(BLOCKS):
            edges, targets = depth.layout(block)
            path_lengths = sorted(depth.resolve(edges, sink)[1] for sink in targets.values())
            all_path_lengths = sorted(depth.resolve(edges, f"out{i}")[1] for i in range(8))
            terminals = sorted(depth.resolve(edges, f"out{i}")[0] for i in range(8))
            out["layouts"][str(block)] = {
                "edges": len(edges), "targets": len(targets), "path_lengths": path_lengths,
                "all_path_lengths": all_path_lengths, "terminal_keys": len(set(terminals)),
            }
            if (len(edges) != 38 or len(targets) != 4 or path_lengths != [1, 2, 4, 8]
                    or all_path_lengths != [1, 1, 2, 2, 4, 4, 8, 8]
                    or len(set(terminals)) != 8):
                raise ValueError("layout preflight mismatch")
        for task in TASKS:
            for arm in ARMS:
                trial = depth.Trial(oracle.source, 0, 1, arm)
                key = depth.resolve(trial.edges, trial.sink)[0]
                before = trial.ws.modules.copy()
                fixture = trial.ws
                fixture.catalog = [("panel00", key)]
                module = scaling.fixture(fixture, task)
                if not all(before[k] is trial.ws.modules[k] for k in before if k != key):
                    raise ValueError("unedited module changed in control fixture")
                if arm == "c":
                    result = grader007.grade_c_task(module.source, task, oracle)
                else:
                    result = grader007.grade_guarded_task(sgrader.program_snapshot(module), task, oracle)
                out["controls"][task + "-" + arm] = {
                    "first_edit_correct": result["first_edit_correct"],
                    "passed_cases": result["passed_cases"], "total_cases": result["total_cases"],
                    "evaluator_mismatches": result["evaluator_mismatches"],
                    "evaluator_generated_c_mismatches": result["evaluator_generated_c_mismatches"],
                }
        return out
    finally:
        oracle.close()


def aggregate_usage(calls):
    field_map = {
        "prompt_tokens": ("usage", "prompt_tokens"),
        "completion_tokens": ("usage", "completion_tokens"),
        "total_tokens": ("usage", "total_tokens"),
        "reasoning_tokens": ("completion_tokens_details", "reasoning_tokens"),
        "cached_tokens": ("prompt_tokens_details", "cached_tokens"),
        "reported_cost_usd": ("usage", "cost"),
    }
    totals = {}
    missing = []
    for out_key, (where, key) in field_map.items():
        values = []
        complete = True
        for call in calls:
            usage = (call.get("response") or {}).get("usage")
            if not isinstance(usage, dict):
                complete = False
                break
            if where == "usage":
                value = usage.get(key)
            else:
                detail = usage.get(where)
                value = detail.get(key) if isinstance(detail, dict) else None
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                complete = False
                break
            values.append(value)
        if not calls:
            totals[out_key] = 0 if out_key != "reported_cost_usd" else 0.0
        elif complete:
            totals[out_key] = round(sum(values), 9) if out_key == "reported_cost_usd" else sum(values)
        else:
            totals[out_key] = None
            missing.append(out_key)
    totals["missing_fields"] = missing
    totals["calls"] = len(calls)
    return totals


def trial_totals(calls):
    return {
        "all_turns": aggregate_usage(calls),
        "query_turns": aggregate_usage([c for c in calls if not c.get("is_edit_turn")]),
        "edit_turn": aggregate_usage([c for c in calls if c.get("is_edit_turn")]),
        "tool_argument_bytes": sum(c.get("tool_argument_bytes", 0) for c in calls),
        "edit_argument_bytes": sum(c.get("tool_argument_bytes", 0) for c in calls if c.get("is_edit_turn")),
    }


def preregister(args):
    endpoint = fetch_endpoint_snapshot(args.endpoint_meta, DEFAULT_MODEL)
    settings = build_settings(endpoint)
    schedule = build_schedule()
    prompts = {
        "system_message": SYSTEM_MESSAGE,
        "system_sha256": sha256_text(SYSTEM_MESSAGE),
        "tools": {},
        "user_messages": {},
    }
    for arm in ARMS:
        tools = tools_for(arm)
        prompts["tools"][arm] = {
            "sha256": sha256_text(json.dumps(tools, sort_keys=True, separators=(",", ":"))),
            "names": [t["function"]["name"] for t in tools],
        }
    for row in schedule:
        context = context_for(row["block"], row["depth"], row["arm"])
        prompts["user_messages"][row["trial_id"]] = user_message(row["arm"], row["task"], context)
        if sha256_text(prompts["user_messages"][row["trial_id"]]) != row["user_message_sha256"]:
            raise ValueError("prompt hash mismatch")
    controls = preflight_controls(args.reference_dir)
    expected = {("repeat", 5769, 28), ("invalidate", 6317, 245)}
    for task, count, misses in expected:
        if (controls["tasks"][task]["scaling_cases"] != count
                or controls["tasks"][task]["scaling_baseline_differences"] != misses):
            raise ValueError("offline preflight mismatch for " + task)
    for key, value in controls["controls"].items():
        if not value["first_edit_correct"]:
            raise ValueError("authored control failed isolated grading: " + key)
    artifact_paths = {
        "experiments/008-depth/live_driver.py": HERE / "live_driver.py",
        "experiments/008-depth/test_live.py": HERE / "test_live.py",
        "experiments/008-depth/depth.py": HERE / "depth.py",
        "experiments/007-scaling/grader007.py": HERE.parent / "007-scaling" / "grader007.py",
        "experiments/007-scaling/scaling.py": HERE.parent / "007-scaling" / "scaling.py",
        "experiments/006-compact/guarded.py": HERE.parent / "006-compact" / "guarded.py",
        "experiments/005-comparison/sandbox_grader.py": HERE.parent / "005-comparison" / "sandbox_grader.py",
        "experiments/005-comparison/pilot.py": HERE.parent / "005-comparison" / "pilot.py",
    }
    artifacts = {rel: sha256_file(path) for rel, path in artifact_paths.items() if path.exists()}
    prereg = {
        "schema": "arcloom-experiment-008-live-preregistration-v1",
        "created_at": utc_now(), "branch": "experiment/008-depth",
        "reference_blobs": dict(old.EXPECTED),
        "endpoint_snapshot": endpoint, "settings": settings,
        "schedule_seed": SEED, "schedule_source": "depth.schedule()",
        "schedule": schedule, "prompts": prompts, "artifacts": artifacts,
        "isolation_preflight": controls,
    }
    identity = json.dumps({k: prereg[k] for k in ("settings", "schedule", "prompts")}, sort_keys=True)
    prereg["run_id"] = sha256_text(identity)[:16]
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite {args.out}")
    durable_write_json(args.out, prereg)
    print(json.dumps({
        "run_id": prereg["run_id"], "schedule_seed": SEED, "trials": len(schedule),
        "per_call_bound_usd": settings["conservative_per_call_bound_usd"],
        "all_480_calls_bound_usd": settings["conservative_all_480_calls_bound_usd"],
        "tasks": controls["tasks"], "routing_assertions": controls["routing_assertions"],
    }, indent=2))
    print(f"wrote {args.out}")


def execute_run(prereg, reference_dir, private_dir, sanitized_out, key, timeout=180.0, opener=None):
    if not key:
        raise ValueError("OPENROUTER_API_KEY is not set")
    opener = opener or urllib.request.urlopen
    private_dir = pathlib.Path(private_dir)
    sanitized_out = pathlib.Path(sanitized_out)
    if private_dir.exists() and any(private_dir.iterdir()):
        raise FileExistsError(f"private run directory is not empty: {private_dir}")
    if sanitized_out.exists():
        raise FileExistsError(f"refusing to overwrite {sanitized_out}")
    for rel, expected in prereg.get("artifacts", {}).items():
        path = REPO / rel
        if not path.exists() or sha256_file(path) != expected:
            raise ValueError("pre-registered artifact hash mismatch: " + rel)
    reference_dir = pathlib.Path(reference_dir)
    original_source, original_header = (old.blob(reference_dir / n) for n in ("hmi_model.c", "hmi_model.h"))
    private_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    durable_write_json(private_dir / "claim.json", {
        "experiment": "008-depth", "run_id": prereg["run_id"], "started_at": utc_now(),
        "status": "claimed", "prereg_sha256": sha256_text(json.dumps(prereg, sort_keys=True)),
    })
    ledger = private_dir / "ledger.jsonl"
    commit_ledger = lambda entry: append_ledger(ledger, entry)

    settings = prereg["settings"]
    schedule = prereg["schedule"]
    bound_per_call = call_bound(settings)
    results = {
        "schema": "arcloom-experiment-008-live-results-v1",
        "experiment": "008-depth", "run_id": prereg["run_id"],
        "schedule_seed": prereg["schedule_seed"], "started_at": utc_now(), "completed_at": None,
        "settings": settings, "endpoint_snapshot": prereg["endpoint_snapshot"],
        "prompts": prereg["prompts"], "schedule": schedule,
        "conservative_total_bound_usd": settings["conservative_all_480_calls_bound_usd"],
        "conservative_spent_bound_usd": 0.0, "reported_spent_usd": 0.0,
        "attempted_submissions": 0, "aborted": False, "abort_reason": None, "trials": [],
    }
    for row in schedule:
        results["trials"].append({
            "trial": row["trial"], "trial_id": row["trial_id"], "block": row["block"],
            "depth": row["depth"], "task": row["task"], "arm": row["arm"],
            "status": "unattempted", "calls_used": 0, "attempted_submissions": 0,
            "edit": None, "wrong_target": False, "correct_target": None,
            "first_query_source_correct": None, "query_count": 0, "wrong_query_count": 0,
            "other_modules_unchanged": None, "calls": [], "totals": trial_totals([]),
            "reason": None, "grader": None,
        })
    durable_write_json(sanitized_out, results)

    attempts = 0
    spent_bound = 0.0
    spent_reported = 0.0

    def abort(reason):
        results["aborted"] = True
        results["abort_reason"] = reason
        for trial in results["trials"]:
            if trial["status"] == "unattempted":
                trial["reason"] = "aborted: " + reason
        durable_write_json(sanitized_out, results)

    for row, trial_result in zip(schedule, results["trials"]):
        if results["aborted"]:
            break
        arm = row["arm"]
        state = new_trial_state(arm, original_source, row["block"], row["depth"], row["task"])
        context = state["trial"].context()
        if sha256_text(compact(context)) != row["context_sha256"]:
            abort("pre-registered context hash mismatch")
            break
        user_msg = user_message(arm, row["task"], context)
        if sha256_text(user_msg) != row["user_message_sha256"]:
            abort("pre-registered prompt hash mismatch")
            break
        tools = tools_for(arm)
        if sha256_text(json.dumps(tools, sort_keys=True, separators=(",", ":"))) != prereg["prompts"]["tools"][arm]["sha256"]:
            abort("pre-registered tool schema hash mismatch")
            break
        messages = [{"role": "system", "content": settings["system_message"]},
                    {"role": "user", "content": user_msg}]
        trial_result["status"] = "in_progress"
        for step in range(1, settings["max_calls_per_trial"] + 1):
            body = {
                "model": settings["model"], "messages": messages, "tools": tools,
                "tool_choice": settings["tool_choice"],
                "parallel_tool_calls": settings["parallel_tool_calls"],
                "max_tokens": settings["max_tokens"], "temperature": settings["temperature"],
                "reasoning": {"effort": settings["reasoning_effort"]}, "stream": False,
                "provider": settings["provider_routing"],
            }
            payload = json.dumps(body, separators=(",", ":")).encode("utf-8")
            if len(payload) > settings["max_request_context_bytes"]:
                trial_result["status"] = "context_cap_exceeded"
                trial_result["reason"] = "request context exceeded pre-registered byte bound"
                break
            if attempts >= settings["max_total_submissions"]:
                abort("maximum 480 billable submissions reached")
                break
            if spent_bound + bound_per_call > settings["budget_usd"]:
                abort("conservative budget check would exceed USD budget")
                break
            request_sha = hashlib.sha256(payload).hexdigest()
            attempt_number = attempts + 1
            started_at = utc_now()
            commit_ledger({"ts": started_at, "phase": "before_submit", "experiment": "008-depth",
                           "run_id": prereg["run_id"], "trial": row["trial"],
                           "trial_id": row["trial_id"], "block": row["block"],
                           "depth": row["depth"], "task": row["task"], "arm": arm, "step": step,
                           "attempt": attempt_number, "request_sha256": request_sha,
                           "request_bytes": len(payload), "call_bound_usd": round(bound_per_call, 10),
                           "cumulative_bound_before_usd": round(spent_bound, 10),
                           "cumulative_bound_after_usd": round(spent_bound + bound_per_call, 10)})
            req = urllib.request.Request(settings["endpoint"], data=payload, method="POST",
                                         headers={"Authorization": "Bearer " + key,
                                                  "Content-Type": "application/json",
                                                  "Accept": "application/json"})
            attempts += 1
            trial_result["attempted_submissions"] += 1
            results["attempted_submissions"] += 1
            t0 = time.monotonic()
            http_status = None
            raw = None
            error = None
            try:
                with opener(req, timeout=timeout) as resp:
                    http_status = resp.status
                    raw = resp.read()
            except urllib.error.HTTPError as exc:
                http_status = exc.code
                try:
                    raw = exc.read()
                except Exception:
                    raw = None
                error = "HTTPError"
            except Exception as exc:
                error = type(exc).__name__ + ": " + str(exc)
            latency = round(time.monotonic() - t0, 3)
            envelope = None
            if raw:
                env_path = private_dir / f"trial-{row['trial']:03d}-step-{step:02d}.response.bin"
                env_path.write_bytes(raw)
                try:
                    envelope = json.loads(raw.decode("utf-8"))
                except Exception:
                    envelope = None
                if not isinstance(envelope, dict):
                    envelope = None
            if envelope and isinstance(envelope.get("error"), dict):
                error = "provider_error: " + str(envelope["error"].get("message", "unknown"))
            if error is None and envelope is None:
                error = "invalid JSON response"
            provider = envelope.get("provider") if isinstance(envelope, dict) else None
            model = envelope.get("model") if isinstance(envelope, dict) else None
            tier = envelope.get("service_tier") if isinstance(envelope, dict) else None
            identity_ok = (error is None and http_status == 200 and model == settings["model"]
                           and provider == settings["expected_provider"]
                           and tier == settings["expected_service_tier"])
            if error is None and not identity_ok:
                error = "identity/routing verification failed"
            usage = envelope.get("usage") if isinstance(envelope, dict) else None
            cost = None
            if isinstance(usage, dict) and isinstance(usage.get("cost"), (int, float)):
                cost = float(usage["cost"])
                spent_reported += cost
            spent_bound += bound_per_call
            results["conservative_spent_bound_usd"] = round(spent_bound, 10)
            results["reported_spent_usd"] = round(spent_reported, 10)
            choice = {}
            if isinstance(envelope, dict):
                choices = envelope.get("choices")
                if isinstance(choices, list) and choices:
                    choice = choices[0] if isinstance(choices[0], dict) else {}
            message = choice.get("message") if isinstance(choice.get("message"), dict) else {}
            content = message.get("content")
            if content is not None and not isinstance(content, str):
                content = json.dumps(content, ensure_ascii=True)
            tool_calls = message.get("tool_calls") if isinstance(message.get("tool_calls"), list) else []
            raw_finish = choice.get("finish_reason")
            response_summary = {
                "provider": provider, "model": model, "service_tier": tier,
                "finish_reason": raw_finish,
                "native_finish_reason": choice.get("native_finish_reason"),
                "usage": usage, "reported_cost_usd": cost, "content": content,
                "content_bytes": len((content or "").encode("utf-8")),
                "reasoning_present": bool(message.get("reasoning")),
            }
            commit_ledger({"ts": utc_now(), "phase": "after_response", "experiment": "008-depth",
                           "run_id": prereg["run_id"], "trial": row["trial"],
                           "trial_id": row["trial_id"], "block": row["block"],
                           "depth": row["depth"], "task": row["task"], "arm": arm,
                           "step": step, "attempt": attempt_number, "http_status": http_status,
                           "error": error, "identity_ok": identity_ok, "provider": provider,
                           "model": model, "service_tier": tier, "latency_seconds": latency,
                           "finish_reason": raw_finish, "usage": usage, "reported_cost_usd": cost,
                           "response_file": f"trial-{row['trial']:03d}-step-{step:02d}.response.bin",
                           "cumulative_bound_usd": round(spent_bound, 10)})
            if not identity_ok:
                trial_result["calls"].append({
                    "step": step, "attempt": attempt_number, "started_at": started_at,
                    "latency_seconds": latency, "http_status": http_status, "error": error,
                    "response": response_summary, "tool_calls": [], "tool_results": [],
                    "is_edit_turn": False, "tool_argument_bytes": 0,
                })
                trial_result["calls_used"] = step
                trial_result["status"] = "failed"
                trial_result["reason"] = error
                trial_result["totals"] = trial_totals(trial_result["calls"])
                durable_write_json(sanitized_out, results)
                abort(error or "identity/routing verification failed")
                break
            sanitized_calls = []
            sanitized_results = []
            assistant_tool_calls = []
            for tc in tool_calls:
                tc_id = tc.get("id") if isinstance(tc, dict) else None
                fn = tc.get("function") if isinstance(tc, dict) and isinstance(tc.get("function"), dict) else {}
                name, raw_args = fn.get("name"), fn.get("arguments")
                if isinstance(name, str) and isinstance(raw_args, str) and isinstance(tc_id, str):
                    assistant_tool_calls.append({"id": tc_id, "type": "function",
                                                 "function": {"name": name, "arguments": raw_args}})
            if tool_calls:
                assistant_message = {"role": "assistant", "content": content if content is not None else None}
                if assistant_tool_calls:
                    assistant_message["tool_calls"] = assistant_tool_calls
                messages.append(assistant_message)
            else:
                messages.append({"role": "assistant", "content": content or ""})
            edit_hit = False
            tool_argument_bytes = 0
            is_edit_turn = any(isinstance(tc, dict) and isinstance(tc.get("function"), dict)
                               and tc["function"].get("name") == "edit" for tc in tool_calls)
            for tc in tool_calls:
                tc_id = tc.get("id") if isinstance(tc, dict) else None
                fn = tc.get("function") if isinstance(tc, dict) and isinstance(tc.get("function"), dict) else {}
                name, raw_args = fn.get("name"), fn.get("arguments")
                if not isinstance(name, str) or not isinstance(raw_args, str) or not isinstance(tc_id, str):
                    sanitized_calls.append({"malformed": True, "name": name, "arguments_bytes": 0})
                    sanitized_results.append({"ok": False, "error": "malformed tool call"})
                    continue
                arg_bytes = len(raw_args.encode("utf-8"))
                tool_argument_bytes += arg_bytes
                sanitized_calls.append({"name": name, "arguments": sanitize_args(name, raw_args),
                                        "arguments_bytes": arg_bytes})
                try:
                    args_obj = _strict_json(raw_args)
                except Exception:
                    args_obj = None
                    result = {"ok": False, "error": "malformed JSON arguments"}
                else:
                    if not isinstance(args_obj, dict):
                        result = {"ok": False, "error": "arguments must be a JSON object"}
                    else:
                        result = execute_tool(arm, state, name, args_obj)
                sanitized_results.append(sanitize_result(result))
                messages.append({"role": "tool", "tool_call_id": tc_id, "content": compact(result)})
                if name == "edit":
                    trial_result["edit"] = {
                        "attempted": True,
                        "accepted": state["edit"]["accepted"] if state["edit"] else False,
                        "error": state["edit"]["error"] if state["edit"] else result.get("error"),
                        "arguments": sanitize_args(name, raw_args),
                        "correct_target": state.get("correct_target"),
                        "wrong_target": state.get("wrong_target"),
                        "other_modules_unchanged": state.get("other_modules_unchanged"),
                        "handlers": state["edit"].get("handlers") if state["edit"] else None,
                    }
                    trial_result["wrong_target"] = bool(state.get("wrong_target"))
                    trial_result["correct_target"] = state.get("correct_target")
                    trial_result["other_modules_unchanged"] = state.get("other_modules_unchanged")
                    edit_hit = True
                    break
            queries = state["query_log"]
            trial_result["query_count"] = len(queries)
            trial_result["wrong_query_count"] = sum(1 for q in queries if not q["key_matches_source"])
            trial_result["first_query_source_correct"] = (queries[0]["key_matches_source"] if queries else None)
            step_record = {
                "step": step, "attempt": attempt_number, "started_at": started_at,
                "latency_seconds": latency, "http_status": http_status, "error": None,
                "request_sha256": request_sha, "request_bytes": len(payload),
                "call_bound_usd": round(bound_per_call, 10), "is_edit_turn": is_edit_turn,
                "tool_argument_bytes": tool_argument_bytes, "response": response_summary,
                "tool_calls": sanitized_calls, "tool_results": sanitized_results,
            }
            trial_result["calls"].append(step_record)
            trial_result["calls_used"] = step
            trial_result["totals"] = trial_totals(trial_result["calls"])
            if not tool_calls:
                trial_result["status"] = "no_edit"
                trial_result["reason"] = "model returned no tool call"
            if edit_hit:
                if trial_result["edit"] and trial_result["edit"]["accepted"]:
                    if state.get("correct_target"):
                        trial_result["status"] = "edit_accepted"
                        if arm == "c":
                            (private_dir / f"trial-{row['trial']:03d}-candidate.c").write_text(
                                state["candidate"], encoding="utf-8")
                        else:
                            durable_write_json(private_dir / f"trial-{row['trial']:03d}-graph.json",
                                               state["candidate"])
                    else:
                        trial_result["status"] = "edit_wrong_target"
                else:
                    trial_result["status"] = "edit_rejected"
                    trial_result["reason"] = (trial_result["edit"] or {}).get("error")
            durable_write_json(sanitized_out, results)
            if edit_hit or trial_result["status"] in ("no_edit", "failed"):
                break
        else:
            if trial_result["status"] == "in_progress":
                trial_result["status"] = "no_edit"
                trial_result["reason"] = "six model calls used without an edit"
        if trial_result["status"] == "in_progress":
            if results["aborted"]:
                trial_result["status"] = "failed"
                trial_result["reason"] = "aborted: " + str(results["abort_reason"])
            else:
                trial_result["status"] = "no_edit"
        trial_result["totals"] = trial_totals(trial_result["calls"])
        durable_write_json(sanitized_out, results)
        commit_ledger({"ts": utc_now(), "phase": "trial_finished", "experiment": "008-depth",
                       "run_id": prereg["run_id"], "trial": row["trial"],
                       "trial_id": row["trial_id"], "block": row["block"],
                       "depth": row["depth"], "task": row["task"], "arm": arm,
                       "status": trial_result["status"], "calls_used": trial_result["calls_used"]})
    results["completed_at"] = utc_now()
    durable_write_json(private_dir / "claim.json", {
        "experiment": "008-depth", "run_id": prereg["run_id"],
        "started_at": results["started_at"], "completed_at": results["completed_at"],
        "status": "finished", "aborted": results["aborted"],
        "abort_reason": results["abort_reason"],
        "attempted_submissions": results["attempted_submissions"],
    })
    durable_write_json(sanitized_out, results)
    return results


def run(args):
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key:
        raise SystemExit("OPENROUTER_API_KEY is not set")
    prereg = json.loads(args.prereg.read_text(encoding="utf-8"))
    endpoint = fetch_endpoint_snapshot(args.endpoint_meta, prereg["settings"]["model"])
    if (endpoint["pricing_prompt_per_token"] != prereg["settings"]["prompt_price_per_token"]
            or endpoint["pricing_completion_per_token"] != prereg["settings"]["completion_price_per_token"]):
        raise SystemExit("current endpoint pricing differs from pre-registration")
    if (endpoint["tag"] != prereg["settings"]["pinned_endpoint_slug"]
            or endpoint["provider_name"] != prereg["settings"]["expected_provider"]
            or endpoint["service_tier"] != prereg["settings"]["expected_service_tier"]):
        raise SystemExit("current endpoint identity differs from pre-registration")
    state = execute_run(prereg, args.reference_dir, args.private_dir, args.sanitized, key, args.timeout)
    print(json.dumps({
        "attempted_submissions": state["attempted_submissions"],
        "conservative_spent_bound_usd": state["conservative_spent_bound_usd"],
        "reported_spent_usd": state["reported_spent_usd"],
        "aborted": state["aborted"], "abort_reason": state["abort_reason"],
    }, indent=2))


def verify_aggregates(live):
    checked_trials = 0
    checked_calls = 0
    for trial in live["trials"]:
        expected = trial_totals(trial["calls"])
        if trial["totals"] != expected:
            raise ValueError(f"aggregate mismatch for trial {trial['trial']}")
        checked_trials += 1
        checked_calls += len(trial["calls"])
    total_cost = sum(c["response"]["reported_cost_usd"] for t in live["trials"]
                     for c in t["calls"] if isinstance(c["response"].get("reported_cost_usd"), (int, float)))
    if round(total_cost, 9) != round(live["reported_spent_usd"], 9):
        raise ValueError("global reported cost aggregate mismatch")
    if sum(t["attempted_submissions"] for t in live["trials"]) != live["attempted_submissions"]:
        raise ValueError("attempted submission aggregate mismatch")
    return {"verified": True, "trials_checked": checked_trials,
            "calls_checked": checked_calls, "reported_cost_total_usd": round(total_cost, 9)}


def grade_run(args):
    prereg = json.loads(args.prereg.read_text(encoding="utf-8"))
    live = json.loads(args.live_results.read_text(encoding="utf-8"))
    if live.get("run_id") != prereg.get("run_id") or live.get("experiment") != "008-depth":
        raise SystemExit("live results run identity does not match pre-registration")
    aggregation = verify_aggregates(live)
    private_dir = pathlib.Path(args.private_dir)
    oracle = sgrader.Oracle(args.reference_dir)
    try:
        task_counts = {}
        for task in TASKS:
            sr, er = grader007.all_cases(oracle, task)
            task_counts[task] = {"scaling_cases": len(sr), "extra_cases": len(er),
                                 "total_cases": len(sr) + len(er)}
        for trial in live["trials"]:
            status = trial["status"]
            if status != "edit_accepted":
                trial["grader"] = {"applicable": False, "reason": status}
                continue
            if trial.get("correct_target") is not True:
                trial["grader"] = {"applicable": False, "reason": "correct_target_not_true"}
                continue
            if trial.get("other_modules_unchanged") is not True:
                trial["grader"] = {"applicable": False, "reason": "unedited_module_changed"}
                continue
            trial_id = trial["trial"]
            if trial["arm"] == "c":
                path = private_dir / f"trial-{trial_id:03d}-candidate.c"
                if not path.exists():
                    trial["grader"] = {"applicable": False, "reason": "missing candidate artifact"}
                    continue
                trial["grader"] = grader007.grade_c_task(
                    path.read_text(encoding="utf-8"), trial["task"], oracle)
            else:
                path = private_dir / f"trial-{trial_id:03d}-graph.json"
                if not path.exists():
                    trial["grader"] = {"applicable": False, "reason": "missing candidate artifact"}
                    continue
                snapshot = json.loads(path.read_text(encoding="utf-8"))
                trial["grader"] = grader007.grade_guarded_task(snapshot, trial["task"], oracle)
            trial["grader"]["applicable"] = True
        output = dict(live)
        output["schema"] = "arcloom-experiment-008-live-results-v2"
        output["graded_at"] = utc_now()
        output["grading_summary"] = {
            "reference_blobs": dict(old.EXPECTED),
            "task_case_counts": task_counts,
            "aggregation_verification": aggregation,
            "target_summary": {
                "first_query_source_correct": sum(1 for t in live["trials"] if t.get("first_query_source_correct") is True),
                "first_query_source_wrong": sum(1 for t in live["trials"] if t.get("first_query_source_correct") is False),
                "wrong_target_edits": sum(1 for t in live["trials"] if t["status"] == "edit_wrong_target"),
                "unedited_module_changes": sum(1 for t in live["trials"] if t.get("other_modules_unchanged") is False),
            },
        }
    finally:
        oracle.close()
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite {args.out}")
    durable_write_json(args.out, output)
    print(f"wrote {args.out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    pre = sub.add_parser("preregister")
    pre.add_argument("--reference-dir", type=pathlib.Path, required=True)
    pre.add_argument("--endpoint-meta", type=pathlib.Path, required=True)
    pre.add_argument("--out", type=pathlib.Path, required=True)
    pre.set_defaults(func=preregister)
    run_p = sub.add_parser("run")
    run_p.add_argument("--prereg", type=pathlib.Path, required=True)
    run_p.add_argument("--endpoint-meta", type=pathlib.Path, required=True)
    run_p.add_argument("--reference-dir", type=pathlib.Path, required=True)
    run_p.add_argument("--private-dir", type=pathlib.Path, required=True)
    run_p.add_argument("--sanitized", type=pathlib.Path, required=True)
    run_p.add_argument("--timeout", type=float, default=180.0)
    run_p.set_defaults(func=run)
    gr = sub.add_parser("grade")
    gr.add_argument("--prereg", type=pathlib.Path, required=True)
    gr.add_argument("--reference-dir", type=pathlib.Path, required=True)
    gr.add_argument("--private-dir", type=pathlib.Path, required=True)
    gr.add_argument("--live-results", type=pathlib.Path, required=True)
    gr.add_argument("--out", type=pathlib.Path, required=True)
    gr.set_defaults(func=grade_run)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
