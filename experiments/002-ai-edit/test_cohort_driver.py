"""Local mock-only tests for the cohort pilot driver. No network calls."""
import io
import json
import pathlib
import tempfile
import unittest
import urllib.request

import cohort_driver as driver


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


def make_prompts(root):
    root = pathlib.Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for arm in driver.ARMS:
        (root / (arm + ".txt")).write_text("prompt for " + arm + "\n", encoding="utf-8")
    return root


def make_envelope(content="x", provider="Relace", model=driver.DEFAULT_MODEL,
                  service_tier="priority", finish="stop", cost=0.00001):
    import json as _json
    return _json.dumps({
        "id": "gen-secret-id", "object": "chat.completion",
        "model": model, "provider": provider, "service_tier": service_tier,
        "choices": [{"index": 0, "finish_reason": finish, "native_finish_reason": finish,
                     "message": {"role": "assistant", "content": content,
                                 "reasoning": "private reasoning text", "refusal": None}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30,
                  "cost": cost, "completion_tokens_details": {"reasoning_tokens": 5}},
    }).encode()


class DriverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.prompts = make_prompts(self.root / "prompts")

    def tearDown(self):
        self.tmp.cleanup()

    def prereg(self, seed=7, blocks=1, budget=1.0):
        return driver.build_preregistration(self.prompts, seed, blocks, budget)

    def test_schedule_deterministic_and_block_permutations(self):
        one = driver.build_preregistration(self.prompts, 123, 5)
        two = driver.build_preregistration(self.prompts, 123, 5)
        self.assertEqual(one["schedule"], two["schedule"])
        self.assertEqual(len(one["schedule"]), 25)
        for block in range(1, 6):
            arms = [r["arm"] for r in one["schedule"] if r["block"] == block]
            self.assertEqual(sorted(arms), sorted(driver.ARMS))
            self.assertEqual(len(set(arms)), 5)

    def test_request_construction_pinning_and_sanitization(self):
        captured = []

        def fake_opener(req, timeout):
            body = json.loads(req.data.decode())
            captured.append((req, body))
            return FakeResponse(200, make_envelope(content="answer " + str(len(captured))))

        prereg = self.prereg(seed=11, blocks=1)
        out = self.root / "sanitized.json"
        state = driver.execute_run(prereg, self.prompts, self.root / "private", out,
                                   "test-key", opener=fake_opener)
        self.assertEqual(state["attempted_count"], 5)
        self.assertEqual(state["completed_count"], 5)
        self.assertEqual(len(captured), 5)
        for row, (req, body) in zip(prereg["schedule"], captured):
            self.assertEqual(body["model"], driver.DEFAULT_MODEL)
            self.assertEqual(body["max_tokens"], 4096)
            self.assertEqual(body["temperature"], 0.0)
            self.assertEqual(body["reasoning"], {"effort": "low"})
            self.assertFalse(body["stream"])
            self.assertEqual(body["provider"], {"order": ["relace/prime"], "allow_fallbacks": False})
            self.assertEqual(len(body["messages"]), 2)
            self.assertEqual(body["messages"][0]["content"], driver.SYSTEM_MESSAGE)
            self.assertEqual(body["messages"][1]["content"],
                             (self.prompts / (row["arm"] + ".txt")).read_text(encoding="utf-8"))
            self.assertNotIn("tools", body)
        text = out.read_text()
        self.assertNotIn("test-key", text)
        self.assertNotIn("gen-secret-id", text)
        self.assertNotIn("private reasoning text", text)
        self.assertIn("reasoning_present", text)

    def test_provider_mismatch_aborts_remaining_without_retry(self):
        calls = []

        def fake_opener(req, timeout):
            calls.append(1)
            return FakeResponse(200, make_envelope(provider="OtherProvider"))

        prereg = self.prereg(seed=5, blocks=2)
        out = self.root / "sanitized.json"
        state = driver.execute_run(prereg, self.prompts, self.root / "private", out,
                                   "test-key", opener=fake_opener)
        self.assertEqual(len(calls), 1)
        self.assertTrue(state["aborted"])
        self.assertEqual(state["attempted_count"], 1)
        self.assertEqual(state["records"][0]["status"], "failed")
        self.assertTrue(all(not r["attempted"] for r in state["records"][1:]))
        self.assertTrue(all(r["reason"].startswith("aborted") for r in state["records"][1:]))

    def test_budget_blocks_before_request(self):
        calls = []

        def fake_opener(req, timeout):
            calls.append(1)
            return FakeResponse(200, make_envelope())

        prereg = self.prereg(seed=5, blocks=1, budget=1e-9)
        state = driver.execute_run(prereg, self.prompts, self.root / "private",
                                   self.root / "sanitized.json", "test-key",
                                   opener=fake_opener)
        self.assertEqual(len(calls), 0)
        self.assertEqual(state["attempted_count"], 0)
        self.assertTrue(all(r["status"] == "unattempted" for r in state["records"]))

    def test_timeout_is_attempted_and_not_retried(self):
        calls = []

        def fake_opener(req, timeout):
            calls.append(1)
            raise TimeoutError("simulated timeout")

        prereg = self.prereg(seed=5, blocks=2)
        state = driver.execute_run(prereg, self.prompts, self.root / "private",
                                   self.root / "sanitized.json", "test-key",
                                   opener=fake_opener)
        self.assertEqual(len(calls), 1)
        self.assertEqual(state["attempted_count"], 1)
        self.assertGreater(state["conservative_spent_bound_usd"], 0)
        self.assertEqual(state["records"][0]["status"], "failed")
        self.assertIn("TimeoutError", state["records"][0]["reason"])
        self.assertTrue(state["aborted"])

    def test_refuses_existing_run_directory(self):
        priv = self.root / "private"
        priv.mkdir()
        (priv / "old.txt").write_text("x")
        with self.assertRaises(FileExistsError):
            driver.execute_run(self.prereg(), self.prompts, priv, self.root / "out.json",
                               "test-key", opener=lambda *a, **k: FakeResponse(200, make_envelope()))

    def test_checkpoints_written(self):
        prereg = self.prereg(seed=5, blocks=1)
        priv = self.root / "private"
        driver.execute_run(prereg, self.prompts, priv, self.root / "out.json",
                           "test-key", opener=lambda req, timeout: FakeResponse(200, make_envelope()))
        for attempt in range(1, 6):
            checkpoint = json.loads((priv / f"attempt-{attempt:03d}.json").read_text())
            self.assertEqual(checkpoint["phase"], "completed")
            self.assertTrue((priv / f"attempt-{attempt:03d}.response.bin").exists())


if __name__ == "__main__":
    unittest.main()
