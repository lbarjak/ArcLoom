# Experiment 006 — Conditional output updates

**Status:** Offline preflight passed; one pre-registered live 15-trial comparison completed on 2026-12-20 (see the [live report](2026-12-20-live-report.md) and [sanitized results](2026-12-20-live-results.json)). Based on Experiment 005 at 4ef0201.

The five semantic edits in the published 005 data each serialized to 1,139 compact JSON bytes including the handler and revision. They repeated conditions and existing fallback expressions. The five edit turns alone accounted for 6,329 of 7,199 reported completion tokens, including reasoning. Tool argument bytes cannot establish token savings.

This limited prototype exports shared expressions under view-local names. One predicate controls an atomic set of literal output overrides. False branches retain the old outputs. Only predicates in the last query can be reused. The adapter checks output domains and graph revision. It targets the up handler and two outputs, so it has less expressive power than the general semantic editor. It cannot express every change.

Run from repository root with the archived Le_1_Pro v1.3.0 model directory:

    python3 experiments/006-compact/guarded.py /path/to/Le_1_Pro/native-lvgl-hmi

The authored fixture passes all 5,769 Experiment 005 cases through the evaluator and compiled C17. The original model differs in 28 cases. Nine invalid edits including replay were rejected. These are reused regression cases. Only trusted fixtures may use the local native loader. Use the isolated 005 grader for live candidates.

The two-output query response occupied 494 compact JSON bytes vs 654 for the semantic query. The authored update used 148 bytes with implicit handler (163 with explicit handler). The one-time live comparison is recorded in the dated live report: guarded and C each passed 5/5 first edits (all 5,769/5,769 cases), semantic passed 3/5 (one rejected malformed edit, one accepted edit failing 4,212/5,769 cases), and all 15 trials used 30 provider submissions costing USD 0.001684348. Include all schema and history costs. Compare fresh C, semantic and guarded trials under equal scope. Do not pool with 005 or interpret this as a general language ranking.
