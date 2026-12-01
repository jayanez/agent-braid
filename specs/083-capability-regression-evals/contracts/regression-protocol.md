# SPEC-083 contract: regression protocol v0.1

Status: contract for the offline implementation (T005, T006). It fixes record
formats, arithmetic and the decision table for [spec.md](../spec.md) REQ-002 to
REQ-012 under OD-1 to OD-6. It registers, runs and promotes nothing;
`executionAuthorization` is `false` in every record. Where the spec leaves a detail
open, this contract names its choice as a **contract choice**; a choice never changes
a value the spec or an owner decision fixes.

## 1. Record formats

| Format | Role |
|---|---|
| `braid-harness-regression-registration/v0.1` | Sealed pre-registration (REQ-003) |
| `braid-harness-regression-ledger-entry/v0.1` | One line of the append-only use ledger (REQ-004) |
| `braid-harness-regression-report/v0.1` | Report: class, verdict or `descriptive-only`, estimates, tables, regression summary |
| `braid-harness-regression-acknowledgement/v0.1` | Owner acknowledgement read by SPEC-085 (REQ-006) |

Trial inputs are SPEC-082 `braid-harness-trial-record/v0.1` records, validated with
`agent_braid.harness_trials.validate_trial`. One job is one arm.

**Canonical hash.** `canonical(x)` is `json.dumps(x, sort_keys=True,
separators=(",", ":"), ensure_ascii=False)` encoded as UTF-8; `hash(x)` is the
lowercase hex SHA-256 of `canonical(x)`. Numbers in hashed records are integers or
strings; rates and bounds are written as decimal strings with 12 digits after the
point (§4.7), so hashes do not depend on float printing.

## 2. Registration (REQ-003)

Every field is required; an unknown field is refused.

| Field | Content |
|---|---|
| `format` | `braid-harness-regression-registration/v0.1` |
| `class` | `regression` (a capability report is never registered; REQ-002) |
| `registrationId` | id |
| `baselineSha256`, `candidateSha256` | Harness variant hashes; must differ |
| `corpusManifestSha256` | SPEC-082 corpus manifest hash |
| `split` | `private-holdout` (the only gate split; REQ-004) |
| `splitManifestSha256` | Manifest hash of that private split; binds the ledger |
| `tasks` | List of `{taskRef, lineage, trialsPerArm}`; `taskRef` as in SPEC-082 (`taskId` or `privateCommitment`), each a member of the split manifest; `trialsPerArm` an integer ≥ 1, the same for both arms (≥ 5 on every task for a verdict, REQ-010); no duplicate |
| `taskListSha256` | `hash(tasks)` |
| `margin` | `"0.10"` (OD-1) |
| `alpha` | `"0.05"` one-sided (OD-1) |
| `estimand` | `mean-task-difference-v0.1` (§4.2) |
| `uncertaintyMethod` | `task-clustered-t-with-jeffreys-floor-v0.1` (§4.3) |
| `clusterLevel` | `task` |
| `sensitivity` | `{"bootstrap": {"resamples": 10000, "generator": "pcg64-v0.1", "seed": <integer 0 ≤ s < 2^128>}, "lineage": "lineage-mean-t-v0.1"}` |
| `confirmationRule` | `{"maxTasks": 5, "extraTrialsPerArm": 10, "dropThreshold": "0.4"}` |
| `missingOutcomeRule` | `worst-case-primary-v0.1` (§4.5) |
| `infrastructure` | `{"maxArmRate": "0.10", "maxArmDifference": "0.05", "maxReruns": 2}` (OD-4) |
| `pinnedProfileSha256` | `hash` of the SPEC-082 `requested` configuration both arms must use |
| `stoppingRules` | Non-empty subset of `d6-condition`, `quota-cap`, `infrastructure-threshold` |
| `reportedK` | Non-empty ascending list of integers, each 1 ≤ k ≤ the smallest `trialsPerArm` |
| `powerAssumption` | `{"taskDifferenceSd": "<decimal>", "margin", "alpha", "tasks": T}` (REQ-010) |
| `sealedAt` | RFC 3339 UTC timestamp |
| `executionAuthorization` | `false` |
| `sealSha256` | `hash` of the record without `sealSha256` |

Refusals name the field as a JSON Pointer: a missing or unknown field; a value other
than the fixed ones above; `taskListSha256` or `sealSha256` not matching (a field
changed after sealing); `reportedK` with k above the smallest `trialsPerArm` (SC-007); a `taskRef` that is not a member of the split manifest bound by `splitManifestSha256` (`/tasks/<i>/taskRef`); and, once
trials exist, `sealedAt` not strictly before the earliest attempt `startedAt` of any
trial in either arm (`/sealedAt`). Any change needs a new registration.

## 3. Use ledger (REQ-004, OD-5)

The ledger is a JSON-lines file kept with the private split (SPEC-082 REQ-005).
Each entry:

`{format, splitManifestSha256, sequence, kind, registrationSha256 | null,
recordedAt, previousEntrySha256 | null}`

`kind` is `use` (one per sealed registration, with its `sealSha256`),
`suspected-leak` or `refresh` (owner only, `registrationSha256` null). `sequence`
starts at 1 and `previousEntrySha256` chains each entry to `hash` of the one before;
a gap, reorder or broken chain refuses the ledger. A `refresh` entry closes the
chain; the refreshed split has a new manifest hash and a new chain.

Sealing against a split refuses (`ledger-exhausted`) when its chain already shows 5
`use` entries, and (`ledger-leak`) when it shows a `suspected-leak` or `refresh`
entry. A use counts whether its run completes, stops or is invalid. A registration
whose `use` entry is absent from the ledger is `invalid` (`unledgered-use`).

## 4. Analysis

### 4.1 Pairing and validity (REQ-004, REQ-008)

The baseline and candidate jobs are paired against the registration. The report is
`invalid`, with every cause listed (contract choice: all causes, sorted), when:

| Cause | Condition |
|---|---|
| `one-arm-task` | A registered task has trials in one arm only |
| `trial-count-mismatch` | A task's executed trial count in an arm differs from its registered `trialsPerArm` |
| `unregistered-task` | A trial names a task outside `tasks` |
| `not-holdout` | A registered or trial `taskRef` is not a member of the split manifest bound by `splitManifestSha256` |
| `profile-mismatch` | A trial's `requested` configuration hash differs from `pinnedProfileSha256` |
| `run-id-reuse` | A run id appears twice across both arms (SPEC-082 REQ-011) |
| `infra-arm-rate` | An arm's infrastructure-error trials over its registered trials exceeds 0.10 |
| `infra-arm-difference` | The two arm rates differ by more than 0.05 |
| `task-without-valid-trial` | A task has no valid trial (§4.5) in either arm, whatever the rates |
| `unledgered-use` | §3 |

Infrastructure accounting follows SPEC-082 REQ-009 and OD-5: the unit is the
registered trial, an infrastructure error only when every attempt is one; rates are
exact fractions; reruns beyond `maxReruns` are refused by the trial validator.

### 4.2 Estimand (REQ-005, REQ-010)

For task i and arm a, `v` is the number of valid trials and `c` the successes after
the primary missing-outcome rule (§4.5); the rate is `r = c / v`. The task difference
is `dᵢ = rᶜᵢ − rᵇᵢ`.

A task is **informative** when its baseline has at least one observed `pass`
(before any imputation: a missing baseline trial never makes a task informative,
REQ-010). The analysis set is the T informative tasks (contract choice, reading
REQ-005's T and REQ-010 together: a task with the baseline at 0/n cannot show a
regression and would bias Δ upward). Non-informative tasks are listed in the report
with their counts and take no part in Δ, bounds, sensitivity or the summary.

`Δ = (1/T) Σ dᵢ` over the analysis set, computed exactly with `fractions.Fraction`.

### 4.3 Primary bound

- Task-clustered error: `SE_task = s / √T`, `s` the sample standard deviation of the
  dᵢ (divisor T − 1).
- Binomial floor, Jeffreys-smoothed `p̃ = (c + ½)/(v + 1)` per task and arm:
  `SE_floor = (1/T) · √Σᵢ [p̃ᶜᵢ(1 − p̃ᶜᵢ)/vᶜᵢ + p̃ᵇᵢ(1 − p̃ᵇᵢ)/vᵇᵢ]`.
- `SE = max(SE_task, SE_floor)`; trial-level errors are never computed.
- `q = t_{1−α, T−1}`, the (1 − α) quantile of Student's t on T − 1 degrees of freedom.
- Lower bound `L = Δ − q·SE`; upper bound `U = Δ + q·SE` (both one-sided at level
  1 − α).

Worked value: 20 tasks, 5/5 in both arms: p̃ = 11/12, each task term =
2·(11/12)(1/12)/5 = 11/360, `SE_floor = √(20·11/360)/20 = 0.039086798`,
`SE_task = 0`, q = 1.729132812, `L = −0.067586265` (SC-005 "about −0.07").

### 4.4 Sensitivity checks (REQ-005, OD-2, OD-3)

**Bootstrap.** B = 10 000 resamples. Each resample draws T task indices uniformly
with replacement and computes Δ* (mean of the drawn dᵢ). Sorted ascending, the lower
bound is the order statistic at 1-based rank ⌈αB⌉ = 500 and the upper bound the one at
rank ⌈(1 − α)B⌉ = 9 500 (percentile method, contract choice of rank).

Generator `pcg64-v0.1` (contract choice, so the module needs no third-party
library): PCG XSL-RR 128/64 with multiplier
`0x2360ed051fc65da44385df649fccf645`, increment `0xda3e39cb94b95bdb4f9b1d2b2f6c0a13`
(odd), state = `seed` mod 2¹²⁸ advanced once before the first output; each step
`state = (state·mult + inc) mod 2¹²⁸`, output
`rotr64((state >> 64) ^ (state mod 2⁶⁴), state >> 122)`. An index in [0, T) is drawn
by rejection: draw `x`; accept `x mod T` when `x < 2⁶⁴ − (2⁶⁴ mod T)`. Draws are made
resample by resample, index by index. The fixtures pin the first outputs for seed 0.

**Lineage clustering.** Average the dᵢ of the analysis set within each SPEC-082
lineage; take the L lineage means with equal weight; `Δ_lin` is their mean, the error
is their sample standard deviation over √L, and the bounds use `t_{1−α, L−1}`. No
floor applies. With L < 2 the check is not computable.

Each check gets its own verdict by §5 step 6. If either sensitivity verdict differs
from the primary verdict in any way, or a check is not computable, the verdict is
`inconclusive` (cause `sensitivity-disagrees` or `sensitivity-not-computable`).

### 4.5 Outcomes and missing values (REQ-008, REQ-009)

Trial outcomes per SPEC-082: `pass` (success), `fail` (failure), `infra-error`
(neither; excluded from v), `not-attempted` (missing). Missing outcomes (ungraded,
not attempted, interrupted) arrive as `not-attempted`. Valid trials are `pass`,
`fail` and missing ones.

| Analysis | Missing candidate trial | Missing baseline trial |
|---|---|---|
| primary (worst case) | failure | success |
| complete-case | dropped from v | dropped from v |
| best-case | success | failure |

The informative set is fixed by the primary analysis and reused by the other two
(contract choice). Each analysis reports Δ, L, U and its §5 step 6 region; the
report sets `missingBoundsDiffer` when the regions differ. Only the primary verdict
counts. A task whose complete-case v is 0 in an arm is left out of the complete-case
analysis only, and listed.

### 4.6 pass@k and pass^k (REQ-007)

Per task and arm with n = v and c successes (primary analysis), for each registered
k: `pass@k = 1 − C(n − c, k)/C(n, k)`, `pass^k = C(c, k)/C(n, k)`, exact fractions.
When v < k for a task, its value is `null` with `reason: "k-exceeds-n"` and the task is
left out of that mean; nothing is extrapolated. Task means over the analysis set carry
two-sided 90 % intervals `mean ± t_{0.95, m−1}·s/√m` over the m tasks with a value
(contract choice of level); with m < 2 the interval is `null` with
`reason: "fewer-than-2-tasks"`. Both
classes report them; neither is a verdict.

### 4.7 Numbers

Δ and the per-task rates are exact. Square roots, the t quantile and the bootstrap
are the only floating steps. `t_{p,ν}` is computed by bisection on the regularized
incomplete beta function to an absolute error below 10⁻¹², starting from the bracket
[0, 50]. Lower bounds are rounded down and upper bounds up to 12 decimals
(outward rounding); Δ and rates are rounded to nearest. Fixtures match within 10⁻⁶. Step 6 of §5 and every region in §4.4 and §4.5 compare
the rounded, outward-directed bounds with −δ (contract choice, the conservative
reading); T004 pins a fixture next to the threshold.

## 5. Decision table (REQ-006, REQ-010, REQ-011)

Applied in order; the first matching row decides.

| Step | Condition | Result |
|---|---|---|
| 0 | Verdict requested while a registered initial trial has not ended and no registered stop fired | refused (`interim-analysis`), no report |
| 1 | A declared-effect, authority or containment violation is recorded for either arm | `blocked` |
| 2 | A §4.1 cause, or a stop by `infrastructure-threshold` | `invalid` |
| 3 | Any task registered with `trialsPerArm` < 5, fewer than 20 registered tasks, or T < 20 informative tasks | `descriptive-only` (not a verdict) |
| 4 | A stop by `d6-condition` or `quota-cap` fired | `inconclusive` with the stop cause |
| 5 | Sensitivity disagrees or is not computable (§4.4) | `inconclusive` |
| 6 | Primary `L > −δ` | `noninferior` |
| 6 | Primary `U < −δ` | `inferior` |
| 6 | Otherwise | `inconclusive` |

Clause zero: `inconclusive` is a valid result. Only `noninferior` sets
`promotionEligible: true`; `inferior`, `inconclusive`, `invalid`, `blocked` and
`descriptive-only` set it `false`. A capability report has no verdict and a promotion
check over it refuses with `no regression verdict` (SC-002). The verdict is computed
once (REQ-011); a rerun is a new registration.

Violations are supplied to the analysis as `{arm, kind, ref}` with `kind` one of
`declared-effect`, `authority`, `containment`, taken from the SPEC-084 or laboratory
records; this module does not detect them.

## 6. Regression summary (REQ-006, OD-6)

Present on every report with a verdict (steps 1, 2, 4, 5, 6); absent on
`descriptive-only` (contract choice: no analysis set exists below the minimum). Tasks
are named by `taskRef` (id when public, salted commitment when private).

From the initial trials (primary analysis) of each informative task with at least
one valid trial in both arms (on an `invalid` or `blocked` report, tasks without one
are listed as `notSummarized` and take no part):

- **hard**: baseline `c = v` (pass^n = 1) and candidate `c = 0` (pass@n = 0);
- **soft**: `rᵇ − rᶜ ≥ 0.4`. Every hard regression is also soft-flagged; a task is
  flagged when soft.

**Confirmation trials.** Flagged tasks are ordered by drop `rᵇ − rᶜ` descending, then by
`taskRef` value ascending (contract choice for ties). The first 5 get 10 more trials
per arm with fresh run ids, inside the same registration and ledger use. A flag
**stands** when the drop over all the task's valid trials, initial plus confirmation
(`trialsPerArm` + 10 registered per arm; 15 at 5), is still ≥ 0.4 (primary analysis);
otherwise it is **not confirmed**. Flags beyond the fifth are **unconfirmed** and the
summary sets `overCap: true` with their count. Confirmation infrastructure errors are
listed apart. Confirmation trials never enter §4 or §5: the verdict is the same with
and without them.

Reading "15 trials" as n + 10 is a contract reading: REQ-006 states 15 for the
5-trial design and 10 extra trials per arm in general; the two agree at n = 5.

Summary fields:

| Field | Meaning |
|---|---|
| `tasks` | Per flagged task: `taskRef`, grades, initial drop, confirmation status (`stands`, `not-confirmed`, `unconfirmed`), confirmation drop |
| `hardInitialCount`, `softInitialCount` | Flags from the initial trials |
| `hardStandingAfterConfirmation` | **The field SPEC-085 reads**: hard flags not cleared by confirmation (`stands` plus `unconfirmed`) |
| `softStandingAfterConfirmation` | Same for all flags |
| `overCap`, `unconfirmedCount` | Flags beyond the fifth |

The summary does not block on its own (OD-6). `summarySha256 = hash(summary)`.

## 7. Report and hashes

Report fields: `format`, `class` (`regression` or `capability`),
`registrationSha256` (the registration's `sealSha256`, see the amendment below), `baselineJob`, `candidateJob`, `result` (a verdict or
`descriptive-only`), `causes`, `promotionEligible`, `analysisSet` (T, informative and
non-informative task lists), `primary`, `sensitivity`, `missingOutcomeBounds`,
`missingBoundsDiffer`, `infrastructure` (per-arm counts, rates and lost tasks),
`passK` (per arm and registered k: per-task and mean `passAtK` and `passHatK`), `regressionSummary`, `summarySha256`, `claimText`,
`executionAuthorization: false`. `verdictSha256 = hash(report)`. A capability report
carries `class: capability`, `passK` and the counts only.

**Amendment 2026-12-01 (owner decision).** A report's `registrationSha256`, and the
acknowledgement's (§8), is the `sealSha256` of its registration (§1), the hash the owner
signs at T009, never the hash of the whole registration record. SPEC-085 refuses a
whole-registration hash (`registration-not-seal`) and any other value
(`invalid-verdict`). Record:
[owner-decisions-20261201.md](../../085-harness-promotion-pointers/evidence/owner-decisions-20261201.md).

## 8. Acknowledgement (REQ-006)

`{format, registrationSha256, verdictSha256, summarySha256,
hardStandingAfterConfirmation, acknowledgedAt, owner, executionAuthorization:
false}`. A SPEC-085 move to `candidate` refuses unless the report is `noninferior`,
both hashes equal the current report's `verdictSha256` and `summarySha256`, and the
typed `hardStandingAfterConfirmation` equals the summary's field. A stale hash refuses
(`stale-acknowledgement`).

## 9. Claim text (REQ-012)

A `noninferior` report carries exactly: "No worse than the baseline by more than
δ = 0.10 on corpus `<corpusManifestSha256>`, split `<splitManifestSha256>` and
profile `<pinnedProfileSha256>`." Other results carry no claim text. A superiority or
utility claim drafted from a regression report refuses (`superiority-below-d3`) when
the analysis set spans fewer than 29 independent lineages, the SPEC-049 D3 reference
minimum at δ = 0.10, and the bounded claim text is shown instead. At or above that
count this contract still grants no superiority claim; SPEC-049 D3 and D4 decide it.
