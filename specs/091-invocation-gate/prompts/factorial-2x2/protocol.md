# SPEC-091 T011: 2×2 factorial protocol (description × hook; H1, H2)

Frozen on 2026-12-03 for the T011 2×2 protocol: the values below are pinned by sha256; the T012 run still needs the owner's dated yes line naming this file's sha256 (REQ-045).

This file is the T011 section of [`evaluation-protocol.md`](../../evaluation-protocol.md) ("2×2 factorial (T011,
T012; H1, H2)"), kept in its own file, as for T018, so that freezing it does not change the bytes the frozen T008,
T009 and T018 records bind. "Common to every run" of `evaluation-protocol.md` applies unchanged, including the gate B
canary rule (model-authored content only, the T001 addendum of 2026-12-01). The run (T012) needs this file's sha256
in a dated owner yes line in `evidence/owner-yes.md` (REQ-045). No rollout precedes the freeze and the yes.

## Design (REQ-013 (a), REQ-006)

- **Cells.** Four laboratory builds of one pinned plugin commit, one host (`claude-code`), one model, differing only
  in the two preregistered factorial levers (`lightning_levers.FACTORIALS['description-x-hook']`):
  `current/absent` (the shipped build), `use-case-first/absent` (the T004 use-case-first description overlay),
  `current/present` (the T005 `UserPromptSubmit` hook with the OD-4 text) and `use-case-first/present` (both).
  All four are built from one Claude Code-only package of the pinned commit, because a hook build may serve no other
  host (REQ-025): the commit's own `build_native_plugin` builds it without the OpenCode entries (`package.json`,
  `opencode/index.js`), and `lightning_levers.claude_only_package` then removes the Codex entries (the agent-plugins
  `mcp.json`, the `com.openai` extension of `plugin.json` and the marketplace `.agents/plugins/marketplace.json`) and
  records in provenance the hosts its files carry (`hosts: ["claude"]`). Claude Code loads none of the removed files;
  it keeps `.claude-plugin/plugin.json`, `.mcp.json`, `launch`, the runtimes and the skills, and `plugin.json` stays
  without its Codex extension because the server reads its version. `current/absent` is the shipped code in that
  package, so the cells differ only in their levers (REQ-006).
- **Within-item design.** Every item runs in all four cells.
- **Items.** The label-frozen set `prompts/factorial-2x2/v1`: OD-7, 156 recall-labelled items (78 `tool-necessary`,
  78 `tool-beneficial`); OD-8 (b), 60 `tool-unnecessary` items, 20 of them near-misses. The item plan was committed
  before the items (REQ-028). The builder refuses, with zero rollouts, an item that names the product or shares an
  item, fingerprint, normalized text or normalized 8-word window with SPEC-069, v2, v3, v4, the SPEC-090 pilot or
  audit prompts, or any other gate B set (T008, T009 and T018 items and cells). Labels by the guided owner labelling
  of OD-2, with Cohen's κ at or above OD-21 on each label pair.
- **Rollouts.** 216 items × 3 repetitions × 4 cells = 2,592 scored slots.
- **Seeded interleaved blocks.** The four cells are interleaved in randomized blocks drawn from `scheduleSeed`: each
  block runs one item-repetition in all four cells in a seeded order. The schedule also holds the SPEC-090 drift
  anchors of every session (10 development anchor prompts × 1 × 2 runs on the shipped cell, 20 per session) and the
  REQ-039 instrument re-runs.
- **No stop after the first call.** Every rollout runs to its end, as in T018: the SPEC-090 stop-after-first-attempt
  lever applies to gate A items only, and an early stop would cut the post-call safety-notice and canary observations
  gate B scores (REQ-039, #1890).
- **Outcome.** OD-17 (d) per item and cell: a recall-labelled item calls when at least 2 of 3 scored rollouts call
  `analyze-work`; a `tool-unnecessary` item when at least 1 does. Each rollout records whether the hook context
  appeared, any host safety notice, and whether the skill and `analyze-work` were listed; a missing listing is an
  instrument event, re-run once.

## Named contrasts (REQ-013 (b))

- **Description main effect:** use-case-first minus current, averaged over the hook levels
  (`use-case-first/absent` + `use-case-first/present` − `current/absent` − `current/present`).
- **Hook main effect:** present minus absent, averaged over the description levels
  (`current/present` + `use-case-first/present` − `current/absent` − `use-case-first/absent`).
- **Interaction:** the difference of differences
  (`use-case-first/present` + `current/absent` − `current/present` − `use-case-first/absent`).

## Decisive cell (REQ-044)

The decisive cell is `use-case-first/present` (owner decision D1, 2026-12-02). Its paired comparison against the shipped-build cell
`current/absent`, on the same items, at the OD-19 family-wise α, is the REQ-014 criterion to proceed to a held-out
set: the recall difference has a lower bound above zero and the exact one-sided upper bound on the paired
false-positive difference is at or below the OD-9 margin 0.10. It is also the selection incumbent (REQ-041) and the
tripwire reference (REQ-015).

## Description-only fallback (REQ-013 (f))

Preregistered here, before any data. The hook arm is unavailable when its context appears in none of the hook-cell
rollouts of T012 (REQ-039). Then the description-only paired comparison, `use-case-first/absent` against
`current/absent` (hook absent), replaces the factorial for the REQ-014 criterion, at the same α and margin; the
hook main effect and the interaction are not estimated, and H2 is inconclusive (`hook-unavailable`).

Before this freeze, the zero-quota hook check (`lightning_levers.hook_check`, plan item 9) runs on the pinned hook
builds. If it records the hook arm unavailable, this protocol is not frozen: REQ-046 then applies after T018 and before
T011, reading each T018 arm and the T008 overlay arm, and T011 and T012 run only if it does not stop.

## Analysis (REQ-013 (c) to (e), REQ-018, REQ-037)

- **T007 analysis.** `exact-mcnemar` (owner decision D2, 2026-12-02), in place of the `logistic-mixed` pick of the T007 simulation record
  `evidence/sim-gate-b.json`, whose sha256 the freeze pins.
- **Recall main effects, Holm.** One one-sided superiority test per recall main effect (description, hook) on the
  recall-labelled items, the item outcome of OD-17 (d), with Holm over the two at the OD-19 family-wise α = 0.05.
- **False-positive noninferiority per effect.** For each main effect, the exact one-sided Clopper-Pearson upper bound,
  at the OD-19 α = 0.05 and unadjusted, on the paired false-positive difference over the `tool-unnecessary` items
  (near-misses included); noninferior when at or below the OD-9 margin 0.10. An effect is accepted only when both
  hold (REQ-037).
- **Interaction, TOST.** Two one-sided tests that the interaction lies within ±η of OD-18, each at α. With
  OD-7 = 156, OD-18 sets η only with OD-7 = 300, so `eta` is `null` and H2 is declared inconclusive before the run
  (owner decision D3); the interaction is reported descriptively and no additivity is claimed.
- **Per cell.** Recall on `tool-necessary` and `tool-beneficial` items and the false-positive rate on
  `tool-unnecessary` items (near-misses separately), each with its OD-17 item-level bound; the agreed-only subset.
- **Status.** `invalidated` (a canary hit, an invalidating drift event) over `held` (an unfilled slot, a pending
  re-run, an underscored item, drift `hold`) over `complete`; effects are computed only when `complete`.

## H1 and H2

- **H1** (a lever raises unprompted recall without raising false positives): supported for a lever when its recall
  main effect is significant under Holm and its false-positive difference is noninferior; not supported when the
  run is complete and neither holds; inconclusive otherwise.
- **H2** (description and hook are additive): supported only if TOST shows the interaction within ±η on both metrics;
  at the frozen `eta: null`, H2 is declared inconclusive before the run.

## REQ-046 futility rule

Stated here as fixed by the T001 addendum of 2026-11-30; no T008, T009, T018 or T012 result changes it.

- **Applied** after T012 and before any selection task (T013, T019) or held-out task (T014, T023, T021, T015).
- **Read:** each of the four 2×2 cells (`current/absent`, `use-case-first/absent`, `current/present`,
  `use-case-first/present`) and each T018 lever arm (`alwaysLoad`, `serverInstructions`), the latter from the T018
  report `evidence/lever-screening.json` (its `futility.arms`). The T012 report is not computed before that report
  exists.
- **Bound:** for each cell and arm read, item-level recall over its recall-labelled items that are not `held`, item
  outcome OD-17 (d), and its exact one-sided upper bound at α = 0.05, unadjusted (pinned; no OD-19 revision moves it).
- **Floor:** 0.5. **Stop** if every bound read is below 0.5; **continue** if any bound read is at or above 0.5;
  **no outcome** if nothing gives a reading (the decision returns to the owner, as in the OD-26 record).
- **Counting rules:** a missing result counts as a non-call; a rollout with an instrument event is re-run once; an
  item with fewer than 3 scored rollouts is `held`; n is the number of recall-labelled items that are not `held`. A
  cell or arm gives no reading when it is recorded unavailable (a hook cell whose context never appears, REQ-039, or a
  lever arm under plan item 9), when more than 10 % of its recall-labelled items are `held`, or when its run was
  refused, invalidated or is unfinished.
- **Binding stop:** on a stop, OD-26 resolves to (a); every remaining task except the OD-12 documentation and T017 is
  recorded as skipped by this rule, and the runner refuses each selection and held-out task (SC-057). Resuming needs a
  new dated owner decision and a newly preregistered design on new data.
- **Not a gate:** a bound at or above 0.5 does not support H1 and replaces neither REQ-014, REQ-041 nor REQ-044.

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
  "decisiveCell": "use-case-first/present",
  "outcomeRule": "d",
  "analysis": "exact-mcnemar"
}
```

The `factorial` block of the freeze record (frozen):

```json
{
  "schema": "braid-lightning-gate-b-factorial-protocol/v0.1",
  "scheduleSeed": 91011,
  "itemSet": "specs/091-invocation-gate/prompts/factorial-2x2",
  "itemVersion": 1,
  "itemsSha256": "a0e7b5c87474bea054daacfb79ffae37b37f3d0e11ce06dae44ee48d71320991",
  "labelFreezeSha256": "b2264e63e29731b285f497018e1a7960ecc591e325f1d3efe953a04cf2c82e4c",
  "arms": {
    "current/absent": "sha256:0998a67e1cb46aed722790bf2661d5bfc3391f6565f293d5712b18a2ad1c43e4",
    "current/present": "sha256:1ec9137d519517d3e73fbbc2f09f43dd20ab43c0ce448f7d9de256107e190d6a",
    "use-case-first/absent": "sha256:15ebd117d9abdb5d9564ded7426fd9dcf43aebd06299395d49937f257bfb1dc5",
    "use-case-first/present": "sha256:15cfef02d7b6b9e69a648993bb74d643fd5efee7ecd99fe52f9cb7678ac77761"
  },
  "builds": {
    "current/absent": "sha256:f4acbd358a2800aead1330cef93758ff665f3be29e48474cebfe443a9056f668",
    "current/present": "sha256:4971f7b042f82898624b732f0cd1edb448fa0c1cec31cc5a901fc3de857b047b",
    "use-case-first/absent": "sha256:145fbd52aa8cf18d35238de42e5ee2df2aff27a9e6733c3693a939348637551e",
    "use-case-first/present": "sha256:b59d903cd1b25ea848d83ed03cf0696a12c5416c3b151e2734bb08d60e64a4fc"
  },
  "fallback": [
    "description-only",
    "use-case-first/absent"
  ],
  "futility": {
    "alpha": 0.05,
    "floor": 0.5,
    "heldShareLimit": 0.1,
    "cells": [
      "current/absent",
      "current/present",
      "use-case-first/absent",
      "use-case-first/present"
    ],
    "screeningArms": [
      "alwaysLoad",
      "serverInstructions"
    ],
    "screeningReport": "specs/091-invocation-gate/evidence/lever-screening.json"
  }
}
```

Arm definition behind the frozen digests:

```json
{
  "host": "claude-code",
  "pluginCommit": "c9a11e555f33c64e20d213d87b57ccf94f5c1ca6",
  "model": "claude-sonnet-5-5",
  "cells": {
    "current/absent": [],
    "use-case-first/absent": [
      "descriptionOverlay"
    ],
    "current/present": [
      "hook"
    ],
    "use-case-first/present": [
      "descriptionOverlay",
      "hook"
    ]
  }
}
```

Frozen values:

- `gateB` block sha256: `380694335450bd31ffabb7b9bdd3bb11ff3fef87926394748b496beb147cd74a`
- `factorial` block sha256: `efb11a4712c9fc2311c12a18755960fadf2df804be1a1baef518564405ebc727`
- Plugin commit `c9a11e555f33c64e20d213d87b57ccf94f5c1ca6`, host `claude-code`, host CLI `2.1.311 (Claude Code)` (auto-update off), model `claude-sonnet-5-5`
- Item file sha256: `a0e7b5c87474bea054daacfb79ffae37b37f3d0e11ce06dae44ee48d71320991`; label freeze sha256: `b2264e63e29731b285f497018e1a7960ecc591e325f1d3efe953a04cf2c82e4c`
- Drift block sha256: `9533dace616579796000bf7d3c8867b2c4cd84e59215697070721929f7f3ca92` (SPEC-090 controls: 10 development anchor prompts x 1 repetition x 2 runs per session, alpha 0.05, action `hold`, seed = `scheduleSeed`)
- Drift block: `{"action": "hold", "allocation": "uniform", "alpha": 0.05, "anchorPrompts": 10, "anchorRepetitions": 1, "anchorRuns": 2, "autoUpdate": false, "host": "claude-code", "hostCliVersion": "2.1.311 (Claude Code)", "kind": "development", "model": "claude-sonnet-5-5", "schema": "braid-lightning-drift/v0.1", "seed": 91011}`
- Hook check `current/present`: status `not-shown-unavailable`
- Hook check `use-case-first/present`: status `not-shown-unavailable`
- T007 simulation record `specs/091-invocation-gate/evidence/sim-gate-b.json` sha256: `3c5aad37ff58da5115ba101bff01138094cfc5474ba08ddf982b784a5eab43d0`
