# T011 2×2 factorial: owner labelling (OD-2, guided)

Status: labelled and label-frozen (2026-12-03): the owner agreed with the author on all 216 prompts (κ 1.0). The text below is kept as the record of how the labelling was done.

Before labelling: the item author (an Opus agent) labelled the 216 prompts of `v1/items.json` from the
[labelling rubric](../../labelling-rubric.md). Your labels are the second set, guided by a blind advisor, and you
adjudicate every prompt where the two differ. Cohen's κ must reach OD-21 (0.6) on each label pair before the label
freeze. No rollout happens until the 2×2 freeze and your own yes line (REQ-035, REQ-045); the run (T012) also waits
for the T018 report, which the REQ-046 futility rule reads.

The labelling works as for T018 ([lever screening runbook](../pilots/lever-screening/owner-labelling.md)): for each
prompt the command shows the advice of a blind Opus advisor (`v1/owner-advice.json`, which saw only the blind packet
and the rubric), then asks the rubric's questions as `y`/`n`; your label follows from your answers. `--lang es` adds
the Spanish reading aid (`v1/owner-advice-es.json`); the English text is authoritative.

## Before you start

- Precondition: the pull request that adds `v1/items.json`, `v1/labels.json` and `v1/owner-packet.json` is merged
  into `develop`.
- Until you finish, keep closed: `plan.json`, `v1/items.json`, `v1/labels.json` and the
  tests.
- Type `r` at any question for the rubric's three questions. Type `q` to stop: every answer is saved, and the same
  command continues where you stopped.
- Time: about 2 to 2.5 hours for 216 prompts; stopping and continuing is fine.

## The command

Terminal: Terminal.app, any directory. Absolute paths only (in T018 a relative path put the worktree in the wrong
place). Run:

```bash
git -C /Users/juanyanez/Repos/Personal/agent-braid fetch -q origin && git -C /Users/juanyanez/Repos/Personal/agent-braid worktree add -q /Users/juanyanez/Repos/Personal/agent-braid-owner-labels-t011 origin/develop && cd /Users/juanyanez/Repos/Personal/agent-braid-owner-labels-t011 && python3.13 -m scripts.spec091_build_items label specs/091-invocation-gate/prompts/factorial-2x2 --lang es
```

To continue after a stop:

```bash
cd /Users/juanyanez/Repos/Personal/agent-braid-owner-labels-t011 && python3.13 -m scripts.spec091_build_items label specs/091-invocation-gate/prompts/factorial-2x2 --lang es
```

Review step: type `c` to confirm. Then, for each prompt where you and the author differ, choose the adjudicated label
and give a one-line reason.

## Afterwards

Tell the orchestrator "labels done". It commits `v1/labels.json` from the `agent-braid-owner-labels-t011` worktree in
a pull request, runs the label freeze and then the 2×2 freeze (after the owner decisions D1 and D2 of `protocol.md`).
