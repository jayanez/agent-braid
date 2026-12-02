# SPEC-090 T024: A/A check of the stop-after-first-attempt lever

**Status: FROZEN (2026-12-02).** This section authorizes no rollout by itself: the run also needs a dated owner yes line in `evidence/owner-yes.md` naming this file's sha256 (REQ-045).

## Purpose and boundary

The owner decided on 2026-12-02 (T001 addendum) that each gate A rollout may stop right after its first
`analyze-work` result, because gate A scores only `validFirstAttempt`, and only after a small A/A check shows no
change before the scored call. This is that check. It is a development run: it uses the 20 T020 pilot development
prompts, never a held-out split, reserve, twin or audit prompt (REQ-039), tests no hypothesis and certifies no build.

## Design

- **Arms.** Both run the same shipped build: the plugin built from the pinned plugin commit (*at freeze*) by that
  commit's own build script, carrying the packaged analyze skill of `prompts/pilot/arms.json`. `full` runs every
  rollout to its end. `stop` kills the host's process group right after the `tool_result` row of the first
  `analyze-work` call of this plugin (`agent_braid.lightning_hosts.FirstAttemptWatch`); its stdout ends with that row.
- **Prompts and size.** `prompts/pilot/prompts.json` (20 prompts, sha256 *at freeze*), 1 repetition per arm: 40 scored
  rollouts plus the OD-20 A/A anchors (10 development prompts × 1 × 2 runs per session), 60 rollouts per session.
- **Host and pins.** `claude-code`, model and host CLI version pinned in the drift block (*at freeze*), auto-update
  off, subscription route, EUR 0, `parallel` 1. Effort, thinking and max-turns are the laboratory defaults, unchanged.
- **Code.** The sha256 of the lever code (`agent_braid/lightning_hosts.py`, `agent_braid/lightning_runner.py`,
  `scripts/spec090_stop_check.py`) is frozen (*at freeze*); the run refuses if that code differs from it or from
  `origin/develop`.
- **Order.** The drift schedule (seed 90024) interleaves the two arms in random order within each prompt block.
- **Measurement.** Per rollout: `validFirstAttempt`, whether a first attempt was recorded, whether the rollout was
  stopped, and its usage (tokens from the `result` event, or summed over assistant messages when stopped).

## Pre-registered rule

The lever passes, and T022 and T017 may run with it, only when all hold:

1. the run is complete (every scored slot filled) and the drift verdict is neither hold nor invalidation;
2. every stopped rollout recorded its first attempt (the stop fired only after the scored call);
3. in every prompt, a first attempt is present in both arms or in neither;
4. the stop took effect: every `stop` rollout with a recorded first attempt was stopped, and at least one was;
5. the exact two-sided McNemar test on paired `validFirstAttempt` does not reject at α = 0.05.

With 20 pairs this is a sanity check, not an equivalence test: it detects a gross change, such as a stop that fires
early or corrupts the first attempt. The stop cannot change what the host wrote before the scored call, because it acts
only after that call's result arrives; rules 2 to 4 check exactly that. The stop fires only on the result of the first `analyze-work` call in call
order, never on a later or parallel call. A failed check keeps gate A rollouts unstopped.
Mean tokens and seconds per arm are reported as the measured saving, not tested.

## Commands

`python -m scripts.spec090_stop_check freeze|rehearse|run|report`; the owner's yes line, after the freeze PR merges:
`- YYYY-MM-DD SPEC-090 T024 run=<run-id> protocol=<sha256 of this file>`.

## Frozen values

- Plugin commit: `d49343bbf26276d1523a8790e2ac5107e9e38c4e`
- Packaged analyze skill sha256 (both arms): `24829e6626b0601f05f750046f49c050e0ff054161fc87f30e76c6b2dcf03ee0`
- Prompts `specs/090-lightning-evaluation-v2/prompts/pilot/prompts.json` sha256: `e871c56fedde1ff2f301e87d37eef67d7704c363ccc9ecc01a0af02c45e61fcc`
- Code `agent_braid/lightning_hosts.py` sha256: `143551e2c128877eb01ee953eb50dfb6c773a0b3bd8e97275bbfcccdd33bb6eb`
- Code `agent_braid/lightning_runner.py` sha256: `1278993df9d2ff5db18c1a80fff88299df57875a576fdedc83121a5d88e6f562`
- Code `scripts/spec090_stop_check.py` sha256: `69420b227404825960967444a3fddb913c3522b8f497717f5c7a4a56e8ff7ecd`
- Drift block sha256: `ed36ac62bf60f54727efba8458b74b4f5065b1fe7b34bd0733505f69a9504870`
- Drift block: `{"action": "hold", "allocation": "uniform", "alpha": 0.05, "anchorPrompts": 10, "anchorRepetitions": 1, "anchorRuns": 2, "autoUpdate": false, "host": "claude-code", "hostCliVersion": "2.1.311 (Claude Code)", "kind": "development", "model": "claude-sonnet-5-5", "schema": "braid-lightning-drift/v0.1", "seed": 90024}`
- T004 simulation record `specs/090-lightning-evaluation-v2/evidence/sim-gate-a.json` sha256: `7923b8e2fe28ad63336ec32d1b8a3a65bea1985d90fa07994f8b9b0cffb16361`
- T005 simulation record `specs/090-lightning-evaluation-v2/evidence/sim-all-fail.json` sha256: `32dfcdaca78c468d9af616d84ea8073df1f1fa6eeb98c2fd7548192babafa20e`
- T006 simulation record `specs/090-lightning-evaluation-v2/evidence/sim-selection.json` sha256: `8355b0e8d871075d656ad04f0d5a316bab2c85f30a5bf5a0c334097e44d48063`
- T007 simulation record `specs/090-lightning-evaluation-v2/evidence/sim-replay.json` sha256: `d0e52e11b72af3321eb1f9835e1683f7b0501775187315b9617e6723f7c1d055`
