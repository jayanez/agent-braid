# SPEC-067: evidence index, 2026-12-23

One row for each procedure of the [validation plan](../validation-plan.md), then the exit criteria. Made by
an agent (Claude Opus 5.6) for condition 3 of
[Step 5 of the HAR closure order](../../../docs/development/plans/har-closure-order-20261222.md#step-5-har3).
It repeats what the records say; it is not a review or an approval. `executionAuthorization` stays false.
The approval is the owner's, of 2026-11-22
([owner-review-2b48a5d6.json](../reviews/owner-review-2b48a5d6.json)).

| Procedure | Record | Outcome that the record states | Main limits |
|---|---|---|---|
| 001 | [t002.json](t002.json) | OK; every listed negative control refused | Schema and catalog logic only |
| 002 | [t006.json](t006.json) | OK; every listed failure falls back to `approve-each` | Issuer and record are asserted by the store, not authenticated |
| 003 | [t003.json](t003.json), [t003-conversation-raise-only.json](t003-conversation-raise-only.json) | OK; floors hold at every scope and a refused lowering is recorded | Actor and source are asserted by the caller |
| 004 | [t004.json](t004.json) | OK; raise-only; repeated input gives the same bytes | A heuristic over paths and size; `t004.json` does not list the documentation-only control, the run below covers it |
| 005 | [t006.json](t006.json), [t005.json](t005.json) | OK; required reviews enforced from R0 to R4 | A receipt does not prove that a review took place |
| 006 | [t005.json](t005.json), [t007.json](t007.json), [t012.json](t012.json) | OK; same bytes twice; wrong digest and `executionAuthorization: true` refused | A character set cannot recognise a short secret |
| 007 | [t006.json](t006.json) | OK; each listed edit of a receipt refused | The digest detects inconsistent edits only |
| 008 | [t003.json](t003.json), [t013.json](t013.json) | OK; changes from an agent refused; a human change is versioned and can be restored | As 003 |
| 009 | [t009.json](t009.json) | Outcomes, arms and stop rules registered before any data | Registration only: H1 has no data and was not run |
| 010 | [t008.json](t008.json) | Same plans for `quick`, `pr` and `sensitive`; 3762 common tests, 0 changed | Taken on 2026-11-02 code; today no module outside the four assurance modules imports them |

**Run of 2026-12-23.** On the branch of the pull request that adds this file (Python 3.13.11, macOS),
`python3 -m unittest` passed for `tests.test_harness_assurance` (92 tests), `tests.test_harness_assurance_receipts`
(58), `tests.test_harness_assurance_render` (22) and `tests.test_harness_assurance_risk` (38), with none skipped.
These are the test targets of procedures 001 to 008. The four modules have the bytes that the owner review,
`t012.json` and `t013.json` name.

| Exit criterion of `spec.md` | Result on 2026-12-23 |
|---|---|
| Each scenario traced to a test or review; `t002.json` to `t009.json` and `t011.json` exist | Met. The hashes in `t011.json` match the files |
| Both Codex triage records exist; the owner review approves with limits A to E | Met |
| "T012 and T013 stay open" | Old text. Both are done since 2026-12-13 with their own evidence (#1953) |
| `t009.json` is a registration only; no observation exists | Met |

Notes:

- The approval is bound to `2b48a5d6`. The code of T012 and T013 came later, so the approval does not cover it. The
  owner review kept both as separate tasks.
- [t011.json](t011.json) records a local `pr` run with three failures outside SPEC-067 and names the CI `validate` job as
  the `pr` evidence. That job is green on the heads of #1168, #1477, #1488 and #1953 (read on 2026-12-23).
- `assurance.json` still has the wide `observation_contract` text; `t012.json` leaves it for the next freeze.
- Old text, not edited (owner decision 11 of 2026-12-13): `spec.md` lines 9, 328, 348, 349, 361 and 368 speak of T012 and
  T013 as open or of the gaps that they closed; the validation plan says "planned, not run".
