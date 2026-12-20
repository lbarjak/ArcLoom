# Experiment 005 — scoped C, graph and semantic live edit trials (2026-12-20)

**Branch:** `experiment/005-comparison` (based on commit `9a5950a18ef267717b98de976cc75813fe6b2084`, not merged)  
**Pre-registration commit:** `f006f793e21ac8e59fe088902d66d6da208b6358` (driver, isolated grader, mock/isolation tests and pre-registration committed before any paid call)  
**Model / endpoint:** `deepseek/deepseek-v4.1-flash-1214` via OpenRouter, pinned to `relace/prime` (`provider: Relace`, `service_tier: priority`, fallbacks disabled)  
**Run ID:** `5169d90a36b086c6`  
**Status:** Complete. 15/15 trials reached an accepted first edit; 15/15 edits passed all 5,769 differential cases. 52/75 allowed submissions were used; actual provider-reported cost USD 0.002800984.

## Offline preflight and isolation before spending

The two pinned Le_1_Pro v1.3.0 reference files were read without modifying Le_1_Pro and verified by Git blob ID (`hmi_model.c` `ae47b2cb23071899b5ca421c4e358c9a61c4745`, `hmi_model.h` `01fbd09d22dae3468568f92d38c981dea79afce0`). Offline reproduction of `pilot.py` passed: 36 gesture traces, 841 checks per arm, baseline 12 mismatches, and all three authored controls (C, graph, semantic) 0 mismatches.

A deterministic Oracle was built from the pinned reference. The grading set is **5,769 cases**: the original `pilot.cases` set (**841**: trace transitions plus 640 release-grid checks) plus **4,928 independent held-out cases** (boundary grids at geometries 33×35, 100×100, 1440×2560, and 80 seeded traces with seed `70513` over all handlers and input boundaries). The unchanged baseline fails **28/5,769** cases (12 pilot + 16 held-out); the three authored fixture edits pass **5,769/5,769** each. These are fixtures and finite tests, not proofs or model results.

Isolation facts established before inference (and covered by local mock tests, 18/18 passing):

- Untrusted model-written C is compiled and executed only inside a fresh `bwrap` sandbox: `--unshare-all` (network, PID, user namespaces), `--disable-userns`, `--clearenv`, no `/home`/`/proc`/host writable bind, read-only `/usr /bin /lib /lib64`, `--cap-drop ALL`, a read-only source bind and a private tmpfs work directory. The host process never loads model-written native code; only the trusted baseline oracle uses the offline `ctypes` fixture path.
- Compilation uses strict C17 flags (`-std=c17 -Wall -Wextra -Werror -pedantic -O0`); compile and run phases use `ulimit` bounds (memory, CPU, file size) and external process-group timeouts. A sandbox escape probe tried to read the API key environment, write a host path and read host `/etc`/repo files: all were blocked and the host path was not created. Compile failures and timeouts are reported as bounded failures.
- Tool/edit scoping: C edits are limited to the `hmi_model_touch_up` function body and validated so no code outside that function changes; graph/semantic edits are limited to handler `up` and roots `selected` and/or `event`. Stale revisions, malformed JSON/arguments, wrong handlers/functions/roots and unsupported operations are rejected atomically; the first edit attempt ends the trial.
- Mock-only tests covered schedule/permutation determinism, request construction and single-endpoint routing, sanitization (no key/raw envelope/hidden reasoning), provider/model/tier mismatch abort, budget refusal before a request, timeout/failed-submission accounting without retry, five-call stopping, stale-edit rejection, existing-run refusal, scope validation, sandbox escape/compile/timeout behavior, and the three authored controls.

## Pre-registered settings, prompts and schedule

Full pre-registration is in `2026-12-20-live-preregistration.json`. It was written before the first request and includes the exact schedule, prompt/tool hashes, limits, price assumptions, driver/grader/test hashes and isolation preflight.

| Setting | Value |
| --- | --- |
| Endpoint | `https://openrouter.ai/api/v1/chat/completions` |
| Model | `deepseek/deepseek-v4.1-flash-1214` |
| Provider pin | `provider: {"order":["relace/prime"],"allow_fallbacks":false}`; expected `Relace` / `priority` |
| Tool contract | OpenAI-compatible function tools; `tool_choice: required`; `parallel_tool_calls: false` |
| Temperature / reasoning | `0.0` / `effort: low` |
| Output limit | `max_tokens: 4096` per call |
| Context bound | `32,768` serialized request bytes per call; uniform across arms |
| Per-trial limits | Fresh context, max 5 inference calls, one final edit ends the trial |
| Experiment limits | 5 blocks × 3 arms = 15 trials; max 75 billable submissions; USD 1.00 budget |
| System message | `You modify a small HMI state-transition model using only the provided tools. Use strict JSON tool arguments and stop after your one final edit.` |
| Task | Same user message and ABI/domain facts for all arms; no fixtures/solution hints; no filesystem access |

Prompt/tool SHA-256 hashes (canonical JSON for tools) are recorded in the pre-registration: system `3368c10851a6069ada4be0d042807ce3a00281d13d90bb2de50f264255d35c33`; user `c36159665b3eddc467196b2267f5f95cb6f1f31095a1f537a0e5f75e9f85fad1`; tools `c` `8269d90d2e89dc804c3be4979bf66ea65ec9d583f6477ac25d8379628defb6d3`, `graph` `e7962f607b9568b54d4edef1328090417e96b36c79ddf477439b0ed2311c5e57`, `semantic` `067d2a6f72bcefb93f38bcdd8de89f5667c23dc28aba1c65ad75abd5163522d1`. The C schema exposes `catalog/query/edit`; graph exposes `catalog/query/inspect/edit`; semantic exposes `catalog/query/edit` with named expressions.

Schedule (five blocks in `pilot.schedule()` order, seed `51023`): block 1 `graph, semantic, c`; block 2 `c, semantic, graph`; block 3 `c, graph, semantic`; block 4 `c, graph, semantic`; block 5 `graph, semantic, c`.

**Budget:** current endpoint metadata was verified before pre-registration and again before execution (62 endpoints listed; selected `relace/prime`, status active, tools/tool_choice supported; prompt price `0.00000002` USD/token, completion `0.0000001` USD/token). The conservative bound charged every call as `2 * ((32768 * prompt_price) + (2 * 4096 * completion_price))` = **USD 0.00294912/call**, or **USD 0.221184** for all 75 allowed submissions, including cumulative context/framing, reasoning safety and a 2x fee/tax factor. The actual run used **52 attempted submissions** (cumulative bound USD 0.15335424); provider-reported cost was **USD 0.002800984**.

## Execution integrity

All 15 trials ran sequentially with fresh contexts; 52/52 responses were HTTP 200, exact model, `provider: Relace`, `service_tier: priority`, finish reason `tool_calls`; no provider/transport errors, no retries, no repairs, no aborts, no missing trials. A private durable ledger recorded `before_submit` and `after_response` for every one of the 52 requests (plus 15 trial-finished entries) under a `0700` directory outside Git; raw provider envelopes and hidden reasoning remain private. The only assistant response content was tool calls (`content: null` bytes 0 on all 52 calls; hidden reasoning text was not published). No credentials, account IDs, raw envelopes or reference source files are in the published results.

## Per-trial outcomes (denominator 5 trials per arm, 15 total)

`cases` is the full 5,769-case differential set (841 pilot + 4,928 held-out). Every accepted edit compiled in the sandbox and passed all cases; `first_edit_correct` is true only when compilation, execution, evaluator and every case agree.

| Trial | Block | Arm | Calls | Status | Correct cases | Input tokens | Completion tokens | Total tokens | Reasoning tokens | Cached prompt tokens | Latency s | Reported cost USD |
| ---: | ---: | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | graph | 3 | edit accepted | 5769/5769 | 4282 | 1175 | 5457 | 979 | 1536 | 4.770 | 0.000193924 |
| 2 | 1 | semantic | 4 | edit accepted | 5769/5769 | 5050 | 1499 | 6549 | 1346 | 2304 | 5.336 | 0.000237076 |
| 3 | 1 | c | 5 | edit accepted | 5769/5769 | 6023 | 709 | 6732 | 681 | 1792 | 4.100 | 0.000180608 |
| 4 | 2 | c | 4 | edit accepted | 5769/5769 | 4355 | 469 | 4824 | 421 | 2304 | 3.443 | 0.000120176 |
| 5 | 2 | semantic | 3 | edit accepted | 5769/5769 | 3372 | 1308 | 4680 | 1191 | 1536 | 4.172 | 0.000189024 |
| 6 | 2 | graph | 3 | edit accepted | 5769/5769 | 4282 | 1085 | 5367 | 939 | 2560 | 4.393 | 0.000178780 |
| 7 | 3 | c | 4 | edit accepted | 5769/5769 | 4355 | 555 | 4910 | 493 | 1024 | 3.703 | 0.000136456 |
| 8 | 3 | graph | 3 | edit accepted | 5769/5769 | 4282 | 1349 | 5631 | 1308 | 2048 | 6.057 | 0.000208252 |
| 9 | 3 | semantic | 3 | edit accepted | 5769/5769 | 3372 | 1350 | 4722 | 1331 | 2304 | 5.095 | 0.000188616 |
| 10 | 4 | c | 4 | edit accepted | 5769/5769 | 4612 | 436 | 5048 | 267 | 1024 | 2.924 | 0.000129696 |
| 11 | 4 | graph | 3 | edit accepted | 5769/5769 | 4282 | 1606 | 5888 | 1470 | 3072 | 5.792 | 0.000227808 |
| 12 | 4 | semantic | 3 | edit accepted | 5769/5769 | 3372 | 1321 | 4693 | 1203 | 2304 | 5.661 | 0.000185716 |
| 13 | 5 | graph | 3 | edit accepted | 5769/5769 | 4282 | 1956 | 6238 | 1736 | 1536 | 7.799 | 0.000272024 |
| 14 | 5 | semantic | 3 | edit accepted | 5769/5769 | 3372 | 1721 | 5093 | 1637 | 1536 | 5.786 | 0.000230324 |
| 15 | 5 | c | 4 | edit accepted | 5769/5769 | 4355 | 523 | 4878 | 486 | 2816 | 2.978 | 0.000122504 |

Run wall clock: `2026-12-20T19:35:39Z`–`19:36:52Z`; summed request latency 72.009 s.

## Per-arm summary (n = 5 trials per arm; all attempted, zero missing)

All 15 trials are in every denominator below; no trials were removed for failure (and none failed).

| Arm | First-edit correct | Calls per trial median [min–max] (tool-call totals) | Total tokens median [min–max] (sum) | Input tokens median [min–max] (sum) | Completion tokens median [min–max] (sum) | Reasoning tokens median [min–max] (sum) | Cached tokens median [min–max] (sum) | Trial latency s median [min–max] (sum) | Reported cost USD median [min–max] (sum) |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| `c` | 5/5 | 4 [4–5]; 21 calls (catalog 5, query 11, edit 5) | 4910 [4824–6732] (26392) | 4355 [4355–6023] (23700) | 523 [436–709] (2692) | 486 [267–681] (2348) | 1792 [1024–2816] (8960) | 3.443 [2.924–4.100] (17.148) | 0.000129696 [0.000120176–0.000180608] (0.000689440) |
| `graph` | 5/5 | 3 [3–3]; 15 calls (catalog 5, query 5, edit 5) | 5631 [5367–6238] (28581) | 4282 [4282–4282] (21410) | 1349 [1085–1956] (7171) | 1308 [939–1736] (6432) | 2048 [1536–3072] (10752) | 5.792 [4.393–7.799] (28.811) | 0.000208252 [0.000178780–0.000272024] (0.001080788) |
| `semantic` | 5/5 | 3 [3–4]; 16 calls (catalog 5, query 6, edit 5) | 4722 [4680–6549] (25737) | 3372 [3372–5050] (18538) | 1350 [1308–1721] (7199) | 1331 [1191–1637] (6708) | 2304 [1536–2304] (9984) | 5.336 [4.172–5.786] (26.050) | 0.000189024 [0.000185716–0.000237076] (0.001030756) |
| **All 15** | **15/15** | — (52 calls total: catalog 15, query 22, inspect 0, edit 15) | 5093 [4680–6732] (80710) | 63648 total | 17062 total | 15488 total | 29696 total | 4.770 [2.924–7.799] (72.009) | 0.000188616 [0.000120176–0.000272024] (0.002800984) |

Per-call latency median was 0.710 s [0.292–6.407], and per-call reported cost sum matches the provider-reported total above. 39 of 52 calls reported cached prompt tokens; 25 of 52 reported `completion_tokens == reasoning_tokens` while returning tool calls, so visible tool-call tokens cannot be derived by subtraction. Missing usage fields in provider responses: none; per-trial totals in the initial sanitizer export were null due to a nested-field aggregation bug and were recomputed exactly from the intact per-call usage before publication (documented in `2026-12-20-live-results.json`; it did not affect budget guards, outcomes or grading).

## Correctness, comparison and failure modes

- **First-edit correctness:** `c` 5/5, `graph` 5/5, `semantic` 5/5; overall 15/15 accepted on the first edit attempt. All 15 accepted edits compiled under strict C17 and passed 5,769/5,769 cases each (15 × 5,769 = 86,535 case comparisons; each trial includes 841 pilot and 4,928 held-out cases).
- **Graph evaluator and generated C agreement:** for all 10 graph/semantic trials, graph evaluator mismatches were 0 and evaluator-vs-generated-C mismatches were 0 over 5,769 cases each. For all 5 C trials, compiled C passed 5,769/5,769.
- **Regressions:** zero failed cases in the changed oracle across the 5,769-case differential set; the baseline fails 28 (12 pilot + 16 held-out), confirming the cases discriminate the requirement. No regression was detected in the tested finite domain; this is not a proof for arbitrary i32 inputs or device behavior.
- **Failure modes:** none occurred in the 52 live submissions: no malformed arguments, stale revisions, out-of-scope edits, rejected edits, compile errors, runtime crashes, sandbox timeouts, provider/transport failures, truncations or missing trials. The mock suite exercised those failure paths locally.
- **Cross-arm observation:** on this one task all three arm shapes succeeded first-time. Descriptive n=5 totals differ slightly: `semantic` had the lowest summed total tokens (25,737; median 4,722), `c` had the lowest summed completion tokens (2,692) and lowest latency (17.148 s sum; median 3.443 s), and `graph` had the highest summed total tokens (28,581), latency (28.811 s) and cost (0.001080788 USD). The interface/tool schemas expose different observation shapes (C full function text, graph node IDs, semantic named expressions), so these are single-task descriptive observations, not evidence of general representation superiority. Do not pool with Experiments 002 or compare raw token totals without noting different task/domain sizes.

## Deliverables and reproducibility

- Pre-registration: `experiments/005-comparison/2026-12-20-live-preregistration.json`
- Driver: `experiments/005-comparison/live_driver.py`; isolated grader: `experiments/005-comparison/sandbox_grader.py`; mock/isolation tests: `experiments/005-comparison/test_live.py`
- Sanitized per-trial outcomes including every provider-reported usage field, tool calls, edit summaries, timings, costs, and grader results: `experiments/005-comparison/2026-12-20-live-results.json`
- Offline reproduction remains `python3 experiments/005-comparison/pilot.py /path/to/Le_1_Pro/native-lvgl-hmi`; the live run requires the approved credential and was a one-time owner-approved experiment.

The private durable ledger, raw provider envelopes and hidden reasoning remain outside the repository; reference files remain in their own repository and are not redistributed here.
