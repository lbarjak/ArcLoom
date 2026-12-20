"""Local mock-only tests for Experiment 006 driver, guarded/semantic/C tool scope,
correct per-call totals aggregation and isolated grading. No paid calls are made.
"""
import json
import os
import pathlib
import shutil
import tempfile
import unittest

import live_driver as driver
import sandbox_grader as grader
from interface import FIELDS, Program


def ref_dir():
    value = os.environ.get("ARCLOOM006_REFERENCE_DIR") or os.environ.get("ARCLOOM005_REFERENCE_DIR")
    if not value or not pathlib.Path(value).is_dir():
        raise unittest.SkipTest("set ARCLOOM006_REFERENCE_DIR to pinned v1.3.0 hmi_model files")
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
             tier="priority", finish="tool_calls", cost=0.00002, prompt=100, completion=50,
             reasoning=20, cached=10):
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


def tool_call(call_id, name, args):
    return {"id": call_id, "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}


def schedule_for(arms):
    return [{"trial": i + 1, "trial_id": f"trial-{i + 1:03d}", "block": 1,
             "position": i + 1, "arm": arm} for i, arm in enumerate(arms)]


def make_prereg(schedule, budget=1.0):
    endpoint = {"pricing_prompt_per_token": 0.00000002,
                "pricing_completion_per_token": 0.0000001}
    settings = driver.build_settings(endpoint)
    settings["budget_usd"] = budget
    return {"run_id": "test-006", "experiment": "006-compact", "settings": settings,
            "schedule": schedule, "artifacts": {}, "endpoint_snapshot": {}, "prompts": {},
            "schedule_seed": 1}


def c_edit_args(reference):
    source = driver.old.blob(reference / "hmi_model.c")
    session = driver.old.CSession(source)
    q = session.dispatch({"method": "query", "function": "hmi_model_touch_up"})
    return {"function": "hmi_model_touch_up", "revision": q["revision"],
            "old": "\n    return -1;\n}",
            "new": "\n    m->selected = HMI_SELECTION_NONE;\n    return -2;\n}"}


def semantic_fixture_args():
    p = Program()
    args = {"handler": "up", "changes": {}}
    q = driver.pilot.semantic(p, {"method": "query", "handler": "up",
                                  "roots": ["selected", "event"]})
    _, condition, hit, selected = q["outputs"]["selected"]
    _, eligible, different = condition
    changes = {name: ["select", eligible, ["select", different, hit, repeat], other]
               for name, repeat, other in [("event", -2, -1), ("selected", -1, selected)]}
    return {"handler": "up", "revision": q["revision"], "changes": changes}


def guarded_fixture_args():
    p = Program()
    api = driver.guarded_mod.Guarded(p)
    view = api.query(["selected", "event"])
    defs = view["definitions"]
    _, cond, _, _ = defs[view["outputs"]["selected"]]
    _, valid, different = defs[cond]
    return {"revision": view["revision"], "when": ["and", valid, ["not", different]],
            "assign": {"selected": -1, "event": -2}}


class PureTests(unittest.TestCase):
    def test_complete_blocks_and_determinism(self):
        one = driver.build_schedule(777)
        two = driver.build_schedule(777)
        self.assertEqual(one, two)
        self.assertEqual(len(one), 15)
        for block in range(1, 6):
            arms = [r["arm"] for r in one if r["block"] == block]
            self.assertEqual(sorted(arms), ["c", "guarded", "semantic"])

    def test_all_arms_have_equivalent_query_and_edit_tools(self):
        for arm in ("c", "semantic", "guarded"):
            tools = driver.tools_for(arm)
            self.assertEqual([t["function"]["name"] for t in tools], ["query", "edit"])

    def test_nested_usage_aggregation_is_correct(self):
        calls = [
            {"response": {"usage": {"prompt_tokens": 100, "completion_tokens": 50,
                                    "total_tokens": 150, "cost": 0.0001,
                                    "prompt_tokens_details": {"cached_tokens": 10},
                                    "completion_tokens_details": {"reasoning_tokens": 20}}}},
            {"response": {"usage": {"prompt_tokens": 200, "completion_tokens": 70,
                                    "total_tokens": 270, "cost": 0.0002,
                                    "prompt_tokens_details": {"cached_tokens": 30},
                                    "completion_tokens_details": {"reasoning_tokens": 40}}}},
        ]
        totals = driver.aggregate_usage(calls)
        self.assertEqual(totals["prompt_tokens"], 300)
        self.assertEqual(totals["completion_tokens"], 120)
        self.assertEqual(totals["total_tokens"], 420)
        self.assertEqual(totals["reasoning_tokens"], 60)
        self.assertEqual(totals["cached_tokens"], 40)
        self.assertAlmostEqual(totals["reported_cost_usd"], 0.0003)
        self.assertEqual(totals["missing_fields"], [])

    def test_guarded_rejections_and_scope(self):
        self.assertEqual(driver.guarded_rejection_count(), 9)
        state = driver.new_session_state("guarded", "")
        with self.assertRaises(ValueError):
            driver.dispatch_tool("guarded", state, "query", {"roots": ["width"]})
        with self.assertRaises(ValueError):
            driver.dispatch_tool("guarded", state, "query", {"roots": ["selected", "selected"]})
        view = driver.dispatch_tool("guarded", state, "query", {"roots": ["selected", "event"]})
        with self.assertRaises(ValueError):
            driver.dispatch_tool("guarded", state, "edit", {
                "revision": "stale", "when": "x", "assign": {"selected": -1}})
        with self.assertRaises(ValueError):
            driver.dispatch_tool("guarded", state, "edit", {
                "revision": view["revision"], "when": "unknown", "assign": {"selected": -1}})
        with self.assertRaises(ValueError):
            driver.dispatch_tool("guarded", state, "edit", {
                "revision": view["revision"], "when": "v0", "assign": {"width": -1}})

    def test_c_and_semantic_scope_rejections(self):
        state_c = driver.new_session_state("c", driver.old.blob(ref_dir() / "hmi_model.c"))
        with self.assertRaises(ValueError):
            driver.dispatch_tool("c", state_c, "query", {"function": "hmi_model_touch_down"})
        with self.assertRaises(ValueError):
            driver.dispatch_tool("c", state_c, "edit", {
                "function": "hmi_model_touch_down", "revision": "x", "old": "a", "new": "b"})
        state_s = driver.new_session_state("semantic", "")
        with self.assertRaises(ValueError):
            driver.dispatch_tool("semantic", state_s, "query", {"handler": "down", "roots": ["selected"]})
        with self.assertRaises(ValueError):
            driver.dispatch_tool("semantic", state_s, "query", {"handler": "up", "roots": ["width"]})
        with self.assertRaises(ValueError):
            driver.dispatch_tool("semantic", state_s, "edit", {
                "handler": "up", "revision": "x", "changes": {"selected": {"const": -1},
                                                               "width": {"const": 0}}})

    def test_c_scope_validator_rejects_outside_changes(self):
        source = driver.old.blob(ref_dir() / "hmi_model.c")
        bad = source.replace("return -1;\n}\n\nint hmi_model_touch_cancel",
                             "return -1;\n}\nint evil(void) { return 0; }\n\nint hmi_model_touch_cancel", 1)
        with self.assertRaises(ValueError):
            grader.validate_c_scope(source, bad)


class DriverMockTests(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="arcloom006-test-"))
        self.ref = ref_dir()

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

    def _assert_totals_match_raw(self, state):
        for trial in state["trials"]:
            calls = trial["calls"]
            raw_total = sum(c["response"]["usage"]["total_tokens"] for c in calls)
            raw_prompt = sum(c["response"]["usage"]["prompt_tokens"] for c in calls)
            raw_completion = sum(c["response"]["usage"]["completion_tokens"] for c in calls)
            raw_cost = sum(c["response"]["usage"]["cost"] for c in calls)
            self.assertEqual(trial["totals"]["all_turns"]["total_tokens"], raw_total)
            self.assertEqual(trial["totals"]["all_turns"]["prompt_tokens"], raw_prompt)
            self.assertEqual(trial["totals"]["all_turns"]["completion_tokens"], raw_completion)
            self.assertAlmostEqual(trial["totals"]["all_turns"]["reported_cost_usd"], raw_cost)
            edit_calls = [c for c in calls if c["is_edit_turn"]]
            self.assertEqual(trial["totals"]["edit_turn"]["total_tokens"],
                             sum(c["response"]["usage"]["total_tokens"] for c in edit_calls))
        verification = driver.verify_aggregates(state)
        self.assertTrue(verification["verified"])

    def test_guarded_query_then_edit_path(self):
        edit_args = guarded_fixture_args()
        prereg = make_prereg(schedule_for(["guarded"]))
        responses = [envelope([tool_call("q1", "query", {"roots": ["selected", "event"]})]),
                     envelope([tool_call("e1", "edit", edit_args)])]
        state, calls, out = self._execute(prereg, responses)
        trial = state["trials"][0]
        self.assertEqual(trial["status"], "edit_accepted")
        self.assertEqual(len(calls), 2)
        self.assertEqual(trial["edit"]["accepted"], True)
        self.assertEqual(trial["calls"][0]["is_edit_turn"], False)
        self.assertEqual(trial["calls"][1]["is_edit_turn"], True)
        self.assertGreater(trial["calls"][1]["tool_argument_bytes"], 0)
        self._assert_totals_match_raw(state)
        self.assertEqual(calls[1]["messages"][2]["role"], "assistant")
        self.assertEqual(calls[1]["messages"][3]["role"], "tool")
        self.assertEqual(calls[1]["provider"], {"order": ["relace/prime"], "allow_fallbacks": False})
        self.assertTrue((self.root / "private" / "trial-001-graph.json").exists())
        text = out.read_text()
        for secret in ("test-key", "gen-secret-id", "SECRET HIDDEN REASONING"):
            self.assertNotIn(secret, text)

    def test_semantic_and_c_query_edit_paths(self):
        for arm in ("semantic", "c"):
            self.setUp()
            if arm == "semantic":
                edit_args = semantic_fixture_args()
                query_args = {"handler": "up", "roots": ["selected", "event"]}
            else:
                edit_args = c_edit_args(self.ref)
                query_args = {"function": "hmi_model_touch_up"}
            prereg = make_prereg(schedule_for([arm]))
            responses = [envelope([tool_call("q1", "query", query_args)]),
                         envelope([tool_call("e1", "edit", edit_args)])]
            state, calls, out = self._execute(prereg, responses)
            self.assertEqual(state["trials"][0]["status"], "edit_accepted", arm)
            self.assertEqual(len(calls), 2)
            self._assert_totals_match_raw(state)
            if arm == "c":
                text = out.read_text()
                self.assertNotIn("hmi_control_name", text)
                self.assertNotIn("#include \"hmi_model.h\"", text)
                self.assertTrue((self.root / "private" / "trial-001-candidate.c").exists())

    def test_invalid_guarded_edit_rejected_and_stops_without_retry(self):
        edit = tool_call("e1", "edit", {"revision": "stale", "when": "x",
                                        "assign": {"selected": -1}})
        prereg = make_prereg(schedule_for(["guarded"]))
        state, calls, _ = self._execute(prereg, [envelope([edit])])
        self.assertEqual(len(calls), 1)
        self.assertEqual(state["trials"][0]["status"], "edit_rejected")
        self.assertEqual(state["trials"][0]["calls_used"], 1)
        self._assert_totals_match_raw(state)

    def test_model_mismatch_aborts_remaining(self):
        prereg = make_prereg(schedule_for(["guarded", "c"]))
        state, calls, _ = self._execute(prereg, [envelope([], provider="Other")])
        self.assertEqual(len(calls), 1)
        self.assertTrue(state["aborted"])
        self.assertEqual(state["attempted_submissions"], 1)
        self.assertEqual(state["trials"][0]["status"], "failed")
        self.assertEqual(state["trials"][1]["status"], "unattempted")
        self.assertIn("aborted", state["trials"][1]["reason"])

    def test_budget_stops_before_request(self):
        prereg = make_prereg(schedule_for(["guarded"]), budget=1e-9)
        state, calls, _ = self._execute(prereg, [])
        self.assertEqual(len(calls), 0)
        self.assertEqual(state["attempted_submissions"], 0)
        self.assertTrue(state["aborted"])
        self.assertEqual(state["trials"][0]["status"], "failed")

    def test_five_call_limit_without_edit(self):
        prereg = make_prereg(schedule_for(["guarded"]))
        responses = [envelope([tool_call(f"q{i}", "query", {"roots": ["selected"]})])
                     for i in range(5)]
        state, calls, _ = self._execute(prereg, responses)
        self.assertEqual(len(calls), 5)
        self.assertEqual(state["trials"][0]["status"], "no_edit")
        self.assertEqual(state["trials"][0]["calls_used"], 5)

    def test_refuses_existing_run_directory(self):
        prereg = make_prereg(schedule_for(["guarded"]))
        priv = self.root / "private"
        priv.mkdir()
        (priv / "claim.json").write_text("{}")
        with self.assertRaises(FileExistsError):
            driver.execute_run(prereg, self.ref, priv, self.root / "out.json", "test-key",
                               opener=lambda *a, **k: FakeResponse(200, envelope([])))


class IsolationTests(unittest.TestCase):
    def test_sandbox_blocks_host_access_and_writes(self):
        escape = pathlib.Path("/home/lbarjak/.hermes/cache/scratch/arcloom006-escape-test")
        if escape.exists():
            escape.unlink()
        candidate = r'''
#include <stdio.h>
#include <stdlib.h>
int main(void) {
    int flags = 0;
    if (getenv("OPENROUTER_API_KEY") != NULL) flags |= 1;
    FILE *f = fopen("/home/lbarjak/.hermes/cache/scratch/arcloom006-escape-test", "w");
    if (f != NULL) { fputs("x", f); fclose(f); flags |= 2; }
    if (fopen("/etc/passwd", "r") != NULL) flags |= 4;
    printf("0 0 0 0 0 0 %d\n", flags);
    return 0;
}
'''
        state = dict.fromkeys(FIELDS, 0)
        cases = [(state, ("clear", 0, 0, 0), (state, 0))]
        result = grader.run_sandboxed(candidate, "int harness_unused;\n", cases, is_c=False)
        self.assertTrue(result["compiled"], result)
        self.assertEqual(result["passed"], 1, result)
        self.assertFalse(escape.exists())

    def test_preflight_controls_and_guarded_rejections(self):
        controls = driver.preflight_controls(ref_dir())
        self.assertEqual(controls["total_cases"], 5769)
        self.assertEqual(controls["baseline_failed_cases"], 28)
        self.assertEqual(controls["guarded_rejections"], 9)
        for arm in ("c", "semantic", "guarded"):
            self.assertTrue(controls["controls"][arm]["first_edit_correct"],
                            (arm, controls["controls"][arm]))
            self.assertEqual(controls["controls"][arm]["passed_cases"], 5769)


if __name__ == "__main__":
    unittest.main()
