"""Local mock-only tests for Experiment 007 driver, scope/grader guards, isolation,
budget/identity and duplicate-run safeguards. No paid provider calls are made.
"""
import json
import os
import pathlib
import shutil
import tempfile
import unittest

import live_driver as driver
import grader007
import scaling
import sandbox_grader as sgrader

FIELDS = sgrader.FIELDS


def ref_dir():
    value = os.environ.get("ARCLOOM007_REFERENCE_DIR") or os.environ.get("ARCLOOM005_REFERENCE_DIR")
    if not value or not pathlib.Path(value).is_dir():
        raise unittest.SkipTest("set ARCLOOM007_REFERENCE_DIR to pinned v1.3.0 hmi_model files")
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
             tier="priority", finish="tool_calls", cost=0.00004, prompt=400, completion=100,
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
    for index, (block, size, task, arm) in enumerate(cells, 1):
        entries = scaling.catalog(size, block)
        rows.append({
            "trial": index, "trial_id": f"trial-{index:03d}", "block": block,
            "size": size, "task": task, "arm": arm,
            "catalog_sha256": driver.sha256_text(driver.compact([list(e) for e in entries])),
            "user_message_sha256": driver.sha256_text(driver.user_message(task, entries)),
            "catalog_entries": len(entries),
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
    return {"run_id": "test-007", "experiment": "007-scaling", "settings": settings,
            "schedule": make_rows(cells), "prompts": {"tools": tools}, "artifacts": {},
            "endpoint_snapshot": {}, "schedule_seed": scaling.SEED}


def c_edit_args(source, size, block, handler="up", task="repeat"):
    ws = scaling.Workspace(source, size, block, "c")
    key = dict(ws.catalog)["panel00"]
    q = ws.query(key, handler)
    if handler == "up":
        old, new = "\n    return -1;\n}", "\n    m->selected = -1;\n    return -2;\n}"
    else:
        old = "hmi_model_cancel_touch(m);\n        return -1;"
        new = "hmi_model_cancel_touch(m);\n        m->selected = -1;\n        return -2;"
    return {"key": key, "edits": {handler: {"revision": q["revision"], "old": old, "new": new}}}


def guarded_edit_args(source, size, block, task="repeat"):
    ws = scaling.Workspace(source, size, block, "guarded")
    key = dict(ws.catalog)["panel00"]
    if task == "repeat":
        q = ws.query(key, "up")
        defs = q["definitions"]
        cond = defs[q["outputs"]["event"]][1]
        _, valid, different = defs[cond]
        return {"key": key, "edits": {"up": {"revision": q["revision"],
                                             "when": ["and", valid, ["not", different]],
                                             "assign": {"selected": -1, "event": -2}}}}
    edits = {}
    for h in ("down", "move"):
        q = ws.query(key, h)
        defs = q["definitions"]
        when = defs[q["outputs"]["pointer_id"]][1]
        edits[h] = {"revision": q["revision"], "when": when,
                    "assign": {"selected": -1, "event": -2}}
    return {"key": key, "edits": edits}


class PureAndScopeTests(unittest.TestCase):
    def test_schedule_and_pairing_exact(self):
        rows = driver.build_schedule()
        self.assertEqual(len(rows), 80)
        self.assertEqual([(r["block"], r["size"], r["task"], r["arm"]) for r in rows],
                         list(scaling.schedule()))
        for block in range(5):
            for size in scaling.SIZES:
                for task in scaling.TASKS:
                    group = [r for r in rows if (r["block"], r["size"], r["task"]) == (block, size, task)]
                    self.assertEqual(sorted(r["arm"] for r in group), ["c", "guarded"])
                    self.assertEqual(len({(r["catalog_sha256"], r["user_message_sha256"]) for r in group}), 1)

    def test_prompt_and_tool_shape(self):
        rows = driver.build_schedule()
        self.assertEqual(rows[0]["catalog_entries"], len(scaling.catalog(rows[0]["size"], 0)))
        self.assertEqual(len(driver.tools_for("c")), 2)
        self.assertEqual(len(driver.tools_for("guarded")), 2)
        self.assertEqual([t["function"]["name"] for t in driver.tools_for("c")], ["query", "edit"])
        msg = driver.user_message("invalidate", scaling.catalog(1, 0))
        key = dict(scaling.catalog(1, 0))["panel00"]
        self.assertIn("panel00", msg)
        self.assertIn(key, msg)
        self.assertIn("down, move, up", msg)
        self.assertIn("second down", msg)
        self.assertNotIn("fixture", msg.lower())

    def test_budget_bound_under_cap(self):
        endpoint = {"pricing_prompt_per_token": 0.00000002,
                    "pricing_completion_per_token": 0.0000001}
        settings = driver.build_settings(endpoint)
        self.assertEqual(settings["max_tokens"], 2048)
        self.assertEqual(settings["max_calls_per_trial"], 6)
        self.assertEqual(settings["max_total_submissions"], 480)
        self.assertEqual(settings["max_request_context_bytes"], 24576)
        self.assertLessEqual(settings["conservative_all_480_calls_bound_usd"], 1.0)
        self.assertAlmostEqual(settings["conservative_per_call_bound_usd"], 0.00180224)

    def test_c_scope_functions_for_tasks(self):
        source = driver.old.blob(ref_dir() / "hmi_model.c")
        edit_up = c_edit_args(source, 1, 0, "up", "repeat")
        # Apply repeat control through Workspace to obtain edited source.
        ws = scaling.Workspace(source, 1, 0, "c")
        ws.query(edit_up["key"], "up")
        ws.edit(edit_up["key"], edit_up["edits"])
        edited = ws.modules[edit_up["key"]].source
        grader007.validate_c_scope_functions(source, edited, ("hmi_model_touch_up",))
        with self.assertRaises(ValueError):
            grader007.validate_c_scope_functions(source, edited, ("hmi_model_touch_down",))
        # Invalidation edit touches down and move.
        ws2 = scaling.Workspace(source, 1, 0, "c")
        key = dict(ws2.catalog)["panel00"]
        edits = {}
        for h in ("down", "move"):
            q = ws2.query(key, h)
            edits[h] = {"revision": q["revision"],
                        "old": "hmi_model_cancel_touch(m);\n        return -1;",
                        "new": "hmi_model_cancel_touch(m);\n        m->selected = -1;\n        return -2;"}
        ws2.edit(key, edits)
        edited_inv = ws2.modules[key].source
        grader007.validate_c_scope_functions(source, edited_inv,
                                             ("hmi_model_touch_down", "hmi_model_touch_move"))
        with self.assertRaises(ValueError):
            grader007.validate_c_scope_functions(source, edited_inv, ("hmi_model_touch_up",))

    def test_c_scope_rejects_injected_top_level_and_wrong_signature(self):
        source = driver.old.blob(ref_dir() / "hmi_model.c")
        ws = scaling.Workspace(source, 1, 0, "c")
        key = dict(ws.catalog)["panel00"]
        q = ws.query(key, "up")
        bad = {"up": {"revision": q["revision"], "old": "\n    return -1;\n}",
                      "new": "\n    return -1;\n}\nint evil(void){return 0;}\nint z(void){"}}
        ws2 = scaling.Workspace(source, 1, 0, "c")
        ws2.query(key, "up")
        ws2.edit(key, bad)
        with self.assertRaises(ValueError):
            grader007.validate_c_scope_functions(source, ws2.modules[key].source, ("hmi_model_touch_up",))

    def test_strict_json_duplicate_fields_rejected(self):
        with self.assertRaises(ValueError):
            driver._strict_json('{"key":"a","key":"b"}')

    def test_workspace_scope_and_stale_multi_edit_atomic(self):
        source = driver.old.blob(ref_dir() / "hmi_model.c")
        state = driver.new_trial_state("c", source, 1, 0, "invalidate")
        key = state["target_key"]
        qd = driver.dispatch_tool("c", state, "query", {"key": key, "handler": "down"})
        qm = driver.dispatch_tool("c", state, "query", {"key": key, "handler": "move"})
        with self.assertRaises(ValueError):
            driver.dispatch_tool("c", state, "edit", {
                "key": key, "edits": {"up": {"revision": qd["revision"], "old": "a", "new": "b"}}})
        before = {k: id(v) for k, v in state["ws"].modules.items()}
        revisions = dict(state["ws"].queries)
        stale = {"key": key, "edits": {
            "down": {"revision": qd["revision"], "old": "a", "new": "b"},
            "move": {"revision": "stale", "old": "a", "new": "b"}}}
        with self.assertRaises(ValueError):
            driver.dispatch_tool("c", state, "edit", stale)
        self.assertEqual(state["ws"].queries, revisions)
        self.assertEqual({k: id(v) for k, v in state["ws"].modules.items()}, before)

    def test_guarded_scope_and_invalid_edits_rejected(self):
        source = driver.old.blob(ref_dir() / "hmi_model.c")
        state = driver.new_trial_state("guarded", source, 1, 0, "repeat")
        key = state["target_key"]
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

    def test_wrong_target_and_other_modules(self):
        source = driver.old.blob(ref_dir() / "hmi_model.c")
        state = driver.new_trial_state("guarded", source, 3, 0, "repeat")
        key = state["target_key"]
        wrong = [k for k in state["ws"].modules if k != key][0]
        q = driver.dispatch_tool("guarded", state, "query", {"key": wrong, "handler": "up"})
        defs = q["definitions"]
        cond = defs[q["outputs"]["event"]][1]
        _, valid, different = defs[cond]
        res = driver.execute_tool("guarded", state, "edit", {
            "key": wrong, "edits": {"up": {"revision": q["revision"],
                                            "when": ["and", valid, ["not", different]],
                                            "assign": {"selected": -1, "event": -2}}}})
        self.assertTrue(res["ok"])
        self.assertTrue(state["wrong_target"])
        self.assertTrue(state["other_modules_unchanged"])
        self.assertIsNone(state["candidate"])


class DriverMockTests(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="arcloom007-test-"))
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
            edit_calls = [c for c in calls if c["is_edit_turn"]]
            query_calls = [c for c in calls if not c["is_edit_turn"]]
            self.assertEqual(trial["totals"]["edit_turn"]["total_tokens"],
                             sum(c["response"]["usage"]["total_tokens"] for c in edit_calls))
            self.assertEqual(trial["totals"]["query_turns"]["total_tokens"],
                             sum(c["response"]["usage"]["total_tokens"] for c in query_calls))
        self.assertTrue(driver.verify_aggregates(state)["verified"])

    def test_c_repeat_happy_path(self):
        args = c_edit_args(self.source, 1, 0, "up", "repeat")
        prereg = make_prereg([(0, 1, "repeat", "c")])
        responses = [envelope([tool_call("q1", "query", {"key": args["key"], "handler": "up"})]),
                     envelope([tool_call("e1", "edit", args)])]
        state, calls, out = self._execute(prereg, responses)
        trial = state["trials"][0]
        self.assertEqual(trial["status"], "edit_accepted")
        self.assertEqual(trial["calls_used"], 2)
        self.assertEqual(trial["edit"]["accepted"], True)
        self.assertTrue(trial["other_modules_unchanged"])
        self._assert_totals(state)
        self.assertEqual(calls[1]["messages"][2]["role"], "assistant")
        self.assertEqual(calls[1]["messages"][3]["role"], "tool")
        self.assertTrue((self.root / "private" / "trial-001-candidate.c").exists())
        text = out.read_text()
        for secret in ("test-key", "gen-secret-id", "SECRET HIDDEN REASONING"):
            self.assertNotIn(secret, text)
        self.assertNotIn("hmi_control_name", text)

    def test_guarded_repeat_happy_path(self):
        args = guarded_edit_args(self.source, 1, 0, "repeat")
        key = args["key"]
        prereg = make_prereg([(0, 1, "repeat", "guarded")])
        responses = [envelope([tool_call("q1", "query", {"key": key, "handler": "up"})]),
                     envelope([tool_call("e1", "edit", args)])]
        state, calls, out = self._execute(prereg, responses)
        trial = state["trials"][0]
        self.assertEqual(trial["status"], "edit_accepted")
        self.assertEqual(trial["calls_used"], 2)
        self.assertTrue((self.root / "private" / "trial-001-graph.json").exists())
        self._assert_totals(state)

    def test_invalidate_multi_handler_edit(self):
        source = self.source
        args = guarded_edit_args(source, 1, 0, "invalidate")
        key = args["key"]
        prereg = make_prereg([(0, 1, "invalidate", "guarded")])
        responses = [
            envelope([tool_call("q1", "query", {"key": key, "handler": "down"})]),
            envelope([tool_call("q2", "query", {"key": key, "handler": "move"})]),
            envelope([tool_call("e1", "edit", args)]),
        ]
        state, calls, _ = self._execute(prereg, responses)
        self.assertEqual(state["trials"][0]["status"], "edit_accepted")
        self.assertEqual(state["trials"][0]["calls_used"], 3)
        self.assertEqual(sorted(state["trials"][0]["edit"]["handlers"]), ["down", "move"])
        self._assert_totals(state)

    def test_wrong_target_is_failure_and_not_graded_candidate(self):
        state0 = driver.new_trial_state("guarded", self.source, 3, 0, "repeat")
        key = state0["target_key"]
        wrong = [k for k in state0["ws"].modules if k != key][0]
        ws = scaling.Workspace(self.source, 3, 0, "guarded")
        q = ws.query(wrong, "up")
        defs = q["definitions"]
        cond = defs[q["outputs"]["event"]][1]
        _, valid, different = defs[cond]
        args = {"key": wrong, "edits": {"up": {"revision": q["revision"],
                                               "when": ["and", valid, ["not", different]],
                                               "assign": {"selected": -1, "event": -2}}}}
        prereg = make_prereg([(0, 3, "repeat", "guarded")])
        responses = [envelope([tool_call("q1", "query", {"key": wrong, "handler": "up"})]),
                     envelope([tool_call("e1", "edit", args)])]
        state, calls, _ = self._execute(prereg, responses)
        self.assertEqual(state["trials"][0]["status"], "edit_wrong_target")
        self.assertTrue(state["trials"][0]["wrong_target"])
        self.assertFalse((self.root / "private" / "trial-001-graph.json").exists())

    def test_model_mismatch_and_budget_and_duplicate_guard(self):
        prereg = make_prereg([(0, 1, "repeat", "c"), (0, 1, "repeat", "guarded")])
        state, calls, _ = self._execute(prereg, [envelope([], provider="Other")])
        self.assertEqual(len(calls), 1)
        self.assertTrue(state["aborted"])
        self.assertEqual(state["trials"][0]["status"], "failed")
        self.assertEqual(state["trials"][1]["status"], "unattempted")
        # Fresh directory for budget test.
        self.setUp()
        prereg_b = make_prereg([(0, 1, "repeat", "c")], budget=1e-9)
        state, calls, _ = self._execute(prereg_b, [])
        self.assertEqual(len(calls), 0)
        self.assertEqual(state["attempted_submissions"], 0)
        self.assertTrue(state["aborted"])
        # Duplicate-run refusal against an existing claimed private directory.
        priv = self.root / "private"
        with self.assertRaises(FileExistsError):
            driver.execute_run(prereg_b, self.ref, priv, self.root / "out.json", "test-key",
                               opener=lambda *a, **k: FakeResponse(200, envelope([])))

    def test_context_cap_fails_trial_without_request(self):
        prereg = make_prereg([(0, 1, "repeat", "c")], context=10)
        state, calls, _ = self._execute(prereg, [])
        self.assertEqual(len(calls), 0)
        self.assertEqual(state["trials"][0]["status"], "context_cap_exceeded")
        self.assertEqual(state["attempted_submissions"], 0)
        self.assertFalse(state["aborted"])

    def test_six_call_limit_without_edit(self):
        key = dict(scaling.catalog(1, 0))["panel00"]
        prereg = make_prereg([(0, 1, "repeat", "guarded")])
        responses = [envelope([tool_call(f"q{i}", "query", {"key": key, "handler": "up"})])
                     for i in range(6)]
        state, calls, _ = self._execute(prereg, responses)
        self.assertEqual(len(calls), 6)
        self.assertEqual(state["trials"][0]["status"], "no_edit")
        self.assertEqual(state["trials"][0]["calls_used"], 6)


class IsolationAndGraderTests(unittest.TestCase):
    def test_sandbox_blocks_host_access_and_writes(self):
        escape = pathlib.Path("/home/lbarjak/.hermes/cache/scratch/arcloom007-escape-test")
        if escape.exists():
            escape.unlink()
        candidate = r'''
#include <stdio.h>
#include <stdlib.h>
int main(void) {
    int flags = 0;
    if (getenv("OPENROUTER_API_KEY") != NULL) flags |= 1;
    FILE *f = fopen("/home/lbarjak/.hermes/cache/scratch/arcloom007-escape-test", "w");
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

    def test_preflight_controls_counts_and_cleanup(self):
        controls = driver.preflight_controls(ref_dir())
        self.assertEqual(controls["tasks"]["repeat"]["scaling_cases"], 5769)
        self.assertEqual(controls["tasks"]["repeat"]["scaling_baseline_differences"], 28)
        self.assertEqual(controls["tasks"]["invalidate"]["scaling_cases"], 6317)
        self.assertEqual(controls["tasks"]["invalidate"]["scaling_baseline_differences"], 245)
        for task in scaling.TASKS:
            self.assertGreater(controls["tasks"][task]["extra_cases"], 0)
            self.assertGreater(controls["tasks"][task]["extra_baseline_differences"], 0)
        for arm in driver.ARMS:
            for task in scaling.TASKS:
                key = task + "-" + arm
                self.assertTrue(controls["controls"][key]["first_edit_correct"], key)
                self.assertEqual(controls["controls"][key]["passed_cases"],
                                 controls["controls"][key]["total_cases"])
                if arm == "guarded":
                    self.assertEqual(controls["controls"][key]["evaluator_mismatches"], 0)
                    self.assertEqual(controls["controls"][key]["evaluator_generated_c_mismatches"], 0)


if __name__ == "__main__":
    unittest.main()
