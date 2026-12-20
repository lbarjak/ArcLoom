# Experiment 007 — module discovery and edit cost live report

**Branch:** `experiment/007-scaling` (based on `b66f5d2201a27c2ac11005c535c2d5e5076b6ee9`, no merge)  
**Pre-registration / tested commit:** `34276f85202fe20c336bcfe7765e5a1e0a8ae09f` (driver, 007 grader/scope checks, 18 mock/isolation tests, controls, prompts, schedule, hashes and pricing committed before any paid call)  
**Model / endpoint:** `deepseek/deepseek-v4.1-flash-1214` via OpenRouter, pinned to `relace/prime` (`Relace`, `service_tier: priority`, fallbacks disabled)  
**Run ID:** `e73436f222996f1c`; schedule seed `70731` (exact `scaling.schedule()`, 5 blocks 0–4, 80 trials)  
**Status:** Complete. All 80 trials attempted (no missing trial/attempt); 285/480 allowed provider submissions used; 77 edits accepted and all 77 passed every differential case; 3 guarded trials ended with `no_edit` after a 2,048-token length truncation. Provider-reported cost **USD 0.016457064**; conservative cumulative bound **USD 0.5136384** (all-480 ceiling USD 0.8650752, below USD 1.00).

## Offline preflight and controls before spending

The pinned Le_1_Pro v1.3.0 source files were read without modifying Le_1_Pro and verified by Git blob ID (`hmi_model.c` `ae47b2cb23071899b5ca421c4e358c9a61c4745`, `hmi_model.h` `01fbd09d22dae3468568f92d38c981dea79afce0`). Running `python3 experiments/007-scaling/scaling.py /path/to/pinned/hmi_model-directory` reproduced the required baseline:

- `repeat`: **5,769 cases**, **28** baseline differences.
- `invalidate`: **6,317 cases**, **245** baseline differences.
- All **16** offline cells passed (sizes 1, 3, 10, 33 modules = 152, 456, 1520, 5016 nodes; catalogs 20, 58, 191, 628 compact JSON bytes), including compiled C controls, graph evaluator/backend agreement, stale multi-edit rejection and preservation of other module identities.
- Additional held-out traces beyond `scaling.cases` (seed `88071`; targeted selection/second-down/wrong-pointer/same-pointer move-out traces plus random multi-handler traces): `repeat` **1,182 extra cases** (8 baseline differences), `invalidate` **1,170 extra cases** (56 baseline differences). Live grading therefore uses **6,951** cases/trial for `repeat` and **7,487** cases/trial for `invalidate`.
- The 18 local mock/isolation tests passed before inference: exact schedule/pairing, prompt/tool shape, task-specific C scope checks (`hmi_model_touch_up` only for `repeat`; `hmi_model_touch_down` + `hmi_model_touch_move` for `invalidate`, rejecting injected top-level/signature changes), guarded scope and invalid-edit rejection, stale multi-edit atomicity, wrong-target/wrong-panel failure, duplicate JSON keys, isolation escape probe, budget/identity/context-cap/duplicate-run safeguards, and controls.
- Isolated preflight controls through the 005 `bwrap` sandbox passed for `repeat-c` and `repeat-guarded` (6,951/6,951), `invalidate-c` and `invalidate-guarded` (7,487/7,487); guarded evaluator and generated-C mismatches were 0. The host never loads model-written native code.

## Pre-registered settings, context and budget

Full pre-registration is `2026-12-20-live-preregistration.json`: exact 80-trial schedule, paired catalogs, prompt/tool hashes, artifact hashes, endpoint metadata, price assumptions and controls.

| Setting | Value |
| --- | --- |
| Endpoint / model | `https://openrouter.ai/api/v1/chat/completions` / `deepseek/deepseek-v4.1-flash-1214` |
| Provider pin | `provider: {"order":["relace/prime"],"allow_fallbacks":false}`; expected `Relace` / `priority` |
| Tools | Equivalent `query` and single final `edit` tools; `tool_choice: required`, `parallel_tool_calls: false` |
| Temperature / reasoning | `0.0` / `effort: low` |
| Output limit | `max_tokens: 2048` per call |
| Context bound | `24,576` serialized request bytes per call including full history, tool schemas, catalog and framing; no silent truncation (a cap exceedance records trial failure without another call) |
| Trial / cohort limits | Fresh context/workspace; max 6 calls/trial; first edit ends trial; 80 trials (4 sizes × 2 tasks × 2 arms × 5 blocks); max 480 submissions; USD 1.00 budget |
| Task context | Identical catalog, task and panel00 across paired arms in a block; only behavior requirements + shared ABI/domain facts, generic down/move/up handler vocabulary, target panel00 (model chooses opaque key and handlers); no fixture answers, repository/grader access or target key hint |

Prompt/tool SHA-256 hashes are in pre-registration: system `3368c10851a6069ada4be0d042807ce3a00281d13d90bb2de50f264255d35c33`; user templates `repeat` `ae4fee4ca6051f68fc2389bf7b7f8956656e13ff9ec71f1058a6dd4f62c9ec8a`, `invalidate` `1fb5857ebdc02b7eb3355842c0f96766a0b30b7dd44935df3f0525b55f758ec2`; tool schema hashes `c` `5b4da6a8f399a52ba95ed83edcb12b749ee2ec2c5cf17160a471c2a8afc3780a`, `guarded` `13d8311f28ec02413e3df6eab4faa59e5647f782a45551b4b0ed7fb2d1d49a29`; each trial records `catalog_sha256` and `user_message_sha256`. The entire shuffled catalog is supplied once in the initial user context for both arms; no target key or handler hints beyond the common task are supplied.

**Pricing/budget:** endpoint metadata verified before pre-registration and again at execution (62 endpoints; selected `relace/prime`, `Relace`, priority, active; prompt `0.00000002` USD/token, completion `0.0000001` USD/token, cache read `0.000000014` USD/token). Conservative per-call bound `2 * ((24576 * prompt_price) + (2 * 2048 * completion_price))` = **USD 0.00180224**; all-480 bound **USD 0.8650752** (< USD 1.00). The run enforced the cumulative bound before every call, including full history/framing/reasoning charges and failed submissions; private durable checkpoints recorded `before_submit` and `after_response` for all 285 submissions (plus 80 trial-finished entries). Actual cumulative bound USD 0.5136384; reported cost USD 0.016457064.

## Execution integrity and failures

Run wall clock: `2026-12-20T20:02:31Z`–`20:09:12Z`. All **80/80** trials were attempted; missing attempts/trials: **0**. Every one of the **285** responses was HTTP 200 with exact model, `provider: Relace`, `service_tier: priority`; **282** finished `tool_calls` and **3** finished `length`. No provider/transport errors, retries, repairs, aborts, wrong targets (0), unintended module/function changes (0), malformed/stale edits (0), compile errors (0), or runtime failures (0). All assistant visible `content` was null; hidden reasoning, raw envelopes, credentials, account IDs, reference source and private ledger are not published.

**Retained failed trials (3, all guarded `no_edit`):**

| Trial | Block | Size | Task | Arm | Calls | Failure |
| ---: | ---: | ---: | --- | --- | ---: | --- |
| 45 | 2 | 3 | `repeat` | `guarded` | 4 | Three query turns, then fourth response `finish_reason: length`, `content: null`, no tool call, 2,048 completion/reasoning tokens; no edit attempt |
| 63 | 3 | 10 | `repeat` | `guarded` | 4 | Same length truncation after three query turns; no edit attempt |
| 78 | 4 | 1 | `invalidate` | `guarded` | 4 | Same length truncation after three query turns; no edit attempt |

No replacement requests were made; these failures remain in all-attempt denominators and are excluded only from explicitly labelled successful-only denominators. All **77 accepted edits passed every case** (`repeat` 6,951/6,951; `invalidate` 7,487/7,487); for all guarded accepted trials graph-evaluator mismatches were 0 and evaluator-vs-generated-C mismatches were **0**.

## Per-cell all-attempt correctness, calls, latency, cost and argument bytes

Each arm has n=5 attempted trials per size/task cell (all 5 retained). `Correct/5` is first-edit correctness against the complete task case set. Calls show median/range and total query/edit counts; Q = query turn, E = edit turn.

| Size | Task | Arm | Correct/5 | Calls med [range] (Q/E) | Tool arg bytes med [range] (sum) / edit arg med [range] (sum) | Latency s med [range] (sum) | Cost USD med [range] (sum) |
| ---: | --- | --- | ---: | --- | --- | --- | --- |
| 1 | `repeat` | `c` | 5/5 | 4 [3–4] (13/5) | 485 [454–501] (2411) / 410 [394–410] (2018) | 2.735 [2.169–3.577] (14.087) | 0.000147036 [0.000114792–0.000160116] (0.000694024) |
| 1 | `repeat` | `guarded` | 5/5 | 4 [4–4] (15/5) | 269 [269–269] (1345) / 178 [178–178] (890) | 5.462 [4.335–5.863] (26.691) | 0.000230564 [0.000214300–0.000249144] (0.001169280) |
| 1 | `invalidate` | `c` | 5/5 | 4 [4–4] (15/5) | 627 [627–883] (3391) / 536 [536–792] (2936) | 3.912 [3.452–4.185] (19.327) | 0.000183164 [0.000174092–0.000198064] (0.000915440) |
| 1 | `invalidate` | `guarded` | 4/5 | 3 [3–4] (12/4) | 356 [91–356] (1515) / 294 [0–294] (1176) | 8.197 [5.397–12.176] (40.308) | 0.000272748 [0.000223076–0.000439384] (0.001457088) |
| 3 | `repeat` | `c` | 5/5 | 3 [3–3] (10/5) | 470 [470–470] (2350) / 410 [410–410] (2050) | 2.219 [1.991–2.407] (10.978) | 0.000111432 [0.000110932–0.000115804] (0.000563796) |
| 3 | `repeat` | `guarded` | 4/5 | 4 [4–4] (16/4) | 269 [91–269] (1167) / 178 [0–178] (712) | 5.914 [5.166–8.234] (31.336) | 0.000239884 [0.000206484–0.000340920] (0.001276472) |
| 3 | `invalidate` | `c` | 5/5 | 4 [4–4] (15/5) | 595 [595–627] (3039) / 504 [504–536] (2584) | 4.442 [3.350–4.854] (20.995) | 0.000176584 [0.000170676–0.000207992] (0.000910028) |
| 3 | `invalidate` | `guarded` | 5/5 | 3 [3–3] (10/5) | 356 [356–356] (1780) / 294 [294–294] (1470) | 6.056 [4.695–7.648] (30.709) | 0.000230780 [0.000190588–0.000292016] (0.001208788) |
| 10 | `repeat` | `c` | 5/5 | 4 [3–4] (14/5) | 501 [454–501] (2458) / 410 [394–410] (2034) | 2.936 [2.281–5.899] (17.063) | 0.000152176 [0.000111636–0.000175168] (0.000761388) |
| 10 | `repeat` | `guarded` | 4/5 | 4 [2–4] (14/4) | 269 [91–269] (1105) / 178 [0–178] (712) | 4.339 [4.075–9.190] (28.239) | 0.000210676 [0.000150944–0.000340632] (0.001166752) |
| 10 | `invalidate` | `c` | 5/5 | 4 [3–4] (14/5) | 627 [566–721] (3136) / 536 [504–630] (2710) | 4.170 [3.075–4.677] (19.957) | 0.000181540 [0.000130936–0.000201540] (0.000870380) |
| 10 | `invalidate` | `guarded` | 5/5 | 3 [3–3] (10/5) | 356 [356–356] (1780) / 294 [294–294] (1470) | 5.986 [5.607–6.921] (31.088) | 0.000244648 [0.000211148–0.000275448] (0.001200312) |
| 33 | `repeat` | `c` | 5/5 | 3 [3–4] (11/5) | 470 [454–501] (2365) / 410 [394–410] (2034) | 2.287 [1.984–3.687] (12.874) | 0.000123532 [0.000123332–0.000173432] (0.000679168) |
| 33 | `repeat` | `guarded` | 5/5 | 4 [4–4] (15/5) | 269 [269–269] (1345) / 178 [178–178] (890) | 5.285 [4.742–7.125] (29.370) | 0.000248420 [0.000236748–0.000288148] (0.001299112) |
| 33 | `invalidate` | `c` | 5/5 | 4 [3–4] (14/5) | 627 [595–892] (3528) / 536 [504–830] (3102) | 4.492 [3.486–4.853] (21.317) | 0.000194640 [0.000159596–0.000205376] (0.000950364) |
| 33 | `invalidate` | `guarded` | 5/5 | 3 [3–3] (10/5) | 356 [356–356] (1780) / 294 [294–294] (1470) | 6.486 [6.383–7.093] (33.114) | 0.000276244 [0.000230580–0.000279444] (0.001334672) |

## Per-cell all-attempt token usage (median [min–max] (sum); n=5 each)

Provider-reported fields as returned; query and edit turn sums are shown separately.

| Size | Task | Arm | Completion all | Query completion | Edit completion | Input | Cache | Total | Reasoning |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `repeat` | `c` | 487 [418–541] (2404) | 189 [133–233] (909) | 298 [283–314] (1495) | 5992 [4119–5992] (26214) | 2304 [1280–3584] (11776) | 6479 [4537–6533] (28618) | 353 [345–390] (1823) |
| 1 | `repeat` | `guarded` | 1209 [1031–1318] (6056) | 227 [204–254] (1130) | 970 [825–1114] (4926) | 6712 [6712–6712] (33560) | 3840 [2816–4096] (17920) | 7921 [7743–8030] (39616) | 1121 [944–1200] (5546) |
| 1 | `invalidate` | `c` | 799 [727–948] (4068) | 326 [293–419] (1693) | 473 [401–562] (2375) | 6008 [6008–6008] (30040) | 2816 [2816–3584] (15360) | 6807 [6735–6956] (34108) | 678 [533–776] (3427) |
| 1 | `invalidate` | `guarded` | 1924 [1458–3294] (10380) | 496 [401–3294] (5171) | 1091 [0–1767] (5209) | 4555 [4555–6728] (24948) | 2560 [1792–4096] (13312) | 6479 [6013–10022] (35328) | 1794 [1274–3272] (9887) |
| 3 | `repeat` | `c` | 405 [400–448] (2076) | 139 [135–148] (698) | 266 [264–313] (1378) | 4161 [4161–4161] (20805) | 2048 [1536–2304] (9984) | 4566 [4561–4609] (22881) | 229 [218–359] (1270) |
| 3 | `repeat` | `guarded` | 1291 [957–2286] (7118) | 210 [200–2286] (3111) | 990 [0–1179] (4007) | 6768 [6768–6768] (33840) | 3840 [3328–4096] (18688) | 8059 [7725–9054] (40958) | 1148 [767–2180] (6373) |
| 3 | `invalidate` | `c` | 711 [703–990] (3835) | 311 [277–342] (1544) | 398 [361–701] (2291) | 6064 [6064–6064] (30320) | 2816 [1792–3584] (13312) | 6775 [6767–7054] (34155) | 543 [516–953] (3178) |
| 3 | `invalidate` | `guarded` | 1542 [1094–2139] (8136) | 567 [155–636] (2465) | 966 [939–1608] (5671) | 4597 [4597–4597] (22985) | 2304 [1792–2560] (10752) | 6139 [5691–6736] (31121) | 1495 [1079–2069] (7919) |
| 10 | `repeat` | `c` | 488 [393–596] (2527) | 198 [133–306] (1111) | 289 [257–308] (1416) | 6244 [4308–6316] (29428) | 2304 [1792–3584] (13312) | 6732 [4701–6912] (31955) | 356 [217–502] (1783) |
| 10 | `repeat` | `guarded` | 1001 [929–2290] (6617) | 207 [118–2290] (3235) | 764 [0–1013] (3382) | 6964 [3003–6964] (30859) | 4352 [1536–4608] (18688) | 7934 [4004–9254] (37476) | 909 [767–2235] (6006) |
| 10 | `invalidate` | `c` | 717 [598–917] (3691) | 300 [151–454] (1505) | 447 [382–496] (2186) | 6260 [4248–6260] (29288) | 2560 [2304–3584] (14080) | 6977 [4846–7177] (32979) | 515 [501–809] (2968) |
| 10 | `invalidate` | `guarded` | 1682 [1347–1990] (8150) | 567 [159–817] (2382) | 1168 [1035–1277] (5768) | 4744 [4744–4744] (23720) | 3072 [2560–3072] (14848) | 6426 [6091–6734] (31870) | 1573 [1227–1822] (7546) |
| 33 | `repeat` | `c` | 414 [398–542] (2212) | 139 [135–279] (834) | 265 [263–319] (1378) | 4791 [4791–6960] (26124) | 2048 [1024–3328] (10752) | 5205 [5189–7502] (28336) | 234 [218–369] (1408) |
| 33 | `repeat` | `guarded` | 1193 [1107–1621] (6658) | 207 [201–394] (1220) | 992 [713–1406] (5438) | 7608 [7608–7608] (38040) | 4352 [3840–4352] (21248) | 8801 [8715–9229] (44698) | 1061 [997–1474] (6060) |
| 33 | `invalidate` | `c` | 796 [711–888] (4048) | 299 [151–373] (1437) | 566 [389–637] (2611) | 6904 [4731–6904] (32347) | 3584 [2304–3840] (16896) | 7700 [5519–7792] (36395) | 766 [593–832] (3605) |
| 33 | `invalidate` | `guarded` | 1854 [1414–1918] (8857) | 519 [207–788] (2527) | 1250 [1098–1399] (6330) | 5227 [5227–5227] (26135) | 2816 [1024–3072] (12288) | 7081 [6641–7145] (34992) | 1776 [1385–1816] (8470) |

### Successful-only denominators

For the 13 cell-arm combinations with 5/5 first-edit correctness, the successful-only subset is all five attempts and every value equals the all-attempt row above (denominator n=5). The three cells with failures have successful-only denominator **n=4** (each excludes one guarded `no_edit` failure):

| Size | Task | Arm | n correct/5 | Completion all | Query completion | Edit completion | Input | Cache | Total | Reasoning | Latency s | Cost USD |
| ---: | --- | --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `invalidate` | `guarded` | 4/5 | 1708 [1458–2212] (7086) | 470.5 [401–535] (1877) | 1259.5 [923–1767] (5209) | 4555 [4555–4555] (18220) | 2432 [1792–2560] (9216) | 6263 [6013–6767] (25306) | 1601 [1274–2139] (6615) | 6.916 [5.397–8.903] (28.132) | 0.000248844 [0.000223076–0.000296940] (0.001017704) |
| 3 | `repeat` | `guarded` | 4/5 | 1243 [957–1389] (4832) | 207.5 [200–210] (825) | 1040.5 [747–1179] (4007) | 6768 [6768–6768] (27072) | 3712 [3328–4096] (14848) | 8011 [7725–8157] (31904) | 1109.5 [767–1207] (4193) | 5.7295 [5.166–6.477] (23.102) | 0.000237388 [0.000206484–0.000254292] (0.000935552) |
| 10 | `repeat` | `guarded` | 4/5 | 985.5 [929–1427] (4327) | 206.5 [118–414] (945) | 823.5 [722–1013] (3382) | 6964 [3003–6964] (23895) | 3968 [1536–4608] (14080) | 7913.5 [4004–8391] (28222) | 862 [767–1280] (3771) | 4.2785 [4.075–6.417] (19.049) | 0.000210422 [0.000150944–0.000254332] (0.000826120) |

## Paired comparisons per size and task (guarded − C completion tokens per paired block)

Within each `(block, size, task)` pair both arms receive identical catalog, task and panel00; all 5 blocks have both arms attempted (all-attempt n=5 pairs). Successful-only pairs require both arms first-edit correct in that block; denominators shown.

| Size | Task | All-attempt paired difference median [min–max] (n pairs) | Successful-only paired difference median [min–max] (n pairs) |
| ---: | --- | --- | --- |
| 1 | `repeat` | +691 [584–900] (5) | +691 [584–900] (5) |
| 1 | `invalidate` | +1125 [510–2555] (5) | +881 [510–1485] (4) |
| 3 | `repeat` | +873 [552–1886] (5) | +810 [552–984] (4) |
| 3 | `invalidate` | +833 [391–1149] (5) | +833 [391–1149] (5) |
| 10 | `repeat` | +482 [405–1727] (5) | +462 [405–1034] (4) |
| 10 | `invalidate` | +965 [430–1194] (5) | +965 [430–1194] (5) |
| 33 | `repeat` | +793 [624–1163] (5) | +793 [624–1163] (5) |
| 33 | `invalidate` | +997 [618–1175] (5) | +997 [618–1175] (5) |

## Overall summaries

| Scope | n | Completion tokens median [range] (sum) | Query completion (median / sum) | Edit completion (median / sum) | Input tokens median (sum) | Cache tokens median (sum) | Total tokens median (sum) | Reasoning tokens median (sum) | Latency s median [range] (sum) | Cost USD median [range] (sum) |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| All-attempt | 80 | 952.5 [393–3294] (86,833) | 278 / 30,972 | 581 / 55,861 | 6,008 (458,653) | 2,816 (233,216) | 6,780.5 (545,486) | 812 (77,269) | 4.6175 [1.984–12.176] (387.453) | 0.000203458 [0.000110932–0.000439384] (0.016457064) |
| Successful-only | 77 | 929 [393–2212] (78,963) | 254 / 23,102 | 637 / 55,861 | 6,008 (438,193) | 2,816 (220,672) | 6,773 (517,156) | 784 (69,582) | 4.557 (357.853) | 0.000201540 (0.015336128) |
| `c` all-attempt | 40 (40 correct) | 597 [393–990] (24,861) | 278 / — | 340 / — | 6,008 (224,566) | 2,560 (105,472) | 6,741 (249,427) | 501.5 (19,462) | 3.469 (136.598) | 0.000170504 (0.006344588) |
| `guarded` all-attempt | 40 (37 correct) | 1,447 [929–3294] (61,972) | 324 / — | 1,052 / — | 5,969.5 (234,087) | 3,072 (127,744) | 7,435 (296,059) | 1,363.5 (57,807) | 5.9795 (250.855) | 0.000245028 (0.010112476) |

All aggregates were recomputed from individual per-call provider usage and verified (`aggregation_verification`: verified, 80 trials / 285 calls / USD 0.016457064). Every call reported all usage fields (no missing metrics); 270/285 calls reported cached prompt tokens; 116/285 reported `completion_tokens == reasoning_tokens` (including tool-call turns); visible tokens are not inferred by subtraction. Overall argument bytes: all tool arguments sum 34,495; edit-turn arguments sum 28,258 (guarded edit arguments were 178 bytes on every accepted repeat edit and 294 bytes on every accepted invalidate edit; the three `no_edit` failures had no edit argument; C medians were 410/536 bytes).

## Interpretation, crossovers and limitations

- **Primary comparison:** Across all 40 paired blocks, guarded used **more provider-reported all-turn completion tokens than C** in every block (paired guarded−C differences all positive; per-cell medians +482 to +1,125). First-edit correctness was C 40/40 vs guarded 37/40; all 3 guarded failures were `no_edit` length truncations with no edit attempt. Guarded edit arguments were much smaller (178 bytes `repeat`, 294 `invalidate`) than C's (medians 410/536 bytes for tool args), but guarded still had substantially higher completion/reasoning tokens and latency.
- **Observed crossover (cautious):** Token totals show a task-dependent reversal: guarded total-token medians are **lower** than C for `invalidate` at all four sizes (e.g. size 1: 6,479 vs 6,807; size 3: 6,139 vs 6,775; size 10: 6,426 vs 6,977; size 33: 7,081 vs 7,700) because guarded used fewer reported input/cache tokens and more completion tokens, while guarded total-token medians are **higher** for `repeat` at all sizes (e.g. 7,921 vs 6,479; 8,059 vs 4,566; 7,934 vs 6,732; 8,801 vs 5,205). Argument-byte reductions therefore did not translate uniformly into token savings. This single task/pair observation is descriptive, not a ranking; no monotonic size trend is established.
- **What scales:** The sizes add independent modules around a fixed target `panel00`; target module dependencies stay fixed and only that module is compiled. This measures catalog/discovery overhead among independent modules only, not dependency depth, query frontier growth or linked-application compilation. Equal discovery overhead may dominate; no crossover is assumed.
- **Limitations:** Single model/endpoint, one synthetic workspace, two tasks, five blocks per cell (n=5 per arm per cell; 77/80 successful), finite differential suites (6,951/7,487 cases), context capped at 24,576 serialized bytes with trial failure on exceedance (none occurred). Guarded edits expose a narrower operation set (one guard from latest-query boolean predicates plus literal overrides on selected/event) than C. All results are descriptive and are **not pooled with Experiment 006**.

## Deliverables

- Pre-registration: `experiments/007-scaling/2026-12-20-live-preregistration.json`
- Driver, task grader/scope checks and tests: `experiments/007-scaling/live_driver.py`, `grader007.py`, `test_live.py`, existing `scaling.py`
- Sanitized per-trial/per-call data with all provider usage fields, query vs edit splits, tool calls/arguments, timings, errors, wrong-target/module-preservation flags and grader outcomes: `experiments/007-scaling/2026-12-20-live-results.json`
- Offline reproduction: `python3 experiments/007-scaling/scaling.py /path/to/pinned/hmi_model-directory`; the live run was a one-time owner-approved cohort and was not repeated.
