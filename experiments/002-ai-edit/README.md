# Experiment 002 — AI program editing: preparation and grading

**Date:** 2026-12-20  
**Status:** Offline harness tested. Two independent live cohorts executed on 2026-12-20: a five-request pilot (n=1 per arm) and a pinned 25-request repeat (n=5 per arm); see the [pilot report](2026-12-20-pilot-report.md) and [repeat report](2026-12-20-repeat-report.md).

## Why this follows Experiment 001

[Experiment 001](../001-graph-encoding/README.md) established that seven encodings of one typed graph produce identical C for the chosen workload. The smallest disk representation need not be the best interface for a language model. A model may also benefit from editing only the affected graph nodes rather than rewriting the entire program.

This experiment separates the question of **AI-facing interaction** from binary storage. No final language format is selected.

## Controlled task

The baseline is the pure release-selection function from Experiment 001, derived from the [pinned Le_1_Pro v1.3.0 HMI model](https://github.com/lbarjak/Le_1_Pro/blob/v1.3.0/native-lvgl-hmi/hmi_model.c). It has five inputs: active touch, matching pointer, down control, up control and existing selection. An eligible release on a different control emits its color; all other cases previously returned -1 (no event).

The experimental change: an eligible release on the already selected control now emits **-2 (clear-selection event)**. An eligible release on another control still emits its color, and ineligible releases still emit -1. This is a hypothetical isolated requirement for the benchmark, **not a change to the original Le_1_Pro app or its approved scope**.

The original C expression and graph agree on all 256 input combinations. The new expected behavior differs on exactly three combinations in that finite domain (one eligible repeat per color). The grader checks all 256, not just the changed cases.

## Five interaction arms

| Arm | Input program | Response contract |
| --- | --- | --- |
| `c` | Idiomatic baseline C expression | Replacement side-effect-free C expression |
| `object-json` | Object JSON graph | Entire replacement graph |
| `numeric-rows` | Numeric graph rows | Entire replacement graph |
| `word64-hex` | 64-bit graph words exposed as fixed-width hexadecimal text | Entire replacement graph |
| `numeric-patch` | Same numeric graph rows | Atomic edit transaction containing added/replaced/deleted nodes and result ID |

The C arm deliberately uses an idiomatic expression rather than bloating it with the original generator's temporary variables. The fixed wrapper supplies the function ABI. It implements a small safe-to-grade expression subset, not arbitrary C programs. Graph operations and IDs use the same common semantics in every graph arm. The hexadecimal interface converts each fixed 64-bit word into a textual 16-hex-digit value; raw binary bytes are not sent to a model.

The patch interface allows fine-grained output, but supplies the full small graph in the prompt. It does **not** yet test selective read queries or interactive graph tools. That requires a separate controlled trial on a larger graph.

## Offline self-test

Python 3.12.16 and GCC 14.2.0 on a Linux host. The five prompts and their fixture solutions were produced deterministically. Fixture answers were authored and checked in advance, not sampled in independent AI trials.

| Arm | Complete prompt (UTF-8 bytes) | Fixture answer (UTF-8 bytes) | Pass |
| --- | ---: | ---: | --- |
| C expression | 1,344 | 133 | 256/256 |
| Object JSON | 2,227 | 548 | 256/256 |
| Numeric rows | 1,825 | 125 | 256/256 |
| Word64 hexadecimal | 2,206 | 259 | 256/256 |
| Numeric patch | 2,037 | 72 | 256/256 |

Prompt sizes include the task, representation rules, output instructions and original program. Answer sizes exclude optional trailing whitespace. These are byte lengths, **not tokens, model latency or observed model output costs**. The answers are sanity-check fixtures rather than minimal or uniquely optimal solutions. For a graph or patch answer, the grader validates it with Experiment 001, evaluates the graph and generates the C implementation; then it compiles and executes the same ABI. For the C arm, it compiles a strictly allowlisted return expression in a fixed function wrapper.

The unchanged original solution returned 253/256 in every arm. Five malformed or out-of-scope responses were rejected. The separate CLI prepare and judge paths were checked, including the failing exit status and a first counterexample for unchanged output.

## Reproduce

From the repository root, using Linux, Python 3 (standard library only), and a C17 compiler:

```bash
python3 experiments/002-ai-edit/experiment.py self-test
python3 experiments/002-ai-edit/experiment.py prepare --out /tmp/arcloom-prompts
python3 experiments/002-ai-edit/experiment.py judge numeric-patch /path/to/answer.txt
```

The runner writes prompts to the requested directory and refuses to overwrite an existing prompt. The judge returns compilation status, number of cases passed, and the first counterexample or diagnostic. An unsuccessful judgment exits nonzero. Generated C and shared libraries are temporary. The runner does not call any model API, read API credentials, make network requests or access a device.

## Independent five-request live pilot (2026-12-20)

The first owner-approved live pilot used `deepseek/deepseek-v4.1-flash-1214` through OpenRouter, exactly one direct request per arm in the recorded order `word64-hex, c, numeric-patch, object-json, numeric-rows` (seed `1421721824`). All requests used the same neutral system message, unmodified prepared prompt, `max_tokens` 2048, temperature 0.0 and `reasoning.effort` `low`. No tools, retries or repairs were used.

| Arm | First-attempt result | Output tokens (reasoning) | Reported cost (USD) |
| --- | --- | ---: | ---: |
| `c` | 256/256 | 209 (209) | 0.00002814 |
| `object-json` | 256/256 | 594 (362) | 0.000329616 |
| `numeric-rows` | 256/256 | 944 (830) | 0.00033423 |
| `word64-hex` | 0/256 — empty content, `finish_reason: length` | 2048 (2048) | 0.00021762 |
| `numeric-patch` | 256/256 | 702 (660) | 0.00057245 |

Total provider-reported cost was USD 0.00148206 across five attempted requests; the conservative pre-request bound was USD 0.0834271, below the USD 1.00 ceiling. OpenRouter routed the requests across four upstream providers, which is an uncontrolled confound. This is a feasibility pilot with n=1 per arm, not statistical evidence of representation superiority. See the [dated pilot report](2026-12-20-pilot-report.md) and [sanitized results](2026-12-20-pilot-results.json) for exact settings, hashes, response text, usage and grader output.

## Pinned 25-request repeat (2026-12-20)

A second owner-approved cohort pre-registered five randomized blocks of all five arms (seed `159331553`; run ID `67f3600f69e73f82`) using the same exact model with `max_tokens` raised from 2048 to **4096** and the upstream endpoint pinned by request routing to `relace/prime` (`provider: Relace`, `service_tier: priority`, fallbacks disabled). All 25 requests completed with matching model/provider/tier verification and no transport errors.

| Arm (5 attempts each) | First-attempt pass | Truncated empty responses | Median total tokens | Median latency (s) | Reported cost USD (sum) |
| --- | --- | ---: | ---: | ---: | ---: |
| `c` | 5/5 (256/256 each) | 0 | 574 | 1.065 | 0.000136 |
| `object-json` | 5/5 (256/256 each) | 0 | 1,301 | 2.345 | 0.000375256 |
| `numeric-rows` | 5/5 (256/256 each) | 0 | 1,574 | 4.150 | 0.000565456 |
| `numeric-patch` | 5/5 (256/256 each) | 0 | 1,909 | 6.076 | 0.000664692 |
| `word64-hex` | 0/5 (0/256 each) | 5 | 4,737 | 14.485 | 0.002105956 |

The pre-registered conservative bound for all 25 requests was USD 0.0433998; provider-reported cost totalled USD 0.00384736. Raising the common output limit to 4096 did not produce any visible `word64-hex` answer: every hex attempt spent all 4,096 completion tokens on reported reasoning and returned `content: null` with `finish_reason: length`. Among successful arms, the 72-byte numeric-patch response had the highest median total tokens and latency, while the 133-byte C expression had the lowest; response/storage size did not imply lower model interaction cost. Some responses reported `completion_tokens == reasoning_tokens` despite nonempty content, so hidden-reasoning token counts cannot be inferred by subtraction. This cohort is not pooled with the 2048-token, unpinned pilot; n=5 on one small task remains descriptive, not statistical superiority evidence. See the [repeat report](2026-12-20-repeat-report.md), [pre-registration](2026-12-20-repeat-preregistration.json) and [sanitized per-attempt results](2026-12-20-repeat-results.json).

## Model trial protocol

1. Choose a model with a documented, exact model ID and a provider returning token usage. Use fresh independent contexts for each arm/trial. No access to this repository, its fixture answers, other arm answers or previous results; send only the corresponding prepared prompt and the same neutral system message. Do not copy fixture answers into a live model's context.
2. Hold model, settings, effort, context window, output limit and system message constant. If settings cannot be held or reported, note the limitation. Randomize the order and repeat each arm (for example 10 independent attempts per arm) where budget permits; retain failures, refusals and truncated responses.
3. Save the raw response and reported usage for each attempt, then grade it without hand-editing or rescuing a format. Count first-attempt successes, malformed answers, compiler failures, failed cases, and actual input/output token usage including framing and reasoning tokens as reported by the provider. Report cached tokens separately if available; avoid counting reasoning twice where included in output totals.
4. For a repair round, give only the same grader-produced diagnostics to the same conversation, with identical allowed attempt limits for every arm. Count all repair tokens and calls. Do not add information selectively to a representation to make it pass.
5. Report aggregate success rates and distributions of total input/output tokens, repairs and elapsed time. Include model/provider/version, date, exact prompt version, settings, and trial counts. Record provider errors separately from algorithmic failures; do not throw away failed attempts. The small finite task is a pilot; conclusions must be retested with larger unrelated tasks and true query/edit tools.

The offline runner itself does not call any model API, read API credentials, make network requests or access a device. A separate credential-free pilot driver (`pilot.py`) records the 2026-12-20 five-request pilot; repeated or larger model trials still require a separate approved budget.
