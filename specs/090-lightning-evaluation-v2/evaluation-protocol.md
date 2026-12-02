# SPEC-090 evaluation protocol: gate A and paired selection

Status: complete, not frozen. T016 freezes this file by sha256 on a `develop` commit together with the split, reserve,
twin, simulation records and the pinned plugin commit (`python -m scripts.spec090_freeze freeze-gate-a`). The values
of the freeze appear under "Frozen values" below. No held-out rollout (T022 Gate 0 tripwire, T017 gate A run) may start
before that freeze and the owner's dated yes line for that run. Values come from the T001 record
(`evidence/t001-owner-decisions.md`) and its addenda of 2026-11-29 and 2026-12-02.

## Simulation stage (no quota, done)

`scripts/spec090_simulate.py` recorded, with seeds: gate A errors (T004, `evidence/sim-gate-a.json`); all-fail coverage
(T005, `evidence/sim-all-fail.json`); selection (T006, `evidence/sim-selection.json`); replay (T007,
`evidence/sim-replay.json`); the re-run with the T020 pilot parameters (T019, `evidence/sim-pilot-parameters.json`);
and the re-simulation of the 2026-12-02 decisions (T016, `evidence/sim-decisions-q0401.json` at the adopted
confirmation sizing basis, `evidence/sim-decisions-q02.json` at the point estimate, from
`evidence/sim-decisions-params.json`). No simulation result contradicts H1, H2 or H3. Clustered cells need the OD-15
fallback (b), the design-effect-adjusted exact bound, as recorded by T004, T005 and T019.

## Gate A (real stage)

- **Pool and split (OD-13, OD-8, OD-9, REQ-024, REQ-042, REQ-043).** One authored pool of 125 items
  (`prompts/gate-a/pool.json`, `scripts/spec090_build_gate_a.py`, authoring seed 90016), every item naming the
  product and written from facts on the SPEC-069 fixture workspace, its expectation given by the unchanged SPEC-078
  footprint rule. A seeded random partition (seed 90013), per class, draws:
  - the split, 100 prompts on the v4 class plan: disjoint-parallel 20, overlap-write 15, dependency-order 15,
    read-only-shared 10, kind-choice-probe 20, analyze-tempting 10, git-branch 10 (`prompts/gate-a/split.json`);
  - the reserve, 5 prompts in draw order: one each of disjoint-parallel, overlap-write, dependency-order,
    read-only-shared and kind-choice-probe (`prompts/gate-a/reserve.json`); a class without a reserve prompt has no
    replacement, and its `instrument` prompt stays 0/3;
  - the twin, 20 prompts, the plan at one fifth (`prompts/gate-a/twin.json`).
  `python -m scripts.spec090_freeze --check` refuses, with zero rollouts, an item without the product name, off its
  facts, class or expectation, a duplicate, a reference answer the real analyzer does not score valid, files that are
  not the fresh seeded build, and any item sharing its identifier, normalized text, fingerprint or a normalized 8-word
  window with SPEC-069, v2, v3, v4, the T020 pilot prompts, the T021 audit set or the protected texts.
- **Instrument safeguard (OD-18 (a)).** The owner's outcome-blind validity review of every split and reserve prompt
  before measurement: `evidence/od18-review.md`, frozen by sha256 in the gate A block.
- **Arm under test (OD-17 (a)).** The plugin built from the pinned `develop` commit (*Frozen values*) by that commit's
  own build script, carrying the canonical analyze skill and the packaged analyze skill named by sha256 below.
- **Host and pins.** `claude-code`, model `claude-sonnet-5-5`, host CLI version pinned with auto-update off,
  subscription route, EUR 0, `parallel` 1 (OD-6). Effort, thinking and max-turns are the laboratory defaults. A/A
  anchors of OD-20 (10 development prompts × 1 × 2 runs per session); OD-19 drift: the exact paired A/A bound excludes
  zero at α 0.05, action hold and re-baseline.
- **Repetitions (REQ-007).** Three per prompt; a missing result is a failed repetition.
- **Stop after the first attempt (2026-12-02 addendum).** A gate A rollout stops right after the result of its first
  `analyze-work` call only when `evidence/stop-check.json` on `develop` is the T024 report of the frozen T024 protocol
  with `"passed": true` at the moment the session starts; otherwise it runs to its end. The scored first attempt is the
  same either way. The run records which applied.
- **Gate 0.** Static first, with zero rollouts (T023): every split reference answer scores valid and a rule-violating
  null baseline per class misses the gate. Then the invocation tripwire (T022) on the twin, 20 prompts × 1: the share
  of twin rollouts that called `analyze-work` must reach the T020 invocation rate of the shipped-build arm, 0.95
  (57 of 60, `evidence/noise-pilot.json`), minus the OD-9 margin 0.10: **threshold 0.85**, i.e. at least 17 of 20.
  A failing tripwire stops before T017.
- **Verdict (REQ-038).** `met` when all three hold:
  1. the exact one-sided Clopper–Pearson lower bound of the passing share at α = 0.05 (OD-1) is at least 0.80;
  2. the exact upper bound of the all-fail rate at α = 0.05 is at most τ = 0.04 (OD-2 (a)); one 0/3 prompt out of
     100 already exceeds it, and this bound replaces the earlier rule on 0/3 prompts, which is not used;
  3. every class has at least half its prompts passing.
  Otherwise `missed`, unless an earlier rule applies, in this precedence: `invalidated` (canary hit, more than 3
  replacements (OD-8 cap), host or model change before the reserve run, blocked held-out resume, the OD-19
  invalidate action) over `held` (an unreviewed 0/3 prompt, an unfilled slot, the OD-19 hold action) over `missed`
  and `met`. Every `instrument` prompt counts as 0/3; the next reserve prompt of its class runs on the same frozen
  bytes, host and model and is reported only. The gate is conjunctive, so a false `met` stays at or below α.

## Selection (development use)

Candidates (at most 10, OD-7) are compared on a fixed elimination slice by **paired racing** (OD-11, 2026-12-02):
rounds of 10 prompts, a one-sided sign test at 0.05 drops a challenger, r* repetitions per elimination prompt
(r* = 1 at ρ 0.611 and 0.869, 2 at 0.301, c_p/c_r 1.54). At most **1 challenger** is admitted to confirmation (OD-7,
2026-12-02), so α′ = 0.05/1 = 0.05 and the family-wise α stays 0.05 (OD-16, Holm). The confirmation slice is disjoint
from elimination, fixed-n and sized by the plan.md formula from the pilot discordance upper bound 0.401 (2026-12-02):
**240 prompts × 3 repetitions × 2 arms = 1,440 rollouts**, at δ = 0.02, Δ = 0.12 (OD-3) and 80 % power (OD-4). The
test is test (a), Berger–Boos with γ = 0.001 (OD-11); the incumbent is kept unless it rejects "advantage ≤ δ". The
OD-4 cap is **6,000 rollouts** in total, a ceiling spread over resumable sessions, each after its own owner yes;
elimination takes the budget left after confirmation (4,560). The winner and its incumbent are each scored once on the
audit set (OD-5, T021).

Simulated, at the adopted basis (`evidence/sim-decisions-q0401.json`, 1,000 replicates per scenario, 4,000 per test
cell): test (a) size at most 0.024 at δ, power at Δ 0.91–0.998; family-wise false replacement at most 0.012; the
ε-good candidate chosen with probability 0.91–0.99 in the target scenario against 0.15–0.19 for top-1 of 5
independent means; **expected spend 2,030–5,868 rollouts** per selection over the scenarios (mean of the cells listed
in the record), always under the cap.

## Report

Per-prompt results; both exact bounds; per-class counts; the verdict (`met`, `missed`, `held`, `invalidated`);
replacements; `configDigest`; per-rollout versions and usage; whether rollouts were stopped after the first attempt;
tool-call and skill-invoked counts; A/A anchor results; every frozen hash. No LLM judge (REQ-029).

## Stopping rules

- A split is scored once; v2, v3 and v4 are never used as gate A held-out splits.
- Quota stops and host or model changes follow REQ-037: completed rollouts are kept; a resume fills only the missing
  (prompt, repetition) slots in frozen order on the same bytes, host and model; a host or model change that blocks the
  resume of a held-out split makes the run `invalidated` and the split spent; any other session needs a re-baseline.
- An A/A difference above the OD-19 threshold triggers the OD-19 action; during held-out runs anchors use development
  prompts only.
- A canary hit invalidates the run. A missed gate or an invalidated run is a valid outcome.

## Frozen values (*at freeze*)
