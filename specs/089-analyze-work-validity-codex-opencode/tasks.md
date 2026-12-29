# SPEC-089: Tasks

Stable task IDs. Completion requires obtained evidence. No task changes a tool, skill or scorer, reuses a spent set, or authorizes a run by itself.
"Section" means a section of `evidence/t001-owner-decisions.md`.

## Phase P0 — decisions

- [x] T001 (REQ-001 / SC-001, REQ-008 / SC-008): Record the validity definition, the fresh split requirements, the run authorization, the out-of-scope alternative and the OpenCode route (OD-A to OD-E) in a dated record, with the amendment of the requirements.
  The threshold is the owner's decision 7; decision 8 lets the tech lead agent fix the rest. Closes when an independent agent
  has tried to refute the record and failed, and SPEC-079 T010 (#1513) has converged.
  Dependencies: SPEC-079 T010. Files: `evidence/t001-owner-decisions.md`.
  Verification: procedure_001, procedure_008. Obtained: the record, 2026-12-29, changed on the same day after the host facts of T005 and shortened after a review. Independent agents refuted earlier drafts; the last one (Claude Fable 5.2, on `a58bc18b`) did not refute it, and only minor points were left. SPEC-079 T010 converged on the same day. It is not a human review.

## Phase P1 — instrument and package, no measured session

- [ ] T002 (REQ-003 / SC-003, REQ-005 / SC-005, REQ-009 / SC-009, REQ-010 / SC-010): Build the driver in a change of its own: session ledger, isolated profiles, preflight, stop rules, the five checks around the unchanged scorer (section 4), the reading of the raw streams, the reading of the scripts of Codex, the rule for shell commands, the comparison with the record of the host and the kept diagnostic output included, the check between sessions (section 8) with its tests, and the package check (section 3).
  Dependencies: T001. Files: `scripts/beta_measurement.py`, `tests/test_beta_measurement.py`.
  Verification: procedure_003, procedure_005, procedure_009, procedure_010, with synthetic streams and fake hosts. Obtained: none.
- [ ] T003 (REQ-006 / SC-006, REQ-011 / SC-011): Write the protocol and the brief of the author; an independent agent reviews both. Neither has a prompt of the set.
  Dependencies: T001. Files: `measurement-protocol.md`, `author-brief.md`.
  Verification: procedure_006, procedure_011. Obtained: none.
- [ ] T004 (REQ-002 / SC-002, REQ-011 / SC-011): Four agents make the set: author, reference writer, reader, reviewer (section 7). The package stays outside the repository; its hash, its readers and the result of the package check are recorded.
  Dependencies: T002, T003. Files: `evidence/c1-package-check.json`.
  Verification: procedure_002, procedure_011. Obtained: none.
- [ ] T005 (REQ-007 / SC-007, REQ-012 / SC-012): After the owner has signed in, and without a session, fix the route, the version, the model id and the settings of each host, the denied tools that call other tools, the two forms of Codex with the namespace that `codex debug prompt-input` shows, and the session file of Claude Code left on included, the prompt of the route trials, the record of each host that serves as count, the places that the check between sessions looks at and the order of the sessions; then the first freeze record, before the candidate is fixed, and the record of the published candidate with its package check.
  Dependencies: T003, T004. Files: `evidence/c1-freeze-1.json`, `evidence/c1-candidate.json`.
  Verification: procedure_002, procedure_007, procedure_012. Obtained: none.
- [ ] T006 (REQ-007 / SC-007, REQ-012 / SC-012): Authorize the route trials with their own dated entry (section 5) and run them, at most three for each host and all published; their prompt asks for a tool that does not exist, and the record of the host must show such a request if a trial has one, and in every case the same `analyze-work` calls and shell commands as the stream (section 4); then the second freeze record, which adds only the closed lists with the kind of each tool, the hosts that need the count, the hosts without such a request and the evidence used instead, and the form of Codex that holds.
  Dependencies: T005. Files: `evidence/c1-trials-authorization.md`, `evidence/c1-route-trials.json`, `evidence/c1-freeze-2.json`.
  Verification: procedure_007, procedure_012. Obtained: none.

## Phase P2 — measurement

- [ ] T007 (REQ-007 / SC-007, REQ-009 / SC-009): Authorize cycle 1 with its own dated entry (section 5) and run it: three preflights, then 30 measured sessions for each host, under the stop rules of the route record.
  Dependencies: T006. Files: `evidence/c1-authorization.md`, `evidence/c1-runs.json`.
  Verification: procedure_007, procedure_009. Obtained: none.
- [ ] T008 (REQ-004 / SC-004, REQ-005 / SC-005, REQ-006 / SC-006, REQ-010 / SC-010): Score cycle 1 after its last session and publish it whole, with the package, whatever the result.
  Dependencies: T007. Files: `evidence/c1-report.json`, `docs/tooling/NATIVE_PLUGINS.md`.
  Verification: procedure_004, procedure_005, procedure_006, procedure_010. Obtained: none.
- [ ] T009 (REQ-006 / SC-006, REQ-007 / SC-007): If cycle 1 did not meet the threshold, record if a second cycle is made. It needs a merged product change, a new set by a new author and a new candidate, and repeats T003 to T008 with `c2` files, without route trials. There is no third cycle.
  Dependencies: T008. Files: `evidence/c2-decision.md`.
  Verification: procedure_006, procedure_007. Obtained: none.
