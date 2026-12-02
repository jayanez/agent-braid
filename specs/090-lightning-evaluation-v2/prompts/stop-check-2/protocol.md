# SPEC-090 T024 v2: corrected A/A check of the stop-after-first-attempt lever

**Status: DRAFT, NOT FROZEN.** Nothing here authorizes a rollout. The freeze (`python -m scripts.spec090_stop_check_2
freeze`) fills the last section on a develop commit; the run also needs a dated owner yes line in
`evidence/owner-yes.md` naming this file's sha256 (REQ-045).

## Why a second check

The first check (`prompts/stop-check/`, run `spec090-stop-check-1`, report `evidence/stop-check.json`) is a recorded
outcome and is never rescored. Its outcomes were equal (`validFirstAttempt` 12/20 in both arms, discordant 1/1,
McNemar p = 1.0; mean output tokens 2,278 → 127, mean duration 19.7 s → 10.0 s), but it failed (`passed: false`) on
one rule only: a first attempt had to be present in both arms or in neither for every prompt. In PILOT-08 and
PILOT-13 the stop arm never called `analyze-work`, so the stop never fired; both full-arm rollouts were invalid anyway.
That rule compared two independent rollouts and penalized ordinary randomness before the first call, which the stop
cannot cause: it acts only after that call's result. On 2026-12-02 the owner chose a corrected, better-powered rerun
(option B: if it passes, T016 is re-frozen to name this protocol; T001 addendum of that date). This protocol replaces
the presence rule with an equivalence test on more prompts and adds a direct check of the scored bytes.
The owner stated on 2026-12-02 that they accept extra time and quota when it buys reliability; the margin and the
size below were chosen under that stated preference (orchestrator decision of 2026-12-02, relayed to this track).

## Purpose and boundary

A development run of 100 fresh development prompts. It uses no held-out split, reserve, twin or audit prompt
(REQ-039), tests no hypothesis and certifies no build. It decides only whether gate A rollouts may stop right after
their first `analyze-work` result.

## Design

- **Arms.** Both run the same shipped build: the plugin built from the pinned plugin commit (*at freeze*) by that
  commit's own build script, carrying the packaged analyze skill of `prompts/pilot/arms.json`. `full` runs every
  rollout to its end. `stop` kills the host's process group right after the `tool_result` row of the first
  `analyze-work` call of this plugin (`agent_braid.lightning_hosts.FirstAttemptWatch`); its stdout ends with that row.
- **Replayed stop (full arm).** After each `full` rollout is scored, the runner replays the stop on its finished stdout
  (`lightning_hosts.first_attempt_cut`: every line up to and including the one on which the same watch fires), scores
  that prefix by the same rules, and records in the rollout metadata (`firstAttemptCut`) whether the watch fired,
  whether the first parsed attempt is byte-identical (canonical JSON) and whether `validFirstAttempt` is unchanged.
  It changes nothing the rollout records or scores.
- **Prompts.** `prompts/stop-check-2/prompts.json`: 100 items built by `scripts/spec090_build_stop_check.py` (seed
  90124) on the T020 pilot class plan times five (20 disjoint-parallel, 15 overlap-write, 15 dependency-order,
  10 read-only-shared, 20 kind-choice-probe, 10 analyze-tempting, 10 git-branch), with templates of this set only. Every
  item names the product (REQ-043); its expectation follows from its facts by the SPEC-078 rule; no fact pattern of
  v2, v3, v4, the pilot, the audit set or the gate A pool is reused; and no item shares its identifier, normalized
  text, content fingerprint or a normalized 8-word window with SPEC-069, v2, v3, v4 or any other SPEC-090 prompt set
  (`python -m scripts.spec090_build_stop_check --check`, zero rollouts).
- **Size.** 1 repetition per arm: 200 scored rollouts plus the OD-20 A/A anchors (10 development prompts × 1 × 2 runs
  per session): 220 rollouts in one complete session.
- **Host and pins.** `claude-code`, model and host CLI version pinned in the drift block (*at freeze*, the T016 pins),
  auto-update off, subscription route, EUR 0, `parallel` 1. Effort, thinking and max-turns are the laboratory
  defaults, unchanged.
- **Code.** The sha256 of `agent_braid/lightning_hosts.py`, `agent_braid/lightning_runner.py`,
  `agent_braid/lightning_store.py`, `agent_braid/lightning_schema.py`, `agent_braid/lightning_reward.py`,
  `scripts/spec090_build_stop_check.py` and `scripts/spec090_stop_check_2.py` is
  frozen (*at freeze*); the run refuses if that code differs from it or from `origin/develop`.
- **Order.** The drift schedule (seed 90025) interleaves the two arms in random order within each prompt block.
- **Measurement.** Per rollout: `validFirstAttempt`, whether a first attempt was recorded, whether the rollout was
  stopped, the replayed-stop record (full arm) and usage (tokens from the `result` event, or summed over assistant
  messages when stopped). A prompt where an arm made no `analyze-work` call counts as invalid for that arm; it never
  fails the check by itself.

## Pre-registered rule

Let b be the prompts valid in `full` only and c those valid in `stop` only, over n = 100 pairs, and
d = (c − b) / n. The primary statistical test is equivalence of the paired `validFirstAttempt` rates by two one-sided
tests (TOST), each at α = 0.05, with margin δ = 0.15: the Agresti–Min interval (0.5 added to each cell of the paired
table: b' = b + 0.5, c' = c + 0.5, n' = n + 2, d' = (c' − b') / n', half-width k·√(((b' + c') / n' − d'²) / n'))
must lie strictly inside (−0.15, +0.15). The critical value k = 2.08 is calibrated exactly, not taken from the normal
approximation: it is the smallest value from 1.64 upward in steps of 0.01 whose worst-case probability of declaring
equivalence at a true difference of exactly ±0.15, over every discordance rate on a 0.005 grid, is at most 0.05
(computed by full multinomial enumeration; worst case 0.030).

**Size by power.** With no true difference, the exact probability of passing the primary at n = 100 is 1.00, 0.98,
0.92, 0.80 and 0.51 at discordance rates 0.05, 0.10, 0.15, 0.20 and 0.30. The first check showed 2 discordant pairs
of 20 (0.10). n = 100 (the pilot class plan × 5) is the smallest multiple of 20 with power at least 0.90 at discordance
up to 0.15: n = 60 gives 0.899 at 0.10 and 0.76 at 0.15, and n = 80 gives 0.96 and 0.86. With 40 pairs the same margin
would give only 0.59 at 0.10.

**Primary mechanical guard.** Check 4 (the replayed stop) is the direct test that the stop leaves the scored first
attempt and its validity untouched; the equivalence test guards against a gross shift the replay could not see (a
stop arm that behaves differently before its first call). The report also counts audited full rollouts whose watch
never fired (`fullArmCutNotFired`); any such rollout fails check 4.

The lever **passes**, and after the T016 re-freeze T022 and T017 may run with it, only when all hold:

1. **complete**: every one of the 200 scored slots is filled and the drift verdict is neither hold nor invalidation;
2. **stoppedAfterRecordedAttempt**: every stopped `stop` rollout recorded a first attempt;
3. **stopEffective**: every `stop` rollout with a recorded first attempt was stopped, and at least one was;
4. **fullArmCutUnchanged**: every `full` rollout with a recorded first attempt has a replayed-stop record in which
   the watch fired, the first parsed attempt is byte-identical and `validFirstAttempt` is unchanged (scored with the
   prefix's own canary count); a missing replay record, including one whose replay failed, or a recorded first
   attempt on which the watch never fired (the watch and the parser disagree), fails this check;
5. **equivalent**: the interval above lies strictly inside (−0.15, +0.15).

It **fails** if any of the five is false; then gate A rollouts stay unstopped and T016 is not re-frozen for the
lever. A `full` rollout that was stopped refuses the report (`stop-check-arm-mixed`). Mean tokens and seconds per arm
are reported as the measured saving, not tested.

## Commands

`python -m scripts.spec090_stop_check_2 freeze|rehearse|run|report`; run id `spec090-stop-check-2`; the owner's yes
line, after the freeze PR merges: `- YYYY-MM-DD SPEC-090 T024 run=spec090-stop-check-2 protocol=<sha256 of this file>`.

## Frozen values (*at freeze*)
