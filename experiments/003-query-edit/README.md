# Experiment 003 — Query/edit program graph interface

**Date:** 2026-12-20  
**Status:** Offline prototype and host differential test passed; not an independent LLM comparison.

## Question

Experiment 002 exposed complete, small representations to the model. A compact encoding did not imply fewer model tokens, and direct hexadecimal editing failed even after increasing the response budget. What if the AI did not have to read or encode the whole program at all?

Here the AI interacts with a program through a structured query/edit session. The tool owns graph identities, validation, evaluation and C generation. The graph remains the authoring representation; no human-readable language syntax is introduced.

The conventional C control gets the same opportunity for selective reading and scoped modification. This is intentionally not another representation-size comparison.

## Workload

A portable, non-null-state projection of the real [Le_1_Pro v1.3.0 HMI model](https://github.com/lbarjak/Le_1_Pro/blob/v1.3.0/native-lvgl-hmi/hmi_model.c), including geometry/hit-testing, initialization, resize, clearing, gesture cancellation, down/move/up and pointer cancellation. The new graph has **9 functions and 152 live nodes**, compared with the 14-node decision in Experiment 001.

The benchmark edit extends the hypothetical requirement from Experiment 002 to actual state transitions: an eligible repeat tap on the already selected control clears the selection and returns event -2. An ineligible release still returns -1; a valid different selection still emits its control. No change to the original project, installation, or device is made.

This is not a full port. The control-name string API, null state pointers, frame processing, Android and LVGL integration are outside this prototype. The demonstrated domain uses i32 inputs and valid modeled states; graph intermediates use i64 (including exact truncation toward zero for division by three). The generated C is strictly compiled, not handwritten or patched.

## Interface

The session uses one JSON request per line and returns one JSON response per line. It is local and in-memory; nothing is sent to an inference API. A graph is partitioned into named handlers with stable node IDs within each handler.

| Graph operation | Purpose |
| --- | --- |
| `catalog` | List handler names, output roots and live node counts |
| `query` | Request named output roots, with bounded dependency depth and node limit |
| `inspect` | Expand specified node IDs, including the frontier of a previous query |
| `edit` | Atomically replace one or more output roots with typed expression trees, referring to existing nodes |

Query results include the revision, node operation, type, operands, and a frontier of referenced but omitted IDs. The revision is a SHA-256 digest of the handler graph and its allocation state. The AI does not assign new IDs, calculate addresses, encode hexadecimal words or alter unrelated roots. Edits use existing-node references, signed i32 literals and a small set of typed predicates/selections; graph arithmetic and calls are not available in the edit vocabulary. The tool allocates IDs, checks references and types, prunes unreachable nodes, and only commits the whole valid transaction. Errors leave the graph unchanged. New IDs are not reused in a session.

This is an experimental root-replacement API, not a fully general graph editing system. No persistent graph store, new binary codec, concurrent transaction engine or general compiler is implemented. Storage can be chosen independently later.

The C session exposes function catalog, function query and an exact-match scoped text edit requiring the queried revision. It works on an in-memory copy of a verified reference. It does not compile or execute arbitrary session input. Any future independent model trial must add an isolated, resource-bounded C grader for untrusted candidate code, along with equivalent tool limits and failure handling.

## Example

From the repository root:

```bash
python3 experiments/003-query-edit/experiment.py --session
```

Send these lines to the process:

```json
{"method":"catalog"}
{"method":"query","handler":"up","roots":["event","selected"],"depth":2}
```

Read the returned nodes, then optionally inspect any IDs in the frontier. For an edit, supply the returned revision and a mapping from each output root to a nested expression, for example `{"ref":3}`, `{"const":-1}`, or `{"op":"select","args":[...]}`. The prototype accepts `eq`, `ne`, `lt`, `ge`, `and`, `or`, `not`, and `select` edits. Each node ID is local to the named handler.

The C control is started similarly:

```bash
python3 experiments/003-query-edit/experiment.py --c-session --reference-dir /path/to/Le_1_Pro/native-lvgl-hmi
```

```json
{"method":"catalog"}
{"method":"query","function":"hmi_model_touch_up"}
```

The C edit request supplies `function`, `revision`, `old` and `new`, with exactly one match inside the named function. Both sessions return structured errors rather than executing model-generated instructions.

## Offline results

Verified with Python 3.12.16 and GCC 14.2.0 on Linux. The harness independently verifies both archived reference files' Git blob IDs and compiles four temporary C implementations: original reference, scoped C edit, original generated graph C, and edited generated graph C.

| Check | Result |
| --- | ---: |
| Geometry inputs compared against pinned C | 48,841/48,841 |
| Release state combinations per version (baseline and edited) | 640/640 each |
| Release-grid combinations changed by the new requirement | 6 |
| Seeded event transitions across both versions | 10,000/10,000 |
| Malformed/stale/out-of-scope graph edits rejected atomically | 8/8 |
| Stale C revision rejected | PASS |
| Unrelated handler revisions and unrelated up-handler root IDs unchanged | PASS |
| Generated baseline C reproduced byte-for-byte | PASS |

For geometry, all four evaluator/backend variants agree with the reference. For each transition, both graph evaluator and compiled generated C agree with the original C (baseline) or with the independently specified changed oracle (edited); the scoped edited C also agrees with the changed oracle. The changed oracle calls the untouched C implementation and applies the new behavior only when the original pre-state and hit test identify an eligible repeat. The seeded event traces use the same event sequence for each version, and the edited and baseline states can diverge legitimately. These are finite tests, not proofs.

### Authored interaction trace

The graph edit uses a single bounded query on the selected and event output roots of the up handler. It returns **12 of 152** live nodes (12 of 26 within that handler). One typed, atomic transaction updates both roots. The C control reads one named function and uses one scoped edit.

Measured compact UTF-8 JSON payloads (not token counts; omit catalog, tool definitions, wrapper envelopes and transport framing):

| Payload | Graph | C |
| --- | ---: | ---: |
| Query request | 72 | 50 |
| Query response | 692 | 726 |
| Edit request | 354 | 222 |
| Edit response | 189 | 111 |
| Total | 1,307 | 1,109 |

The full baseline graph's compact diagnostic JSON (roots and nodes, excluding allocator state and vocabulary) is 7,985 bytes; the complete original C file is 3,581 bytes including its non-workload string API. Those two sizes are contextual, not a matched storage comparison. The selective graph view avoids exposing the entire graph, but the graph's authored interaction still uses more raw payload bytes than the scoped C interaction. No stronger AI-efficiency claim follows.

Both edits are authored, pre-checked examples, not independent LLM trials. There were **zero new paid inference calls** and no token, cost or latency measurements.

## Run

```bash
python3 experiments/003-query-edit/experiment.py --reference-dir /path/to/Le_1_Pro/native-lvgl-hmi
```

Supply the two unmodified reference files from Le_1_Pro v1.3.0. They are deliberately not redistributed. The source, generated C and shared libraries are temporary; there is no device access or network dependency.

## Next controlled trial

Run independent agents against both sessions on the identical, held-out task, with the same model/provider settings, visibility, time, call limits, and error/repair policy. Count all request and response tokens, including tool contracts, catalog output, tool calls, observations, diagnostics, reasoning and final answer, as reported by the provider. Keep a separate account of model-independent tool work. Require equivalent end-to-end behavior and retain all failures. Select no representation until this comparison is measured across multiple tasks and larger programs. A new approved budget and safe untrusted-code grading mechanism are required before live inference.
