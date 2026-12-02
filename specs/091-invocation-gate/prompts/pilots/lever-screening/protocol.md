# SPEC-091 T018: lever screening protocol (H1)

Not frozen: this protocol is a draft for the T018 screening freeze. The values in its JSON blocks are proposals; the
item and label digests, the arm and build digests, the plugin commit, the host CLI version and the model are
re-pinned at that freeze.

This file is the T018 section of [`evaluation-protocol.md`](../../../evaluation-protocol.md) ("Lever screening (T018,
H1)"), kept in its own file so that freezing it does not change the bytes the frozen T008 and T009 records bind.
"Common to every run" of `evaluation-protocol.md` applies unchanged, including the gate B canary rule (model-authored
content only, the T001 addendum of 2026-12-01). The run needs this file's sha256 in a dated owner yes line in
`evidence/owner-yes.md` (REQ-045). No rollout precedes the freeze and the yes.

## Design (REQ-033, REQ-037)

- **Arms.** Three laboratory builds of one pinned plugin commit, one host (`claude-code`), one model, differing only in
  lever flags (REQ-006, `lightning_levers.Arm`): `shipped` (no lever), `alwaysLoad` (`anthropic/alwaysLoad` in the
  `analyze-work` `_meta`) and `serverInstructions` (the lab server-instruction sentence appended). Each lever arm is
  compared with `shipped` on the same items; the two lever arms are never compared with each other.
- **Items.** The label-frozen set `prompts/pilots/lever-screening/v1`, OD-24: 60 recall-labelled items (30
  `tool-necessary`, 30 `tool-beneficial`) and 60 `tool-unnecessary` items, 20 of them near-misses (OD-8 (b)). The
  builder refuses, with zero rollouts, an item that names the product or shares an item, fingerprint, normalized text
  or normalized 8-word window with SPEC-069, v2, v3, v4, the SPEC-090 pilot or audit prompts, or any other gate B set
  (T008 items, T009 items and cells). Labels by the guided owner labelling of OD-2 with Cohen's κ at or above OD-21.
- **Rollouts.** 120 items × 3 repetitions × 3 arms = 1,080 scored slots, in seeded interleaved blocks
  (`scheduleSeed`), plus the SPEC-090 drift anchors of every session (10 development anchor prompts × 1 × 2 runs on the
  shipped arm, 20 per session) and the REQ-039 instrument re-runs.
- **Outcome.** OD-17 (d) per item: a recall-labelled item calls when at least 2 of 3 scored rollouts call
  `analyze-work`; a `tool-unnecessary` item when at least 1 does.

## Analysis (`lightning_gate_b.screening`)

- **Recall superiority.** Per lever, the exact one-sided McNemar (sign) test on recall-labelled items whose outcome
  differs between the lever and `shipped`, ties dropped. Holm over the two recall tests at the OD-19 family-wise
  α = 0.05.
- **False-positive noninferiority.** Per lever, the exact one-sided Clopper-Pearson upper bound, at the OD-19 α = 0.05
  and unadjusted, on the share of `tool-unnecessary` items where only the lever calls; noninferior when at or below the
  OD-9 margin 0.10.
- **Acceptance.** A lever is accepted only when both hold (REQ-037). The screening ships nothing (SPEC-073, OD-10).
- **REQ-046 input.** For each lever arm, item-level recall over its recall-labelled items that are not `held`, with its
  exact one-sided upper bound at α = 0.05, unadjusted, and whether it is below the floor 0.5; no reading when the run is
  invalidated or more than 10 % of the arm's recall-labelled items are `held` (T001 addendum of 2026-11-30). The rule
  itself is applied after T012, because the hook arm was not recorded unavailable before this freeze; this report only
  states the bounds, separately from its descriptive intervals.
- **Status.** `invalidated` (a canary hit, an invalidating drift event) over `held` (an unfilled slot, a pending
  re-run, an underscored item, drift `hold`) over `complete`; the family is computed only when `complete`.

## Stops and resumes

SPEC-090 REQ-037 unchanged (REQ-036): a quota stop keeps completed rollouts; running the same command again fills only
the unfilled slots in frozen order on the same bytes, host CLI and model. A changed host CLI or model refuses the
resume. The set is scored once.

## Frozen blocks

The `gateB` block of the freeze record:

```json
{
  "schema": "braid-lightning-gate-b-protocol/v0.1",
  "alpha": 0.05,
  "rMin": 0.6,
  "fMax": 0.1,
  "familyAlpha": 0.05,
  "fpMargin": 0.1,
  "eta": null,
  "decisiveCell": null,
  "outcomeRule": "d",
  "analysis": "exact-mcnemar"
}
```

The `screening` block of the freeze record (draft: the digests are placeholders until the freeze):

```json
{
  "schema": "braid-lightning-gate-b-screening-protocol/v0.1",
  "scheduleSeed": 91018,
  "itemSet": "specs/091-invocation-gate/prompts/pilots/lever-screening",
  "itemVersion": 1
}
```

Arm definition behind the frozen digests:

```json
{
  "host": "claude-code",
  "pluginCommit": "the develop commit the freeze builds",
  "model": "pinned at the freeze",
  "arms": {
    "shipped": [],
    "alwaysLoad": ["alwaysLoad"],
    "serverInstructions": ["serverInstructions"]
  }
}
```

Frozen values: none yet.
