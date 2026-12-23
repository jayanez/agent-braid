# SPEC-092: evidence index, 2026-12-23

One row for each procedure of the [validation plan](../validation-plan.md): the record, the commit it
was taken on, the outcome that the record states, and its main limits. Made by an agent (Claude Opus
5.6) for the check of the
[HAR.4 closure order](../../../docs/development/plans/har-closure-order-20261222.md#har4-close-scope-what-har4-closes-with),
condition 4 ([decision](../../086-harness-otel-telemetry/evidence/delegated-decisions-20261223.md)).
It repeats what the records say; it is not a review or an approval. `executionAuthorization` stays false.

| Procedure | Record | Base commit | Outcome | Main limits |
|---|---|---|---|---|
| 001 | [t001-owner-review.md](t001-owner-review.md) | owner review of 2026-12-13 | OD-1 to OD-5 decided | The owner decides as owner, not as an independent reviewer |
| 002 | [t002.json](t002.json) | `46146935` | OK; the three searches give the expected outcome and count | Synthetic proposers |
| 003 | [t002.json](t002.json) | `46146935` | OK; only the reason code and in-surface hashes; format v0.2 | No claim that retry feedback helps |
| 004 | [t003.json](t003.json) | `7716037b` | OK; every fix in range has a disposition | The check is a one-off script, not a committed test |
| 005 | [t004.json](t004.json) | `d4aa8e28` | OK; four variables, distinct, inside each attempt | Lexical; no native run |
| 006 | [t005.json](t005.json) | `46146935` | OK; 61 of 61 mutation controls killed (006, 007 and 016 together) | Some Bash write forms are not detected |
| 007 | [t005.json](t005.json) | `46146935` | OK | As above |
| 008 | [t006.json](t006.json), [t007-registration.json](t007-registration.json), [t007-trial.json](t007-trial.json) | `46146935` | First unsupported mutation denied; registered trial 72 of 72 | Synthetic events, labelled by the author of the gate |
| 009 | [t008.json](t008.json) | `46146935` | OK; denied once for each turn | Checks form, not truth |
| 010 | [t009.json](t009.json) | `46146935` | OK; counts reproduced byte for byte; near tie abstains | Admission accuracy is not measured |
| 011 | [t009.json](t009.json) | `46146935` | OK; each threshold fires once; entry quarantined | A jump past both thresholds gives one record |
| 012 | [t010.json](t010.json) | `46146935` | OK; each finding class reported; changed hook is drift | A pattern lint; a clean result is no guarantee |
| 013 | [t011.json](t011.json) | `46146935` | OK; the planted ungated line fails | Line oriented; only the listed action words |
| 014 | [t012.json](t012.json), [exit-criteria-run-20261223.json](exit-criteria-run-20261223.json) | `44f9906f`, `076876a7` | At T012 (2026-12-13) the 9 files and the hooks were unchanged. On `076876a7`, 7 of the 9 equal their base or pinned value; `harness_containment_macos.py` and `harness_host_claude.py` were changed later by SPEC-065 T012 (#1981, owner decisions of 2026-12-13 and 2026-12-15) and equal the hashes of [its record](../../065-native-claude-containment/evidence/requal/t012-review-fixes-20261214.json); the SPEC-092 change did not modify them; hooks unchanged; C6 admission `blocked` | Some sub-checks need commit `5d20247d` in the clone; it was there in the second run |
| 015 | [t012.json](t012.json) | `44f9906f` | Standard library only; MIT sources named with commit | |
| 016 | [t005.json](t005.json), [t010.json](t010.json) | `46146935` | Token bytes and their hash absent from all outputs | Synthetic tokens |
| 017 | [t012.json](t012.json) | `44f9906f` | 11 of 11 portfolio controls detected; the report lists the gaps | One guard patched at a time; not a mutation-testing tool |

Exit criteria that are not a procedure: the seven named modules and the `quick` profile are in
[exit-criteria-run-20261223.json](exit-criteria-run-20261223.json); the capability report is
[capability-report.md](../capability-report.md).

Notes on the older records:

- Records up to T012 name `harness_guards.py`. The module is now `harness_integrity.py`, with the same
  content at the rename ([rename-20261213.json](rename-20261213.json)).
- Some files changed after their record was taken, so the hashes in the older records describe the text
  of that date.
- Old text, not edited: the Status line of the validation plan says that no procedure has obtained
  evidence, the Status line of `spec.md` says draft, and [t012.json](t012.json) and the capability
  report say that `quick` was not run by that task.
- Old text, not edited: lines 40 to 42 of the [capability report](../capability-report.md) and the first limit
  of [t012.json](t012.json) say that the 5 SPEC-065 files equal their bytes at `5d20247d`. Since #1981, two of them
  are accepted by the SPEC-065 T012 record instead (row 014).
- The base commits `46146935`, `7716037b`, `d4aa8e28` and `44f9906f`, and the `registrationCommit` `6f32bca2` of
  [t007-trial.json](t007-trial.json), are from before the squash merge and are not in the history of `develop`. `076876a7` is a commit of the
  branch of #2029; after its squash merge it is reachable through that pull request, not through the history of `develop`. The
  records were merged in #1960. For procedure_008, the order of registration and trial is shown by
  `registrationSha256` and `corpusSha256`, not by the commit history.
