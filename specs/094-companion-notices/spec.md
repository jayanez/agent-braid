# SPEC-094: Companion plugin for automatic notices (experimental)

**Milestone:** PILOT — Team pilot (pieces 1 to 3 and the inbox observation hooks). Pieces 4 and 5 follow after the beta.

**Status:** draft design. Nothing here is implemented, built, installed or observed on a host. None of the four hook events of this specification has run on a host for this project. The assurance record of this feature is not written yet. The design was written by the tech lead agent (model: Claude Fable 5.2) under the owner's delegation of 2026-12-24; that is evidence of who drafted it, not owner approval of its details. The owner's own decisions are quoted in [Owner decisions](#owner-decisions-quoted). Human review: pending.

**Revision r1 (2026-12-24).** This text applies the findings of a design review by a second Claude Fable 5.2 agent that did not write the first draft. The review read the documents and the Claude Code documentation; it ran no host session. Where the reviewer disagreed with the draft, the more conservative option was taken. The dated decision record of T001 is not written yet, so every reading in [Readings of SPEC-058](#interpretations-that-are-not-departures) is still open to refutation there.

## Purpose and scope

The published `agent-braid` plugin ships no hooks, so it acts only when the model decides to call it. In SPEC-091 the model called it in 53 of 300 attempts when the tool was not named, and no wording reached the 0.5 minimum. More text does not fix this.

This specification adds a second, separate plugin, `agent-braid-notify`, that carries the hooks. It tells the model about a textual merge conflict when the model merges or rebases onto another branch, it records, without telling the model, what it would have reported at the end of a turn, and it forwards "a session is waiting for a person" events to the local viewer. It decides nothing: its only model-visible output is `additionalContext` built from closed templates.

It is **not** the guard of SPEC-058. It has no policy compiler, no operator profile, no `block` mode and no decision. It leaves SPEC-058 in the four points the owner fixed (see [The four departures](#the-four-departures)). Every other place where this design reads a SPEC-058 rule in its own way is listed, with its authority, in [Readings of SPEC-058](#interpretations-that-are-not-departures).

### Pieces

| Piece | What | When |
|---|---|---|
| 1 | `hook-check`: a read-only command of the main plugin that turns one hook input into one hook output | Now (pilot) |
| 2 | `Stop` in the main session: integration report, **recorded only** in this delivery (it sends nothing to the model; see reading I-1) | Now (pilot) |
| 3 | `PreToolUse` on `git merge` and `git rebase`: notice at integration time. This is the only piece that sends a notice in `warn`. `git cherry-pick` is not covered | Now (pilot) |
| Inbox | Observation hooks that forward pending-attention events to the viewer (SPEC-061 inbox amendment) | Now; published even if the pilot ships without notices |
| 4 | `PreToolUse` on `Edit`, `Write` and `NotebookEdit`: another agent is touching this file | Later (REQ-017) |
| 5 | The `braid-gate` workflow as a plugin command | Later (REQ-017) |

Each piece is observed on a host before the next one is built.

### Out of scope

- Any host decision: `ask`, `deny`, `allow`, `defer`, an input rewrite, a stop or a permission.
- Preventing a conflict. A `PreToolUse` notice arrives together with the result of the command. In this delivery no notice reaches the model before integration: the `Stop` report is recorded only.
- `git cherry-pick`, and every `git` command form outside the two accepted in [Piece 3](#piece-3-the-notice-at-integration).
- Writes made through `Bash`, which no hook of this plugin sees.
- Codex and OpenCode. This companion is for Claude Code only.
- Agent teams, `agent` hooks, Code Mode, channels, monitors and OpenTelemetry traces. None is used.
- Any claim that the notices are useful. That needs gate G1 of SPEC-057, which this specification does not replace.

## Authorities

Constitution clause zero and Articles 5, 6, 12 to 15, 19 to 21, 23 and 25; GOVERNANCE.md; ADR 0021 (no model-callable grants); ADR 0024 native AI plugins (the main plugin has no hooks), amended only for this companion by the [ADR 0050 draft](drafts/adr-0050-companion-notices-draft.md); ADR 0032 (viewer), amended for the inbox by the [ADR 0051 draft](drafts/adr-0051-inbox-observer-draft.md); `docs/theory/CLAIM_DISCIPLINE.md`; SPEC-058 (in force except the four departures, as read in I-1 to I-9); SPEC-059 (the cross-session record of piece 4); SPEC-061 and its [inbox amendment](../061-activity-viewer/amendment-inbox-20261224.md); SPEC-046 (plugin package and registry).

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

These are the four points the owner fixed, and the only ones decision 16 authorizes.

The first draft claimed that no other departure was taken or implied. The review refuted that: the draft left SPEC-058 REQ-009 (recorded fail-open) unmet while listing it as kept, and it read other SPEC-058 rules in ways it did not list. This revision removes the unrecorded fail-open (failures are now recorded, REQ-014) and lists every remaining reading as I-1 to I-9. That the design now takes no departure outside the four is a claim of the drafting agent. It is not a finding, and T001 tries to refute it again before any code is written.

| # | SPEC-058 text | This plugin |
|---|---|---|
| (a) | SC-004: the hook inventory is `PreToolUse` on Write and Edit, and `TaskCreated` | The events are `Stop`, `PreToolUse`, `Notification` and `PermissionRequest`, and no other (REQ-002) |
| (b) | SC-013: no network or socket, no launch of `git` or of the Agent Braid CLI, and no write other than the audit record | It may run `git`, call `hook-check`, and send events to the viewer on loopback (REQ-007, REQ-013, REQ-015). It still never launches `claude`. What this costs in further readings is in I-5, I-8 and I-9 |
| (c) | SC-016: no package, listing or release without the G1 release record | It is packaged and published as experimental without that record (REQ-018) |
| (d) | REQ-006: `audit` is the default when enabled | A fresh install starts in `warn` (REQ-006) |

What stays in force from SPEC-058, as applied here: a separate package whose installation is the opt-in, with no skill, MCP server, mod, monitor, channel, agent definition or `SessionStart` hook (SPEC-058 REQ-004); `allow` and `defer` unreachable (SPEC-058 REQ-005); the meaning of `off`, `audit` and `warn`, operator-only mode changes and the report of the source that set the mode (SPEC-058 REQ-006, with the reading I-7 about scopes); explicit, recorded fail-open, with a closed error code for every failure and an error count the operator can read (SPEC-058 REQ-009, met by the failure line of [The record](#the-notice-record)); closed templates and a content-free record that carries `executionAuthorization` false (SPEC-058 REQ-012, with the reading I-1 about its fields); bounded execution and no tool-call field used as a path argument (SPEC-058 REQ-013, with the reading I-6); probe scripts that store only counts, booleans, durations and names, stay outside the repository, and have their hashes in the receipt (SPEC-058 REQ-014, see the [probe protocol](probe-protocol.md)); the governance boundary (SPEC-058 REQ-015). The SPEC-058 requirements about the compiler, the operator profile, `block`, `TaskCreated` and the liveness attestation have no object in this plugin, because the owner excluded those parts. They are not waived for the guard.

### Interpretations that are not departures

Readings of SPEC-058. Each one is a reading by the drafting agent of how a SPEC-058 rule applies to this plugin. Each states the authority it rests on and a conservative option. Each needs the independent check of T001, written down in its dated record, before code is written. If that record disagrees with a reading, the conservative option named here applies.

- **I-1, record (decided conservatively in revision r1).** The first draft kept a record with a salted session digest and a notice digest, and read it back in the hook to send a `Stop` notice only once. The review refuted that reading. The SPEC-058 audit record has a closed field list with no session identifier. Session digests with timestamps in a private directory with expiry are the data that decision 16 authorizes by name for piece 4 only. SPEC-058 SC-012 says "at most once per notice id and agent" and specifies no stored session state. So for pieces 1 to 3 the design now holds: **no session digest, no notice digest, and the hook path never reads the record.** Consequences: REQ-010 keeps only the `stop_hook_active` rule; without a once-only rule a `Stop` notice would repeat at every later turn end while the conflict lasts, each time at the cost of one model turn, so **piece 2 records and does not send**, in every mode; piece 3 carries the `warn` notices.
  What is kept is the record SPEC-058 itself requires and decision 16 leaves in force: one write-only line per would-notice, notice or failure, in the shape of the SPEC-058 audit record, restricted to the fields that have an object here (REQ-014). The reviewer judged this write-only line to be inside decision 16, and also said that it was not written in the first draft, so it is a **new reading**: T005 does not start until T001's dated record adopts it. Authority: SPEC-058 REQ-006 (`audit` records the decision it would have made), REQ-009 (a failure is recorded with a closed code) and REQ-012 (content-free record), all in force under decision 16. Conservative option, if T001's record refuses the line: the companion writes no record at all. Then `audit` computes and discards and cannot be told from `off` by the user, and a failure leaves no trace. Both would be departures from SPEC-058 REQ-006 and REQ-009 that the owner has not authorized, so in that case the companion is not released, the two points go on the owner's list (OQ-7), and the pilot ships without the companion, as its gate allows.
  The question the first draft tried to answer by itself goes to the owner (OQ-6).
- **I-2, mode source.** SPEC-058 reads the mode from operator-owned settings and from the compiled profile. Without the profile, this plugin has one user-level mode file (REQ-006). What this reading drops is stated separately in I-7. Conservative option: the same file; there is no smaller source.
- **I-3, package content.** SPEC-058 SC-004 lists a pinned copy of the ownership module among the package files. This plugin carries no ownership logic, so it carries no copy. Departure (a) replaces the inventory. Conservative option: none needed; fewer files.
- **I-4, cwd.** SPEC-058 SC-013 forbids passing a tool-call field as a path argument. The `cwd` of the hook input is a host field, not a tool-call field, and decision 16 (b) names it as the key. `hook-check` uses it only after the containment test of REQ-007. Conservative option: none smaller; without `cwd` no workspace can be resolved and `hook-check` returns `{}` always.
- **I-5, a second command of the main plugin.** Decision 16 (b) names three things the hook path may do: run `git`, call `hook-check`, and send events to the viewer on loopback. SPEC-058 SC-013 forbids launching the Agent Braid CLI. The inbox handlers launch a second main-plugin command, `agent-braid view forward-pending`, which decision 16 does not name. Authority: decision 16 (b) allows sending events to the viewer, and some process must send them; decision 18 authorizes the viewer to receive them; a POSIX `sh` wrapper cannot post to a socket by itself. Conservative option: the forwarder becomes handlers H3 to H6 of `hook-check` itself, so that the hook path launches only the one command decision 16 names; the SPEC-061 inbox amendment is then corrected to match.
- **I-6, the operand of a `git` command.** SPEC-058 REQ-013 forbids passing a tool-call field as a path argument to a checker or subprocess. Piece 3 reads `tool_input.command` in memory and uses its operand to choose a branch. The operand is compared, byte for byte, with the branch names `git` itself printed, and what reaches a subprocess is the object id `git` printed, never the operand (REQ-011). Authority: decision 16 adopts design T8, whose piece 3 is this notice; SPEC-058 REQ-013's prohibition is on passing the field on, which does not happen. Conservative option: piece 3 is not built, and the release says that the companion sends no notice to the model.
- **I-7, mode scopes and source.** SPEC-058 REQ-006 resolves the mode over three scopes (conversation, repository, user), with a `block` floor, and reports which source set it. This plugin has one scope, the user-level file. That drops the conversation and repository scopes and the floor, which is more than departure (d). The source report is kept: `--status` reports `user` when the file exists and `default` when it does not. Authority: decision 16 excludes the operator profile and limits the modes to `off`, `audit` and `warn`, so the floor has no object; a repository-scope mode would be a file inside the repository, which a guarded agent can write, and SPEC-058 REQ-006 itself forbids reading the mode from such a file. Conservative option: the same single file. If T001's record requires the scopes, the companion is not released until an operator-owned source for them is designed.
- **I-8, forwarding session events.** SPEC-058 SC-004 says that nothing in the guard package implements a recorder or a session-socket component. Handlers H3 to H6 forward session events to the viewer over a loopback socket. Authority: decision 16 (a) and (b) and decision 18, which authorize exactly this. The companion package itself contains only the wrapper; the code that opens the socket is in the main plugin (I-5). It never writes to a host session socket and never sends anything to another session. Conservative option: none smaller than shipping the companion without H3 to H6, which decision 16 and the pilot gate do not ask for.
- **I-9, temporary files.** SPEC-058 SC-013 says the hook writes only the audit record. The `textualMerge` computation needs a scratch Git repository, so `hook-check` writes temporary files outside the workspace ([`hook-check`](#hook-check-piece-1) says what, where and for how long). Authority: decision 16 (b) allows running `git`, and the pilot gate requires that a `warn` notice is sent only when `git merge-tree` reports a textual conflict; `git merge-tree` cannot run without an object store to write to. Conservative option: none that keeps the precision rule; without the scratch repository pieces 2 and 3 are not built.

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

| # | Event | Matcher | `if` | `async` | Host timeout | Purpose |
|---|---|---|---|---|---|---|
| H1 | `Stop` | none | none | no | 6 s | Piece 2, integration report (recorded only) |
| H2 | `PreToolUse` | `Bash` | `Bash(git *)` | no | 6 s | Piece 3, notice at integration |
| H3 | `Stop` | none | none | yes | not enforced | Inbox: the turn ended |
| H4 | `PreToolUse` | `AskUserQuestion` | none | yes | not enforced | Inbox: a question is open |
| H5 | `PermissionRequest` | two matcher groups, see below | none | yes | not enforced | Inbox: an approval is open |
| H6 | `Notification` | `permission_prompt\|idle_prompt\|elicitation_dialog\|elicitation_url_dialog\|elicitation_complete\|elicitation_response\|agent_needs_input\|agent_completed` | none | yes | not enforced | Inbox: host notifications |

Every handler is `type: "command"` and runs `"${CLAUDE_PLUGIN_ROOT}"/scripts/notify-hook.sh <handler-id>`. No handler sets `onFailure: "block"`. H2 sets `onFailure: "continue"` explicitly. The host documentation says `onFailure` has no effect on `Stop` and on background hooks, so H1 and the `async` handlers rely on the wrapper (REQ-005).

**Matchers.** The host documentation says that a matcher made only of letters, digits, `_`, `-`, spaces, commas and `|` is a list of exact names, and that a matcher with any other character is an unanchored JavaScript regular expression. A single matcher `Bash|Edit|…|mcp__.*` would therefore be one regular expression in which `Edit` also matches `NotebookEdit` and `MultiEdit`, and `Agent`, `Skill`, `Write` and `Bash` match any tool whose name contains them. So H5 is two matcher groups in `hooks.json`, both running `notify-hook.sh H5`:

- H5a, an exact list: `Bash|Edit|Write|NotebookEdit|WebFetch|WebSearch|Agent|Skill`.
- H5b, one regular expression: `^mcp__`.

H5b is the only matcher of the companion that takes the regular-expression path. The matchers of H2, H4 and H6 are exact lists. The probe exercises at least one tool of H5a and one MCP tool; it does not shorten the list, because one permission request cannot show which names never produce one (OQ-3). No list ever gains the plan-exit tool or a wildcard (REQ-003).

**Timeouts.** The host documentation says that once an `async` hook runs in the background the host does not enforce `timeout` on it, and that in a `-p` run `async` hooks still running at the end are killed. So for H3 to H6 the host gives no bound at all: the only bound is the wrapper's own watchdog ([The wrapper](#the-wrapper)). For H1 and H2 the host timeout of 6 s is the outer bound, behind the two inner ones. A `-p` run can lose inbox events, the `Stop` event above all; the inbox says so (SPEC-061 inbox amendment).

The `async` flag is what makes H3 to H6 observers: the host documentation says an `async` hook cannot block or control behaviour, because the action it would have controlled has already gone ahead.

### Leaving `/plan` untouched

The host documentation says that when a plugin's `hooks/hooks.json` names the `ExitPlanMode` tool in a matcher at session start, `/plan` enters plan mode instead of opening its sidebar. It also lists a `*` matcher among the reasons to turn the sidebar off. So:

- No matcher, `if` rule or script of the built companion contains the string `ExitPlanMode`, including inside a negative pattern.
- No `PreToolUse` or `PermissionRequest` registration has an empty matcher, `*` or `.*`.
- The inbox gets a "plan waiting" row from another signal: the `permission_prompt` or `idle_prompt` notification of H6. With that signal alone the row type is `attention (approval or plan)`; the viewer does not guess which.

A static test checks the first two points on the built package (SC-003). It classifies every matcher by the documented rule above (exact list or regular expression) and, for each regular-expression matcher, asserts that it matches neither `ExitPlanMode` nor any built-in tool name outside the registration table, using the list of built-in tool names of the host documentation kept as a test fixture. The probe checks on a host that `/plan` behaves the same with and without the companion ([probe protocol](probe-protocol.md), session P9); that check counts only if the baseline session showed the sidebar.

### The wrapper

`notify-hook.sh` is the only code the host runs. Its contract:

1. It always exits 0 and never writes to standard error. No path through it returns exit code 2.
2. It reads the mode with shell built-ins first. In mode `off` it exits before starting any other process.
3. It finds the main runtime ([next section](#finding-the-main-runtime)). If it cannot, it prints nothing and appends one failure line (`runtime-not-found`).
4. For H1 and H2 it runs `launch plugin hook-check --handler <id>` with the hook input on standard input, under the watchdog below. It prints the child's output only if the child exited 0 and the output passes the whitelist below. Otherwise it prints nothing and appends one failure line (`timeout`, `child-failed` or `output-rejected`).
5. For H3 to H6 it runs `launch view forward-pending --handler <id>` with the hook input on standard input, under the same watchdog, discards all output and prints nothing.
6. It passes no part of the hook input as an argument or environment value. The handler id is a literal from `hooks.json`.

Printing nothing with exit 0 is the documented "no opinion" outcome for every event used here.

**Output whitelist.** The child may be an older runtime, so the wrapper is the last guard and it accepts by shape, not by a list of forbidden words. It prints the child's output only when the output is one line of at most 1,024 bytes and is either exactly `{}` or exactly

`{"hookSpecificOutput":{"hookEventName":"<event>","additionalContext":"<body>"}}`

where `<event>` is the event of this handler (`Stop` for H1, `PreToolUse` for H2) and `<body>` is 1 to 600 characters from the set of ASCII letters, digits, the space and `. , ; : ( ) / -`. Templates N1 and N2 use no other character; in particular they contain no double quote, no backslash and no control character, so the body needs no JSON escape and the wrapper can check it with shell patterns. Any other member, key order, spacing, event name or character is rejected. `hook-check` writes this exact serialization.

**Time bounds.** There are three, from the inside out:

1. `hook-check` and the forwarder each hold their own deadline (2 s and 1.5 s). At the deadline they stop their own `git` child processes, remove their temporary directory, record `timeout` and exit.
2. The wrapper runs the child in the background with its standard input redirected explicitly from the hook input, and starts a watchdog that sends the child `TERM` after 3 s and `KILL` after 4 s. The watchdog's three standard descriptors point at `/dev/null`, so it can never hold the host's pipes open. When the child ends first, the wrapper stops the watchdog. Only whole seconds are used, because POSIX `sleep` takes no fraction, and no `timeout` utility is used, because macOS has none. The tests run this under `dash` and under the macOS `sh`.
3. For H1 and H2 only, the host timeout of 6 s. For H3 to H6 the host enforces none.

Limit: a `KILL` cannot be handled, so after one the `git` child processes of the runtime can outlive it until their own bounded work ends, and a temporary directory can be left behind ([`hook-check`](#hook-check-piece-1) says how it is removed). The `TERM` one second earlier exists to make that rare.

### Finding the main runtime

A command hook receives only its own plugin root. The host documentation describes the plugin cache as `cache/<marketplace>/<plugin>/<version>/`, with `${CLAUDE_PLUGIN_ROOT}` pointing at the version directory, and says a replaced version directory receives an `.orphaned_at` marker.

The wrapper looks for the main plugin's `launch` file with this closed rule:

1. The marketplace directory is the physical path of `"$CLAUDE_PLUGIN_ROOT"/../..`, resolved with `cd -P` and `pwd -P`. Candidates are `<marketplace directory>/agent-braid/<version>/launch`: the same marketplace, plugin `agent-braid`, and nothing else. The wrapper never looks in another marketplace: a search across all marketplaces would run the `launch` of any plugin that happens to be named `agent-braid` and pipe it hook input that holds commands and question text.
2. A candidate is dropped if its version directory contains `.orphaned_at`.
3. A candidate is dropped unless `agent-braid`, the version directory and `launch` each pass these portable tests: it is not a symbolic link (`test -h` is false); `launch` is a regular file (`test -f`); and the output of `ls -ldn` shows the numeric owner equal to `id -u` and no write permission for group or others. `test -O` is not used, because POSIX does not define it. The parent components are covered by the physical resolution of rule 1.
4. Exactly one candidate must remain. With none or several, the wrapper prints nothing. Two version directories without the marker, which can happen right after an update, are "several": the wrapper stays silent until the host marks the old one, and that limit is published. The wrapper does not pick the higher version.

No hook input field or file content can name the runtime, and the wrapper ignores `AGENT_BRAID_PLUGIN_ROOT`. A main plugin that predates `hook-check` makes the child exit non-zero, which rule 4 of the wrapper turns into silence.

What this rule supports and what it does not:

- **Copied installs only.** The rule works when the host copies both plugins into its cache, which is what it does for a marketplace added from a Git or URL source, the default of `install.sh`. The host documentation says that plugins of a marketplace added from a **local path** load in place, with `CLAUDE_PLUGIN_ROOT` at the source directory. `install.sh` accepts `--marketplace PATH`. In that case the rule finds nothing and the companion does nothing. So `install.sh --with-notices` refuses to add the companion from a path marketplace and says why. The probe (P8) and the CI install use the same source type as the default of `install.sh`.
- **A disabled main plugin.** A main plugin that is installed but disabled stays in the cache, so the wrapper still finds and runs its read-only commands. Disabling the main plugin does not turn the notices off; `--mode off`, disabling the companion or uninstalling it does. The README says so. The wrapper does not read the host's settings to learn what is enabled.

This rule depends on the documented cache layout. The probe checks it on a host (session P8). If the layout is not what the documentation says, the fallback is to publish the pilot without pieces 2 and 3, as the pilot gate allows, and to open an issue; a pointer file written by the installer is the next design to review, not a silent substitute.

### `hook-check` (piece 1)

`agent-braid plugin hook-check --handler <H1|H2>` is a new subcommand of the main plugin's command line. It is not an MCP tool, so the model does not see it, it takes no admission lock, and local telemetry does not count it as a model call.

Input: one hook input object on standard input, at most 1 MiB. Output: exactly one JSON object on standard output, on one line. Exit status: 0 in every case that does not crash.

Order of work, stopping with `{}` at the first step that fails:

1. Parse the input. Read only `hook_event_name`, `cwd`, `agent_id` (presence only), `stop_hook_active`, `background_tasks` (presence and whether it is empty, nothing else) and, for H2, `tool_name` and `tool_input.command`. `session_id` is not read.
2. Read the mode. `off` returns `{}`.
3. For H1, return `{}` when `stop_hook_active` is true.
4. Read the workspace registry from disk now, not from a connection snapshot. Resolve `cwd` to a canonical path; a `cwd` that is or passes through a symbolic link returns `{}`. Find a registered workspace whose root, or one of whose registered worktree roots, contains that path. This step runs no `git` and opens nothing under `cwd`.
5. Run `git` only inside that workspace, with the environment allowlist of the git adapter (inherited `GIT_DIR`, `GIT_WORK_TREE` and similar are dropped; `GIT_LITERAL_PATHSPECS=1`), within a budget of 2 s and a fixed number of commands.
6. Compute the result for the handler (pieces 2 and 3).
7. Append at most one record line (REQ-014).
8. Print the notice only for H2 in `warn`. In every other case print `{}`.

A failure at any step is recorded with a closed error code before `{}` is returned, when the record can be written at all.

Limit of step 4: a user whose working directory is reached through a symbolic link gets no notice. The companion is silent under such paths; the README says so, and the probe records whether the host reports `cwd` in canonical form (observation O8.3).

**What `hook-check` writes.** It writes nothing to the workspace, to its object store, to its refs or to the registry. It writes in two places only:

- One line appended to the record (REQ-014).
- A temporary directory for the `textualMerge` computation. The git adapter creates a scratch bare repository there, with the workspace's object store as a read-only alternate, and `git merge-tree` writes the merged trees and blobs into it. Those objects can hold file content of the repository. The directory is created under the system temporary directory, which is outside every workspace, with a fixed name prefix and owner-only permissions, and it is removed before exit, also at the deadline and on `TERM`. After a `KILL` it can remain. Every later run of `hook-check` in a mode other than `off`, and the product's full-deletion order, remove directories with that prefix that belong to the user and are older than 10 minutes. The data note states this.

The output is one of two shapes and no other, serialized exactly as shown, without spaces:

```json
{}
```

```json
{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"<text from a closed template>"}}
```

### Piece 2: the `Stop` report

In this delivery the `Stop` report is **recorded and not sent**, in `audit` and in `warn` alike (reading I-1): H1 always prints `{}`. The operator reads its results as counts with `agent-braid plugin notices --status`. Sending it to the model needs a once-only rule, which needs stored session state, which is the owner's question OQ-6.

Trigger conditions, all required:

- The event fired in the main session (no `agent_id`).
- `stop_hook_active` is not true.
- The `background_tasks` field is present and empty. A non-empty list means work in flight, whatever the task types are: the host documentation lists more types than subagent, workflow, teammate and shell (monitor, cloud session and MCP task among them), can fall back to raw names, and can omit the field when its task registry cannot be reached. An absent field is therefore also treated as work in flight. Work in flight is never reported as finished; the report waits for a later `Stop`.
- At least two candidate branches exist. A candidate is a branch checked out in another worktree of the same registered workspace that has at least one commit not reachable from the `HEAD` of the session's worktree. At most 8 candidates are analysed, the most recently updated first; pairs that involve the rest are counted as unknown.

The report runs the `kind: git` analysis over the candidates and reads `textualMerge` for every pair (clean, conflict or unavailable). Then:

- At least one pair with `textualMerge: conflict`: one record line with `would-warn` and the reason `textual-conflict`. Template N1 is built in memory, checked against its expression and discarded.
- No conflict, and at least one pair that changes the same files and merges cleanly: one record line with the would-decision `none` and the reason `shared-files-clean-merge`. `--status` sums these in one line that says a clean merge does not show that the work is independent.
- No conflict and no such pair: no line.
- Pairs that could not be analysed are counted as unknown inside N1 and never as clean. The record line does not carry the count.

Why it is not sent: the host documentation says `additionalContext` on `Stop` makes the conversation continue so the model can act on it. A `Stop` notice would cost one more model turn and show a "Stop hook says" line in the terminal, and without a once-only rule it would do so at every turn end while the conflict lasts. H1 still runs at every turn end and the turn waits for it, within the bounds of [The wrapper](#the-wrapper). "Blocks nothing" means: no tool call, permission or stop is refused; it does not mean the handler is free.

### Piece 3: the notice at integration

H2 fires for `Bash` commands that the host matches against `Bash(git *)`. The host documentation says the `if` rule is tested for each subcommand of a compound command, so H2 also fires for `cd d && git merge b`. `hook-check` reads `tool_input.command` in memory and accepts exactly two forms. After leading and trailing blanks are removed, the whole command must be three words separated by single blanks:

- `git merge <operand>`
- `git rebase <operand>`

where `<operand>` is made only of ASCII letters, digits and `. _ / -` and does not start with `-`. Every other command returns `{}`. In particular: a global option before the subcommand (`-C <path>`, `-c <name>=<value>`, `--git-dir`, `--work-tree`), because the merge would then happen in another repository or worktree and a notice about the `HEAD` of the hook `cwd` would be about the wrong `HEAD`; an environment assignment before `git`; a compound command (`&&`, `;`, `|`, a subshell, a substitution), for the same reason; any option of the subcommand, `--abort` and `--continue` included; a second operand; and `git cherry-pick`, because comparing two branch tips is not what a cherry-pick does and can report a conflict where the pick is clean.

The operand is never passed to a subprocess. `hook-check` lists the local branches of the workspace with `git for-each-ref`, called with a fixed format and the literal `refs/heads/`, and uses the operand only if it is byte-equal to one of the names printed. It then works with the **object id** that `git` printed next to that name. A commit id, a remote ref, an expression such as `HEAD~2` or an unmatched string returns `{}`.

With a matched branch, `hook-check` computes `textualMerge` between the object id of `HEAD` in the worktree of the hook `cwd` and the object id of that branch. A conflict produces template N2. A clean or unavailable result returns `{}`.

For `rebase` the check compares the two tips. A rebase replays commits one by one, which can differ from that, and template N2 says so for `rebase`. The notice states only what was compared.

The host documentation says `PreToolUse` `additionalContext` is added "alongside the tool result". The notice therefore arrives with the result of the merge, not before it. No text of this product says otherwise.

### Templates

The templates are the only model-visible text. They are constants in the main runtime. Their variable fields are decimal counts and lowercase hexadecimal commit-id abbreviations of 12 characters, and nothing else. They carry no branch name, path, file content, author, user name, message or command text. A branch is identified by the abbreviated id of its tip commit, which the model can resolve with `git`.

- **N1 (`Stop`; built and discarded in this delivery, never sent).** "Agent Braid notice (experimental, advisory). git merge-tree reports a textual conflict for {c} pair(s) of agent branches in this workspace, by tip commit: {pairs}{more}. {s} other pair(s) change the same files and merge cleanly; that does not show they are independent. {u} pair(s) could not be analysed. Nothing was blocked."
- **N2 (`PreToolUse`).** "Agent Braid notice (experimental, advisory). git merge-tree reports a textual conflict between the current HEAD and the branch at {tip}.{replay} This notice arrived together with the result of the command and did not block it."

`{pairs}` holds at most 4 pairs written `<tip>/<tip>`; `{more}` is empty or " and {n} more"; `{replay}` is empty or " The check compared branch tips; a replay of single commits can differ.". A notice is at most 600 characters, and every character of a template belongs to the set the wrapper accepts (ASCII letters, digits, the space and `. , ; : ( ) / -`).

### Modes

| Mode | Piece 2 (H1) | Piece 3 (H2) | Inbox forwarding | Record |
|---|---|---|---|---|
| `off` | Not started; the wrapper exits first | Not started | Not started | Nothing |
| `audit` | Computes and prints `{}` | Computes and prints `{}` | Runs | `would-warn` lines for H1 and H2; failure lines |
| `warn` | Computes and prints `{}`, as in `audit` | Prints the notice | Runs | `would-warn` lines for H1, `additionalContext` lines for H2; failure lines |

What `audit` means here: the companion computes what it would have told the model, tells the model nothing, and writes one content-free line per would-notice. The operator sees the result only as counts in `--status`. `audit` differs from `off` in that the handlers run, the lines are written and failures are recorded. A fresh install starts in `warn` (departure (d)); in this delivery `warn` sends the piece 3 notice only.

The mode is one word in the file `notify/mode` under the Agent Braid data directory (the same private per-user directory as the registry, outside every repository). An absent file means `warn`: installing the companion is the consent, and a fresh install starts in `warn`. A file with any other content means `off`.

The operator changes the mode with `agent-braid plugin notices --mode <off|audit|warn>` and reads it with `agent-braid plugin notices --status`, which prints the mode, its source (`user` when the file exists, `default` when it does not), and the counts of record lines by handler, outcome and error code over the retained lines. `--mode off` is the single order that turns the plugin off; `claude plugin disable` and uninstalling also work. The hook path never writes the mode file, and no hook input can name it or change it.

The inbox forwarding has its own switch, `agent-braid plugin notices --inbox <on|off>` (default `on`), so a user can keep the inbox and silence the notices, or the reverse. With `--inbox off` the wrapper exits for H3 to H6 before starting any process.

### The notice record

The record is the file `notify/notices.log` in the same directory. It is the audit record of SPEC-058 REQ-006, REQ-009 and REQ-012, restricted to the fields that have an object in this plugin (reading I-1). It is **write-only for the hook path**: the wrapper, `hook-check` and the forwarder append to it and never read it. Only the operator commands `--status` and the deletion order read or remove it.

One line per would-notice, notice or failure. A line has ten space-separated fields, each from a closed alphabet:

`<schema> <executionAuthorization> <recordId> <at> <hostVersion> <handler> <mode> <decision> <wouldDecision> <code>`

| Field | Values | SPEC-058 field |
|---|---|---|
| schema | the literal `agent-braid-notify-record/v0.1` | `schemaVersion` |
| executionAuthorization | the literal `false` | `executionAuthorization` |
| recordId | up to 32 characters of letters, digits and `-`, built from the clock and a process-local random or process number; derived from no hook input | `recordId` |
| at | UTC time to the second | `at` |
| hostVersion | a version string, only if the probe finds one that the host gives the hook without launching `claude` (observation O8.4); otherwise the literal `unobserved` | `hostVersion` |
| handler | `H1` to `H6`; the event follows from it | `event` |
| mode | `audit` or `warn` | `mode` |
| decision | `no-opinion` or `additionalContext` | `decision` |
| wouldDecision | `would-warn` or `none` | `wouldDecision` |
| code | a reason, `textual-conflict` or `shared-files-clean-merge`; or `guard-error:` followed by one of `malformed-input`, `over-bound`, `timeout`, `internal`, `registry-unreadable`, `git-unavailable`, `runtime-not-found`, `child-failed`, `output-rejected` | `reasonCode`, `errorCode` |

SPEC-058 fields without an object here are absent: `surface`, `unit`, `scope`, `toolName`, the path and envelope fields. The SPEC-058 error counter is the count of `guard-error` lines that `--status` prints; no separate counter file exists.

The record holds no session identifier or digest of one, no notice digest, no path, branch name, commit id, command, prompt, message or file content. A line is written for a would-notice, for a notice and for a failure; a run that finds nothing to report writes no line.

Bounds, without a lock and without rewriting a file that another session may be appending to:

- An append is one write of one line shorter than 512 bytes to a file opened in append mode.
- When a file is larger than 256 KiB, nothing more is appended to it; `--status` then says that the record is full.
- When the main runtime appends and the current file was started more than 7 days ago, it first renames it to `notices.log.1`, replacing an earlier one, and starts a new file. A `notices.log.1` not modified for 7 days is removed at the next append. So after an append by the main runtime no line is older than 14 days. The wrapper appends its failure lines and never rotates.

The record is never sent anywhere. The product's full-deletion order removes the `notify/` directory, and the data note lists it.

### Inbox observation hooks

H3 to H6 serve the SPEC-061 inbox. The wrapper pipes the hook input to `agent-braid view forward-pending`, defined in the [SPEC-061 inbox amendment](../061-activity-viewer/amendment-inbox-20261224.md). That command reduces the input in memory to a small envelope (event, notification type, tool name, session and agent identifiers, and, only inside a registered workspace, the branch name), posts it to the viewer on `127.0.0.1` if a viewer is running, and exits 0 without output. With no viewer running it exits at once. Events are not queued. The session and agent identifiers travel only in the body of that loopback request, where the viewer salts them and keeps them in memory; the forwarder writes them nowhere. A failure of the forwarder is recorded as a failure line, which holds no identifier.

The text of a question leaves the hook process only when the user has turned that on at the source with `agent-braid plugin notices --inbox-text on` (default `off`) and has also started the viewer with its own text switch. It then travels only in the body of the loopback request. It is never written to the record, an argument, an environment value or a temporary file.

## Requirements and acceptance scenarios

Every requirement has planned evidence only. Verification procedures are in [validation-plan.md](validation-plan.md).

### REQ-001 — A separate plugin that the main plugin never brings

The notices MUST ship only in the companion plugin `agent-braid-notify`, and the main plugin MUST contain and register no hook.

**SC-001:** Given the built distribution with and without the companion, when both are inspected, then the main plugin tree is byte-identical in the two builds, it contains no `hooks` directory or hook registration, it does not name the companion in `dependencies`, the companion is a second marketplace entry with its own inventory, `install.sh` installs the companion only with the explicit option, and updating an installed main plugin installs no companion.

### REQ-002 — Exactly four events and a closed registration table

The companion MUST register hooks only for `Stop`, `PreToolUse`, `Notification` and `PermissionRequest`, exactly as in the registration table, and MUST contain no skill, MCP server, mod, monitor, channel, agent definition or `SessionStart` hook.

**SC-002:** Given the built companion, when its files are listed and `hooks/hooks.json` is parsed, then the registrations equal H1 to H6 with H5 as its two matcher groups (or a subset the probe selected and T002 recorded), every handler is a `command` handler that runs `notify-hook.sh`, no other event name appears, and no file outside the layout of this specification exists.

### REQ-003 — `/plan` keeps its behaviour

The companion MUST NOT name the `ExitPlanMode` tool in any matcher, rule or script, and MUST NOT use an empty or wildcard matcher on `PreToolUse` or `PermissionRequest`.

**SC-003:** Given the built companion, when every file is searched, then the string `ExitPlanMode` has zero matches; every matcher is classified by the host's documented rule as an exact list (only letters, digits, `_`, `-`, spaces, commas and `|`) or as a regular expression; every `PreToolUse` and `PermissionRequest` matcher is either a non-empty exact list whose names all appear in the registration table or exactly `^mcp__`; and no regular-expression matcher matches `ExitPlanMode` or any name of the fixture list of built-in tools. And given a host session with the companion enabled whose baseline showed the `/plan` sidebar, when the user runs `/plan`, then it behaves as in the baseline (host observation, probe session P9); without such a baseline this half is recorded as not observed.

### REQ-004 — The only output is `additionalContext` or nothing

`hook-check` and the wrapper MUST emit either `{}`, nothing, or one object whose only member is `hookSpecificOutput` with `hookEventName` and `additionalContext`, and MUST NOT emit `ask`, `deny`, `allow`, `defer`, `decision`, `continue`, `stopReason`, `suppressOutput`, `reason`, `updatedInput`, `systemMessage`, `permissionDecision` or exit code 2; the wrapper MUST enforce this by accepting only the exact serialization of its whitelist, whatever runtime produced the output.

**SC-004:** Given every input of the conformance vectors (each handler, each mode, each analysis result, malformed input), when `hook-check` and the wrapper run, then every output is one of the two shapes of this specification, every exit status of the wrapper is 0, and a static scan of the sources finds none of the forbidden members as an output key; and given fake runtimes whose output is the valid shape plus one extra member (`stopReason`, `suppressOutput`, `reason`, `continue`, `systemMessage`, an extra member inside `hookSpecificOutput`), the valid shape with the event name of another handler, the valid shape with a space after a colon, and a body that holds a double quote, a backslash, a control character or 601 characters, then the wrapper prints nothing in every case and records `output-rejected`.

### REQ-005 — Fail open: no decision, no refusal, bounded delay

A failure of any part MUST produce no decision and no refusal and MUST add at most a bounded delay: the wrapper exits 0 with no output within 5 s by its own watchdog, and the failure is recorded with a closed error code when the record can be written.

This does not say that the session is exactly as it would be without the companion. Every turn end and every `git` command of the model waits for a synchronous handler, and when the host's own timeout fires the host shows a hook notice.

**SC-005:** Given a missing main plugin, a main plugin without `hook-check`, a crash of the child, a child exit status of 2, a child that ignores its own deadline and sleeps 30 s, a child that also ignores `TERM`, output that is not one JSON line, output over 1,024 bytes, an unreadable registry, an unreadable mode file, an unwritable record and a missing `git`, when each handler runs under `dash` and under the macOS `sh`, then the wrapper prints nothing and exits 0, it returns within 5 s in the two sleeping cases, no watchdog process holds the wrapper's standard output open after it returns, and, except with the unwritable record, exactly one failure line with the matching code is appended; and given a host session with a wrapper that sleeps past the host timeout, when a `git merge` and a turn end happen, then the command runs and the turn ends (host observation, probe sessions P5 and P6); and given an `async` handler that sleeps, then the session is not delayed (probe session P4).

### REQ-006 — Modes `off`, `audit` and `warn`, with `warn` after install

The companion MUST support exactly the modes `off`, `audit` and `warn`, MUST start in `warn` when no mode was ever set, and MUST change mode only through the operator command.

**SC-006:** Given no mode file, when H2 runs on a seeded conflict, then the notice is printed and one `additionalContext` line is recorded, and when H1 runs on a seeded conflict, then `{}` is printed and one `would-warn` line is recorded; given `audit`, then both handlers print `{}` and each records one `would-warn` line; given `off`, then no child process starts and nothing is recorded; given a mode file with other content, then the behaviour is `off`; given any hook input, including one whose fields contain the mode file's path, then the mode file is unchanged after the run; and `--status` reports the source `default` without a mode file and `user` with one.

### REQ-007 — `hook-check` is read-only and answers only for a registered workspace that contains the cwd

`hook-check` MUST return `{}` unless the canonical `cwd` lies inside a registered workspace root or a registered worktree root, MUST run no `git` and open nothing under `cwd` before that test passes, and MUST write nothing except one record line and its own temporary directory outside the workspace, which it MUST remove before it exits.

**SC-007:** Given a registry with workspace W, when `hook-check` runs with `cwd` inside W, inside a registered worktree of W, in an unregistered repository, in a directory that is a symbolic link into W, in a parent of W and with a missing `cwd`, then only the first two can produce a notice and the others return `{}` with no `git` process started and no file opened under `cwd` (checked by a process and file-access trace in the test); given a snapshot of the workspace, the registry directory and the Git object store before and after any run, then nothing changed; given a file-access trace of a run that computes `textualMerge`, then every path opened for writing is the record file or lies under the temporary directory with the fixed prefix, that directory is owner-only, and it does not exist after a normal exit, after the deadline and after `TERM`; and given a directory with that prefix left by a killed run and made older than 10 minutes, then the next run removes it, and a younger one is left alone.

### REQ-008 — The main runtime is found by a closed rule

The wrapper MUST locate the main plugin only by the cache rule of this specification, only inside its own marketplace directory, and MUST print nothing when zero or several candidates remain.

**SC-008:** Given synthetic plugin caches with one valid main plugin, none, two non-orphaned versions, one orphaned and one valid version, a `launch` that is a symbolic link, a version directory that is a symbolic link, a `launch` owned by another user (simulated by a stub of `id` on the test path), a `launch` writable by others, a plugin named `agent-braid` that exists only in another marketplace directory, and a companion loaded in place from a source directory with no sibling, when the wrapper runs under `dash` and under the macOS `sh`, then it executes only the single valid `launch` of the first case and of the orphaned-plus-valid case, and prints nothing and executes nothing in the others; given an environment that sets `AGENT_BRAID_PLUGIN_ROOT` to another path, then the result is the same; and given `install.sh --with-notices --marketplace <directory path>`, then the companion is not added and the output says why.

### REQ-009 — The `Stop` report would warn only on a textual conflict and never calls work independent

The `Stop` report MUST record `would-warn` only when at least one pair of candidate branches has `textualMerge: conflict`, MUST count unknown pairs as unknown, MUST NOT state or imply that any pair is independent, and in this delivery MUST print `{}` in every mode.

**SC-009:** Given seeded workspaces with (i) two branches in textual conflict, (ii) two branches that change the same file and merge cleanly, (iii) two branches with disjoint files, (iv) one conflicting pair plus one pair that cannot be analysed, (v) a single candidate branch, (vi) a non-empty `background_tasks` list, once with a listed type and once with an unknown type name, (vii) more than 8 candidates and (viii) an input without the `background_tasks` field, when H1 runs in `audit` and in `warn`, then standard output is `{}` in every case; a `would-warn` line is recorded only for (i), (iv) and, when a conflict is among the analysed pairs, (vii); a `shared-files-clean-merge` line is recorded for (ii); no line is recorded for (iii), (v), (vi) and (viii); the template N1 built in memory for (iv) counts one unknown pair and for (vii) counts the pairs not analysed as unknown; and no built text contains the word "independent" except inside the fixed sentence of template N1.

### REQ-010 — The `Stop` handler does nothing inside a continuation and keeps no session state

H1 MUST return `{}` without analysis when `stop_hook_active` is true, and the hook path MUST NOT read the record or keep any state about a session.

**SC-010:** Given a `Stop` input with `stop_hook_active` true, when H1 runs, then `{}` is returned, no `git` process starts and no line is recorded; given two `Stop` inputs in a row for the same seeded conflict with the flag false, then each run records one `would-warn` line and prints `{}`, because nothing is remembered; given a continuation caused by another plugin's `Stop` hook, then H1 returns `{}` in that continuation; and given a file-access trace of every handler, then the record file is opened only for appending and no other file under `notify/` is read except the mode and switch files.

### REQ-011 — The integration notice accepts two command forms and uses only what Git itself listed

For H2, `hook-check` MUST act only on the two forms `git merge <operand>` and `git rebase <operand>` of [Piece 3](#piece-3-the-notice-at-integration), MUST use the operand only when it is byte-equal to a local branch name printed by `git for-each-ref`, and MUST pass to a subprocess only the object id that `git` printed, never the operand or the name.

**SC-011:** Given a workspace where the branch `zq-side` conflicts with `HEAD` and the branch `zq-clean` does not, when H2 runs in `warn` with each command of this table, then the result is the one listed:

| Command | Result |
|---|---|
| `git merge zq-side` | notice N2 without the replay sentence |
| `git rebase zq-side` | notice N2 with the replay sentence |
| `git merge zq-clean` | `{}` |
| `git  merge zq-side` (two blanks) | `{}` |
| `git -C . merge zq-side` | `{}` |
| `git -C ../other merge zq-side` | `{}` |
| `git -c merge.ff=false merge zq-side` | `{}` |
| `git --git-dir=.git merge zq-side`, `git --work-tree=. merge zq-side` | `{}` |
| `GIT_DIR=.git git merge zq-side` | `{}` |
| `cd d && git merge zq-side`, `git merge zq-side; ls`, `git merge zq-side \| cat` | `{}` |
| `git merge --no-ff zq-side`, `git merge --abort`, `git rebase --continue` | `{}` |
| `git merge zq-side zq-clean` | `{}` |
| `git merge $(cat f)`, `git merge "zq-side"` | `{}` |
| `git merge HEAD~1`, `git merge <commit id>`, `git merge origin/zq-side`, `git merge zq-none` | `{}` |
| `git cherry-pick zq-side` | `{}` |
| `git push`, `git status` | `{}` |

And a process trace of all rows shows that every argument of every subprocess is either a literal of the program or an object id of 40 or 64 hexadecimal characters that `git` printed, and that the strings `zq-side` and `zq-clean`, which cannot occur in a hexadecimal id, appear in no argument and no environment value.

### REQ-012 — Closed templates without repository text

Model-visible text MUST come only from templates N1 and N2, with decimal counts and 12-character hexadecimal commit-id abbreviations as the only variable fields, and MUST use only the characters the wrapper's whitelist accepts.

**SC-012:** Given workspaces whose branch names, file names and commit messages contain instructions, control characters, bidirectional overrides and a user name, when notices are built (N2 for sending, N1 in memory), then every notice matches the regular expression of its template, contains none of those strings, holds no double quote, backslash, control or non-ASCII character, and is at most 600 characters.

### REQ-013 — Bounded, local execution

A handler MUST finish within its budget, MUST run `git` only with the environment allowlist and only inside the resolved workspace, MUST NOT launch `claude`, and MUST NOT open a network connection other than the loopback request of the inbox forwarder.

**SC-013:** Given an inherited `GIT_DIR` that points at another repository, when H1 and H2 run, then no object of that repository is read; given a workspace where `git` takes longer than the budget, then `{}` is returned at the 2 s deadline of `hook-check`, a `timeout` line is recorded, and no `git` process started by the run is alive afterwards; and given a trace of H1 and H2, then no socket is opened and no `claude` process is started.

### REQ-014 — The record is content-free, write-only for hooks, private, bounded and deletable

The companion MUST persist nothing except the mode and switch files and the record; the record MUST hold only the ten fields of this specification, MUST hold no session identifier or digest and no notice digest, MUST carry `executionAuthorization` false on every line, MUST record every failure with a closed error code, and MUST NOT be read by the wrapper, `hook-check` or the forwarder.

**SC-014:** Given runs over workspaces with sentinel strings in paths, branch names, commit messages, commands, question text and `session_id`, when the `notify/` directory is read, then no sentinel, no commit id and no digest of a session identifier appears (the test computes the plain and common salted digests of its sentinel session identifier and searches for them and their prefixes); every line matches the record grammar and its second field is `false`; a line without that field fails the grammar; the directory holds only the mode file, the switch files, `notices.log` and `notices.log.1`; the directory and its files are owner-only; no file exceeds 256 KiB however many appends are tried; after an append by the main runtime no line is older than 14 days; each injected failure of SC-005 has its line and `--status` counts it; eight parallel appends leave eight whole lines; and the full-deletion order removes the directory.

### REQ-015 — The inbox hooks only observe

Handlers H3 to H6 MUST run in the background, MUST print nothing, MUST send only the reduced envelope to `127.0.0.1`, and MUST NOT delay or change a session when the viewer is closed or stalled. If the host does not run a handler in the background, that handler is removed; it is never made synchronous.

**SC-015:** Given no running viewer, a running viewer, and a process that accepts the connection and never answers, when H3 to H6 run, then the wrapper output is empty in all three, the forwarder exits within 2 s by its own limit, the wrapper returns within 5 s even with a forwarder that never exits, and the posted body holds only the envelope fields; given question text containing a sentinel with the source switch off, then the sentinel is absent from the posted body; and given the built `hooks.json`, then H3 to H6 all carry `async: true`.

### REQ-016 — The product text says what the notices are

Every description of the companion MUST say that it is experimental, that it informs and does not prevent, that the only notice the model receives arrives together with the result of a `git merge` or `git rebase`, that the end-of-turn report is recorded and not sent, which command forms are covered, that writes through `Bash` are not seen, that it is silent when the working directory is reached through a symbolic link, when the marketplace was added from a local path and right after an update while two versions are in the cache, that disabling the main plugin does not turn it off, that every turn end and every `git` command waits for a handler, that `-p` runs can lose inbox events, and MUST NOT claim that notices are useful or that they prevent conflicts.

**SC-016:** Given the companion README, the one-page guide and the release notes, when they are read against this list, then each statement is present, the measured false-notice rate of T012 is published with its figure, and no sentence claims usefulness or prevention.

### REQ-017 — Pieces 4 and 5 stay unbuilt until their own conditions hold

The companion MUST NOT register a hook on `Edit`, `Write` or `NotebookEdit`, MUST NOT keep a record that holds a path digest or a session digest, and MUST NOT ship the `braid-gate` workflow, until T016 and T017 are opened by their recorded preconditions.

**SC-017:** Given the built companion, when it is inspected, then no `PreToolUse` registration matches `Edit`, `Write` or `NotebookEdit`, no file under `notify/` holds a path digest or a session digest (SC-014), and no `workflows` directory exists.

### REQ-018 — Packaged as experimental, with its own verification

The companion MUST be built, inventoried and verified as its own package, MUST be labelled experimental in its manifest and marketplace entry, and MUST NOT be described as having passed gate G1.

**SC-018:** Given a build with the companion, when the package is verified, then its inventory covers every file, two builds are byte-identical, the manifest description and the marketplace entry contain "experimental", and no text cites a G1 outcome.

## Non-functional requirements

### REQ-019 — Latency budget

A handler that returns `{}` SHOULD add at most 300 ms at the 95th percentile, and a handler that analyses SHOULD finish within 2 s; both figures are proposed criteria, not measurements, and T002 and T012 MUST record the measured values with the host version.

**SC-019:** Given 20 cold and 20 warm runs of each handler on the reference machine, when durations are recorded, then the percentiles are published as measured, and a miss of a proposed figure is reported as a miss, not hidden.

### REQ-020 — Supported platforms and host versions

The companion MUST work with POSIX `sh` on macOS arm64 and Linux x86_64 without any dependency other than the main plugin, and the installer MUST refuse to add it on a Claude Code version below the declared minimum.

**SC-020:** Given `dash` and the macOS `sh`, when the wrapper tests run, then both pass; and given a Claude Code version below the minimum, when `install.sh` is asked for the companion, then it installs only the main plugin and says why. The declared minimum is the version the probe ran on, and never below 2.1.354. The installer checks the version itself and does not rely on `engines`: the host documentation says that the field needs 2.1.323, and that versions 2.0.15 to 2.1.75 reject a manifest that carries it, so on an old host the field either does nothing or breaks the install.

## Security and privacy

### REQ-021 — What a handler may read from the hook input

A handler MUST NOT read `transcript_path`, `last_assistant_message`, `tool_response`, the prompt or any file named by the hook input, H1 and H2 MUST NOT read `session_id`, and MUST read `tool_input.command` only in memory to classify the `git` subcommand.

**SC-021:** Given hook inputs with sentinels in each of those fields and a file-access trace, when H1 and H2 run, then no sentinel appears in any output, record or argument, and the transcript file is never opened.

### REQ-022 — The viewer credential stays out of arguments, environment and logs

The inbox forwarder MUST read the ingest token only from its owner-only file and MUST NOT place it in an argument, an environment value, the record or any output.

**SC-022:** Given a running viewer and a process listing taken while the forwarder runs, when arguments, environment and the `notify/` directory are searched for the token, then there are zero matches.

Other obligations are carried by the requirements above: no decision or permission (REQ-004); no repository text reaches the model (REQ-012); no content in the record (REQ-014); question text only by double opt-in and only in memory (REQ-015 and the SPEC-061 inbox amendment); no read outside a registered workspace (REQ-007).

Limit: the mode file and the record belong to the user, so an agent with shell access can change them. The effect is bounded to advisory text being shown or silenced; no permission depends on them.

Limit: while `textualMerge` runs, merged file content of the repository exists in an owner-only temporary directory outside the workspace, and after a `KILL` it can stay there until the next run or the deletion order removes it (REQ-007).

Limit: the wrapper runs the `launch` file of the `agent-braid` plugin of its own marketplace. Whoever can replace that plugin in the user's cache can already run code as the user; the ownership and link tests of REQ-008 guard against accidents and against other marketplaces, not against that.

## Terminology

- **Companion**: the plugin `agent-braid-notify`. **Main plugin**: `agent-braid`.
- **Handler**: one row H1 to H6 of the registration table.
- **Wrapper**: `scripts/notify-hook.sh`.
- **Mode**: `off`, `audit` or `warn`.
- **Decision** and **would-decision**: the SPEC-058 words. Here the decision is `no-opinion` or `additionalContext`, and the would-decision is `would-warn` or `none`.
- **Failure line**: a record line whose code starts with `guard-error:`.
- **Watchdog**: the wrapper's own bound on its child, defined in [The wrapper](#the-wrapper).
- **Candidate branch**: defined in [Piece 2](#piece-2-the-stop-report).
- **`textualMerge`**: `clean`, `conflict` or `unavailable`, the result of `git merge-tree` in the `kind: git` analysis.
- **Record**: defined in [The notice record](#the-notice-record). It holds no session digest and no notice digest.
- **Envelope**: the reduced event the inbox forwarder sends, defined in the SPEC-061 inbox amendment.

Shared terms follow the root `TERMINOLOGY.md`.

## Scientific boundaries and compatibility

- Claim level: engineering behaviour only. A notice reports what `git merge-tree` returned for two commits. It is not a statement about semantic independence, test results or safety.
- No utility claim. The seeded test of T012 measures detection and false notices on constructed cases; it is not evidence that notices help a user. That question stays with gate G1.
- The exploratory count behind the precision rule (134 conflicts in 493 `conflicting` pairs of one person's branches in one repository) motivates the rule and proves nothing about other repositories.
- Compatibility: additive. No existing command, tool, schema or package inventory of the main plugin changes, except the new subcommands `plugin hook-check`, `plugin notices` and `view forward-pending`, and the new option `--with-notices` of `install.sh`. The registry gains no key, so a return to alpha.9 still reads it.
- Dependencies on other tracks: the overlap fix (T1), the git environment allowlist and `textualMerge` (T2). `hook-check` is not built on the unfixed analyzer.

## Risks and assumptions

- Assumption: the plugin cache layout is as the host documents it (REQ-008). If not, pieces 2 and 3 are not shipped in the pilot.
- Assumption: the plugins are installed from a Git or URL marketplace, so that the host copies them into its cache (REQ-008). From a path marketplace the companion is not installed.
- Assumption: `additionalContext` reaches the model on `PreToolUse` from a plugin command hook (REQ-011). Not observed yet; probe session P1. The same for `Stop` is probed (P2, P3) for a later decision and is not relied on in this delivery.
- Assumption: `async` works for plugin command hooks on the four events (REQ-015). If the probe shows that it does not for an event, the handler of that event is removed and the inbox shows that row type as not observable. No handler becomes synchronous.
- Risk: the host enforces no timeout on `async` handlers, and in `-p` runs it kills those still running at the end (REQ-005, REQ-015). The wrapper's watchdog is the only bound, and `-p` runs can lose inbox events.
- Risk: after a `KILL`, `git` child processes and a temporary directory with merged file content can outlive the handler (REQ-005, REQ-007).
- Risk: piece 2 sends nothing in this delivery, so the model learns of a conflict only at integration time, together with the result of the command (REQ-009, REQ-010). The `Stop` report becomes a notice only if the owner answers OQ-6 and a dated amendment follows.
- Risk: two version directories of the main plugin without the host's marker make the companion silent until the host marks the old one (REQ-008). Published as a limit.
- Risk: managed settings with `allowManagedHooksOnly` stop every hook of this plugin unless the administrator force-enables it. The pilot must be useful without the companion (REQ-005).
- Risk: the host changes hook behaviour between versions; versions 2.1.353 and 2.1.354 changed failure handling within one week (REQ-020). The installer pins a minimum and the probe is repeated before each release that raises it.
- Risk: the scratch repository used by `textualMerge` ignores the repository's merge drivers and attributes, so a result can differ from the user's real merge (REQ-009). The notice names `git merge-tree` as its source.
- Risk: only two exact command forms are accepted, so most ways of writing a merge get no notice (REQ-011). A miss is silence. A notice is never about another repository, worktree or `HEAD` than the one of the hook `cwd`, because every form that could change them returns `{}`.
- Risk: for `git rebase` the notice reports a comparison of tips, which is not what a rebase does step by step (REQ-011). The notice says what was compared and carries the replay sentence.
- Risk: H2 starts a process for every `git` command the model runs (REQ-019). Mode `off` costs one shell start and no interpreter.

## Exit criteria

- REQ-001 to REQ-022: each scenario has a recorded pass, failure or pending result with the candidate commit, from commands that actually ran.
- Host observations P1 to P10 of the probe are recorded with the host version before any release text relies on them; an observation not made is published as "not observed".
- T012 publishes detection, false-notice rate, latency and added context for the seeded cases.
- An agent that did not write the code has reviewed the security of the hooks and of `hook-check`, with no critical or high finding open (T014).
- T001's dated record exists and adopts, corrects or refuses each reading I-1 to I-9; T002 and every later task wait for it.
- The pilot gate allows release without notices. If REQ-009 to REQ-011 fail, the companion ships with the inbox hooks only, and the release says so.

## Open questions

- OQ-1 (answered by the review of revision r1): do decision 16 and SPEC-058 REQ-006 and REQ-012 authorize a record with a session digest for pieces 1 to 3, and reading it back for REQ-010? **No.** The conservative option applies and is written into I-1, REQ-010 and REQ-014. T001's dated record still has to adopt or refuse the write-only line that replaced it.
- OQ-2 (independent reviewer, T001): is one user-level mode file an acceptable reading of "operator-owned settings" for a plugin without a profile, given that it drops two scopes (I-2 and I-7)?
- OQ-3 (probe, T002): which of the H5 tool names produce a `PermissionRequest` that the inbox can use, and does `PermissionRequest` fire for `AskUserQuestion`? One permission request does not settle this: the probe records each tool it exercised, and the list is not shortened for tools it did not exercise.
- OQ-4 (owner): may the piece 4 record of decision 16 share a directory with the notice record, or must it be separate? Not needed before T016.
- OQ-5 (owner): do colleagues' managed settings restrict plugin hooks? Asked with the pilot kit; the design assumes they might.
- OQ-6 (owner, for the final list, in the owner's language): «registro de avisos sin contenido con huella de sesión para las piezas 1 a 3». In English: may pieces 1 to 3 keep a content-free notice record that holds a session fingerprint, so that an end-of-turn notice can be sent once per session and conflict? Until the owner answers yes, piece 2 records and does not send. Nothing in the pilot waits for the answer.
- OQ-7 (owner, only if T001's record refuses the write-only line of I-1): may the companion run without the record of SPEC-058 REQ-006 and REQ-009, that is, with an `audit` mode that records nothing and failures that leave no trace? Until then the companion is not released.

### For the owner's final list

The tech lead's final report carries OQ-6 as one line, OQ-5 as already asked with the pilot kit, OQ-4 when T016 opens, and OQ-7 only in the case it names.

## Evidence and unresolved findings

Obtained evidence: none. The design review applied in revision r1 is a reading of documents by a model; it is not a test, a host observation or owner approval. Its findings and what each one changed:

- The record with a session digest and its read-back were not covered by decision 16: removed (I-1, REQ-010, REQ-014, OQ-6).
- Fail-open was unrecorded although SPEC-058 REQ-009 was listed as kept: failure lines added; the claim "only four departures" reworded; readings I-5 to I-9 added.
- One H5 matcher would have been one unanchored regular expression: two matcher groups and a classifying static test (SC-003).
- The host enforces no timeout on `async` handlers and macOS has no `timeout` utility: the watchdog and the three time bounds; REQ-005 reworded.
- The runtime lookup searched every marketplace, did not work for path marketplaces and used a non-POSIX ownership test: rule 2 dropped, limits stated, portable tests (REQ-008).
- The wrapper filtered output by a list of forbidden words: replaced by a whitelist of the exact serialization (REQ-004).
- Piece 3 could report on the wrong `HEAD`, treated `cherry-pick` as a merge and passed a branch name to a subprocess: two exact forms, object ids only, `cherry-pick` dropped, one expected result per form (REQ-011).
- Smaller corrections: `background_tasks`, the `engines` sentence, the symbolic-link limit.

Documentation facts in this specification were read from the Claude Code documentation as fetched on 2026-12-24 (newest changelog entry 2.1.358) and are not host observations. The only earlier host receipt in this repository concerns other events (SPEC-061 host verification of 2026-11-01, on 2.1.292).
