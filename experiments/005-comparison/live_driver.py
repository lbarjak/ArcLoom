"""Owner-approved live Experiment 005 driver: scoped C, graph and semantic edit tools.

Direct OpenRouter tool-calling requests (no Hermes agent conversation), pinned
serving endpoint, durable private ledger, strict budget/attempt controls, and
sanitized exports. Never exposes filesystem or reference source to the model
beyond the scoped session tool responses.
"""
import argparse
import copy
import datetime
import hashlib
import json
import os
import pathlib
import shutil
import sys
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "003-query-edit"))
import pilot
old = pilot.old
from interface import FIELDS, HANDLERS, Program, compact
import sandbox_grader as grader

ARMS = ("c", "graph", "semantic")
SYSTEM_MESSAGE = (
    "You modify a small HMI state-transition model using only the provided tools. "
    "Use strict JSON tool arguments and stop after your one final edit."
)
USER_MESSAGE = """Goal: implement one benchmark behavior change in the release handler.
On a valid repeat release (an eligible release on the already selected control), clear the selection to -1 and emit event -2. On an eligible release on a different control, behavior is unchanged: select that control and emit its control value. On an ineligible release, behavior is unchanged: emit -1 and preserve baseline state behavior. Preserve every other handler's behavior and the ABI.

ABI and domain facts:
- State has six i32 fields: width, height, selected, active_control, pointer_id, touch_active.
- Control values: -1 = no control, 0 = red, 1 = yellow, 2 = green.
- Handlers: init(state,width,height), resize(state,width,height), clear(state), cancel(state), down(state,pointer_id,x,y), move(state,pointer_id,x,y), up(state,pointer_id,x,y), touch_cancel(state,pointer_id).
- All state fields and event/return values are i32; preserve baseline behavior for all relevant i32 inputs besides this repeat-release change.
- You may call catalog, query and (where available) inspect before one final edit. A trial stops at the first edit attempt or after five model calls. Edit only the release handler as allowed by your tool schema. There is no filesystem access; use only the tools."""

DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash-1214"
DEFAULT_ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
PIN = "relace/prime"
EXPECTED_PROVIDER = "Relace"
EXPECTED_TIER = "priority"
MAX_CALLS_PER_TRIAL = 5
MAX_TOTAL_SUBMISSIONS = 75
MAX_TOKENS = 4096
TEMPERATURE = 0.0
REASONING_EFFORT = "low"
MAX_REQUEST_CONTEXT_BYTES = 32768
COMPLETION_SAFETY = 2
FEE_TAX_SAFETY = 2
BUDGET_USD = 1.0
SCHEDULE_SEED = 51023


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def c_tools():
    return [
        {"type": "function", "function": {
            "name": "catalog",
            "description": "List available C functions in the in-memory source session.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
        {"type": "function", "function": {
            "name": "query",
            "description": "Read one named C function and its current revision.",
            "parameters": {"type": "object", "properties": {
                "function": {"type": "string", "description": "Function name from catalog."}},
                "required": ["function"], "additionalProperties": False}}},
        {"type": "function", "function": {
            "name": "edit",
            "description": ("Final edit: replace one exact substring inside hmi_model_touch_up and end the trial. "
                            "Only hmi_model_touch_up may be edited; old must match exactly once inside that function; "
                            "new must keep the function syntactically valid and within 4096 characters."),
            "parameters": {"type": "object", "properties": {
                "function": {"type": "string"}, "revision": {"type": "string"},
                "old": {"type": "string"}, "new": {"type": "string"}},
                "required": ["function", "revision", "old", "new"], "additionalProperties": False}}},
    ]


def graph_tools():
    return [
        {"type": "function", "function": {
            "name": "catalog",
            "description": "List graph handlers with their output roots and node counts.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
        {"type": "function", "function": {
            "name": "query",
            "description": "Read named output roots of a handler with bounded dependency depth and node limit.",
            "parameters": {"type": "object", "properties": {
                "handler": {"type": "string"}, "roots": {"type": "array", "items": {"type": "string"}},
                "depth": {"type": "integer", "minimum": 0, "maximum": 8},
                "limit": {"type": "integer", "minimum": 1, "maximum": 64}},
                "required": ["handler", "roots"], "additionalProperties": False}}},
        {"type": "function", "function": {
            "name": "inspect",
            "description": "Expand specified node IDs of a handler with bounded depth and node limit.",
            "parameters": {"type": "object", "properties": {
                "handler": {"type": "string"}, "ids": {"type": "array", "items": {"type": "integer"}},
                "depth": {"type": "integer", "minimum": 0, "maximum": 8},
                "limit": {"type": "integer", "minimum": 1, "maximum": 64}},
                "required": ["handler", "ids"], "additionalProperties": False}}},
        {"type": "function", "function": {
            "name": "edit",
            "description": ("Final edit: atomically replace output roots of handler 'up' and end the trial. "
                            "changes may contain only 'selected' and/or 'event'. Expression values are "
                            "{\"ref\":ID}, {\"const\":i32}, or {\"op\":\"eq|ne|lt|ge|and|or|not|select\",\"args\":[...]} "
                            "referring to existing node IDs shown by query/inspect."),
            "parameters": {"type": "object", "properties": {
                "handler": {"type": "string"}, "revision": {"type": "string"},
                "changes": {"type": "object", "additionalProperties": {"type": "object"}}},
                "required": ["handler", "revision", "changes"], "additionalProperties": False}}},
    ]


def semantic_tools():
    return [
        {"type": "function", "function": {
            "name": "catalog",
            "description": "List handlers with their named output roots.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
        {"type": "function", "function": {
            "name": "query",
            "description": "Read named output roots of a handler as named expression trees.",
            "parameters": {"type": "object", "properties": {
                "handler": {"type": "string"}, "roots": {"type": "array", "items": {"type": "string"}}},
                "required": ["handler", "roots"], "additionalProperties": False}}},
        {"type": "function", "function": {
            "name": "edit",
            "description": ("Final edit: atomically replace output roots of handler 'up' and end the trial. "
                            "changes may contain only 'selected' and/or 'event'. Each expression is a signed i32 "
                            "literal, a parameter name string, or [op,arg,...] where op is eq,ne,lt,ge,and,or,not,"
                            "select; the existing hit call may be written [\"hit\",\"width\",\"height\",\"x\",\"y\"]."),
            "parameters": {"type": "object", "properties": {
                "handler": {"type": "string"}, "revision": {"type": "string"},
                "changes": {"type": "object", "additionalProperties": {}}},
                "required": ["handler", "revision", "changes"], "additionalProperties": False}}},
    ]


def tools_for(arm):
    return {"c": c_tools, "graph": graph_tools, "semantic": semantic_tools}[arm]()


def _require_keys(obj, required, optional=()):
    if type(obj) is not dict:
        raise ValueError("arguments must be an object")
    keys = set(obj)
    if not set(required) <= keys or not keys <= set(required) | set(optional):
        raise ValueError("unexpected or missing arguments")


def _is_int(value):
    return type(value) is int


def _validate_query_common(args, roots):
    if not isinstance(roots, list) or not roots or len(roots) > 8:
        raise ValueError("invalid roots")
    if any(not isinstance(r, str) or not r for r in roots):
        raise ValueError("invalid root name")
    for key in ("depth", "limit"):
        if key in args and not _is_int(args[key]):
            raise ValueError("invalid bound type")


def _validate_edit_scope(handler, changes):
    if handler != "up":
        raise ValueError("out-of-scope edit handler")
    if type(changes) is not dict or not changes or not set(changes) <= {"selected", "event"}:
        raise ValueError("out-of-scope edit roots")


def dispatch_tool(arm, state, name, args):
    """Execute one validated tool call against an in-memory session copy."""
    if arm == "c":
        session = state["session"]
        if name == "catalog":
            _require_keys(args, ())
            return session.dispatch({"method": "catalog"})
        if name == "query":
            _require_keys(args, ("function",))
            if not isinstance(args["function"], str):
                raise ValueError("function must be a string")
            return session.dispatch({"method": "query", "function": args["function"]})
        if name == "edit":
            _require_keys(args, ("function", "revision", "old", "new"))
            if (args["function"] != "hmi_model_touch_up" or not all(
                    isinstance(args[k], str) for k in ("function", "revision", "old", "new"))):
                raise ValueError("out-of-scope edit function or argument type")
            if not args["old"] or len(args["new"]) > 4096:
                raise ValueError("invalid edit strings")
            trial = old.CSession(session.source)
            result = trial.dispatch({"method": "edit", "function": args["function"],
                                     "revision": args["revision"], "old": args["old"], "new": args["new"]})
            grader.validate_c_scope(session.source, trial.source)
            session.source = trial.source
            return result
        raise ValueError("unknown tool")
    program = state["program"]
    if arm == "graph":
        if name == "catalog":
            _require_keys(args, ())
            return old.dispatch(program, {"method": "catalog"})
        if name == "query":
            _require_keys(args, ("handler", "roots"), ("depth", "limit"))
            if not isinstance(args["handler"], str):
                raise ValueError("invalid handler")
            _validate_query_common(args, args["roots"])
            request = {"method": "query", "handler": args["handler"], "roots": args["roots"]}
            if "depth" in args:
                request["depth"] = args["depth"]
            if "limit" in args:
                request["limit"] = args["limit"]
            return old.dispatch(program, request)
        if name == "inspect":
            _require_keys(args, ("handler", "ids"), ("depth", "limit"))
            if not isinstance(args["handler"], str):
                raise ValueError("invalid handler")
            ids = args["ids"]
            if (not isinstance(ids, list) or not ids or len(ids) > 64
                    or any(not _is_int(i) for i in ids)):
                raise ValueError("invalid ids")
            _validate_query_common(args, ["x"])
            request = {"method": "inspect", "handler": args["handler"], "ids": ids}
            if "depth" in args:
                request["depth"] = args["depth"]
            if "limit" in args:
                request["limit"] = args["limit"]
            return old.dispatch(program, request)
        if name == "edit":
            _require_keys(args, ("handler", "revision", "changes"))
            if not isinstance(args["handler"], str) or not isinstance(args["revision"], str):
                raise ValueError("invalid edit types")
            _validate_edit_scope(args["handler"], args["changes"])
            return old.dispatch(program, {"method": "edit", "handler": args["handler"],
                                          "revision": args["revision"], "changes": args["changes"]})
        raise ValueError("unknown tool")
    if arm == "semantic":
        if name == "catalog":
            _require_keys(args, ())
            return pilot.semantic(program, {"method": "catalog"})
        if name == "query":
            _require_keys(args, ("handler", "roots"))
            if not isinstance(args["handler"], str) or args["handler"] not in program.handlers:
                raise ValueError("invalid handler")
            roots = args["roots"]
            graph = program.handlers[args["handler"]]
            if (not isinstance(roots, list) or not roots or len(roots) > len(graph.roots)
                    or any(not isinstance(r, str) or r not in graph.roots for r in roots)):
                raise ValueError("invalid roots")
            return pilot.semantic(program, {"method": "query", "handler": args["handler"], "roots": roots})
        if name == "edit":
            _require_keys(args, ("handler", "revision", "changes"))
            if not isinstance(args["handler"], str) or not isinstance(args["revision"], str):
                raise ValueError("invalid edit types")
            _validate_edit_scope(args["handler"], args["changes"])
            return pilot.semantic(program, {"method": "edit", "handler": args["handler"],
                                            "revision": args["revision"], "changes": args["changes"]})
        raise ValueError("unknown tool")
    raise ValueError("unknown arm")


def new_session_state(arm, reference_source):
    if arm == "c":
        return {"session": old.CSession(reference_source), "edit": None, "candidate": None}
    return {"program": Program(), "edit": None, "candidate": None}


def execute_tool(arm, state, name, args_obj):
    is_edit = (name == "edit")
    if is_edit:
        state["edit"] = {"attempted": True, "accepted": False, "error": None}
    try:
        result = dispatch_tool(arm, state, name, args_obj)
        payload = {"ok": True, "result": result}
        if is_edit:
            state["edit"]["accepted"] = True
            if arm == "c":
                state["candidate"] = state["session"].source
            else:
                state["candidate"] = grader.program_snapshot(state["program"])
        return payload
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        error = str(exc)[:500]
        if is_edit:
            state["edit"]["error"] = error
        return {"ok": False, "error": error}


def sanitize_args(name, raw_args):
    try:
        args = json.loads(raw_args)
    except Exception:
        return {"parse_error": True, "arguments_sha256": sha256_text(raw_args),
                "arguments_bytes": len(raw_args.encode("utf-8"))}
    if name == "edit" and isinstance(args, dict):
        if "function" in args:
            old_text = args.get("old", "")
            return {"function": args.get("function"), "revision": args.get("revision"),
                    "old_bytes": len(old_text.encode("utf-8")) if isinstance(old_text, str) else None,
                    "old_sha256": sha256_text(old_text) if isinstance(old_text, str) else None,
                    "new": args.get("new")}
        return {"handler": args.get("handler"), "revision": args.get("revision"),
                "changes": args.get("changes")}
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
            or endpoint.get("service_tier") != EXPECTED_TIER
            or endpoint.get("status") != 0):
        raise ValueError("pinned endpoint state mismatch")
    params = set(endpoint.get("supported_parameters", []))
    required_params = {"tools", "tool_choice", "max_tokens", "temperature",
                       "reasoning", "reasoning_effort"}
    if not required_params <= params:
        raise ValueError("pinned endpoint lacks required parameters")
    tool_choice = endpoint.get("supports_tool_choice") or {}
    if tool_choice.get("required") is not True:
        raise ValueError("pinned endpoint lacks required tool_choice support")
    prompt_price = float(endpoint["pricing"]["prompt"])
    completion_price = float(endpoint["pricing"]["completion"])
    return {
        "endpoint_count": len(endpoints),
        "provider_name": endpoint["provider_name"],
        "tag": endpoint["tag"],
        "service_tier": endpoint["service_tier"],
        "pricing_prompt_per_token": prompt_price,
        "pricing_completion_per_token": completion_price,
        "pricing_cache_read_per_token": float(endpoint["pricing"].get("input_cache_read", 0)),
        "max_completion_tokens": endpoint.get("max_completion_tokens"),
        "context_length": endpoint.get("context_length"),
        "status": endpoint.get("status"),
        "supported_parameters": sorted(params),
    }


def call_bound(settings):
    core = (settings["max_request_context_bytes"] * settings["prompt_price_per_token"]
            + settings["completion_safety_factor"] * settings["max_tokens"]
            * settings["completion_price_per_token"])
    return settings["fee_tax_safety_factor"] * core


def build_settings(endpoint_snapshot):
    settings = {
        "endpoint": DEFAULT_ENDPOINT,
        "model": DEFAULT_MODEL,
        "provider_routing": {"order": [PIN], "allow_fallbacks": False},
        "pinned_endpoint_slug": PIN,
        "expected_provider": EXPECTED_PROVIDER,
        "expected_service_tier": EXPECTED_TIER,
        "system_message": SYSTEM_MESSAGE,
        "user_message": USER_MESSAGE,
        "temperature": TEMPERATURE,
        "reasoning_effort": REASONING_EFFORT,
        "max_tokens": MAX_TOKENS,
        "stream": False,
        "tool_choice": "required",
        "parallel_tool_calls": False,
        "max_calls_per_trial": MAX_CALLS_PER_TRIAL,
        "max_total_submissions": MAX_TOTAL_SUBMISSIONS,
        "max_request_context_bytes": MAX_REQUEST_CONTEXT_BYTES,
        "budget_usd": BUDGET_USD,
        "prompt_price_per_token": endpoint_snapshot["pricing_prompt_per_token"],
        "completion_price_per_token": endpoint_snapshot["pricing_completion_per_token"],
        "completion_safety_factor": COMPLETION_SAFETY,
        "fee_tax_safety_factor": FEE_TAX_SAFETY,
    }
    bound = call_bound(settings)
    settings["conservative_per_call_bound_usd"] = round(bound, 10)
    settings["conservative_all_75_calls_bound_usd"] = round(bound * MAX_TOTAL_SUBMISSIONS, 10)
    if settings["conservative_all_75_calls_bound_usd"] > BUDGET_USD:
        raise ValueError("conservative budget bound exceeds approved cap")
    return settings


def build_schedule():
    if pilot.SEED != SCHEDULE_SEED:
        raise ValueError("pilot seed mismatch")
    blocks = pilot.schedule()
    schedule = []
    index = 0
    for b, arms in enumerate(blocks, 1):
        for pos, arm in enumerate(arms, 1):
            index += 1
            schedule.append({"trial": index, "trial_id": f"trial-{index:03d}",
                             "block": b, "position": pos, "arm": arm})
    return schedule


def preregister(args):
    endpoint = fetch_endpoint_snapshot(args.endpoint_meta, DEFAULT_MODEL)
    settings = build_settings(endpoint)
    schedule = build_schedule()
    prompts = {}
    for arm in ARMS:
        tools = tools_for(arm)
        prompts[arm] = {
            "system_message_sha256": sha256_text(SYSTEM_MESSAGE),
            "user_message_sha256": sha256_text(USER_MESSAGE),
            "tools_sha256": sha256_text(json.dumps(tools, sort_keys=True, separators=(",", ":"))),
            "tool_names": [t["function"]["name"] for t in tools],
        }
    controls = grader.fixture_controls(args.reference_dir)
    for arm in ("c", "graph", "semantic"):
        if not controls[arm]["first_edit_correct"]:
            raise ValueError(f"authored control failed isolated grading: {arm}")
    if controls["baseline"]["first_edit_correct"] is not False:
        raise ValueError("unchanged baseline unexpectedly passed")
    artifacts = {}
    for name in ("live_driver.py", "sandbox_grader.py", "test_live.py", "pilot.py"):
        path = HERE / name
        if path.exists():
            artifacts[name] = sha256_file(path)
    prereg = {
        "schema": "arcloom-experiment-005-live-preregistration-v1",
        "created_at": utc_now(),
        "branch": "experiment/005-comparison",
        "reference_blobs": old.EXPECTED if hasattr(old, "EXPECTED") else {
            "hmi_model.h": "01fbd09d22dae3468568f92d38c981dea79afce0",
            "hmi_model.c": "ae47b2cb23071899b5ca421c4e358c9a61c4745"},
        "endpoint_snapshot": endpoint,
        "settings": settings,
        "schedule_seed": SCHEDULE_SEED,
        "schedule_source": "pilot.schedule()",
        "schedule": schedule,
        "prompts": prompts,
        "artifacts": artifacts,
        "isolation_preflight": {
            "total_cases": controls["total_cases"],
            "pilot_cases": controls["pilot_cases"],
            "held_out_cases": controls["held_out_cases"],
            "controls": {arm: {"first_edit_correct": controls[arm]["first_edit_correct"],
                               "passed_cases": controls[arm]["passed_cases"],
                               "total_cases": controls[arm]["total_cases"]}
                         for arm in ("c", "graph", "semantic")},
            "baseline": {"first_edit_correct": controls["baseline"]["first_edit_correct"],
                         "failed_cases": controls["baseline"]["failed_cases"],
                         "pilot_failed": controls["baseline"]["pilot_cases"] - controls["baseline"]["pilot_passed"],
                         "held_out_failed": controls["baseline"]["held_out_cases"] - controls["baseline"]["held_out_passed"]},
        },
    }
    identity = json.dumps({k: prereg[k] for k in ("settings", "schedule", "prompts")}, sort_keys=True)
    prereg["run_id"] = sha256_text(identity)[:16]
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite {args.out}")
    durable_write_json(args.out, prereg)
    print(json.dumps({"run_id": prereg["run_id"],
                      "total_cases": controls["total_cases"],
                      "pilot_cases": controls["pilot_cases"],
                      "held_out_cases": controls["held_out_cases"],
                      "conservative_bound_usd": settings["conservative_all_75_calls_bound_usd"],
                      "per_call_bound_usd": settings["conservative_per_call_bound_usd"]}, indent=2))
    print(f"wrote {args.out}")


def aggregate_usage(calls):
    fields = {
        "prompt_tokens": "prompt_tokens", "completion_tokens": "completion_tokens",
        "total_tokens": "total_tokens", "reasoning_tokens": "reasoning_tokens",
        "cached_tokens": "cached_tokens", "reported_cost_usd": "cost",
    }
    totals = {}
    missing = []
    for out_key, src_key in fields.items():
        values = []
        complete = True
        for call in calls:
            usage = call.get("usage")
            if src_key == "reasoning_tokens":
                usage_obj = usage.get("completion_tokens_details") if isinstance(usage, dict) else None
                value = usage_obj.get("reasoning_tokens") if isinstance(usage_obj, dict) else None
            elif src_key == "cached_tokens":
                usage_obj = usage.get("prompt_tokens_details") if isinstance(usage, dict) else None
                value = usage_obj.get("cached_tokens") if isinstance(usage_obj, dict) else None
            else:
                value = usage.get(src_key) if isinstance(usage, dict) else None
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                complete = False
                break
            values.append(value)
        if calls and complete:
            totals[out_key] = round(sum(values), 8) if out_key == "reported_cost_usd" else sum(values)
        elif not calls:
            totals[out_key] = 0 if out_key != "reported_cost_usd" else 0.0
        else:
            totals[out_key] = None
            missing.append(out_key)
    totals["missing_fields"] = missing
    return totals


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
    for name, expected in prereg.get("artifacts", {}).items():
        path = HERE / name
        if not path.exists() or sha256_file(path) != expected:
            raise ValueError("pre-registered artifact hash mismatch: " + name)
    reference_dir = pathlib.Path(reference_dir)
    original_source, original_header = (old.blob(reference_dir / n) for n in ("hmi_model.c", "hmi_model.h"))
    private_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    durable_write_json(private_dir / "claim.json", {
        "run_id": prereg["run_id"], "started_at": utc_now(), "status": "claimed",
        "prereg_sha256": sha256_text(json.dumps(prereg, sort_keys=True)),
    })
    ledger = private_dir / "ledger.jsonl"
    commit_ledger = lambda entry: append_ledger(ledger, entry)

    settings = prereg["settings"]
    schedule = prereg["schedule"]
    bound_per_call = call_bound(settings)
    results = {
        "schema": "arcloom-experiment-005-live-results-v1",
        "run_id": prereg["run_id"],
        "started_at": utc_now(),
        "completed_at": None,
        "settings": settings,
        "endpoint_snapshot": prereg["endpoint_snapshot"],
        "prompts": prereg["prompts"],
        "schedule": schedule,
        "conservative_total_bound_usd": settings["conservative_all_75_calls_bound_usd"],
        "conservative_spent_bound_usd": 0.0,
        "reported_spent_usd": 0.0,
        "attempted_submissions": 0,
        "aborted": False,
        "abort_reason": None,
        "trials": [],
    }
    for row in schedule:
        results["trials"].append({
            "trial": row["trial"], "trial_id": row["trial_id"], "block": row["block"],
            "position": row["position"], "arm": row["arm"], "status": "unattempted",
            "calls_used": 0, "attempted_submissions": 0, "edit": None,
            "calls": [], "totals": aggregate_usage([]), "reason": None, "grader": None,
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
        tools = tools_for(arm)
        messages = [{"role": "system", "content": settings["system_message"]},
                    {"role": "user", "content": settings["user_message"]}]
        state = new_session_state(arm, original_source)
        trial_result["status"] = "in_progress"
        for step in range(1, settings["max_calls_per_trial"] + 1):
            body = {
                "model": settings["model"],
                "messages": messages,
                "tools": tools,
                "tool_choice": settings["tool_choice"],
                "parallel_tool_calls": settings["parallel_tool_calls"],
                "max_tokens": settings["max_tokens"],
                "temperature": settings["temperature"],
                "reasoning": {"effort": settings["reasoning_effort"]},
                "stream": False,
                "provider": settings["provider_routing"],
            }
            payload = json.dumps(body, separators=(",", ":")).encode("utf-8")
            if len(payload) > settings["max_request_context_bytes"]:
                abort("request context exceeded pre-registered byte bound")
                break
            if attempts >= settings["max_total_submissions"]:
                abort("maximum 75 billable submissions reached")
                break
            if spent_bound + bound_per_call > settings["budget_usd"]:
                abort("conservative budget check would exceed USD budget")
                break
            request_sha = hashlib.sha256(payload).hexdigest()
            attempt_number = attempts + 1
            started_at = utc_now()
            commit_ledger({"ts": started_at, "phase": "before_submit", "run_id": prereg["run_id"],
                           "trial": row["trial"], "trial_id": row["trial_id"], "arm": arm,
                           "step": step, "attempt": attempt_number, "request_sha256": request_sha,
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
                "finish_reason": raw_finish, "native_finish_reason": choice.get("native_finish_reason"),
                "usage": usage, "reported_cost_usd": cost,
                "content": content, "content_bytes": len((content or "").encode("utf-8")),
                "reasoning_present": bool(message.get("reasoning")),
            }
            commit_ledger({"ts": utc_now(), "phase": "after_response", "run_id": prereg["run_id"],
                           "trial": row["trial"], "trial_id": row["trial_id"], "arm": arm,
                           "step": step, "attempt": attempt_number, "http_status": http_status,
                           "error": error, "identity_ok": identity_ok, "provider": provider,
                           "model": model, "service_tier": tier, "latency_seconds": latency,
                           "finish_reason": raw_finish, "usage": usage, "reported_cost_usd": cost,
                           "response_file": f"trial-{row['trial']:03d}-step-{step:02d}.response.bin",
                           "cumulative_bound_usd": round(spent_bound, 10)})
            if not identity_ok:
                step_record = {"step": step, "attempt": attempt_number, "started_at": started_at,
                               "latency_seconds": latency, "http_status": http_status, "error": error,
                               "response": response_summary, "tool_calls": [], "tool_results": []}
                trial_result["calls"].append(step_record)
                trial_result["calls_used"] = step
                trial_result["status"] = "failed"
                trial_result["reason"] = error
                trial_result["totals"] = aggregate_usage(trial_result["calls"])
                durable_write_json(sanitized_out, results)
                abort(error or "identity/routing verification failed")
                break

            sanitized_calls = []
            sanitized_results = []
            assistant_tool_calls = []
            for tc in tool_calls:
                tc_id = tc.get("id") if isinstance(tc, dict) else None
                fn = tc.get("function") if isinstance(tc, dict) and isinstance(tc.get("function"), dict) else {}
                name = fn.get("name")
                raw_args = fn.get("arguments")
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
            for tc in tool_calls:
                tc_id = tc.get("id") if isinstance(tc, dict) else None
                fn = tc.get("function") if isinstance(tc, dict) and isinstance(tc.get("function"), dict) else {}
                name = fn.get("name")
                raw_args = fn.get("arguments")
                if not isinstance(name, str) or not isinstance(raw_args, str) or not isinstance(tc_id, str):
                    sanitized_calls.append({"malformed": True, "name": name})
                    sanitized_results.append({"ok": False, "error": "malformed tool call"})
                    continue
                sanitized_calls.append({"name": name, "arguments": sanitize_args(name, raw_args)})
                try:
                    args_obj = json.loads(raw_args)
                except Exception:
                    args_obj = None
                    result = {"ok": False, "error": "malformed JSON arguments"}
                else:
                    if not isinstance(args_obj, dict):
                        result = {"ok": False, "error": "arguments must be a JSON object"}
                    else:
                        result = execute_tool(arm, state, name, args_obj)
                sanitized_results.append(sanitize_result(result))
                messages.append({"role": "tool", "tool_call_id": tc_id,
                                 "content": compact(result)})
                if name == "edit":
                    trial_result["edit"] = {
                        "attempted": True,
                        "accepted": state["edit"]["accepted"] if state["edit"] else False,
                        "error": state["edit"]["error"] if state["edit"] else result.get("error"),
                        "arguments": sanitize_args(name, raw_args),
                    }
                    edit_hit = True
                    break
            step_record = {
                "step": step, "attempt": attempt_number, "started_at": started_at,
                "latency_seconds": latency, "http_status": http_status, "error": None,
                "request_sha256": request_sha, "request_bytes": len(payload),
                "call_bound_usd": round(bound_per_call, 10),
                "response": response_summary, "tool_calls": sanitized_calls,
                "tool_results": sanitized_results,
            }
            trial_result["calls"].append(step_record)
            trial_result["calls_used"] = step
            trial_result["totals"] = aggregate_usage(trial_result["calls"])
            if not tool_calls:
                trial_result["status"] = "no_edit"
                trial_result["reason"] = "model returned no tool call"
            if edit_hit:
                if trial_result["edit"] and trial_result["edit"]["accepted"]:
                    trial_result["status"] = "edit_accepted"
                    if arm == "c":
                        (private_dir / f"trial-{row['trial']:03d}-candidate.c").write_text(
                            state["candidate"], encoding="utf-8")
                    else:
                        durable_write_json(private_dir / f"trial-{row['trial']:03d}-graph.json",
                                           state["candidate"])
                else:
                    trial_result["status"] = "edit_rejected"
                    trial_result["reason"] = (trial_result["edit"] or {}).get("error")
            durable_write_json(sanitized_out, results)
            if edit_hit or trial_result["status"] in ("no_edit", "failed"):
                break
        else:
            if trial_result["status"] == "in_progress":
                trial_result["status"] = "no_edit"
                trial_result["reason"] = "five model calls used without an edit"
        if trial_result["status"] == "in_progress":
            if results["aborted"]:
                trial_result["status"] = "failed"
                trial_result["reason"] = "aborted: " + str(results["abort_reason"])
            else:
                trial_result["status"] = "no_edit"
        trial_result["totals"] = aggregate_usage(trial_result["calls"])
        durable_write_json(sanitized_out, results)
        commit_ledger({"ts": utc_now(), "phase": "trial_finished", "run_id": prereg["run_id"],
                       "trial": row["trial"], "trial_id": row["trial_id"], "arm": arm,
                       "status": trial_result["status"], "calls_used": trial_result["calls_used"]})
    results["completed_at"] = utc_now()
    durable_write_json(private_dir / "claim.json", {
        "run_id": prereg["run_id"], "started_at": results["started_at"],
        "completed_at": results["completed_at"], "status": "finished",
        "aborted": results["aborted"], "abort_reason": results["abort_reason"],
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
    if endpoint["pricing_prompt_per_token"] != prereg["settings"]["prompt_price_per_token"] or \
            endpoint["pricing_completion_per_token"] != prereg["settings"]["completion_price_per_token"]:
        raise SystemExit("current endpoint pricing differs from pre-registration")
    if endpoint["tag"] != prereg["settings"]["pinned_endpoint_slug"] or \
            endpoint["provider_name"] != prereg["settings"]["expected_provider"] or \
            endpoint["service_tier"] != prereg["settings"]["expected_service_tier"]:
        raise SystemExit("current endpoint identity differs from pre-registration")
    state = execute_run(prereg, args.reference_dir, args.private_dir, args.sanitized, key, args.timeout)
    print(json.dumps({"attempted_submissions": state["attempted_submissions"],
                      "conservative_spent_bound_usd": state["conservative_spent_bound_usd"],
                      "reported_spent_usd": state["reported_spent_usd"],
                      "aborted": state["aborted"], "abort_reason": state["abort_reason"]}, indent=2))


def grade_run(args):
    prereg = json.loads(args.prereg.read_text(encoding="utf-8"))
    live = json.loads(args.live_results.read_text(encoding="utf-8"))
    if live.get("run_id") != prereg.get("run_id"):
        raise SystemExit("live results run_id does not match pre-registration")
    private_dir = pathlib.Path(args.private_dir)
    oracle = grader.Oracle(args.reference_dir)
    try:
        for trial in live["trials"]:
            status = trial["status"]
            if status != "edit_accepted":
                trial["grader"] = {"applicable": False, "reason": status}
                continue
            trial_id = trial["trial"]
            if trial["arm"] == "c":
                path = private_dir / f"trial-{trial_id:03d}-candidate.c"
                if not path.exists():
                    trial["grader"] = {"applicable": False, "reason": "missing candidate artifact"}
                    continue
                trial["grader"] = grader.grade_c_source(path.read_text(encoding="utf-8"), oracle)
            else:
                path = private_dir / f"trial-{trial_id:03d}-graph.json"
                if not path.exists():
                    trial["grader"] = {"applicable": False, "reason": "missing candidate artifact"}
                    continue
                snapshot = json.loads(path.read_text(encoding="utf-8"))
                trial["grader"] = grader.grade_graph_snapshot(snapshot, oracle)
            trial["grader"]["applicable"] = True
        output = dict(live)
        output["schema"] = "arcloom-experiment-005-live-results-v2"
        output["graded_at"] = utc_now()
        output["grading_summary"] = {
            "reference_blobs": dict(getattr(old, "EXPECTED", {})),
            "total_cases_per_trial": len(oracle.all_cases),
            "pilot_cases_per_trial": len(oracle.pilot_cases),
            "held_out_cases_per_trial": len(oracle.held_out),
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
