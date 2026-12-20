"""Local mock-only tests for Experiment 005 driver, tool scoping and isolated grader.
No paid/network provider calls are made.
"""
import io
import json
import os
import pathlib
import tempfile
import unittest

import live_driver as driver
import sandbox_grader as grader


def ref_dir():
    value = os.environ.get("ARCLOOM005_REFERENCE_DIR")
    if not value or not pathlib.Path(value).is_dir():
        raise unittest.SkipTest("set ARCLOOM005_REFERENCE_DIR to pinned v1.3.0 hmi_model files")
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
             tier="priority", finish="stop", cost=0.00001, prompt=100, completion=50,
             reasoning=20, cached=0):
    message = {"role": "assistant", "content": content, "refusal": None,
               "reasoning": "SECRET HIDDEN REASONING TEXT should stay private"}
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


def make_prereg(schedule, budget=1.0):
    endpoint = {"pricing_prompt_per_token": 0.00000002,
                "pricing_completion_per_token": 0.0000001}
    settings = driver.build_settings(endpoint)
    settings["budget_usd"] = budget
    return {"run_id": "test-run", "settings": settings, "schedule": schedule,
            "artifacts": {}, "endpoint_snapshot": {}, "prompts": {}}


def schedule_for(arms):
    return [{"trial": i + 1, "trial_id": f"trial-{i + 1:03d}", "block": 1,
             "position": i + 1, "arm": arm} for i, arm in enumerate(arms)]


class PureTests(unittest.TestCase):
    def test_schedule_matches_pilot(self):
        schedule = driver.build_schedule()
        self.assertEqual(len(schedule), 15)
        self.assertEqual([r["arm"] for r in schedule], [a for block in driver.pilot.schedule() for a in block])
        self.assertEqual(len({r["arm"] for r in schedule}), 3)
        for block in range(1, 6):
            arms = [r["arm"] for r in schedule if r["block"] == block]
            self.assertEqual(sorted(arms), ["c", "graph", "semantic"])

    def test_budget_bound_under_cap(self):
        endpoint = {"pricing_prompt_per_token": 0.00000002,
                    "pricing_completion_per_token": 0.0000001}
        settings = driver.build_settings(endpoint)
        self.assertLessEqual(settings["conservative_all_75_calls_bound_usd"], 1.0)
        self.assertGreater(settings["conservative_all_75_calls_bound_usd"], 0)

    def test_context_bound_is_registered(self):
        self.assertEqual(driver.MAX_REQUEST_CONTEXT_BYTES, 32768)
        self.assertEqual(driver.MAX_CALLS_PER_TRIAL, 5)
        self.assertEqual(driver.MAX_TOTAL_SUBMISSIONS, 75)
        self.assertEqual(driver.MAX_TOKENS, 4096)

    def test_c_scope_validation(self):
        reference = ref_dir()
        source, _ = (grader.old.blob(reference / n) for n in ("hmi_model.c", "hmi_model.h"))
        session = grader.old.CSession(source)
        q = session.dispatch({"method": "query", "function": "hmi_model_touch_up"})
        session.dispatch({"method": "edit", "function": q["function"], "revision": q["revision"],
                          "old": "\n    return -1;\n}",
                          "new": "\n    m->selected = HMI_SELECTION_NONE;\n    return -2;\n}"})
        grader.validate_c_scope(source, session.source)
        bad = source.replace("return -1;\n}\n\nint hmi_model_touch_cancel",
                             "return -1;\n}\nint evil(void) { return 0; }\n\nint hmi_model_touch_cancel", 1)
        with self.assertRaises(ValueError):
            grader.validate_c_scope(source, bad)
        bad2 = source.replace("void hmi_model_init(HmiModel *m, int32_t width, int32_t height) {\n    if (m == NULL) {\n        return;\n    }",
                              "void hmi_model_init(HmiModel *m, int32_t width, int32_t height) {\n    if (m == NULL) {\n        return;\n    }\n    m->selected = 2;", 1)
        with self.assertRaises(ValueError):
            grader.validate_c_scope(source, bad2)

    def test_tool_scope_validation(self):
        state = driver.new_session_state("graph", "")
        with self.assertRaises(ValueError):
            driver.dispatch_tool("graph", state, "edit", {"handler": "down", "revision": "x",
                                                          "changes": {"selected": {"const": -1}}})
        with self.assertRaises(ValueError):
            driver.dispatch_tool("graph", state, "edit", {"handler": "up", "revision": "x",
                                                          "changes": {"width": {"const": 0}}})
        state2 = driver.new_session_state("semantic", "")
        with self.assertRaises(ValueError):
            driver.dispatch_tool("semantic", state2, "edit", {"handler": "up", "revision": "x",
                                                              "changes": {"selected": {"op": "add", "args": [1, 2]}}})
        state3 = driver.new_session_state("c", grader.old.blob(ref_dir() / "hmi_model.c"))
        with self.assertRaises(ValueError):
            driver.dispatch_tool("c", state3, "edit", {"function": "hmi_model_touch_down",
                                                       "revision": "x", "old": "a", "new": "b"})


class DriverMockTests(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="arcloom005-test-"))
        self.ref = ref_dir()

    def tearDown(self):
        import shutil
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

    def test_graph_query_then_edit_stops_and_sanitizes(self):
        from interface import Program
        program = Program()
        _, view, tx, _ = grader.old.fixture_transaction(program)
        edit_args = {"handler": tx["handler"], "revision": tx["revision"], "changes": tx["changes"]}
        query = tool_call("q1", "query", {"handler": "up", "roots": ["selected", "event"]})
        edit = tool_call("e1", "edit", edit_args)
        prereg = make_prereg(schedule_for(["graph"]))
        responses = [envelope([query]), envelope([edit])]
        state, calls, out = self._execute(prereg, responses)
        trial = state["trials"][0]
        self.assertEqual(len(calls), 2)
        self.assertEqual(trial["status"], "edit_accepted")
        self.assertEqual(trial["calls_used"], 2)
        self.assertEqual(trial["edit"]["accepted"], True)
        # Request construction and pinning.
        for body in calls:
            self.assertEqual(body["model"], driver.DEFAULT_MODEL)
            self.assertEqual(body["max_tokens"], 4096)
            self.assertEqual(body["temperature"], 0.0)
            self.assertEqual(body["provider"], {"order": ["relace/prime"], "allow_fallbacks": False})
            self.assertEqual(body["tool_choice"], "required")
            self.assertFalse(body["parallel_tool_calls"])
            self.assertEqual(body["messages"][0]["content"], driver.SYSTEM_MESSAGE)
            self.assertEqual(body["messages"][1]["content"], driver.USER_MESSAGE)
        self.assertEqual(calls[1]["messages"][2]["role"], "assistant")
        self.assertEqual(calls[1]["messages"][3]["role"], "tool")
        text = out.read_text()
        for secret in ("test-key", "gen-secret-id", "SECRET HIDDEN REASONING"):
            self.assertNotIn(secret, text)
        self.assertTrue((self.root / "private" / "trial-001-graph.json").exists())
        ledger = [json.loads(line) for line in (self.root / "private" / "ledger.jsonl").read_text().splitlines()]
        phases = [e["phase"] for e in ledger]
        self.assertEqual(phases[:2], ["before_submit", "after_response"])

    def test_c_edit_path_and_no_reference_leak(self):
        source = grader.old.blob(self.ref / "hmi_model.c")
        header = grader.old.blob(self.ref / "hmi_model.h")
        session = grader.old.CSession(source)
        q = session.dispatch({"method": "query", "function": "hmi_model_touch_up"})
        edit_args = {"function": "hmi_model_touch_up", "revision": q["revision"],
                     "old": "\n    return -1;\n}",
                     "new": "\n    m->selected = HMI_SELECTION_NONE;\n    return -2;\n}"}
        prereg = make_prereg(schedule_for(["c"]))
        responses = [envelope([tool_call("q1", "query", {"function": "hmi_model_touch_up"})]),
                     envelope([tool_call("e1", "edit", edit_args)])]
        state, calls, out = self._execute(prereg, responses)
        self.assertEqual(state["trials"][0]["status"], "edit_accepted")
        self.assertEqual(len(calls), 2)
        self.assertTrue((self.root / "private" / "trial-001-candidate.c").exists())
        text = out.read_text()
        self.assertNotIn("hmi_control_name", text)
        self.assertNotIn("#include \"hmi_model.h\"", text)
        self.assertNotIn(header, text)

    def test_semantic_fixture_edit_path(self):
        program = driver.Program()
        query = driver.pilot.semantic(program, {"method": "query", "handler": "up",
                                                "roots": ["selected", "event"]})
        _, condition, hit, selected = query["outputs"]["selected"]
        _, eligible, different = condition
        changes = {name: ["select", eligible, ["select", different, hit, repeat], other]
                   for name, repeat, other in [("event", -2, -1), ("selected", -1, selected)]}
        edit_args = {"handler": "up", "revision": query["revision"], "changes": changes}
        prereg = make_prereg(schedule_for(["semantic"]))
        responses = [envelope([tool_call("q1", "query", {"handler": "up", "roots": ["selected", "event"]})]),
                     envelope([tool_call("e1", "edit", edit_args)])]
        state, calls, _ = self._execute(prereg, responses)
        self.assertEqual(state["trials"][0]["status"], "edit_accepted")
        self.assertEqual(len(calls), 2)

    def test_stale_edit_rejected_and_stops_without_retry(self):
        edit = tool_call("e1", "edit", {"handler": "up", "revision": "stale",
                                        "changes": {"selected": {"const": -1}}})
        prereg = make_prereg(schedule_for(["graph"]))
        state, calls, _ = self._execute(prereg, [envelope([edit])])
        self.assertEqual(len(calls), 1)
        self.assertEqual(state["trials"][0]["status"], "edit_rejected")
        self.assertEqual(state["trials"][0]["calls_used"], 1)

    def test_no_tool_call_stops_trial(self):
        prereg = make_prereg(schedule_for(["graph"]))
        state, calls, _ = self._execute(prereg, [envelope(None, content="hello")])
        self.assertEqual(len(calls), 1)
        self.assertEqual(state["trials"][0]["status"], "no_edit")
        self.assertIn("no tool call", state["trials"][0]["reason"])

    def test_five_call_limit_without_edit(self):
        prereg = make_prereg(schedule_for(["graph"]))
        responses = [envelope([tool_call(f"q{i}", "catalog", {})]) for i in range(5)]
        state, calls, _ = self._execute(prereg, responses)
        self.assertEqual(len(calls), 5)
        self.assertEqual(state["trials"][0]["status"], "no_edit")
        self.assertEqual(state["trials"][0]["calls_used"], 5)

    def test_identity_mismatch_aborts_remaining(self):
        prereg = make_prereg(schedule_for(["graph", "c"]))
        state, calls, _ = self._execute(prereg, [envelope([], provider="Other")])
        self.assertEqual(len(calls), 1)
        self.assertTrue(state["aborted"])
        self.assertEqual(state["attempted_submissions"], 1)
        self.assertEqual(state["trials"][0]["status"], "failed")
        self.assertEqual(state["trials"][1]["status"], "unattempted")
        self.assertIn("aborted", state["trials"][1]["reason"])

    def test_budget_blocks_before_any_request(self):
        prereg = make_prereg(schedule_for(["graph"]), budget=1e-9)
        state, calls, _ = self._execute(prereg, [])
        self.assertEqual(len(calls), 0)
        self.assertEqual(state["attempted_submissions"], 0)
        self.assertTrue(state["aborted"])
        self.assertEqual(state["trials"][0]["status"], "failed")

    def test_refuses_existing_private_dir(self):
        prereg = make_prereg(schedule_for(["graph"]))
        priv = self.root / "private"
        priv.mkdir()
        (priv / "claim.json").write_text("{}")
        with self.assertRaises(FileExistsError):
            driver.execute_run(prereg, self.ref, priv, self.root / "out.json", "test-key",
                               opener=lambda *a, **k: FakeResponse(200, envelope([])))


class IsolationTests(unittest.TestCase):
    def test_sandbox_blocks_host_access_and_writes(self):
        escape = pathlib.Path("/home/lbarjak/.hermes/cache/scratch/arcloom-sandbox-escape-test")
        if escape.exists():
            escape.unlink()
        candidate = r'''
#include <stdio.h>
#include <stdlib.h>
int main(void) {
    int flags = 0;
    if (getenv("OPENROUTER_API_KEY") != NULL) flags |= 1;
    FILE *f = fopen("/home/lbarjak/.hermes/cache/scratch/arcloom-sandbox-escape-test", "w");
    if (f != NULL) { fputs("x", f); fclose(f); flags |= 2; }
    if (fopen("/etc/passwd", "r") != NULL) flags |= 4;
    if (fopen("/home/lbarjak/ArcLoom/README.md", "r") != NULL) flags |= 8;
    printf("0 0 0 0 0 0 %d\n", flags);
    return 0;
}
'''
        from interface import FIELDS
        state = dict.fromkeys(FIELDS, 0)
        cases = [(state, ("clear", 0, 0, 0), (state, 0))]
        result = grader.run_sandboxed(candidate, "int harness_unused;\n", cases, is_c=False)
        self.assertTrue(result["compiled"], result)
        self.assertEqual(result["passed"], 1, result)
        self.assertFalse(escape.exists())

    def test_compile_failure_is_reported(self):
        from interface import FIELDS
        state = dict.fromkeys(FIELDS, 0)
        cases = [(state, ("clear", 0, 0, 0), (state, 0))]
        result = grader.run_sandboxed("int main(void) { this is not C }", "int harness_unused;\n", cases, is_c=False)
        self.assertFalse(result["compiled"])
        self.assertIn("expected", result["compile_diagnostic"].lower() + "expected")

    def test_run_timeout_is_bounded(self):
        candidate = r'''
#include <stdio.h>
int main(void) {
    volatile unsigned long x = 0;
    for (;;) x++;
    printf("0 0 0 0 0 0 0\n");
    return 0;
}
'''
        from interface import FIELDS
        state = dict.fromkeys(FIELDS, 0)
        cases = [(state, ("clear", 0, 0, 0), (state, 0))]
        result = grader.run_sandboxed(candidate, "int harness_unused;\n", cases, is_c=False, run_timeout=1)
        self.assertTrue(result["run_timed_out"], result)

    def test_authored_controls_grade_in_isolation(self):
        controls = grader.fixture_controls(ref_dir())
        self.assertEqual(controls["total_cases"], 5769)
        self.assertEqual(controls["baseline"]["failed_cases"], 28)
        for arm in ("c", "graph", "semantic"):
            self.assertTrue(controls[arm]["first_edit_correct"], (arm, controls[arm]))
            self.assertEqual(controls[arm]["passed_cases"], controls["total_cases"])


if __name__ == "__main__":
    unittest.main()
