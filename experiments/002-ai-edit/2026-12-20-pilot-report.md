# Experiment 002 — independent five-request live pilot report

**Date:** 2026-12-20 (UTC)  
**Tested commit:** `54d85fbd74fd95b352433c6320be2cb9221a3e59`  
**Model:** `deepseek/deepseek-v4.1-flash-1214` via OpenRouter  
**Status:** Executed n=1 per arm; feasibility pilot, not comparative evidence. One of five requests produced no answer content because the explicit output limit was exhausted by reasoning tokens.

## Scope and environment

This report records the live pilot authorized in ArcLoom issue #1. Exactly five direct inference requests were submitted, one per interaction arm, in a pre-recorded randomized order with seed `1421721824`. The order was `word64-hex, c, numeric-patch, object-json, numeric-rows`. No request was retried, repaired or re-asked after a failure.

- Host: Linux x86_64, working tree at the tested commit above.
- Python: `3.14.9`.
- C compiler: `cc (Ubuntu 15.2.0-16ubuntu3) 15.2.0`.
- Self-test before inference: `python3 experiments/002-ai-edit/experiment.py self-test` passed all checks (256/256 for the five fixtures, unchanged 253/256 in all arms, 5/5 invalid-answer rejections).
- Provider credential: existing Hermes `OPENROUTER_API_KEY` from the local environment; it was never written to the repository or report. OpenRouter's key endpoint reported a remaining limit well above the USD 1.00 experiment ceiling.
- Exact model ID and pricing were verified against OpenRouter's model and endpoint metadata before requests. The model exposes usage reporting including provider-reported cost and reasoning-token details.

## Request settings

All five requests used identical settings:

| Setting | Value |
| --- | --- |
| Endpoint | `https://openrouter.ai/api/v1/chat/completions` |
| Provider / model | OpenRouter / `deepseek/deepseek-v4.1-flash-1214` |
| System message | `Follow the user's task and output contract.` |
| User message | The corresponding unmodified prepared prompt |
| `max_tokens` | 2048 |
| `temperature` | 0.0 |
| `reasoning.effort` | `low` |
| `stream` | `false` |
| Tools / retrieval / history | None |
| Retries / repairs | None |
| Budget check | Conservative pre-request bound; abort if the next request could not fit under USD 1.00 |

The conservative bound used the largest listed endpoint prices for this exact model (`0.0000009` USD/input token and `0.00000365` USD/output token), one token per prompt byte, and twice the explicit output limit for completion/reasoning. The summed bound for all five requests was **USD 0.0834271**, below the approved USD 1.00 maximum. The sum actually reported by OpenRouter was **USD 0.00148206**.

## Prompt hashes

Prepared with `python3 experiments/002-ai-edit/experiment.py prepare`.

| Arm | Prompt UTF-8 bytes | SHA-256 |
| --- | ---: | --- |
| `c` | 1,344 | `40ec420187a95b9ade8aeaf24e138347ca495d4a98e5ec8661133f546cc40cea` |
| `object-json` | 2,227 | `2a5ea898cb7227cb682da82b1101a791478bafba907fd8a1f884356d79f09165` |
| `numeric-rows` | 1,825 | `4c7412380bdb59e32a6d59c3deeae38113450c27c97faf5ae207dce1b00d18f0` |
| `word64-hex` | 2,206 | `082246c2bfe053e632fa17160050884d1d00fce9c38e43113dd1c0c2286a283c` |
| `numeric-patch` | 2,037 | `80cc49019852b64ce1432921f8b9d5f35d712128981579d87e2f73a44f5fbdce` |

## Per-arm results

All five requests were attempted (count: **5/5**). No HTTP or transport error occurred. The `word64-hex` response was HTTP 200 with `finish_reason: length`, 2048 completion tokens all reported as reasoning tokens, and no content; it therefore has no answer to grade beyond the judge's empty-answer rejection. The other four arms each passed 256/256 on the first and only attempt.

| Order | Arm | HTTP / finish | Provider | Latency (s) | Input tokens | Output tokens | Reasoning tokens | Cached prompt tokens | Actual reported cost (USD) | Conservative request bound (USD) | Judge result |
| ---: | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | `word64-hex` | 200 / `length` | Relace | 7.141 | 641 | 2048 | 2048 | 0 | 0.00021762 | 0.0169358 | Not compiled; empty answer (0/256) |
| 2 | `c` | 200 / `stop` | Relace | 0.958 | 362 | 209 | 209 | 0 | 0.00002814 | 0.0161600 | Compiled; 256/256 |
| 3 | `numeric-patch` | 200 / `stop` | Particle AI | 2.730 | 616 | 702 | 660 | 0 | 0.00057245 | 0.0167837 | Compiled; 256/256 |
| 4 | `object-json` | 200 / `stop` | Anyscale | 3.988 | 676 | 594 | 362 | 0 | 0.000329616 | 0.0169547 | Compiled; 256/256 |
| 5 | `numeric-rows` | 200 / `stop` | Sail Research | 4.342 | 567 | 944 | 830 | 0 | 0.00033423 | 0.0165929 | Compiled; 256/256 |

Totals: input tokens **2,862**, output tokens **4,497** (of which **4,109** reasoning), total tokens **7,359**, all prompt-cache counts **0**. Provider-reported cost totals **USD 0.00148206**; the conservative pre-request bound totals **USD 0.0834271**. Missing metrics are not recorded as zero: this run reported all listed usage fields.

### Sanitized response text (verbatim, untrimmed)

`word64-hex` — no content (`null`); request finished with `length`.

`c`:

```
touch_active && pointer_matches && down_control != -1 && down_control == up_control ? (up_control != selected ? up_control : -2) : -1
```

`numeric-patch`:

```
{"set":[[14,1,-2],[15,5,8,3,14],[16,5,11,15,5]],"delete":[12,13],"result":16}
```

`object-json`:

```
{"version":1,"result":14,"nodes":[{"id":0,"op":"param","args":[0]},{"id":1,"op":"param","args":[1]},{"id":2,"op":"param","args":[2]},{"id":3,"op":"param","args":[3]},{"id":4,"op":"param","args":[4]},{"id":5,"op":"const","args":[-1]},{"id":6,"op":"ne","args":[2,5]},{"id":7,"op":"eq","args":[2,3]},{"id":8,"op":"ne","args":[3,4]},{"id":9,"op":"and","args":[0,1]},{"id":10,"op":"and","args":[6,7]},{"id":11,"op":"and","args":[9,10]},{"id":12,"op":"const","args":[-2]},{"id":13,"op":"select","args":[8,3,12]},{"id":14,"op":"select","args":[11,13,5]}]}
```

`numeric-rows`:

```
1 14
0 0 0
1 0 1
2 0 2
3 0 3
4 0 4
5 1 -1
6 2 2 5
7 3 2 3
8 2 3 4
9 4 0 1
10 4 6 7
11 4 9 10
12 1 -2
13 5 8 3 12
14 5 11 13 5
```

The machine-readable sanitized record, without raw provider envelopes, is in `2026-12-20-pilot-results.json`.

## Grader output

The existing judge was run directly on each saved raw answer after all requests finished:

- `c`: `{"compiled": true, "cases": 256, "passed": 256, "first_counterexample": null}`, exit 0.
- `numeric-patch`: `{"compiled": true, "cases": 256, "passed": 256, "first_counterexample": null}`, exit 0.
- `object-json`: `{"compiled": true, "cases": 256, "passed": 256, "first_counterexample": null}`, exit 0.
- `numeric-rows`: `{"compiled": true, "cases": 256, "passed": 256, "first_counterexample": null}`, exit 0.
- `word64-hex`: `{"compiled": false, "cases": 0, "passed": 0, "diagnostic": "empty or oversized answer"}`, exit 1.

First-attempt summary: 4 of 5 arms passed 256/256; 1 arm produced a truncated empty response and scored 0/256. No markdown fences, formatting fixes or manual rescue were applied.

## Problems and limitations

- **Truncated arm:** `word64-hex` spent the entire explicit 2048-token limit on reasoning and returned `content: null` with `finish_reason: length`. This is a real first-attempt failure under the fixed output limit, not a provider/transport error. No retry or repair was permitted or attempted.
- **Upstream routing was not pinned:** OpenRouter's default load balancing served the five requests through four upstream providers (Relace twice, Particle AI, Anyscale, Sail Research). The model ID was constant and exact, but upstream implementation, serving configuration and per-token price varied by request. This is an uncontrolled confound and is reported here rather than hidden.
- **n = 1 per arm:** This is a feasibility pilot, not statistical evidence of relative representation quality, cost or reliability. The changed task is small and hypothetical, as defined by Experiment 002.
- **Cost distinction:** Actual billed cost is the provider-reported per-response cost. The conservative request bound was calculated before requests as a safety ceiling, not as an expected cost.
- **Unpublished data:** Raw provider response envelopes and API credentials remain private and are not committed.

## Reproduce

The credential-free driver is `pilot.py`. It reads only `OPENROUTER_API_KEY` from the environment, sends one direct request per prepared prompt in the recorded order, saves raw envelopes to a private directory outside the repository, and writes a sanitized summary. No credential or account identifier is written into the sanitized output.

```bash
python3 experiments/002-ai-edit/experiment.py self-test
python3 experiments/002-ai-edit/experiment.py prepare --out /path/to/prompts
OPENROUTER_API_KEY=... python3 experiments/002-ai-edit/pilot.py \
  --prompts /path/to/prompts \
  --private-dir /path/to/private \
  --sanitized /path/to/sanitized.json \
  --seed 1421721824 \
  --order word64-hex,c,numeric-patch,object-json,numeric-rows \
  --max-tokens 2048 --temperature 0.0 --reasoning-effort low
python3 experiments/002-ai-edit/experiment.py judge numeric-rows /path/to/private/numeric-rows.answer.txt
```

Re-running the live pilot would incur new provider charges and is not part of reproducing the report, which is deterministic only for the offline self-test and grader checks.
