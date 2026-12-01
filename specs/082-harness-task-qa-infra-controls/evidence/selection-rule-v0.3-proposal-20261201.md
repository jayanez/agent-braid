# SPEC-082: selection rule v0.3 proposal (2026-12-01)

Status: **proposal only.** The frozen rule `braid-harness-selection-rule/v0.2`
(`corpus/selection-rule.md`, sha256 `c1da4a53…`) and `corpus/inventory.json` are
unchanged. Adopting any part of this needs an owner decision, a new rule version with
a new hash frozen before any task record of the next batch, and a fresh T005 and T006
run. This record holds counts only: no task title or content.

Why: the owner chose option C for the next batch (`owner-decisions-20261201.md`,
answer 1). The first batch gives at most 7 private tasks in 5 lineages; SPEC-083 needs
20 private `qa-passed` tasks.

## Where the first batch's exclusions stand

Of 736 inspected pull requests, 37 are candidates. The two exclusions this proposal
looks at:

| Exclusion | Count | Measured from the existing inventory (read-only Git, static steps only) |
|---|---|---|
| `not-fix-type` (step 2) | 674 | Re-checked with the static steps 3–6 as if the subject were `fix`: 325 have no `tests/` change, 50 have no code change, **299 pass every static step** (none is `no-test-module` or `network-test`). By conventional type: `feat` 240, `docs` 18, `test` 7, `release` 4, `chore` 2, `refactor` 2, `ci` 2, `evidence` 1, non-conventional subject 23. |
| `no-counted-failure` (step 13) | 12 | All 12 reached the runs; their pre-fix failures are only in non-counted classes (for example `collection-setup`). |

The dynamic steps (8–14) were not run for the 299, so how many would fail before and
pass at the merge commit is **not measured**. For calibration only: of the fix-type
pull requests that reached the runs, 37 of 51 qualified; that rate does not transfer
to feature pull requests (see the risks).

## Proposed changes

1. **Admit `feat` as a second origin kind, not as `repair`.** A `feat` pull request
   that passes steps 3–14 becomes a candidate with stratum to be decided by the owner
   (proposed: a new stratum, for example `feature`, kept apart from `repair` because
   its pre-fix failure is usually a missing symbol, not a regression). Upper bound of
   new candidates: 240. Strata are never pooled (OD-2), so this widens the corpus
   without changing what a `repair` task means.
2. **Keep `docs`, `test`, `chore`, `ci`, `release`, `evidence` and non-conventional
   subjects excluded** unless the owner names one: they rarely change code under a
   failing test, and 18 + 7 + 2 + 2 + 4 + 1 + 23 = 57 static passes would mostly be
   bookkeeping changes. `refactor` (2) stays excluded: a refactor should not change a
   test outcome.
3. **Leave `no-counted-failure` as is.** Counting `collection-setup` would admit tests
   whose only pre-fix failure is the test's own setup, which REQ-003 rules out. The 12
   are not a safe source of new candidates.
4. **Record per-pull-request lineage inputs for every static pass**, so the T006
   lineage graph of the next batch is known before any run.

## Private tasks from a source outside the public inventory (answer 2)

The public inventory lists every candidate, so any private split drawn from it is
identifiable by elimination. For the next batch:

- The v0.3 rule and its hash are public. The inventory it produces is split before
  publication: the public `inventory.json` lists only pull requests that may become
  `discovery` or `holdout`; the private-holdout candidates are inventoried into the
  private store (OD-3, T007) and appear in public only as salted commitments and
  counts (REQ-005).
- Which candidates go private is decided by a seeded, lineage-level draw recorded in
  the private store before the public inventory is written, so the public record
  cannot be used to reconstruct the private set from what is missing.
- A residual limit stays: anyone with the repository's Git history can rerun the
  public rule and see which pull requests are absent from the public inventory. A
  source that never appears in the public history (for example tasks authored or kept
  outside this repository, or from another repository) is needed for identity-blind
  private tasks; that source is an owner decision this proposal does not make.

## Expected yield and risks

- Upper bound of new candidates: 240 (`feat`) if every static pass qualified, which
  is not expected. The measured part is only the static filter.
- Feature pull requests touch spec features heavily, so the shared-spec edges of
  REQ-004 will merge many of them into large lineages. Lineage count, not task count,
  limits the private split; the next T006 dry run measures it.
- A bridge like the first batch's can recur. The REQ-004 amendment covers one per
  batch; more than one refuses and returns to the owner.
- Nothing here reaches SPEC-083's 20 by itself: 20 private `qa-passed` tasks need
  enough separate lineages after QA, which only the next inventory and dry run show.
