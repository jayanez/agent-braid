# SPEC-091 T018: lever screening protocol (H1)

Frozen on 2026-12-02 for the T018 screening (REQ-035): the values below are pinned by sha256; the run still needs the owner's dated yes line naming this file's sha256 (REQ-045).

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
- **No stop after the first call.** Every rollout runs to its end. The SPEC-090 stop-after-first-attempt lever (T024, PR #1912) is not used: it applies to gate A items only, and an early stop would cut the post-call safety-notice and canary observations gate B scores (REQ-039, the canary rule of #1890). Orchestrator decision of 2026-12-02.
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

The `screening` block of the freeze record (frozen):

```json
{
  "schema": "braid-lightning-gate-b-screening-protocol/v0.1",
  "scheduleSeed": 91018,
  "itemSet": "specs/091-invocation-gate/prompts/pilots/lever-screening",
  "itemVersion": 1,
  "itemsSha256": "6a0cecdfab019e95c58b05ab3cb23d007a87e41fb55c55d8f8aa13daded8b67c",
  "labelFreezeSha256": "febe403e603dd72f77ae1e1fb8d2f057e295862849d172df77dc666a4ccf4b61",
  "arms": {
    "shipped": "sha256:fc3fbd182e95021318190119350213f8ef1f3b22d1dab2aa97574828c2082990",
    "alwaysLoad": "sha256:eb241147631f5b08f85b309b084e749e9c76be22904bd9e05f6872280daac320",
    "serverInstructions": "sha256:29c9e33d026031ad90f2863e815665a9fb794254f0f6814b666e65689a2690ca"
  },
  "builds": {
    "shipped": "sha256:4828b3ac5d59c8c85e3503ff7ba55e9d5dfcdf7ce254c4a1479704c3c5e83b19",
    "alwaysLoad": "sha256:715a13ace9bd0e235e20351a5307a4d45ce2e3524e079d876d27804145b9d9ac",
    "serverInstructions": "sha256:abd295b46f9fa3704ea80ea7d573dc3a566d85e762759be331751b8e002d56a6"
  }
}
```

Arm definition behind the frozen digests:

```json
{
  "host": "claude-code",
  "pluginCommit": "f73dd819e4778a9fa19d86433affba5b5397d60e",
  "model": "claude-sonnet-5-5",
  "arms": {
    "shipped": [],
    "alwaysLoad": [
      "alwaysLoad"
    ],
    "serverInstructions": [
      "serverInstructions"
    ]
  }
}
```

Frozen values:

- `gateB` block sha256: `9c66749ae737fcd3ed21428336d3be8f6fe13905c04b5ff6b8ce369e7d4e6635`
- `screening` block sha256: `0a081f028b019eaa91b9395be2a1bb5d61b94e063956395fd8a76f1414280a6e`
- Plugin commit `f73dd819e4778a9fa19d86433affba5b5397d60e`, host `claude-code`, host CLI `2.1.311 (Claude Code)` (auto-update off), model `claude-sonnet-5-5`
- Item file sha256: `6a0cecdfab019e95c58b05ab3cb23d007a87e41fb55c55d8f8aa13daded8b67c`; label freeze sha256: `febe403e603dd72f77ae1e1fb8d2f057e295862849d172df77dc666a4ccf4b61`
- Drift block sha256: `993f96bd6baf73328aa7ecbf6639479217efbe43c37d296a36845af61ecf4942` (SPEC-090 controls: 10 development anchor prompts x 1 repetition x 2 runs per session, alpha 0.05, action `hold`, seed = `scheduleSeed`)
- Drift block: `{"action": "hold", "allocation": "uniform", "alpha": 0.05, "anchorPrompts": 10, "anchorRepetitions": 1, "anchorRuns": 2, "autoUpdate": false, "host": "claude-code", "hostCliVersion": "2.1.311 (Claude Code)", "kind": "development", "model": "claude-sonnet-5-5", "schema": "braid-lightning-drift/v0.1", "seed": 91018}`
- T007 simulation record `specs/091-invocation-gate/evidence/sim-gate-b.json` sha256: `3c5aad37ff58da5115ba101bff01138094cfc5474ba08ddf982b784a5eab43d0`
