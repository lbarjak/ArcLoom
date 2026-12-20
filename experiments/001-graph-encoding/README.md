# Experiment 001 — Seven encodings for one typed graph

**Date:** 2026-12-20  
**Status:** Initial host experiment plus fixed-record extension completed; no production representation selected.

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
| Fixed-width fields, variable-length binary records | 171 | PASS | Identical |
| Fixed 17-byte binary records | 247 | PASS | Identical |
| Fixed 32-bit words (restricted domain) | 65 | PASS | Identical |
| Fixed 64-bit words (full i32 constants, 14-bit node IDs) | 121 | PASS | Identical |

In the initial four-format comparison, numeric rows were 77.5% smaller than object JSON for this graph. The original 171-byte binary format uses fixed-width identifiers and operands, but a variable record length depending on arity. It is not a fixed-instruction-width format.

The follow-up discussion compared this to the uniform instruction length used in many RISC instruction sets. We added two genuinely fixed-record encodings to test the idea. The compact 32-bit word was 43.0% smaller than numeric rows; the full-width record was larger than the original variable-record binary format. Compactness depends on both record size and representational limits. A subsequent 64-bit word test yielded 121 bytes with a substantially larger node-ID domain and the entire i32 constant domain.

The measurement is exact serialized payload bytes. The common external instruction vocabulary, ABI, decoder definitions, compiler, and schema metadata shared by all formats are excluded. There is no pretty-print whitespace in JSON or trailing newline in the measured rows; no compression is applied. These lengths are not token counts.

- Exact graph round trips and deterministic re-encoding: 7/7.
- Identical generated C: 7/7.
- Rejected malformed graphs (invalid result, duplicate ID, operand type mismatch, forward/undefined reference): 28/28 combinations of format and case.
- Additional fixed-record tests passed: direct record addressing, exact length, truncated/trailing data, invalid opcodes, nonzero unused fields, signed-immediate boundaries, and explicit node-ID boundaries. Out-of-domain values are rejected, not silently truncated.
- Finite input combinations: 256 (two Boolean inputs and three controls with four values each). All seven evaluator paths, the compiled generated C event, and the original C model's emitted event agreed for all inputs. The original C model's resulting selection was also checked against the event's expected effect.
- A separate 1,024-node synthetic graph round-tripped exactly with the 64-bit format, was rejected by the compact 32-bit format, and matched the original graph on two evaluator smoke cases. It was not compiled to C or tested on hardware; this is a capacity check, not a second application workload.
- No Android device, ADB, APK, root, or LVGL execution was involved.

The finite input domain was exhaustively enumerated for this specific projected decision. Inactive combinations include some otherwise unreachable model states. The experiment does not cover hit geometry, clearing the active gesture, the entire event handler, frame code or application lifecycle. It is not a formal proof.

## Fixed-record extension

The common binary header is 9 bytes: one version byte, an unsigned 32-bit result node ID and an unsigned 32-bit node count, all little endian.

### Full-width fixed record (17 bytes)

| Field | Width |
| --- | ---: |
| Explicit node ID | 4 bytes, unsigned |
| Opcode | 1 byte |
| Operand A | 4 bytes, signed |
| Operand B | 4 bytes, signed |
| Operand C | 4 bytes, signed |

Unused operands are zero. This preserves the complete field domain of the original binary encoding with a fixed record size of 17 bytes. The 14-node graph therefore requires **9 + 14 × 17 = 247 bytes**.

### Compact RISC-inspired word (32 bits)

```text
31     29 28       24 23        16 15         8 7          0
+--------+-----------+------------+------------+------------+
| opcode |  node ID  | operand A  | operand B  | operand C  |
+--------+-----------+------------+------------+------------+
   3 bits    5 bits       8 bits       8 bits       8 bits
```

For the constant opcode, the three operand slots are interpreted together as a signed 24-bit immediate. Other operations retain three 8-bit operand slots; unused slots must be zero. Every record occupies exactly four bytes regardless of operation or arity. The 14-node graph requires **9 + 14 × 4 = 65 bytes**.

This compact form is deliberately restricted: up to eight opcode values, explicit node IDs 0–31 (at most 32 distinct nodes), and signed immediate constants from -8,388,608 through 8,388,607. It cannot encode the full original i32 constant domain or arbitrary node IDs. Larger values, larger graphs and operations with additional operands would need an extended encoding or an external table. The full-width record is retained as the comparison that does not impose these narrower limits.

### Expanded RISC-inspired word (64 bits)

The next variation allocates the bits evenly to explicit identity and each of the three references while reserving a larger opcode space.

| Field | Width |
| --- | ---: |
| Opcode | 8 bits |
| Explicit node ID | 14 bits |
| Operand A | 14 bits |
| Operand B | 14 bits |
| Operand C | 14 bits |

The constant opcode uses the combined 42-bit payload as a signed immediate, but the validator continues to enforce the existing i32 semantic range. Nonconstant operations use three unsigned 14-bit slots with canonical zero padding. Out-of-domain constants, IDs and malformed records are rejected, not truncated. The size of the original graph is **9 + 14 × 8 = 121 bytes**.

| Property | 32-bit word | 64-bit word |
| --- | ---: | ---: |
| Addressable opcode values | 8 | 256 |
| Distinct explicit node IDs | 32 | 16,384 |
| All signed i32 constants | No | Yes |
| Record bytes | 4 | 8 |
| 14-node graph including header | 65 | 121 |

The 64-bit decoder round-tripped both i32 endpoints and explicit node ID 16,383, and rejected IDs or constants outside their permitted domains. The 1,024-node synthetic graph extends the original graph with identity selections to exercise actual node capacity. Only the original 14-node graph underwent the compiled-C/reference comparison. Six operation types are implemented in this experiment; the larger opcode field represents available encoding space, not additional implemented language features.

Given the common header and fixed record size, the offset of record index i is header size + i × record size. This is direct **record-position** addressing, not necessarily direct node-ID addressing; sparse node IDs still require a mapping. The experiment establishes compactness for this graph and the tested constraints, not a production ISA or a demonstrated improvement in model token usage, edit reliability or execution speed.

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

[Experiment 002](../002-ai-edit/README.md) now contains the prepared and self-tested interaction prompts and grading harness. Independent model trials and actual token measurements remain pending.

Representation storage cost and model interaction cost are separate research questions. A model sees tokens, not raw storage bytes. A compact binary encoding might be excellent for disk storage but a poor direct editing protocol. A token-efficient representation might also be unnecessarily expensive for random-access graph queries.

The next experiment should use the same graph, the same functional change request, and the same model configuration for each candidate interface. Compare:

1. Direct object JSON, direct compact rows/tuples, and a query/edit protocol using stable node IDs.
2. Actual model input and output tokens including representation definitions, queries and responses.
3. Edit correctness, validation failures, number of repair attempts and total tool calls.
4. An equivalent C editing task as a control.
5. The same oracle and previously unseen test cases.

The model/tokenizer, effort, context and measurement method must be recorded. No tokenizer was installed in the host environment for Experiment 001, and no separate model trials were performed. Do not select a final encoding based on these byte counts or claim ArcLoom outperforms C from this experiment.
