# Implementation plan: SPEC-085 harness promotion pointers

## Approach

- **Model.** A pure, offline module replays an append-only, hash-chained pointer
  journal (`braid-harness-pointers/v0.1`, OD-1 (a)) into the state of three labels.
  It reads the T003 registration, the T013 registry and the SPEC-083 verdict records
  that a move cites. It reads no clock, host, model or network; the caller supplies
  ticks, as in T013.
- **Moves.** One function applies a move or a rollback after checking the label,
  the actor (REQ-003) and the chain (REQ-004). A journal names the one SPEC-049 T013
  registry scope it belongs to (OD-6). A move checks the evidence gate of its target
  label (REQ-005, REQ-006) against the replayed pre-move state: the current `adopted` hash
  comes from replaying the journal, never from the caller. A rollback checks only
  that the target is a hash the label pointed to before and that none of its cited
  evidence is revoked; per OD-4 it needs no fresh verdict, so it is not refused
  because its verdict was bound to an older `adopted` or corpus hash (REQ-007).
  Revocation is resolved through the SPEC-049 T013 registry of the same scope: each
  cited SPEC-049 T013 decision hash is expanded to the evidence that decision cites
  (registration, evaluation, cost report and extra evidence hashes), and those hashes
  and the record's direct evidence hashes are checked against the registry's revoked
  set (REQ-007). It returns a new journal value; saving is atomic under an exclusive
  lock and refuses a journal that does not extend the stored one (SPEC-049 T013
  pattern). Limit: that pattern also creates a `.lock` file kept beside the journal
  and a temporary file that replaces it atomically; whether they belong to a move's
  effect list is owner question OQ-6 of T002.
- **Write path.** Per OD-3 (a), an owner-run one-command script wraps the move. Per
  OD-2 (a), the resulting journal change lands through an owner-merged pull request;
  that merge is the authorization boundary (REQ-003). Before any write the script
  prints its precondition, its working directory and the pull request it prepares.
  It shows the regression summary and asks the owner to type the number of hard
  regressions, so an agent cannot fill it in ahead (T001 record); the typed count is
  a read check, not proof of who typed it. It compares the typed count with the
  hard-regression count of the summary that the cited summary hash binds (REQ-005).
  How the script reads the count is owner question OQ-7 of T002.
- **Private titles.** The script writes regressed private task titles only to the
  controlling terminal: never to standard output or standard error, the journal
  record, the pull request text it prepares (a squash merge copies that text into Git
  history) or an error message. A reason or evidence path that contains one of those
  titles is refused with a reason code that does not repeat it (REQ-015).
- **Read path.** `harness registry-status` gains an optional pointer-journal argument
  and reports labels, last records, history length and divergence from the T013
  active profile. It refuses a journal whose scope differs from the registry's
  (OD-6). Divergence compares two nullable hashes: `adopted` and the candidate hash
  of the SPEC-049 T013 active decision's profile. Equal values, including both empty,
  are aligned; any other pair, including one empty side, is a divergence (REQ-008).
  The SPEC-080 skill shows that view and nothing else.
- **This PR.** spec, plan, tasks, validation plan and assurance record. No code.

## Constitutional check

| Article | Obligation | How the plan meets it |
|---|---|---|
| 0 | No claim beyond evidence; negative results valid | Design expectation stated as such; closing as no-go is valid |
| 5 | Effects are explicit | A move writes only the pointer journal (REQ-009; the save's lock and temporary file are a stated limit, OQ-6 of T002); the views write nothing (REQ-008) |
| 12 | Concurrency control, not prompts | Hash chain and extend-only save refuse lost updates (REQ-004) |
| 13, 14 | Evidence, not verdicts | Each move cites hashed evidence; views show records, not a score |
| 19 | Real, measurable problem | SPEC-049 T013 journals profile transactions and rollbacks but has no managed labels, its rollback restores only the newest prior usable profile, and no record names the current regression reference (benchmark section 3) |
| 20 | Analysis and execution separate | No label grants execution; `executionAuthorization` false |
| 23, 24 | Semantics before production | Format and gates are reviewed before code (T001, T002) |

No MUST conflict found.

## Affected files for the later code phase (named, not edited)

- New: `agent_braid/harness_pointers.py`, `tests/test_harness_pointers.py`.
- New (OD-3 (a)): `scripts/har_pointer_move.py` and its test
  `tests/test_har_pointer_move.py`.
- Changed: `agent_braid/harness_cli.py` (`registry-status` read view),
  `tests/test_harness_cli.py`.
- Changed: the SPEC-080 skill (planned `integrations/agent-braid/plugin/harness/SKILL.md`),
  only after SPEC-080 is approved.
- Changed at release: `docs/tooling/HARNESSING.md`.
- Unchanged: `agent_braid/harness_promotion.py`, `agent_braid/harness_auto_promotion.py`
  and their tests (OD-1 (a)).

## Phases

1. P0 review: owner decisions OD-1 to OD-7 (T001) and the Codex review (T002).
2. P1 format and module: journal format, replay, gates, refusals and tests.
3. P2 surfaces: CLI read view, owner script, skill text.
4. P3 rehearsal: a synthetic move, rollback and forged-record run on fixtures.
5. P4 release record: release under OD-7, or a recorded no-release outcome.

## Validation profile

- This PR: documentation and an assurance record. Assurance records are sensitive
  paths, so `quick` escalates per `docs/development/VALIDATION_PROFILES.md`; the CI
  `validate` aggregate on the PR head is the `pr` evidence.
- Code phase: targeted `tests/test_harness_pointers.py` and
  `python3 -m scripts.validate_spec_kit` while iterating, `quick` after each coherent
  group, CI `pr` on the PR head.

## Rollback

- Documentation: revert the PR.
- Code: reinstall the previous plugin release; the pointer journal is a separate file
  and can be ignored or removed without touching T013 records.
- A bad label move is undone by a rollback record (REQ-007), never by editing history.
