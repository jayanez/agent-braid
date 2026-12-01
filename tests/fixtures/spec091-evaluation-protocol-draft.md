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

Not frozen: this section is a draft for the T008 pilot freeze. The freeze binds this section, the items, the label
freeze and the builds by sha256 on a `develop` commit, and the run waits for the owner's yes line (REQ-035, REQ-045).
Values marked "draft" below are re-pinned at that freeze.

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

The `noisePilot` block of the freeze record (draft; the two sha256 fields and `builds` are bound at the freeze, and
the freeze record's block hash must appear in this file):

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
  "itemsSha256": null,
  "labelFreezeSha256": null,
  "arms": {
    "shipped": "sha256:f9379548df19204523d2a3533a31877421b75a40cf7dc6bfe4b2a73ad625dbd0",
    "shipped-repeat": "sha256:f9379548df19204523d2a3533a31877421b75a40cf7dc6bfe4b2a73ad625dbd0",
    "overlay": "sha256:e178c9a1fd0e2cafcb4b1a3c4ef15555e510273bdbc0c9274ea6142d3760a1b8"
  },
  "builds": null
}
```

Arm definitions behind the draft digests (draft: the plugin commit is `develop` at drafting time and becomes the
freeze commit; the model is proposed, since no SPEC-091 decision names the pinned model, and is the one earlier
gate runs used):

```json
{
  "pluginCommit": "490681aee5f58284173121482f944ad28283191a",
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

### Development factorial (T009, H3)

Not frozen: this section is a draft for the T009 pilot freeze. The freeze binds this section, the items, the label
freeze, the cells file and the build by sha256 on a `develop` commit, and the run waits for the owner's yes line
(REQ-035, REQ-045). Values marked "draft" below are re-pinned at that freeze.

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

The `devFactorial` block of the freeze record (draft; the three sha256 fields and `build` are bound at the freeze,
and the freeze record's block hash must appear in this file):

```json
{
  "schema": "braid-lightning-gate-b-dev-factorial-protocol/v0.1",
  "alpha": 0.05,
  "scheduleSeed": 91019,
  "itemSet": "specs/091-invocation-gate/prompts/pilots/dev-factorial",
  "itemVersion": 1,
  "itemsSha256": null,
  "labelFreezeSha256": null,
  "cellsSha256": null,
  "arm": "sha256:4f47f1d2e5b3feecd6e2ce4fb9d62f40f8c9075cbf1bcb19a27cde8b749ffc60",
  "build": null,
  "od9Margin": 0.1
}
```

Arm definition behind the draft digest (draft: the plugin commit is `develop` at drafting time and becomes the
freeze commit; the model is proposed, as for T008):

```json
{
  "pluginCommit": "8d35690f510558574895ae637ef6c52a4a965b7f",
  "host": "claude-code",
  "model": "claude-sonnet-5-5",
  "levers": []
}
```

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
  (pre-run amendment of 2026-12-01, [T001 addendum](evidence/t001-owner-decisions.md#addendum-2026-12-01-gate-b-canary-hit-pre-run-amendment)).
- Null, negative and invalidated results are valid outcomes and are recorded.
