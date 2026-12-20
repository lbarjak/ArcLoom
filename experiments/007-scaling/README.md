# Experiment 007 — Module discovery and edit cost

Offline preflight on 2026-12-20, based on cbc8107. The live comparison is pending.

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

## Scaling charts

![Offline query response bytes for C and ArcLoom by task and program size](charts/offline.svg)

The four sizes differ only in catalog overhead for these fixed query paths. Each extra catalog byte affects both arms equally. This figure measures serialized response bytes, excluding edits. Live token use and API cost require the provider measurements.

| Nodes | Repeat C | Repeat ArcLoom | Invalidation C | Invalidation ArcLoom |
| ---: | ---: | ---: | ---: | ---: |
| 152 | 746 | 730 | 1083 | 1003 |
| 456 | 784 | 768 | 1121 | 1041 |
| 1520 | 917 | 901 | 1254 | 1174 |
| 5016 | 1354 | 1338 | 1691 | 1611 |

Run [charts.py](charts.py) with Python 3 and Matplotlib (tested with 3.10.8) from this directory.

    python3 charts.py --reference-dir /path/to/Le_1_Pro/native-lvgl-hmi
    python3 charts.py --trials verified-trials.csv

The second command requires one verified row per trial including failed edits, blocks 0–4, node counts as above, tasks repeat/invalidate and arms c/guarded. Use all-call sums within each trial. The CSV header is

    block,nodes,task,arm,prompt_tokens,completion_tokens,total_tokens,latency_seconds,cost_usd

It renders six SVGs with separate task panels. Each point summarizes five trials. The cost ratio divides median ArcLoom cost by median C cost at the same size. A value of 1 represents parity. No live points are drawn from missing or simulated trials in this report.
