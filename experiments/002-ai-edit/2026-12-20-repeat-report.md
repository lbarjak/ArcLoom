# Experiment 002 — pinned 25-request repeat report

**Date:** 2026-12-20 (UTC)  
**Tested commit:** `82213cd98eb2271fd5200130ea48aa8373049e11` (pre-registration, driver and tests; prompts generated from unchanged `experiment.py`)  
**Run ID:** `67f3600f69e73f82`  
**Model / endpoint:** `deepseek/deepseek-v4.1-flash-1214` via OpenRouter, pinned to endpoint slug `relace/prime` (`service_tier: priority`)  
**Status:** Complete. 25/25 scheduled requests attempted; 20/25 answers passed 256/256. All five `word64-hex` requests were truncated with no visible content after exhausting the 4,096-token completion limit in reasoning.

This second cohort is separate from the [five-request pilot](2026-12-20-pilot-report.md). The pilot used device-default OpenRouter routing across four upstream providers and `max_tokens` 2048; this cohort pinned one serving endpoint and used `max_tokens` 4096. The cohorts are not pooled.

## Environment and preflight

- Host: Linux x86_64; Python `3.14.9`; C compiler `cc (Ubuntu 15.2.0-16ubuntu3) 15.2.0`.
- `python3 experiments/002-ai-edit/experiment.py self-test` passed all offline checks before inference (five fixtures 256/256, unchanged answers 253/256 in every arm, 5/5 invalid-answer rejections).
- Prompt preparation used the unchanged existing `prepare` command in a fresh `0700` private directory. All five SHA-256 hashes and byte lengths matched the first pilot exactly:

| Arm | Prompt UTF-8 bytes | SHA-256 |
| --- | ---: | --- |
| `c` | 1,344 | `40ec420187a95b9ade8aeaf24e138347ca495d4a98e5ec8661133f546cc40cea` |
| `object-json` | 2,227 | `2a5ea898cb7227cb682da82b1101a791478bafba907fd8a1f884356d79f09165` |
| `numeric-rows` | 1,825 | `4c7412380bdb59e32a6d59c3deeae38113450c27c97faf5ae207dce1b00d18f0` |
| `word64-hex` | 2,206 | `082246c2bfe053e632fa17160050884d1d00fce9c38e43113dd1c0c2286a283c` |
| `numeric-patch` | 2,037 | `80cc49019852b64ce1432921f8b9d5f35d712128981579d87e2f73a44f5fbdce` |

- OpenRouter endpoint metadata was checked before the run (free metadata call): 62 eligible endpoint entries existed for the exact model. The selected entry was `Relace` tag `relace/prime`, service tier `priority`, status active (`status: 0`), quantization `unknown`, context 1,048,576, max completion 943,718, pricing `0.00000002` USD/input token, `0.0000001` USD/output token, `0.000000014` USD/cached input token. Its supported parameters included `max_tokens`, `temperature`, `reasoning`, `reasoning_effort`, `response_format` and `tools`. The credential was verified with the free key endpoint; it was read only from the environment and never written to disk or output.
- The driver's local mock-only test suite passed 7/7 tests before the paid run (schedule determinism/permutations, request construction and pinning, sanitization, provider-mismatch abort, budget refusal before request, timeout counted without retry, checkpoint creation, refusal to reuse a run directory). No paid test calls were made during development.

## Pre-registration and settings

The complete schedule, run identity, endpoint/pin, price assumptions and prompt hashes were written to `2026-12-20-repeat-preregistration.json` before the first paid request. One random seed, **`159331553`**, generated five blocks, each a permutation of all five arms; each arm appears once per block (5 attempts per arm, 25 total):

| Block 1 | Block 2 | Block 3 | Block 4 | Block 5 |
| --- | --- | --- | --- | --- |
| `numeric-rows` | `numeric-rows` | `c` | `c` | `object-json` |
| `numeric-patch` | `word64-hex` | `word64-hex` | `numeric-rows` | `word64-hex` |
| `c` | `c` | `numeric-patch` | `word64-hex` | `c` |
| `word64-hex` | `numeric-patch` | `numeric-rows` | `object-json` | `numeric-patch` |
| `object-json` | `object-json` | `object-json` | `numeric-patch` | `numeric-rows` |

Identical settings for every request: endpoint `https://openrouter.ai/api/v1/chat/completions`; model `deepseek/deepseek-v4.1-flash-1214`; system message `Follow the user's task and output contract.`; unmodified prepared user prompt; `max_tokens` **4096**; `temperature` 0.0; `reasoning.effort` `low`; `stream` false; no tools, retrieval, history, cross-arm messages, retries or repair calls. Routing body was `{"order":["relace/prime"],"allow_fallbacks":false}`. Each request was a fresh independent direct HTTP call, sequential overall; no Hermes-agent conversation was used as the subject.

**Budget preflight:** the conservative formula charged per attempt `2 * ((prompt_bytes + 512 framing-token allowance) * 0.00000002 + 2 * 4096 * 0.0000001)`, using the selected endpoint's verified prices, a 512-token system/framing allowance, 2x completion/reasoning safety and 2x fee/tax safety. The pre-registered all-25-request bound was **USD 0.0433998**, below the approved USD 1.00 ceiling. The driver checked the remaining bound before every submission and charged the bound even for failures/timeouts; it made no retries. The sum actually reported by OpenRouter was **USD 0.00384736**.

Run wall clock: started `2026-12-20T18:48:25Z`, finished `2026-12-20T18:50:47Z`. All 25 responses verified `model == deepseek/deepseek-v4.1-flash-1214`, `provider == Relace`, `service_tier == priority`; no provider mismatch or abort occurred.

## Outcomes by arm

Every scheduled attempt was submitted once. "Completed" below means an HTTP/model/provider-verified response, not a passing answer. No transport or provider failures occurred; all five failures are visible-output truncations (`finish_reason: length`, `content: null`) and were judged as empty answers.

| Arm | Scheduled / attempted | HTTP+model verified | Passed 256/256 | Truncated outputs | Format/empty rejections | Compile errors | Other failed cases |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `c` | 5 / 5 | 5 | 5 | 0 | 0 | 0 | 0 |
| `object-json` | 5 / 5 | 5 | 5 | 0 | 0 | 0 | 0 |
| `numeric-rows` | 5 / 5 | 5 | 5 | 0 | 0 | 0 | 0 |
| `numeric-patch` | 5 / 5 | 5 | 5 | 0 | 0 | 0 | 0 |
| `word64-hex` | 5 / 5 | 5 | 0 | 5 | 5 | 0 | 256 cases failed per attempt (0/256 each) |
| **Total** | **25 / 25** | **25** | **20** | **5** | **5** | **0** | — |

All 20 successful answers passed every one of the 256 input combinations. Five responses per successful arm were not necessarily byte-identical: `object-json` produced four distinct valid graphs (four 548-byte variants plus one 550-byte variant with node 15 and a reordered `ne`), while `c`, `numeric-rows` and `numeric-patch` were byte-identical across their five trials.

## Per-attempt statistics with denominators

Values are provider-reported figures as returned; medians with `[min–max]` ranges. Token figures are **not** visible-output estimates. `response bytes` is UTF-8 content length, distinct from tokens.

### All attempted requests (n = 5 per arm, n = 25 overall)

| Arm (n) | Total tokens median [min–max] | Input tokens median [min–max] | Completion tokens median [min–max] | Reasoning tokens median [min–max] | Cached prompt tokens median [min–max] (cache-hit attempts) | Latency s median [min–max] | Reported cost USD median [min–max] | Response bytes median [min–max] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `c` (5) | 574 [509–591] | 362 [362–362] | 212 [147–229] | 212 [143–229] | 0 [0–0] (0/5) | 1.065 [0.948–1.175] | 0.00002844 [0.00002194–0.00003014] | 133 [133–133] |
| `object-json` (5) | 1,301 [1,249–1,339] | 676 [676–676] | 625 [573–663] | 400 [396–541] | 256 [0–256] (4/5) | 2.345 [2.314–2.924] | 0.000074484 [0.000069284–0.00007982] | 548 [548–550] |
| `numeric-rows` (5) | 1,574 [1,452–1,705] | 567 [567–567] | 1,007 [885–1,138] | 921 [792–1,054] | 256 [0–256] (4/5) | 4.150 [3.885–6.274] | 0.000110504 [0.00009984–0.000123604] | 125 [125–125] |
| `numeric-patch` (5) | 1,909 [1,505–2,012] | 616 [616–616] | 1,293 [889–1,396] | 1,293 [889–1,396] | 256 [0–256] (3/5) | 6.076 [4.143–6.974] | 0.00014162 [0.00010122–0.000150384] | 72 [72–72] |
| `word64-hex` (5) | 4,737 [4,737–4,737] | 641 [641–641] | 4,096 [4,096–4,096] | 4,096 [4,096–4,096] | 256 [0–256] (4/5) | 14.485 [13.996–15.469] | 0.000420884 [0.000420884–0.00042242] | 0 [0–0] |
| **All 25** | **1,561 [509–4,737]** | — | — | — | — | **4.143 [0.948–15.469]** | **0.000109204 [0.00002194–0.00042242]** | — |

Totals over all 25 attempts: reported input 14,310 tokens (sum of reported `prompt_tokens`), reported completion 35,842 tokens, reported total 50,152 tokens, reported reasoning 34,526 tokens, reported cached prompt 3,840 tokens across 15 cache-hit attempts; total reported cost USD 0.00384736; total summed request latency 142.056 s. All sums use the 25-attempt denominator and include the five truncated attempts.

### Successful-only requests (explicitly labeled; avoid survivorship bias)

For the four arms with 5/5 success, the successful-only subset is all five requests, so every statistic is identical to the all-attempt row above, with denominator n = 5. Those rows are retained here as the labeled successful subset: `c` n=5, `object-json` n=5, `numeric-rows` n=5, `numeric-patch` n=5. For `word64-hex`, the successful-only denominator is **n = 0**, so no successful-only statistics exist; its cost/token/latency burden is excluded from that subset and must not be silently dropped from the all-attempt totals. In particular, the cheapest successful subset cannot be compared by dropping `word64-hex` failures from the attempt denominator.

## Token-accounting observations

- In 8 of the 20 nonempty responses, reported `completion_tokens` equaled reported `reasoning_tokens` exactly while `content` was nonempty (for example `c` attempt 3: 229 completion, 229 reasoning, 133 content bytes; `numeric-patch` attempt 9: 1,293 completion, 1,293 reasoning, 72 content bytes). The opposite cases have `reasoning_tokens` strictly below `completion_tokens`. Provider definitions do not make hidden reasoning and visible-answer token counts separable by subtraction here, so no such subtraction is reported.
- All five `word64-hex` responses reported `completion_tokens = reasoning_tokens = 4096` (the raised limit), `finish_reason = length`, `native_finish_reason = length`, and `content = null`. Raising the common limit from 2048 to 4096 did not make this arm emit a visible answer; it only doubled its token/latency/cost consumption in every block. This is a budget-induced truncation failure, not a transport failure.
- Reported `prompt_tokens` stayed constant per arm (362 / 676 / 567 / 616 / 641) while `prompt_tokens_details.cached_tokens` was 256 on 15 later attempts and 0 on the first/later uncached ones. We report both raw fields as returned and do not infer an alternative input total.
- `object-json` attempt 10 returned a valid 550-byte graph (result ID 15, 16 nodes) instead of 548 bytes; it still compiled and passed 256/256. This is a formatting/normalization variation, not a failure.

## Cross-arm comparison

With n = 5 per arm on one small hypothetical task, no statistical-superiority claim is made. Observed within this cohort: `c`, `object-json`, `numeric-rows` and `numeric-patch` each solved 5/5 first attempts; `word64-hex` solved 0/5, truncated in every block at the common 4096-token ceiling. Among the four successful arms, the targeted numeric patch had the smallest response bytes (72 vs 133 for C and 125/548 for full graph forms) and the shortest prompt except for C, but it had the **highest median total tokens (1,909)** and highest median latency (6.076 s) among successful arms because its reasoning/completion usage was larger; the C expression had the lowest median total tokens (574) and lowest latency (1.065 s), while the smallest response byte count did not translate into the smallest model token cost. The compact hexadecimal graph interface failed completely at this budget. This reinforces the experiment's central distinction: **storage compactness is not AI-interface efficiency**; prompt+response bytes, hidden reasoning usage, completion reliability and latency must all be measured at the model interface, and a graph representation that is small on disk can be worse or unusable for a model under a fixed output budget.

## Grader output and data

The existing judge was run directly on each unmodified returned answer after all requests finished. The 20 successful answers each returned `{"compiled": true, "cases": 256, "passed": 256, "first_counterexample": null}` with exit 0. The five `word64-hex` empty answers each returned `{"compiled": false, "cases": 0, "passed": 0, "diagnostic": "empty or oversized answer"}` with exit 1.

- Pre-registration: `2026-12-20-repeat-preregistration.json`.
- Credential-free driver: `cohort_driver.py`; local mock tests: `test_cohort_driver.py`.
- Sanitized per-attempt data with grader outcomes: `2026-12-20-repeat-results.json`. It contains response content, raw reported usage fields, provider/service tier, timings, settings, prompt hashes and grader output; it does not contain hidden reasoning text, raw provider envelopes, credentials, account identifiers or local configuration.

## Limitations

- Serving was pinned to one endpoint (`relace/prime`, `service_tier: priority`) and verified on every response; behavior on other providers is untested in this cohort.
- n = 5 attempts per arm, one task and one model/settings combination; token/latency/cost ranges are descriptive only, and the small finite test domain does not establish general language quality.
- The driver counts every attempted submission including failures, but no failure replacement was made. The run had no transport/provider errors; the only failures were model truncations.
- The 4096-token common budget materially changed the hex arm's resource use compared with the 2048 pilot; no cross-cohort pooling is valid.
- The first pilot remains preserved unchanged in the repository; it is reported separately and not merged into these summaries.
