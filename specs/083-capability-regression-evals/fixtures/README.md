# SPEC-083 T004 fixtures

Expected values for the regression protocol
[contract](../contracts/regression-protocol.md), one JSON file per case. Inputs are
per-task counts for each arm: `pass`, `fail`, `missing` (SPEC-082 `not-attempted`)
and `infra` (infrastructure-error trials). `trialsPerArm` is the registered count;
a `null` arm means the task has no trials in that arm. T005 tests expand the counts
into SPEC-082 trial records.

Decimals use 12 places: Δ, errors and q are rounded to nearest, lower bounds down and
upper bounds up (contract §4.7). Tests compare within 10⁻⁶ and compare regions exactly.

| File | Scenario | Expected |
|---|---|---|
| f01-tie-floor | SC-005 | 20-task 5/5 tie, floor bound −0.067586264917, `noninferior` |
| f02-noninferior-with-regressions | SC-006 | `noninferior` with one hard and one soft flag; soft flag not confirmed on 15 trials; verdict unchanged by confirmation |
| f03-inferior | SC-006 | `inferior` |
| f04-inconclusive | SC-006 | `inconclusive` |
| f05-invalid-one-arm-task | SC-004, SC-006 | `invalid` (`one-arm-task`) |
| f06-blocked | SC-006 | `blocked` on tie data |
| f07-trial-level-control | SC-005 | trial-level bound would pass; clustered bound gives `inconclusive` |
| f08-sensitivity-not-computable | SC-005 | one lineage: `inconclusive` |
| f09-sensitivity-disagrees | SC-005 | primary and bootstrap `noninferior`, lineage `inconclusive`: `inconclusive` |
| f10-missing-outcomes | SC-009 | worst-case primary with complete-case and best-case bounds |
| f11-infra-below-threshold | SC-008 | 5 % candidate infrastructure errors, not counted as failures |
| f12-infra-over-threshold | SC-008 | 11 %: `invalid` |
| f13-task-lost-all-trials | SC-008 | one task loses all 5 candidate trials at a 5 % arm rate: `invalid` |
| f14-19-informative | SC-010 | `descriptive-only` |
| f15-four-trials-on-one-task | SC-010 | `descriptive-only` |
| f16-baseline-all-zero | SC-010 | `descriptive-only` |
| f17-quota-stop | SC-011 | `inconclusive` with the stop cause |
| f18-interim-refusal | SC-011 | refused `interim-analysis` |
| f19-pass-at-k | SC-007 | pass@k and pass^k for n = 5, every c and k; k = 6 refused |
| f20-ledger-sixth-use | SC-004 | sixth use refuses `ledger-exhausted`; use after a leak refuses `ledger-leak` |
| f21-stale-acknowledgement | SC-006 | refused `stale-acknowledgement` |
| f22-superiority-claim | SC-012 | refused `superiority-below-d3` at 4 lineages |
| f23-pcg64-seed0 | SC-005 | first five `pcg64-v0.1` outputs for seed 0 |
| f24-near-threshold | SC-005 | primary lower bound −0.099991519107, just above −δ |
| f25-rounding-at-threshold | SC-005 | region checks on bounds within 10⁻¹² of −δ: outward rounding decides |

Method: the expected values come from a reference calculator written for this task
from the contract, independent of the module
([`evidence/t004/ref083.py`](../evidence/t004/ref083.py), run by
[`evidence/t004/gen083.py`](../evidence/t004/gen083.py)). The 20-task tie and f02's
counts, drops and confirmation statuses were also checked by hand.
