# Experiment 008 — Dependency depth at fixed workspace size

The 007 comparison varied the number of unrelated modules. Here every workspace has eight independent HMI modules, 30 forwarding aliases and eight externally visible outputs. The selected path traverses 1, 2, 4 or 8 aliases between its output and source. Each depth occurs twice. Within each block the full wiring is fixed across all depths, tasks and arms. Only the requested output changes across depths for the same task and arm.

The routing table is public to both agents at the start. C sees preprocessor aliases and ArcLoom sees a directed mapping. Querying a source gives the usual 007 handler. All sources are initially behaviorally identical. The agent must resolve the target and submit one atomic edit. A correct edit to the wrong module fails. This isolates navigation through references in a synthetic workload. It does not measure growing arithmetic complexity, control-flow depth or deeper semantic reasoning. Macro and mapping syntax differ, and each depth has just five randomized layouts.

## Offline controls

Run from the repository root with the archived v1.3.0 source files.

    python3 experiments/008-depth/depth.py /path/to/Le_1_Pro/native-lvgl-hmi

On 2026-12-20 the five layouts passed all 40 compiled C routing assertions against the graph resolver. All 80 authored controls passed. The trusted fixture is given the resolved source. The model must discover it independently in the live comparison. The source module is compiled separately from the routing checks. The two tasks reuse [007](../007-scaling/README.md) with 5,769 repeat-release and 6,317 gesture-invalidation cases per control. Only authored fixtures may use the host native loader.

## Live protocol

Five complete randomized blocks, seed 80853. Use the same assignment, handler access, stopping rules and budget for both arms. Record wrong-source queries, final source errors, edit rejection, truncation and behavioral errors separately. Show first-edit correctness alongside all-attempt cost. Give medians by depth for each task plus within-block comparisons and successful-only denominators. A ratio below 1 favors ArcLoom. Treat any sign change as descriptive with this sample size. No extrapolation or pooling with 007.

Live measurements pending.
