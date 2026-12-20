# ArcLoom

**A programming language designed for AI, built for real machines.**

An experimental systems-language project exploring whether AI agents can produce more reliable, resource-efficient and maintainable native software when the primary representation is a typed program graph rather than human-oriented source text.

> **Arc** — an edge connecting elements of a graph.  
> **Loom** — a machine that weaves independent threads into a coherent structure.

ArcLoom is the name of the language, not of an AI model. The same program should be executable without an AI at runtime.

**Status:** Research and design, December 2026. No compiler, language standard or ArcLoom application is available yet. The initial reference target exists and runs in C.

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

Rather than inventing a language around toy examples, ArcLoom will be driven by a working, hardware-validated reference application: [**Le_1_Pro v1.3.0**](https://github.com/lbarjak/Le_1_Pro/tree/v1.3.0).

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
flowchart LR
    TOUCH["Touch events"]
    TIMER["Timer events"]
    CORE["ArcLoom HMI application"]
    C["Generated C"]
    FFI["Native interoperability"]
    LVGL["LVGL"]
    WIN["Android display & launcher"]
    TOUCH --> CORE
    TIMER --> CORE
    CORE --> C
    C --> FFI
    FFI --> LVGL
    FFI --> WIN
    LVGL --> WIN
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

Success is measured, not presumed. Both implementations must pass equivalent tests before comparing their cost or performance. The human-verified device baseline is a necessary final gate; host tests alone cannot establish visible device behavior. A useful negative result is still research progress.

## Roadmap

| Stage | Deliverable |
| --- | --- |
| 0 — Foundation | Project vision, reference target, experimental protocol |
| 1 — Language kernel | Typed graph schema, elementary values, pure operations, records, state transitions and deterministic validation |
| 2 — C backend | Generate compilable C17, test semantics, diagnostics and native ABI boundaries |
| 3 — HMI model | Reproduce hit-testing and touch/selection behavior; compare with the pinned C reference |
| 4 — Frame and event integration | Checked frame operations, resource lifetimes, timer/input adapters and LVGL bindings |
| 5 — Android port | Native API 21 build, APK/launcher and on-device parity after explicit approval |
| 6 — Benchmark | Matched C vs ArcLoom development and runtime measurements; revise the language based on evidence |

The stages are proposals, not completion claims. Language features should be driven by the reference workload and demonstrated by small, testable milestones.

## Research experiments

- [001 — Four encodings for one typed graph](experiments/001-graph-encoding/README.md): 14-node HMI release-decision graph, four lossless encodings of the same graph, deterministic C generation, and 256 comparisons against the pinned C reference. This is a storage-size and equivalence experiment, not yet an AI-token benchmark or language specification.

## Repository

- [Reference target and acceptance criteria](docs/le1pro-target.md)
- [Agent working rules](AGENTS.md)

There is intentionally no ArcLoom installation or application build command yet. The experiment above has its own reproducible host-only runner.

## Licensing and independence

ArcLoom is public. A project-wide license has not yet been selected; public visibility alone is not a license grant. The referenced Le_1_Pro source stays in its own repository. Dependencies retain their original licenses.

No signing keys, credentials, APKs, device dumps, or personal device data are published here.
