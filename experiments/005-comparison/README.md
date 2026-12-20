# Experiment 005 — scoped C, graph and semantic live edit trials

**Status:** One owner-approved live run completed on 2026-12-20 on branch `experiment/005-comparison`; all 15 trials produced an accepted first edit and passed 5,769/5,769 differential cases. This is descriptive evidence for one small task, not a general representation comparison.

## Question

Experiments 002 and 003 compared raw representations and prepared a session-based query/edit interface. This experiment tests three tool-using interfaces on the same task with the same model, settings, limits and grader:

- `c` — Experiment 003 `CSession` scoped function query and exact-match edit.
- `graph` — Experiment 003 graph `catalog/query/inspect/edit` session over the 152-node portable HMI model.
- `semantic` — Experiment 005 `pilot.semantic` named-expression view over the same graph.

The task is the hypothetical repeat-release change: on a valid repeat release of the already selected control, clear selection to `-1` and emit event `-2`; preserve all other behavior. No filesystem or reference source is given to the model beyond the scoped tool responses.

## Files

- [Live report](2026-12-20-live-report.md) — preflight, isolation, schedule, per-trial outcomes, per-arm token/cost/latency summaries and limitations.
- [Live results](2026-12-20-live-results.json) — sanitized per-trial data: settings, prompt/tool hashes, prompt schedule, every provider-reported usage field, tool calls, model edit arguments, timings, costs and sandbox grader results.
- [Pre-registration](2026-12-20-live-preregistration.json) — schedule, hashes, price assumptions, limits and isolation preflight written before inference.
- `live_driver.py` — credential-free direct OpenRouter tool-calling driver with pinned endpoint, strict tool schemas, scope checks, durable private ledger and budget/attempt guards.
- `sandbox_grader.py` — trusted pinned-reference oracle and isolated `bwrap` compilation/execution grader for untrusted model edits; never loads model-written native code in the host process.
- `test_live.py` — mock-only driver/grader tests (18 checks; no paid calls).
- `pilot.py` — offline preflight harness from the branch base.

## Reproduce offline

Offline preflight uses the two pinned Le_1_Pro v1.3.0 files from their own repository (not redistributed here):

```bash
python3 experiments/005-comparison/pilot.py /path/to/Le_1_Pro/native-lvgl-hmi
```

The isolated grader fixture check and mock suite require `bwrap`, `gcc` and the pinned reference directory:

```bash
python3 experiments/005-comparison/sandbox_grader.py \
  --reference-dir /path/to/Le_1_Pro/native-lvgl-hmi --controls
ARCLOOM005_REFERENCE_DIR=/path/to/Le_1_Pro/native-lvgl-hmi \
  python3 -m unittest -v experiments/005-comparison/test_live.py
```

The live run is a one-time owner-approved experiment and is not repeated by these commands. Raw provider envelopes, hidden reasoning, credentials and the durable ledger remain private outside Git.
