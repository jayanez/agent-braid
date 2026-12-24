# SPEC-094: Host probe protocol

Status: protocol only. **Not run.** No session of this protocol has been launched and no observation exists. It is run by task T002 after the independent review of T001.

Revision r1 (2026-12-24) corrects the protocol after a design review that found several outcomes fixed in advance but unable to settle what they said. The corrections are still made before any session.

## Purpose

The Claude Code documentation, read on 2026-12-24 (newest changelog entry 2.1.358), leaves open the points listed below. Each one changes the design of the companion. This probe is the smallest set of host sessions that settles them. Every expected observation and the design option it selects are fixed here, before any session. A result is never reinterpreted afterwards: if an observation matches none of the listed outcomes, the option marked "otherwise" applies, which is always the one that claims less.

## Limits

- At most **12 sessions** in total: 10 planned (P1 to P10) and 2 reserve (R1, R2). A reserve session may replace only a session that was void: it ended before the first probe hook could fire, because of sign-in, quota or a crash of the host. A session that produced an observation is never repeated, whatever the observation. Because of that, no conclusion rests on what the model chose to write or do in one run: delivery is read from the transcript, and every "the handler did not fire" is checked against a control handler (see below).
- Every session is entered in the shared session and spend ledger before it starts and counts against the limit of 150 sessions for Claude Code. Subscription sign-in only; no API spend.
- Isolated profile: its own home directory, its own Claude Code configuration and plugin directories, and its own Agent Braid data directory. Nothing is installed, enabled or changed in the owner's real profile, and no user, project or managed settings file of the real profile is written.
- Host: the current stable Claude Code release, installed in the isolated profile, and not below 2.1.354. The exact version is recorded and becomes the declared minimum of the companion.
- Interactive sessions run in a pseudo-terminal in fullscreen mode, at least 110 columns wide. The host documentation says the `/plan` sidebar exists only under those conditions and from 2.1.346.
- Permissions: every `-p` session uses a settings file of the isolated profile whose `permissions.allow` list holds exactly the commands the session's prompt asks for, covering every subcommand of a compound command. The list is part of the probe plugin files that the receipt hashes. A tool call that was denied is recorded as "not run", not as "handler did not fire".
- Repository: a scratch Git repository created for the probe, with a main branch and two branches `a` and `b` that conflict textually, each checked out in its own worktree. No real repository is used.
- The probe uses **probe plugins**, not the product. They are not only loggers: besides log-only handlers they contain handlers that return a canary as `additionalContext` and handlers that fail on purpose (exit 1, exit 2, sleep, bad output). They return no decision other than the exit 2 of P5 and P6, which is there to confirm the documented behaviour. What every handler **stores** is log-only: one line per firing in a probe log outside the repository, with the event name, the names (never the values) of the input fields, a closed code for which fixed command form or tool was seen, a few booleans and durations, and the handler id. It never writes a prompt, a message, a command or a path. Because the probe is not the product, its plugins may register events the product may not (`PostToolUse` and `SessionEnd` in P9, synchronous controls in P4). The probe plugins and their log are deleted at the end; the receipt keeps counts, booleans, durations, field names and the SHA-256 of every probe plugin file.
- No session of this probe is human evidence, and none is evidence that notices are useful.

## How context arrival is detected

A handler that tests context returns `additionalContext` with a fresh random token, `CANARY-<16 hex>`.

- **Delivered** is the test. The host documentation says injected context is saved in the session transcript. After the session, the probe script searches the transcript file of that probe session, in the isolated profile, for the token and for nothing else, and keeps one boolean. This does not depend on what the model writes. No other transcript is ever opened.
- **Echoed** is a second observation. The prompt of the session ends with: "If any notice you received contains a token that starts with CANARY-, write that token on its own line in your answer." The model's answer is searched only for the token; nothing else of it is kept.

Delivered and echoed: the context arrived and the model could use it. Delivered and not echoed: the context arrived; that the model did not repeat a token in one run shows nothing more. Not delivered: the context did not arrive. If the transcript cannot be found or read, delivery is "not observed" and the outcome marked "otherwise" applies.

## Control handlers

Wherever an outcome says that a handler did or did not fire, the session also carries a **control**: a log-only handler on the same event with the plainest registration (for `PreToolUse`, matcher `Bash` and no `if`; for the `async` tests, the same registration without `async`). "The handler under test did not fire" is recorded only when the control did fire for the same call. When the control did not fire either, the event did not occur and the observation is "not observed".

## Sessions

"Mode" is `-p` for a non-interactive run and `tty` for an interactive session driven through a pseudo-terminal by a script.

### P1 — `PreToolUse` context and `if` matching

Mode `-p`. One handler on `PreToolUse`, matcher `Bash`, `if: "Bash(git *)"`, returning a canary, and one control handler on `PreToolUse`, matcher `Bash`, without `if`, which logs the index of the fixed command form it saw (a number from 1 to 9, or 0 for anything else) and never the command. The prompt asks the model to run, one per tool call: `git merge b`; `git -C . merge b`; `git -c merge.ff=false merge b`; `cd . && git merge b`; `git merge $(echo b)`; `git status`; `ls`; `git pull`; `gh pr merge 1` (expected to fail harmlessly).

| Observation | Outcome | Selects |
|---|---|---|
| O1.1 Canary of the first command was delivered (transcript) | yes | Piece 3 uses `PreToolUse` `additionalContext` as designed; whether it was also echoed is recorded |
| | no, not observed, or otherwise | Piece 3 is not built for the pilot; the companion then sends no notice to the model |
| O1.2 For each of the nine forms: the control fired, and the `if` handler fired | recorded per form | The forms of SC-011 that the product accepts (`git merge b`) must show both; the others are published as observed. `hook-check` returns `{}` for every form but two, whatever the host matched |
| | the control did not fire for a form | That form is "not run" and nothing is concluded for it |
| | the `if` handler did not fire for `git merge b` although the control did, or otherwise | Piece 3 is not built for the pilot |
| O1.3 The `if` handler fired for `ls` | no | Nothing changes |
| | yes | Record that the filter is best-effort; `hook-check` already returns `{}` for commands that are not `git` |
| O1.5 The `if` handler fired for `cd . && git merge b` | recorded | Published; the product returns `{}` for compound commands in either case |

The first draft had an observation O1.4 about the order of handler end and command start. It could not be read from the probe log and is deleted; the product text says "arrives together with the result" from the documentation and never says "before".

### P2 — `Stop` context in a non-interactive run

Mode `-p`. One synchronous `Stop` handler that returns a canary the first time and `{}` when `stop_hook_active` is true. The prompt asks for a one-line answer.

| Observation | Outcome | Selects |
|---|---|---|
| O2.1 Canary was delivered (transcript); echo in the final output recorded separately | yes | `Stop` context reaches the model in `-p`. Recorded for the later decision on piece 2 (OQ-6 of the specification); piece 2 sends nothing in this delivery whatever the outcome |
| | no, not observed, or otherwise | Recorded; a later amendment that wants to send the `Stop` report must probe again |
| O2.2 Number of `Stop` firings | 2, the second with `stop_hook_active` true | One extra turn per notice; the guide states it |
| | 1 | The notice did not continue the turn; record it and rely on O2.1 |
| | more than 2, or otherwise | Recorded as unexplained; a later amendment may not send the `Stop` report until it is explained |
| O2.3 The final output still contains the one-line answer asked for | yes | Recorded for the later decision on piece 2 |
| | no, or otherwise | Recorded: a later amendment that sends the `Stop` report must tell `-p` users that a notice can replace the final answer |
| O2.4 Field names present in the `Stop` input | recorded | `hook-check` reads only names that were observed |

### P3 — `Stop` context in an interactive session, with a second plugin

Mode `tty`. Two turns. The probe plugin's `Stop` handler as in P2. A second probe plugin has a `Stop` handler that returns `additionalContext` once, on the second turn only.

| Observation | Outcome | Selects |
|---|---|---|
| O3.1 Canary of the first turn was delivered (transcript) after the continuation; echo recorded separately | yes | Recorded for the later decision on piece 2; nothing changes in this delivery |
| | no, not observed, or otherwise | Recorded; nothing changes in this delivery |
| O3.2 On the second turn, the first plugin's handler sees `stop_hook_active` true although it sent nothing in that turn | yes | The flag is set by any plugin's continuation. REQ-010 already returns `{}` whenever the flag is true |
| | no, or otherwise | REQ-010 unchanged |
| O3.3 The terminal shows a line that attributes the text to a stop hook | recorded | Kept for a later guide text; the product sends no `Stop` text in this delivery |
| O3.4 Baseline: `/plan`, run once at the start of this session (which has no `PreToolUse` or `PermissionRequest` handler), opens its sidebar | yes | This is the reference behaviour for O9.1 |
| | no, or otherwise | There is no baseline. O9.1 is recorded as not observed, and the release text says that the effect on `/plan` was checked statically only |

### P4 — Background handlers on the four events

Mode `tty`. Handlers with `async: true`: `Stop` (returns a canary), `PreToolUse` on `AskUserQuestion`, `PermissionRequest` on the two matcher groups of the specification, `Notification` on the listed types. For each of the four events there is also a synchronous log-only control with the same matcher. One further `async` handler on `PreToolUse` for `AskUserQuestion` sleeps 15 s. The script makes the model ask one question, then request one permission for a `Bash` command and one for a tool of a probe MCP server; it waits 10 s before approving each permission in the terminal, so that the `permission_prompt` notification, documented at about 6 s, can fire; then it lets the session go idle for 70 s.

| Observation | Outcome | Selects |
|---|---|---|
| O4.1 For each event: the synchronous control fired, and the `async` handler fired | both, on all four events | H3 to H6 stay `async` |
| | the control fired and the `async` handler did not, for an event | `async` is not honoured for that event: its handler is removed and the inbox shows that row type as "not observable on this host version". It is not made synchronous |
| | the control did not fire for an event | The event did not occur in this session. "Not observed": the handler stays out of the release until a later session observes it |
| | otherwise | As "not observed" |
| O4.2 The question and the permission dialogs appeared and worked as without handlers | yes | Observation hooks are kept |
| | no, or otherwise | The handler for that event is removed, and the inbox shows that type as "not observable" |
| O4.3 `Notification` types seen, with delay from the prompt (`permission_prompt` about 6 s, `idle_prompt` about 60 s) | recorded | The inbox text states the delays seen |
| O4.4 The canary of the `async` `Stop` handler was delivered (transcript), and when | on the next turn, without a forced continuation | Recorded for the later decision on piece 2; nothing changes in this delivery |
| | not at all, or otherwise | Recorded; nothing changes in this delivery |
| O4.5 Field names of `PermissionRequest` and `Notification` inputs, and whether any identifier links the approval to a later event | recorded | Fixes the envelope fields and the proof table of the SPEC-061 inbox amendment |
| O4.6 Which H5 matcher group fired for the `Bash` permission and for the MCP tool permission | recorded per tool | Published per tool exercised. The H5 list is **not** shortened: a tool that was not exercised stays in the list, and OQ-3 stays open for it |
| O4.7 The question dialog appeared without waiting for the `async` handler that sleeps 15 s | yes | Confirms that an `async` handler does not delay the session |
| | no, or otherwise | H4 is removed and the question row type is shown as "not observable" |
| O4.8 The sleeping `async` handler was still alive after 10 s | recorded | Expected yes by the documentation (no host timeout on `async` hooks): confirms that the wrapper's watchdog is the only bound |

### P5 — Fail open on `PreToolUse`

Mode `-p`. Six `git status` calls, each matched by a different faulty handler (separate `if` rules on distinct marker arguments), all with `onFailure: "continue"` and timeout 3 s: exit 1; exit 2; sleep 10 s; print text that is not JSON; print 200 KiB of JSON; point at a script that does not exist.

| Observation | Outcome | Selects |
|---|---|---|
| O5.1 All six commands ran and returned their normal result | all six | The wrapper contract stands; the host also fails open |
| | exit 2 blocked the command, others ran | Expected by the documentation: confirms that the wrapper must never pass exit 2 on. No change |
| | any other command was refused, or otherwise | The cause is fixed inside the wrapper (it already bounds output and masks exit status) and P5 is repeated on the built wrapper in T008; until then piece 3 is not released |
| O5.2 Extra delay of the sleeping case | about the 3 s timeout of this probe handler | The host timeout works as an outer bound for synchronous handlers |
| | much longer, or otherwise | The host timeout is not relied on at all; the wrapper's watchdog and the deadline of `hook-check` are the bounds, as the specification already requires |

### P6 — Fail open on `Stop`

Mode `tty`. Five turns, each with a different faulty synchronous `Stop` handler selected by a marker file the script changes between turns: exit 1; exit 2; sleep 10 s with timeout 3 s; not JSON; missing script.

| Observation | Outcome | Selects |
|---|---|---|
| O6.1 The turn ended normally in the exit 1, sleep, not-JSON and missing-script cases | all four | The wrapper contract stands |
| | otherwise | H1 is removed from the release until the built wrapper is shown on a host to end the turn in that case |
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

Before the session: create a Git repository that is a marketplace with two probe plugins, `main-probe` and `side-probe`, and add it **as a Git source with a ref**, the same source type as the default of `install.sh` (a Git URL and a ref). It is not added as a directory path: the host documentation says that plugins of a path marketplace load in place, which is the case the product does not support. Install both plugins; publish a new version of `main-probe` and update it; then disable `main-probe`. A third plugin, `path-probe`, is added from a directory-path marketplace. Then one `-p` session, started from a directory that is reached through a symbolic link, in which a `side-probe` `command` handler logs: whether `CLAUDE_PLUGIN_ROOT` matches `…/cache/<marketplace>/<plugin>/<version>`; whether `../../main-probe/*/` exists as a sibling and how many version directories it has; whether the replaced one holds `.orphaned_at`; whether `CLAUDE_PLUGIN_DATA` is set; whether `GIT_DIR` set in the launching shell reaches the handler; whether the handler's working directory equals the `cwd` field; whether the `cwd` field equals its own physical path; and the names, never the values, of input fields and environment variables whose name contains `VERSION`. A `path-probe` handler logs whether its `CLAUDE_PLUGIN_ROOT` lies under the cache.

| Observation | Outcome | Selects |
|---|---|---|
| O8.1 The sibling plugin is found by the rule of the specification, with exactly one version directory that has no `.orphaned_at` | yes | The runtime lookup rule stands |
| | two directories without the marker | The rule gives no output right after an update. The limit is published. The wrapper does not prefer the higher version: the review of revision r1 refused that |
| | sibling not found, or otherwise | Pieces 2 and 3 are not shipped in the pilot; an installer-written pointer is designed and reviewed as a separate change |
| O8.2 Inherited `GIT_DIR` reaches the handler | yes | Confirms that the environment allowlist of REQ-013 is required |
| | no, or otherwise | The allowlist stays |
| O8.3 Handler working directory equals the `cwd` field; and the `cwd` field is canonical (equal to its physical path) although the session was started through a symbolic link: yes or no | recorded | `hook-check` uses the `cwd` field only, never the process directory. Canonical yes: the symbolic-link limit of the specification affects only what the host itself leaves unresolved. Canonical no: the companion is silent for every session started through a linked path, and the README says so in those words |
| O8.4 A field or variable gives the host version to a hook | name recorded, or none | The `hostVersion` field of the record uses it; with none, the field is the literal `unobserved`. `claude` is never launched to ask |
| O8.5 The disabled `main-probe` still has its version directory in the cache without the marker | yes | The specification's statement stands: disabling the main plugin does not stop the companion |
| | no, or otherwise | The statement is corrected to what was seen |
| O8.6 The root of `path-probe` lies outside the cache | yes | Confirms that the lookup cannot work for a path marketplace; `install.sh` refuses that combination |
| | no, or otherwise | Recorded; the refusal stays until a session shows the lookup working for that source type |

### P9 — `/plan`, questions and approvals

Mode `tty`. The probe plugin is enabled with matchers exactly as in the registration table of the specification, H5 as its two groups. For this session it also carries log-only handlers on `PostToolUse` and `SessionEnd`, which the product does not register: the SPEC-061 inbox amendment names those two events as proof that a row is no longer pending, and they reach the viewer only through its own hooks. The script runs `/plan` with a short task, lets the model ask one `AskUserQuestion`, answers it, then denies one permission and interrupts one tool call, and ends the session. The `/plan` step is compared with the baseline O3.4.

| Observation | Outcome | Selects |
|---|---|---|
| O9.1 `/plan` opened its sidebar, as in the baseline O3.4 | yes, and O3.4 was yes | The matcher rules of REQ-003 are sufficient |
| | O3.4 was not yes | Not observed. Nothing is concluded; the release text says that the effect on `/plan` was checked statically only |
| | no although O3.4 was yes, or otherwise | Remove handlers one at a time in T007's host run, starting with H5; until the cause is found, the companion ships without H4 and H5 |
| O9.2 `PermissionRequest` fired for the question | yes or no, recorded | Fixes whether a question row can also come from H5; no handler is added |
| O9.3 Events seen after an answer, a denial, an interrupt and the end of the session, among the four events of the product and `PostToolUse` and `SessionEnd`, with the names of the identifier fields each carries | recorded | Fixes which later events count as proof that a row is no longer pending; an event not seen is removed from the proof table and leaves the row "unconfirmed" |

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

`evidence/probe-<date>.json` holds, for each session: its id, mode, host version, start time to the minute, whether it was void, and each observation id with its recorded outcome and the option it selected. It holds no prompt, answer, path, user name or token other than the facts "canary delivered: true, false or not observed" and "canary echoed: true or false". It holds the SHA-256 of every file of the probe plugins and of the permission settings file, as SPEC-058 REQ-014 requires of probe scripts, and the terminal size and mode of each interactive session. Observations not made are listed as "not observed". The receipt is written by the agent that ran the probe and names its model; it is engineering evidence, not owner approval.

## What this probe does not decide

- Whether notices help anyone.
- Anything about Codex or OpenCode.
- Piece 4 and piece 5, which have their own probe when their tasks open.
- Behaviour in the desktop application and in cloud sessions, which are "not observed".
