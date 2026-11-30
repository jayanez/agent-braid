# SPEC-090 T020: gate A noise pilot protocol section

**Status: FROZEN for the pilot (2026-11-30).** The values below are frozen with `prompts.json` and `arms.json` by sha256 (REQ-039). This section authorizes no rollout by itself: the run also needs a dated owner yes line in `evidence/owner-yes.md` naming this file's sha256 (REQ-045).

## Purpose and boundary

The pilot measures, in the current laboratory, the noise inputs that size a gate A selection (REQ-009, REQ-032): the
within-prompt correlation ρ, the variances of the per-prompt valid-rate and majority-pass differences between two
candidate arms, their majority-pass discordance, A/A drift, the invocation rate of the shipped-build arm (the OD-9
tripwire base) and the cost ratio c_p/c_r. It tests no hypothesis and certifies no build: its prompts are development
prompts, never part of a held-out split, reserve, twin or audit set (REQ-039), and its results are read only by T019
(sizing) and T013/T022 (tripwire threshold).

## Material

- **Prompts.** `prompts.json`: 20 hand-authored development prompts, each naming the product (REQ-043), written from
  facts on the SPEC-069 fixture workspace, with `expect` given by the unchanged SPEC-078 footprint rule. Class plan
  (OD-14, the v4 gate A plan at one fifth): disjoint-parallel 4, overlap-write 3, dependency-order 3, read-only-shared
  2, kind-choice-probe 4, analyze-tempting 2, git-branch 2. `python -m scripts.spec090_pilot check` refuses, with zero
  rollouts, any prompt that misses the product, the plan or its facts, that duplicates another, or that shares its
  normalized text, fingerprint or a normalized 8-word window with SPEC-069, v2, v3, v4, the analyze skill, the SPEC-079
  tool texts or the SPEC-091 labelling rubric; and any prompt whose reference request the real analyzer does not score
  valid.
- **Arms (OD-21 (a), T001 2026-11-29).** `arms.json`:
  - `shipped`: the plugin built from the pinned plugin commit (*at freeze*) by that commit's own build script.
    Owner decision at the freeze (OD-17 (a) reads "the build shipped at freeze time"): the draft pins the `develop`
    build at the freeze, not the last published release, because the latest release predates the canonical analyze
    skill layout this pilot varies;
  - `variant`: a copy of that build whose packaged analyze skill has its first fenced example (the first
    ```` ```json kind=...```` block and the blank line after it; today the `aim` example) removed. It is a laboratory
    build: its provenance marks it non-releasable and the canonical `SKILL.md` is never edited. Nothing else in
    the skill changes, so prose that refers to the removed example stays (by OD-21 design). The variant is made
    only from a shipped build that verifies as the clean build of the plugin commit, and is verified again
    before it is measured;
  - `shipped-aa`: a second run of the `shipped` build, the A/A pair of OD-14.
  The canonical, variant, packaged and packaged-variant skill digests are in `arms.json`; the run refuses a build whose
  packaged skills differ from them.

## Design

- Host `claude-code` on the subscription route, EUR 0; host CLI version, model and auto-update off pinned in the drift
  block (*at freeze*); `parallel` 1.
- 3 arms × 20 prompts × 3 repetitions = 180 scored rollouts (OD-14). Each (prompt, repetition) is a block running the
  three arms once, blocks and arms within a block in an order drawn from the drift seed (*at freeze*).
- A/A anchors (OD-20): 10 SPEC-069 development prompts × 1 repetition × 2 runs of the `shipped` arm per session, at the
  start and end of the session: 20 rollouts per session on top of the 180. OD-19: the two-sided exact paired bound on
  the anchors' A/A difference at α 0.05; when it excludes zero the session is held and needs a re-baseline.
- Stops (REQ-037): a quota stop or a host or model change keeps the completed rollouts; a later session fills only the
  unfilled slots in the frozen order on the same bytes, host and model. A missing result counts as a failed
  repetition.

## Estimates (report `evidence/noise-pilot.json`, schema `braid-lightning-noise-pilot/v0.1`)

All two-sided intervals at α = 0.05 (OD-1); bootstrap intervals resample prompts with replacement from a recorded seed.

- **ρ:** one-way ANOVA ICC(1) of the per-prompt valid outcomes of the `shipped` arm (also reported per arm), with a
  bootstrap interval.
- **Paired-difference variances:** of the per-prompt valid-rate difference (`variant` minus `shipped`, in thirds,
  with its mean) and
  of the majority-pass difference (−1, 0, 1), each with a bootstrap interval.
- **Discordance q:** the share of prompts whose majority-pass outcome differs between `variant` and `shipped`, with the
  exact Clopper–Pearson interval and the one-sided exact upper bound at α that sizing compares Δ with (REQ-009).
- **A/A:** the exact paired bound on the per-rollout valid-rate difference between `shipped` and `shipped-aa`
  (the OD-19 statistic), and their majority-pass discordance with its exact interval.
- **Invocation rate:** the share of `shipped` rollouts that called the plugin's `analyze-work` (a parsed attempt; a
  missing result counts as no call), with its exact interval (which treats rollouts as independent) and a
  prompt-level bootstrap interval (which does not); the gate A tripwire threshold is this rate minus the
  OD-9 margin 0.10 (T013).
- **c_p/c_r:** measured authoring and freezing seconds per prompt over the mean measured rollout seconds.
- **Sizing input** (schema `braid-lightning-sizing-input/v0.1`): `discordance`, `discordance_upper`, `rho`,
  `cost_ratio` as `lightning_selection.configure` takes them, `shippedArmInvocationRate`, and the estimates with their
  intervals for `lightning_runner.check_sizing_current`. When ρ is undefined or not positive (`rho-undefined`), is 1
  (`rho-at-boundary`: every prompt 3/3 or 0/3; r* would be 1, but `lightning_stats` takes ρ in (0, 1), so the owner
  decides), or an estimate has
  no interval that holds it, the sizing input is refused with its reason.

Any outcome is a valid outcome. If the pilot fails or is unavailable, T019 does not run and no default size is
substituted (plan.md item 15).

## Frozen values

- Plugin commit: `bdf7f8934b9acac7df9386d7e99b4b20f07adac6`
- `prompts.json` sha256: `e871c56fedde1ff2f301e87d37eef67d7704c363ccc9ecc01a0af02c45e61fcc`
- `arms.json` sha256: `4f9fb18fd52d8e61df36c283f5b2759077ccd9108906fab30436edf3170cf01a`
- canonicalSha256: `c1c9c5e8a5bd9b3dc18cbfd12d220541f3e40559065860c4dcdc14978310fa41`
- variantCanonicalSha256: `1e9f03bd75be5743afa441f0cd9587a45f0144aad04b7ecc1c48d301428edeb1`
- packagedSha256: `24829e6626b0601f05f750046f49c050e0ff054161fc87f30e76c6b2dcf03ee0`
- variantPackagedSha256: `08675eae5d70f7eb15080214afe927c1b682f22e1ad0b56a3b8d43d4d487194f`
- Measured authoring and freezing time, all prompts: 586.0 s
- Drift block sha256: `f4fd7b174a3c4196b6c38ff82ec936832481ac9f55a887f2a34aa66a1af7ad53`
- Drift block: `{"action": "hold", "allocation": "uniform", "alpha": 0.05, "anchorPrompts": 10, "anchorRepetitions": 1, "anchorRuns": 2, "autoUpdate": false, "host": "claude-code", "hostCliVersion": "2.1.311 (Claude Code)", "kind": "development", "model": "claude-sonnet-5-5", "schema": "braid-lightning-drift/v0.1", "seed": 90020}`
- T004 simulation record `specs/090-lightning-evaluation-v2/evidence/sim-gate-a.json` sha256: `7923b8e2fe28ad63336ec32d1b8a3a65bea1985d90fa07994f8b9b0cffb16361`
- T005 simulation record `specs/090-lightning-evaluation-v2/evidence/sim-all-fail.json` sha256: `32dfcdaca78c468d9af616d84ea8073df1f1fa6eeb98c2fd7548192babafa20e`
- T006 simulation record `specs/090-lightning-evaluation-v2/evidence/sim-selection.json` sha256: `8355b0e8d871075d656ad04f0d5a316bab2c85f30a5bf5a0c334097e44d48063`
- T007 simulation record `specs/090-lightning-evaluation-v2/evidence/sim-replay.json` sha256: `d0e52e11b72af3321eb1f9835e1683f7b0501775187315b9617e6723f7c1d055`
