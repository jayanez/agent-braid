# SPEC-094: Companion plugin for automatic notices (experimental)

**Milestone:** PILOT — Team pilot (pieces 1 to 3 and the inbox observation hooks). Pieces 4 and 5 follow after the beta.

**Status:** draft design. Nothing here is implemented, built, installed or observed on a host. None of the four hook events of this specification has run on a host for this project. The assurance record of this feature is not written yet. The design was written by the tech lead agent (model: Claude Fable 5.2) under the owner's delegation of 2026-12-24; that is evidence of who drafted it, not owner approval of its details. The owner's own decisions are quoted in [Owner decisions](#owner-decisions-quoted). Human review: pending.

## Purpose and scope

The published `agent-braid` plugin ships no hooks, so it acts only when the model decides to call it. In SPEC-091 the model called it in 53 of 300 attempts when the tool was not named, and no wording reached the 0.5 minimum. More text does not fix this.

This specification adds a second, separate plugin, `agent-braid-notify`, that carries the hooks. It tells the model about textual merge conflicts between agent branches at two moments, and it forwards "a session is waiting for a person" events to the local viewer. It decides nothing: its only model-visible output is `additionalContext` built from closed templates.

It is **not** the guard of SPEC-058. It has no policy compiler, no operator profile, no `block` mode and no decision. It follows SPEC-058 everywhere except in the four points the owner fixed (see [The four departures](#the-four-departures)).

### Pieces

| Piece | What | When |
|---|---|---|
| 1 | `hook-check`: a read-only command of the main plugin that turns one hook input into one hook output | Now (pilot) |
| 2 | `Stop` in the main session: integration report | Now (pilot) |
| 3 | `PreToolUse` on `git merge`, `cherry-pick` and `rebase`: notice at integration time | Now (pilot) |
| Inbox | Observation hooks that forward pending-attention events to the viewer (SPEC-061 inbox amendment) | Now; published even if the pilot ships without notices |
| 4 | `PreToolUse` on `Edit`, `Write` and `NotebookEdit`: another agent is touching this file | Later (REQ-017) |
| 5 | The `braid-gate` workflow as a plugin command | Later (REQ-017) |

Each piece is observed on a host before the next one is built.

### Out of scope

- Any host decision: `ask`, `deny`, `allow`, `defer`, an input rewrite, a stop or a permission.
- Preventing a conflict. A `PreToolUse` notice arrives together with the result of the command. The notice that comes before integration is the `Stop` report.
- Writes made through `Bash`, which no hook of this plugin sees.
- Codex and OpenCode. This companion is for Claude Code only.
- Agent teams, `agent` hooks, Code Mode, channels, monitors and OpenTelemetry traces. None is used.
- Any claim that the notices are useful. That needs gate G1 of SPEC-057, which this specification does not replace.

## Authorities

Constitution clause zero and Articles 5, 6, 12 to 15, 19 to 21, 23 and 25; GOVERNANCE.md; ADR 0021 (no model-callable grants); ADR 0024 native AI plugins (the main plugin has no hooks), amended only for this companion by the [ADR 0050 draft](drafts/adr-0050-companion-notices-draft.md); ADR 0032 (viewer), amended for the inbox by the [ADR 0051 draft](drafts/adr-0051-inbox-observer-draft.md); `docs/theory/CLAIM_DISCIPLINE.md`; SPEC-058 (in force except the four departures); SPEC-059 (the cross-session record of piece 4); SPEC-061 and its [inbox amendment](../061-activity-viewer/amendment-inbox-20261224.md); SPEC-046 (plugin package and registry).

The drafts are not adopted ADRs. They move to `docs/adr` in the single pull request that refreshes the authority snapshots (T003).

### Owner decisions (quoted)

Recorded by the base pull request of the beta plan in `docs/development/plans/beta-owner-delegation-20261224.md`. Quoted here in the owner's words.

Decision 16:

> **Avisos automáticos.** Autorizo construir y publicar como experimental, sin esperar a G1, un plugin complementario de avisos con el diseño T8 de `beta-estrategia.md` y los hooks de observación de T11, con una spec o enmienda fechada propia y un ADR nuevo que enmiende ADR 0024 solo para esto. No es el guard de SPEC-058 (no lleva compilador de políticas ni perfil de operador) y se aparta de esa spec solo en cuatro puntos: (a) sus eventos son `Stop`, `PreToolUse`, `Notification` y `PermissionRequest`, en lugar del inventario de SC-004; (b) puede ejecutar `git`, llamar a una comprobación nueva de solo lectura del plugin principal, `hook-check`, y enviar eventos al visor por loopback, en lugar de SC-013; `hook-check` solo responde para un workspace ya registrado que contenga el `cwd` y devuelve `{}` en cualquier otro caso; (c) se empaqueta y publica sin el registro de G1 de SC-016; (d) recién instalado arranca en `warn`, en lugar del `audit` de REQ-006. Todo lo demás de SPEC-058 sigue en vigor. Solo modos `off`, `audit` y `warn`: su única salida es `additionalContext` con plantillas cerradas y sin contenido; nunca `ask`, `deny`, `allow` ni código de salida 2, nunca concede permisos y falla en abierto. G1 sigue siendo necesaria para `block`, que incluye `ask`, y para afirmar que es útil. Para la pieza 4 autorizo, sin esperar a GN ni a G2 de SPEC-059, un registro local mínimo entre sesiones: solo huellas de rutas y de sesiones y marcas de tiempo, en un directorio privado fuera del repositorio, con caducidad, borrado por la orden de borrado y sin envío ni push a otras sesiones. El plugin principal sigue sin hooks.

Decision 11, the part that concerns this plugin:

> Los avisos automáticos van en el plugin complementario, que el instalador solo añade con una opción explícita y que nunca llega por una actualización del principal: instalarlo es activarlo, arranca en `warn` y se apaga con una orden. La guía de una página usa esa opción y dice que es experimental. Las funciones nuevas de este plan (avisos, `hook-check`, bandeja) entran en el addendum de la matriz para AXM-12; su prueba de «apagado por defecto» es que el plugin principal no instala ni registra ningún hook.

Decision 18, the part that concerns this plugin:

> Ni Loom ni el plugin complementario conceden permisos.

### The four departures

These are the only points where this plugin leaves SPEC-058. No other departure is taken or implied.

| # | SPEC-058 text | This plugin |
|---|---|---|
| (a) | SC-004: the hook inventory is `PreToolUse` on Write and Edit, and `TaskCreated` | The events are `Stop`, `PreToolUse`, `Notification` and `PermissionRequest`, and no other (REQ-002) |
| (b) | SC-013: no network or socket, no launch of `git` or of the Agent Braid CLI | It may run `git`, call `hook-check`, and send events to the viewer on loopback (REQ-007, REQ-013, REQ-015). It still never launches `claude` |
| (c) | SC-016: no package, listing or release without the G1 release record | It is packaged and published as experimental without that record (REQ-018) |
| (d) | REQ-006: `audit` is the default when enabled | A fresh install starts in `warn` (REQ-006) |

What stays in force from SPEC-058, as applied here: a separate package whose installation is the opt-in, with no skill, MCP server, mod, monitor, channel, agent definition or `SessionStart` hook (SPEC-058 REQ-004); `allow` and `defer` unreachable (SPEC-058 REQ-005); the meaning of `off`, `audit` and `warn` and operator-only mode changes (SPEC-058 REQ-006); explicit, recorded fail-open (SPEC-058 REQ-009); closed templates and a content-free record (SPEC-058 REQ-012); bounded execution and no tool-call field used as a path argument (SPEC-058 REQ-013); the governance boundary (SPEC-058 REQ-015). The SPEC-058 requirements about the compiler, the operator profile, `block`, `TaskCreated` and the liveness attestation have no object in this plugin, because the owner excluded those parts. They are not waived for the guard.

### Interpretations that are not departures

Each one is a reading by the drafting agent of how a SPEC-058 rule applies to a plugin without a profile. Each needs the independent check of T001 before code is written. If the reviewer disagrees, the more conservative option named here applies.

- **I-1, record.** The `audit` mode of SPEC-058 REQ-006 records the decision the plugin would have taken, and SPEC-058 REQ-012 defines that record as content-free, private and outside the repository. The owner authorized `audit`, so this plugin keeps that record (REQ-014). SPEC-058 SC-012 already delivers a notice "at most once per notice id and agent"; REQ-010 reads the same record back for that purpose. Conservative option: no record at all. Then `audit` computes and discards, and the `Stop` report uses only the stateless rules of REQ-010 with the bounded repeats stated in [Risks and assumptions](#risks-and-assumptions).
- **I-2, mode source.** SPEC-058 reads the mode from operator-owned settings at three scopes and from the compiled profile. Without the profile and the resolver, this plugin has one user-level mode file (REQ-006). Conservative option: the same file; there is no smaller source.
- **I-3, package content.** SPEC-058 SC-004 lists a pinned copy of the ownership module among the package files. This plugin carries no ownership logic, so it carries no copy. Departure (a) replaces the inventory. Conservative option: none needed; fewer files.
- **I-4, cwd.** SPEC-058 SC-013 forbids passing a tool-call field as a path argument. The `cwd` of the hook input is a host field, not a tool-call field, and decision 16 (b) names it as the key. `hook-check` uses it only after the containment test of REQ-007.

## Design

### Package layout

The companion lives in `integrations/agent-braid-notify/`, a sibling of `integrations/agent-braid/`. The repository tests reject a `hooks/` directory anywhere under `integrations/agent-braid/`, and those tests do not change.

```text
integrations/agent-braid-notify/
  .claude-plugin/plugin.json     name, version, engines, description "experimental"
  hooks/hooks.json               the registrations of the table below, and nothing else
  scripts/notify-hook.sh         the only executable; POSIX sh
  README.md                      what it does, what it stores, how to turn it off
```

The marketplace gains a second entry, `agent-braid-notify`. The main plugin does not list the companion in `dependencies`, and the companion does not list the main plugin. If the main plugin is missing, the companion does nothing.

### Hook registrations

This table is the whole of `hooks/hooks.json`. It is closed: a registration outside it fails REQ-002.

| # | Event | Matcher | `if` | `async` | Timeout | Purpose |
|---|---|---|---|---|---|---|
| H1 | `Stop` | none | none | no | 3 s | Piece 2, integration report |
| H2 | `PreToolUse` | `Bash` | `Bash(git *)` | no | 3 s | Piece 3, notice at integration |
| H3 | `Stop` | none | none | yes | 2 s | Inbox: the turn ended |
| H4 | `PreToolUse` | `AskUserQuestion` | none | yes | 2 s | Inbox: a question is open |
| H5 | `PermissionRequest` | closed list of tool names, see below | none | yes | 2 s | Inbox: an approval is open |
| H6 | `Notification` | `permission_prompt\|idle_prompt\|elicitation_dialog\|elicitation_url_dialog\|elicitation_complete\|elicitation_response\|agent_needs_input\|agent_completed` | none | yes | 2 s | Inbox: host notifications |

Every handler is `type: "command"` and runs `"${CLAUDE_PLUGIN_ROOT}"/scripts/notify-hook.sh <handler-id>`. No handler sets `onFailure: "block"`. H2 sets `onFailure: "continue"` explicitly. The host documentation says `onFailure` has no effect on `Stop` and on background hooks, so H1 and the `async` handlers rely on the wrapper (REQ-005).

H5 lists tool names one by one: `Bash`, `Edit`, `Write`, `NotebookEdit`, `WebFetch`, `WebSearch`, `Agent`, `Skill` and the MCP pattern `mcp__.*`. The probe may shorten this list; it never adds the plan-exit tool or a wildcard (REQ-003).

The `async` flag is what makes H3 to H6 observers: the host documentation says an `async` hook cannot block or control behaviour, because the action it would have controlled has already gone ahead.

### Leaving `/plan` untouched

The host documentation says that when a plugin's `hooks/hooks.json` names the `ExitPlanMode` tool in a matcher at session start, `/plan` enters plan mode instead of opening its sidebar. It also lists a `*` matcher among the reasons to turn the sidebar off. So:

- No matcher, `if` rule or script of the built companion contains the string `ExitPlanMode`, including inside a negative pattern.
- No `PreToolUse` or `PermissionRequest` registration has an empty matcher, `*` or `.*`.
- The inbox gets a "plan waiting" row from another signal: the `permission_prompt` or `idle_prompt` notification of H6. With that signal alone the row type is `attention (approval or plan)`; the viewer does not guess which.

A static test checks the first two points on the built package (SC-003). The probe checks on a host that `/plan` behaves the same with and without the companion ([probe protocol](probe-protocol.md), session P9).

### The wrapper

`notify-hook.sh` is the only code the host runs. Its contract:

1. It always exits 0 and never writes to standard error. No path through it returns exit code 2.
2. It reads the mode with shell built-ins first. In mode `off` it exits before starting any other process.
3. It finds the main runtime ([next section](#finding-the-main-runtime)). If it cannot, it prints nothing.
4. For H1 and H2 it runs `launch plugin hook-check --handler <id>` with the hook input on standard input. It prints the child's output only if the child exited 0, the output is one line that starts with `{`, is at most 4 KiB, and contains none of the strings `permissionDecision`, `"decision"`, `"continue"`, `updatedInput`, `systemMessage`. Otherwise it prints nothing.
5. For H3 to H6 it runs `launch view forward-pending --handler <id>` with the hook input on standard input, discards all output and prints nothing.
6. It passes no part of the hook input as an argument or environment value. The handler id is a literal from `hooks.json`.

Printing nothing with exit 0 is the documented "no opinion" outcome for every event used here.

### Finding the main runtime

A command hook receives only its own plugin root. The host documentation describes the plugin cache as `cache/<marketplace>/<plugin>/<version>/`, with `${CLAUDE_PLUGIN_ROOT}` pointing at the version directory, and says a replaced version directory receives an `.orphaned_at` marker.

The wrapper looks for the main plugin's `launch` file with this closed rule:

1. Candidates are `"$CLAUDE_PLUGIN_ROOT"/../../agent-braid/*/launch`: the same marketplace, plugin `agent-braid`.
2. If there is none, candidates are `<plugins root>/cache/*/agent-braid/*/launch`, where the plugins root is `$CLAUDE_CODE_PLUGIN_CACHE_DIR` when set and `~/.claude/plugins` otherwise. Both are documented by the host.
3. A candidate is dropped if its version directory contains `.orphaned_at`, if `launch` is not a regular file owned by the current user, or if `launch` or its directory is a symbolic link.
4. Exactly one candidate must remain. With none or several, the wrapper prints nothing.

No hook input field or file content can name the runtime, and the wrapper ignores `AGENT_BRAID_PLUGIN_ROOT`. A main plugin that predates `hook-check` makes the child exit non-zero, which rule 4 of the wrapper turns into silence.

This rule depends on the documented cache layout. The probe checks it on a host (session P8). If the layout is not what the documentation says, the fallback is to publish the pilot without pieces 2 and 3, as the pilot gate allows, and to open an issue; a pointer file written by the installer is the next design to review, not a silent substitute.

### `hook-check` (piece 1)

`agent-braid plugin hook-check --handler <H1|H2>` is a new subcommand of the main plugin's command line. It is not an MCP tool, so the model does not see it, it takes no admission lock, and local telemetry does not count it as a model call.

Input: one hook input object on standard input, at most 1 MiB. Output: exactly one JSON object on standard output, on one line. Exit status: 0 in every case that does not crash.

Order of work, stopping with `{}` at the first step that fails:

1. Parse the input. Read only `hook_event_name`, `cwd`, `session_id`, `agent_id` (presence only), `stop_hook_active`, `background_tasks` (types and count only) and, for H2, `tool_name` and `tool_input.command`.
2. Read the mode. `off` returns `{}`.
3. Read the workspace registry from disk now, not from a connection snapshot. Resolve `cwd` to a canonical path; a `cwd` that is or passes through a symbolic link returns `{}`. Find a registered workspace whose root, or one of whose registered worktree roots, contains that path. This step runs no `git` and opens nothing under `cwd`.
4. Run `git` only inside that workspace, with the environment allowlist of the git adapter (inherited `GIT_DIR`, `GIT_WORK_TREE` and similar are dropped; `GIT_LITERAL_PATHSPECS=1`), within a budget of 2 s and a fixed number of commands.
5. Build the notice for the handler (pieces 2 and 3).
6. Apply the once-only rule of REQ-010.
7. In `warn`, print the notice. In `audit`, print `{}`.

`hook-check` opens no file for writing and creates no file, directory, ref or Git object. The `textualMerge` computation uses the scratch repository of the git adapter under the system temporary directory, which is removed before exit; nothing is written to the workspace or its object store. When the wrapper opens descriptor 3, `hook-check` writes at most one record line to it (REQ-014); the wrapper appends that line to the record.

The output is one of two shapes and no other:

```json
{}
```

```json
{"hookSpecificOutput": {"hookEventName": "Stop", "additionalContext": "<text from a closed template>"}}
```

### Piece 2: the `Stop` report

Trigger conditions, all required:

- The event fired in the main session (no `agent_id`).
- `stop_hook_active` is not true.
- `background_tasks` lists no task of type `subagent`, `workflow`, `teammate` or `shell`. Work in flight is never reported as finished; the report waits for a later `Stop`.
- At least two candidate branches exist. A candidate is a branch checked out in another worktree of the same registered workspace that has at least one commit not reachable from the `HEAD` of the session's worktree. At most 8 candidates are analysed, the most recently updated first; pairs that involve the rest are counted as unknown.

The report runs the `kind: git` analysis over the candidates and reads `textualMerge` for every pair (clean, conflict or unavailable). Then:

- At least one pair with `textualMerge: conflict`: the notice lists those pairs (template N1).
- No conflict: nothing is sent to the model. Pairs that change the same files and merge cleanly appear only as a count inside N1 when a conflict also exists, in one sentence that says a clean merge does not show independence.
- Pairs that could not be analysed are counted as unknown inside N1. Unknown is never shown as clean.

The host documentation says `additionalContext` on `Stop` makes the conversation continue so the model can act on it. So a `Stop` notice costs one more model turn, and the terminal shows a "Stop hook says" line. The product text says this plainly (REQ-016). "Blocks nothing" means: no tool call, permission or stop is refused; it does not mean the report is free.

### Piece 3: the notice at integration

H2 fires for `Bash` commands that the host matches against `Bash(git *)`. `hook-check` reads `tool_input.command` in memory and splits it with a closed tokenizer. It acts only when it finds exactly one `git` invocation whose subcommand is `merge`, `cherry-pick` or `rebase`, after skipping the global options `-C <path>` and `-c <name>=<value>`. Anything it cannot parse with certainty returns `{}`.

The operand is never passed to a subprocess. `hook-check` lists the local branch names of the workspace with `git for-each-ref`, and uses the operand only if it is byte-equal to one of those names. It then works with the name that `git` returned. A commit id, a remote ref, an expression such as `HEAD~2` or an unmatched string returns `{}`.

With a matched branch, `hook-check` computes `textualMerge` between `HEAD` and that branch. A conflict produces template N2. A clean or unavailable result returns `{}`.

For `rebase` and `cherry-pick` the check compares the two branch tips. Replaying commits one by one can differ from that, and template N2 says so for those two subcommands.

The host documentation says `PreToolUse` `additionalContext` is added "alongside the tool result". The notice therefore arrives with the result of the merge, not before it. No text of this product says otherwise.

### Templates

The templates are the only model-visible text. They are constants in the main runtime. Their variable fields are decimal counts and lowercase hexadecimal commit-id abbreviations of 12 characters, and nothing else. They carry no branch name, path, file content, author, user name, message or command text. A branch is identified by the abbreviated id of its tip commit, which the model can resolve with `git`.

- **N1 (`Stop`).** "Agent Braid notice (experimental, advisory). git merge-tree reports a textual conflict for {c} pair(s) of agent branches in this workspace, by tip commit: {pairs}{more}. {s} other pair(s) change the same files and merge cleanly; that does not show they are independent. {u} pair(s) could not be analysed. Nothing was blocked."
- **N2 (`PreToolUse`).** "Agent Braid notice (experimental, advisory). git merge-tree reports a textual conflict between the current HEAD and the branch at {tip}.{replay} This notice arrived together with the result of the command and did not block it."

`{pairs}` holds at most 4 pairs written `<tip>/<tip>`; `{more}` is empty or " and {n} more"; `{replay}` is empty or " The check compared branch tips; a replay of single commits can differ.". A notice is at most 600 characters.

### Modes

| Mode | `hook-check` | Inbox forwarding | Record |
|---|---|---|---|
| `off` | Not started; the wrapper exits first | Not started | Nothing |
| `audit` | Computes the notice and prints `{}` | Runs | One line with `would-warn` |
| `warn` | Prints the notice | Runs | One line with `additionalContext` |

The mode is one word in the file `notify/mode` under the Agent Braid data directory (the same private per-user directory as the registry, outside every repository). An absent file means `warn`: installing the companion is the consent, and a fresh install starts in `warn`. A file with any other content means `off`.

The operator changes the mode with `agent-braid plugin notices --mode <off|audit|warn>` and reads it with `agent-braid plugin notices --status`. `--mode off` is the single order that turns the plugin off; `claude plugin disable` and uninstalling also work. The hook path never writes the mode file, and no hook input can name it or change it.

The inbox forwarding has its own switch, `agent-braid plugin notices --inbox <on|off>` (default `on`), so a user can keep the inbox and silence the notices, or the reverse. With `--inbox off` the wrapper exits for H3 to H6 before starting any process.

### The notice record

The record is the file `notify/notices.log` in the same directory. One line per computed notice, seven space-separated fields, each from a closed alphabet:

`<format> <UTC second> <session digest> <handler> <mode> <outcome> <notice digest>`

- Session digest: the first 16 hexadecimal characters of SHA-256 over an installation salt and `session_id`.
- Notice digest: the first 16 hexadecimal characters of SHA-256 over the base commit id, the sorted tip commit ids and the `textualMerge` status of each pair.
- Outcome: `additionalContext` or `would-warn`.

The record holds no path, branch name, commit id, command, prompt, message or file content. Lines older than 14 days are dropped the next time the wrapper appends, and the file never exceeds 256 KiB. It is never sent anywhere. The product's full-deletion order removes the `notify/` directory, and the data note lists it.

### Inbox observation hooks

H3 to H6 serve the SPEC-061 inbox. The wrapper pipes the hook input to `agent-braid view forward-pending`, defined in the [SPEC-061 inbox amendment](../061-activity-viewer/amendment-inbox-20261224.md). That command reduces the input in memory to a small envelope (event, notification type, tool name, session and agent identifiers, and, only inside a registered workspace, the branch name), posts it to the viewer on `127.0.0.1` if a viewer is running, and exits 0 without output. With no viewer running it exits at once. Events are not queued.

The text of a question leaves the hook process only when the user has turned that on at the source with `agent-braid plugin notices --inbox-text on` (default `off`) and has also started the viewer with its own text switch. It then travels only in the body of the loopback request. It is never written to the record, an argument, an environment value or a temporary file.

## Requirements and acceptance scenarios

Every requirement has planned evidence only. Verification procedures are in [validation-plan.md](validation-plan.md).

### REQ-001 — A separate plugin that the main plugin never brings

The notices MUST ship only in the companion plugin `agent-braid-notify`, and the main plugin MUST contain and register no hook.

**SC-001:** Given the built distribution with and without the companion, when both are inspected, then the main plugin tree is byte-identical in the two builds, it contains no `hooks` directory or hook registration, it does not name the companion in `dependencies`, the companion is a second marketplace entry with its own inventory, `install.sh` installs the companion only with the explicit option, and updating an installed main plugin installs no companion.

### REQ-002 — Exactly four events and a closed registration table

The companion MUST register hooks only for `Stop`, `PreToolUse`, `Notification` and `PermissionRequest`, exactly as in the registration table, and MUST contain no skill, MCP server, mod, monitor, channel, agent definition or `SessionStart` hook.

**SC-002:** Given the built companion, when its files are listed and `hooks/hooks.json` is parsed, then the registrations equal H1 to H6 (or a subset the probe selected and T002 recorded), every handler is a `command` handler that runs `notify-hook.sh`, no other event name appears, and no file outside the layout of this specification exists.

### REQ-003 — `/plan` keeps its behaviour

The companion MUST NOT name the `ExitPlanMode` tool in any matcher, rule or script, and MUST NOT use an empty or wildcard matcher on `PreToolUse` or `PermissionRequest`.

**SC-003:** Given the built companion, when every file is searched, then the string `ExitPlanMode` has zero matches and every `PreToolUse` and `PermissionRequest` matcher is a non-empty list of literal tool names or the pattern `mcp__.*`; and given a host session with the companion enabled, when the user runs `/plan`, then it behaves as in a session without the companion (host observation, probe session P9).

### REQ-004 — The only output is `additionalContext` or nothing

`hook-check` and the wrapper MUST emit either `{}`, nothing, or one object whose only member is `hookSpecificOutput` with `hookEventName` and `additionalContext`, and MUST NOT emit `ask`, `deny`, `allow`, `defer`, `decision`, `continue`, `updatedInput`, `systemMessage`, `permissionDecision` or exit code 2.

**SC-004:** Given every input of the conformance vectors (each handler, each mode, each analysis result, malformed input), when `hook-check` and the wrapper run, then every output is one of the two shapes of this specification, every exit status of the wrapper is 0, and a static scan of the sources finds none of the forbidden members as an output key.

### REQ-005 — Fail open

A failure of any part MUST leave the session exactly as it would be without the companion: the wrapper exits 0 with no output.

**SC-005:** Given a missing main plugin, a main plugin without `hook-check`, a crash of the child, a child exit status of 2, a child that outlives its budget, output that is not one JSON line, output over 4 KiB, an unreadable registry, an unreadable mode file and a missing `git`, when each handler runs, then the wrapper prints nothing and exits 0; and given a host session with a wrapper that sleeps past its timeout, when a `git merge` and a turn end happen, then the command runs and the turn ends (host observation, probe sessions P5 and P6).

### REQ-006 — Modes `off`, `audit` and `warn`, with `warn` after install

The companion MUST support exactly the modes `off`, `audit` and `warn`, MUST start in `warn` when no mode was ever set, and MUST change mode only through the operator command.

**SC-006:** Given no mode file, when a handler runs on a seeded conflict, then the notice is printed; given `audit`, then `{}` is printed and one `would-warn` line is recorded; given `off`, then no child process starts and nothing is recorded; given a mode file with other content, then the behaviour is `off`; and given any hook input, including one whose fields contain the mode file's path, then the mode file is unchanged after the run.

### REQ-007 — `hook-check` is read-only and answers only for a registered workspace that contains the cwd

`hook-check` MUST return `{}` unless the canonical `cwd` lies inside a registered workspace root or a registered worktree root, MUST run no `git` and open nothing under `cwd` before that test passes, and MUST write nothing to the workspace, the registry or any persistent location.

**SC-007:** Given a registry with workspace W, when `hook-check` runs with `cwd` inside W, inside a registered worktree of W, in an unregistered repository, in a directory that is a symbolic link into W, in a parent of W and with a missing `cwd`, then only the first two can produce a notice and the others return `{}` with no `git` process started and no file opened under `cwd` (checked by a process and file-access trace in the test); and given a snapshot of the workspace, the registry directory and the Git object store before and after any run, then nothing changed.

### REQ-008 — The main runtime is found by a closed rule

The wrapper MUST locate the main plugin only by the cache rule of this specification and MUST print nothing when zero or several candidates remain.

**SC-008:** Given synthetic plugin caches with one valid main plugin, none, two non-orphaned versions, one orphaned and one valid version, a `launch` that is a symbolic link, and a `launch` owned by another user, when the wrapper runs, then it executes only the single valid `launch`, and prints nothing in the other cases; and given an environment that sets `AGENT_BRAID_PLUGIN_ROOT` to another path, then the result is the same.

### REQ-009 — The `Stop` report warns only on a textual conflict and never calls work independent

In `warn`, a `Stop` notice MUST be sent only when at least one pair of candidate branches has `textualMerge: conflict`, MUST count unknown pairs as unknown, and MUST NOT state or imply that any pair is independent.

**SC-009:** Given seeded workspaces with (i) two branches in textual conflict, (ii) two branches that change the same file and merge cleanly, (iii) two branches with disjoint files, (iv) one conflicting pair plus one pair that cannot be analysed, (v) a single candidate branch, (vi) a running background subagent and (vii) more than 8 candidates, when H1 runs, then a notice is sent only for (i), (iv) and, when a conflict is among the analysed pairs, (vii); the notice of (iv) counts one unknown pair; (vii) counts the pairs not analysed as unknown; and no output contains the word "independent" except inside the fixed sentence of template N1.

### REQ-010 — A `Stop` notice is not repeated

A `Stop` notice MUST NOT be sent when `stop_hook_active` is true, and MUST be sent at most once per notice digest and session.

**SC-010:** Given a session where H1 has sent a notice, when `Stop` fires again with `stop_hook_active` true, then `{}` is returned; when `Stop` fires in a later turn with the same branch tips, then `{}` is returned because the record holds that notice digest for that session; when a tip has moved, then a new notice is sent; and when another plugin's `Stop` hook caused the continuation, then at most one notice per digest is still sent.

### REQ-011 — The integration notice uses only a branch name that Git itself listed

For H2, `hook-check` MUST act only on `git merge`, `cherry-pick` and `rebase`, and MUST use the operand only when it is byte-equal to a local branch name returned by `git for-each-ref`.

**SC-011:** Given commands `git merge b`, `git -C . merge b`, `git -c x=y merge b`, `cd d && git merge b`, `git merge $(cat f)`, `git merge HEAD~1`, `git merge <commit id>`, `git push`, `git rebase b`, `git cherry-pick b` and a command the tokenizer cannot split, where `b` conflicts with `HEAD`, when H2 runs, then a notice is sent for the forms that name `b` literally, the notices for `rebase` and `cherry-pick` carry the replay sentence, every other form returns `{}`, and a process trace shows that no argument of any subprocess contains a string taken from `tool_input`.

### REQ-012 — Closed templates without repository text

Model-visible text MUST come only from templates N1 and N2, with decimal counts and 12-character hexadecimal commit-id abbreviations as the only variable fields.

**SC-012:** Given workspaces whose branch names, file names and commit messages contain instructions, control characters, bidirectional overrides and a user name, when notices are built, then every notice matches the regular expression of its template, contains none of those strings, and is at most 600 characters.

### REQ-013 — Bounded, local execution

A handler MUST finish within its budget, MUST run `git` only with the environment allowlist and only inside the resolved workspace, MUST NOT launch `claude`, and MUST NOT open a network connection other than the loopback request of the inbox forwarder.

**SC-013:** Given an inherited `GIT_DIR` that points at another repository, when H1 and H2 run, then no object of that repository is read; given a workspace where `git` takes longer than the budget, then `{}` is returned within the timeout; and given a trace of H1 and H2, then no socket is opened and no `claude` process is started.

### REQ-014 — The record is content-free, private, bounded and deletable

The companion MUST persist nothing except the mode and switch files and the notice record, and the record MUST hold only the seven fields of this specification.

**SC-014:** Given runs over workspaces with sentinel strings in paths, branch names, commit messages, commands and question text, when the `notify/` directory is read, then no sentinel and no commit id appears, every line matches the record grammar, the directory and its files are owner-only, lines older than 14 days are gone after the next append, the file is at most 256 KiB, and the full-deletion order removes the directory.

### REQ-015 — The inbox hooks only observe

Handlers H3 to H6 MUST run in the background, MUST print nothing, MUST send only the reduced envelope to `127.0.0.1`, and MUST NOT delay or change a session when the viewer is closed or stalled.

**SC-015:** Given no running viewer, a running viewer, and a process that accepts the connection and never answers, when H3 to H6 run, then the wrapper output is empty in all three, the forwarder exits within 2 s, and the posted body holds only the envelope fields; and given question text containing a sentinel with the source switch off, then the sentinel is absent from the posted body.

### REQ-016 — The product text says what the notices are

Every description of the companion MUST say that it is experimental, that it informs and does not prevent, that a `Stop` notice makes the model take one more turn, that writes through `Bash` are not seen, and MUST NOT claim that notices are useful or that they prevent conflicts.

**SC-016:** Given the companion README, the one-page guide and the release notes, when they are read against this list, then each statement is present, the measured false-notice rate of T012 is published with its figure, and no sentence claims usefulness or prevention.

### REQ-017 — Pieces 4 and 5 stay unbuilt until their own conditions hold

The companion MUST NOT register a hook on `Edit`, `Write` or `NotebookEdit`, MUST NOT keep a cross-session record, and MUST NOT ship the `braid-gate` workflow, until T016 and T017 are opened by their recorded preconditions.

**SC-017:** Given the built companion, when it is inspected, then no `PreToolUse` registration matches `Edit`, `Write` or `NotebookEdit`, no file holds a path digest, and no `workflows` directory exists.

### REQ-018 — Packaged as experimental, with its own verification

The companion MUST be built, inventoried and verified as its own package, MUST be labelled experimental in its manifest and marketplace entry, and MUST NOT be described as having passed gate G1.

**SC-018:** Given a build with the companion, when the package is verified, then its inventory covers every file, two builds are byte-identical, the manifest description and the marketplace entry contain "experimental", and no text cites a G1 outcome.

## Non-functional requirements

### REQ-019 — Latency budget

A handler that returns `{}` SHOULD add at most 300 ms at the 95th percentile, and a handler that analyses SHOULD finish within 2 s; both figures are proposed criteria, not measurements, and T002 and T012 MUST record the measured values with the host version.

**SC-019:** Given 20 cold and 20 warm runs of each handler on the reference machine, when durations are recorded, then the percentiles are published as measured, and a miss of a proposed figure is reported as a miss, not hidden.

### REQ-020 — Supported platforms and host versions

The companion MUST work with POSIX `sh` on macOS arm64 and Linux x86_64 without any dependency other than the main plugin, and the installer MUST refuse to add it on a Claude Code version below the declared minimum.

**SC-020:** Given `dash` and the macOS `sh`, when the wrapper tests run, then both pass; and given a Claude Code version below the minimum, when `install.sh` is asked for the companion, then it installs only the main plugin and says why. The declared minimum is the version the probe ran on, and never below 2.1.354. The installer checks the version itself, because hosts older than 2.1.323 ignore `engines`.

## Security and privacy

### REQ-021 — What a handler may read from the hook input

A handler MUST NOT read `transcript_path`, `last_assistant_message`, `tool_response`, the prompt or any file named by the hook input, and MUST read `tool_input.command` only in memory to classify the `git` subcommand.

**SC-021:** Given hook inputs with sentinels in each of those fields and a file-access trace, when H1 and H2 run, then no sentinel appears in any output, record or argument, and the transcript file is never opened.

### REQ-022 — The viewer credential stays out of arguments, environment and logs

The inbox forwarder MUST read the ingest token only from its owner-only file and MUST NOT place it in an argument, an environment value, the record or any output.

**SC-022:** Given a running viewer and a process listing taken while the forwarder runs, when arguments, environment and the `notify/` directory are searched for the token, then there are zero matches.

Other obligations are carried by the requirements above: no decision or permission (REQ-004); no repository text reaches the model (REQ-012); no content in the record (REQ-014); question text only by double opt-in and only in memory (REQ-015 and the SPEC-061 inbox amendment); no read outside a registered workspace (REQ-007).

Limit: the mode file and the record belong to the user, so an agent with shell access can change them. The effect is bounded to advisory text being shown or silenced; no permission depends on them.

## Terminology

- **Companion**: the plugin `agent-braid-notify`. **Main plugin**: `agent-braid`.
- **Handler**: one row H1 to H6 of the registration table.
- **Wrapper**: `scripts/notify-hook.sh`.
- **Mode**: `off`, `audit` or `warn`.
- **Outcome**: `additionalContext` or `would-warn`.
- **Candidate branch**: defined in [Piece 2](#piece-2-the-stop-report).
- **`textualMerge`**: `clean`, `conflict` or `unavailable`, the result of `git merge-tree` in the `kind: git` analysis.
- **Notice digest**, **session digest**, **record**: defined in [The notice record](#the-notice-record).
- **Envelope**: the reduced event the inbox forwarder sends, defined in the SPEC-061 inbox amendment.

Shared terms follow the root `TERMINOLOGY.md`.

## Scientific boundaries and compatibility

- Claim level: engineering behaviour only. A notice reports what `git merge-tree` returned for two commits. It is not a statement about semantic independence, test results or safety.
- No utility claim. The seeded test of T012 measures detection and false notices on constructed cases; it is not evidence that notices help a user. That question stays with gate G1.
- The exploratory count behind the precision rule (134 conflicts in 493 `conflicting` pairs of one person's branches in one repository) motivates the rule and proves nothing about other repositories.
- Compatibility: additive. No existing command, tool, schema or package inventory of the main plugin changes, except the new subcommands `plugin hook-check`, `plugin notices` and `view forward-pending`. The registry gains no key, so a return to alpha.9 still reads it.
- Dependencies on other tracks: the overlap fix (T1), the git environment allowlist and `textualMerge` (T2). `hook-check` is not built on the unfixed analyzer.

## Risks and assumptions

- Assumption: the plugin cache layout is as the host documents it (REQ-008). If not, pieces 2 and 3 are not shipped in the pilot.
- Assumption: `additionalContext` reaches the model on `Stop` and `PreToolUse` from a plugin command hook (REQ-009, REQ-011). Not observed yet; probe sessions P1 to P3.
- Assumption: `async` works for plugin command hooks on the four events (REQ-015). If not, H3 to H6 become synchronous handlers that detach the forwarder and return at once.
- Risk: a `Stop` notice in `claude -p` may change the final answer of an automated run (REQ-016). The probe measures it; the guide tells automation users to set `audit` or `off`.
- Risk: under interpretation I-1's conservative option there is no record, and REQ-010 keeps only the `stop_hook_active` rule. Then the same notice can repeat at each later turn end while the conflict lasts, each time at the cost of one model turn. In that case piece 2 ships in `audit` only and piece 3 carries the `warn` notices, and SC-010 is restated before code is written.
- Risk: managed settings with `allowManagedHooksOnly` stop every hook of this plugin unless the administrator force-enables it. The pilot must be useful without the companion (REQ-005).
- Risk: the host changes hook behaviour between versions; versions 2.1.353 and 2.1.354 changed failure handling within one week (REQ-020). The installer pins a minimum and the probe is repeated before each release that raises it.
- Risk: the scratch repository used by `textualMerge` ignores the repository's merge drivers and attributes, so a result can differ from the user's real merge (REQ-009). The notice names `git merge-tree` as its source.
- Risk: the tokenizer misses unusual command forms (REQ-011). A miss is silence, never a wrong notice.
- Risk: H2 starts a process for every `git` command the model runs (REQ-019). Mode `off` costs one shell start and no interpreter.

## Exit criteria

- REQ-001 to REQ-022: each scenario has a recorded pass, failure or pending result with the candidate commit, from commands that actually ran.
- Host observations P1 to P10 of the probe are recorded with the host version before any release text relies on them; an observation not made is published as "not observed".
- T012 publishes detection, false-notice rate, latency and added context for the seeded cases.
- An agent that did not write the code has reviewed the security of the hooks and of `hook-check`, with no critical or high finding open (T014).
- The pilot gate allows release without notices. If REQ-009 to REQ-011 fail, the companion ships with the inbox hooks only, and the release says so.

## Open questions

- OQ-1 (independent reviewer, T001): do decision 16 and SPEC-058 REQ-006 and REQ-012 authorize the notice record of REQ-014 for pieces 1 to 3, and reading it back for REQ-010? If the answer is no, the conservative option of I-1 applies.
- OQ-2 (independent reviewer, T001): is one user-level mode file an acceptable reading of "operator-owned settings" for a plugin without a profile (I-2)?
- OQ-3 (probe, T002): which of the H5 tool names produce a `PermissionRequest` that the inbox can use, and does `PermissionRequest` fire for `AskUserQuestion`?
- OQ-4 (owner): may the piece 4 record of decision 16 share a directory with the notice record, or must it be separate? Not needed before T016.
- OQ-5 (owner): do colleagues' managed settings restrict plugin hooks? Asked with the pilot kit; the design assumes they might.

## Evidence and unresolved findings

Obtained evidence: none. Documentation facts in this specification were read from the Claude Code documentation as fetched on 2026-12-24 (newest changelog entry 2.1.358) and are not host observations. The only earlier host receipt in this repository concerns other events (SPEC-061 host verification of 2026-11-01, on 2.1.292).
