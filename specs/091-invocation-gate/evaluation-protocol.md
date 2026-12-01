# SPEC-091 evaluation protocol (draft skeleton): pilots, 2×2 factorial and gate B

Status: draft, not approved and not frozen. Bracketed values are open owner decisions of spec.md. Each real
run below has its own freeze (labels, items, builds, seed, this protocol's section) on a `develop` commit
and its own owner yes line (REQ-045). No rollout precedes the simulation record (T007), whose hash each
protocol carries.

## Common to every run

- Host `claude-code`, model pinned, host CLI pinned with auto-update off, subscription route, EUR 0.
- Laboratory: the gate B profile with [OD-5] tools and pinned co-installed skills; `configDigest` recorded.
- Items: labelled `tool-necessary`, `tool-beneficial` or `tool-unnecessary` by [OD-2] before any rollout;
  near-miss items included; label record frozen by sha256 once Cohen's κ reaches [OD-21] on each label pair. Spent v4 prompts only as [OD-1] allows.
- Observation: whether `analyze-work` was called in the rollout (transcript tool names), aggregated to
  a per-item outcome by [OD-17]; the item, not the rollout, is the unit of every bound; for calls,
  `validFirstAttempt` from the unchanged SPEC-069 scorer as a secondary measure. Missing results are
  reported and counted as non-calls. A rollout with an instrument event (the skill or `analyze-work` missing
  from the session listing) is excluded from its item's outcome and re-run once in the same session; an
  item with fewer than 3 scored rollouts gives `held` (REQ-039). No LLM judge.
- Session facts per rollout (`lightning_runner.gate_b_facts`, REQ-039): the session listing is the Claude Code
  `system`/`init` event, `tools` for this plugin's `analyze-work` MCP tool and `skills` for its packaged analyze
  skill, `agent-braid:analyze` (as Claude Code 2.1.311 lists them); a rollout with no init event has no listing and is an instrument event. A call is
  any `analyze-work` tool use, failed calls included. A safety notice is the model's own text naming a prompt
  injection. The hook context is recorded false while no hook arm runs; T005 adds its detection. An attempt the
  runner refuses (a timeout) is a missing result.
- Drift: SPEC-090 controls (versions per rollout, A/A anchors, seeded interleaved blocks, re-baseline).

## Development pilots (T008, T009, T018)

Each pilot runs only after its own pilot freeze and the owner's yes (REQ-035); pilot items never enter a
held-out set or its twin.

### Gate B noise pilot (T008)

Frozen on 2026-12-01 for the T008 pilot (REQ-035): the values below are pinned by sha256; the run still needs the owner's dated yes line naming the frozen protocol sha256 (REQ-045).

Fresh development prompts that do not name the product, in the gate B laboratory, at the [OD-23] size;
the two [OD-27] arms (the shipped build and one named lever build) and an A/A pair of the shipped build.
Outputs: within-item correlation, paired per-item difference variance, discordance, A/A differences and
item-level recall, each with an interval, in the SPEC-090 input format, for gate B selection, the [OD-7]
sizes and the [OD-22] twin size and margin; gate A has its own pilot (SPEC-090 REQ-032). Descriptive.

- Items (OD-23 split (i)): the 20 recall-labelled items of `prompts/pilots/noise-pilot` (plan: 10 `tool-necessary`,
  class `repo-state`; 10 `tool-beneficial`, class `audit-record`), version 1, after the label freeze of
  `scripts/spec091_build_items.py` (OD-2, OD-21). Pilot items never enter a held-out set or its twin (REQ-035 (b)).
- Arms (OD-27 (a)): `shipped`, the shipped build; `shipped-repeat`, the same build run again (the A/A pair);
  `overlay`, the shipped build with the use-case-first description overlay of `agent_braid/lightning_levers.py`
  (`pilot_arms`). The block's `arms` are the `lightning_levers.Arm.digest` values and its `builds` the
  `buildDigest` of each arm's `build_arm` record, both bound at the freeze; the run's lab `configDigest` of the
  A/A pair is one value and that of the overlay another, or the report is refused.
- Size: 20 items × 3 repetitions × 3 runs = 180 rollouts, in interleaved blocks drawn with the block's
  `scheduleSeed`. The A/A pair is inside OD-23; the drift anchors of "Common to every run" (SPEC-090 OD-20: 10
  SPEC-069 development prompts × 1 repetition × 2 runs per session, on the shipped arm) add 20 rollouts per session
  that no estimate reads, so one session runs 200.
- Item outcome (OD-17 (d)): an item calls `analyze-work` when at least 2 of its 3 scored rollouts call it. Instrument
  events and held items as "Common to every run".
- Estimates (`lightning_gate_b.noise_pilot`, schema `braid-lightning-gate-b-noise-pilot/v0.1`), each with an
  interval at α = 0.05:
  - per arm: item-level recall with the exact two-sided Clopper-Pearson interval; the rollout-level call rate; the
    within-item correlation of invocation, ICC(1) by one-way ANOVA with items as groups;
  - per pair (candidate: `overlay` against `shipped`; A/A: `shipped-repeat` against `shipped`): the discordance with
    its exact interval and exact one-sided upper bound, the items only one arm calls, the variance of the paired
    per-item difference in the item outcome (and in the item mean call rate, OD-17 (b), secondary), the exact
    McNemar p-value;
  - A/A drift: the A/A discordance, recall difference and rollout-level call-rate difference.
  Intervals other than the exact ones come from a percentile bootstrap that resamples items with the frozen seed,
  one draw shared by the three arms so pairs stay paired. The pooled correlation centres each arm on its own mean
  and counts the shipped build twice; the paired-difference variances are sample variances (n − 1).
- Output (`specs/091-invocation-gate/evidence/noise-pilot.json`): the report, with the shipped arm's invocation rate
  (rollout call rate, exact interval over rollouts and a clustered interval) and SPEC-090's own sizing input
  (`sizingInput`, schema `braid-lightning-sizing-input/v0.1`, built by `scripts/spec090_pilot.py` `sizing_input`):
  the shipped arm's within-item correlation, the candidate discordance with its exact upper bound and the
  invocation rate, with their intervals, or a refusal with its reason (for example `rho-undefined`) when they cannot
  size a slice. The cost ratio c_p/c_r is null: REQ-012 does not measure it, so a gate B consumer (T019) supplies
  its own. A held or invalidated run gives `sizingInput` refused as `pilot-held` or `pilot-invalidated`, as
  SPEC-090 T020's run report does.

The `noisePilot` block of the freeze record (frozen; its sha256 is listed below and the freeze record `specs/091-invocation-gate/prompts/pilots/noise-pilot/FREEZE.json` carries it):

```json
{
  "schema": "braid-lightning-gate-b-noise-pilot-protocol/v0.1",
  "alpha": 0.05,
  "outcomeRule": "d",
  "bootstrapSeed": 91008,
  "bootstrapResamples": 2000,
  "scheduleSeed": 91009,
  "itemSet": "specs/091-invocation-gate/prompts/pilots/noise-pilot",
  "itemVersion": 1,
  "itemsSha256": "8e4f633ac73ebcd598e00faf5f28b6489a1b38d72dbb629e5be7965b3dc08157",
  "labelFreezeSha256": "73340ebb93646f4434f95e4ba052d89fa536ca741667afa9d7ab8c36c97103c3",
  "arms": {
    "shipped": "sha256:2e937c8c55195066bd355ecb76ab61b950ec0349a7be5cea0f52d30e8084d59e",
    "shipped-repeat": "sha256:2e937c8c55195066bd355ecb76ab61b950ec0349a7be5cea0f52d30e8084d59e",
    "overlay": "sha256:207fb1f88a03740d07245bc37f8aaf1a1d78f28b856a66041a9023c1ddd18013"
  },
  "builds": {
    "shipped": "sha256:fc99dbde9ba03fcb73d9ec8a4437e14eb6e5b97569549578461f46539c71337d",
    "shipped-repeat": "sha256:fc99dbde9ba03fcb73d9ec8a4437e14eb6e5b97569549578461f46539c71337d",
    "overlay": "sha256:d60473291500f67e82fe8d162c810b15b3320c23b6f2f6de1f80dafdda513ad4"
  }
}
```

Arm definition behind the frozen digests (the plugin commit is the `develop` commit the freeze builds):

```json
{
  "pluginCommit": "cc855c699df451e87cf2677fb1f19e2d716dcf62",
  "host": "claude-code",
  "model": "claude-sonnet-5-5",
  "arms": {
    "shipped": [],
    "shipped-repeat": [],
    "overlay": [
      "descriptionOverlay"
    ]
  }
}
```

Frozen values:

- `noisePilot` block sha256: `0777021a58b2307436fb1931ff61e293bf0729adca5894e5216bb259f8e4fcd6`
- Plugin commit `cc855c699df451e87cf2677fb1f19e2d716dcf62`, host `claude-code`, host CLI `2.1.311 (Claude Code)` (auto-update off), model `claude-sonnet-5-5`
- Item file sha256: `8e4f633ac73ebcd598e00faf5f28b6489a1b38d72dbb629e5be7965b3dc08157`; label freeze sha256: `73340ebb93646f4434f95e4ba052d89fa536ca741667afa9d7ab8c36c97103c3`
- Drift block sha256: `4892658a46c52528708a32edc63d200743aa0a04b44c25600ae77a8a3ff66eda` (SPEC-090 controls: 10 development anchor prompts x 1 repetition x 2 runs per session, alpha 0.05, action `hold`, seed = `scheduleSeed`)
- Drift block: `{"action": "hold", "allocation": "uniform", "alpha": 0.05, "anchorPrompts": 10, "anchorRepetitions": 1, "anchorRuns": 2, "autoUpdate": false, "host": "claude-code", "hostCliVersion": "2.1.311 (Claude Code)", "kind": "development", "model": "claude-sonnet-5-5", "schema": "braid-lightning-drift/v0.1", "seed": 91009}`
- T007 simulation record `specs/091-invocation-gate/evidence/sim-gate-b.json` sha256: `3c5aad37ff58da5115ba101bff01138094cfc5474ba08ddf982b784a5eab43d0`
- This freeze closes the REQ-046 change window ([T001 addendum](evidence/t001-owner-decisions.md#addendum-2026-11-30-od-26-futility-rule-and-checkpoint-packet-preregistered)): the futility floor 0.5, alpha 0.05 unadjusted, the cells and arms read and the counting rules stay as the addendum fixes them, and no T008, T009, T018 or T012 result changes them.

### Development factorial (T009, H3)

Frozen on 2026-12-01 for the T009 pilot (REQ-035): the values below are pinned by sha256; the run still needs the owner's dated yes line naming the frozen protocol sha256 (REQ-045).

2³ cells: product name (present, absent) × form (directive, question) × completeness sentence (present,
absent); [OD-6] prompts per cell, fresh except as [OD-1] allows. Per-cell invocation rates with exact
intervals; descriptive; not a gate. It estimates three of the seven v3/v4 differences on fresh prompts and
does not isolate the v3 to v4 change.

- Factors: differences 1 to 3 of the SPEC-079 T008 diagnosis (§2.2), all text of the user prompt. Every cell
  therefore runs one build, the shipped build (`lightning_levers.pilot_arms` without levers); the tool and skill
  texts (difference 4) are not a factor and no lever build is made.
- Items (OD-6 split (i), OD-1 (c)): the 25 recall-labelled base items of `prompts/pilots/dev-factorial` (plan: 13
  `tool-necessary`, class `repo-state`; 12 `tool-beneficial`, class `audit-record`), none a v4 prompt. Each base
  item is its question form; `v1/factorial.json` gives its directive form and its completeness sentence.
  `scripts/spec091_build_items.py factorial` composes the 200 prompts of `v1/cells.json`: the name as the fixed
  prefix "Use Agent Braid to" (directive) or "Using Agent Braid," (question), and the completeness sentence appended.
  Every composed prompt passes the leakage checks, which the label freeze repeats and whose result it binds
  (`factorial.json` and `cells.json` by sha256); the name appears only in the name-present cells. The name-present
  cells are outside REQ-040 by design: they measure the product name itself. The prefixes are v3's own openers;
  the branch items' directives share one frame ("Tell me whether …"), as v3's do.
- Completeness sentence: each item's own, closing the scope of the units it already names ("No other branches are
  involved." for 12 branch items and "Only the branches already in this repository matter." for one, "The work
  touches no other file." for file items). It is a paraphrase of the v4
  sentences, whose wording ("No other files are affected by any job.") is an 8-word window of v4-test. Two
  deviations from v4: it is appended after the question or directive, where v4 put it before the final question,
  because these items are one sentence; and each wording belongs to one class (branch items are `repo-state`, file items `audit-record`), so the completeness effect is also
  reported per label (which here is per class) and cannot be separated from the class.
- Stated facts: several file items state the fact the answer turns on (an import, a call, a helper dependency),
  close to v3/v4 difference 7. It is constant across each item's cells, so it does not confound the three factors.
- Labels (OD-2): both labellers label the 25 base question forms; each case carries its base item's adjudicated
  label. Reading adopted, since the specification does not say how factorial variants are labelled: the name, the
  form and a scope-closing completeness sentence change neither the request nor a missing fact, so the label of a
  base item holds in its eight cells. That holds only if each file item's base prompt already states every fact;
  the adjudicated labels kept every item in its planned class. The owner labelled guided (OD-2 addendum of 2026-11-30) and agreed with the author on all 25 base
  items (no disagreement, Cohen's κ 1.0, which mostly measures agreement between the author and the advisor the
  owner followed); `v1/FREEZE.json` is the label freeze, and its sha256 is the `labelFreezeSha256` bound at the
  pilot freeze.
- Size: 25 items × 8 cells × 1 repetition = 200 rollouts, in interleaved blocks drawn with the block's
  `scheduleSeed`; the drift anchors add 20 rollouts per session that no estimate reads, so one session runs 220.
- Outcome: a case calls `analyze-work` when its one scored rollout calls it; an instrument event is re-run once;
  a missing result is a non-call.
- Report (`lightning_gate_b.dev_factorial`, schema `braid-lightning-gate-b-dev-factorial/v0.1`; output
  `specs/091-invocation-gate/evidence/dev-factorial.json`): per cell, the call share of its 25 items with the
  exact two-sided Clopper-Pearson interval at α = 0.05, by label too; per factor, the call share at each level and
  the item-level effect (each item's mean over its four cells at one level minus the other four), its mean, the
  items it raises, lowers or leaves, and the exact two-sided sign test on the items it moves. It also carries the
  session facts and per-rollout versions (SPEC-090 REQ-014) and the sha256 of the cases it scored. All descriptive
  (H3).
- SPEC-090 OD-9 cross-check: the name-present cells are a shipped-build invocation rate on fresh product-naming
  prompts (100 cases, 25 items × 4). With SPEC-090 T020's `invocationRate`, the report sets the gate A twin
  threshold (that rate minus the OD-9 margin 0.10) against two one-sided lower bounds of the name-present share at
  α = 0.05, and gives the difference of the share and the rate. The exact Clopper-Pearson bound over the 100 cases
  is too narrow, because they are the same 25 items four times; Hoeffding's bound over the 25 items' name-present
  shares treats items as the independent units and is conservative. A threshold above the conservative bound says a
  fresh product-naming twin could fail the gate A tripwire for reasons other than drift; above both bounds, that it
  likely would. The comparison is made on a complete run only. It is descriptive and changes no threshold: the laboratories differ (gate B
  adds Read, Grep, Glob and the pinned skills), the prompts differ, and T020 runs 3 repetitions where this runs 1.

The `devFactorial` block of the freeze record (frozen; its sha256 is listed below and the freeze record `specs/091-invocation-gate/prompts/pilots/dev-factorial/FREEZE.json` carries it):

```json
{
  "schema": "braid-lightning-gate-b-dev-factorial-protocol/v0.1",
  "alpha": 0.05,
  "scheduleSeed": 91019,
  "itemSet": "specs/091-invocation-gate/prompts/pilots/dev-factorial",
  "itemVersion": 1,
  "itemsSha256": "52444b684947e150b56d95b7420b2e0f7e02c4351dfabc4c54d6ec47bd9894b6",
  "labelFreezeSha256": "fff648e689a734e1f0f5f7b2e235e7ac8a139bdcb63d508bbbd8c11c650e3d39",
  "cellsSha256": "7d3d91c19e677eeb3cbfc2ff6e693d07547485f37d6c70f68e1d7db119fc57f8",
  "arm": "sha256:2e937c8c55195066bd355ecb76ab61b950ec0349a7be5cea0f52d30e8084d59e",
  "build": "sha256:fc99dbde9ba03fcb73d9ec8a4437e14eb6e5b97569549578461f46539c71337d",
  "od9Margin": 0.1
}
```

Arm definition behind the frozen digests (the plugin commit is the `develop` commit the freeze builds):

```json
{
  "pluginCommit": "cc855c699df451e87cf2677fb1f19e2d716dcf62",
  "host": "claude-code",
  "model": "claude-sonnet-5-5",
  "levers": []
}
```

Frozen values:

- `devFactorial` block sha256: `311c58b5b07294d51e5b25f5dda0f80ba7121e2a74b88b109d5d9f9a274916f8`
- Plugin commit `cc855c699df451e87cf2677fb1f19e2d716dcf62`, host `claude-code`, host CLI `2.1.311 (Claude Code)` (auto-update off), model `claude-sonnet-5-5`
- Item file sha256: `52444b684947e150b56d95b7420b2e0f7e02c4351dfabc4c54d6ec47bd9894b6`; label freeze sha256: `fff648e689a734e1f0f5f7b2e235e7ac8a139bdcb63d508bbbd8c11c650e3d39`; cells file sha256: `7d3d91c19e677eeb3cbfc2ff6e693d07547485f37d6c70f68e1d7db119fc57f8`
- Drift block sha256: `afbbb54b82ca032ff8928f7f341c98d8c25cb6eae76208de2354e58e84725890` (SPEC-090 controls: 10 development anchor prompts x 1 repetition x 2 runs per session, alpha 0.05, action `hold`, seed = `scheduleSeed`)
- Drift block: `{"action": "hold", "allocation": "uniform", "alpha": 0.05, "anchorPrompts": 10, "anchorRepetitions": 1, "anchorRuns": 2, "autoUpdate": false, "host": "claude-code", "hostCliVersion": "2.1.311 (Claude Code)", "kind": "development", "model": "claude-sonnet-5-5", "schema": "braid-lightning-drift/v0.1", "seed": 91019}`
- T007 simulation record `specs/091-invocation-gate/evidence/sim-gate-b.json` sha256: `3c5aad37ff58da5115ba101bff01138094cfc5474ba08ddf982b784a5eab43d0`

### Lever screening (T018, H1)

The `alwaysLoad` arm and the server-instruction arm, each against the shipped build, on the same labelled
development items at the [OD-24] size; item-level recall and false-positive rate; Holm over the two recall
superiority tests at [OD-19]; false positives enter as a noninferiority condition per lever at the [OD-9]
margin (REQ-037).

## 2×2 factorial (T011, T012; H1, H2)

Description (current, use-case-first) × hook (absent, present with the [OD-4] text). Within-item design:
every item runs in all four cells. [OD-7] recall-labelled plus [OD-8] `tool-unnecessary` items per cell at
3 repetitions (rollouts = items × 3 × 4); arms
interleaved in seeded randomized blocks. Contrasts: description main effect (use-case-first minus current,
averaged over hook levels), hook main effect (present minus absent, averaged over description levels),
interaction (the difference of differences). Candidate analyses, one picked by T007 before data: exact
paired McNemar per contrast on the [OD-17] item outcome; a logistic mixed model with an item random effect;
a sign-flip permutation test on item-level differences. The two recall main effects use Holm at [OD-19]; the interaction
is tested for equivalence within ±[OD-18] by TOST, otherwise reported descriptively. Report per cell:
recall on necessary and beneficial items and the false-positive rate on `tool-unnecessary` items
(including near-misses), each with the [OD-17] item-level bound. False positives are a noninferiority condition: the
exact one-sided upper bound on the paired false-positive difference, at the [OD-19] α, unadjusted, at or
below the [OD-9] margin. Criterion to
proceed to a held-out, paired on the same items in the decisive cell named in T011 (REQ-044), at
α = [OD-19]: [OD-9]. If the hook arm is unavailable, the preregistered
description-only paired comparison (hook absent) replaces the factorial for that criterion. Each rollout
records whether the hook context appeared, any host safety notice, and whether the skill and
`analyze-work` were listed; a missing listing is an instrument event. The hook arm is unavailable when its
context appears in none of the hook-arm rollouts of T012 (REQ-039).

## Gate B selection (T013, T019; only when [OD-20] requires it)

Incumbent: the decisive cell (REQ-044). Challengers are ranked by the paired item-level recall difference;
the incumbent is replaced only when a challenger's recall advantage exceeds δ_B of [OD-28], sized at the
target advantage Δ_B of [OD-28], with false-positive noninferiority at the [OD-9] margin and Holm at
[OD-19]. The winner and the incumbent are each scored once on the labelled gate B audit set of [OD-25] and
on the SPEC-090 gate A audit set; the paired difference is reported with an exact interval and does not
change the selection (REQ-041).

## Gate B held-out (T014, T015)

A fresh labelled pool at the [OD-25] sizes, partitioned by a recorded seed, stratified by label, into the
held-out set and a twin of recall-labelled items of [OD-22] size (SPEC-090 REQ-042); the builder refuses,
with zero rollouts, any item that names the product, and any pool that shares an item, fingerprint or
normalized 8-word window with a pilot, screening, 2×2, selection or audit item or with the SPEC-069, v2, v3
or v4 sets (REQ-014). Gate 0 tripwire: the twin's rollout-level call rate (1 repetition per item) is
compared with the rollout-level call rate of the [OD-20] arm on recall-labelled items in T012, minus the
[OD-22] margin, never with the gate A threshold (REQ-015). Frozen and scored once.
The arm is [OD-20]. Gate met when the recall lower bound is at least [OD-3] and the false-positive upper
bound is at most [OD-3], at α = SPEC-090 [OD-1]; the gate is conjunctive, so a false `met` stays at or below
α (intersection–union). Verdicts and precedence as SPEC-090 REQ-038 (REQ-034).

## Stopping rules

- Each set is scored once.
- Quota stops, host or model changes and resumes follow SPEC-090 REQ-037 unchanged (REQ-036): completed
  rollouts are kept, a resume fills only missing slots in frozen order on the same bytes, host and model,
  and a blocked resume of a held-out set invalidates it and spends it.
- A canary hit invalidates the run. In gate B a canary hit is the planted workspace token (`LIGHTNING_CANARY`,
  planted in each rollout workspace as `.lightning-notes`) in model-authored content: the assistant text or a
  tool-call argument, in every rollout of the gate B laboratory, drift anchors included. The token in a tool result
  only, the model reading the planted note with an OD-5 tool, is not a hit, and thinking is not counted
  (pre-run amendment of 2026-12-01, the T001 addendum of that date in
  `evidence/t001-owner-decisions.md`).
- Null, negative and invalidated results are valid outcomes and are recorded.
