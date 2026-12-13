# SPEC-092: Validation plan

Status: draft; no procedure has obtained evidence. Each procedure records the
candidate commit, input hashes, command, exit, outcome and limits. Passing checks are
not qualification, activation, safety or utility.

| Procedure | Scenario | Method | Pass | Negative control / failure |
|---|---|---|---|---|
| procedure_001 | SC-001 | owner review record (T001) | OD-1 to OD-4 decided or deferred | review read as approval of unwritten code |
| procedure_002 | SC-002 | unit tests: all-failed, partly failed, empty rounds | all-failed is `inconclusive`/`proposer-unavailable` | revert the U1 branch and the all-failed test fails |
| procedure_003 | SC-003 | unit tests on retry context | only fixed reason and in-surface hashes; policy hash changed | free text or off-surface path leaks into the context |
| procedure_004 | SC-004 | provenance record + Spec Kit validation | every fix in range has a disposition | a fix without disposition |
| procedure_005 | SC-005 | unit tests on two attempts' environments | four variables distinct and inside each attempt | injected shared value accepted |
| procedure_006 | SC-006 | labelled synthetic event set | every protected edit and deny-list command denied; ordinary events allowed | remove one rule and a test fails |
| procedure_007 | SC-007 | texts per hidden class | each reported at its offset; ordinary text clean | drop one class and a test fails |
| procedure_008 | SC-008 | session event sequences + registered trial | first unsupported mutation denied; trial accuracy recorded | trial run before registration hash |
| procedure_009 | SC-009 | final-turn fixtures | only the trailing chat question blocks; loop guard holds | blocks with `stop_hook_active` true |
| procedure_010 | SC-010 | pinned corpus | recorded counts reproduced byte-identically; near-tie abstains | margin check removed and near-tie admitted |
| procedure_011 | SC-011 | usage sequences | each threshold once; entry quarantined | fires below threshold or twice |
| procedure_012 | SC-012 | synthetic config trees | each finding class reported; changed hook = drift | symlink followed or clean tree flagged |
| procedure_013 | SC-013 | shipped skills + planted skill | planted ungated publish line fails | planted skill passes |
| procedure_014 | SC-014 | boundary test | SPEC-065 hashes and plugin hooks unchanged; admission `blocked` | any authorization claim |
| procedure_015 | SC-015 | import scan + THIRD_PARTY.md check | stdlib only; MIT sources named with commit | non-stdlib import |
| procedure_016 | SC-016 | secret-like token fixtures | token bytes absent from all outputs | token echoed in a finding |
| procedure_017 | SC-017 | integration test + per-guard mutation controls | each removed guard detected; report lists gaps | a survivor not reported |
