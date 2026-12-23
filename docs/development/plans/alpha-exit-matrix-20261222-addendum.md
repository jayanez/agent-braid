<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Alpha exit matrix: addendum

Append-only list of items found after the freeze, as section 1, item 3 of the
[matrix](alpha-exit-matrix-20261222.md) asks. The matrix is not edited. This file can add items or tighten a row; it cannot
remove or relax anything. New entries go at the end, with their date.

Prepared by a model agent (Claude Opus 5.6) under the owner's [delegation of 2026-12-22](har-owner-delegation-20261222.md). It is
a draft like the matrix, binding only on founder adoption. It approves nothing and declares nothing; `executionAuthorization`
stays false.

## 2026-12-23

Line numbers are those of the pull request that adds this entry. These items were written after the
[evaluation of 2026-12-23](alpha-exit-evaluation-20261223.md) and change none of its results: AXM-02 and AXM-13 were already
"not met", and AXM-09 "not evaluable".

### Contradictions, added to section 4.1 (AXM-02)

48. **Milestones HAR.3 and HAR.4 (resolved the same day).** `docs/STATUS.md:76`, `docs/STATUS.md:90`, `docs/STATUS.md:302` and
    `docs/STATUS.md:303` say closed. GitHub still showed both open at 2026-12-23T09:04Z. Resolved by #2033 and #2035 and their GitHub
    operations: #37 closed at 13:53Z and #23 at 14:54Z.
49. **SPEC-079 T008.** `docs/STATUS.md:310` lists T008 as open and gives no result. `specs/079-kind-choice-tool-fix/tasks.md`
    has it ticked, with 17 of 100 prompts against a gate of 88.
50. **SPEC-066 go packet.** `docs/STATUS.md:428` says "not live (owner go packet 2026-11-30)". That date is past and no outcome
    is given.
51. **Milestone line of seven specs.** Line 3 of the `spec.md` of SPEC-050, SPEC-080 and SPEC-082 to SPEC-086 names HAR.3 or HAR.4.
    The tracking file places them in Deferred.
52. **SPEC-080 packaging.** `specs/080-harness-skill-every-host/spec.md:9` says that nothing is packaged for release.
    `scripts/build_native_plugin.py:78` puts the `harness` skill in the default build, as `docs/STATUS.md:126` says.
53. **ADR 0045 in the architecture.** `ARCHITECTURE.md:21` says that ADR 0045 is Proposed and that nothing is implemented. The ADR
    is Accepted since 2026-11-30, and SPEC-080 has code. The file is an assurance authority: an edit moves the hash that the records
    of other specs hold.
54. **Validation plans.** The status lines at the top of `validation-plan.md` in SPEC-067, SPEC-085, SPEC-086 and SPEC-092 say that
    few or no procedures have evidence. The evidence indexes of 2026-12-23 and the task records say otherwise. The SPEC-067 file falls
    under owner decision 11 of 2026-12-13.
55. **SPEC-067 risks and limits.** `specs/067-assurance-profiles/spec.md` lines 348, 349, 361 and 368 also treat T012 and T013 as open.
    This extends item 14, with the same owner decision.
56. **Activation status in the CLI.** `agent_braid/harness_cli.py:82` still awaits the SPEC-049 T007 decisions. T007 was a no-go on
    2026-11-22. The file is an input of the SPEC-080 CLI source digest.

### Validation wording, added to AXM-09

57. **SPEC-045.** `specs/045-local-forecasting-capabilities/delivery-readiness.md:27` uses the words "independently validated" for a cost
    candidate. No identified external reviewer was looked for. It counts against the threshold of 0 uses until a reading shows
    that it does not.

### Dated obligations, added to section 4.5 (AXM-13)

| Id | Date | Obligation | Decided by | Recorded state |
|---|---|---|---|---|
| O8 | 2027-04-25 | SPEC-084 T004, read the provider terms again; a check only, and no date implies permission (`parked_reviews` in `docs/development/github-tracking.json`; S084-4 in the SPEC-084 record) | an agent reads; only the owner can reopen | pending |
