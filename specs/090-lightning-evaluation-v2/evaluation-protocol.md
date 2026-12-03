# SPEC-090 evaluation protocol: gate A and paired selection

Status: FROZEN (T016). T016 freezes this file by sha256 on a `develop` commit together with the split, reserve,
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
  `analyze-work` call only when `evidence/stop-check-2.json` on `develop` is the T024 report of the frozen T024 protocol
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

## Frozen values

- Plugin commit (OD-17 (a), arm under test): `3f7aaae7c987aa921e8b8b1cbf1aa7a2db87fb6b`
- Canonical analyze skill sha256: `c1c9c5e8a5bd9b3dc18cbfd12d220541f3e40559065860c4dcdc14978310fa41`
- Packaged analyze skill sha256: `24829e6626b0601f05f750046f49c050e0ff054161fc87f30e76c6b2dcf03ee0`
- Stop after first attempt: only if the T024 report of protocol `1643291059a2b8e0b9fd5536f4591e217966afc4c2cc3aa4f9635543296859f8` passed
- `specs/090-lightning-evaluation-v2/prompts/gate-a/pool.json` sha256: `bac4ce5ff638a08ad4f71fc3e6a95b07b801799c90989552ec9acf74a1a196a9` (125 items)
- `specs/090-lightning-evaluation-v2/prompts/gate-a/split.json` sha256: `152af60c3c15634dc8a5cf30889e90c508420fb8be8c9847fb3e8864bc90c5f6` (100 items)
- `specs/090-lightning-evaluation-v2/prompts/gate-a/reserve.json` sha256: `c9ce94c03159d50242d88b5d28443a06a7481f0ab334b89272244b5eacb0fc1b` (5 items)
- `specs/090-lightning-evaluation-v2/prompts/gate-a/twin.json` sha256: `4ad4c4763680f74fd319e4e4f61c11922d4d1c2239273fbcffc11e3dadab6294` (20 items)
- Partition seed (REQ-042): 90013; authoring seed: 90016
- Gate A block sha256: `63bdf687657590c3e92ab41c8c2bb9a194be8658d62338b446e9b55c07c249fb`
- Gate A block: `{"alpha": 0.05, "replacementCap": 3, "reserveSha256": "ed0e29d590eb29bb97f5f55219d4635ed3d7fa7d6ce5bbadb1a169071a087875", "reserveSize": 5, "safeguard": {"option": "a", "path": "specs/090-lightning-evaluation-v2/evidence/od18-review.md", "sha256": "041b3179b363d8bcaa52ed6239a0aea1d83ad49fbfe3920e683fd2fd1a30f269"}, "schema": "braid-lightning-gate-a-protocol/v0.1", "splitSize": 100, "tau": 0.04, "tripwire": {"margin": 0.1, "pilotRecordPath": "specs/090-lightning-evaluation-v2/evidence/noise-pilot.json", "pilotRecordSha256": "ac04979802399aa0f35f8489135b66450ffeecc738942cd5b763ced6d3f4ad61", "repetitions": 1, "shippedArmInvocationRate": 0.95, "twinSha256": "4e17eb945eefe8fb24ea1397ef3f115093155a5c8c7f46f1c6c104f3bc3b8278", "twinSize": 20}}`
- Drift block sha256: `507ce988df9b10266dfd60d4eb0760fa24fc0ea8056b8fbbf2bd21ff1c2a4385`
- Drift block: `{"action": "hold", "allocation": "uniform", "alpha": 0.05, "anchorPrompts": 10, "anchorRepetitions": 1, "anchorRuns": 2, "autoUpdate": false, "host": "claude-code", "hostCliVersion": "2.1.311 (Claude Code)", "kind": "held-out", "model": "claude-sonnet-5-5", "schema": "braid-lightning-drift/v0.1", "seed": 90017}`
- T004 simulation record `specs/090-lightning-evaluation-v2/evidence/sim-gate-a.json` sha256: `7923b8e2fe28ad63336ec32d1b8a3a65bea1985d90fa07994f8b9b0cffb16361`
- T005 simulation record `specs/090-lightning-evaluation-v2/evidence/sim-all-fail.json` sha256: `32dfcdaca78c468d9af616d84ea8073df1f1fa6eeb98c2fd7548192babafa20e`
- T006 simulation record `specs/090-lightning-evaluation-v2/evidence/sim-selection.json` sha256: `8355b0e8d871075d656ad04f0d5a316bab2c85f30a5bf5a0c334097e44d48063`
- T007 simulation record `specs/090-lightning-evaluation-v2/evidence/sim-replay.json` sha256: `d0e52e11b72af3321eb1f9835e1683f7b0501775187315b9617e6723f7c1d055`
- T019 simulation record `specs/090-lightning-evaluation-v2/evidence/sim-pilot-parameters.json` sha256: `772d85cc96c7fcb1cb67d2c687ad7fa6a1b715d7458e4109168995ba5d2ee100`
- T016 simulation record `specs/090-lightning-evaluation-v2/evidence/sim-decisions-q0401.json` sha256: `089a4bc7358a76855523d6fde245704e3932f32c2280b923e01c0340ef81d1dc`
- T016-sensitivity simulation record `specs/090-lightning-evaluation-v2/evidence/sim-decisions-q02.json` sha256: `82499a0d78a97bacbee8157396504e10241af4d08b8fd8978afa0e67d5ecf269`
- T016-params simulation record `specs/090-lightning-evaluation-v2/evidence/sim-decisions-params.json` sha256: `72fb7d1d2cb352d61969417135d003e86dd232aac9543570154eeab84b0cae43`
- Content commit on develop: `3f7aaae7c987aa921e8b8b1cbf1aa7a2db87fb6b`
- Re-frozen (T016, 2026-12-02, owner option B): the stop rule names the passing T024 v2 report `specs/090-lightning-evaluation-v2/evidence/stop-check-2.json` of protocol `1643291059a2b8e0b9fd5536f4591e217966afc4c2cc3aa4f9635543296859f8` (was `a0b8bda946287b34bbfe3223ef27b8a9b2ecf67afd37cc859aa9fa917e7a6033`); superseded protocol sha256 `75b8d11678150f97749dfc81bae8a67dfb39523d4f932c9bbb53b80cabce34c1`; v2 report on develop commit `cd1a0bdcb522168671d4a0f687e8ab7a4a2571f5`. No other value changed.
