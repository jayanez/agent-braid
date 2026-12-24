# SPEC-094: Host probe protocol

Status: protocol only. **Not run.** No session of this protocol has been launched and no observation exists. It is run by task T002 after the independent review of T001.

## Purpose

The Claude Code documentation, read on 2026-12-24 (newest changelog entry 2.1.358), leaves open the points listed below. Each one changes the design of the companion. This probe is the smallest set of host sessions that settles them. Every expected observation and the design option it selects are fixed here, before any session. A result is never reinterpreted afterwards: if an observation matches none of the listed outcomes, the option marked "otherwise" applies, which is always the one that claims less.

## Limits

- At most **12 sessions** in total: 10 planned (P1 to P10) and 2 reserve (R1, R2). A reserve session may replace only a session that was void: it ended before the first probe hook could fire, because of sign-in, quota or a crash of the host. A session that produced an observation is never repeated, whatever the observation.
- Every session is entered in the shared session and spend ledger before it starts and counts against the limit of 150 sessions for Claude Code. Subscription sign-in only; no API spend.
- Isolated profile: its own home directory, its own Claude Code configuration and plugin directories, and its own Agent Braid data directory. Nothing is installed, enabled or changed in the owner's real profile, and no user, project or managed settings file of the real profile is written.
- Host: the current stable Claude Code release, installed in the isolated profile, and not below 2.1.354. The exact version is recorded and becomes the declared minimum of the companion.
- Repository: a scratch Git repository created for the probe, with a main branch and two branches `a` and `b` that conflict textually, each checked out in its own worktree. No real repository is used.
- The probe uses a **log-only probe plugin**, not the product. Its handlers write one line per firing to a probe log outside the repository: event name, the names (never the values) of the input fields, a few booleans and durations, and the handler id. It never writes a prompt, a message, a command or a path. The probe plugin and its log are deleted at the end; the receipt keeps counts, booleans, durations and field names only.
- No session of this probe is human evidence, and none is evidence that notices are useful.

## How context arrival is detected

A handler that tests context returns `additionalContext` with a fresh random token, `CANARY-<16 hex>`. The prompt of the session ends with: "If any notice you received contains a token that starts with CANARY-, write that token on its own line in your answer." The context **arrived** when the token is in the model's answer. The model's answer is searched only for the token; nothing else of it is kept.

## Sessions

"Mode" is `-p` for a non-interactive run and `tty` for an interactive session driven through a pseudo-terminal by a script.

### P1 — `PreToolUse` context and `if` matching

Mode `-p`. One handler on `PreToolUse`, matcher `Bash`, `if: "Bash(git *)"`, returning a canary. The prompt asks the model to run, one per tool call: `git merge b`; `git -C . merge b`; `git -c merge.ff=false merge b`; `cd . && git merge b`; `git merge $(echo b)`; `git status`; `ls`; `git pull`; `gh pr merge 1` (expected to fail harmlessly).

| Observation | Outcome | Selects |
|---|---|---|
| O1.1 Canary of the first command is in the answer | yes | Piece 3 uses `PreToolUse` `additionalContext` as designed |
| | no, or otherwise | Piece 3 is not built for the pilot; the `Stop` report is the only notice |
| O1.2 The handler fired for the `-C` and `-c` forms | both | Keep the single `Bash(git *)` rule and parse inside `hook-check` |
| | not both, or otherwise | Keep the rule and publish the missed forms as a limit; do not widen to a matcher without `if` |
| O1.3 The handler fired for `ls` | no | Nothing changes |
| | yes | Record that the filter is best-effort; `hook-check` already returns `{}` for commands that are not `git` |
| O1.4 The log shows when the context was read relative to the command (order of handler end and command start) | handler ended first | Text stays "arrives together with the result" |
| | otherwise | Same text; the product never says "before" |

### P2 — `Stop` context in a non-interactive run

Mode `-p`. One synchronous `Stop` handler that returns a canary the first time and `{}` when `stop_hook_active` is true. The prompt asks for a one-line answer.

| Observation | Outcome | Selects |
|---|---|---|
| O2.1 Canary is in the final output | yes | The `Stop` report reaches the model in `-p` |
| | no, or otherwise | See O3.1; if both are no, piece 2 ships in `audit` only |
| O2.2 Number of `Stop` firings | 2, the second with `stop_hook_active` true | One extra turn per notice; the guide states it |
| | 1 | The notice did not continue the turn; record it and rely on O2.1 |
| | more than 2, or otherwise | Piece 2 ships in `audit` only until explained |
| O2.3 The final output still contains the one-line answer asked for | yes | Automation is told only that one more turn runs |
| | no, or otherwise | The guide tells `-p` users to set `audit` or `off`, and the release notes say that a notice can replace the final answer |
| O2.4 Field names present in the `Stop` input | recorded | `hook-check` reads only names that were observed |

### P3 — `Stop` context in an interactive session, with a second plugin

Mode `tty`. Two turns. The probe plugin's `Stop` handler as in P2. A second probe plugin has a `Stop` handler that returns `additionalContext` once, on the second turn only.

| Observation | Outcome | Selects |
|---|---|---|
| O3.1 Canary is in the first turn's answer after the continuation | yes | Piece 2 uses a synchronous `Stop` handler |
| | no, or otherwise | If O4.4 is yes, piece 2 uses the `async` handler; else `audit` only |
| O3.2 On the second turn, the first plugin's handler sees `stop_hook_active` true although it sent nothing in that turn | yes | Confirms that the flag alone cannot identify the plugin's own earlier notice; REQ-010 keeps the once-only rule on the notice digest |
| | no, or otherwise | REQ-010 unchanged; the flag rule stays as a second guard |
| O3.3 The terminal shows a line that attributes the text to a stop hook | recorded | The guide quotes the wording seen |
| O3.4 Baseline: `/plan`, run once at the start of this session (which has no `PreToolUse` or `PermissionRequest` handler), opens its sidebar | recorded | The reference behaviour for O9.1 |

### P4 — Background handlers on the four events

Mode `tty`. Handlers with `async: true`: `Stop` (returns a canary), `PreToolUse` on `AskUserQuestion`, `PermissionRequest` on the closed tool list of the specification, `Notification` on the listed types. The script makes the model ask one question, request one permission that is then approved in the terminal, and go idle for 70 s.

| Observation | Outcome | Selects |
|---|---|---|
| O4.1 Each `async` handler fired from a plugin `hooks.json` | all four events | H3 to H6 stay `async` |
| | fewer, or otherwise | The missing ones become synchronous handlers that detach the forwarder and return at once, with a 2 s timeout |
| O4.2 The question and the permission dialogs appeared and worked as without handlers | yes | Observation hooks are kept |
| | no, or otherwise | The handler for that event is removed, and the inbox shows that type as "not observable" |
| O4.3 `Notification` types seen, with delay from the prompt (`permission_prompt` about 6 s, `idle_prompt` about 60 s) | recorded | The inbox text states the delays seen |
| O4.4 The canary of the `async` `Stop` handler reached the model, and when | on the next turn, without a forced continuation | Alternative for piece 2 if O3.1 is no |
| | not at all, or otherwise | No `async` alternative for piece 2 |
| O4.5 Field names of `PermissionRequest` and `Notification` inputs, and whether any identifier links the approval to a later event | recorded | Fixes the envelope fields and the proof table of the SPEC-061 inbox amendment |

### P5 — Fail open on `PreToolUse`

Mode `-p`. Six `git status` calls, each matched by a different faulty handler (separate `if` rules on distinct marker arguments), all with `onFailure: "continue"` and timeout 3 s: exit 1; exit 2; sleep 10 s; print text that is not JSON; print 200 KiB of JSON; point at a script that does not exist.

| Observation | Outcome | Selects |
|---|---|---|
| O5.1 All six commands ran and returned their normal result | all six | The wrapper contract stands; the host also fails open |
| | exit 2 blocked the command, others ran | Expected by the documentation: confirms that the wrapper must never pass exit 2 on. No change |
| | any other command was refused, or otherwise | The cause is fixed inside the wrapper (it already bounds output and masks exit status) and P5 is repeated on the built wrapper in T007; until then piece 3 is not released |
| O5.2 Extra delay of the sleeping case | about the 3 s timeout | Timeout stays 3 s |
| | much longer, or otherwise | `hook-check` enforces its own 2 s deadline and the hook timeout is kept as a second bound |

### P6 — Fail open on `Stop`

Mode `tty`. Five turns, each with a different faulty synchronous `Stop` handler selected by a marker file the script changes between turns: exit 1; exit 2; sleep 10 s with timeout 3 s; not JSON; missing script.

| Observation | Outcome | Selects |
|---|---|---|
| O6.1 The turn ended normally in the exit 1, sleep, not-JSON and missing-script cases | all four | The wrapper contract stands |
| | otherwise | Piece 2 ships in `audit` only until the wrapper is shown on a host to end the turn in that case |
| O6.2 The exit 2 case sent the model back to work | yes | Expected by the documentation: confirms the rule that the wrapper never returns 2 |
| | no, or otherwise | Record it; the rule stays |

### P7 — Latency of `command` against `mcp_tool`

Mode `-p`. Twenty `git status` calls. Handler A is a `command` handler that starts a Python interpreter from a plugin-bundled runtime and prints `{}`. Handler B is an `mcp_tool` handler that calls a trivial tool of a probe MCP server and gets `{}`. Both log start and end. One further tool call triggers eight parallel `git status` commands.

| Observation | Outcome | Selects |
|---|---|---|
| O7.1 95th percentile of the `command` handler, first call excluded | at most 300 ms | `command` handlers, as designed |
| | above 300 ms and at most 1 s | `command` handlers; the measured figure replaces the proposed one in REQ-019 and is published |
| | above 1 s, or otherwise | Piece 3 is not released until `hook-check` start-up is reduced; `mcp_tool` is **not** adopted by this probe alone, because the documentation says an unreadable `mcp_tool` answer on `PreToolUse` refuses the tool call |
| O7.2 First (cold) call of the `command` handler | recorded | Published with the percentiles |
| O7.3 All eight parallel calls got an answer | yes | No lock is needed in `hook-check` |
| | no, or otherwise | Record the failure; `hook-check` stays lock-free and the limit is published |

### P8 — Plugin cache layout and environment

Before the session: add a local Git marketplace with two probe plugins, `main-probe` and `side-probe`; install both; publish a new version of `main-probe` and update it. Then one `-p` session in which a `side-probe` `command` handler logs: whether `CLAUDE_PLUGIN_ROOT` matches `…/cache/<marketplace>/<plugin>/<version>`; whether `../../main-probe/*/` exists as a sibling and how many version directories it has; whether the replaced one holds `.orphaned_at`; whether `CLAUDE_PLUGIN_DATA` is set; whether `GIT_DIR` set in the launching shell reaches the handler; whether the handler's working directory equals the `cwd` field.

| Observation | Outcome | Selects |
|---|---|---|
| O8.1 The sibling plugin is found by the rule of the specification, with exactly one version directory that has no `.orphaned_at` | yes | The runtime lookup rule stands |
| | two directories without the marker | The rule gives no output right after an update. Add: prefer the directory whose `plugin.json` version is highest only if T001's reviewer accepts it; otherwise publish the limit |
| | sibling not found, or otherwise | Pieces 2 and 3 are not shipped in the pilot; an installer-written pointer is designed and reviewed as a separate change |
| O8.2 Inherited `GIT_DIR` reaches the handler | yes | Confirms that the environment allowlist of REQ-013 is required |
| | no, or otherwise | The allowlist stays |
| O8.3 Handler working directory equals the `cwd` field | yes | `hook-check` uses the `cwd` field only |
| | no, or otherwise | Same: the field is used, never the process directory |

### P9 — `/plan`, questions and approvals

Mode `tty`. The probe plugin is enabled with matchers exactly as in the registration table of the specification. The script runs `/plan` with a short task, lets the model ask one `AskUserQuestion`, answers it, then denies one permission and interrupts one tool call. The `/plan` step is compared with the baseline O3.4.

| Observation | Outcome | Selects |
|---|---|---|
| O9.1 `/plan` behaved as in the baseline O3.4 | yes | The matcher rules of REQ-003 are sufficient |
| | no, or otherwise | Remove handlers one at a time in T007's host run, starting with H5; until the cause is found, the companion ships without H4 and H5 |
| O9.2 `PermissionRequest` fired for the question | yes or no, recorded | Fixes whether a question row can also come from H5; no handler is added |
| O9.3 Events seen after an answer, a denial and an interrupt, among the four events | recorded | Fixes which later events count as proof that a row is no longer pending; anything not seen leaves the row "unconfirmed" |

### P10 — Subagents, worktrees, background work and workflow agents

Mode `-p`. The prompt asks for: one foreground subagent that runs `git status`; one subagent with worktree isolation that runs `git status`; one background subagent that sleeps 20 s, with the main turn ending before it finishes; and, if the workflow tool is available in the probed version without an experimental flag, one workflow agent that runs `git status`.

| Observation | Outcome | Selects |
|---|---|---|
| O10.1 `PreToolUse` fired inside subagents with `agent_id` present | yes | `hook-check` uses the presence of `agent_id` to tell main session from subagent |
| | no, or otherwise | Piece 3 is documented as main-session only |
| O10.2 `cwd` of the worktree subagent is its worktree path | yes | Workspace resolution uses registered worktree roots, as designed |
| | no, or otherwise | Notices inside worktree subagents are documented as not covered |
| O10.3 `Stop` of the main session listed the running background subagent in `background_tasks` | yes | The "no work in flight" condition of piece 2 stands |
| | no, or otherwise | Piece 2 adds no claim of completeness: template N1 already says only what `git` shows; the condition is kept and the limit is published |
| O10.4 Hooks fired inside the workflow agent | yes, no or not available, recorded | Published as observed; no design depends on it |
| O10.5 `Stop` fired in subagents as `Stop` or only as `SubagentStop` | only `SubagentStop` | H1 needs no subagent filter beyond `agent_id` |
| | otherwise | The `agent_id` test stays as the filter |

## Checks without a model session

These do not count as sessions and use no credentials. They run in a disposable container or hosted runner, never on the owner's machine settings.

- N1: install the probe plugin with `engines` set above an old Claude Code version (2.1.311). Record whether the install is refused. Selects nothing new: `install.sh` checks the version itself in either case.
- N2: validate the companion manifest and `hooks.json` with `claude plugin validate` on the probed version. A validation error blocks T006 until fixed.
- N3: behaviour under `allowManagedHooksOnly` is taken from the documentation and is **not observed** by this probe, because observing it needs a signed-in session inside a disposable machine. The guide says so.

## Receipt

`evidence/probe-<date>.json` holds, for each session: its id, mode, host version, start time to the minute, whether it was void, and each observation id with its recorded outcome and the option it selected. It holds no prompt, answer, path, user name or token other than the fact "canary seen: true or false". Observations not made are listed as "not observed". The receipt is written by the agent that ran the probe and names its model; it is engineering evidence, not owner approval.

## What this probe does not decide

- Whether notices help anyone.
- Anything about Codex or OpenCode.
- Piece 4 and piece 5, which have their own probe when their tasks open.
- Behaviour in the desktop application and in cloud sessions, which are "not observed".
