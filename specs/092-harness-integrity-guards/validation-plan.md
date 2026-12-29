# SPEC-092: Validation plan

Status: draft; no procedure has obtained evidence. Each procedure records the
candidate commit, input hashes, command, exit, outcome and limits. Passing checks are
not qualification, activation, safety or utility.

**Status line 2026-12-29:** the paragraph above describes the first draft. Records exist for the 17 procedures, with their outcomes
and limits, in the [evidence index](evidence/evidence-index-20261223.md).

| Procedure | Scenario | Method | Pass | Negative control / failure |
|---|---|---|---|---|
| procedure_001 | SC-001 | owner review record (T001) | OD-1 to OD-5 decided or deferred | review read as approval of unwritten code |
| procedure_002 | SC-002 | unit tests on the three SC-002 searches (a), (b), (c) | (a) `inconclusive`/`no-scored-candidate`, `proposerFailed` 3; (b) `keep-base`/`no-candidate-beats-base`, 1; (c) `keep-base`/`no-valid-candidate`, 0 | revert the U1 rule and (a) reads `keep-base` |
| procedure_003 | SC-003 | unit tests on retry context | only the reason code and in-surface hashes; result format v0.2 | free text or off-surface path leaks into the context |
| procedure_004 | SC-004 | provenance record + Spec Kit validation | every fix in range has a disposition | a fix without disposition |
| procedure_005 | SC-005 | unit tests on `attempt_env` and `AttemptEnvRegistry` | four variables distinct and inside each attempt; `CODEX_HOME` kept | nested, shared or symlinked attempt accepted |
| procedure_006 | SC-006 | labelled synthetic event set | every protected edit and deny-list command denied; ordinary events allowed | remove one rule and a test fails |
| procedure_007 | SC-007 | texts per hidden class, RTL and emoji texts | each reported at its code-point index; RTL and emoji clean with advisory findings | drop one class and a test fails |
| procedure_008 | SC-008 | session event sequences + registered trial | first unsupported mutation denied; trial accuracy recorded | trial run before registration hash |
| procedure_009 | SC-009 | final-turn fixtures | question, missing report and missing evidence denied once per `turn_id`; others allowed | denies with `stop_hook_active` true or twice per `turn_id` |
| procedure_010 | SC-010 | pinned corpus | recorded counts reproduced byte-identically; near-tie abstains | margin check removed and near-tie admitted |
| procedure_011 | SC-011 | usage sequences | each threshold once; entry quarantined | fires below threshold or twice |
| procedure_012 | SC-012 | synthetic config trees | each finding class reported; changed hook = drift | symlink followed or clean tree flagged |
| procedure_013 | SC-013 | shipped skills + planted skill | planted ungated publish line fails | planted skill passes |
| procedure_014 | SC-014 | boundary test | the 9 SPEC-065 and MDRV-04 file hashes and plugin hooks unchanged; C6 admission `blocked` | any authorization claim |
| procedure_015 | SC-015 | import scan + THIRD_PARTY.md check | stdlib only; MIT sources named with commit | non-stdlib import |
| procedure_016 | SC-016 | secret-like token fixtures | token bytes and their SHA-256 absent from all outputs | token or its hash in a finding |
| procedure_017 | SC-017 | integration test + per-guard mutation controls | each removed guard detected; report lists gaps | a survivor not reported |
