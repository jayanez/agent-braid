# Agent Braid

<p align="center">
  <img src="reports/assets/agent-braid-concurrency-cover-centered.png"
       alt="Concurrent computational paths crossing, separating and rejoining"
       width="960">
</p>

<p align="center"><strong>Coordinate AI coding agents on evidence, not trust.</strong></p>

<p align="center">
  <a href="https://github.com/jayanez/agent-braid/actions/workflows/validate.yml"><img src="https://github.com/jayanez/agent-braid/actions/workflows/validate.yml/badge.svg?branch=develop" alt="Develop validation"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.12%2B-3776AB" alt="Python 3.12 or newer"></a>
  <a href="ROADMAP.md"><img src="https://img.shields.io/badge/status-research%20alpha-6f42c1" alt="Research alpha"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-AGPL%20%2B%20CC%20BY%20SA-2ea44f" alt="Split software and documentation licenses"></a>
</p>

<p align="center">
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/core%20dependencies-zero-brightgreen" alt="Zero runtime dependencies in the core"></a>
  <a href="docs/tooling/README.md"><img src="https://img.shields.io/badge/MCP-stdio%20server-1f6feb?logo=modelcontextprotocol&logoColor=white" alt="MCP stdio server"></a>
  <a href="docs/tooling/NATIVE_PLUGINS.md"><img src="https://img.shields.io/badge/Codex-native%20plugin-412991?logo=openai&logoColor=white" alt="Native plugin for Codex"></a>
  <a href="docs/tooling/NATIVE_PLUGINS.md"><img src="https://img.shields.io/badge/Claude%20Code-native%20plugin-D97757?logo=anthropic&logoColor=white" alt="Native plugin for Claude Code"></a>
  <a href="docs/tooling/NATIVE_PLUGINS.md"><img src="https://img.shields.io/badge/OpenCode-native%20plugin-211E1E?logo=opencode&logoColor=white" alt="Native plugin for OpenCode"></a>
  <a href="https://github.com/jayanez/agent-braid/tags"><img src="https://img.shields.io/github/v/tag/jayanez/agent-braid?filter=agent-braid--v*&label=plugin" alt="Latest native plugin release tag"></a>
  <a href="docs/tooling/INSTALL.md"><img src="https://img.shields.io/badge/platform-macOS%20%7C%20Linux-lightgrey" alt="macOS and Linux"></a>
  <a href="docs/tooling/TELEMETRY.md"><img src="https://img.shields.io/badge/telemetry-off%20by%20default-success" alt="Telemetry off by default"></a>
  <a href="docs/tooling/SYSTEM_ONE_SHADOW.md"><img src="https://img.shields.io/badge/System%20One-opt--in%20shadow-8250df" alt="Opt-in System One decision layer in shadow mode"></a>
  <a href="docs/tooling/LIGHTNING.md"><img src="https://img.shields.io/badge/Braid%20Lightning-opt--in%20optimization%20lab-f59e0b" alt="Opt-in Braid Lightning optimization laboratory"></a>
</p>

<p align="center">
  <a href="#-quick-start">Quick start</a> ·
  <a href="#-how-it-works">How it works</a> ·
  <a href="#-scientific-foundations">Scientific foundations</a> ·
  <a href="#-documentation">Documentation</a> ·
  <a href="docs/STATUS.md">Project status</a>
</p>

When several AI coding agents work on the same codebase, the hard questions are
not about any single agent. They are about how their work interacts: which
changes touch the same resources, which must happen in a given order, whether a
different order would produce the same result, and what actually happened once
the work landed. Agent hosts usually leave these questions implicit. **Agent
Braid makes them explicit, answers them with checkable evidence and keeps that
evidence after the work is done.**

It treats agent work the way concurrency theory treats operations: as actions
with declared effects on shared state, whose order matters exactly when they do
not commute. Each task is described with **Agent Interaction Metadata (AIM)** —
what it reads, writes and creates, and under which conditions — so conflicts,
dependencies and safe orderings are computed rather than guessed.

Agent Braid also supports an opt-in **System One** decision layer in shadow mode:
an on-device layer meant to answer routine coordination questions from Agent
Braid's own work history, while the exact analysis above (System 2) keeps the final
say. It records structural decision episodes beside each analysis, never changes a
result and never grants authority. Its current state is in [STATUS](docs/STATUS.md).

## ✨ What Agent Braid gives you

- **See interactions before they collide.** An effect graph across agent tasks
  reports conflicts on the same path, or on a path inside another, and the order
  they impose, and answers `unknown` instead of guessing when the declared
  information is not enough.
- **Prove whether order matters.** For small sets of immutable Git commits, every
  admissible order is replayed in isolation and the resulting trees are compared,
  so order independence is observed, not assumed.
- **Execute only what was verified and authorized.** Verified plans run through an
  owned local Git runtime with a one-use operator grant, isolated preparation,
  serial publication and recovery after interruption. Agents can propose; only an
  explicit grant executes.
- **Keep a portable record.** Every result is a versioned report that states its
  inputs, method and limits, so another person or tool can reconstruct and check
  it.
- **Work where the agents already run.** Native plugins for Claude Code, Codex and OpenCode
  and a bounded six-tool stdio MCP server bring the same checks into the agent's
  own loop.
- **Try a decision layer without trusting it.** The opt-in System One shadow mode
  records one structural episode per analysis on this machine, with no names or
  paths, and reports counts only. Confidence never grants authority. See [System One shadow mode](docs/tooling/SYSTEM_ONE_SHADOW.md).
- **Study agent harnesses offline.** The experimental Braid Harness laboratory
  records, verifies and compares harness variants, with no paid route and no
  promotion without a human decision. See
  [Harnessing](docs/tooling/HARNESSING.md).
- **Improve agent guidance from rewards, under human control.** Braid Lightning,
  adapted from [microsoft/agent-lightning](https://github.com/microsoft/agent-lightning)
  (MIT), is an opt-in reinforcement-learning layer that will optimize the guidance
  Agent Braid gives agents from recorded rollouts and verifiable rewards, on your
  host subscription with no extra spend, and promote nothing without a human
  decision. Enable it with `plugin setup --lightning lab` and configure it with
  `lightning init`; what has run so far is in [STATUS](docs/STATUS.md). See
  [Braid Lightning](docs/tooling/LIGHTNING.md).
- **Stay local and minimal.** The core uses only Python's standard library.
  Decision diagnostics, workload forecasting and usage telemetry are opt-in, off
  by default and never leave the machine automatically.

Beyond the core, Agent Braid includes research tools for studying agent work
itself: an offline laboratory for comparing agent-guidance variants, a closed
simulator for workloads with external effects, and evaluation contracts for
measuring real owned work. A read-only activity viewer, **Loom**, runs on
loopback (`agent-braid view serve`): a live dashboard of Claude Code sessions and
subagents, the analysis plans and their predicted collisions, and an Explore 3D
view. Which hosts feed live sessions is in the [viewer guide](docs/tooling/VIEWER.md#hosts). They share the same
rule as everything else: none of them can authorize execution on its own.

## 🚀 Quick start

Install the **native user plugin** for your agent host: it bundles its own
runtime, registers its skills and guides you through selecting repositories.
Git and the selected host (Claude Code, Codex or OpenCode) must already be installed.

> **⚠️ `0.1.0-alpha.9` is withdrawn for new installations (2026-12-24).** The commands below still
> install it. It can answer `independent-candidate` for work that conflicts, so do not use that answer
> as permission to merge or to run work in parallel. See the
> [known defects](docs/tooling/DATA_AND_LICENSE_NOTE.md#4-known-defects-of-alpha9). They are corrected in
> [`0.1.0-alpha.10`](https://github.com/jayanez/agent-braid/releases/tag/agent-braid--v0.1.0-alpha.10),
> a pre-release for a small pilot with Claude Code. Install it by its tag, as the
> [one-page guide](docs/pilot/GUIDE.md) says.

> **⚡ One command, every host on your PATH**
>
> For **macOS arm64** and **Linux x86_64 (glibc 2.28+)**, with the bundled
> runtime: no Python needed. For Claude Code, `0.1.0-alpha.10` needed a download of
> about 109 MiB and about 920 MiB on disk. The installer stops with a message on other platforms
> (macOS x86_64, Linux arm64), and the plugin has not been observed on WSL yet.
> There, use the [Python fallback install](docs/tooling/INSTALL.md).
>
> ```sh
> curl -fsSL \
>   https://raw.githubusercontent.com/jayanez/agent-braid/develop/install.sh \
>   | sh -s -- --host all
> ```
>
> To pin a specific release, add `--ref` with a tag from the
> [tags page](https://github.com/jayanez/agent-braid/tags). `--host all` also
> includes OpenCode when `opencode` is on your PATH, and `--host opencode` installs
> only that host. (`--host both` is a deprecated alias for `codex` + `claude`.)

Prefer the host's own commands? The script runs exactly these
([details](docs/tooling/NATIVE_PLUGINS.md)); they track the `plugin-dist` branch:

**Claude Code**

```sh
claude plugin install agent-braid \
  --marketplace 'https://github.com/jayanez/agent-braid.git#plugin-dist' --scope user
```

**Codex**

```sh
codex plugin marketplace add https://github.com/jayanez/agent-braid.git --ref plugin-dist
codex plugin add agent-braid@agent-braid
```

**OpenCode**

```sh
opencode plugin add 'github:jayanez/agent-braid#plugin-dist::path:plugins/agent-braid'
```

### Then, in three steps

Run `/agent-braid:setup` (it shows a preview and registers nothing until you
confirm; after a registry change, reconnect MCP, or `opencode reload` in OpenCode),
then `/agent-braid:analyze`. The blocks below show the equivalent CLI output from
the same core.

**1. Which tasks collide?** Before anything runs. Two tasks that both write
`README.md` are `conflicting`; two that edit different files are independent:

```bash
agent-braid analyze examples/analysis/file-edits-conflict.json --format text
agent-braid analyze examples/analysis/file-edits-conflict.json --format json
```

```text
edit-readme / edit-readme-intro: conflicting
  - At least one overlapping resource path has a write-like effect.
  constraints: serialize-or-isolate
Execution authorization: false
```

```text
      "sharedResources": [
        "repo://agent-braid/README.md"
      ]
```

`conflicting` means run them one after the other or in isolation; neither result
executes anything. See [Reading an analysis](#reading-an-analysis) for all four
outcomes.

**2. Does order matter? Replayed, not guessed.** For two real Git commits, Agent
Braid applies both admissible orders in isolation and compares the resulting trees
(fixture: [owned Git tutorial](examples/runtime/README.md#create-the-fixture)):

```bash
agent-braid analyze-git "$DEMO_DIR/analysis.json" --format text \
  --provenance-output "$DEMO_DIR/provenance.json"
agent-braid plan-git "$DEMO_DIR/analysis.json" \
  --evidence-output "$DEMO_DIR/replay.json" > "$DEMO_DIR/advisory.json"
```

```text
  "result": "equivalent-observed",
  "schedules": [
    {
      …
      "finalTree": "f4b354863caa9cea99b95422c9dab70465757d87",
      "order": [
        "a",
        "b"
      ],
      …
    },
    {
      …
      "finalTree": "f4b354863caa9cea99b95422c9dab70465757d87",
      "order": [
        "b",
        "a"
      ],
      …
```

Both orders gave the same tree. This covers tracked paths, modes and blobs for
these two commits only; it does not run project tests.

**3. Don't trust it, verify it.** `verify-git` rebuilds the replay from the
repository and `verify` re-checks a portable certificate, recomputing the result
instead of reusing the producer's verdict:

```bash
agent-braid verify-git "$DEMO_DIR/replay.json" --repository "$DEMO_DIR/source"
agent-braid verify examples/contracts/0.2.0-draft/false-verdict.json
agent-braid verify examples/contracts/0.2.0-draft/altered-artifact.json
```

```text
    "schedulesChecked": 2
  …
  "status": "verified"
  "reason": "producer verdict mismatch",
  "status": "rejected"
  "reason": "artifact digest mismatch",
  "status": "rejected"
```

Verifying grants nothing. Execution needs a one-use operator grant bound to the
exact plan digest, issued outside every agent tool, skill and command; the
[owned Git tutorial](examples/runtime/README.md) runs it end to end, from the
grant to a private result you can verify.

*Codex: select the `setup` or `analyze` skill (with `$` or `/skills`); OpenCode
lists the Agent Braid skills and loads them through its skill tool, and offers the
`/agent-braid-setup` and `/agent-braid-reconnect` commands (observed in a live
session). The CLI blocks need the
install from "Use the CLI directly" below (`agent-braid` is `.venv/bin/agent-braid`
there); steps 2 and 3 also need the tutorial fixture that defines `$DEMO_DIR`, and
can be re-run independently.*

**Status of this install path.** Which host and platform combinations have been
observed, and which have not, is recorded with dates and evidence in
[STATUS](docs/STATUS.md#native-plugin-release). The commands above follow the branch
`plugin-dist`, which stays on the withdrawn `0.1.0-alpha.9`. The pilot version is
installed only by its tag: add `--ref agent-braid--v0.1.0-alpha.10` to the installer.

<details>
<summary><strong>Use the CLI directly (Python 3.12+)</strong></summary>

The plugin calls the same command-line core. Use it directly to script checks,
inspect reports or contribute. Five steps, each building on the previous one;
none needs a model, an API key or network access beyond the clone.

**1. Install and check.** A source install in an isolated environment.

```bash
git clone https://github.com/jayanez/agent-braid.git && cd agent-braid
python3 -m venv .venv && .venv/bin/python -m pip install --editable .
.venv/bin/agent-braid --help
```

**2. Can two agent tasks run in parallel?** Each task declares the files it
writes. These two edit different files:

```bash
.venv/bin/agent-braid analyze examples/analysis/file-edits.json --format text
```

```text
Agent Braid analysis sha256:6dfbe9ae999bb0388c62552cc86337d9dffdd5a32620e268684faee37617aafa
Operations: 2  Pairs: 1
edit-readme / edit-roadmap: independent-candidate
  - Complete path-aware footprints are disjoint.
  constraints: requires-execution-contract-before-parallelism
  completeness: declared by the producer, not observed
Execution authorization: false
```

**3. What does a collision look like?** Same two tasks, but both write `README.md`:

```bash
.venv/bin/agent-braid analyze examples/analysis/file-edits-conflict.json --format text
```

```text
Agent Braid analysis sha256:fed8b02ed1e18f666a1a6458ec3ac6dabcd23bb432486f0b3556961dd4ff4233
Operations: 2  Pairs: 1
edit-readme / edit-readme-intro: conflicting
  - At least one overlapping resource path has a write-like effect.
  constraints: serialize-or-isolate
Execution authorization: false
```

`conflicting` tells you to run them one after the other or in isolation. Neither
result executes anything; see [Reading an analysis](#reading-an-analysis) for all
four outcomes.

**4. Check evidence someone else produced.** A replay certificate records that
every admissible order of a small set of changes was replayed and gave the same
result. `verify` re-checks it without trusting the producer:

```bash
.venv/bin/agent-braid verify examples/contracts/0.2.0-draft/replay.json
```

```text
{
  "checkedClaim": { …, "result": "equivalent-observed", "schedulesChecked": 2 },
  "reason": "finite model evidence checked; no execution authorization",
  "status": "verified"
}
```

It holds only for the two orders it checked; it grants no execution permission.

**5. Execute only what was verified.** The [owned Git tutorial](examples/runtime/README.md)
creates two real commits, replays both orders, issues a one-use grant on the
exact plan digest and publishes a private result you can verify.

Requires Python 3.12+; Git analysis/replay and the owned runtime also need Git,
and private execution runs on Linux and macOS with POSIX file locking. Optional
local diagnostics are off by default: [telemetry](docs/tooling/TELEMETRY.md)
(`agent-braid telemetry status`) and
[System One shadow mode](docs/tooling/SYSTEM_ONE_SHADOW.md)
(`agent-braid system-one report`). Every other command is listed in
[Command line](#-command-line).

</details>

<a id="from-analysis-to-a-verified-private-result"></a>

## 🔀 How it works

![Agent Braid as the algebraic concurrency layer: parallel agents in the AI development lifecycle declare tasks; commutation analysis over declared effects and Git replay classifies each pair as independent-candidate (can run in parallel), ordered, conflicting (serialize or isolate) or unknown (keep exclusive ownership); a verified plan runs only after a one-use operator grant on the exact digest, through the owned Git runtime into a private result; telemetry, System One shadow mode, the Harness lab, the Loom viewer and the Braid Lightning optimization lab are opt-in, experimental or in development and cannot authorize execution](docs/assets/agent-braid-overview.svg)

In an AI development lifecycle (AIDLC), several agents plan, build, test and
review the same codebase at once. Agent Braid is the algebraic concurrency layer
between them: it models each agent task as an operation with declared effects on
shared state, works out which operations commute and can run in parallel, and
which need an order or isolation, and keeps the evidence.

Agents keep working in their own host. Agent Braid analyzes what they declare,
and only an operator grant on an exact plan digest can execute anything. Everything
else (telemetry, System One, the Harness laboratory, the Loom viewer and Braid
Lightning) is opt-in
or experimental, and none of it can authorize execution.

<details>
<summary><b>Analysis, authority and the System One shadow path</b></summary>

<br>

<p align="center">
  <img src="docs/assets/agent-braid-system2-system-one.svg" alt="Agent tasks flow through analyze-work, an advisory report and prepare to a one-use operator grant, then execute into a private result repository; a dashed System One shadow path copies each successful analysis into a structural episode, a local private store and a counts-only report, and never returns to the main path">
</p>

1. **Declare.** Agent tasks reach Agent Braid as AIM effect records or immutable Git commits.
2. **Analyze (System 2).** `analyze-work` builds the effect graph or replays Git orders and returns an advisory report: `independent-candidate`, `ordered`, `conflicting` or `unknown`, always with `executionAuthorization: false`.
3. **Prepare.** `prepare` turns a verified plan into an exact plan digest.
4. **Authorize.** Only a one-use operator grant on that exact digest can start execution. This is the authority boundary.
5. **Execute and check.** The owned local Git runtime prepares in isolation, publishes checkpoints serially to a private result repository, and supports `verify` and `recover`.
6. **System One shadow path (opt-in).** After a successful analysis the shadow observer copies the report off the request path into one structural episode (no names, paths or prompts), appends it to a private local store (4 MiB a day, 30 days) and exposes counts through `system-one report`. Nothing flows back into the report, the plan or the grant. See [System One shadow mode](docs/tooling/SYSTEM_ONE_SHADOW.md).

</details>

<details>
<summary><b>Braid Harness laboratory (experimental, offline)</b></summary>

<br>

<p align="center">
  <img src="docs/assets/agent-braid-harness.svg" alt="An admission grant lets harness prepare import a verified candidate into one new private directory; context assembly feeds a deterministic fixture runner with simulated containment; a native backend gate refuses until qualified; a hash-chained attempt journal feeds observation records, verifiers and cost reconciliation, then an evaluation report; promotion needs a human decision that is not delivered yet">
</p>

1. **Admit.** A single-use admission grant lets `harness prepare` import a verified candidate; its only effect is one new private directory.
2. **Attempt.** Context assembly feeds a deterministic fixture runner with `simulated` containment. A native Claude backend (SPEC-065) is built but refuses until it is qualified; after `0.1.0-alpha.10` it is only in a checkout, not in the package.
3. **Record.** Each attempt writes a hash-chained journal and observation records with loss and privacy accounting.
4. **Evaluate.** Verifiers and cost reconciliation produce an evaluation report (`harness evaluation-summary`, `harness compare`).
5. **Promote by human decision only.** No verdict promotes or activates a profile by itself. State of the promotion step: [STATUS](docs/STATUS.md). See [Harnessing](docs/tooling/HARNESSING.md).

</details>

<details>
<summary><b>Braid Lightning optimization layer (opt-in, BL track)</b></summary>

<br>

<p align="center">
  <img src="docs/assets/agent-braid-lightning.svg" alt="The owner opts in with plugin setup --lightning lab and configures a profile with the lightning init wizard; headless Claude Code and OpenCode rollouts on the subscription route are scored by a verifiable reward (schema validity, D4 criteria, canaries), stored as content-free hashed records, and fed to a GEPA or APO optimizer whose candidate guidance is evaluated on a frozen held-out set; only a human promotion through the HAR profile registry ships a skill by hash">
</p>

1. **Opt in.** `plugin setup --lightning lab` records consent; the MCP server never starts a run.
2. **Configure.** `agent-braid lightning init` is a wizard modelled on Agent Lightning's trainer configuration, simplified (no Kubernetes, no GPU trainer): target guidance, hosts, algorithm, budgets and trace consent, with EUR 0 spend, the subscription route and human promotion fixed.
3. **Roll out and reward (BL.1).** Headless host runs are scored by verifiable rewards only; any `*_API_KEY` is refused.
4. **Optimize (BL.2).** GEPA (primary) and APO propose guidance candidates; a preregistered frozen held-out evaluation decides, and a null result is valid.
5. **Promote (BL.3).** Only a human decision through the HAR profile registry ships a candidate, with rollback. Weight-level GRPO on a local GPU is deferred (ADR 0042). Results to date are in [STATUS](docs/STATUS.md). See [Braid Lightning](docs/tooling/LIGHTNING.md) and the [program](specs/070-braid-lightning-foundations/program.md).

</details>

<details>
<summary><b>Loom activity viewer</b></summary>

<br>

**Watch your agents work.** `agent-braid view serve` opens **Loom**, a read-only
dashboard on your own machine: each Claude Code session and subagent is a live
thread, the analysis plans show where agents may collide, and an Explore 3D view
shows the same lanes in depth.

<p align="center">
  <img src="docs/assets/agent-braid-loom-viewer.png" alt="The Loom viewer dashboard in dark mode: a Now sentence (&quot;4 agents running across 4 sessions, 2 possible collisions across 3 plans, none observed&quot;), four KPI tiles, filter chips, the live loom with one thread per Claude Code session and its subagents on a real time axis, and the details rail">
</p>

Watch the same synthetic session in the [delegation overview](docs/assets/loom-delegation-replay.mp4) and the [timeline-only walkthrough](docs/assets/loom-timeline-replay.mp4). Both use the [bundled replay](examples/view/delegation.jsonl). Open a tool event to inspect its evidence.

1. **Start it.** `agent-braid view serve` binds `127.0.0.1` only and prints a single-use link; `agent-braid view open` prints a new link for another browser without a restart.
2. **Connect Claude Code.** `agent-braid view env --host claude --port <port>` prints observational hooks to merge into your user settings (it writes nothing). Each session and subagent becomes a thread on the live loom, with tool calls as beads and stated tool durations shown live only.
3. **See plans.** The plugin's `analyze-work` reports appear as plan maps: operations in dependency order, with "may collide", "must wait" and "independent" pairs. No time is invented for a plan.
4. **Explore.** The Explore 3D view shows the same lanes in depth, with camera presets and fly-to-selected.

The viewer is experimental and read-only, keeps no access log and makes no speedup claim; every event carries `executionAuthorization: false`. Supported hosts and limits: [hosts](docs/tooling/VIEWER.md#hosts). Guide: [docs/tooling/VIEWER.md](docs/tooling/VIEWER.md); spec: [SPEC-061](specs/061-activity-viewer/spec.md).

</details>

Diagram sources live next to the images in [`docs/assets/`](docs/assets/): a small
Python generator for the overview and Archify JSON for the drill-downs; the earlier private-result flow stays available as a
[Mermaid diagram](reports/assets/agent-braid-private-result-flow.mmd).

<a id="reading-an-analysis"></a>

### Reading an analysis

A report describes evidence about the inputs and declared effects it actually
observed. `independent-candidate` means complete footprints show no write
conflict in that domain; an execution contract is still required. `ordered`
records an explicit dependency path. `conflicting` means two operations touch
the same path, or one path inside the other, and at least one of them writes
it. `unknown` means coverage, adapter semantics or the path strings (letter
case, globs, mixed schemes) do not justify a stronger result. None is an
execution verdict.

Paths are compared as text under rule set `path-overlap-footprints-v2`.
Reports written before 2026-12-24 name `exact-resource-footprints-v1`, which
compared resource strings for equality only; the two are not comparable.

Reports bind inputs, name the rule set and method, retain assumptions and
point-of-use constraints, and set `executionAuthorization: false`. See the
[analysis contract](schemas/0.1.0-alpha/analysis-report.schema.json) and
[AIM draft 0.2](docs/architecture/DRAFT_0_2.md).

<a id="cli-reference"></a>

## 🛠 Command line

The command surface is visible here; `agent-braid <command> --help` lists each
command's required artifacts, destinations and acknowledgements.

| Command | Purpose |
| --- | --- |
| `analyze`, `analyze-trace`, `analyze-git` | Analyze AIM records, explicitly mapped trace metadata, or stable Git snapshots with provenance. |
| `verify` | Verify a bounded certificate bundle. |
| `plan-git`, `verify-git`, `verify-plan` | Produce and reconstruct bounded Git replay evidence and advisory plans. |
| `prototype-git` | Compare isolated patch preparation with serial scratch integration in disposable state. |
| `propose-exchange`, `verify-exchange` | Produce and regenerate restricted anchored-sequence exchange evidence. |
| `prepare-git-run`, `execute-git-run`, `recover-git-run`, `verify-git-run` | Experimental: prepare, explicitly authorize, recover or verify the bounded local Git runtime. |
| `prepare-policy-run`, `verify-policy-plan`, `grant-policy-run`, `execute-policy-run`, `inspect-policy-run`, `recover-policy-run` | Experimental: prepare (serial unless you give `--mode parallel`) and reconstruct an operator policy, issue a digest-bound grant, then execute or inspect/recover the private result. |
| `system-one capabilities`, `system-one decide` | Experimental: inspect or run opt-in offline synthetic decision diagnostics. |
| `system-one report`, `system-one purge` | Count or delete the episodes recorded by the opt-in System One shadow mode (SPEC-066); both accept `--telemetry local`. |
| `forecast capabilities`, `forecast predict`, `forecast advice`, `forecast inspect`, `forecast export`, `forecast serve-mcp` | Experimental: run opt-in local numeric forecasts and heuristic advice, or serve them over a read-only stdio MCP transport. |
| `telemetry status`, `telemetry report`, `telemetry export`, `telemetry merge`, `telemetry purge`, `telemetry audit-logs` | Inspect, move or clear default-off local numeric telemetry; `purge` deletes only with `--yes`; `audit-logs` is a read-only comparison of the plugin's host MCP logs with the local store. |
| `plugin setup` (including `--prune-stale`), `plugin discover`, `plugin doctor`, `plugin workspaces`, `plugin serve` | Configure and diagnose the native user plugin and its workspace registry; `--prune-stale` previews removing deleted worktree roots and unsafe registrations. |
| `lightning init`, `lightning validate`, `lightning status`, `lightning purge`, `lightning run`, `lightning report` | Configure and inspect the opt-in Braid Lightning optimization laboratory; plan (`--dry-run`) or run rollouts with a verifiable reward (`--fake-hosts`, or real hosts on the subscription route after `plugin setup --lightning lab`); report per-host results; delete runs. |
| `tooling` | Experimental portable local AI tooling surface. |

System One shadow mode is off by default. After `plugin setup --system-one shadow` (or `python -E -P -m agent_braid.tooling_mcp --system-one shadow` for the standalone server) and a reconnect, each successful `analyze-work` call also appends one closed-vocabulary structural episode to `~/.local/share/agent-braid/system-one/`, with 30 UTC dates retained and no upload; the write runs on a background worker, off the request path, and is dropped when that worker is busy. Episodes include structural features (per-side effect kinds, resource classes and path-shape counts) and per-repository salted pseudonymous resource hashes; the salt and episodes stay on this machine and `system-one purge` removes both. Every MCP envelope stays byte-identical, the reference backend only abstains, and no execution authority changes.

The analyzer/runtime contract is `0.1.0-alpha` and AIM and certificate contracts
are `0.2.0-draft`. The package version is `0.1.0a3` ([pyproject.toml](pyproject.toml); current release state in
[STATUS](docs/STATUS.md)). The native plugin is versioned separately: the latest release is on the
[tags page](https://github.com/jayanez/agent-braid/tags) and in the plugin badge
above, and the rollback target is in [NATIVE_PLUGINS.md](docs/tooling/NATIVE_PLUGINS.md);
`plugin-status` reports the package as `version` and the plugin as `pluginVersion`. The public CLI does not
expose source-ref promotion, arbitrary repository code execution, or provider
calls through the owned runtime.


## 🧪 Scientific foundations

Agent Braid is also a research programme with a clear question. It draws on
algebraic models of concurrency — commutation, confluence and the
order-independence of independent actions — and takes inspiration from the
**Yang–Baxter equation**, which characterises when different orderings of pairwise
exchanges lead to the same outcome. The project does **not** assume that such
structure exists in AI agent work: it investigates which classes of agent
interactions admit it, starting from finite, checkable cases such as the
`anchored-sequence-v1` structured exchange and its bounded braid-relation
controls. Yang–Baxter is a source of **inspiration** today, not a proved theorem
about agents.

Every claim is earned by defining its objects, operators, equivalence relation,
domain and evidence. Claims distinguish analogy, hypothesis, heuristic, empirical,
exhaustive-finite and formal results. Finite replay and structural checks support
only their declared domains; they establish neither production safety,
hidden-effect completeness, general confluence nor a general Yang–Baxter theorem.
Assurance labels are [compatibility classes](docs/architecture/ASSURANCE_LEVELS.md),
with the property, method, observation and execution contract stated separately. Results are tied to frozen candidates, and negative results are
published alongside positive ones: the runtime evaluation, for example, did not
demonstrate a useful parallel speedup, and the project says so. The
[Constitution](CONSTITUTION.md) is the normative authority; start with
[claim discipline](docs/theory/CLAIM_DISCIPLINE.md),
[operational semantics](docs/theory/OPERATIONAL_SEMANTICS.md),
[structured exchange semantics](docs/theory/STRUCTURED_EXCHANGE.md) and the
[mathematical foundations](MATHEMATICAL_FOUNDATIONS.md).

## 📚 Documentation

| Your next step | Start here |
| --- | --- |
| Build and verify a local result | [Owned Git tutorial](examples/runtime/README.md) · [Installation](docs/tooling/INSTALL.md) |
| Use it from Codex or Claude Code | [Native plugins](docs/tooling/NATIVE_PLUGINS.md) · [AI tooling guide](docs/tooling/README.md) |
| Understand architecture and limits | [Architecture](ARCHITECTURE.md) · [Git replay](docs/architecture/GIT_REPLAY.md) · [ADRs](docs/adr/) |
| Consume portable artifacts | [AIM](docs/architecture/AGENT_INTERACTION_METADATA.md) · [Certificates](docs/architecture/CONFLUENCE_CERTIFICATE.md) · [Schemas](schemas/) |
| Explore the laboratories | [Harnessing](docs/tooling/HARNESSING.md) · [Braid Lightning](docs/tooling/LIGHTNING.md) · [Activity viewer spec](specs/061-activity-viewer/spec.md) · [System One](docs/system-one/README.md) |
| Turn on optional local diagnostics | [Telemetry](docs/tooling/TELEMETRY.md) · [System One shadow mode](docs/tooling/SYSTEM_ONE_SHADOW.md) · [Forecast operations](docs/forecast/OPERATIONS.md) |
| Reproduce experiments | [Bounded laboratory](research/lab/README.md) · [Experiment protocol](docs/experiments/PROTOCOL.md) · [External reproduction](docs/releases/EXTERNAL_REPRODUCTION.md) |
| Explore the research programme | [Research](RESEARCH.md) · [Mathematical foundations](MATHEMATICAL_FOUNDATIONS.md) · [References](research/REFERENCES.md) |
| Follow progress and direction | [Project status](docs/STATUS.md) · [Roadmap](ROADMAP.md) · [Documentation map](docs/README.md) · [Open-tooling strategy](docs/strategy/OPEN_TOOLING_STRATEGY.md) |
| Contribute under the project rules | [Contributing](CONTRIBUTING.md) · [Governance](GOVERNANCE.md) · [Terminology](TERMINOLOGY.md) |

## 🤝 Contributing

Contributions are welcome in bounded adapters, reproducible controls,
counterexamples, interoperability, concurrency semantics, Git internals and
precise documentation. Read [CONTRIBUTING.md](CONTRIBUTING.md) for the
development setup and validation profiles, and use [SECURITY.md](SECURITY.md) to
report vulnerabilities.

```bash
.venv/bin/python -m pip install -r requirements-dev.txt -r requirements-speckit.txt
.venv/bin/python -m scripts.restore_public_spec_history
.venv/bin/python -m scripts.validate_change --base develop --profile quick
```

<details>
<summary><strong>Repository map</strong></summary>

```text
agent_braid/   Analyzer, Git replay, structured exchange, private runtime and MCP
docs/          Architecture, ADRs, operational guides, theory and release records (map: docs/README.md)
examples/      Portable fixtures, positive/negative controls and runtime tutorial
research/      Finite laboratory, hypotheses, benchmarks, counterexamples and radar
schemas/       Versioned machine-readable contracts
scripts/       Validation, capture, reproduction, profiling and tracking tools
specs/         Feature plans, frozen evidence, assurance and review records
```

</details>

<a id="citation-and-licensing"></a>

## 📄 Citation and licensing

Cite the relevant release or frozen evidence record alongside the repository;
machine-readable metadata is in [CITATION.cff](CITATION.cff).

Copyright © 2026 Juan Antonio Yáñez García. Software, schemas, executable examples
and automation use [AGPL-3.0-only](LICENSES/AGPL-3.0-only.txt); documentation and
research use [CC-BY-SA-4.0](LICENSES/CC-BY-SA-4.0.txt). The [license map](LICENSE),
[attribution notices](NOTICE) and [trademark policy](TRADEMARKS.md) define the
applicable terms and project identity.
