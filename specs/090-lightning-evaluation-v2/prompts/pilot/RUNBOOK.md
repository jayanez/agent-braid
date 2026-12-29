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
python3.13 -m scripts.spec090_pilot_run rehearse --run-id rehearsal-1
```

This runs the whole pilot on fake hosts: the 3 arms, 20 prompts, 3 repetitions and anchors. No model is contacted.
The output must show `"unfilled": 0`, `"stop": null` and `"refusal": null`. Rehearsal run ids start with
`rehearsal-`; the real run refuses them, so a rehearsal can never fill a real run's slots. The rehearsal applies the
real run's paid-route check, so it refuses with `paid-route-refused` in a shell that sets a provider route variable
(a Claude Code session sets `ANTHROPIC_API_KEY` and `ANTHROPIC_BASE_URL`, for example). Run it from a plain terminal,
or with the named variables removed for that one command:

```bash
env -u ANTHROPIC_API_KEY -u ANTHROPIC_BASE_URL python3.13 -m scripts.spec090_pilot_run rehearse --run-id rehearsal-1
```

## 2. Pilot freeze (no quota; REQ-039)

Decisions for the owner first:

- the model pin (v4 used `claude-sonnet-5-5`);
- that "shipped" means the `develop` build at the freeze, not the last published release (OD-17 (a); see
  `protocol.md`);
- the measured authoring and freezing time of the 20 prompts, in seconds (c_p).

The T004 to T007 simulation records are fixed files the freeze hashes without a decision: `evidence/sim-gate-a.json`,
`evidence/sim-all-fail.json`, `evidence/sim-selection.json` and `evidence/sim-replay.json` (the T007 decision journal
replay). `--simulation-record TASK=<path>` names another file for a task, if the owner ever needs one.

Precondition: `claude` is installed at the version the run will use, and stays there until the last resume. The run
sets `DISABLE_AUTOUPDATER=1` for its own rollouts, but an interactive Claude Code session on this machine can still
update the shared binary. If it does, the run refuses with `host-pin-mismatch` and needs a re-baseline. So keep
`DISABLE_AUTOUPDATER=1` in your shell profile until the pilot is done. Terminal: any. Directory: the checkout root,
on a new branch:

```bash
git switch -c spec090-t020-pilot-freeze origin/develop && claude --version
```

Then, with the decided model and time:

```bash
python3.13 -m scripts.spec090_pilot_run freeze --plugin-commit "$(git rev-parse origin/develop)" --host-cli-version "$(claude --version | head -n 1)" --model claude-sonnet-5-5 --authoring-seconds <seconds>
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
Directory: the checkout root. The token is the long-lived subscription token that `claude setup-token` prints (run that
in Terminal.app too, if you have none). No provider API key may be set in this shell, or the run refuses with
`paid-route-refused`:

```bash
unset ANTHROPIC_API_KEY OPENAI_API_KEY CODEX_API_KEY GEMINI_API_KEY GOOGLE_API_KEY OPENROUTER_API_KEY AWS_BEARER_TOKEN_BEDROCK ANTHROPIC_BASE_URL && read -rs CLAUDE_CODE_OAUTH_TOKEN && export CLAUDE_CODE_OAUTH_TOKEN
```

If the run still refuses with `paid-route-refused`, its message names the remaining variable to unset.

Since 2026-12-28 this command refuses without the session ledger. Put `python3.13 -m scripts.beta_host_launch --ledger LEDGER
--purpose measurement --route subscription --` in front of `scripts.spec090_pilot_run run ...`, in the place of `python3.13 -m`
(#2054, `scripts/beta_host_launch.py`).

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

## Audit set freeze (T021; no quota)

This step is separate from the pilot and independent of steps 1 to 5. It freezes the gate A audit set
(`prompts/audit.json`, 128 items, OD-5) by sha256. No rollout runs, and no owner yes line is needed because nothing
is scored. The audit set is scored later, once per selected winner and once for its incumbent (REQ-036).

Decision for the owner first: read a sample of `prompts/audit.json` and confirm that the items are fit to freeze.
Every later gate A split, reserve, twin and selection slice is then checked against them.

Precondition: the T021 PR is merged to `develop`. Terminal: any. Directory: the checkout root, on a new branch:

```bash
git fetch origin && git switch -c spec090-t021-audit-freeze origin/develop
```

```bash
python3.13 -m scripts.spec090_freeze freeze-audit
```

It refuses unless `audit.json` equals `origin/develop` and a fresh build of its builder, so only the reviewed,
merged bytes are frozen. It then runs every check of `--check`: the class plan and the 128 items, the product name, the facts and
expectations, the references through the real analyzer, and the leakage checks against SPEC-069, v2, v3, v4, the
pilot and every SPEC-090 slice. It then writes the audit entry of `specs/090-lightning-evaluation-v2/prompts/FREEZE.json`
(content hashes only). Commit that file, open a PR and merge it to `develop`. Afterwards this check must pass:

```bash
python3.13 -m scripts.spec090_freeze --check --require-frozen
```
