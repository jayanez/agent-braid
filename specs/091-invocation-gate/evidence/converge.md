# SPEC-091 T017: convergence record

Recorded 2026-12-10, after the REQ-046 futility stop. This record is not owner acceptance, and a passing check is
not approval. Nothing here authorizes a rollout or ships a lever.

## Hypotheses

| Hypothesis | Outcome | Evidence | Reading |
| --- | --- | --- | --- |
| H1: at least one lever raises item-level recall over the shipped build, Holm-adjusted, false positives noninferior | Supported on the T018 screen; not confirmed in T012 | `evidence/lever-screening.json` (`gate-b-lever-screening-3`, `complete`) | `alwaysLoad` +11/0 discordant, Holm p 0.00098; `serverInstructions` +8/0, Holm p 0.0039; false positives 0 of 60 in every arm, upper bound 0.0487 at margin 0.1. T012 is `held`, so no 2×2 recall effect was computed. REQ-046 (d): absolute recall stays low (one-sided upper bounds 0.429 and 0.376, below the 0.5 floor), so the screen does not show a lever good enough to proceed. |
| H2: description × hook interaction within ±η (TOST) | Inconclusive (`hook-unavailable`) | `evidence/factorial-2x2.json` | `hookContext` was 0 in every rollout, so both `present` cells give no reading; the report is `held` and computes no interaction. |
| H3: product name, form and completeness sentence each change the invocation rate (descriptive) | Not supported as worded | `evidence/dev-factorial.json` (`gate-b-dev-factorial-2`) | Product name: present minus absent 99 versus 88 of 100 calls, 6 items up and 0 down. Form: 93 versus 94 of 100. Completeness sentence: 93 versus 94 of 100. Only the name moved the rate. Descriptive, 25 items; T009 ran with the planted note. |

## Conditional tasks not run

Every task below is skipped by the REQ-046 stop of 2026-12-10, read on run `gate-b-factorial-2x2-1`: every bound read
is below the 0.5 floor (`current/absent` 0.119, `use-case-first/absent` 0.313, T018 `alwaysLoad` 0.429,
`serverInstructions` 0.376; the two `present` cells give no reading). Worst case with all 7 held items per `absent`
cell counted as calls: `use-case-first/absent` 0.347, still below 0.5.

T013, T019, T014, T023, T021 and T015. Two other tasks stay open without the stop naming them: T016 (the optional
contrast, OD-13 deferred) and T022 (the gate B audit set, no rollout), which only feeds the skipped selection and
held-out tasks and is not authored.

The stop is binding. Resuming gate B needs a new dated owner decision and a newly preregistered design run on new
data; a new reading of the same data cannot resume it.

## Shipping (REQ-025)

No lever ships. No SPEC-073 promotion decision, OD-11 hook decision, OD-10 record or REQ-038 same-build
certification exists, and no non-regression measurement exists on codex or opencode. Every lever build is refused by
`lightning_levers.release_problems` (`BoundaryTests.test_levers_not_default`, SC-026), and lever arms are built for
claude-code only (`BoundaryTests.test_levers_scoped_to_claude_code`, SC-053).

## Run provenance

T008 and T009 ran with the planted note; T018 and T012 ran without it (owner decision 2026-12-09). The arms are
compared inside one task only. 99 of the 102 T012 instrument events fall in one 16-minute window on 2026-12-10 around
03:35; the cause is not established because no transcripts are stored.
