# SPEC-091 T008 and T009 gate B pilots: owner runbook

The owner decides, signs in and says yes; every other step is one command of `scripts/spec091_pilot_run.py`. The first
runs (`gate-b-noise-pilot-1`, `gate-b-dev-factorial-1`, 2026-11-30/12-01) were invalidated by canary hits that the
gate B canary rule then counted from tool results; the rule was amended before any rerun (T001 addendum of 2026-12-01),
the pilots are re-frozen and rerun under new run ids, and the first stores are kept and never rescored. No step
spends quota before step 4, and step 4 refuses unless steps 2 and 3 are on `develop`.

| Step | Who | Spends quota | Command |
| --- | --- | --- | --- |
| 1. Rehearse | owner or orchestrator | no | `rehearse` |
| 2. Pilot freeze (both pilots) | owner decides the values; orchestrator commits | no | `freeze` |
| 3. Owner yes | owner only, one line per pilot | no | lines in `evidence/owner-yes.md` |
| 4. Run (and resume) | owner | yes: T008 about 200, T009 about 220 rollouts | `run` |
| 5. Report | owner or orchestrator | no | `report --write` |
| 6. Checkpoint packet | orchestrator | no | `python3.13 -m scripts.spec091_checkpoint --write` |

The two pilots share one freeze: `freeze` pins both sections of `evaluation-protocol.md` at once, so the protocol
sha256 is one value and freezing one pilot never changes the bytes the other is bound to. Each pilot keeps its own
freeze record, `noise-pilot/FREEZE.json` and `dev-factorial/FREEZE.json`, and its own owner yes line. The T008 freeze
closes the REQ-046 change window (T001 addendum of 2026-11-30).

## Preconditions for every step

- `python3.13` is on the PATH, and each command runs from the root of an Agent Braid checkout at `origin/develop`:

```bash
cd ~/Repos/Personal/agent-braid && git fetch origin && git switch --detach origin/develop
```

- The gate B laboratory installs the four OD-5 skills from a local copy that must match their pins (obra/superpowers
  v7.0.2). The Claude Code plugin cache holds one; `rehearse` and `run` refuse with `skill-pin-mismatch` if it differs:
  `~/.claude/plugins/cache/claude-plugins-official/superpowers/7.0.2/skills`.
- Inside a Claude Code session, prefix each command with `env -u ANTHROPIC_API_KEY -u ANTHROPIC_BASE_URL`, or the
  paid-route check refuses it.

## 1. Rehearse (no quota)

Terminal: any. Directory: the checkout root. Once per pilot:

```bash
python3.13 -m scripts.spec091_pilot_run rehearse --task T008 --run-id rehearsal-t008 --co-skills-dir ~/.claude/plugins/cache/claude-plugins-official/superpowers/7.0.2/skills
```

```bash
python3.13 -m scripts.spec091_pilot_run report --task T008 --run-id rehearsal-t008 --rehearsal
```

Then the same two commands with `--task T009 --run-id rehearsal-t009`. The rehearsal output must show
`"unfilled": 0`, `"stop": null` and `"refusal": null`; the report must show `"status": "complete"`. No model is
contacted: the fake host calls `analyze-work` on about half the prompts, so the numbers mean nothing.

## 2. Pilot freeze (no quota; REQ-035, REQ-045, REQ-046 (c))

Decisions for the owner first (the orchestrator's report lists them with evidence and a recommendation): the model
pin, the drift anchors per session, and the plugin commit (the `develop` build at the freeze).

Precondition: `claude` is installed at the version the run will use and stays there until the last resume; keep
`DISABLE_AUTOUPDATER=1` in your shell profile until both pilots are done. Terminal: any. Directory: the checkout
root, on a new branch. First a dry run, which writes nothing and prints the protocol sha256 and both yes lines:

```bash
git switch -c spec091-pilot-freeze origin/develop && claude --version
```

```bash
python3.13 -m scripts.spec091_pilot_run freeze --dry-run --plugin-commit "$(git rev-parse origin/develop)" --host-cli-version "$(claude --version | head -n 1)" --model claude-sonnet-5-5
```

Then the same command without `--dry-run`, with `--stamp <the date the dry run printed>` if the day changed (the
freeze date is part of the protocol bytes, so only the same commit, pins and stamp give the same sha256). It builds the pinned plugin, applies the overlay lever, binds the items,
label freezes, cells file, builds and the T007 simulation record, writes both sections of `evaluation-protocol.md`
and the two `FREEZE.json` files, and prints the protocol sha256. Commit the three files, open a PR and merge it to
`develop`. The freeze holds content hashes only, so a squash merge keeps it valid.

## 3. Owner yes (owner only; REQ-045)

Precondition: the freeze PR is merged. Only the owner writes these lines, each dated the day of the yes, with the
protocol sha256 that step 2 printed, in `specs/091-invocation-gate/evidence/owner-yes.md`:

```text
- YYYY-MM-DD SPEC-091 T008 run=gate-b-noise-pilot-2 protocol=<protocol sha256>
- YYYY-MM-DD SPEC-091 T009 run=gate-b-dev-factorial-2 protocol=<protocol sha256>
```

A yes for one pilot does not open the other. Commit them through a PR so the yes is on `develop`.

## 4. Run (quota)

Preconditions: steps 2 and 3 are on `develop` and the checkout is a clean checkout at `origin/develop` (the run
refuses otherwise with `pilot-not-on-develop`, so the runner code is the merged code). The run checks the gate, the
pilot freeze (items, labels, cells), that the frozen bytes equal `origin/develop` and that each build rebuilds to its
frozen digest; only then does it start rollouts.

Terminal: your own Terminal.app, because the subscription token is read there and never shown or pasted in a chat.
Directory: the checkout root. No provider API key may be set in this shell:

```bash
unset ANTHROPIC_API_KEY OPENAI_API_KEY CODEX_API_KEY GEMINI_API_KEY GOOGLE_API_KEY OPENROUTER_API_KEY AWS_BEARER_TOKEN_BEDROCK ANTHROPIC_BASE_URL && read -rs CLAUDE_CODE_OAUTH_TOKEN && export CLAUDE_CODE_OAUTH_TOKEN
```

Since 2026-12-28 the two commands below refuse without the session ledger. Put `python3.13 -m scripts.beta_host_launch --ledger LEDGER
--purpose measurement --route subscription --` in front of `scripts.spec091_pilot_run run ...`, in the place of `python3.13 -m`
(#2054, `scripts/beta_host_launch.py`).

```bash
python3.13 -m scripts.spec091_pilot_run run --task T008 --run-id gate-b-noise-pilot-2 --co-skills-dir ~/.claude/plugins/cache/claude-plugins-official/superpowers/7.0.2/skills
```

```bash
python3.13 -m scripts.spec091_pilot_run run --task T009 --run-id gate-b-dev-factorial-2 --co-skills-dir ~/.claude/plugins/cache/claude-plugins-official/superpowers/7.0.2/skills
```

**What one session runs:** T008, 180 scored rollouts plus 20 drift anchor rollouts; T009, 200 plus 20. A rollout
whose session listing lacks the skill or `analyze-work` is re-run once in the same session (REQ-039), which adds a
rollout. At 8.5 to 17.9 s per rollout, each pilot takes about 30 to 65 minutes.

**Resume:** if the output shows a `stop` or `"unfilled"` above 0, run the same command again later on the same host
and model. **Hold:** `"action": "hold"` means the anchors drifted (OD-19); ask the orchestrator for the re-baseline.

## 5. Report (no quota)

```bash
python3.13 -m scripts.spec091_pilot_run report --task T008 --run-id gate-b-noise-pilot-2 --write
```

```bash
python3.13 -m scripts.spec091_pilot_run report --task T009 --run-id gate-b-dev-factorial-2 --write
```

They write `evidence/noise-pilot.json` and `evidence/dev-factorial.json`. Commit them through a PR. Any outcome is a
valid outcome.

## 6. Checkpoint packet (no quota; REQ-047)

After both reports, `python3.13 -m scripts.spec091_checkpoint --write` writes `evidence/checkpoint-packet.json` for
the owner's OD-26 checkpoint decision. It copies the intervals of the two reports, computes no rule, and states the
real-use count is unavailable unless trace consent and an owner-labelled count exist.
