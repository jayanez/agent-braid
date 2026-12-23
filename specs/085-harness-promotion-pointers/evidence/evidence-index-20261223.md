# SPEC-085: evidence index, 2026-12-23

One row for each procedure of the [validation plan](../validation-plan.md): the record, the commit it
was taken on, the outcome that the record states, and its main limits. Made by an agent (Claude Opus
5.6) for the check of the
[HAR.4 closure order](../../../docs/development/plans/har-closure-order-20261222.md#har4-close-scope-what-har4-closes-with),
condition 4. It repeats what the records say; it is not a review or an approval.
`executionAuthorization` stays false.

**Result: the evidence is not complete.** One clause of procedure_003 is not met, so the parent #1589 is
not closed ([decision](../../086-harness-otel-telemetry/evidence/delegated-decisions-20261223.md)).

| Procedure | Record | Base commit | Outcome | Main limits |
|---|---|---|---|---|
| 001 | [t001-owner-review.md](t001-owner-review.md), [owner-decisions-20261130.md](owner-decisions-20261130.md), [owner-decisions-20261213.md](owner-decisions-20261213.md) | reviewed as merged in #1515 (`f0793dfd`) | OD-1 to OD-6 decided on 2026-11-24, OD-7 on 2026-12-13 | The owner decides as owner, not as an independent reviewer |
| 002 | [t003-format.json](t003-format.json), [t004-module.json](t004-module.json) | `628f39b0`, `23cba7cc` | Unknown label, bad hash and unregistered hash refused; journal unchanged | Synthetic fixtures |
| 003 | [t004-module.json](t004-module.json), [t007-controls.json](t007-controls.json), [t009-script.json](t009-script.json), [procedure-003-requests-20261223.json](procedure-003-requests-20261223.json) | `23cba7cc`, `0edcf1aa`, `5d20247d`, `9329ef79` | Actors, callers, flags and output before the first write: met. **Requests for a move: not met** | Text search only; the flag and the T008 disposition are asserted without a planted mutation |
| 004 | [t003-format.json](t003-format.json), [t004-module.json](t004-module.json), [t009-script.json](t009-script.json) | `628f39b0`, `23cba7cc`, `5d20247d` | Broken chain, race and tail changes refused; the merge check refuses the second of two moves from one base | Load alone cannot see a cut or edited tail |
| 005 | [t005-gates.json](t005-gates.json), [t009-script.json](t009-script.json) | `a3448e2f`, `5d20247d` | Only a fresh verdict with a matching acknowledgement moves `candidate` | Synthetic SPEC-083 records |
| 006 | [t005-gates.json](t005-gates.json) | `a3448e2f` | Only an approved decision of the same scope, with all strata and fresh evidence, moves `adopted` | Synthetic records |
| 007 | [t006-rollback.json](t006-rollback.json), [t005-gates.json](t005-gates.json) | `4c33788a`, `a3448e2f` | Valid target recorded as `rollback`, also after a baseline change and a corpus refresh; revoked target refused | Synthetic fixtures |
| 008 | [t008-cli-view.json](t008-cli-view.json), [t010-skill.json](t010-skill.json) | `5d20247d` | View writes nothing, or only the local telemetry store when asked; skill shows the view only | File tree compared before and after, not a file system monitor; the skill text changed later |
| 009 | [t007-controls.json](t007-controls.json), [t009-script.json](t009-script.json) | `0edcf1aa`, `5d20247d` | Only the listed effects; the private title marker stays on the terminal | Fake terminal; push and pull request recorded and not run |
| 010 | [t002-codex-review.json](t002-codex-review.json), [t002-codex-review.raw.json](t002-codex-review.raw.json) | `a8a3d7be` | Raw output kept; every finding has a reason | A model review, not a human review |
| 011 | [t011-rehearsal.json](t011-rehearsal.json) | `5d20247d` | Every expected refusal and record observed; no real label moved | Synthetic; the merge is local |
| 012 | [t012-release.json](t012-release.json) | `09cd3267` | Decided: ship in the next alpha; nothing released | A decision, not a release |

Limits of the whole set:

- A real `/dev/tty`, a real push and a real pull request were not exercised. The owner run is pending and
  is not counted as done. No procedure asks for it.
- The tasks T004, T005, T006 and T008 say "then `quick`". No record shows a `quick` run.
- Some files changed after their record was taken, so the hashes in the older records describe the text
  of that date.
- The base commit `09cd3267` (row 012) is from before a squash merge and is not in the history of `develop`. The
  record was merged in #1959.
- Old text, not edited: the Status line of the validation plan still says that only procedures 001 and 010
  have evidence, and the Status line of `spec.md` still calls the spec a draft and describes only its first
  pull request.
