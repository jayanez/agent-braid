# Gate B noise pilot: owner labelling (OD-2)

Status: labelled and label-frozen (2026-11-30). The owner labelled guided, with the Spanish reading aid, and agreed with the author on every prompt; `v1/FREEZE.json` binds the labels, the advice and the reading aid (Cohen's κ 1.0, which here mostly measures agreement between the author and the advisor the owner followed). Remaining before any rollout: the pilot protocol freeze and the owner's yes line. The text below is kept as the record of how the labelling was done.

Before labelling: The item author (an Opus agent) has labelled the 20 prompts of `v1/items.json`
from the [labelling rubric](../../../labelling-rubric.md). Your labels are the second set, guided by a blind advisor (see below), and you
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

## Guided labelling (OD-2 addendum of 2026-11-30)

At the owner's request the labelling is guided ([record](../../../evidence/t001-owner-decisions.md#addendum-2026-11-30-od-2-changed-to-guided-owner-labelling)).
`v1/owner-advice.json` holds, for each prompt, the answers of a blind Opus advisor that saw only these prompts and
the rubric: never the planned classes or the author's labels. For each prompt the command shows that advice, then
asks the rubric's questions one at a time as `y` (yes) or `n` (no), and your label follows from your answers:

- Q1 interacting work, `n`: `tool-unnecessary`, and nothing more is asked.
- Q2 missing fact, `y`: `tool-necessary`.
- Q3 requested record: `y` gives `tool-beneficial`, `n` gives `tool-unnecessary`.

You may answer differently from the advisor; when its confidence is low it says why. Your answers are recorded.

`--lang es` (in the commands below) asks in Spanish and, from `v1/owner-advice-es.json`, shows a Spanish
translation of each prompt, of the advisor's reasons and of the rubric's label section beside the English. The
English text is authoritative; the translation is a reading aid, made by a separate Opus agent from the packet, the
advice and the rubric only, and the freeze binds it because you read it. Answer `s` or `y` for yes, `n` for no.
Labels are recorded in English. Without `--lang es` the command asks in English and shows no translation.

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
git fetch -q origin && git worktree add -q ../agent-braid-owner-labels origin/develop && cd ../agent-braid-owner-labels && python3.13 -m scripts.spec091_build_items label specs/091-invocation-gate/prompts/pilots/noise-pilot --lang es
```

To continue after a stop, from the same root directory:

```bash
cd ../agent-braid-owner-labels && python3.13 -m scripts.spec091_build_items label specs/091-invocation-gate/prompts/pilots/noise-pilot --lang es
```

## What it asks

1. For each of the 20 prompts: the advisor's recommendation, then the rubric's questions as `y`/`n` (see
   above). Label the request as written, as the rubric says.
2. A review of your 20 labels, each with the advisor's: type a number to answer that prompt's questions again,
   `c` to confirm, or `q` to stop. Nothing of the author's is shown before you confirm. On the first pass type
   `q` here (see the order above).
3. After you confirm, the command shows the author's labels. For each prompt where you and the author differ,
   it shows the advice again and asks for the adjudicated label (`1`, `2` or `3`) and a one-line reason. The
   orchestrator can give you its recommendation for each one.

## Afterwards

Tell the orchestrator "labels done". It commits `v1/labels.json` from the `agent-braid-owner-labels` worktree in
a pull request and runs the label freeze.
