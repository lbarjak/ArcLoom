"""Local mock-only tests for Experiment 008 driver, traversal accounting, scope,
isolation, budget/identity and duplicate-run safeguards. No paid provider calls.
"""
import json
import os
import pathlib
import shutil
import tempfile
import unittest

import live_driver as driver
import depth
import scaling
import grader007
import sandbox_grader as sgrader

FIELDS = sgrader.FIELDS


def ref_dir():
    value = (os.environ.get("ARCLOOM008_REFERENCE_DIR")
             or os.environ.get("ARCLOOM007_REFERENCE_DIR")
             or os.environ.get("ARCLOOM005_REFERENCE_DIR"))
    if not value or not pathlib.Path(value).is_dir():
        raise unittest.SkipTest("set ARCLOOM008_REFERENCE_DIR to pinned v1.3.0 hmi_model files")
    return pathlib.Path(value)


class FakeResponse:
    def __init__(self, status, payload):
        self.status = status
        self._data = payload

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def envelope(tool_calls=None, content=None, provider="Relace", model=driver.DEFAULT_MODEL,
             tier="priority", finish="tool_calls", cost=0.00004, prompt=700, completion=100,
             reasoning=50, cached=20):
    message = {"role": "assistant", "content": content, "refusal": None,
               "reasoning": "SECRET HIDDEN REASONING TEXT"}
    if tool_calls is not None:
        message["tool_calls"] = tool_calls
    return json.dumps({
        "id": "gen-secret-id", "object": "chat.completion", "model": model,
        "provider": provider, "service_tier": tier,
        "choices": [{"index": 0, "finish_reason": finish, "native_finish_reason": finish,
                     "message": message}],
        "usage": {"prompt_tokens": prompt, "completion_tokens": completion,
                  "total_tokens": prompt + completion, "cost": cost,
                  "prompt_tokens_details": {"cached_tokens": cached},
                  "completion_tokens_details": {"reasoning_tokens": reasoning}},
    }).encode()


def tool_call(call_id, name, args, raw=None):
    return {"id": call_id, "type": "function",
            "function": {"name": name, "arguments": raw if raw is not None else json.dumps(args)}}


def make_rows(cells):
    rows = []
    for index, (block, depth_value, task, arm) in enumerate(cells, 1):
        context = driver.context_for(block, depth_value, arm)
        rows.append({
            "trial": index, "trial_id": f"trial-{index:03d}", "block": block,
            "depth": depth_value, "task": task, "arm": arm,
            "target": context["target"],
            "context_sha256": driver.sha256_text(driver.compact(context)),
            "user_message_sha256": driver.sha256_text(driver.user_message(arm, task, context)),
        })
    return rows


def make_prereg(cells, budget=1.0, context=24576):
    endpoint = {"pricing_prompt_per_token": 0.00000002,
                "pricing_completion_per_token": 0.0000001}
    settings = driver.build_settings(endpoint)
    settings["budget_usd"] = budget
    settings["max_request_context_bytes"] = context
    tools = {}
    for arm in driver.ARMS:
        t = driver.tools_for(arm)
        tools[arm] = {"sha256": driver.sha256_text(json.dumps(t, sort_keys=True, separators=(",", ":"))),
                      "names": [x["function"]["name"] for x in t]}
    return {"run_id": "test-008", "experiment": "008-depth", "settings": settings,
            "schedule": make_rows(cells),
            "prompts": {"tools": tools, "system_message": driver.SYSTEM_MESSAGE},
            "artifacts": {}, "endpoint_snapshot": {}, "schedule_seed": depth.SEED}


def trial_for(source, block, depth_value, task, arm):
    trial = depth.Trial(source, block, depth_value, arm)
    key = depth.resolve(trial.edges, trial.sink)[0]
    return trial, key


def c_edit_args(source, block, depth_value, task):
    trial, key = trial_for(source, block, depth_value, task, "c")
    handlers = ["up"] if task == "repeat" else ["down", "move"]
    edits = {}
    for h in handlers:
        q = trial.query(key, h)
        if h == "up":
            old, new = "\n    return -1;\n}", "\n    m->selected = -1;\n    return -2;\n}"
        else:
            old = "hmi_model_cancel_touch(m);\n        return -1;"
            new = "hmi_model_cancel_touch(m);\n        m->selected = -1;\n        return -2;"
        edits[h] = {"revision": q["revision"], "old": old, "new": new}
    return key, {"key": key, "edits": edits}


def guarded_edit_args(source, block, depth_value, task):
    trial, key = trial_for(source, block, depth_value, task, "guarded")
    if task == "repeat":
        q = trial.query(key, "up")
        defs = q["definitions"]
        cond = defs[q["outputs"]["event"]][1]
        _, valid, different = defs[cond]
        return key, {"key": key, "edits": {"up": {
            "revision": q["revision"], "when": ["and", valid, ["not", different]],
            "assign": {"selected": -1, "event": -2}}}}
    edits = {}
    for h in ("down", "move"):
        q = trial.query(key, h)
        defs = q["definitions"]
        when = defs[q["outputs"]["pointer_id"]][1]
        edits[h] = {"revision": q["revision"], "when": when,
                    "assign": {"selected": -1, "event": -2}}
    return key, {"key": key, "edits": edits}


class PureAndPromptTests(unittest.TestCase):
    def test_schedule_exact(self):
        rows = driver.build_schedule()
        self.assertEqual(len(rows), 80)
        self.assertEqual([(r["block"], r["depth"], r["task"], r["arm"]) for r in rows],
                         list(depth.schedule()))
        self.assertEqual(set(r["block"] for r in rows), set(range(5)))
        self.assertEqual(set(r["depth"] for r in rows), {1, 2, 4, 8})
        for block in range(5):
            for depth_value in driver.DEPTHS:
                for task in driver.TASKS:
                    group = [r for r in rows if (r["block"], r["depth"], r["task"]) == (block, depth_value, task)]
                    self.assertEqual(sorted(r["arm"] for r in group), ["c", "guarded"])
                    self.assertEqual(len({r["target"] for r in group}), 1)

    def test_prompt_has_entire_context_and_common_explanation_only(self):
        rows = driver.build_schedule()
        self.assertEqual(len(rows[0]["user_message_sha256"]), 64)
        for arm in driver.ARMS:
            self.assertEqual([t["function"]["name"] for t in driver.tools_for(arm)], ["query", "edit"])
            self.assertEqual(len(driver.tools_for(arm)), 2)
        # Context mapping is identical across arms for a block/depth, rendered differently.
        block = 0
        for depth_value in driver.DEPTHS:
            c_ctx = driver.context_for(block, depth_value, "c")
            g_ctx = driver.context_for(block, depth_value, "guarded")
            self.assertEqual(c_ctx["target"], g_ctx["target"])
            self.assertIsInstance(c_ctx["routing"], str)
            self.assertIsInstance(g_ctx["routing"], dict)
            self.assertIn("#define ", driver.user_message("c", "repeat", c_ctx))
            msg = driver.user_message("guarded", "invalidate", g_ctx)
            self.assertIn(g_ctx["target"], msg)
            self.assertIn("src0..src7", msg)
            self.assertIn("Terminal values", msg)
            self.assertIn("down, move, up", msg)
            self.assertIn("second down", msg)
            self.assertNotIn("path length", msg.lower())
            self.assertNotIn("resolved key", msg.lower())
            self.assertNotIn("fixture", msg.lower())

    def test_settings_budget_and_requirements(self):
        endpoint = {"pricing_prompt_per_token": 0.00000002,
                    "pricing_completion_per_token": 0.0000001}
        settings = driver.build_settings(endpoint)
        self.assertEqual(settings["max_tokens"], 2048)
        self.assertEqual(settings["max_calls_per_trial"], 6)
        self.assertEqual(settings["max_total_submissions"], 480)
        self.assertEqual(settings["max_request_context_bytes"], 24576)
        self.assertEqual(settings["model"], "deepseek/deepseek-v4.1-flash-1214")
        self.assertEqual(settings["provider_routing"], {"order": ["relace/prime"], "allow_fallbacks": False})
        self.assertLessEqual(settings["conservative_all_480_calls_bound_usd"], 1.0)
        self.assertAlmostEqual(settings["conservative_per_call_bound_usd"], 0.00180224)
        self.assertEqual(settings["child_tokens_policy"], "no truncation; context-cap trial failure without another call")


class ScopeAndTrialTests(unittest.TestCase):
    def test_c_scope_functions_for_tasks(self):
        source = driver.old.blob(ref_dir() / "hmi_model.c")
        key, args = c_edit_args(source, 0, 1, "repeat")
        trial, tkey = trial_for(source, 0, 1, "repeat", "c")
        trial.query(tkey, "up")
        trial.edit(tkey, args["edits"])
        edited = trial.ws.modules[tkey].source
        grader007.validate_c_scope_functions(source, edited, ("hmi_model_touch_up",))
        with self.assertRaises(ValueError):
            grader007.validate_c_scope_functions(source, edited, ("hmi_model_touch_down",))

    def test_c_scope_rejects_injected_top_level_and_wrong_signature(self):
        source = driver.old.blob(ref_dir() / "hmi_model.c")
        trial, key = trial_for(source, 0, 1, "repeat", "c")
        q = trial.query(key, "up")
        trial.edited = None
        bad = {"up": {"revision": q["revision"], "old": "\n    return -1;\n}",
                      "new": "\n    return -1;\n}\nint evil(void){return 0;}\nint z(void){"}}
        state = driver.new_trial_state("c", source, 0, 1, "repeat")
        state["trial"].query(key, "up")
        res = driver.execute_tool("c", state, "edit", {"key": key, "edits": bad})
        self.assertFalse(res["ok"])
        self.assertEqual(state["trial"].ws.modules[key].source, source)

    def test_strict_json_duplicate_fields_rejected(self):
        with self.assertRaises(ValueError):
            driver._strict_json('{"key":"src0","key":"src1"}')

    def test_edit_scope_stale_replay_and_atomicity(self):
        source = driver.old.blob(ref_dir() / "hmi_model.c")
        state = driver.new_trial_state("c", source, 0, 1, "invalidate")
        key = state["correct_source"]
        qd = driver.dispatch_tool("c", state, "query", {"key": key, "handler": "down"})
        qm = driver.dispatch_tool("c", state, "query", {"key": key, "handler": "move"})
        # Out-of-scope handler edit for invalidate.
        with self.assertRaises(ValueError):
            driver.dispatch_tool("c", state, "edit", {
                "key": key, "edits": {"up": {"revision": qd["revision"], "old": "a", "new": "b"}}})
        before = {k: id(v) for k, v in state["trial"].ws.modules.items()}
        revisions = dict(state["trial"].ws.queries)
        stale = {"key": key, "edits": {
            "down": {"revision": qd["revision"], "old": "a", "new": "b"},
            "move": {"revision": "stale", "old": "a", "new": "b"}}}
        with self.assertRaises(ValueError):
            driver.dispatch_tool("c", state, "edit", stale)
        self.assertEqual(state["trial"].ws.queries, revisions)
        self.assertEqual({k: id(v) for k, v in state["trial"].ws.modules.items()}, before)
        # Accepted invalidate edit updates exactly the target module and closes the trial.
        _, args = c_edit_args(source, 0, 1, "invalidate")
        state2 = driver.new_trial_state("c", source, 0, 1, "invalidate")
        key2 = state2["correct_source"]
        before_others = {k: id(v) for k, v in state2["trial"].ws.modules.items() if k != key2}
        driver.dispatch_tool("c", state2, "query", {"key": key2, "handler": "down"})
        driver.dispatch_tool("c", state2, "query", {"key": key2, "handler": "move"})
        res = driver.execute_tool("c", state2, "edit", args)
        self.assertTrue(res["ok"])
        self.assertTrue(state2["correct_target"])
        self.assertFalse(state2["wrong_target"])
        self.assertTrue(state2["other_modules_unchanged"])
        self.assertEqual({k: id(v) for k, v in state2["trial"].ws.modules.items() if k != key2}, before_others)
        with self.assertRaises(ValueError):
            driver.dispatch_tool("c", state2, "query", {"key": key2, "handler": "up"})

    def test_guarded_scope_and_invalid_edits_rejected(self):
        source = driver.old.blob(ref_dir() / "hmi_model.c")
        state = driver.new_trial_state("guarded", source, 0, 1, "repeat")
        key = state["correct_source"]
        with self.assertRaises(ValueError):
            driver.dispatch_tool("guarded", state, "edit", {
                "key": key, "edits": {"down": {"revision": "x", "when": "v0",
                                               "assign": {"selected": -1}}}})
        q = driver.dispatch_tool("guarded", state, "query", {"key": key, "handler": "up"})
        defs = q["definitions"]
        cond = defs[q["outputs"]["event"]][1]
        _, valid, different = defs[cond]
        bads = [
            {"revision": q["revision"], "when": "unknown", "assign": {"selected": -1}},
            {"revision": q["revision"], "when": ["and", valid], "assign": {"selected": -1}},
            {"revision": q["revision"], "when": valid, "assign": {"selected": -2}},
            {"revision": q["revision"], "when": valid, "assign": {"width": 0}},
            {"revision": "stale", "when": valid, "assign": {"selected": -1}},
        ]
        for edit in bads:
            with self.assertRaises(ValueError):
                driver.dispatch_tool("guarded", state, "edit", {"key": key, "edits": {"up": edit}})

    def test_query_source_accuracy_and_wrong_target_edit(self):
        source = driver.old.blob(ref_dir() / "hmi_model.c")
        trial, key = trial_for(source, 0, 1, "repeat", "guarded")
        wrong = [k for k in trial.ws.modules if k != key][0]
        state = driver.new_trial_state("guarded", source, 0, 1, "repeat")
        driver.dispatch_tool("guarded", state, "query", {"key": wrong, "handler": "up"})
        q = driver.dispatch_tool("guarded", state, "query", {"key": key, "handler": "up"})
        self.assertEqual(state["query_log"][0]["key_matches_source"], False)
        self.assertEqual(state["query_log"][1]["key_matches_source"], True)
        defs = q["definitions"]
        cond = defs[q["outputs"]["event"]][1]
        _, valid, different = defs[cond]
        args = {"key": key, "edits": {"up": {"revision": q["revision"],
                                             "when": ["and", valid, ["not", different]],
                                             "assign": {"selected": -1, "event": -2}}}}
        # Edit the wrong module with a valid edit: correct_target must be False.
        qw = driver.dispatch_tool("guarded", state, "query", {"key": wrong, "handler": "up"})
        defsw = qw["definitions"]
        condw = defsw[qw["outputs"]["event"]][1]
        _, validw, differentw = defsw[condw]
        wrong_args = {"key": wrong, "edits": {"up": {"revision": qw["revision"],
                                                      "when": ["and", validw, ["not", differentw]],
                                                      "assign": {"selected": -1, "event": -2}}}}
        res = driver.execute_tool("guarded", state, "edit", wrong_args)
        self.assertTrue(res["ok"])
        self.assertFalse(state["correct_target"])
        self.assertTrue(state["wrong_target"])
        self.assertIsNone(state["candidate"])
        self.assertTrue(state["other_modules_unchanged"])


class DriverMockTests(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="arcloom008-test-"))
        self.ref = ref_dir()
        self.source = driver.old.blob(self.ref / "hmi_model.c")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _execute(self, prereg, responses):
        calls = []

        def opener(req, timeout):
            body = json.loads(req.data.decode())
            calls.append(body)
            if not responses:
                raise AssertionError("unexpected extra request")
            item = responses.pop(0)
            if isinstance(item, Exception):
                raise item
            return FakeResponse(200, item)

        out = self.root / "sanitized.json"
        state = driver.execute_run(prereg, self.ref, self.root / "private", out,
                                   "test-key", opener=opener)
        return state, calls, out

    def _assert_totals(self, state):
        for trial in state["trials"]:
            calls = trial["calls"]
            raw_total = sum(c["response"]["usage"]["total_tokens"] for c in calls)
            raw_cost = sum(c["response"]["usage"]["cost"] for c in calls)
            self.assertEqual(trial["totals"]["all_turns"]["total_tokens"], raw_total)
            self.assertAlmostEqual(trial["totals"]["all_turns"]["reported_cost_usd"], raw_cost)
            self.assertEqual(trial["totals"]["edit_turn"]["total_tokens"],
                             sum(c["response"]["usage"]["total_tokens"] for c in calls if c["is_edit_turn"]))
            self.assertEqual(trial["totals"]["query_turns"]["total_tokens"],
                             sum(c["response"]["usage"]["total_tokens"] for c in calls if not c["is_edit_turn"]))
        self.assertTrue(driver.verify_aggregates(state)["verified"])

    def test_c_repeat_happy_path_and_first_query_accuracy(self):
        key, args = c_edit_args(self.source, 0, 1, "repeat")
        prereg = make_prereg([(0, 1, "repeat", "c")])
        responses = [envelope([tool_call("q1", "query", {"key": key, "handler": "up"})]),
                     envelope([tool_call("e1", "edit", args)])]
        state, calls, out = self._execute(prereg, responses)
        trial = state["trials"][0]
        self.assertEqual(trial["status"], "edit_accepted")
        self.assertEqual(trial["calls_used"], 2)
        self.assertTrue(trial["edit"]["accepted"])
        self.assertTrue(trial["correct_target"])
        self.assertFalse(trial["wrong_target"])
        self.assertTrue(trial["other_modules_unchanged"])
        self.assertTrue(trial["first_query_source_correct"])
        self.assertEqual(trial["wrong_query_count"], 0)
        self.assertEqual(trial["query_count"], 1)
        self._assert_totals(state)
        self.assertTrue((self.root / "private" / "trial-001-candidate.c").exists())
        text = out.read_text()
        for secret in ("test-key", "gen-secret-id", "SECRET HIDDEN REASONING"):
            self.assertNotIn(secret, text)
        self.assertNotIn("hmi_control_name", text)

    def test_guarded_invalidate_happy_path(self):
        key, args = guarded_edit_args(self.source, 0, 1, "invalidate")
        prereg = make_prereg([(0, 1, "invalidate", "guarded")])
        responses = [
            envelope([tool_call("q1", "query", {"key": key, "handler": "down"})]),
            envelope([tool_call("q2", "query", {"key": key, "handler": "move"})]),
            envelope([tool_call("e1", "edit", args)]),
        ]
        state, calls, _ = self._execute(prereg, responses)
        trial = state["trials"][0]
        self.assertEqual(trial["status"], "edit_accepted")
        self.assertEqual(trial["calls_used"], 3)
        self.assertEqual(sorted(trial["edit"]["handlers"]), ["down", "move"])
        self.assertTrue(trial["correct_target"])
        self.assertTrue(trial["first_query_source_correct"])
        self.assertTrue((self.root / "private" / "trial-001-graph.json").exists())
        self._assert_totals(state)

    def test_wrong_first_query_then_correct_query_and_edit(self):
        trial_obj, key = trial_for(self.source, 0, 1, "repeat", "c")
        wrong = [k for k in trial_obj.ws.modules if k != key][0]
        _, args = c_edit_args(self.source, 0, 1, "repeat")
        prereg = make_prereg([(0, 1, "repeat", "c")])
        responses = [
            envelope([tool_call("q0", "query", {"key": wrong, "handler": "up"})]),
            envelope([tool_call("q1", "query", {"key": key, "handler": "up"})]),
            envelope([tool_call("e1", "edit", args)]),
        ]
        state, calls, _ = self._execute(prereg, responses)
        trial = state["trials"][0]
        self.assertEqual(trial["status"], "edit_accepted")
        self.assertFalse(trial["first_query_source_correct"])
        self.assertEqual(trial["wrong_query_count"], 1)
        self.assertEqual(trial["query_count"], 2)
        self.assertTrue(trial["correct_target"])

    def test_wrong_final_target_is_failure_and_not_graded_candidate(self):
        trial_obj, key = trial_for(self.source, 0, 1, "repeat", "guarded")
        wrong = [k for k in trial_obj.ws.modules if k != key][0]
        q = trial_obj.query(wrong, "up")
        defs = q["definitions"]
        cond = defs[q["outputs"]["event"]][1]
        _, valid, different = defs[cond]
        args = {"key": wrong, "edits": {"up": {"revision": q["revision"],
                                               "when": ["and", valid, ["not", different]],
                                               "assign": {"selected": -1, "event": -2}}}}
        prereg = make_prereg([(0, 1, "repeat", "guarded")])
        responses = [envelope([tool_call("q1", "query", {"key": wrong, "handler": "up"})]),
                     envelope([tool_call("e1", "edit", args)])]
        state, calls, _ = self._execute(prereg, responses)
        self.assertEqual(state["trials"][0]["status"], "edit_wrong_target")
        self.assertTrue(state["trials"][0]["wrong_target"])
        self.assertFalse(state["trials"][0]["correct_target"])
        self.assertFalse((self.root / "private" / "trial-001-graph.json").exists())

    def test_invalid_edit_stops_without_retry(self):
        key, args = c_edit_args(self.source, 0, 1, "repeat")
        # Out-of-scope move handler on repeat.
        bad = {"key": key, "edits": {"move": args["edits"]["up"]}}
        prereg = make_prereg([(0, 1, "repeat", "c")])
        responses = [envelope([tool_call("q1", "query", {"key": key, "handler": "up"})]),
                     envelope([tool_call("e1", "edit", bad)])]
        state, calls, _ = self._execute(prereg, responses)
        trial = state["trials"][0]
        self.assertEqual(len(calls), 2)
        self.assertEqual(trial["status"], "edit_rejected")
        self.assertFalse(trial["edit"]["accepted"])
        self.assertFalse(trial["correct_target"])
        self.assertEqual(trial["calls_used"], 2)

    def test_model_mismatch_budget_and_duplicate_guard(self):
        prereg = make_prereg([(0, 1, "repeat", "c"), (0, 1, "repeat", "guarded")])
        state, calls, _ = self._execute(prereg, [envelope([], provider="Other")])
        self.assertEqual(len(calls), 1)
        self.assertTrue(state["aborted"])
        self.assertEqual(state["trials"][0]["status"], "failed")
        self.assertEqual(state["trials"][1]["status"], "unattempted")
        self.setUp()
        prereg_b = make_prereg([(0, 1, "repeat", "c")], budget=1e-9)
        state, calls, _ = self._execute(prereg_b, [])
        self.assertEqual(len(calls), 0)
        self.assertEqual(state["attempted_submissions"], 0)
        self.assertTrue(state["aborted"])
        with self.assertRaises(FileExistsError):
            driver.execute_run(prereg_b, self.ref, self.root / "private", self.root / "out.json",
                               "test-key", opener=lambda *a, **k: FakeResponse(200, envelope([])))

    def test_context_cap_fails_trial_without_request(self):
        prereg = make_prereg([(0, 1, "repeat", "c")], context=10)
        state, calls, _ = self._execute(prereg, [])
        self.assertEqual(len(calls), 0)
        self.assertEqual(state["trials"][0]["status"], "context_cap_exceeded")
        self.assertEqual(state["attempted_submissions"], 0)
        self.assertFalse(state["aborted"])

    def test_six_call_limit_without_edit(self):
        trial_obj, key = trial_for(self.source, 0, 1, "repeat", "guarded")
        prereg = make_prereg([(0, 1, "repeat", "guarded")])
        responses = [envelope([tool_call(f"q{i}", "query", {"key": key, "handler": "up"})])
                     for i in range(6)]
        state, calls, _ = self._execute(prereg, responses)
        self.assertEqual(len(calls), 6)
        self.assertEqual(state["trials"][0]["status"], "no_edit")
        self.assertEqual(state["trials"][0]["calls_used"], 6)
        self.assertTrue(state["trials"][0]["first_query_source_correct"])
        self.assertEqual(state["trials"][0]["wrong_query_count"], 0)


class IsolationAndGraderTests(unittest.TestCase):
    def test_sandbox_blocks_host_access_and_writes(self):
        escape = pathlib.Path("/home/lbarjak/.hermes/cache/scratch/arcloom008-escape-test")
        if escape.exists():
            escape.unlink()
        candidate = r'''
#include <stdio.h>
#include <stdlib.h>
int main(void) {
    int flags = 0;
    if (getenv("OPENROUTER_API_KEY") != NULL) flags |= 1;
    FILE *f = fopen("/home/lbarjak/.hermes/cache/scratch/arcloom008-escape-test", "w");
    if (f != NULL) { fputs("x", f); fclose(f); flags |= 2; }
    if (fopen("/etc/passwd", "r") != NULL) flags |= 4;
    printf("0 0 0 0 0 0 %d\n", flags);
    return 0;
}
'''
        state = dict.fromkeys(FIELDS, 0)
        cases = [(state, ("clear", 0, 0, 0), (state, 0))]
        result = sgrader.run_sandboxed(candidate, "int harness_unused;\n", cases, is_c=False)
        self.assertTrue(result["compiled"], result)
        self.assertEqual(result["passed"], 1, result)
        self.assertFalse(escape.exists())

    def test_preflight_controls_and_routes(self):
        controls = driver.preflight_controls(ref_dir())
        self.assertEqual(controls["tasks"]["repeat"]["scaling_cases"], 5769)
        self.assertEqual(controls["tasks"]["repeat"]["scaling_baseline_differences"], 28)
        self.assertEqual(controls["tasks"]["invalidate"]["scaling_cases"], 6317)
        self.assertEqual(controls["tasks"]["invalidate"]["scaling_baseline_differences"], 245)
        self.assertEqual(controls["routing_assertions"], 40)
        self.assertEqual(len(controls["layouts"]), 5)
        for layout in controls["layouts"].values():
            self.assertEqual(layout["edges"], 38)
            self.assertEqual(layout["path_lengths"], [1, 2, 4, 8])
            self.assertEqual(layout["all_path_lengths"], [1, 1, 2, 2, 4, 4, 8, 8])
            self.assertEqual(layout["terminal_keys"], 8)
        for arm in driver.ARMS:
            for task in driver.TASKS:
                key = task + "-" + arm
                self.assertTrue(controls["controls"][key]["first_edit_correct"], key)
                self.assertEqual(controls["controls"][key]["passed_cases"],
                                 controls["controls"][key]["total_cases"])
                if arm == "guarded":
                    self.assertEqual(controls["controls"][key]["evaluator_mismatches"], 0)
                    self.assertEqual(controls["controls"][key]["evaluator_generated_c_mismatches"], 0)


if __name__ == "__main__":
    unittest.main()
