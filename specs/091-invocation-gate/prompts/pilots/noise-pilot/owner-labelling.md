# Gate B noise pilot: owner labelling (OD-2)

Status: waiting for the owner. The item author (an Opus agent) has labelled the 20 prompts of `v1/items.json`
from the [labelling rubric](../../../labelling-rubric.md). Your labels are the second, independent set, and you
adjudicate every prompt where the two differ. No rollout happens until the pilot freeze and your own yes line
(REQ-035, REQ-045).

## Order with the development factorial

The development factorial's 25 prompts ([runbook](../dev-factorial/owner-labelling.md)) resemble several of
these, and each labelling shows you the author's labels once you confirm your own. So that neither set of your
labels has seen the author's, label both sets before you confirm either:

1. Label these 20 prompts with the command below and type `q` at the review step: your labels are saved and
   nothing of the author's is shown. Do not type `c` yet.
2. Once the orchestrator tells you the development factorial packet is merged, label its 25 prompts and type `q`
   at its review step.
3. Run each continue command (not the first command again): confirm with `c` and adjudicate, this noise pilot first.
   When the development factorial's review comes up, you have just seen the author's noise pilot labels: type
   `c` without changing any label. If you want to change one, confirm anyway and say which when you report; the
   protocol then records it as a change made after seeing the author's labels.

## Before you start

- Precondition: the pull request that adds `v1/items.json`, `v1/labels.json` and `v1/owner-packet.json` is
  merged into `develop`.
- Until you finish, keep these closed: `plan.json`, `v1/items.json`, `v1/labels.json` and
  `tests/test_spec091_pilots.py`. They show the planned classes and the author's labels. The command shows only
  the blind packet (prompts under opaque references, in a seeded order) until you confirm your labels.
- Type `r` at any question to see the rubric's three questions, quoted from the rubric file.
- Time: about 20 to 30 minutes. Type `q` at any question to stop; every answer is saved at once, and the same
  command continues where you stopped.

## The command

Terminal: Terminal.app. Directory: the root of your main agent-braid checkout. Run:

```bash
git fetch -q origin && git worktree add -q ../agent-braid-owner-labels origin/develop && cd ../agent-braid-owner-labels && python3.13 -m scripts.spec091_build_items label specs/091-invocation-gate/prompts/pilots/noise-pilot
```

To continue after a stop, from the same root directory:

```bash
cd ../agent-braid-owner-labels && python3.13 -m scripts.spec091_build_items label specs/091-invocation-gate/prompts/pilots/noise-pilot
```

## What it asks

1. For each of the 20 prompts: `1` tool-necessary, `2` tool-beneficial or `3` tool-unnecessary. Label the
   request as written, as the rubric says.
2. A review of your 20 labels: type a number to change that label, `c` to confirm, or `q` to stop. Nothing of
   the author's is shown before you confirm. On the first pass type `q` here (see the order above).
3. After you confirm, the command shows the author's labels. For each prompt where you and the author differ,
   it asks for the adjudicated label and a one-line reason.

## Afterwards

Tell the orchestrator "labels done". It commits `v1/labels.json` from the `agent-braid-owner-labels` worktree in
a pull request and runs the label freeze.
