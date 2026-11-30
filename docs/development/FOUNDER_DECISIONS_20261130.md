# Founder decisions — 2026-11-30

Successor of [FOUNDER_DECISIONS_20261110.md](FOUNDER_DECISIONS_20261110.md). This record
holds the owner's (jayanez, founder) decisions of 2026-11-30 on a delivery wave for the
Braid Harness. The owner gave them interactively in a Claude Code planning session; each
question offered options, consequences and a recommendation. The transcript is not stored
in the repository. These are direction, scope and authorization decisions, not scientific
findings, reviews or acceptance.

## Context observed before the decisions

Read on `develop` at `e086c99b` and on GitHub the same day.

- Open issues by milestone: HAR.1 (#21) 2, HAR.3 (#23) 13, HAR.4 (#37) 67, Host parity
  (#39) 25, M4.9 (#38) 13.
- SPEC-048 and SPEC-065 have every task checked; their epics stay open on owner
  acceptance. The SPEC-065 issuance of 2026-11-17 expires on 2026-12-17.
- SPEC-080 T014 merged as #1659 with its checkbox still unticked. SPEC-082 and SPEC-083
  have T001 and T002 done; SPEC-084, SPEC-085 and SPEC-086 have no T002 output, and their
  Codex packets are pinned at `3c6f0eac`, before the later spec refinements. SPEC-081 has
  no T001 or T002.
- The merge authorization of [2026-11-07](FOUNDER_DECISIONS_20261107.md) (decision 5)
  covers milestones 26 and 28 only.
- Subscription use at the time of the questions: weekly limit for all models at 82 %,
  resetting about three hours later.

## Decisions

Decisions 1 to 4 quote the option the owner selected. Decision 5 records the delivery
authority the owner asked for in the request that opened the session and confirmed by
approving the wave plan.

| # | Scope | Owner's answer | Recorded effect |
|---|---|---|---|
| 1 | Target | "HAR + 087 + Pi (Recomendado)" | The wave covers HAR.1, HAR.3, HAR.4, SPEC-087 and M4.9 (SPEC-081). SPEC-088 and SPEC-089 stay with the Braid Lightning orchestrator. |
| 2 | Codex availability | "Sí, hay cuota" | The Codex steps (T002 of SPEC-081, SPEC-084, SPEC-085 and SPEC-086; SPEC-082 T012; SPEC-080 T010 as a host) are scheduled early. The owner still launches each Codex command. |
| 3 | Start | "Ya, a plena carga" | The first wave starts at once, with the weekly limit at 82 %. |
| 4 | Parallelism | "3 tracks (Recomendado)" | At most three derived implementation tracks run at once, each in its own worktree with files no other track writes. |
| 5 | Delivery authority | Request: derived tracks on Opus that run the whole delivery cycle, with reviews on three vectors (code, simplification, quality), pull request creation, CI supervision, merge and archiving; wave plan approved. | A derived track may squash-merge its own pull request into `develop` once the `validate` aggregate passes on the exact head commit, after three independent reviews of the branch diff (code, simplification, quality). The orchestrator may run `sync_github_tracking.py audit` and `apply` scoped to milestones 21, 23, 37 and 38, and in milestone 39 only to the SPEC-087 records, with the reviewed digest, and archives finished tracks. The SPEC-088 and SPEC-089 records of milestone 39 stay with the Braid Lightning orchestrator. No tags, releases or `plugin-dist` pushes by the wave. No GitHub auto-merge. Commits and pull requests carry no AI attribution. |

## Limits that stay in force

- Every real model or host run, every subscription-quota or laboratory step, every Codex
  run, and every freeze, seal, acceptance or release still needs the owner's own yes at
  that step. Decision 5 does not grant any of them.
- Local validation stays as decided on 2026-11-07 (decision 8): merges are serialized, at
  most one local `quick` profile runs at a time, and no local `pr` profile.
- No track edits a SPEC-065 environment-hash input, frozen evidence, or a file under
  `specs/090-*` or `specs/091-*`.
- The SPEC-087 sites in the Lightning modules (its T005) wait until the Braid Lightning
  orchestrator confirms that no frozen SPEC-090 or SPEC-091 run binds those files.

## Not decided here

- SPEC-081 T001 (OD-1 to OD-7, OQ-1) and SPEC-084 OD-1 (ADR 0045).
- The open questions of SPEC-048 (OQ-1 to OQ-6) and SPEC-050, the `private-holdout`
  question of SPEC-082, the SPEC-083 T008 cross-reference and the SPEC-086 REQ-009
  overhead limit.
- The date of the SPEC-065 re-qualification and the go for a container runtime
  (SPEC-084 T003).
- Any release, including the alpha that would carry the SPEC-080 skill.
