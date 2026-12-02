# SPEC-090 T001 owner review (2026-11-29)

The owner reviewed this specification and ADR 0046 through AskUserQuestion prompts in
the orchestrator session of 2026-11-29. Each judgement question was put with its
evidence from `spec.md`, the trade-off, how to undo it and a recommendation; the
remaining decisions were accepted as a block after the owner asked for, and received,
a recommendation.

## Strategy approval

- **2026-11-28:** the owner approved the evaluation strategy of
  `specs/079-kind-choice-tool-fix/evidence/t008-diagnosis-and-strategy-review.md`:
  separate gate A (authoring) and gate B (invocation), architecture levers before
  text optimization for invocation, paired selection on the same prompts with a
  separate confirmation slice. Thompson Sampling evaluated and not adopted.

## Deviations from the approved plan

The owner approved all nine, each with the reason stated in `tasks.md` T001:

1. The development factorial estimates three of the seven v3→v4 differences and does
   not isolate the change; the plan's section 5 said it "explains" it.
2. Two noise pilots, one per gate, replace the single pilot, because within-prompt
   correlation differs by endpoint (0.41 to 0.81).
3. Five-case minibatches are called underpowered rather than admitting no test,
   because a one-sided exact sign test reaches 1/32.
4. Audit precision is stated as bias-removal RMSE plus an exact interval, not a ±
   figure.
5. The tripwire applies to SPEC-090 and SPEC-091 splits only, not every future
   Gate 0.
6. Gate 0 gains rollouts on the twin (T022).
7. `instrument` prompts are not substituted in the verdict; they count as 0/3 and
   reserve results are report-only, because substitution after seeing outcomes
   reshapes the split.
8. Simulations run first over the 0.41 to 0.81 correlation range and are re-run with
   the pilot's parameters (T019), because the pilot is itself a real run that needs
   the simulation record.
9. The replacement test moved to a separate confirmation slice on majority pass with
   Holm, so no elimination result enters the test and selection certifies the gate A
   estimand.

### Process deviations (2026-11-29)

Approved with the wave plan of 2026-11-29 and recorded here:

- **Concurrency and merges.** `tasks.md` says one PR per task with owner approval of
  each merge, and that "parallelizable" does not authorize concurrent agents. The
  owner authorized up to three concurrent nested tracks, each in its own worktree,
  one PR per task; the orchestrator reviews each PR independently and merges on
  green. No two tracks write the same file. Every freeze review and every
  rollout-spending run still needs the owner's own yes (REQ-045).
- **Start before T001.** The zero-quota tasks that depend on no OD (T002 to T009,
  T014) were authorized to start before this record was signed. No rollout was
  spent.

## Decisions

"Recommended" means the option recommended in `spec.md`. "Revisit after pilot" means
the value is recorded now for implementation and sizing, and is re-read with the
T020/T019 data before the T016 freeze; any change is a new dated record.

| OD | Decision | How decided |
| --- | --- | --- |
| OD-1 | α = 0.05, one-sided, for each gate component (87/100 passes at n = 100). | Owner, judgement question; recommended |
| OD-2 | Option (a): τ = 0.04, inside [U(0), U(1)) = [0.0295, 0.0466) at α 0.05, n = 100, so one 0/3 prompt fails the gate. T005 confirms. | Owner, judgement question; recommended |
| OD-3 | δ = 0.02, Δ = δ + 0.10, ε = δ. Revisit after pilot. | Block; recommended |
| OD-4 | 80 % power; one five-hour quota window as the cap; the choice among (i) smaller pool, (ii) larger Δ, (iii) no selection is made when the sizes are known. Revisit after pilot. | Block; recommended |
| OD-5 | Audit set of 128 items. | Block; recommended |
| OD-6 | Keep `parallel` = 1 for gates; revisit for development runs after A/A anchors. | Block; recommended |
| OD-7 | At most 10 candidates per selection; at most 3 challengers admitted to confirmation. | Block; recommended |
| OD-8 | Reserve of 5 prompts, replacement cap 3. | Block; recommended |
| OD-9 | Tripwire twin 20 × 1, margin 0.10. | Block; recommended |
| OD-10 | A new BL milestone for Lightning evaluation, shared with SPEC-091 OD-15; tracking moves after it exists. | Block; recommended |
| OD-11 | Prior choice synchronized successive halving with confirmation test (a); final choice from T006's simulation. Revisit after T006. | Block; recommended |
| OD-12 | Fixed sample. | Block; recommended |
| OD-13 | Split of 100 prompts; class plan written in T016. | Block; recommended |
| OD-14 | Noise pilot of 20 prompts × 3 repetitions × 3 runs (180 rollouts). | Block; recommended |
| OD-15 | Clustering tolerance 0.01; fallback (b), design-effect-adjusted exact bound; (a) only with at least 10 classes. Revisit after T004/T005. | Block; recommended |
| OD-16 | Family-wise α 0.05 with Holm for selection. | Block; recommended |
| OD-17 | Option (a) now: the build shipped at freeze time; (b) when SPEC-091 proposes a build. | Block; recommended |
| OD-18 | Option (a): an outcome-blind validity review (reviewer: the owner, chosen at T001) of every split and reserve prompt before the T016 freeze. | Owner, judgement question; recommended |
| OD-19 | The exact paired A/A bound excludes zero at the OD-1 α; action: hold and re-baseline. Revisit after pilot. | Block; recommended |
| OD-20 | A/A anchors of 10 development prompts × 1 × 2 runs per session. | Block; recommended |
| OD-21 | Option (a): the shipped build and one variant, the canonical `SKILL.md` with its first example removed. The variant is a laboratory build; the frozen canonical file is not edited. | Owner, judgement question; recommended |

No OD is deferred.

## Status

ADR 0046 stays Proposed: the owner approved this specification for implementation and did not
accept or reject the ADR at this review.

T001 is complete. This record approves the specification for implementation; it is
not acceptance of the implementation, not authorization of any rollout, and not
support for any hypothesis. Each run (T020, T022, T017) still needs its freeze on a
`develop` commit and a dated owner-yes line in `evidence/owner-yes.md`.

## Addendum (2026-11-29): OD-11 confirmed after T006

T001 recorded OD-11 as a prior choice to revisit after T006. The T006 simulation record
(`evidence/sim-selection.json`, PR #1810, seed 20261201, 180 cells) was put to the owner in
the orchestrator session, with each option's confirmation-test power and size, elimination
accuracy and rollout cost. Facts shown:

- Confirmation test (a) with γ = 0 (maximization over the whole nuisance range): mean power
  0.065, the cause of the 43 cells where paired selection was below top-k at n = 5.
- Test (a) in Berger–Boos form with γ = 0.001: mean power 0.60 (minimum 0.26), maximum
  simulated size 0.018 against the Holm worst-case level 0.0167 (not shown above it).
- Test (b), sign-flip permutation: mean power 0.85, size above its level in 6 of 24 cells
  (up to 0.055), as the specification warned for δ > 0.
- Test (c), exact conditional McNemar: mean power 0.82, valid only at δ = 0 (OD-3 records
  δ = 0.02).
- Elimination with test (a), γ = 0.001: synchronized halving picks the best candidate with
  probability 0.65 at about 3,606 rollouts; SySRs 0.66 at about 3,619; paired racing 0.60 at
  about 2,334. Family-wise false replacement stayed below 0.05 for every option. A 2,100-rollout
  cap left no elimination in 8 cells of every option (relevant to OD-4).

| OD | Decision | How decided |
| --- | --- | --- |
| OD-11 | Elimination: synchronized successive halving. Confirmation: test (a), the one-sided exact unconditional test against δ in Berger–Boos form with γ = 0.001. | Owner, judgement question after T006; recommended |

Consequence recorded with the decision: at the recorded OD-3 values the confirmation power is
below the planned 80 %, so the slice sizes are re-derived from the pilot (T019) under OD-3 and
OD-4 before the T016 freeze.

## Addendum (2026-11-29): reading of SC-024 after T014

T014 (#1812) implemented the paired selection as the choice of the run's returned candidate
and asked whether SC-024 ("when its survivors are chosen, then the choice comes from the
paired selection module") applies every round. The owner was shown three readings: end of
run only; every round by paired elimination without a per-round test; every round with a
replacement test per round (multiplicity across rounds). The owner chose "every round, no
per-round test" (recommended): each GEPA or APO round chooses its survivors by the paired
elimination of OD-11 on the synchronized slice, and the replacement test runs once, at the
end of the run. A follow-up PR of the selection track implements it.

## Addendum (2026-12-02): quota-saving decisions before the T016 freeze

T001 recorded OD-4 and OD-7 to revisit after the pilot, and OD-11's elimination rule as chosen from T006. After T019
(PR #1905, `evidence/sim-pilot-parameters.json`) the owner asked to spend less quota without losing precision,
robustness or speed. Four levers were put as guided questions in the orchestrator session of 2026-12-02, with evidence
from the T019 record, the plan.md sizing formula and the pilot run stores. The model stays `claude-sonnet-5-5`
(the owner rejected a cheaper model: it would change the estimand and invalidate the T020 sizing). Repetitions stay 3,
the confirmation slice stays fixed-n, and effort, thinking and max-turns are unchanged (changing any of them would
reopen T001 or need a new pilot).

| OD | Decision | How decided |
| --- | --- | --- |
| OD-4 | Cap = 6,000 rollouts in total for gate A selection: a ceiling, spread over resumable sessions, each started only after its own owner yes. Power stays 0.80. | Owner, judgement question after T019 |
| OD-7 | At most 1 challenger admitted to confirmation (was 3); at most 10 candidates per selection unchanged. α′ = 0.05/1 = 0.05, so the family-wise α stays 0.05 (OD-16). Confirmation slice (plan.md formula, `lightning_stats.confirmation_size`): 115 prompts at discordance 0.20, 240 at its upper bound 0.401; × 3 repetitions × 2 arms = 690 and 1,440 rollouts (was 164 prompts and 1,968 rollouts with 3 challengers). | Owner, judgement question after T019; figures re-computed |
| OD-11 | Elimination: paired racing (was synchronized successive halving), with the OD-4 cap as its ceiling. Confirmation test unchanged: test (a), Berger–Boos with γ = 0.001. The T019-parameter simulations gave an expected elimination spend of 1,199–3,603 rollouts, against about 5,000 for halving; T016 re-simulates racing with one challenger. | Owner, judgement question after T019 |
| Stop lever | Each gate A rollout stops right after its first `analyze-work` result, because gate A scores only `validFirstAttempt` (estimated saving 20–30 % of tokens and time). Adopted only after a small A/A check (about 20 development prompts, with and without the stop, its own freeze and owner yes) shows no change before the scored call; until then gate A rollouts run unstopped. Per-rollout usage (tokens, cost, turns) is recorded for measurement only. | Owner, judgement question after T019 |

This addendum authorizes no rollout. The A/A check, T022 and T017 each still need their freeze on a `develop` commit
and a dated owner-yes line in `evidence/owner-yes.md`.

## Addendum (2026-12-02): confirmation sizing basis and OD-18 review before the T016 freeze

The T016 re-simulation (`evidence/sim-decisions-q02.json` and `evidence/sim-decisions-q0401.json`, seed 20261203:
paired racing, at most 1 challenger, cap 6,000, ρ 0.611 with interval ends 0.301 and 0.869) was put to the owner as a
guided question. Sizing the confirmation slice from the pilot discordance point estimate 0.20 gives 115 prompts, but
test (a) power at Δ of 0.54–0.79, below the OD-4 0.80; sizing from its exact upper bound 0.401 gives 240 prompts
(1,440 rollouts) and power 0.91–0.998. Size stayed at most 0.024 and false replacement at most 0.012 in both.

| Item | Decision | How decided |
| --- | --- | --- |
| Confirmation sizing basis | The pilot discordance upper bound 0.401: 240 confirmation prompts × 3 repetitions × 2 arms = 1,440 rollouts. | Owner, judgement question at T016; recommended |
| OD-18 (a) review | The owner reviewed the 100 split and 5 reserve prompts outcome-blind and found all fit to freeze (record `evidence/od18-review.md`). | Owner, at T016 |

## Addendum (2026-12-02): corrected T024 A/A check of the stop lever (option B)

The first T024 check (run `spec090-stop-check-1`, protocol sha256 `a0b8bda9…`, report `evidence/stop-check.json`,
recorded unchanged and never rescored) showed equal outcomes (`validFirstAttempt` 12/20 in both arms, discordant 1/1,
McNemar p = 1.0) and the saving (mean output tokens 2,278 → 127, mean duration 19.7 s → 10.0 s), but failed on one
rule: a first attempt present in both arms or in neither. In PILOT-08 and PILOT-13 the stop arm never called
`analyze-work`, so the stop never fired; both full-arm rollouts were invalid anyway. That rule compared two
independent single rollouts and penalized ordinary randomness before the first call, which the stop cannot cause.
The T016 freeze binds the lever to a passing report of that protocol, so a rerun under a new protocol can turn the
lever on only through a T016 re-freeze. Put to the owner as a guided question with three options (A: keep gate A
unstopped; B: corrected rerun, then re-freeze T016; C: a dated deviation in the code), the owner chose B.

| Item | Decision | How decided |
| --- | --- | --- |
| T024 v2 | A corrected, better-powered A/A check, preregistered in `prompts/stop-check-2/protocol.md` before any run: 100 fresh development prompts (no overlap with any frozen set by text, fingerprint or 8-word window), 1 repetition per arm, 220 rollouts with anchors; TOST equivalence of paired `validFirstAttempt`, α = 0.05 per side, margin 0.15, exactly calibrated critical value 2.08 (power 0.98 at the first check's discordance 0.10 and 0.92 at 0.15; 100 is the smallest multiple of 20 with power ≥ 0.90 up to 0.15). The margin and size were chosen under the owner's stated preference of 2026-12-02 for reliability over time and quota (a 40-prompt, margin-0.20 draft was set aside); a prompt where an arm made no call counts as invalid for that arm and does not fail the check; kept mechanical checks (stop only after a recorded first attempt, stop effective) plus, as the primary mechanical guard, a replayed stop on every full rollout showing the scored first attempt bytes and validity unchanged. Run id `spec090-stop-check-2`. The owner accepts the extra time and quota. | Owner, guided question on 2026-12-02 (option B, recommended) |
| T016 re-freeze | Only if T024 v2 passes: a new gate A freeze naming the v2 protocol sha256 in its stop rule, then new owner yes lines for T022 and T017. If it fails, gate A runs unstopped under the current T016 freeze. | Owner, same question |

This addendum authorizes no rollout. T024 v2 needs its freeze on a `develop` commit and a dated owner-yes line in
`evidence/owner-yes.md`.

## Addendum (2026-12-02): T016 re-freeze to name the passing T024 v2 check

The owner ran T024 v2 (`spec090-stop-check-2`, protocol sha256
`1643291059a2b8e0b9fd5536f4591e217966afc4c2cc3aa4f9635543296859f8`, owner yes in `evidence/owner-yes.md`). Its
report, `evidence/stop-check-2.json` (sha256 `3b156078e8551285fbb9c0fbd104dfb3c357c4a181626ef9b350e975366b5051`), is
committed byte-for-byte as the run wrote it and is not rescored. It passed: paired `validFirstAttempt` 63 (full) vs 68
(stop) of 100, difference 0.05 with interval [−0.0461, 0.1441] inside the ±0.15 margin; the replayed stop on the full
arm was audited on 79 rollouts and never failed to fire; mean output tokens 1,860 → 125 and mean duration 16.6 s →
11.1 s. The run-1 report `evidence/stop-check.json` (`passed: false`) stays recorded unchanged.

| Item | Decision | How decided |
| --- | --- | --- |
| T016 re-freeze | As decided under option B above, on a `develop` commit after this record merges: the gate A stop rule is to name the v2 report `evidence/stop-check-2.json` and the v2 protocol sha256 instead of the run-1 report and protocol `a0b8bda9…`. The re-freeze command (`python -m scripts.spec090_freeze refreeze-gate-a-stop`) rewrites only that rule, the two protocol lines that state it, one dated re-freeze line, and the resulting protocol and gate-record hashes; the superseded gate A entry is kept in the new one. Nothing else changes: split 100, reserve 5, twin 20, partition seed 90013, tripwire threshold 0.85 (margin 0.10), α, τ, replacement cap, OD-4/OD-7/OD-11 values, drift block, model, host CLI version, simulation records and plugin pins are byte-identical. | Owner, option B of 2026-12-02; mechanical once T024 v2 passed |

This addendum authorizes no rollout. T022 and T017 each need a dated owner-yes line naming the re-frozen protocol
sha256.
