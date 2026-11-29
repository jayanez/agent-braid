# SPEC-090 T020: gate A noise pilot protocol section

**Status: DRAFT, NOT FROZEN.** This section is not approved and authorizes no rollout. It becomes the pilot protocol
only through the pilot freeze (REQ-039): this file, `prompts.json` and the OD-21 arms frozen by sha256 on a `develop`
commit, then a dated owner yes line in `evidence/owner-yes.md` naming this file's frozen hash (REQ-045). Until then
every value below marked *at freeze* is open.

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

## Frozen values (*at freeze*)

To be written by the pilot freeze, not by hand: the plugin commit, the sha256 of `prompts.json` and `arms.json`, the
drift block and its sha256, the simulation records of T004 to T007 with their sha256, and the measured authoring time.
