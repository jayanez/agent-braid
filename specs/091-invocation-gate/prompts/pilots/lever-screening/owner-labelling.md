# T018 lever screening: owner labelling (OD-2, guided)

Status: labelled and label-frozen (2026-12-02): the owner agreed with the author on all 120 prompts (κ 1.0). The text below is kept as the record of how the labelling was done.

Before labelling: The item author (an Opus agent) labelled the 120 prompts of `v1/items.json` from the
[labelling rubric](../../../labelling-rubric.md). Your labels are the second set, guided by a blind advisor, and you
adjudicate every prompt where the two differ. Cohen's κ must reach OD-21 (0.6) on each label pair before the label
freeze. No rollout happens until the screening freeze and your own yes line (REQ-035, REQ-045).

The labelling works as for the pilots ([noise pilot runbook](../noise-pilot/owner-labelling.md)): for each prompt the
command shows the advice of a blind Opus advisor (`v1/owner-advice.json`, which saw only the blind packet and the
rubric), then asks the rubric's questions as `y`/`n`; your label follows from your answers. `--lang es` adds the
Spanish reading aid (`v1/owner-advice-es.json`); the English text is authoritative. The advisor marks 4 prompts low
confidence and says why.

## Before you start

- Precondition: the pull request that adds `v1/items.json`, `v1/labels.json` and `v1/owner-packet.json` is merged
  into `develop`.
- Until you finish, keep closed: `plan.json`, `v1/items.json`, `v1/labels.json` and `tests/test_spec091_pilots.py`.
- Type `r` at any question for the rubric's three questions. Type `q` to stop: every answer is saved, and the same
  command continues where you stopped.
- Time: about 60 to 90 minutes for 120 prompts; stopping and continuing is fine.

## The command

Terminal: Terminal.app. Directory: the root of your main agent-braid checkout. Run:

```bash
git fetch -q origin && git worktree add -q ../agent-braid-owner-labels-t018 origin/develop && cd ../agent-braid-owner-labels-t018 && python3.13 -m scripts.spec091_build_items label specs/091-invocation-gate/prompts/pilots/lever-screening --lang es
```

To continue after a stop, from the same root directory:

```bash
cd ../agent-braid-owner-labels-t018 && python3.13 -m scripts.spec091_build_items label specs/091-invocation-gate/prompts/pilots/lever-screening --lang es
```

Review step: type `c` to confirm (there is no other set to label first this time). Then, for each prompt where you
and the author differ, choose the adjudicated label and give a one-line reason.

## Afterwards

Tell the orchestrator "labels done". It commits `v1/labels.json` from the `agent-braid-owner-labels-t018` worktree in
a pull request, runs the label freeze and then the screening freeze.
