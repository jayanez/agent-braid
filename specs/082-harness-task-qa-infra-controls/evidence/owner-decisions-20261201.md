# SPEC-082: owner decisions on the T006 proposal (2026-12-01)

The owner answered two questions from the T006 decision packet
(`t006-proposal-20261201.md`) in the orchestrator session on 2026-12-01. The answer
labels are quoted verbatim. This record authorizes no freeze, no run and no execution
(`executionAuthorization` false); the owner still freezes the T006 assignment.

| Question | Answer (verbatim label) | What it means |
|---|---|---|
| 1. Which partition option for the first batch? | "B ahora y C después (Recomendado)" | B now: a dated owner amendment of REQ-004 keeps the bridge candidate (the one touching spec features 047, 051, 052, 053, 057, 058, 059, 065, 066, 067) as its own lineage, which meets 40/40/20 within 10 points for the owner's freeze. C later: a proposal to widen the inventory selection rule for the next batch, the only path to SPEC-083's 20 private `qa-passed` tasks (`selection-rule-v0.3-proposal-20261201.md`). |
| 2. How to handle identification of private tasks by elimination? | "Fuente fuera del inventario (Recomendado)" | The public inventory lets anyone deduce the private-holdout identities as the remaining candidates. Private tasks of future batches come from a source that never appears in the public inventory. For this first batch, the private-holdout split is private in content only, not in identity. |

## How the answers were applied

- REQ-004 in `spec.md` carries the dated amendment with a measurable criterion: the
  candidate has no shared-PR or unresolved edge and, once removed, its shared-spec
  neighbours lie in two or more lineages. All its edges are recorded but not merged.
  At most one candidate per batch may meet it; more than one refuses. The
  `assurance.json` mirror text of REQ-004 matches.
- The criterion was checked against the first batch: exactly one candidate meets it,
  the one named above. Its edges are 16 shared-spec and 7 shared-fixture edges. The
  fixture edges join it to a single family; treating it as its own lineage, as the
  answer says, separates those too, and the record states so rather than hiding it.
- `scripts/har_corpus_partition.py` applies the amendment; the dry-run counts are in
  `t006-proposal-20261201.md`. Nothing was frozen and `corpus/manifest.json` was not
  written.
- Plan, tasks (T006) and validation plan (procedure_004) state the amendment and the
  first batch's privacy limit.

## Limits

- The owner decides as owner, not as an independent reviewer.
- Answer 2 is a scope limit for batch one, not a fix: an optimizer that reads the
  repository can identify which first-batch candidates are private once a public
  manifest lists the others. Their task bytes still stay out of the public tree
  (REQ-005); SPEC-083 results on batch one must not claim identity-blind holdout.
- The amendment is for one candidate. A future batch with two or more candidates
  meeting the criterion refuses and needs a new owner decision.
