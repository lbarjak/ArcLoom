# First reference target — Le 1 Pro HMI

## Reference and scope

The initial ArcLoom application shall reproduce the observable functionality of the archived native C application in [Le_1_Pro v1.3.0](https://github.com/lbarjak/Le_1_Pro/tree/v1.3.0), commit `20dd0494933ff90f4a960bc1250dc45eebde65ce`. The [reference project README](https://github.com/lbarjak/Le_1_Pro) documents the specific owner-validated hardware and the known limits of that evidence.

This target defines the first useful workload for the **language**, not a new task for the paused reference project. Do not edit the reference repository or replace its installed app. No networking, MQTT, media, firmware modifications or new HMI features are in scope.

The reference uses native Android API 21, LVGL v8.3.11 (upstream commit `74d0a816a440eea53e030c4f1af842a94f7ce3d3`), and a single main-thread event loop. The delivered HMI should require no Java/dex, root, Android permissions or AI runtime.

## Definition of application parity

| Area | Acceptance criteria | Evidence |
| --- | --- | --- |
| Geometry | Three vertically stacked controls, matching reference margins/gaps, hit-testing and bounds | Host comparison with C reference |
| Selection | Start unselected; exactly one selected colour; an eligible release changes selection once | Host event traces |
| Gesture handling | Repeated releases, repeated taps on selected control, move-out, cancellation, wrong pointer and overlapping touches do not emit a spurious selection | Host event traces |
| State | Explicit clear and resize preserve the reference behavior; resizing cancels an active gesture | Host tests |
| Frame | Convert pinned LVGL colour representation correctly, clip partial areas, support source and destination strides, preserve pixel padding | Known-pixel tests and invalid-input cases |
| Refresh | Accumulate partial draws into a retained RGBA8888 frame; post the complete frame once per completed refresh | Host integration trace, device check |
| Event loop | Single-thread NativeActivity/ALooper, AInputQueue and 30 ms timerfd; safe resource cleanup | Integration tests and source review |
| APK | Android API 21, arm64-v8a and armeabi-v7a; launcher icon for standard densities; no dex, permissions, or network stack | Host APK inspection |
| Visible behavior | Red, yellow, green controls display and respond as in the reference; launcher icon works; open, close and reopen | Owner validation on the authorized Le 1 Pro |

The C reference was not comprehensively tested for rotation, pause/resume, full screen coverage, latency, throughput or long-lived reliability. They must not be reported as verified parity merely because host tests pass.

## First engineering experiment: portable HMI model

Start with the model, not Android or graphics. It has no dependency on Android, LVGL, signing tools or actual device access. This keeps the first language experiment small while requiring real state and a real acceptance oracle.

Independent source references:

- [Model public interface](https://github.com/lbarjak/Le_1_Pro/blob/v1.3.0/native-lvgl-hmi/hmi_model.h)
- [Model implementation](https://github.com/lbarjak/Le_1_Pro/blob/v1.3.0/native-lvgl-hmi/hmi_model.c)
- [Reference model tests](https://github.com/lbarjak/Le_1_Pro/blob/v1.3.0/native-lvgl-hmi/tests/test_hmi_model.c)
- [Reference frame tests](https://github.com/lbarjak/Le_1_Pro/blob/v1.3.0/native-lvgl-hmi/tests/test_frame.c)

A proposed language-level model is a deterministic transition:

```text
(current state, input event) -> (new state, optional selection event)
```

The graph must explicitly represent values for dimensions, selected control, active gesture origin, pointer identity and touch state. The first implementation needs finite variants or an equivalent explicit representation, typed bounded integers, records, branches, safe arithmetic, and pure functions. The surface syntax and exact representation are still design decisions.

Important observable transition semantics:

- The control set is Red, Yellow, Green; no selection is represented explicitly.
- Initial dimensions are clamped at zero. Outside points, edge margins, gaps and unusable dimensions hit no control.
- A press records the gesture origin; selection changes only on a matching release in the same control and only if that control was not already selected.
- An invalid gesture must not change the existing selection.
- Leaving a pressed control cancels its eligibility, even if a later move returns to it.
- A resize clears the active gesture while preserving selection; explicit clear removes selection.
- Distinguish cancellation of a gesture from clearing a selected colour.

The actual pinned C code and its tests are the oracle for ambiguous edge cases. Any discovered reference defect should be recorded separately and presented for an owner decision, not silently fixed during a parity benchmark.

Recommended sequencing:

1. Define the smallest versioned graph and its type/validation rules.
2. Write a deterministic evaluator as a semantic oracle and test valid/invalid programs.
3. Add a C17 backend and verify evaluator/backend equivalence; report any trap, runtime check or undefined-behavior exposure.
4. Implement the HMI model in ArcLoom, using the reference behavior but no handwritten C implementation of its logic.
5. Compare host state transitions against the pinned reference and run additional boundary cases.

## Benchmark protocol

The language is successful only if comparative measurements support a claim. Use identical functional requirements and held-out event traces on both sides. Record model/version, configuration, tooling, token accounting method, number of attempts, test results and compiler flags.

Measure both initial implementation and the same subsequent modification request. Record costs of setup, validation, repair and toolchain work separately. When comparing runtime, use equivalent compiler settings and the same target, and distinguish generated code from the handwritten FFI/adapters and shared libraries.

Do not label runtime checks or ordinary tests as mathematical proofs. Any eventual formal proof claim must describe precisely what property was proven, its assumptions, and the trusted toolchain boundary.

## Integration boundary

A minimal C shim may initially mediate external NativeActivity, ALooper, AInputQueue, timerfd, ANativeWindow and LVGL APIs. Its role, code size and safety obligations must be documented. HMI-specific state and behavior belong in ArcLoom sources; generated C is a build artifact and must be reproducible, not edited to pass tests.

Do not reuse the existing package ID or signing key without explicit approval. A separate experimental APK identity should be proposed before device work, so that the installed reference remains usable. No device action is authorized by this document.

## Status

All ArcLoom milestones above are pending. The existing native C application's history is the sole source of current hardware-validation evidence.
