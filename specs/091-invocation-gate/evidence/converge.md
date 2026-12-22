# SPEC-091 T017: convergence record

Recorded 2026-12-10, after the REQ-046 futility stop; corrected on 2026-12-22 after an independent review. The owner
accepted the H1 and H3 readings on 2026-12-22 ([addendum](t001-owner-decisions.md#addendum-2026-12-22-t017-owner-review)).
Nothing here authorizes a rollout or ships a lever.

## Hypotheses

| Hypothesis | Outcome | Evidence | Reading |
| --- | --- | --- | --- |
| H1: at least one lever raises item-level recall over the shipped build, Holm-adjusted, false positives noninferior | Supported on the T018 screen; no lever is good enough to proceed | `evidence/lever-screening.json` (`gate-b-lever-screening-3`, `complete`) | `alwaysLoad` +11/0 discordant, Holm p 0.00098; `serverInstructions` +8/0, Holm p 0.0039; false positives 0 of 60 in every arm, upper bound 0.0487 at margin 0.1. Most of the gain is on `tool-beneficial` items (shipped 7, `alwaysLoad` 17, `serverInstructions` 14, of 30); on `tool-necessary` items it is 1, 2 and 2 of 30. T012 did not test these two levers (its factors are description and hook), and it is `held`, so its own effects were not computed. REQ-046 (b): absolute recall stays low (one-sided upper bounds 0.429 and 0.376, below the 0.5 floor), which is part of the stop. |
| H2: description × hook interaction within ±η (TOST) | Inconclusive (`hook-unavailable`) | `evidence/factorial-2x2.json` | `hookContext` was 0 in every rollout, so both `present` cells give no reading; the report is `held` and computes no interaction. |
| H3: product name, form and completeness sentence each change the invocation rate (descriptive) | Not supported as worded | `evidence/dev-factorial.json` (`gate-b-dev-factorial-2`) | Product name: present minus absent 99 versus 88 of 100 calls, 6 items up and 0 down. Form: 93 versus 94 of 100. Completeness sentence: 93 versus 94 of 100. Only the name shows a clear change. Descriptive, 25 items, with every rate near the ceiling (88 to 99 of 100), which limits what this pilot can show; T009 ran with the planted note. |

## Conditional tasks not run

The tasks below are skipped by the REQ-046 stop of 2026-12-10, read on run `gate-b-factorial-2x2-1`: every bound read
is below the 0.5 floor (`current/absent` 0.119, `use-case-first/absent` 0.313, T018 `alwaysLoad` 0.429,
`serverInstructions` 0.376; the two `present` cells give no reading). Worst case with all 7 held items per `absent`
cell counted as calls: `use-case-first/absent` 0.347, still below 0.5.

T013, T019, T014, T023, T021, T015, T022 and T016. The first six are the `skippedTasks` of the run report. The other
two follow from REQ-046 (b), which skips every remaining task except the OD-12 documentation and T017:

- T022 (the gate B audit set) only feeds the skipped selection and held-out tasks. It is not authored.
- T016 (the optional contrast, OD-13 deferred) had two readings in the 2026-11-30 addendum: "not held back" in one row,
  and skipped with every remaining task in another. The owner chose skipped on 2026-12-22.

OD-26 resolves to (a), explicit-only (REQ-046 (b)): the documented command (OD-12) is the supported path, and
unprompted invocation is no longer a requirement of this specification.

The stop is binding. Resuming gate B needs a new dated owner decision and a newly preregistered design run on new
data; a new reading of the same data cannot resume it.

## Shipping (REQ-025)

No lever ships. No SPEC-073 promotion decision, OD-11 hook decision, OD-10 record or REQ-038 same-build
certification exists, and no non-regression measurement exists on codex or opencode. Every lever build is refused by
`lightning_levers.release_problems` (`BoundaryTests.test_levers_not_default`, SC-026), and lever arms are built for
claude-code only (`BoundaryTests.test_levers_scoped_to_claude_code`, SC-053).

## Run provenance

T008 and T009 ran with the planted note; T018 and T012 ran without it (owner decision 2026-12-09). The arms are
compared inside one task only. The T012 report lists 101 instrument events in its four cells (26, 26, 27 and 22). The T012 note
in `tasks.md` counts 102, with 99 of them in one 16-minute window on 2026-12-10 around 03:35. The committed evidence
reproduces neither the extra event nor the window. The cause is not established because no transcripts are stored.
