# Experiment 008 — Dependency depth at fixed workspace size

The 007 comparison varied the number of unrelated modules. Here every workspace has eight independent HMI modules, 30 forwarding aliases and eight externally visible outputs. The selected path traverses 1, 2, 4 or 8 aliases between its output and source. Each depth occurs twice. Within each block the full wiring is fixed across all depths, tasks and arms. Only the requested output changes across depths for the same task and arm.

The routing table is public to both agents at the start. C sees preprocessor aliases and ArcLoom sees a directed mapping. Querying a source gives the usual 007 handler. All sources are initially behaviorally identical. The agent must resolve the target and submit one atomic edit. A correct edit to the wrong module fails. This isolates navigation through references in a synthetic workload. It does not measure growing arithmetic complexity, control-flow depth or deeper semantic reasoning. Macro and mapping syntax differ, and each depth has just five randomized layouts.

## Offline controls

Run from the repository root with the archived v1.3.0 source files.

    python3 experiments/008-depth/depth.py /path/to/Le_1_Pro/native-lvgl-hmi

On 2026-12-20 the five layouts passed all 40 compiled C routing assertions against the graph resolver. All 80 authored controls passed. The trusted fixture is given the resolved source. The model must discover it independently in the live comparison. The source module is compiled separately from the routing checks. The two tasks reuse [007](../007-scaling/README.md) with 5,769 repeat-release and 6,317 gesture-invalidation cases per control. Only authored fixtures may use the host native loader.

## Live protocol

Five complete randomized blocks, seed 80853. Use the same assignment, handler access, stopping rules and budget for both arms. Record wrong-source queries, final source errors, edit rejection, truncation and behavioral errors separately. Show first-edit correctness alongside all-attempt cost. Give medians by depth for each task plus within-block comparisons and successful-only denominators. A ratio below 1 favors ArcLoom. Treat any sign change as descriptive with this sample size. No extrapolation or pooling with 007.

On 2026-12-20 one pre-registered 80-trial live cohort ran (see the [live report](2026-12-20-live-report.md), [sanitized results](2026-12-20-live-results.json) and [seven reproducible SVG charts](charts/)). 283/480 submissions were used at provider-reported USD 0.018215576 (all-480 conservative bound USD 0.8650752). First-query source accuracy was 80/80; C passed 40/40 first edits and guarded 35/40 (three invalid-predicate edit rejections, one six-call wrong-query no-edit, one length-truncated no-edit retained); all 75 accepted edits passed every differential case with zero wrong final targets or unedited-module changes. Guarded/C median cost ratios were above 1 in every cell; total-token medians showed a cautious depth/task crossover. Fixed eight-module workspace, single model and n=5 per cell; not pooled with 006 or 007.
