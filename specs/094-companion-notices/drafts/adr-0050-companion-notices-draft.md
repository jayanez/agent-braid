# ADR 0050: Companion plugin for automatic notices (draft)

> Draft kept in the feature folder. It is **not** an adopted ADR and is not listed in `docs/adr/README.md`. It moves to `docs/adr/0050-companion-notices.md` in the single pull request that refreshes the authority snapshots (SPEC-094 T003), after the independent review (T001) and the host probe (T002).

- **Status:** Proposed — the owner authorized building and publishing the companion as experimental on 2026-12-24 (decision 16). That is not acceptance of this text, of the design details or of any capability.
- **Date:** 2026-12-24
- **Deciders:** the owner (decisions 11 and 16 of 2026-12-24). Drafted by the tech lead agent (model: Claude Fable 5.2) under the owner's delegation of the same date; the draft is evidence of authorship by a model, not a decision of the owner.
- **Constitutional articles:** 0, 5, 6, 12, 13, 14, 15, 19, 20, 21, 23, 25
- **Specification:** SPEC-094 (`specs/094-companion-notices/spec.md`)

## Context

ADR 0024 decides that the native plugin ships no installation or session hooks. Without hooks the plugin acts only when the model chooses to call it. In SPEC-091 the model did so in 53 of 300 attempts when the tool was not named, and no description reached the 0.5 minimum.

SPEC-058 specifies an opt-in guard as a separate companion plugin, blocked by gate G1. The owner decided on 2026-12-24 that a smaller thing may be built now: a companion that only informs. The decision fixes four points where it leaves SPEC-058 and keeps the rest of that specification in force. A design review of 2026-12-24 found that the first draft also left SPEC-058 REQ-009 unmet and read other rules in ways it did not list; this draft is corrected for that, and SPEC-094 lists the readings as I-1 to I-9. It also asks for a new ADR that amends ADR 0024 "solo para esto".

Constraints read from the Claude Code documentation on 2026-12-24, none observed on a host yet: `additionalContext` on `Stop` continues the conversation; `additionalContext` on `PreToolUse` arrives with the tool result; a plugin matcher that names the plan-exit tool changes `/plan`; `onFailure` has no effect on `Stop`; the host enforces no timeout on a running `async` hook; a matcher with any character outside letters, digits, `_`, `-`, spaces, commas and `|` is an unanchored regular expression; `engines` needs 2.1.323, and versions 2.0.15 to 2.1.75 reject a manifest that carries it.

## Decision

1. **Amendment of ADR 0024, limited to this.** The sentence of ADR 0024 "No installation/session hooks or provider prompts ship" continues to bind the `agent-braid` plugin without change. A second plugin, `agent-braid-notify`, may ship hooks. Nothing else in ADR 0024 changes. When this ADR is adopted, ADR 0024 gains one line under "Related decisions" that points here; its decision text is not edited.
2. **Separate package, explicit install.** The companion lives in `integrations/agent-braid-notify/`, has its own manifest, inventory and verification, and is a second marketplace entry. The main plugin does not depend on it and is byte-identical with or without it. The installer adds it only with an explicit option. It never arrives through an update of the main plugin. Installing it is the consent.
3. **Four events, closed.** `Stop`, `PreToolUse`, `Notification` and `PermissionRequest`, with the closed registration table of SPEC-094, in which every matcher is an exact list of names except one anchored pattern for MCP tools. No skill, MCP server, mod, monitor, channel, agent definition or `SessionStart` hook.
4. **Information only.** Modes `off`, `audit` and `warn`; a fresh install starts in `warn`. The only model-visible output is `additionalContext` from closed templates whose variables are counts and abbreviated commit ids. Never `ask`, `deny`, `allow`, `defer`, an input rewrite, a continuation flag or exit code 2. It grants no permission. Every failure is silence towards the host, with exit status 0 and within a delay the wrapper bounds by itself, and is recorded with a closed error code, as SPEC-058 REQ-009 requires. The wrapper accepts from the runtime only the exact serialization of the one allowed output.
   In the first delivery only the notice at integration time (`git merge`, `git rebase`) is sent. The end-of-turn report is computed and recorded, not sent, because sending it once needs stored session state that decision 16 authorizes only for piece 4.
5. **`hook-check`.** The main plugin gains one read-only command, `agent-braid plugin hook-check`. It is not an MCP tool. It answers only for a registered workspace that contains the hook `cwd`, tests that containment before running `git`, and returns `{}` in every other case. The main plugin still installs and registers no hook.
6. **What the companion may do, and nothing more.** Run `git` inside the resolved workspace with a cleaned environment; call `hook-check`; send reduced events to the local viewer on loopback (ADR 0051), through a second read-only command of the main plugin, `view forward-pending`, which decision 16 does not name (reading I-5 of SPEC-094); write temporary files for `git merge-tree` in an owner-only directory outside the workspace, removed on exit (reading I-9). It never launches `claude`. It finds the main runtime only inside its own marketplace directory of the host's plugin cache, so it works only for installs the host copies into that cache.
7. **Stored data.** A mode file, two switch files and a record, in the private Agent Braid data directory, with expiry and removal by the full-deletion order. The record is the audit record of SPEC-058 REQ-006, REQ-009 and REQ-012 restricted to the fields that have an object here: a schema name, `executionAuthorization` false, a record id derived from no input, a timestamp, the host version or `unobserved`, the handler, the mode, the decision, the would-decision and a closed reason or error code. It does not carry the SPEC-058 fields `surface`, `unit`, `scope` or the path fields. It holds no session identifier or digest and no notice digest, and the hook path never reads it. This write-only record is a reading that the independent check of SPEC-094 T001 must adopt before it is built. Whether pieces 1 to 3 may keep a session fingerprint is a question for the owner (SPEC-094 OQ-6). The cross-session record that decision 16 authorizes for piece 4 is not part of this decision's first delivery.
8. **Published as experimental without G1.** Gate G1 of SPEC-057 stays required for `block`, which includes `ask`, and for any claim that notices are useful. This ADR authorizes neither.
9. **Precision rule.** In `warn`, a notice is sent only when `git merge-tree` reports a textual conflict. Pairs that share files and merge cleanly are summarized in one sentence that says a clean merge does not show independence; in the first delivery that sentence is part of the operator's status output, because the end-of-turn report is not sent. Unknown is never shown as clean.

## Alternatives considered

- **Hooks inside the main plugin.** Rejected: ADR 0024 and the package tests forbid it, every user would receive hooks through an update, and "off by default" could no longer be shown by the absence of hooks.
- **Build the SPEC-058 guard.** Not available: it is blocked by G1, and it carries a policy compiler and an operator profile that this purpose does not need.
- **`mcp_tool` hooks that call the plugin's MCP server.** Not chosen: the check would become a model-visible tool, would share the server's admission lock, would be counted as a model call by local telemetry, and the host documentation says an unreadable `mcp_tool` answer on `PreToolUse` refuses the tool call, which conflicts with failing open. It also needs a newer host. The probe measures latency for both types; `command` stays unless the reviewer of T001 accepts a change.
- **A copy of the runtime inside the companion.** Rejected: about 150 MiB more per user and a second copy of the analyzer to keep equal.
- **`ask` on `PreToolUse` before a risky edit.** Rejected by decision 16; it would also stop an unattended session.
- **`SubagentStop` to tell the parent.** Not usable: its output goes to the subagent.
- **More text in the tool description.** Tried in SPEC-091 without reaching the minimum.

## Consequences

- Positive: a user who installs the companion is told about textual conflicts without the model having to choose the tool; the main plugin is unchanged for everyone else.
- Negative: a second package to build, verify and support; every turn end and every `git` command of the model waits for a handler; one process starts for each `git` command the model runs; in the first delivery the model learns of a conflict only together with the result of the merge.
- Uncertain: whether hook context reaches the model as documented, behaviour in subagents, worktrees and non-interactive runs, and whether the plugin cache layout lets the companion find the main runtime. The probe of SPEC-094 settles these before code depends on them. Host behaviour changes often; the declared minimum version is the version probed.
- Compatibility: additive. No existing command, tool, schema or inventory of the main plugin changes. The registry gains no key.
- Security: the hook path reads hook input that contains commands and, optionally, question text. It never echoes or stores them, passes no tool-call field to a subprocess, runs no runtime outside its own marketplace directory, reads nothing outside a registered workspace, and can change no host decision. A user-owned mode file can be changed by an agent with shell access; the effect is limited to advisory text.
- Managed settings: with `allowManagedHooksOnly`, the companion's hooks run only if an administrator force-enables it. The product must remain useful without it.
- Research: no hypothesis is tested. Usefulness remains the open question of G1.

## Validation

SPEC-094 procedures 001 to 022; the host probe; the seeded measurement of detection, false notices, latency and added context, published with its figures; a security review by an agent that wrote none of the code. The decision is revisited if the probe shows that notices do not reach the model, if a host release makes a handler block, if the false-notice rate of the seeded measurement is published above what the pilot protocol accepts, or when G1 produces an outcome.

## References

- Owner decisions 11 and 16 of 2026-12-24, recorded in `docs/development/plans/beta-owner-delegation-20261224.md`
- SPEC-094, SPEC-058, SPEC-059, SPEC-091
- ADR 0021, ADR 0024 (native AI plugins), ADR 0032, ADR 0051 (draft)
- Claude Code documentation, hooks, plugins and plugin loading pages, as read on 2026-12-24
