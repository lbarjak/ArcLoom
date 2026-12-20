# Experiment 001 — Four encodings for one typed graph

**Date:** 2026-12-20  
**Status:** Completed initial host experiment; no production representation selected.

## Question

How much storage does one identical program graph require in several machine-oriented encodings, and can it be decoded and compiled to identical C?

This is a measurement of representation size and semantic equivalence, not a measurement of AI programming efficiency.

## Workload

A deliberately narrow slice of the archived Le_1_Pro [v1.3.0 HMI model](https://github.com/lbarjak/Le_1_Pro/blob/v1.3.0/native-lvgl-hmi/hmi_model.c): the selection event emitted when a touch is released. Inputs are touch-active, pointer-match, original control, release control, and previous selection. A selection event is emitted only for an active, matching-pointer gesture released in its original nonempty control if that control was not already selected. The comparison uses the reference's integer convention (-1 for no event; 0–2 for colors); this is not a decision about ArcLoom's future option/sum types.

The shared typed DAG consists of 14 nodes with explicit integer IDs and a designated result. All formats preserve the same node IDs, operand order, operation identity, version and result. Types are inferred using the same fixed ABI and typed operations. This is a pure, acyclic computation, not a complete language kernel or HMI state machine.

## Reproducible result

Tested with Python 3.12.16 and GCC 14.2.0 on a Linux host. The test generates C17, compiles it with `-std=c17 -Wall -Wextra -Werror -pedantic -shared -fPIC`, and calls the compiled function. The pinned reference files were fetched independently, and their Git blob hashes checked before compiling.

| Encoding | Payload size (bytes) | Round trip | C output |
| --- | ---: | --- | --- |
| Compact object JSON | 507 | PASS | Identical |
| Compact tuple JSON | 214 | PASS | Identical |
| Numeric text rows | 114 | PASS | Identical |
| Fixed-width little-endian binary | 171 | PASS | Identical |

Numeric rows were 77.5% smaller than object JSON for this graph. The binary format uses fixed-width identifiers and operands, and was intentionally not optimized for compression. It is not representative of the smallest possible binary representation.

The measurement is exact serialized payload bytes. The common external instruction vocabulary, ABI, decoder definitions, compiler, and schema metadata shared by all formats are excluded. There is no pretty-print whitespace in JSON or trailing newline in the measured rows; no compression is applied. These lengths are not token counts.

- Exact graph round trips and deterministic re-encoding: 4/4.
- Identical generated C: 4/4.
- Rejected malformed graphs (invalid result, duplicate ID, operand type mismatch, forward/undefined reference): 16/16 combinations of format and case.
- Finite input combinations: 256 (two Boolean inputs and three controls with four values each). All four evaluator paths, the compiled generated C event, and the original C model's emitted event agreed for all inputs. The original C model's resulting selection was also checked against the event's expected effect.
- No Android device, ADB, APK, root, or LVGL execution was involved.

The finite input domain was exhaustively enumerated for this specific projected decision. Inactive combinations include some otherwise unreachable model states. The experiment does not cover hit geometry, clearing the active gesture, the entire event handler, frame code or application lifecycle. It is not a formal proof.

## Run

Requires Python 3 (standard library only), a C17 compiler and a Linux-like environment supporting shared libraries.

```bash
python3 experiments/001-graph-encoding/experiment.py
```

For direct comparison to the archived C baseline, supply a directory containing the two unmodified reference files from Le_1_Pro v1.3.0 (they are not redistributed here).

```bash
python3 experiments/001-graph-encoding/experiment.py \
    --reference-dir /path/to/Le_1_Pro/native-lvgl-hmi
```

The runner validates these exact pinned Git blob IDs before compiling the reference:

- `hmi_model.h`: `01fbd09d22dae3468568f92d38c981dea79afce0`
- `hmi_model.c`: `ae47b2cb23071899b5ca421c4ecc8489a61c4745`

Without the directory, the reference comparison is explicitly skipped (evaluator/backend checks still run). Shared objects and generated source are temporary files, not repository artifacts.

## Next experiment: AI interaction

Representation storage cost and model interaction cost are separate research questions. A model sees tokens, not raw storage bytes. A compact binary encoding might be excellent for disk storage but a poor direct editing protocol. A token-efficient representation might also be unnecessarily expensive for random-access graph queries.

The next experiment should use the same graph, the same functional change request, and the same model configuration for each candidate interface. Compare:

1. Direct object JSON, direct compact rows/tuples, and a query/edit protocol using stable node IDs.
2. Actual model input and output tokens including representation definitions, queries and responses.
3. Edit correctness, validation failures, number of repair attempts and total tool calls.
4. An equivalent C editing task as a control.
5. The same oracle and previously unseen test cases.

The model/tokenizer, effort, context and measurement method must be recorded. No tokenizer was installed in the host environment for Experiment 001, and no separate model trials were performed. Do not select a final encoding based on these byte counts or claim ArcLoom outperforms C from this experiment.
