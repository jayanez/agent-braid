# ADR 0050: Companion plugin for automatic notices

- **Status:** Proposed — the owner authorized building and publishing the companion as experimental on 2026-12-24 (decision 16) and accepted, on the same date, new ADRs that do not touch the constitution (decision 9). That is not acceptance of this text, of the design details or of any capability. The details were decided by the tech lead agent under the owner's delegation ([record](../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md)).
- **Date:** 2026-12-24
- **Deciders:** the owner (decisions 9, 11 and 16 of 2026-12-24). Drafted and corrected by Claude Fable 5.2 agents and decided in its details by the tech lead agent (model: Claude Opus 5.6) under the owner's delegation of the same date, after an independent review. That is evidence of authorship and decision by models, not a decision of the owner.
- **Constitutional articles:** 0, 5, 6, 12, 13, 14, 15, 19, 20, 21, 23, 25
- **Specification:** [SPEC-094](../../specs/094-companion-notices/spec.md)

## Context

ADR 0024 decides that the native plugin ships no installation or session hooks. Without hooks the plugin acts only when the model chooses to call it. In SPEC-091 the model did so in 53 of 300 attempts when the tool was not named, and no description reached the 0.5 minimum.

SPEC-058 specifies an opt-in guard as a separate companion plugin, blocked by gate G1. The owner decided on 2026-12-24 that a smaller thing may be built now: a companion that only informs. The decision fixes four points where it leaves SPEC-058 and keeps the rest of that specification in force. It also asks for a new ADR that amends ADR 0024 "solo para esto".

Two reviews checked the claim that the design leaves SPEC-058 only in those four points. The first found that the first draft left SPEC-058 REQ-009 unmet and read other rules without listing them. The second, which is the basis of the dated record of SPEC-094 T001, found four more unlisted readings and one kept claim that was not true. SPEC-094 now lists the readings as I-1 to I-13, and the record adopts the claim on that condition. One reading, a second command of the main plugin for the inbox, was refused.

A host probe ran on 2026-12-24 with probe plugins, not with the product, on Claude Code 2.1.358 on macOS arm64 ([receipt](../../specs/094-companion-notices/evidence/probe-20261224.md)). What it observed, and what this decision relies on:

- `additionalContext` from a plugin command hook on `PreToolUse` reached the model, in a non-interactive run. An interactive run is not observed.
- `additionalContext` on `Stop` reached the model and made the conversation continue for one more turn. The context of a background `Stop` handler reached the model on the next turn.
- Background (`async`) handlers fired on `Stop`, `PreToolUse`, `PermissionRequest` and `Notification` and did not delay a dialog. The host put no time limit on them.
- A synchronous handler that failed, timed out or printed bad output refused nothing. Exit code 2 did block a command and did send the model back to work.
- The plugin cache layout matched the rule by which the companion finds the main plugin. A plugin from a path marketplace was loaded from outside the cache.
- No input field and no environment variable gave the host version to a hook.
- `/plan` did not show its sidebar in the baseline session, so the effect of a plugin's matchers on `/plan` was not observed.

Facts that still come only from the Claude Code documentation, as read on 2026-12-24: a plugin matcher that names the plan-exit tool changes `/plan`; `onFailure` has no effect on `Stop`; a matcher with any character outside letters, digits, `_`, `-`, spaces, commas and `|` is an unanchored regular expression; `engines` needs 2.1.323, and versions 2.0.15 to 2.1.75 reject a manifest that carries it.

## Decision

1. **Amendment of ADR 0024, limited to this.** The sentence of ADR 0024 "No installation/session hooks or provider prompts ship" continues to bind the `agent-braid` plugin without change. A second plugin, `agent-braid-notify`, may ship hooks. Nothing else in ADR 0024 changes. ADR 0024 has one line under "Related decisions" that points here; its decision text is not edited.
2. **Separate package, explicit install.** The companion lives in `integrations/agent-braid-notify/`, has its own manifest, inventory and verification, and is a second marketplace entry. The main plugin does not depend on it and is byte-identical with or without it. The installer adds it only with an explicit option. It never arrives through an update of the main plugin. Installing it is the consent, and it acts as soon as it is installed: it has no operator profile to wait for.
3. **Four events, closed.** `Stop`, `PreToolUse`, `Notification` and `PermissionRequest`, with the closed registration table of SPEC-094, in which every matcher is an exact list of names except one anchored pattern for MCP tools. Only the handler for `git` commands is synchronous. The end-of-turn handler and the four inbox handlers run in the background. No skill, MCP server, mod, monitor, channel, agent definition or `SessionStart` hook.
4. **Information only.** Modes `off`, `audit` and `warn`; a fresh install starts in `warn`. The only model-visible output is `additionalContext` from closed templates whose variables are counts and abbreviated commit ids, each after a label. Never `ask`, `deny`, `allow`, `defer`, an input rewrite, a continuation flag or exit code 2. It grants no permission. Every failure is silence towards the host, with exit status 0 and within a delay the wrapper bounds by itself, and is recorded with a closed error code, as SPEC-058 REQ-009 requires. The wrapper accepts from the runtime only the exact serialization of the one allowed output, and only for the `git` handler. The companion reports one state, the fixed word `advisory`.
   In the first delivery only the notice at integration time (`git merge`, `git rebase`) is sent. The end-of-turn report is computed and recorded, not sent, because sending it once needs stored session state that decision 16 authorizes only for piece 4.
5. **`hook-check`.** The main plugin gains one read-only command for hooks, `agent-braid plugin hook-check`, with one handler id per registration. It is not an MCP tool. It answers only for a registered workspace that contains the hook `cwd`: the canonical `cwd` must lie inside a registered root, and the first directory at or above it that holds a `.git` entry must be exactly a registered workspace root or a registered worktree root. It tests that before running `git`, runs `git` only with the registered root as its directory, and returns `{}` in every other case. The main plugin still installs and registers no hook.
6. **What the companion may do, and nothing more.** Run `git` for the resolved workspace with a cleaned environment; call `hook-check`; send reduced events to the local viewer on loopback (ADR 0051), from `hook-check` itself; write temporary files for `git merge-tree` in a directory outside the workspace, created exclusively with mode 0700 and removed on exit (reading I-9 of SPEC-094). The wrapper launches `hook-check` and no other command of the main plugin: decision 16 names one command, and a second one for the inbox was refused (reading I-5). So sessions outside a registered workspace send nothing to the viewer. The companion never launches `claude`. It finds the main runtime only inside its own marketplace directory of the host's plugin cache, so it works only for installs the host copies into that cache.
7. **Stored data.** A mode file, two switch files, a record and two empty marker files for its rotation, in the private Agent Braid data directory. The record is the audit record of SPEC-058 REQ-006, REQ-009 and REQ-012 restricted to the fields that have an object here: a schema name, `executionAuthorization` false, a record id derived from no input, a timestamp, the literal `unobserved` for the host version, the handler, the mode, the decision, the would-decision and a closed reason or error code. It does not carry the SPEC-058 fields `surface`, `unit`, `scope` or the path fields. It holds no session identifier or digest and no notice digest, and the hook path never reads it. Rotation is decided from file metadata only. The record expires, and the full-deletion order removes it; that order leaves the mode and switch files, so that deleting data cannot turn a companion back on, and a separate command removes them. The record of SPEC-094 T001 adopted this write-only record. Whether pieces 1 to 3 may keep a session fingerprint is a question for the owner (SPEC-094 OQ-6). The cross-session record that decision 16 authorizes for piece 4 is not part of the first delivery.
8. **Published as experimental without G1.** Gate G1 of SPEC-057 stays required for `block`, which includes `ask`, and for any claim that notices are useful. This ADR authorizes neither.
9. **Precision rule.** In `warn`, a notice is sent only when `git merge-tree` reports a textual conflict. Pairs that share files and merge cleanly are summarized in one sentence that says a clean merge does not show independence. In the first delivery that sentence is part of the operator's status output, because the end-of-turn report is not sent; every such pair that was analysed reaches it, also when a conflict occurs in the same check and at integration time. Unknown is never shown as clean.
10. **Host version.** The declared minimum is Claude Code 2.1.358, the version probed, and the installer refuses to add the companion below it. Later versions are not observed and are published as such. The minimum changes only by repeating the probe.
11. **The mode is a setting of the user account.** It changes only through a command or file of the user account. No MCP tool, skill, hook input or hook argument can change it. An agent with shell access can, and the texts say so. Only advisory text depends on the mode.

## Alternatives considered

- **Hooks inside the main plugin.** Rejected: ADR 0024 and the package tests forbid it, every user would receive hooks through an update, and "off by default" could no longer be shown by the absence of hooks.
- **Build the SPEC-058 guard.** Not available: it is blocked by G1, and it carries a policy compiler and an operator profile that this purpose does not need.
- **`mcp_tool` hooks that call the plugin's MCP server.** Not chosen: the check would become a model-visible tool, would share the server's admission lock, would be counted as a model call by local telemetry, and the host documentation says an unreadable `mcp_tool` answer on `PreToolUse` refuses the tool call, which conflicts with failing open. It also needs a newer host. The probe measured both types; its protocol did not let that result adopt `mcp_tool`, and `command` handlers stay.
- **A second command of the main plugin that forwards inbox events.** Refused by the record of SPEC-094 T001: decision 16 names one command, and SPEC-058 SC-013 otherwise forbids launching the Agent Braid CLI. It can be restored by a dated amendment if the owner names it.
- **A synchronous end-of-turn handler.** Not kept: every turn end would wait for a `git` analysis for a handler that sends nothing in this delivery.
- **A copy of the runtime inside the companion.** Rejected: about 150 MiB more per user and a second copy of the analyzer to keep equal.
- **`ask` on `PreToolUse` before a risky edit.** Rejected by decision 16; it would also stop an unattended session.
- **`SubagentStop` to tell the parent.** Not usable: its output goes to the subagent.
- **More text in the tool description.** Tried in SPEC-091 without reaching the minimum.

## Consequences

- Positive: a user who installs the companion can be told about a textual conflict without the model having to choose the tool; the main plugin is unchanged for everyone else.
- Negative: a second package to build, verify and support; every `git` command of the model waits for a handler; one process starts for each `git` command the model runs and for each turn end; in the first delivery the model learns of a conflict only together with the result of the merge, and only for two exact command forms; a session outside a registered workspace gets no notice and is not reported to the inbox.
- Observed by the probe on Claude Code 2.1.358, and no longer uncertain for that version: hook context reaches the model on `PreToolUse` in a non-interactive run; hooks fire inside subagents, worktree subagents and a workflow agent; the plugin cache layout lets the companion find the main runtime.
- Uncertain: delivery of the notice in an interactive session; the effect on `/plan`, which was checked statically only; behaviour under parallel hook calls; everything on Linux, in the desktop application and in cloud sessions; every later host version. Host behaviour changes often.
- Uncertain: whether the integration notice reaches the pilot. The seeded measurement of SPEC-094 lets the model choose the command, and with two exact command forms the notice may miss its mark. In that case the companion ships with the inbox handlers only and says so.
- Compatibility: additive. No existing command, tool, schema or inventory of the main plugin changes. The registry gains no key.
- Security: the hook path reads hook input that contains commands and, optionally, question text. It never echoes or stores them, passes no tool-call field to a subprocess, runs no runtime outside its own marketplace directory, reads nothing outside a registered workspace, and can change no host decision. A user-owned mode file can be changed by an agent with shell access; the effect is limited to advisory text.
- Managed settings: with `allowManagedHooksOnly`, the companion's hooks run only if an administrator force-enables it. Hooks fail open and can be disabled, so silence is never evidence that there is no conflict. The product must remain useful without the companion.
- Research: no hypothesis is tested. Usefulness remains the open question of G1.

## Validation

SPEC-094 procedures 001 to 022; the host probe of 2026-12-24 and the later host observations of the built companion; the seeded measurement of detection, false notices, latency and added context under the rules of SPEC-094, published with its figures for all its arms; a security review by an agent that wrote none of the code. The decision is revisited if a host observation shows that notices do not reach the model, if a host release makes a handler block, if the false-notice rate of the seeded measurement is published above what the pilot protocol accepts, or when G1 produces an outcome.

## References

- Owner decisions 9, 11 and 16 of 2026-12-24, recorded in the [delegation record](../development/plans/beta-owner-delegation-20261224.md)
- [Record of SPEC-094 T001](../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md) and the [host probe receipt](../../specs/094-companion-notices/evidence/probe-20261224.md)
- SPEC-094, SPEC-058, SPEC-059, SPEC-091
- ADR 0021, [ADR 0024 (native AI plugins)](0024-native-ai-plugins.md), [ADR 0032](0032-activity-viewer-companion.md), [ADR 0051](0051-inbox-observer.md)
- Claude Code documentation, hooks, plugins and plugin loading pages, as read on 2026-12-24
