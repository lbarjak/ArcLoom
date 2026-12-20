# Experiment 007 — Module discovery and edit cost

**Status:** Offline preflight passed; one pre-registered live 80-trial cohort completed on 2026-12-20 (see the [live report](2026-12-20-live-report.md) and [sanitized results](2026-12-20-live-results.json)). Based on cbc8107.

## What scales

The synthetic workspace holds 1, 3, 10 or 33 separately addressable HMI modules (152, 456, 1520, 5016 graph nodes before editing). Each is a full portable 003 model or an independent C editing session using the same pinned source. A common shuffled routing table maps panel names to opaque keys. Both arms locate panel00 from the same table and choose handlers from down, move and up. Across sizes, table lengths are 20, 58, 191 and 628 compact JSON bytes. The target module and its local dependencies stay fixed. Only the selected module is compiled.

This tests the cost of locating and editing a fixed target among independent modules. It cannot measure increasing dependency depth or compilation of a larger linked application. Equal discovery overhead may dominate. No crossover is assumed.

## Tasks and offline checks

* repeat — On an eligible repeat release clear selection and emit -2. Preserve all other behavior. 5,769 regression rows, 28 baseline differences.
* invalidate — When a second down occurs during an active gesture or a move uses the wrong pointer during an active gesture, retain gesture cancellation, clear selection and emit -2 even if already unselected. Preserve other behavior, including same-pointer move-out. 6,317 rows, 245 baseline differences. Includes six end-to-end traces and a separate state grid.

Run from repository root with the archived Le_1_Pro v1.3.0 source directory:

    python3 experiments/007-scaling/scaling.py /path/to/Le_1_Pro/native-lvgl-hmi

All 16 block-zero fixture cells passed including compiled C controls and graph evaluator/backend checks, stale transaction rejection and preservation of other module identities. The self-test compiles only trusted, authored fixtures. Live candidate code must use the isolated grader. These results establish fixture feasibility only.

## Planned live comparison

Five randomized blocks of all 16 cells (seed 70731). Compare C with guarded updates. Both arms get the same routing table, behavioral requirements and handler vocabulary, then individual queries and one atomic edit. Report all-turn token usage, costs, latencies, correctness, wrong targets, regressions and missing trials per size and task. Separate discovery from edit costs. Guarded exposes existing Boolean predicates and conditional literal assignments to selected and event, a narrower operation set than C. The two tasks exercise different behaviors so their difference cannot isolate the effect of handler count alone.

The 2026-12-20 live cohort used 285/480 submissions at provider-reported USD 0.016457064 (conservative all-480 bound USD 0.8650752). C passed 40/40 first edits and guarded 37/40 (three guarded `no_edit` length truncations); all accepted edits passed every differential case (6,951 `repeat`, 7,487 `invalidate`). Guarded paired completion tokens were higher than C in every cell/block, while a cautious total-token crossover appeared for `invalidate` versus `repeat`; fixed-target discovery overhead only, not pooled with 006.

## Live scaling charts

**No API cost crossover was observed.** The ratio of median ArcLoom cost to median C cost exceeded 1 at all eight measured points. The two-handler task used fewer total tokens with ArcLoom at every size, yet it used more completion tokens and cost more. The one-handler task favored C on both measures.

Each point is the median of five trials including unsuccessful attempts. C passed 40/40 and ArcLoom guarded passed 37/40. Three guarded attempts reached the output limit before submitting an edit. The horizontal axis uses a log scale. Module count changes the shared routing table while local dependencies stay fixed. Lines connect measured points only.

![Ratio of median ArcLoom cost to median C cost](charts/cost_ratio.svg)

| Graph nodes | Repeat cost ratio | Invalidation cost ratio | Repeat total tokens C / ArcLoom | Invalidation total tokens C / ArcLoom |
| ---: | ---: | ---: | ---: | ---: |
| 152 | 1.568 | 1.489 | 6,479 / 7,921 | 6,807 / 6,479 |
| 456 | 2.153 | 1.307 | 4,566 / 8,059 | 6,775 / 6,139 |
| 1,520 | 1.384 | 1.348 | 6,732 / 7,934 | 6,977 / 6,426 |
| 5,016 | 2.011 | 1.419 | 5,205 / 8,801 | 7,700 / 7,081 |

![Median reported cost per trial in USD](charts/cost_usd.svg)
![Median total tokens per trial](charts/total_tokens.svg)
![Median input tokens per trial](charts/prompt_tokens.svg)
![Median completion tokens per trial](charts/completion_tokens.svg)
![Median summed API latency per trial](charts/latency_seconds.svg)

### Offline comparison

![Offline catalog and query response bytes](charts/offline.svg)

The offline figure covers only the catalog and fixed query responses, excluding edits and model calls.

### Reproduce

From this directory with Python 3 and Matplotlib 3.10.8, run the following commands. Only the offline command needs the archived reference.

    python3 live_charts.py
    python3 charts.py --reference-dir /path/to/Le_1_Pro/native-lvgl-hmi

[Live chart generator](live_charts.py) sums the [published call records](2026-12-20-live-results.json) within each trial, verifies usage totals and writes the [80 trial rows](charts/trials.csv). The [plotting code](charts.py) checks for complete cells. All 285 calls are included. Total reported cost was USD 0.016457064.
