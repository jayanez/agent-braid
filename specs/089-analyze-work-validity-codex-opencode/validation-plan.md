# SPEC-089: Validation plan

Status: draft, amended on 2026-12-29 with the [T001 record](evidence/t001-owner-decisions.md). No procedure has obtained evidence. The run of
the scorer on synthetic data in that record supports a decision and is not a result of a procedure. Passing checks do not measure any host and are
not approval.

| Procedure | Scenario | Method | Pass | Negative control / failure |
|---|---|---|---|---|
| procedure_001 | SC-001 | compare the dates of the T001 record, its review and the first prompt | record and review earlier; the review says not refuted | a prompt dated before the review |
| procedure_002 | SC-002 | run the package check of the T001 record on the frozen set, all earlier sets and the candidate build | the six checks pass | a prompt taken from an earlier set, a wrong reference and a constant answer are each refused |
| procedure_003 | SC-003 | list the paths of both change sets, hash the scorer, and compare driver and scorer on synthetic results | no tool, skill, guidance or scorer file; same hash; no `meets` of the driver without one of the scorer | an edited scorer is refused before a session |
| procedure_004 | SC-004 | trace each reported claim to a recorded host, model, build and set | every claim traced | a claim about an unmeasured cell |
| procedure_005 | SC-005 | produce a report with a host that cannot run | the host is `unobserved` with its reason | the host dropped or filled in |
| procedure_006 | SC-006 | produce the reports of a missed cycle and of one that ended early | every item of the list; the words missed and inconclusive; specification complete | a report without the void sessions or the missed prompts is refused |
| procedure_007 | SC-007 | inspect run records, ledger and outputs | authorization, route and ledger cited; at most two cycles; `executionAuthorization` false | a run without a cited authorization; an API route for Claude Code; a third cycle |
| procedure_008 | SC-008 | check the state of SPEC-079 T010 at the first prompt, and the imports and commands of the driver | SPEC-079 T010 converged; no run through the Lightning runner | a prompt written before SPEC-079 T010; a driver that starts `lightning run` |
| procedure_009 | SC-009 | compute the verdict with one host at 29 sessions and with one host absent | never `meets` | 30 sessions on each host, all valid, give `meets` |
| procedure_010 | SC-010 | compute the verdict on the three synthetic cases of the scenario, on a retry after a host error, and on two calls sent together | a miss in each case; no retry credited in the last two | the same results without the fault give `meets` |
| procedure_011 | SC-011 | inspect the fixed sentence, the forbidden words, the mix and the list of readers | as the T001 record says; four different agents | a prompt with a forbidden word, and one agent in two roles, are refused |
| procedure_012 | SC-012 | compare the three freeze records, the commits, the route trials and the first event of the cycle | each record earlier than what it must precede; nothing changed; one model id for each host; no prompt in an earlier commit | one changed byte, a missing model id or a later record stops the cycle |
