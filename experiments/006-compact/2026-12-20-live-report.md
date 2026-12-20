# Experiment 006 — guarded conditional updates vs semantic and C (live report)

**Branch:** `experiment/006-compact` (based on `c604202d94b51f7d681622ef7c26f14027d56cc2`, no merge)  
**Pre-registration commit:** `8d2ce487ac0fc039a256f3b393aa8ecbf7ab52df` (driver, guarded/semantic/C tool scope, corrected totals aggregation, 15 local mock/isolation tests, controls, schedule/prompt/tool hashes and price bound committed before any paid call)  
**Model / endpoint:** `deepseek/deepseek-v4.1-flash-1214` via OpenRouter, pinned to `relace/prime` (`Relace`, `service_tier: priority`, fallbacks disabled)  
**Run ID:** `2dae17fd10002ab3`; schedule seed `1904197957`  
**Status:** Complete. 15/15 trials attempted and produced one final edit each; **13/15** first edits were correct (`c` 5/5, `guarded` 5/5, `semantic` 3/5). The two semantic failures were retained: one malformed edit rejected atomically (`missing or mistyped operand`) and one accepted edit that failed 4,212/5,769 differential cases. 30/75 allowed submissions were used; provider-reported cost USD 0.001684348.

## Offline preflight and isolation before spending

The two pinned Le_1_Pro v1.3.0 reference files were read without modifying Le_1_Pro and verified by Git blob ID (`hmi_model.c` `ae47b2cb23071899b5ca421c4e358c9a61c4745`, `hmi_model.h` `01fbd09d22dae3468568f92d38c981dea79afce0`). Running `python3 experiments/006-compact/guarded.py /path/to/pinned/hmi_model-directory` reproduced the required preflight: **PASS 5,769 cases, 28 baseline differences, 9 rejected edits** (eight invalid/replay-scope cases plus replay rejection). The guarded authored fixture passed all 5,769 cases through the evaluator and strict C17 compilation; the unchanged baseline differed in 28/5,769 cases.

Before inference, the pre-registered isolation and mock suite (15/15 tests passing) verified:

- Reuse of the Experiment 005 isolated grader (`experiments/005-comparison/sandbox_grader.py`) and its 5,769-case oracle (841 original pilot cases + 4,928 independent held-out boundary/seeded cases). Model-written C is compiled and run only inside the `bwrap` sandbox (`--unshare-all`, no network/secrets/host writable bind, read-only system roots, `--cap-drop ALL`, tmpfs work directory, strict C17, ulimits and process-group timeouts); the host never loads untrusted native code. A sandbox probe confirmed the API-key environment, host `/etc`/repo reads and host writes are unavailable.
- Fresh `Program()`/`CSession` state per trial; scope restrictions for all arms: `c` only `hmi_model_touch_up` query/edit with exact unique substring match and scope validation; `semantic` only handler `up` and roots `selected`/`event`; `guarded` only `Guarded.query([...])` and `Guarded.edit(revision, when, assign)` on the same fresh Program. Invalid, stale, malformed, out-of-scope or replayed edits are rejected atomically and stop the trial without repair.
- Mock driver paths: query-then-edit for all three arms, invalid guarded/semantic/C edits, provider/model/tier mismatch abort, budget stop before request, five-call limit, existing-run refusal, sanitization (no key/raw envelope/hidden reasoning/reference source), and **correct nested per-call totals aggregation** (the 005 aggregation issue is fixed and asserted against raw call fields).
- Preflight controls through the isolated grader: `c`, `semantic` and `guarded` authored controls each passed 5,769/5,769; baseline failed 28/5,769; guarded rejection count 9.

## Pre-registered settings, prompts and schedule

Full pre-registration is `2026-12-20-live-preregistration.json` (written before the first paid request): exact settings, schedule, prompt/tool hashes, limits, price assumptions, artifact hashes and isolation preflight.

| Setting | Value |
| --- | --- |
| Endpoint / model | `https://openrouter.ai/api/v1/chat/completions` / `deepseek/deepseek-v4.1-flash-1214` |
| Provider pin | `provider: {"order":["relace/prime"],"allow_fallbacks":false}`; expected `Relace` / `priority` |
| Tools | Equivalent `query` and single final `edit` tools for all arms (`tool_choice: required`, `parallel_tool_calls: false`) |
| Temperature / reasoning | `0.0` / `effort: low` |
| Output limit / context bound | `max_tokens: 4096` per call; max `32,768` serialized request bytes per call |
| Trial limits | Fresh context; max 5 inference calls; first edit attempt ends trial; no repair |
| Experiment limits | 5 complete randomized blocks × 3 arms = 15 trials; max 75 billable submissions; USD 1.00 budget |
| Task context | Same system/user message and explicit target (`up` / `hmi_model_touch_up`, outputs `selected` and `event`) for all arms |

Prompt/tool SHA-256 hashes (recorded pre-registration): system `3368c10851a6069ada4be0d042807ce3a00281d13d90bb2de50f264255d35c33`; user `ad9762fdb05eacf467be20984b597fce366f528ed2e0091422c8de5a8b76356c`; tools `c` `fc165d6bf659c6286121037984b32faa0c70c09b24fff450add594972f27554f`, `semantic` `35bc1f34e3c2a1f6fffbc832acff96d21e13790fe3dffeb7f8e4b69b1f85b18b`, `guarded` `b6bafa63e001de246fd2e8047f05ec5392c92c7cd63271f45a0f5d6b8e593d24`. The guarded tool description states view-local predicate names, boolean guard operators `and`/`or`/`not` (depth 4) and literal domains (`selected ∈ [-1,0,1,2]`, `event ∈ [-2,-1,0,1,2]`) without naming a required predicate.

Schedule (`pilot.schedule()`-independent pre-registered seed `1904197957`; every block is a permutation of `c`, `semantic`, `guarded`):

| Block 1 | Block 2 | Block 3 | Block 4 | Block 5 |
| --- | --- | --- | --- | --- |
| `c` | `semantic` | `guarded` | `guarded` | `semantic` |
| `semantic` | `guarded` | `c` | `c` | `guarded` |
| `guarded` | `c` | `semantic` | `semantic` | `c` |

**Pricing and budget:** endpoint metadata was verified before pre-registration and again before execution (62 listed endpoints; selected `relace/prime`, provider `Relace`, service tier `priority`, status active, required tool/tool-choice parameters supported; prompt `0.00000002` USD/token, completion `0.0000001` USD/token, cache read `0.000000014` USD/token). Conservative per-call bound `2 * ((32768 * prompt_price) + (2 * 4096 * completion_price))` = **USD 0.00294912**; all-75-call bound = **USD 0.221184**, under the USD 1.00 cap. Before each call the driver enforced the cumulative bound, including cumulative history, full tool schemas, framing, reasoning and fees; a private durable ledger recorded every `before_submit` and `after_response` (30 each, plus 15 trial-finished entries), and the run never reused the 005 paid ledger.

## Execution integrity

All 15 trials ran sequentially with fresh contexts. All 30 submitted requests returned HTTP 200 with exact model, `provider: Relace`, `service_tier: priority`, finish reason `tool_calls`; no provider/transport errors, truncations, retries, repairs or aborts occurred. Attempted submissions: **30/75** (15 query turns + 15 edit turns; all trials used exactly 2 calls). Provider-reported cost was **USD 0.001684348**; cumulative conservative bound USD 0.0884736. Assistant visible `content` was null on all 30 calls (tool-call turns only); hidden reasoning text, raw provider envelopes, credentials and private ledger data remain private and were not published. All provider usage fields were present on every call (no missing metrics); totals were summed from each call's nested provider usage and independently verified against raw per-call fields and global cost (`aggregation_verification: verified`, 15 trials / 30 calls checked).

Run wall clock: `2026-12-20T19:50:03Z`–`19:50:47Z`.

## Per-trial outcomes

`Cases` is the full 5,769-case differential set (841 pilot + 4,928 held-out) for accepted edits; a rejected edit has no candidate to grade. `First-edit correct` requires accepted edit + strict C17 compile/run + every case and evaluator agreement. `Tool args` / `edit args` are UTF-8 bytes of serialized tool arguments (distinct from tokens).

| Trial | Block | Arm | Calls | Edit outcome | First-edit correct | Cases passed | Tool args bytes | Edit args bytes | Latency s | Reported cost USD |
| ---: | ---: | --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | `c` | 2 | accepted | true | 5769/5769 | 429 | 396 | 1.941 | 0.000074788 |
| 2 | 1 | `semantic` | 2 | rejected: `missing or mistyped operand` | false | n/a | 1200 | 1155 | 5.336 | 0.000182660 |
| 3 | 1 | `guarded` | 2 | accepted | true | 5769/5769 | 178 | 148 | 3.771 | 0.000117700 |
| 4 | 2 | `semantic` | 2 | accepted | true | 5769/5769 | 1184 | 1139 | 3.276 | 0.000149416 |
| 5 | 2 | `guarded` | 2 | accepted | true | 5769/5769 | 178 | 148 | 2.276 | 0.000094656 |
| 6 | 2 | `c` | 2 | accepted | true | 5769/5769 | 429 | 396 | 1.573 | 0.000074188 |
| 7 | 3 | `guarded` | 2 | accepted | true | 5769/5769 | 178 | 148 | 3.182 | 0.000109220 |
| 8 | 3 | `c` | 2 | accepted | true | 5769/5769 | 429 | 396 | 1.471 | 0.000070380 |
| 9 | 3 | `semantic` | 2 | accepted | true | 5769/5769 | 1184 | 1139 | 3.511 | 0.000136480 |
| 10 | 4 | `guarded` | 2 | accepted | true | 5769/5769 | 178 | 148 | 3.463 | 0.000108920 |
| 11 | 4 | `c` | 2 | accepted | true | 5769/5769 | 429 | 396 | 1.865 | 0.000078580 |
| 12 | 4 | `semantic` | 2 | accepted | false | 1557/5769 | 706 | 661 | 3.553 | 0.000138380 |
| 13 | 5 | `semantic` | 2 | accepted | true | 5769/5769 | 1184 | 1139 | 4.657 | 0.000176280 |
| 14 | 5 | `guarded` | 2 | accepted | true | 5769/5769 | 178 | 148 | 2.609 | 0.000105320 |
| 15 | 5 | `c` | 2 | accepted | true | 5769/5769 | 445 | 412 | 1.659 | 0.000067380 |

**Retained failure detail.** Trial 2 (`semantic`) submitted an expression tree the semantic adapter rejected atomically (`missing or mistyped operand`); no candidate was compiled or graded, and no repair was attempted. Trial 12 (`semantic`) was accepted but its changed expressions failed 4,212/5,769 cases (pilot 630/841 failed; held-out 3,582/4,928 failed; first counterexample: `up` ineligible release with `selected=0`, `active_control=-1`, `touch_active=0` expected event `-1`/unchanged state, actual event `-2`/selected `-1`). The graph evaluator had 4,212 mismatches while evaluator-vs-generated-C mismatches were 0; the generated C faithfully implemented the wrong edit. All 5 C trials and all 5 guarded trials compiled and passed 5,769/5,769; guard-body evaluator mismatches and evaluator-vs-generated-C mismatches were 0 for every accepted guarded edit; C candidates passed all cases each.

## Per-trial token usage (reported raw fields; no subtraction)

All-turn columns include the query turn and the final edit turn; edit-turn columns isolate the edit call separately for every trial. Values are provider-reported fields as returned; missing fields: none.

| Trial | Arm | All input | All completion | All total | All reasoning | All cached | Edit input | Edit completion | Edit total | Edit reasoning | Edit cached |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `c` | 2063 | 366 | 2429 | 281 | 512 | 1192 | 318 | 1510 | 270 | 512 |
| 2 | `semantic` | 2168 | 1393 | 3561 | 1258 | 0 | 1241 | 1315 | 2556 | 1180 | 0 |
| 3 | `guarded` | 2220 | 733 | 2953 | 615 | 0 | 1249 | 648 | 1897 | 530 | 0 |
| 4 | `semantic` | 2168 | 1122 | 3290 | 1002 | 1024 | 1241 | 1044 | 2285 | 924 | 512 |
| 5 | `guarded` | 2220 | 564 | 2784 | 474 | 1024 | 1249 | 490 | 1739 | 400 | 512 |
| 6 | `c` | 2063 | 360 | 2423 | 283 | 512 | 1192 | 309 | 1501 | 269 | 512 |
| 7 | `guarded` | 2220 | 725 | 2945 | 604 | 1280 | 1249 | 651 | 1900 | 530 | 768 |
| 8 | `c` | 2063 | 368 | 2431 | 286 | 1280 | 1192 | 317 | 1509 | 272 | 768 |
| 9 | `semantic` | 2168 | 1008 | 3176 | 1002 | 1280 | 1241 | 928 | 2169 | 922 | 768 |
| 10 | `guarded` | 2220 | 722 | 2942 | 618 | 1280 | 1249 | 637 | 1886 | 533 | 768 |
| 11 | `c` | 2063 | 450 | 2513 | 283 | 1280 | 1192 | 399 | 1591 | 269 | 768 |
| 12 | `semantic` | 2168 | 1027 | 3195 | 993 | 1280 | 1241 | 958 | 2199 | 924 | 768 |
| 13 | `semantic` | 2168 | 1406 | 3574 | 1343 | 1280 | 1241 | 1337 | 2578 | 1329 | 768 |
| 14 | `guarded` | 2220 | 686 | 2906 | 612 | 1280 | 1249 | 601 | 1850 | 527 | 768 |
| 15 | `c` | 2063 | 338 | 2401 | 281 | 1280 | 1192 | 287 | 1479 | 267 | 768 |

30 calls total: query 15, edit 15; all finish reasons `tool_calls`; visible content bytes 0; 24/30 calls reported cached prompt tokens > 0; 9/30 reported `completion_tokens == reasoning_tokens` (including tool-call turns), so visible tool-call tokens are not inferred by subtraction.

## Per-arm comparison (n = 5 trials per arm; all failures retained)

**Primary comparison — provider-reported completion tokens per trial, all turns, with first-edit pass rate:**

| Arm (n=5) | First-edit pass rate (accepted and correct) | First-edit accepted / rejected | All-turn completion tokens median [min–max] (sum) | Edit-turn completion tokens median [min–max] (sum) | All-turn total tokens median [min–max] (sum) |
| --- | --- | --- | --- | --- | --- |
| `c` | 5/5 (100%) | 5 / 0 | 366 [338–450] (1,882) | 317 [287–399] (1,630) | 2,429 [2,401–2,513] (12,197) |
| `semantic` | 3/5 (60%) | 4 / 1 | 1,122 [1,008–1,406] (5,956) | 1,044 [928–1,337] (5,582) | 3,290 [3,176–3,574] (16,796) |
| `guarded` | 5/5 (100%) | 5 / 0 | 722 [564–733] (3,430) | 637 [490–651] (3,027) | 2,942 [2,784–2,953] (14,530) |

**Detailed per-arm totals, medians and ranges:**

| Arm | Input tokens median [min–max] (sum) | Completion tokens median [min–max] (sum) | Total tokens median [min–max] (sum) | Reasoning tokens median [min–max] (sum) | Cached prompt tokens median [min–max] (sum) | Edit-turn input median [min–max] (sum) | Edit-turn total median [min–max] (sum) | Edit-turn reasoning median [min–max] (sum) | Edit-turn cost USD median [min–max] (sum) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `c` | 2,063 [2,063–2,063] (10,315) | 366 [338–450] (1,882) | 2,429 [2,401–2,513] (12,197) | 283 [281–286] (1,414) | 1,280 [512–1,280] (4,864) | 1,192 [1,192–1,192] (5,960) | 1,509 [1,479–1,591] (7,590) | 269 [267–272] (1,347) | 0.000051668 [0.000047932–0.000059132] (0.000262232) |
| `semantic` | 2,168 [2,168–2,168] (10,840) | 1,122 [1,008–1,406] (5,956) | 3,290 [3,176–3,574] (16,796) | 1,002 [993–1,343] (5,598) | 1,280 [0–1,280] (4,864) | 1,241 [1,241–1,241] (6,205) | 2,285 [2,169–2,578] (11,787) | 924 [922–1,329] (5,279) | 0.000126148 [0.000113012–0.000156320] (0.000665404) |
| `guarded` | 2,220 [2,220–2,220] (11,100) | 722 [564–733] (3,430) | 2,942 [2,784–2,953] (14,530) | 612 [474–618] (2,923) | 1,280 [0–1,280] (4,864) | 1,249 [1,249–1,249] (6,245) | 1,886 [1,739–1,900] (9,272) | 530 [400–533] (2,520) | 0.000084072 [0.000070908–0.000089780] (0.000410704) |
| **All 15** | 2,063 [2,063–2,220] (32,255) | 722 [338–1,406] (11,268) | 2,942 [2,401–3,574] (43,523) | 612 [281–1,343] (9,935) | 1,280 [0–1,280] (14,592) | 1,241 [1,192–1,249] (18,410) | 1,886 [1,479–2,578] (28,649) | 530 [267–1,329] (9,146) | 0.000080472 [0.000047932–0.000156320] (0.001338340) |

**Latency, cost and argument bytes:**

| Arm | All-turn latency s median [min–max] (sum) | Total reported cost USD median [min–max] (sum) | Tool argument bytes median [min–max] (sum) | Edit argument bytes median [min–max] (sum) |
| --- | --- | --- | --- | --- |
| `c` | 1.659 [1.471–1.941] (8.509) | 0.000074188 [0.000067380–0.000078580] (0.000365316) | 429 [429–445] (2,161) | 396 [396–412] (1,996) |
| `semantic` | 3.553 [3.276–5.336] (20.333) | 0.000149416 [0.000136480–0.000182660] (0.000783216) | 1,184 [706–1,200] (5,458) | 1,139 [661–1,155] (5,233) |
| `guarded` | 3.182 [2.276–3.771] (15.301) | 0.000108920 [0.000094656–0.000117700] (0.000535816) | 178 [178–178] (890) | 148 [148–148] (740) |
| **All 15** | 3.182 [1.471–5.336] (44.143) | 0.000108920 [0.000067380–0.000182660] (0.001684348) | 429 [178–1,184] (8,509) | 396 [148–1,139] (7,969) |

## Interpretation and limitations

- **Primary comparison:** on this one eligible repeat-tap task, `c` and `guarded` both achieved 5/5 first-edit correctness; `semantic` achieved 3/5 after retaining one rejected malformed edit and one accepted behavioral regression. Provider-reported all-turn completion-token medians were 366 for `c`, 722 for `guarded`, and 1,122 for `semantic`; edit-turn medians were 317, 637 and 1,044 respectively. `guarded` had the smallest edit-argument payload (148 bytes every trial vs ~1,139 for semantic and ~396 for C), while its prompt-token count was slightly higher than the other arms because the guarded tool schema/query payload is part of the request context; all tool-schema and history costs are included in the reported prompt/total tokens.
- **Narrower expressiveness of guarded edits:** `Guarded` exposes a single conditional override at a time: one boolean guard built only from view-local predicate names returned by the latest query (plus `and`/`or`/`not` to depth 4) selects an atomic replacement of literal values for `selected` and/or `event`, with false branches retaining the old outputs; the view is invalidated after an edit. It cannot express arbitrary expression trees, arithmetic, new predicates outside the latest query, multi-branch conditionals beyond one guard plus literal overrides, other handlers, or changes to other state roots. The semantic editor is more general (nested typed expressions over existing nodes); the guarded form is deliberately a smaller edit vocabulary, and all results apply only to this task/domain.
- **Failure modes retained:** semantic trial 2 was rejected atomically; semantic trial 12 compiled and executed but differed on 4,212/5,769 cases. No failures were discarded, repaired or replaced. C and guarded trials had no compile/runtime/scope failures; guarded replay and invalid-edit checks pass in the mock suite.
- **Descriptive only:** five trials per arm, one model/endpoint, one small hypothetical task and one finite 5,769-case regression set. No statistical superiority or general representation ranking is claimed, and results are not pooled with Experiment 005. Hidden reasoning and provider envelopes remain private.

## Deliverables

- Pre-registration: `experiments/006-compact/2026-12-20-live-preregistration.json`
- Driver and tests: `experiments/006-compact/live_driver.py`, `experiments/006-compact/test_live.py`, existing `experiments/006-compact/guarded.py`
- Sanitized per-trial/per-call data with all reported usage fields, edit-turn usage, tool arguments, grader outcomes and aggregate verification: `experiments/006-compact/2026-12-20-live-results.json`
- Offline reproduction: `python3 experiments/006-compact/guarded.py /path/to/pinned/hmi_model-directory`; live runs require the owner-approved credential and were not repeated here.
