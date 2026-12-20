# Experiment 008 — dependency traversal at fixed workspace size live report

**Branch:** `experiment/008-depth` (based on `6953f0b34311f7d9b5a6eb1db68040006ca8f2a5`, no merge)  
**Pre-registration / tested commit:** `95c8ec6ea71249784abe10e5ce9cfe5aa04a29c8` (008 live driver, task/traversal tests, pre-registered schedule, prompts, tool hashes, price bounds and isolated controls committed before any paid call)  
**Model / endpoint:** `deepseek/deepseek-v4.1-flash-1214` via OpenRouter, pinned `relace/prime` (`Relace`, `service_tier: priority`, fallbacks disabled)  
**Run ID:** `a4387b4b21830ea3`; schedule seed `80853` (`depth.schedule()`, 5 blocks × 16 cells = 80 trials)  
**Status:** Complete. 80/80 trials attempted (0 missing attempts); 283/480 allowed submissions used; C 40/40 and guarded 35/40 first-edit correct (5 guarded failures retained: 3 invalid-predicate edit rejections, 1 six-call no-edit with wrong-source queries, 1 length truncation after queries). All 75 accepted edits passed every differential case. Provider-reported cost **USD 0.018215576**; cumulative conservative bound **USD 0.51003392** (all-480 ceiling USD 0.8650752, below USD 1.00).

## Offline preflight and isolated controls before spending

The pinned Le_1_Pro v1.3.0 files were read only; blob IDs `hmi_model.c` `ae47b2cb23071899b5ca421c4ecc8489a61c4745` and `hmi_model.h` `01fbd09d22dae3468568f92d38c981dea79afce0`. Running `python3 experiments/008-depth/depth.py /path/to/pinned/hmi_model-directory` produced **`PASS 5 layouts, 40 compiled routes, 80 trusted controls`**: five independent block layouts, 40 compiled C `_Static_assert` route assertions (8 per block), and 80 trusted offline controls across all scheduled cells.

The pre-registration script independently verified and committed:

- `depth.schedule()` exactly 80 unique cells (5 blocks, depths 1/2/4/8, tasks `repeat`/`invalidate`, arms `c`/`guarded`); fixed workspace of 8 modules per block with 38 routing edges, 4 named outputs per block, all 8 disjoint chains covering terminals `src0..src7`; target path lengths `[1, 2, 4, 8]`, all 8 output path lengths `[1, 1, 2, 2, 4, 4, 8, 8]`.
- Existing 007 task suites: `repeat` **5,769** scaling cases (28 baseline differences) + **1,182** extra held-out cases (8 baseline differences) = **6,951** cases; `invalidate` **6,317** scaling + **1,170** extra = **7,487** cases.
- Four isolated authored controls through the 005 `bwrap` sandbox and 007 grader: `repeat-c` 6,951/6,951, `repeat-guarded` 6,951/6,951, `invalidate-c` 7,487/7,487, `invalidate-guarded` 7,487/7,487; guarded evaluator mismatches 0 and evaluator-vs-generated-C mismatches 0. Unedited modules stayed identical in identity.
- 19 local mock/isolation tests passed: exact schedule, prompt context, tool shape, budget/identity, C scope functions, injected top-level/signature rejection, guarded invalid-edit rejection, stale revisions, duplicate JSON keys, replay/closed-trial rejection, wrong-target/correct-target tracking, first-query accuracy, wrong-query counting, unique keys, isolation escape probe, duplicate-run refusal, context-cap trial failure without request, six-call limit. Model-written native code is never loaded in the host process.

## Pre-registered prompts, context, settings and budget

Full `2026-12-20-live-preregistration.json` contains all 80 exact user messages, system message, tool hashes, schedule/context hashes, endpoint snapshot, price bounds and control results. System message SHA-256 `3368c10851a6069ada4be0d042807ce3a00281d13d90bb2de50f264255d35c33`; tool schema hashes: `c` `052be5616f0c554febbc3e1cb8c3dcea4d825b5b4e04396addddaa1022d189ae`, `guarded` `269e2a3835bf2eeb27fa0e3c6f6838a8c148570c19615b932b0880416a68401a`; each trial records `context_sha256` and `user_message_sha256`.

Each fresh context gives `Trial.context()` exactly: requested output sink and the entire routing table (C `#define` lines for `c`; sorted mapping object for `guarded`), plus common explanation that mapping entries name -> next lead to terminal `src0..src7` source keys, generic down/move/up handler vocabulary, shared ABI/state facts and the behavioral requirement only. No resolved source key, path length, schedule, fixture, grader or other responses were supplied; there are no server-side traversal hints.

| Setting | Value |
| --- | --- |
| Endpoint / model | `https://openrouter.ai/api/v1/chat/completions` / `deepseek/deepseek-v4.1-flash-1214` |
| Provider pin | `provider: {"order":["relace/prime"],"allow_fallbacks":false}`; verify `Relace` / `priority` every call |
| Tools | Equivalent `query` and one final `edit`; `tool_choice: required`, `parallel_tool_calls: false` |
| Temperature / reasoning | `0.0` / `effort: low` |
| Output limit | `max_tokens: 2048` per call; no truncation/compaction of history |
| Context bound | `24,576` serialized request bytes per call including full history, tools, routing context and framing; cap exceedance stops trial without another call |
| Trial / cohort limits | Fresh context/workspace; max 6 calls/trial; stop at first edit including rejection; 80 trials (4 depths × 2 tasks × 2 arms × 5 blocks); max 480 submissions; USD 1.00 budget |
| Grading | Correct-source candidates graded with same isolated 007 differential grader including held-out traces and evaluator comparison; `Trial.correct_target()` tracked independently of behavioral success; a correct edit to the wrong module fails; unedited modules preserved |

**Pricing/budget:** endpoint preflight verified 62 endpoints, `relace/prime` `Relace` priority active, prompt USD `0.00000002`/token, completion USD `0.0000001`/token, cache read USD `0.000000014`/token. Conservative per-call bound `2 * ((24576*2e-8) + (2*2048*1e-7))` = **USD 0.00180224**; all-480 bound **USD 0.8650752** (< USD 1.00). Before every call the driver checked the cumulative bound including full context and failed-attempt exposure; the private ledger recorded `before_submit`/`after_response` for all 283 submissions plus 80 `trial_finished` entries. Actual cumulative bound USD 0.51003392; reported cost USD 0.018215576.

## Execution integrity, traversal accounting and failures

Wall clock `2026-12-20T20:54:53Z`–`21:02:42Z`. All 283 responses HTTP 200 with exact model, provider `Relace`, tier `priority`; 282 `finish_reason: tool_calls`, 1 `length`. No provider/transport errors, retries, repairs or aborts; no missing trials/attempts (80/80); no wrong final targets (0); no unedited module changes (0); no malformed JSON/duplicate keys; no compile/runtime/regression failures among accepted edits. All assistant visible `content` null; hidden reasoning, raw envelopes, credentials, account IDs, reference source and private ledger not published.

**Traversal accounting (reported separately):**

- **First-query source accuracy: 80/80 (100%)** — C 40/40 and guarded 40/40; every cell/depth/task arm subset 5/5. The first query in every trial targeted the resolved source module key.
- **Wrong queries: 5 total in 2/80 trials**, both guarded `invalidate` depth 8 (trial 21 block 1: two wrong-source queries `src0` after initial correct `src3`, later recovered and accepted `src3` edit; trial 51 block 3: three wrong-source queries `src1`/`src2`/`src3` after initial correct `src0`, exhausted six calls with no edit). All other 78 trials had 0 wrong queries.
- **Wrong final targets: 0**; **unedited module changes: 0**.
- **Truncation: 1** (trial 72, guarded `invalidate` depth 4: three correct-source queries then step 4 `finish_reason: length`, `content: null`, no tool call, 2,048 completion/reasoning tokens → `no_edit`).
- **Invalid edits: 3**, all guarded and rejected at first edit with no retry: trial 3 (block 0, depth 2, invalidate) `when: ["v0"]` array instead of predicate; trial 11 (block 0, depth 4, repeat) `when: ["and", "v7", ["eq","selected","v2"]]` unsupported field predicate; trial 39 (block 2, depth 4, invalidate) `when: ["ne","touch_active",0]` unsupported field predicate. Each stopped immediately on first edit including rejection; no candidate graded.
- **Regressions: 0**; all 75 accepted candidates passed every case (`repeat` 6,951/6,951; `invalidate` 7,487/7,487), guarded evaluator-vs-generated-C mismatches 0.

**Retained failed trials (5, all guarded):**

| Trial | Block | Depth | Task | Arm | Status | Calls | Failure detail |
| ---: | ---: | ---: | --- | --- | --- | ---: | --- |
| 3 | 0 | 2 | `invalidate` | `guarded` | `edit_rejected` | 3 | Queried `down`, `move` then rejected `when: ["v0"]` invalid predicate; no retry |
| 11 | 0 | 4 | `repeat` | `guarded` | `edit_rejected` | 4 | Queried `down`, `move`, `up` then rejected unsupported `eq` field predicate; no retry |
| 39 | 2 | 4 | `invalidate` | `guarded` | `edit_rejected` | 3 | Queried `down`, `move` then rejected unsupported `ne` field predicate; no retry |
| 51 | 3 | 8 | `invalidate` | `guarded` | `no_edit` | 6 | First query correct; 3 subsequent wrong-source queries; six calls exhausted without edit |
| 72 | 4 | 4 | `invalidate` | `guarded` | `no_edit` | 4 | Three correct queries then `finish_reason: length` truncated response with no tool call |

## Per-cell all-attempt correctness, calls, latency, cost and argument bytes

Each arm has n=5 attempted trials per depth/task cell (all retained in all-attempt denominators). Calls show median [range] and total query/edit counts.

| Depth | Task | Arm | Correct/5 | Calls med [range] (Q/E) | Tool arg bytes med [range] (sum) / edit arg med [range] (sum) | Latency s med [range] (sum) | Cost USD med [range] (sum) |
| ---: | --- | --- | ---: | --- | --- | --- | --- |
| 1 | `repeat` | `c` | 5/5 | 3 [3–4] (11/5) | 470 [470–501] (2381) / 410 [410–410] (2050) | 2.871 [2.587–4.011] (15.123) | 0.000131796 [0.000130096–0.000186796] (0.000718944) |
| 1 | `repeat` | `guarded` | 5/5 | 3 [3–4] (11/5) | 238 [238–269] (1221) / 178 [178–178] (890) | 5.763 [5.050–9.169] (31.611) | 0.000219096 [0.000201860–0.000327412] (0.001194024) |
| 1 | `invalidate` | `c` | 5/5 | 4 [3–4] (14/5) | 721 [566–755] (3390) / 630 [504–664] (2964) | 5.453 [3.377–7.017] (26.700) | 0.000202704 [0.000156668–0.000270092] (0.001073572) |
| 1 | `invalidate` | `guarded` | 5/5 | 3 [3–4] (11/5) | 356 [356–385] (1809) / 294 [294–294] (1470) | 6.682 [6.110–9.448] (37.613) | 0.000252956 [0.000233564–0.000315492] (0.001350892) |
| 2 | `repeat` | `c` | 5/5 | 3 [3–4] (11/5) | 470 [470–501] (2381) / 410 [410–410] (2050) | 2.872 [2.783–3.437] (14.944) | 0.000133588 [0.000132232–0.000188652] (0.000723572) |
| 2 | `repeat` | `guarded` | 5/5 | 4 [4–4] (15/5) | 269 [269–269] (1345) / 178 [178–178] (890) | 6.855 [5.999–8.366] (35.355) | 0.000276412 [0.000251384–0.000306612] (0.001397332) |
| 2 | `invalidate` | `c` | 5/5 | 4 [3–4] (14/5) | 627 [566–755] (3330) / 536 [504–664] (2904) | 3.931 [3.422–4.610] (19.981) | 0.000196484 [0.000145960–0.000209348] (0.000945964) |
| 2 | `invalidate` | `guarded` | 4/5 | 3 [3–4] (11/5) | 356 [356–385] (1813) / 294 [294–298] (1474) | 5.615 [4.410–8.983] (30.800) | 0.000218620 [0.000207084–0.000359960] (0.001224304) |
| 4 | `repeat` | `c` | 5/5 | 3 [3–4] (12/5) | 470 [454–501] (2396) / 410 [394–410] (2034) | 4.212 [3.263–4.308] (19.378) | 0.000158560 [0.000147660–0.000196432] (0.000835000) |
| 4 | `repeat` | `guarded` | 4/5 | 3 [3–4] (11/5) | 238 [238–279] (1231) / 178 [178–188] (900) | 6.906 [6.006–7.181] (33.489) | 0.000246824 [0.000225724–0.000266868] (0.001227308) |
| 4 | `invalidate` | `c` | 5/5 | 4 [3–4] (14/5) | 627 [566–953] (3494) / 536 [504–862] (3068) | 4.676 [3.125–6.153] (23.199) | 0.000197712 [0.000152160–0.000274420] (0.001057180) |
| 4 | `invalidate` | `guarded` | 3/5 | 3 [3–4] (13/4) | 356 [91–440] (1628) / 294 [0–378] (1260) | 6.055 [5.579–11.440] (34.897) | 0.000237484 [0.000222564–0.000366060] (0.001327560) |
| 8 | `repeat` | `c` | 5/5 | 4 [3–4] (13/5) | 501 [470–501] (2443) / 410 [410–410] (2050) | 4.806 [3.315–5.353] (21.976) | 0.000210252 [0.000141360–0.000225324] (0.000953884) |
| 8 | `repeat` | `guarded` | 5/5 | 3 [3–4] (11/5) | 238 [238–269] (1221) / 178 [178–178] (890) | 6.779 [6.215–7.953] (34.360) | 0.000251560 [0.000221904–0.000267396] (0.001237696) |
| 8 | `invalidate` | `c` | 5/5 | 4 [3–4] (14/5) | 627 [595–953] (3430) / 536 [504–862] (3004) | 5.297 [4.311–5.588] (25.598) | 0.000209004 [0.000204360–0.000243512] (0.001077544) |
| 8 | `invalidate` | `guarded` | 4/5 | 4 [3–6] (19/4) | 385 [184–447] (1757) / 294 [0–294] (1176) | 9.128 [7.845–14.070] (49.563) | 0.000338988 [0.000290064–0.000526504] (0.001870800) |

## Per-cell all-attempt token usage (median [min–max] (sum); n=5 each)

| Depth | Task | Arm | Completion all | Query completion | Edit completion | Input | Cache | Total | Reasoning |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `repeat` | `c` | 509 [478–687] (2732) | 232 [200–431] (1353) | 277 [256–299] (1379) | 4806 [4806–6980] (26204) | 2304 [2304–3584] (13056) | 5315 [5284–7667] (28936) | 493 [361–533] (2369) |
| 1 | `repeat` | `guarded` | 1275 [1118–1949] (6982) | 202 [180–266] (1052) | 1095 [910–1683] (5930) | 5271 [5271–7624] (28708) | 2560 [2304–3328] (13056) | 6546 [6389–9573] (35690) | 1233 [1004–1786] (6519) |
| 1 | `invalidate` | `c` | 888 [725–1439] (5215) | 407 [297–453] (1952) | 440 [419–990] (3263) | 6924 [4746–6924] (32442) | 4096 [1792–4096] (16128) | 7812 [5471–8363] (37657) | 815 [701–1350] (4888) |
| 1 | `invalidate` | `guarded` | 1620 [1380–2230] (8527) | 264 [199–474] (1474) | 1421 [941–2002] (7053) | 5239 [5239–7640] (28596) | 2048 [1536–4608] (12288) | 6859 [6619–9522] (37123) | 1518 [1359–2182] (8298) |
| 2 | `repeat` | `c` | 518 [481–767] (2809) | 209 [187–446] (1284) | 297 [278–350] (1525) | 4806 [4806–6980] (26204) | 2048 [1792–4608] (13568) | 5324 [5287–7747] (29013) | 483 [458–645] (2555) |
| 2 | `repeat` | `guarded` | 1439 [1158–1741] (7317) | 262 [258–270] (1320) | 1181 [897–1472] (5997) | 7624 [7624–7624] (38120) | 3328 [2816–3328] (16128) | 9063 [8782–9365] (45437) | 1254 [994–1644] (6677) |
| 2 | `invalidate` | `c` | 749 [664–932] (3985) | 364 [237–400] (1739) | 427 [347–568] (2246) | 6924 [4746–6924] (32442) | 3072 [2560–4608] (16896) | 7673 [5410–7856] (36427) | 631 [617–901] (3525) |
| 2 | `invalidate` | `guarded` | 1292 [1192–2302] (7384) | 204 [203–282] (1104) | 1081 [989–2020] (6280) | 5239 [5239–7640] (28596) | 2816 [2048–3840] (14336) | 6531 [6431–9942] (35980) | 1249 [1119–2245] (7002) |
| 4 | `repeat` | `c` | 696 [669–778] (3596) | 274 [241–454] (1594) | 427 [302–504] (2002) | 4806 [4806–6980] (28378) | 2816 [2560–4096] (15360) | 5584 [5475–7748] (31974) | 636 [618–676] (3201) |
| 4 | `repeat` | `guarded` | 1405 [1372–1643] (7407) | 302 [254–333] (1513) | 1107 [1070–1389] (5894) | 5271 [5271–7624] (28708) | 2816 [1792–4352] (14592) | 6854 [6643–9029] (36115) | 1354 [1314–1563] (7089) |
| 4 | `invalidate` | `c` | 792 [726–1513] (5005) | 427 [257–755] (2291) | 432 [365–1080] (2714) | 6924 [4746–6924] (32442) | 3328 [2560–3584] (15360) | 7716 [5472–8437] (37447) | 655 [624–1471] (4529) |
| 4 | `invalidate` | `guarded` | 1399 [1270–2363] (7921) | 323 [207–2363] (3560) | 1063 [0–1173] (4361) | 5239 [5239–7640] (30997) | 2816 [1536–3840] (14080) | 6735 [6509–10003] (38918) | 1363 [1253–2363] (7619) |
| 8 | `repeat` | `c` | 983 [606–1103] (4519) | 530 [326–664] (2469) | 453 [269–512] (2050) | 6980 [4806–6980] (30552) | 3840 [2560–4608] (18176) | 7963 [5412–8083] (35071) | 877 [474–937] (3928) |
| 8 | `repeat` | `guarded` | 1511 [1247–1758] (7388) | 295 [251–369] (1504) | 1260 [888–1429] (5884) | 5271 [5271–7624] (28708) | 2304 [1536–3840] (12544) | 6886 [6528–8871] (36096) | 1435 [1144–1592] (6892) |
| 8 | `invalidate` | `c` | 951 [879–1250] (5224) | 532 [350–592] (2519) | 416 [364–898] (2705) | 6924 [4746–6924] (32442) | 3328 [1792–4096] (15616) | 7820 [5994–8174] (37666) | 915 [771–1133] (4726) |
| 8 | `invalidate` | `guarded` | 1945 [1833–3095] (10887) | 763 [537–3095] (5914) | 1139 [0–1410] (4973) | 7640 [5239–13035] (46401) | 4352 [1536–8448] (24320) | 9763 [7184–15942] (57288) | 1813 [1686–2996] (10202) |

### Successful-only denominators

The 12 cell-arm combinations with 5/5 first-edit correctness have successful-only n=5 and identical values to their all-attempt rows. Four cells exclude guarded failures (n=4 for depth 4 repeat guarded, depth 2 invalidate guarded, depth 8 invalidate guarded; n=3 for depth 4 invalidate guarded, which has both a rejected edit and a truncation):

| Depth | Task | Arm | n correct/5 | Completion all | Query completion | Edit completion | Input | Cache | Total | Reasoning | Latency s | Cost USD | Arg bytes (tool/edit) |
| ---: | --- | --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 4 | `repeat` | `guarded` | 4/5 | 1493.5 [1372–1643] (6002) | 299.5 [254–327] (1180) | 1181.5 [1070–1389] (4822) | 5271 [5271–5271] (21084) | 2816 [1792–2816] (10240) | 6764.5 [6643–6914] (27086) | 1435 [1342–1563] (5775) | 6.989 [6.006–7.181] (27.165) | 0.000240946 [0.000225724–0.000252824] (0.000960440) | 238/178 |
| 2 | `invalidate` | `guarded` | 4/5 | 1263 [1192–2302] (6020) | 207.5 [203–282] (900) | 1055.5 [989–2020] (5120) | 5239 [5239–7640] (23357) | 2688 [2048–3840] (11264) | 6502 [6431–9942] (29377) | 1194.5 [1119–2245] (5753) | 5.3895 [4.410–8.983] (24.172) | 0.000217256 [0.000207084–0.000359960] (0.001001556) | 356/294 |
| 4 | `invalidate` | `guarded` | 3/5 | 1393 [1270–1399] (4062) | 320 [207–347] (874) | 1063 [1046–1079] (3188) | 5239 [5239–7640] (18118) | 2816 [1536–3072] (7424) | 6638 [6509–9033] (22180) | 1262 [1253–1378] (3893) | 6.055 [5.579–6.088] (17.722) | 0.000226248 [0.000222564–0.000275204] (0.000724016) | 356/294 |
| 8 | `invalidate` | `guarded` | 4/5 | 1918 [1833–2123] (7792) | 738 [537–806] (2819) | 1217.5 [1128–1410] (4973) | 7640 [5239–13035] (33554) | 3840 [1536–8448] (17664) | 9618 [7184–14926] (41346) | 1780 [1686–1960] (7206) | 8.5645 [7.845–10.519] (35.493) | 0.000327560 [0.000290064–0.000399112] (0.001344296) | 385/294 |

## Paired comparisons per depth and task (guarded − C completion tokens per paired block)

Both arms within each block/depth/task share the same layout, routing table, requested output and target source. All 5 blocks are attempted in every cell; successful-only pairs require both arms first-edit correct in that block.

| Depth | Task | All-attempt paired difference median [min–max] (n pairs) | Successful-only paired difference median [min–max] (n pairs) |
| ---: | --- | --- | --- |
| 1 | `repeat` | +780 [431–1440] (5) | +780 [431–1440] (5) |
| 1 | `invalidate` | +895 [−59–1342] (5) | +895 [−59–1342] (5) |
| 2 | `repeat` | +900 [674–1080] (5) | +900 [674–1080] (5) |
| 2 | `invalidate` | +443 [399–1638] (5) | +465 [399–1638] (4) |
| 4 | `repeat` | +709 [636–914] (5) | +776 [636–914] (4) |
| 4 | `invalidate` | +607 [−243–1176] (5) | +606 [−243–607] (3) |
| 8 | `repeat` | +651 [264–777] (5) | +651 [264–777] (5) |
| 8 | `invalidate` | +940 [875–1845] (5) | +938.5 [875–1066] (4) |

## Overall summaries

| Scope | n | Completion tokens median [range] (sum) | Query completion (median / sum) | Edit completion (median / sum) | Input tokens median (sum) | Cache tokens median (sum) | Total tokens median (sum) | Reasoning tokens median (sum) | Latency s median [range] (sum) | Cost USD median [range] (sum) |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| All-attempt | 80 | 1247.5 [478–3095] (96,898) | 314.5 / 32,642 | 897.5 / 64,256 | 5,271 (499,940) | 2,816 (245,504) | 7,326.5 (596,838) | 1,126.5 (90,019) | 5.516 [2.587–14.070] (454.587) | 0.000220500 [0.000130096–0.000526504] (0.018215576) |
| Successful-only | 75 | 1192 [478–2302] (87,175) | 302 / 26,324 | 897 / 60,851 | 5,271 (461,351) | 2,816 (224,768) | 7,184 (548,526) | 1,120 (80,734) | 5.353 [2.587–10.519] (410.390) | 0.000216396 [0.000130096–0.000399112] (0.016595912) |
| `c` all-attempt | 40 (40 correct) | 773 [478–1513] (33,085) | 372.5 / — | 392.5 / — | 6,924 (241,106) | 3,072 (124,160) | 7,672 (274,191) | 651.5 (29,721) | 4.1115 (166.899) | 0.000192164 (0.007385660) |
| `guarded` all-attempt | 40 (35 correct) | 1427 [1118–3095] (63,813) | 269.5 / — | 1123.5 / — | 5,271 (258,834) | 2,816 (121,344) | 6,900 (322,647) | 1,377 (60,298) | 6.655 (287.688) | 0.000252192 (0.010829916) |

Aggregates were recomputed from individual per-call provider usage and verified (`aggregation_verification`: verified, 80 trials / 283 calls / USD 0.018215576). Every call reported all usage fields (no missing metrics); 270/283 calls reported cached prompt tokens; 144/283 reported `completion_tokens == reasoning_tokens` (including tool-call turns); visible tokens are not inferred by subtraction. Overall tool argument bytes sum 35,270; edit-turn arguments sum 29,074 (guarded median edit 178 bytes repeat / 294 invalidate vs C 410/536; failed guarded edits had no accepted candidate and zero/partial edit payload bytes as applicable).

## Interpretation, crossovers and limitations

- **Traversal finding:** The first query selected the resolved source key in **80/80 trials** (all arms/tasks/depths 5/5), so chain traversal in this representation did not cause first-query source errors. Wrong queries occurred only in 2 guarded depth-8 `invalidate` trials (5 wrong-source queries total); one later recovered to an accepted correct-target edit, the other exhausted six calls. Wrong final targets and unedited-module changes were 0.
- **Correctness:** C passed 40/40 first edits; guarded passed 35/40. All 75 accepted edits passed every differential case with zero regressions; the 5 retained guarded failures were 3 malformed guard expressions (invalid predicate rejected at first edit), 1 six-call wrong-query/no-edit, and 1 length-truncated response with no tool call.
- **Primary token comparison:** Guarded all-trial completion-token medians were higher than C in every cell; paired guarded−C completion differences had positive medians in all 8 depth/task cells, though two individual `invalidate` blocks were slightly negative (−59 at depth 1, −243 at depth 4), so the advantage is not universal block-by-block. Guarded edit-argument bytes are much smaller (178/294 vs C medians 410/536), while guarded reasoning/completion and latency are higher.
- **Total-token and cost crossover (cautious):** Guarded/C median cost ratios were **above 1 in every cell** (repeat 1.662, 2.069, 1.557, 1.197; invalidate 1.248, 1.113, 1.201, 1.622 by depths 1/2/4/8), favoring C on cost. Total-token medians crossed by depth and task: guarded higher for `repeat` depths 1–4 (e.g. 6,546 vs 5,315 at depth 1) but lower at depth 8 (6,886 vs 7,963); guarded lower for `invalidate` depths 1–4 (e.g. 6,859 vs 7,812 at depth 1) but higher at depth 8 (9,763 vs 7,820). No monotonic depth trend is established; this is descriptive single-workspace evidence.
- **What is measured:** Fixed workspace of 8 modules with disjoint forwarding chains; depth changes path length while keeping catalog/workspace size fixed. This isolates traversal depth only for this synthetic representation, not larger workspaces, shared subgraphs, mutation cost growth, or linked applications. Single model/endpoint, two tasks, five blocks per cell (n=5 per arm per cell; 75/80 success), context cap 24,576 bytes (no exceedances), finite differential suites (6,951/7,487 cases). Results are descriptive and **not pooled with Experiment 006 or 007**.

## Deliverables and reproducible charts

- Pre-registration: `experiments/008-depth/2026-12-20-live-preregistration.json`
- Sanitized per-trial/per-call results: `experiments/008-depth/2026-12-20-live-results.json`
- Driver/tests/charts: `experiments/008-depth/live_driver.py`, `test_live.py`, `live_charts.py`, `charts.py`
- Reproducible dependency-free SVG charts (regenerate from published results with `python3 experiments/008-depth/live_charts.py`, which verifies per-call totals and writes `charts/trials.csv`): `charts/prompt_tokens.svg` (input), `charts/completion_tokens.svg`, `charts/total_tokens.svg`, `charts/latency_seconds.svg`, `charts/cost_usd.svg`, `charts/cost_ratio.svg` (guarded/C median cost ratio with parity line), `charts/correctness.svg` (correctness by depth and task with all-attempt denominators).
- Offline reproduction: `python3 experiments/008-depth/depth.py /path/to/pinned/hmi_model-directory`; the live run was a one-time owner-approved cohort and was not repeated.
