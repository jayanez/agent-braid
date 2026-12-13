# SPEC-092 T001: owner review (2026-12-13)

The owner answered in the orchestrator session on 2026-12-13, after reading the draft
spec, plan, research and tasks. Answer labels are quoted verbatim. This record
authorizes code for T002 to T012 within this spec; it authorizes no native run, hook
wiring, activation, qualification or promotion (`executionAuthorization` false).

| Decision | Question | Answer (verbatim label) |
|---|---|---|
| OD-1 | Approve the selected set U1–U4, G1–G8 and the deferred and skipped lists in research.md? | "Approve as written (Recommended)" |
| OD-2 | Accept the U1 behaviour change: an all-failed round decides `inconclusive` (`proposer-unavailable`) instead of `keep-base`; earlier records are not re-derived? | "Accept (Recommended)" |
| OD-3 | Accept the provisional bounds and deny lists in `contracts/interface.md`? | "Accept provisional (Recommended)" |
| OD-4 | After this spec, may the guards be proposed for native qualification under SPEC-065, or stay laboratory-only? | "Laboratory-only for now (Recommended)" |

Disposition: spec approved as written for implementation. The same session earlier
recorded the owner's answers on how to run the work: a new spec with implementation
after this review ("Spec + implement (Recommended)"), Sonnet implementers in parallel
worktrees ("Parallel in worktrees (Recommended)") and one pull request per spec
("One PR per spec (Recommended)"). The owner also asked that every verification run on
this repository or on synthetic data, never by hand on the owner's side.

Limits: the owner decides as owner, not as an independent reviewer. The review
covers the text at the time of the answers; the later refinement on the same day
(OD bullets in the convention format, wording fixes from the reference check and
SpecTorque 0.4.0) changed no requirement meaning; the later review revisions did, and
are covered by the OD-5 addendum below.

## Addendum: OD-5 (same day)

An adversarial and counterfactual review of the draft (S92-001 to S92-022, triaged in
`review/refinement-20261213.md`) found four blockers. The requirements were revised
and the protected-path, deny, hidden-class and fact lists were written out in
`contracts/interface.md`. The owner was asked to confirm the revised requirements and
lists, which OD-3 had approved before they were enumerated.

| Decision | Answer (verbatim label) |
|---|---|
| OD-5 | "Confirm (Recommended)" |

Implementation of T002 to T012 proceeds on the revised text (contract draft v0.2).
