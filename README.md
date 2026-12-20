# ArcLoom

**A programming language designed for AI, built for real machines.**

An experimental systems-language project exploring whether AI agents can produce more reliable, resource-efficient and maintainable native software when the primary representation is a typed program graph rather than human-oriented source text.

**Started:** December 20, 2026 · **Status:** Initial research series completed through Experiment 008; experimental host-side prototypes

The prototype generates C17 from small typed graphs. The original C application runs on the device. ArcLoom testing so far covers host-side models and edits. The project has no general-purpose compiler or device port yet.

## Findings through Experiment 008

For the two HMI changes tested, **C had lower median API cost in all 16 size/task and depth/task comparisons in Experiments 007 and 008.** Some ArcLoom edits used fewer total tokens, but completion-token use and API costs remained higher at the measured cell medians. These are measurements of model-assisted editing, not native execution performance.

| Study | Variable | C first-edit passes | Guarded first-edit passes |
| --- | --- | ---: | ---: |
| [007 charts](experiments/007-scaling/README.md#live-scaling-charts) | Independent module count | 40/40 | 37/40 |
| [008 charts](experiments/008-depth/README.md) | Forwarding aliases along a path | 40/40 | 35/40 |

In Experiment 007, the median cost ratio (ArcLoom/C) ranged from 1.307 to 2.153. In Experiment 008 it ranged from 1.113 to 2.069. Each ratio compares the median costs of five attempts per arm in a cell, including unsuccessful attempts. A ratio below 1 would favor ArcLoom.

![Experiment 007: API cost ratio by module count and task](experiments/007-scaling/charts/cost_ratio.svg)

![Experiment 008: API cost ratio by dependency depth and task](experiments/008-depth/charts/cost_ratio.svg)

Both interfaces located the right source on the first query in all 80 depth trials. Three guarded edits used invalid predicates, one trial ran out of calls and one hit the output limit. All accepted edits passed the differential tests. These results cover one model and provider, five trials per cell and synthetic variations on one HMI. The studies are reported separately. Broader claims about language choice would require other workloads.

- [Original Le_1_Pro project](https://github.com/lbarjak/Le_1_Pro) — the working native C application and its development history.
- [Project journey and current progress](#project-journey) — what has been done and what comes next.
- [Research experiments](#research-experiments) — reproducible measurements and evidence.

## How ArcLoom began

The idea came out of a discussion between the project owner and an AI assistant about which languages are most practical when AI, rather than a human developer, writes the software. That discussion followed practical development on an obsolete Android phone: the [Le_1_Pro project](https://github.com/lbarjak/Le_1_Pro) had reached a working native C / LVGL application without the usual Java application layer.

C was an interesting starting point. Its directness, portability and small runtime make it well suited to systems work, while AI changes the economics of writing and maintaining low-level code. This led to a more fundamental question: **if AI is the programmer, why should the primary representation of a program be designed around human reading and writing?**

We decided to investigate a language whose authoring representation is a program graph designed for machines, while its generated C code remains available for conventional compilation and human inspection. Rather than starting with a hypothetical grammar and a Hello World example, we chose the existing Le 1 Pro application as a concrete target and C as our reference for comparison.

### Why the name ArcLoom?

The name emerged in our conversation about graph-based programming. The word *loom* prompted a discussion about weaving, and *arc* had a natural meaning from graph theory:

- **Arc** — a directed edge that connects two elements of a graph.
- **Loom** — a machine that interweaves threads to make a coherent fabric.

A program can be understood as a collection of values, operations, conditions and state transitions that are joined by logical relationships, much like threads forming a fabric. ArcLoom combines those two ideas: **weaving the arcs of a program graph into an executable system.**

We chose the name together because it describes that underlying idea rather than binding the project to a particular AI model, existing language or hardware platform. ArcLoom is the programming language, not an AI model. Its compiled programs should be executable without an AI at runtime.

## Why ArcLoom?

C offers portability, predictable resource use, native performance and direct access to hardware. Its design, however, predates modern AI-assisted development. A language intended primarily for machine authors can make different trade-offs.

ArcLoom will investigate whether it is possible to retain the practical advantages of C while making semantic relationships, constraints, state transitions and machine-checkable evidence explicit.

**The program graph is designed exclusively for machine use.** Human readability is not an objective or a constraint on its representation. Humans define goals, constraints and acceptance criteria; agents create and modify the graph; deterministic tools validate and compile it to C. Humans can review the generated C source rather than learning to read the graph.

| Principle | Intended benefit |
| --- | --- |
| Typed program graph | Explicit data, control and dependency relationships; stable identities for edits |
| Clear semantics | Explicit conversions, arithmetic bounds, state and resource lifetimes |
| Contracts and effects | Preconditions, postconditions, invariants and side effects represented in the program |
| Deterministic tooling | Repeatable validation, diagnostics, compilation and testing |
| Native interoperation | A practical path to existing C libraries, operating systems and devices |
| Minimal runtime | No mandatory VM, garbage collector, AI service or network connection |
| AI-first editing | Fine-grained, machine-verifiable graph changes instead of whole-file regeneration |
| Human review | Deterministically generated, readable C source; no human-readable ArcLoom syntax required |

These are design goals, not implemented guarantees. The graph format, syntax, semantics and compiler interfaces remain open for discussion and testing.

## Architecture concept

```mermaid
flowchart TD
    HUMAN["Human · requirements & acceptance tests"]
    AI["AI agent · generation & graph edits"]
    CSRC["Generated C source · human review"]
    GRAPH["Canonical typed program graph"]
    CHECK["Deterministic validator · types · contracts · effects"]
    COMP["Compiler / C17 backend"]
    CC["Native C toolchain"]
    RUN["Target application"]
    TEST["Tests · evidence · diagnostics"]
    HUMAN --> AI
    HUMAN --> TEST
    AI --> GRAPH
    GRAPH --> CHECK
    CHECK --> COMP
    COMP --> CSRC
    CSRC --> CC
    CSRC --> HUMAN
    CC --> RUN
    RUN --> TEST
    CHECK --> TEST
    TEST --> AI
```

**Generating C is a core requirement.** C17 is the proposed first target standard. Generated C must preserve the graph's defined semantics, be reproducible, compilable and sufficiently readable for human inspection. It is not the authoring source: the graph remains canonical, and changes must be made there rather than by editing generated C.

The graph encoding, data layout and editing protocol can be optimized entirely for correctness, machine processing and AI efficiency; they need not resemble a human-readable language. No separate human-oriented ArcLoom syntax or editor is required. Token cost and machine processing cost are different metrics, so competing representations must be evaluated rather than assuming a compact byte encoding also minimizes AI tokens.

## First real target: Le 1 Pro

Rather than inventing a language around toy examples, ArcLoom will be driven by the [**Le_1_Pro project**](https://github.com/lbarjak/Le_1_Pro), a working, hardware-validated reference application. The original repository contains the hardware investigation, development history, architecture and owner-validation records. The exact reference version is [**v1.3.0**](https://github.com/lbarjak/Le_1_Pro/tree/v1.3.0), which is kept fixed for comparisons.

The reference is a native C / LVGL human-machine interface running on a legacy LeTV Le 1 Pro Android phone. Its three stacked red, yellow and green controls, touch selection and launcher icon were confirmed by the owner on the actual device.

| Reference | Target |
| --- | --- |
| Device | LeTV Le 1 Pro, Android 5.0.2 (API 21), 1440 × 2560 physical panel |
| Application | NativeActivity + LVGL v8.3.11 |
| Input | AInputQueue, single-finger gesture validation and exclusive selection |
| Event loop | ALooper and 30 ms timerfd, single thread |
| Display | Retained RGBA8888 frame, partial LVGL drawing, one completed frame post per refresh |
| Packaging | Native APK (arm64-v8a and armeabi-v7a), launcher icon, no Java/dex |
| Permissions | None; no root, no network, no background service |

The target is **functional parity**, not a new HMI or a redesign. ArcLoom-authored application logic will be compiled to native code and integrated with the Android NDK and LVGL. Existing libraries remain dependencies; this project does not attempt to rewrite Android or LVGL. A minimal, separately identified C interoperability layer can be used while the language is young.

```mermaid
flowchart TD
    subgraph BUILD["Build time · proposed"]
        GRAPH["ArcLoom HMI graph"] --> C["Generated C"]
        C --> CC["Android NDK toolchain"]
        SHIM["Native C interoperability"] --> CC
        CC --> APK["Native APK"]
    end
    subgraph RUN["On the Le 1 Pro · target"]
        TOUCH["Android touch & timer events"] --> APP["Compiled HMI logic"]
        APP --> LVGL["LVGL rendering"]
        LVGL --> WIN["Android display"]
    end
    APK --> APP
```

The existing Le_1_Pro repository remains unchanged and is the reference oracle. The ArcLoom port is a separate project. See [the reference target and acceptance criteria](docs/le1pro-target.md).

## Research question

Is an AI-first systems language actually better than C **when AI does the programming**?

We will compare the same behavior and test cases in idiomatic C and ArcLoom, recording:

- AI input/output token usage and tool calls, including validation and repair iterations.
- Incorrect solutions, regressions, compiler diagnostics and test failures.
- Change effort when an identical new requirement is introduced.
- Generated executable size, memory use, execution and display performance on the same target.
- The amount of handwritten platform code and the cost of the language tools themselves.

Success is measured, not presumed. Both implementations are evaluated against equivalent tests. Editing-cost comparisons include failed attempts, and successful-only summaries are reported separately. Native runtime comparisons require equivalent passing implementations on the same target. The human-verified device baseline is a necessary final gate; host tests alone cannot establish visible device behavior. A useful negative result is still research progress.

## Project journey

This is a research notebook as well as a software repository. The goal is to make the reasoning behind each decision, not just its eventual implementation, traceable for a reader joining the project later.

| Date | Milestone | Outcome |
| --- | --- | --- |
| 2026-12-18 | Reference system completed | The original [Le_1_Pro v1.3.0](https://github.com/lbarjak/Le_1_Pro/tree/v1.3.0) native C HMI baseline was archived after hardware validation. |
| 2026-12-20 | ArcLoom founded | A public project, an AI-first systems-language research question, and a real application target. |
| 2026-12-20 | Core design decision | The program graph is machine-oriented; readable generated C is the human review surface. No human-friendly graph syntax is required. |
| 2026-12-20 | [Experiment 001](experiments/001-graph-encoding/README.md) | Four reversible encodings of the same 14-node graph; byte-identical generated C; all 256 reference comparisons passed. |
| 2026-12-20 | Experiment 001 — fixed-record extension | Prompted by the comparison with RISC instruction lengths, we added two truly fixed-length encodings. The restricted 32-bit word reduced the graph payload to 65 bytes; all six encodings produced identical C and passed the reference checks. |
| 2026-12-20 | Experiment 001 — 64-bit extension | 121 bytes with all i32 constants and a 14-bit node-ID field; 1,024-node synthetic graph round trip; all seven encodings passed the original reference comparisons. |
| 2026-12-20 | [Experiment 002](experiments/002-ai-edit/README.md) — AI edit pilot | Prepared five controlled interaction arms and a deterministic grader. All five authored fixtures passed 256/256; unchanged responses failed the three new cases. |
| 2026-12-20 | [Experiment 002](experiments/002-ai-edit/2026-12-20-pilot-report.md) — first live pilot | n=1 per arm with `deepseek/deepseek-v4.1-flash-1214` via OpenRouter: 5/5 requests attempted, 4 arms passed 256/256, `word64-hex` returned empty content after exhausting the 2,048-token limit in reasoning. Reported cost USD 0.00148206; upstream provider routing varied. |
| 2026-12-20 | [Experiment 002](experiments/002-ai-edit/2026-12-20-repeat-report.md) — pinned 25-request repeat | Pre-registered five blocks with endpoint pinned to Relace `relace/prime` (`priority`, fallbacks off) and common `max_tokens` 4096: 25/25 attempted, 20/25 passed 256/256, all five `word64-hex` attempts truncated empty after 4,096 reasoning tokens. Reported cost USD 0.00384736 (conservative bound USD 0.0433998). Separate from the unpinned pilot and not pooled with it. |
| 2026-12-20 | [Experiment 003](experiments/003-query-edit/README.md) — selective AI query/edit interface | Offline prototype: 9 functions, 152 graph nodes; a bounded query exposes 12 nodes; tool allocates IDs and atomically validates root edits. Graph evaluator and generated C agree with the archived C oracle and the hypothetical repeat-tap change (48,841 geometry inputs, 640 release combinations per version, 10,000 seeded transitions). Scoped C control also passes. Authored trace: 1,307 vs 1,109 payload bytes (graph vs C), not tokens; no new model calls. |
| 2026-12-20 | [Experiment 005](experiments/005-comparison/2026-12-20-live-report.md) — scoped C, graph and semantic live trials | Owner-approved, pre-registered 15-trial run (5 blocks × 3 arms) with `deepseek/deepseek-v4.1-flash-1214` pinned to Relace `relace/prime`, tool calling, 4096-token output limit and 32 KiB request bound: 15/15 first edits accepted and passed 5,769/5,769 differential cases (841 pilot + 4,928 held-out), 52/75 submissions used, provider-reported cost USD 0.002800984 (conservative bound USD 0.221184), zero failures. Unchanged baseline fails 28/5,769. Model edits were compiled and executed only inside an isolated `bwrap` sandbox. |
| 2026-12-20 | [Experiment 006](experiments/006-compact/2026-12-20-live-report.md) — guarded conditional updates vs semantic and C | Pre-registered 15-trial live run (5 blocks × 3 arms, seed 1904197957) with `deepseek/deepseek-v4.1-flash-1214` pinned to Relace `relace/prime`, query+single-edit tools and 4096-token limit: `c` 5/5 and `guarded` 5/5 first-edit correct (all 5,769/5,769 cases each); `semantic` 3/5 correct, retaining one rejected malformed edit and one accepted edit failing 4,212/5,769 cases. 30/75 submissions used; provider-reported cost USD 0.001684348 (all-75 bound USD 0.221184). All-turn completion-token medians: C 366, guarded 722, semantic 1,122; guarded edit arguments 148 bytes vs semantic median 1,139. Descriptive single-task n=5 results; guarded vocabulary is deliberately narrower. |
| 2026-12-20 | [Experiment 007](experiments/007-scaling/2026-12-20-live-report.md) — module discovery and edit cost | Pre-registered 80-trial live cohort (4 sizes × 2 tasks × 2 arms × 5 blocks, seed 70731, exact `scaling.schedule()`), exact `relace/prime` pin, 2048 max completion tokens, 24,576-byte context cap: 285/480 submissions used, provider-reported USD 0.016457064 (all-480 bound USD 0.8650752). C 40/40 first-edit correct; guarded 37/40 (three length-truncated `no_edit` failures retained); all 77 accepted edits passed every case (6,951 `repeat`, 7,487 `invalidate`). Paired guarded completion tokens were higher in every block; cautious total-token crossover by task. Fixed-target discovery overhead only; not pooled with 006. |
| 2026-12-20 | [Experiment 008](experiments/008-depth/2026-12-20-live-report.md) — dependency depth at fixed workspace size | Pre-registered 80-trial live cohort (4 depths 1/2/4/8 × 2 tasks × 2 arms × 5 blocks, seed 80853, exact `depth.schedule()`), exact `relace/prime` pin, 2048 max completion tokens, 24,576-byte context cap: 283/480 submissions used, provider-reported USD 0.018215576 (all-480 bound USD 0.8650752). All 80/80 first queries targeted the resolved source; C 40/40 first-edit correct, guarded 35/40 (three invalid-predicate edit rejections, one six-call wrong-query no-edit and one length-truncated no-edit retained); all 75 accepted edits passed every case, 0 wrong final targets, 0 unedited-module changes. Guarded/C median cost ratios >1 in every cell; cautious total-token depth/task crossover. Fixed eight-module workspace; not pooled with 006 or 007. |
| 2026-12-20 | Research series consolidated | Experimental sources, reports, per-trial data and charts consolidated on `main`; the completed development branch history is preserved. |
| Open question | Further research, if pursued | Does an AI-facing semantic interface help on genuinely different workloads, deeper computation or with other models? The current two-task HMI evidence does not establish general language superiority. |

### Roadmap

| Stage | Deliverable | Status |
| --- | --- | --- |
| 0 — Foundation | Project vision, reference target, experimental protocol | Complete |
| 1 — Language kernel | Typed graph schema, elementary values, pure operations, records, state transitions and deterministic validation | Exploration: Experiments 001 and 003 |
| 2 — C backend | Generate compilable C17, test semantics, diagnostics and native ABI boundaries | Small experimental emitters, including multi-output HMI transitions |
| 3 — HMI model | Reproduce hit-testing and touch/selection behavior; compare with the pinned C reference | Portable state/geometry projection tested in Experiment 003; full model and device integration pending |
| 4 — Frame and event integration | Checked frame operations, resource lifetimes, timer/input adapters and LVGL bindings | Planned |
| 5 — Android port | Native API 21 build, APK/launcher and on-device parity after explicit approval | Planned |
| 6 — Benchmark | Matched C vs ArcLoom development and runtime measurements; revise the language based on evidence | Host edit-cost studies 002, 005–008 complete; target-runtime comparison pending |

Language features will be driven by the target workload and demonstrated by small, testable milestones. Representation and AI-interaction experiments can run alongside these stages; we will not wait until the entire Android port to begin measuring our assumptions.

## Research experiments

### 001 — Seven encodings for one typed graph

The question was whether different machine-oriented representations of an identical decision graph can regenerate the same C code. The slice of the HMI under test decides whether a released touch should change the selected color.

| Encoding | Payload size |
| --- | ---: |
| Object JSON | 507 bytes |
| Tuple JSON | 214 bytes |
| Numeric text rows | 114 bytes |
| Binary with fixed-width fields, variable record length | 171 bytes |
| Fixed 17-byte records | 247 bytes |
| Fixed 32-bit words (restricted domain) | 65 bytes |
| Fixed 64-bit words (full i32 constants, 14-bit node IDs) | 121 bytes |

All seven encodings round-tripped exactly, and all produced byte-identical C. The generated function was compiled with a strict C17 configuration and passed every one of the 256 input combinations against the pinned original HMI model's selection-event behavior.

**What we learned:** in the initial four-format comparison, numeric text was smaller than the variable-record binary format. Inspired by RISC, we then compared genuinely fixed-length records. The full-width 17-byte record was larger, whereas the compact 32-bit word was smallest. Its 3-bit opcode, 5-bit explicit node ID and 24-bit operand payload impose tighter limits on graph size and constant values. The subsequent 64-bit format (8-bit opcode, 14-bit ID and three 14-bit operand slots) preserved all i32 constants and round-tripped a 1,024-node synthetic graph. Only the original 14-node graph was compared through compiled C against the reference. Storage size alone does not establish AI efficiency, and none of these results selects a final format.

**Read the [full experiment and reproducible runner](experiments/001-graph-encoding/README.md).** The report contains the exact scope, test methodology, reference identification, commands and limitations.

### 002 — AI interaction and modification cost

We prepared a controlled edit task: an eligible repeat tap on the already selected control emits a new clear-selection event. This is a hypothetical benchmark change, not a modification of the original application.

Five interfaces are prepared: a conventional C expression, full object JSON graph, full numeric graph, full 64-bit graph as hexadecimal text, and a targeted numeric graph patch. The offline grader compiles each accepted response and checks all 256 input combinations. All five authored fixture responses passed, whereas unchanged responses failed exactly the three new cases.

The targeted graph patch fixture required only 72 answer bytes versus 133 for the C expression fixture, while its full prompt was longer. This illustrates why both sides of the interaction and its correctness must be measured, not just stored graph size.

**[Read Experiment 002 and its reproducible preparation/grading instructions](experiments/002-ai-edit/README.md).**

Two independent live cohorts have since been run with recorded settings, prompt hashes and provider-reported token usage: the five-request pilot and the pinned 25-request repeat (five attempts per arm). Both used one model and one small hypothetical edit task; neither establishes general AI-programming efficiency or representation superiority, and the cohorts differ in serving control and output limit, so they are not pooled. The repeat confirmed that compact storage/response size did not imply lower model token cost or reliable completion, with one graph interface truncated empty at the fixed output limit.

### 003 — Query/edit rather than raw graph encoding

A new interactive prototype lets an AI discover named handlers, read bounded dependency slices and replace typed output roots atomically without constructing binary words or manually allocating IDs. A scoped C query/edit control has equivalent selective access to the archived HMI source. The offline exercise covers a substantially larger portable state/geometry workload and passes host differential tests before and after the hypothetical repeat-tap change. A review of the 10,000 seeded transitions found that none emitted a selection event; subsequent experiments use explicit gesture traces and held-out cases to improve behavioral coverage. The prototype's integer types alone do not enforce all domain invariants. The graph exposes only 12 of 152 nodes in its authored interaction, but its complete request/response payload is still larger than C's. This is feasibility evidence for the interface, not evidence of fewer model tokens. The prototype is in-memory and has no new binary codec or production compiler.

**[Read Experiment 003 and the reproducible query/edit demonstration](experiments/003-query-edit/README.md).**

The proposed Experiment 004 semantic interface was incorporated into the Experiment 005 prototype; there was no standalone 004 live cohort.

### 005 — Scoped C, graph and semantic live edit trials

The first live tool-using comparison ran 15 pre-registered trials (five per arm: scoped C, graph node query/edit, and semantic named-expression query/edit) on the identical repeat-release task. Requests went directly to `deepseek/deepseek-v4.1-flash-1214` through one pinned OpenRouter endpoint (`relace/prime`, priority tier, fallbacks disabled), with identical task/ABI facts, arm-specific concise tool schemas, temperature 0.0, low reasoning, 4096 max completion tokens and a 32 KiB context bound. Tool access was limited to catalog/query/inspect and one final edit; model edits were validated for scope and freshness, then compiled and executed only in a no-network, no-secret, no-host-write `bwrap` sandbox and compared against a pinned-reference oracle on 841 pilot plus 4,928 held-out cases.

All 15 trials reached an accepted first edit and passed 5,769/5,769 cases each (graph evaluator and generated C agreed with the oracle; evaluator-vs-C mismatches 0). The run used 52 of 75 allowed submissions; provider-reported cost was USD 0.002800984 against a pre-registered conservative all-75-call bound of USD 0.221184. The semantic arm had the lowest total-token sum (25,737 versus C's 26,392), but its reported cost was higher (USD 0.001030756 versus USD 0.000689440). Cross-arm token/latency/cost differences on this single small task are descriptive only; no trial failures occurred, while the unchanged baseline fails 28/5,769 cases. Raw envelopes, hidden reasoning, credentials and private ledger data were not published.

**[Read the Experiment 005 report and data](experiments/005-comparison/README.md).**

### 006 — Guarded conditional updates vs semantic and C

The guarded prototype exports shared expressions under view-local names and allows one guard over queried boolean predicates to atomically override literal outputs `selected` and/or `event`, retaining the old output when false. A pre-registered 15-trial live comparison (five trials per arm, fresh contexts, identical repeat-release task and explicit target, 4096 max completion tokens, pinned `relace/prime`) compared guarded, semantic and C query+single-edit tools with isolated 5,769-case grading. C and guarded each passed 5/5 first edits with all 5,769/5,769 cases; semantic passed 3/5, with one malformed edit rejected and one accepted edit failing 4,212/5,769 cases. All failures were retained. Provider-reported all-turn completion-token medians were 366 (C), 722 (guarded) and 1,122 (semantic); edit-argument payloads were 148 bytes (guarded) versus a semantic median of 1,139 bytes, while all prompt/tool/history costs are included in the token accounting. These are descriptive single-task n=5 results; guarded edits have deliberately narrower expressiveness than the general semantic editor.

**[Read the Experiment 006 report and data](experiments/006-compact/2026-12-20-live-report.md).**

### 007 — Module discovery and edit cost

The scaling cohort placed a fixed target module `panel00` among 1, 3, 10 or 33 independent HMI modules (catalog lengths 20–628 compact JSON bytes) under two behavior tasks. Five randomized blocks of all 16 cells (80 trials, seed 70731) compared C exact-substring edits against guarded predicate/literal updates, with identical catalog, task, panel00 and ABI context for paired arms. All 80 trials were attempted with 285/480 submissions and provider-reported cost USD 0.016457064 against a pre-registered all-480 conservative bound of USD 0.8650752. C passed 40/40 first edits; guarded passed 37/40, retaining three length-truncated `no_edit` failures; all 77 accepted edits passed all 6,951 `repeat` or 7,487 `invalidate` cases. Guarded used more completion tokens than C in every paired block, but smaller edit arguments, and total-token medians showed a cautious task-dependent crossover (`guarded` lower for `invalidate`, higher for `repeat`). The fixed target and independent modules measure catalog/discovery overhead only, not dependency depth or linked compilation; results are descriptive and not pooled with Experiment 006.

**[Read the Experiment 007 report and data](experiments/007-scaling/2026-12-20-live-report.md) · [See the charts and reproduction commands](experiments/007-scaling/README.md#live-scaling-charts).**

### 008 — Dependency depth at fixed workspace size

Every workspace held eight independent HMI modules, 30 forwarding aliases and eight outputs; the requested output's path traversed 1, 2, 4 or 8 aliases, with each block's wiring fixed across depths, tasks and arms. Five randomized blocks of all 16 cells (80 trials, seed 80853) supplied the entire routing table and requested output to both arms and required the model to resolve the source and choose handlers; no resolved key or path length was given. All 80/80 first queries targeted the resolved source, but two guarded depth-8 `invalidate` trials made five subsequent wrong-source queries. C passed 40/40 first edits; guarded passed 35/40, retaining three invalid-predicate edit rejections, one six-call no-edit and one length-truncated no-edit; all 75 accepted edits passed every differential case, with zero wrong final targets and zero unedited-module changes. 283/480 submissions were used at provider-reported USD 0.018215576 (all-480 bound USD 0.8650752). Guarded/C median cost ratios exceeded 1 in every cell, while total-token medians showed a cautious depth/task crossover. Fixed eight-module single-model n=5 results are descriptive and not pooled with Experiment 006 or 007.

**[Read the Experiment 008 report, data and charts](experiments/008-depth/2026-12-20-live-report.md).**

## Repository

- [Original Le_1_Pro repository and project history](https://github.com/lbarjak/Le_1_Pro)
- [Pinned reference target and acceptance criteria](docs/le1pro-target.md)
- [Experiment 001](experiments/001-graph-encoding/README.md)
- [Experiment 002](experiments/002-ai-edit/README.md)
- [Experiment 003](experiments/003-query-edit/README.md)
- [Experiment 005](experiments/005-comparison/README.md)
- [Experiment 006](experiments/006-compact/README.md)
- [Experiment 007](experiments/007-scaling/README.md)
- [Experiment 008](experiments/008-depth/README.md)
- [Agent working rules](AGENTS.md)

There is intentionally no ArcLoom installation or application build command yet. Each experiment has its own reproducible host-only runner or documented protocol. Running the offline controls does not require paid model inference; live drivers are separate.

## Licensing and independence

ArcLoom is public. A project-wide license has not yet been selected; public visibility alone is not a license grant. The referenced Le_1_Pro source stays in its own repository. Dependencies retain their original licenses.

No signing keys, credentials, APKs, device dumps, or personal device data are published here.

## Conclusions and Lessons Learned

The original question was not which existing human-designed programming language an AI can use most efficiently, but whether a language designed by AI for AI, without a human-readable authoring syntax, could outperform C in practical systems development.

The initial research series yielded several lessons:

- **Compact storage is not the same as AI efficiency.** Experiment 001 demonstrated reversible, compact graph encodings, but Experiment 002 showed that shorter byte representations did not necessarily reduce model token usage. The 64-bit hexadecimal interface failed to produce an edit in all five attempts of the pinned repeat.
- **Structural correctness is valuable but does not guarantee economical editing.** Typed graph queries, atomic edits and deterministic generation of C were demonstrated. However, the graph and semantic interfaces did not outperform the scoped C control on API cost in the live comparison of Experiment 005. The narrower guarded interface improved on the semantic editor but still cost more than C in the tested scaling and depth cohorts.
- **Fewer tokens do not necessarily mean lower API cost.** Some semantic or guarded interactions consumed fewer total tokens than C, while greater completion-token usage outweighed those savings under the tested pricing.
- **No API-cost crossover was observed.** Increasing the synthetic workspace size from 152 to 5,016 graph nodes or the forwarding dependency depth from 1 to 8 did not reverse the cost advantage of C. C had lower median API cost in every measured size/task and depth/task cell. In those two experiments, C also achieved 80/80 first-edit successes versus 72/80 for the guarded interface.
- **The model may be part of the language design problem.** A model trained extensively on existing human-designed languages may be better adapted to those languages than to a new machine-oriented representation. Jointly developing a program representation and the model that uses it is a possible future research direction, not a result established by these experiments.

The initial series ends with a useful negative result: the tested AI-first interfaces did not outperform C in API cost on the chosen workloads. This does not establish that C is universally superior or that a more effective AI-native language is impossible. The evidence is limited to one model, a small reference application, two principal behavior changes, synthetic scaling and depth variations, and small live cohorts. Native runtime performance and full on-device parity have not been evaluated for ArcLoom.

The original research question remains open. The repository preserves the experimental implementations, measurement protocols, data and charts so that others can reproduce the results or investigate alternative representations and models.
