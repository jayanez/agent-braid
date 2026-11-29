# SPEC-090 T020 gate A noise pilot: owner runbook

The owner decides, signs in and says yes; every other step is one command. Nothing here has run yet. No step spends
quota before step 4, and step 4 refuses unless steps 2 and 3 are done.

| Step | Who | Spends quota | Command |
| --- | --- | --- | --- |
| 1. Rehearse | owner or orchestrator | no | `rehearse` |
| 2. Pilot freeze | owner decides the values; orchestrator commits | no | `freeze` |
| 3. Owner yes | owner only | no | one line in `evidence/owner-yes.md` |
| 4. Run (and resume) | owner | yes, about 200 rollouts | `run` |
| 5. Report | owner or orchestrator | no | `report --write` |

## Preconditions for every step

- The T020 PRs (session driver, pilot material, this runbook) are merged to `develop`.
- `python3.13` is on the PATH.
- Each command runs from the root of an Agent Braid checkout at `origin/develop`, for example
  `~/Repos/Personal/agent-braid`. Prepare it with:

```bash
cd ~/Repos/Personal/agent-braid && git fetch origin && git switch --detach origin/develop
```

## 1. Rehearse (no quota)

Precondition: none beyond the above. Terminal: any. Directory: the checkout root.

```bash
python3.13 -m scripts.spec090_pilot_run rehearse --run-id spec090-pilot-rehearsal-1
```

This runs the whole pilot on fake hosts: the 3 arms, 20 prompts, 3 repetitions and anchors. No model is contacted.
The output must show `"unfilled": 0`, `"stop": null` and `"refusal": null`.

## 2. Pilot freeze (no quota; REQ-039)

Decisions for the owner first:

- the model pin (v4 used `claude-sonnet-5-5`);
- the measured authoring and freezing time of the 20 prompts, in seconds (c_p);
- which file is the T007 simulation record. T007 merged without an evidence file, so the freeze refuses until one is
  named.

Precondition: `claude` is installed, auto-update off, at the version the run will use. Terminal: any. Directory: the
checkout root, on a new branch:

```bash
git switch -c spec090-t020-pilot-freeze origin/develop && claude --version
```

Then, with the exact `claude --version` line, the decided model, the time and the T007 record:

```bash
python3.13 -m scripts.spec090_pilot_run freeze --plugin-commit "$(git rev-parse origin/develop)" --host-cli-version "<claude --version line>" --model claude-sonnet-5-5 --authoring-seconds <seconds> --simulation-record T007=<path>
```

It checks the prompts (zero rollouts), the references, the OD-21 digests and the analyze skill at the plugin commit.
It then writes the frozen values into `prompts/pilot/protocol.md` and writes `prompts/pilot/FREEZE.json`, and prints
the protocol sha256. Commit both files, open a PR and merge it to `develop`. The freeze records content hashes only,
so a squash merge keeps it valid.

## 3. Owner yes (owner only; REQ-045)

Precondition: the freeze PR is merged. Only the owner writes this line, with today's date and the protocol sha256
that step 2 printed, in `specs/090-lightning-evaluation-v2/evidence/owner-yes.md`:

```text
- YYYY-MM-DD SPEC-090 T020 run=spec090-pilot-1 protocol=<protocol sha256>
```

Commit it through a PR so the yes is on `develop`. The run id in the line is the one step 4 uses.

## 4. Run (quota: about 200 rollouts)

Preconditions: steps 2 and 3 are on `develop`, and the checkout is at `origin/develop` (see above). The run checks
the gate first, then the pilot freeze, then that the frozen bytes equal `origin/develop`. Only then does it build the
arms and start rollouts.

Terminal: your own Terminal.app, because the subscription token is read there and never shown or pasted in a chat.
Directory: the checkout root.

```bash
read -rs CLAUDE_CODE_OAUTH_TOKEN && export CLAUDE_CODE_OAUTH_TOKEN
```

```bash
python3.13 -m scripts.spec090_pilot_run run --run-id spec090-pilot-1
```

**What one session runs:** 180 scored rollouts plus 20 A/A anchor rollouts (OD-20), sequentially. At the observed
8.5 to 17.9 s per rollout, that is about 30 to 60 minutes.

**Resume:** if the output shows a `stop` (a quota stop, for example) or `"unfilled"` above 0, run the same command
again later on the same host and model. It fills only the unfilled slots.

**Hold:** if it shows `"action": "hold"`, the A/A anchors drifted (OD-19). Ask the orchestrator for the re-baseline;
do not resume.

## 5. Report (no quota)

Precondition: the run is complete. Terminal: any. Directory: the checkout root.

```bash
python3.13 -m scripts.spec090_pilot_run report --run-id spec090-pilot-1 --write
```

This writes `specs/090-lightning-evaluation-v2/evidence/noise-pilot.json` (SC-037), including the sizing input that
T019 reads. Commit it through a PR. Any outcome is a valid outcome. If the sizing input is refused (for example, ρ
undefined), no default size is substituted, and the owner decides the next step.
