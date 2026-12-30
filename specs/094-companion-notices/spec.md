# SPEC-094: Companion plugin for automatic notices (experimental)

**Milestone:** PILOT — Team pilot (pieces 1 to 3 and the inbox observation hooks). Pieces 4 and 5 follow after the beta.

**Status:** draft design, corrected after the delegated decisions of T001. The frame of `hook-check`, the checks of pieces 2 and 3, the inbox handlers, the commands `plugin notices`, the companion package and its build and install options are implemented ([tasks](tasks.md), T004 to T010; dated note, 2026-12-29: T004 and T005 are done, T006 to T010 are open). No release has the companion, and no hook of the product has run in a host session. What exists besides is this design, the [dated record of T001](evidence/delegated-decisions-20261224.md) and one [host probe receipt](evidence/probe-20261224.md): ten sessions with probe plugins, not with the product, on Claude Code 2.1.358 on macOS arm64. The assurance record of this feature is a draft without obtained evidence. The design was drafted, reviewed once and corrected by Claude Fable 5.2 agents and decided by the tech lead agent (model: Claude Opus 5.6) under the owner's delegation of 2026-12-24; that is evidence of who wrote and decided it, not owner approval of its details. The owner's own decisions are quoted in [Owner decisions](#owner-decisions-quoted). Human review: pending. Independent validation: pending.

**Revision r1 (2026-12-24).** That text applied the findings of a design review by a second Claude Fable 5.2 agent that did not write the first draft. The review read the documents and the Claude Code documentation; it ran no host session. Where the reviewer disagreed with the draft, the more conservative option was taken. That review was not the record of T001.

**Revision r2 (2026-12-24).** This text applies the [dated record of T001](evidence/delegated-decisions-20261224.md) and what the [probe receipt](evidence/probe-20261224.md) selects under the [probe protocol](probe-protocol.md). The record adopts readings I-1 to I-4 and I-6 to I-9, most of them with changes, refuses I-5, adds I-10 to I-13, and applies the rules of the protocol to the design. The independent review disagreed in two places: the second command of I-5, and whether a pilot with these notices meets the detection clause of the pilot gate. Both were settled by the more conservative option. The record is a decision of model agents under the owner's delegation. It is not owner approval.

**Revision r3 (2026-12-24).** A second independent review, of the corrected documents, found two more SPEC-058 rules that revision r2 read without listing them: the timeout clause of SC-009 and the probe clause of SC-014. They are listed now as readings I-14 and I-15. T001's record adopted the claim of four departures for I-1 to I-13 only, so these two readings needed a confirmation of their own, which entry A2 of the record gives. The same revision says what an unreadable mode file does, records that the sign-in token of the probe is a stop-and-tell matter under the owner's rule, and corrects two sentences. The agent that wrote revision r3 is a Claude Fable 5.2 agent; it reviewed none of the documents.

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
- A merge made through another program, such as `gh pr merge`. The companion does not see it: in the probe the `if: Bash(git *)` rule did not match that command (observation O1.2).
- Writes made through `Bash`, which no hook of this plugin sees.
- Codex and OpenCode. This companion is for Claude Code only.
- Agent teams, `agent` hooks, Code Mode, channels, monitors and OpenTelemetry traces. None is used.
- Any claim that the notices are useful. That needs gate G1 of SPEC-057, which this specification does not replace.

## Authorities

Constitution clause zero and Articles 5, 6, 12 to 15, 19 to 21, 23 and 25; GOVERNANCE.md; ADR 0021 (no model-callable grants); ADR 0024 native AI plugins (the main plugin has no hooks), amended only for this companion by [ADR 0050](../../docs/adr/0050-companion-notices.md); ADR 0032 (viewer), amended for the inbox by [ADR 0051](../../docs/adr/0051-inbox-observer.md); `docs/theory/CLAIM_DISCIPLINE.md`; SPEC-058 (in force except the four departures, as read in I-1 to I-15); SPEC-059 (the cross-session record of piece 4); SPEC-061 and its [inbox amendment](../061-activity-viewer/amendment-inbox-20261224.md); SPEC-046 (plugin package and registry).

ADR 0050 and ADR 0051 have the status Proposed. The owner authorized them in decisions 16 and 18 and accepted, in decision 9, new ADRs that do not touch the constitution. No approval of their details exists beyond that; the details were decided in [T001's record](evidence/delegated-decisions-20261224.md) and in the [record of SPEC-061 T089](../061-activity-viewer/evidence/delegated-decisions-inbox-20261224.md).

### Owner decisions (quoted)

Recorded in the [delegation record](../../docs/development/plans/beta-owner-delegation-20261224.md) of the beta plan. Quoted here in the owner's words.

Decision 16:

> **Avisos automáticos.** Autorizo construir y publicar como experimental, sin esperar a G1, un plugin complementario de avisos con el diseño T8 de `beta-estrategia.md` y los hooks de observación de T11, con una spec o enmienda fechada propia y un ADR nuevo que enmiende ADR 0024 solo para esto. No es el guard de SPEC-058 (no lleva compilador de políticas ni perfil de operador) y se aparta de esa spec solo en cuatro puntos: (a) sus eventos son `Stop`, `PreToolUse`, `Notification` y `PermissionRequest`, en lugar del inventario de SC-004; (b) puede ejecutar `git`, llamar a una comprobación nueva de solo lectura del plugin principal, `hook-check`, y enviar eventos al visor por loopback, en lugar de SC-013; `hook-check` solo responde para un workspace ya registrado que contenga el `cwd` y devuelve `{}` en cualquier otro caso; (c) se empaqueta y publica sin el registro de G1 de SC-016; (d) recién instalado arranca en `warn`, en lugar del `audit` de REQ-006. Todo lo demás de SPEC-058 sigue en vigor. Solo modos `off`, `audit` y `warn`: su única salida es `additionalContext` con plantillas cerradas y sin contenido; nunca `ask`, `deny`, `allow` ni código de salida 2, nunca concede permisos y falla en abierto. G1 sigue siendo necesaria para `block`, que incluye `ask`, y para afirmar que es útil. Para la pieza 4 autorizo, sin esperar a GN ni a G2 de SPEC-059, un registro local mínimo entre sesiones: solo huellas de rutas y de sesiones y marcas de tiempo, en un directorio privado fuera del repositorio, con caducidad, borrado por la orden de borrado y sin envío ni push a otras sesiones. El plugin principal sigue sin hooks.

Decision 11, the part that concerns this plugin:

> Los avisos automáticos van en el plugin complementario, que el instalador solo añade con una opción explícita y que nunca llega por una actualización del principal: instalarlo es activarlo, arranca en `warn` y se apaga con una orden. La guía de una página usa esa opción y dice que es experimental. Las funciones nuevas de este plan (avisos, `hook-check`, bandeja) entran en el addendum de la matriz para AXM-12; su prueba de «apagado por defecto» es que el plugin principal no instala ni registra ningún hook.

Decision 18, the part that concerns this plugin:

> Ni Loom ni el plugin complementario conceden permisos.

### The four departures

These are the four points the owner fixed, and the only ones decision 16 authorizes.

The first draft claimed that no other departure was taken or implied. The first review refuted that: the draft left SPEC-058 REQ-009 (recorded fail-open) unmet while listing it as kept, and it read other SPEC-058 rules in ways it did not list. Revision r1 removed the unrecorded fail-open and listed readings I-1 to I-9. The independent review of T001 then found four more rules that r1 read without listing them (the profile clause of SC-004, REQ-008 with the matrix of REQ-014, the labelled-field rule of REQ-012 and the budget of REQ-013) and one kept claim that was not true (operator-only mode changes). This revision adds them as I-10 to I-13 and rewords the claim. On that condition [T001's record](evidence/delegated-decisions-20261224.md) adopts the statement that the design leaves SPEC-058 only in the four points. That is a decision of model agents under the owner's delegation, not a finding of the owner.

The record's adoption covers I-1 to I-13 and no more. A second independent review, made after the corrections of revision r2, found two further rules read without a listing: the clause of SPEC-058 SC-009 that hook timeouts are set explicitly and bounded, which five of the six handlers do not meet through the host since finding F6 made H1 a background handler, and the clause of SPEC-058 SC-014 about log-only probe scripts that the founder authorizes. Revision r3 lists them as I-14 and I-15. So the claim stands in this form: the design leaves SPEC-058 in the four points, and every other rule that it reads in its own way is listed as I-1 to I-15 with its authority; an independent agent that wrote none of the texts then confirmed I-14, and I-15 with three changes that are applied (entry A2 of the record). Two reviews each found readings that the text before them had not listed, so this list is not shown to be complete.

| # | SPEC-058 text | This plugin |
|---|---|---|
| (a) | SC-004: the hook inventory is `PreToolUse` on Write and Edit, and `TaskCreated` | The events are `Stop`, `PreToolUse`, `Notification` and `PermissionRequest`, and no other (REQ-002) |
| (b) | SC-013: no network or socket, no launch of `git` or of the Agent Braid CLI, and no write other than the audit record | It may run `git`, call `hook-check`, and send events to the viewer on loopback (REQ-007, REQ-013, REQ-015). It still never launches `claude`, and it launches no other command of the Agent Braid CLI (I-5). What this costs in further readings is in I-8 and I-9 |
| (c) | SC-016: no package, listing or release without the G1 release record | It is packaged and published as experimental without that record (REQ-018) |
| (d) | REQ-006: `audit` is the default when enabled | A fresh install starts in `warn` (REQ-006) |

What stays in force from SPEC-058, as applied here: a separate package whose installation is the opt-in, with no skill, MCP server, mod, monitor, channel, agent definition or `SessionStart` hook (SPEC-058 REQ-004, with the reading I-10 about activation); `allow` and `defer` unreachable (SPEC-058 REQ-005); the meaning of `off`, `audit` and `warn` and the report of the source that set the mode (SPEC-058 REQ-006, with the reading I-7 about scopes and about who can change the mode); the fixed state word `advisory` and a coverage table per surface (SPEC-058 REQ-008 and the matrix of REQ-014, in the reduced form of I-11); explicit, recorded fail-open, with a closed error code for every failure and an error count the operator can read (SPEC-058 REQ-009, met by the failure line of [The record](#the-notice-record)), and an explicit bound on the time of every handler (the timeout clause of SPEC-058 SC-009, with the reading I-14); closed templates with repository-derived values only in labelled fields, and a content-free record that carries `executionAuthorization` false (SPEC-058 REQ-012, with the readings I-1 about the record fields and I-12 about the variable fields); bounded execution within a stated budget and no tool-call field used as a path argument (SPEC-058 REQ-013, with the readings I-6 and I-13); probe scripts that store only counts, booleans, durations and names, stay outside the repository, and have their hashes in the receipt, and a probe that is authorized before it runs (SPEC-058 REQ-014, with the reading I-15; see the [probe protocol](probe-protocol.md)); the governance boundary (SPEC-058 REQ-015).

About the mode, what holds is this and no more: the mode changes only through a command or file of the user account; no MCP tool, skill, hook input or hook argument can change it; an agent with shell access can (I-7).

What has no object in this plugin, and why. The owner excluded two parts by name in decision 16: the policy compiler and the operator profile. So SPEC-058 REQ-001 to REQ-003, which specify the compiler and its outputs, do not apply. The following have no object for the reason given with each, not because the owner named them:

- `block`: decision 16 limits the modes to `off`, `audit` and `warn` and keeps gate G1 for `block`, which includes `ask`.
- `TaskCreated` and SPEC-058 REQ-011 (task creation checked against the declared ownership): without the compiler and the profile there is no declared ownership to check against, and the event list of departure (a) does not contain `TaskCreated`.
- SPEC-058 REQ-007 (an operator-owned envelope and protected control paths): the envelope is an output of the compiler, and the protected paths are carried by the profile. What this leaves unprotected is stated in I-7.
- SPEC-058 REQ-010 (a Bash bypass recorded through the checkpoint receipt): there is no envelope to compare a write with, and this plugin has no checkpoint receipt. The other half of that requirement, stating the coverage boundary, is kept: every description says that writes through `Bash` are not seen (REQ-016).

The liveness attestation of SPEC-058 REQ-008 is not in this list. The owner did not exclude it, and it is kept in reduced form (I-11). None of these requirements is waived for the guard.

### Interpretations that are not departures

Readings of SPEC-058. Each one is a reading of how a SPEC-058 rule applies to this plugin, with the authority it rests on and a conservative option. [T001's record](evidence/delegated-decisions-20261224.md) checked each of I-1 to I-9: it adopted eight of them, most with changes that are written in below, and refused I-5, for which the conservative option now applies. It added I-10 to I-13. Each entry says what the record decided and under which of its items. I-14 and I-15 were added in revision r3, after a second independent review; the review behind the record did not cover them, and a later independent agent confirmed them (entry A2 of the record).

- **I-1, record (adopted with changes; item 2 of the record).** The first draft kept a record with a salted session digest and a notice digest, and read it back in the hook to send a `Stop` notice only once. The first review refuted that reading. The SPEC-058 audit record has a closed field list with no session identifier. Session digests with timestamps in a private directory with expiry are the data that decision 16 authorizes by name for piece 4 only. SPEC-058 SC-012 says "at most once per notice id and agent" and specifies no stored session state. So for pieces 1 to 3 the design holds: **no session digest, no notice digest, and the hook path never reads the record.** Consequences: REQ-010 keeps only the `stop_hook_active` rule; without a once-only rule a `Stop` notice would repeat at every later turn end while the conflict lasts, each time at the cost of one model turn, so **piece 2 records and does not send**, in every mode; piece 3 carries the `warn` notices.
  What is kept is the record SPEC-058 itself requires and decision 16 leaves in force: one write-only line per would-notice, notice or failure, in the shape of the SPEC-058 audit record, restricted to the fields that have an object here (REQ-014). T001's record adopts this line, so T005 may start. Its reason: decision 16 keeps SPEC-058 REQ-006 (`audit` records the decision it would have made), REQ-009 (a failure is recorded with a closed code) and REQ-012 (content-free record) in force, so a content-free line is required and not merely allowed, and the line holds none of the data that decision 16 reserves for piece 4. The record fixed five points, all applied in [The notice record](#the-notice-record): rotation is decided from file metadata only; the main runtime rotates a full file at once, so that failure lines are not lost; `--status` labels the H1 counts as end-of-turn checks and not as conflicts; `hostVersion` is always the literal `unobserved`; and "solo lectura" in decision 16 (b) is read as SPEC-058 SC-013 reads it, that is, read-only with respect to the repository, the registry and the refs, with the audit record as the write it allows. The temporary directory is a separate reading (I-9). The conservative option was no record at all and therefore no release; it was not needed, and OQ-7 is not raised.
  The question the first draft tried to answer by itself goes to the owner (OQ-6).
- **I-2, mode source (adopted with one fix; item 3).** SPEC-058 reads the mode from operator-owned settings and from the compiled profile. Without the profile, this plugin has one user-level mode file (REQ-006). What this reading drops is stated separately in I-7. The fix: as drafted, an absent file meant `warn` and the product's full-deletion order removed the whole directory, so deleting data would have turned a companion that was set to `off` or `audit` back on. The deletion order now leaves the mode file and the two switch files in place, the data note lists them as settings, and `agent-braid plugin notices --reset` removes them ([Modes](#modes)). Conservative option: the same file; there is no smaller source.
- **I-3, package content (adopted as written; item 4).** SPEC-058 SC-004 lists a pinned copy of the ownership module among the package files. This plugin carries no ownership logic, so it carries no copy. Departure (a) replaces the inventory. Conservative option: none needed; fewer files.
- **I-4, cwd (adopted with a closed rule; item 5).** SPEC-058 SC-013 forbids passing a tool-call field as a path argument. The `cwd` of the hook input is a host field, not a tool-call field, and decision 16 (b) names it as the key. `hook-check` uses it only after the containment test of REQ-007. Containment by path alone is not enough: Claude Code creates worktrees under the repository root, and such a worktree is not registered, so its `cwd` would pass through the parent root. The test therefore has a second half, the `.git` walk of step 4 of [`hook-check`](#hook-check-piece-1). And no `git` process runs with the `cwd` value as its directory or as an argument: it runs with the registered root string that was read from the registry. Conservative option: none smaller; without `cwd` no workspace can be resolved and `hook-check` returns `{}` always.
- **I-5, a second command of the main plugin (refused; item 6; the conservative option applies).** Decision 16 (b) names three things the hook path may do: run `git`, call `hook-check`, and send events to the viewer on loopback. It names one command, in the singular. SPEC-058 SC-013 otherwise forbids launching the Agent Braid CLI. Revision r1 let the inbox handlers launch a second main-plugin command, `agent-braid view forward-pending`, and marked that as doubtful. T001's record refuses it: a second subcommand is a second launch that the owner did not name. So the wrapper launches only `launch plugin hook-check --handler <H1..H6>`, and H3 to H6 are handlers of `hook-check` itself. One consequence follows: the owner's sentence that `hook-check` answers only for a registered workspace that contains the `cwd` now binds H3 to H6 too, so events of sessions outside a registered workspace are not forwarded. The forwarding code may stay in its own module of the main plugin. To undo: if the owner names the second command, a dated amendment restores it and forwarding from any directory; the envelope and the routes do not change either way.
- **I-6, the operand of a `git` command (adopted with a precedence rule; item 7).** SPEC-058 REQ-013 forbids passing a tool-call field as a path argument to a checker or subprocess. Piece 3 reads `tool_input.command` in memory and uses its operand to choose a branch. The operand is compared, byte for byte, with the ref names `git` itself printed, and what reaches a subprocess is the object id `git` printed, never the operand (REQ-011). Git resolves a short name as `refs/<name>` and as a tag before it resolves it as a branch. With a tag of the same name the model would merge the tag while the notice compared the branch tip, which is a notice about the wrong commit. The operand is therefore used only under the precedence rule of [Piece 3](#piece-3-the-notice-at-integration). Authority: decision 16 adopts design T8, whose piece 3 is this notice; SPEC-058 REQ-013's prohibition is on passing the field on, which does not happen. Conservative option: piece 3 is not built, and the release says that the companion sends no notice to the model.
- **I-7, mode scopes and source (adopted and extended; items 8 and 11).** SPEC-058 REQ-006 resolves the mode over three scopes (conversation, repository, user), with a `block` floor, and reports which source set it. This plugin has one scope, the user-level file. That drops the conversation and repository scopes and the floor, which is more than departure (d). It drops two protections as well, and r1 did not say so: the last clause of SPEC-058 REQ-006 ("a guarded agent has no path to raise, lower or clear the mode") and the control-path protection of SPEC-058 REQ-007 are not met against an agent with shell access, which can edit the file or run `agent-braid plugin notices --mode`. What holds is: the mode changes only through a command or file of the user account; no MCP tool, skill, hook input or hook argument can change it; an agent with shell access can. The README says so. The source report is kept: `--status` reports `user` when the file exists and `default` when it does not. Authority: decision 16 excludes the operator profile, which carries the protected paths, and limits the modes to `off`, `audit` and `warn`, so the floor has no object; decision 11 asks for one order that turns the plugin off; a repository-scope mode would be a file inside the repository, which a guarded agent can write, and SPEC-058 REQ-006 itself forbids reading the mode from such a file; the effect is limited to advisory text being shown or not. Conservative option: the same single file. If the owner requires an operator-owned source, the companion is not released until one is designed. The owner's final list carries one line about this (OQ-2).
- **I-8, forwarding session events (adopted; item 9).** SPEC-058 SC-004 says that nothing in the guard package implements a recorder or a session-socket component. Handlers H3 to H6 forward reduced envelopes of session events to the viewer over a loopback socket. Authority: decision 16 (a) and (b) and decision 18, which authorize exactly this. The companion package itself contains only the wrapper; the code that opens the socket is in the main plugin, inside `hook-check` (I-5). It never writes to a host session socket. Nothing derived from the inbox is ever returned to a host, a hook or a model, and nothing is sent to another session: this is not the recorder or the push of SPEC-059, and it reaches a person's screen only. Conservative option: none smaller than shipping the companion without H3 to H6, which decision 16 and the pilot gate do not ask for.
- **I-9, temporary files (adopted with conditions; item 10).** SPEC-058 SC-013 says the hook writes only the audit record. The `textualMerge` computation needs a scratch Git repository, so `hook-check` writes temporary files outside the workspace ([`hook-check`](#hook-check-piece-1) says what, where and for how long). Authority: decision 16 (b) allows running `git`, and the pilot gate requires that a `warn` notice is sent only when `git merge-tree` reports a textual conflict; `git merge-tree` cannot run without an object store to write to. Conditions of the record: the directory is created exclusively, with a random suffix and mode 0700, and creation fails if the name exists; the sweep of leftovers removes a directory only after `lstat` shows a real directory that the user owns, with mode 0700, the fixed prefix and an age over 10 minutes, and it never follows a symbolic link, because on Linux the system temporary directory is shared with other users; and the data note says that merged file content and the path of the workspace object store exist there while a check runs and, after a kill, until the next run or the deletion order. Conservative option: none that keeps the precision rule; without the scratch repository pieces 2 and 3 are not built.
- **I-10, activation without a profile (added by the record; item 1).** SPEC-058 SC-004 ends with "installing the companion changes behavior only when an operator-owned profile resolves". This plugin has no profile and acts as soon as it is installed. Authority: decision 16 ("no lleva compilador de políticas ni perfil de operador") and decision 11 ("instalarlo es activarlo, arranca en `warn`"). Conservative option: none smaller inside those two decisions; a user who wants the companion installed and silent sets `--mode off`.
- **I-11, coverage and attestation (added by the record; item 1).** SPEC-058 REQ-008 attests liveness with the state words `advisory`, `observed` and `degraded`, and reads `advisory` whenever an attestation is missing. SPEC-058 REQ-014 publishes a coverage matrix per surface. Revision r1 neither kept nor listed them, and the owner did not name the attestation as excluded. They are kept in reduced form. The companion never computes an attestation, so it has one state: `--status` and the README print the fixed state word `advisory`. The README carries a coverage table with the columns surface, what was observed, receipt id and host version, and with these rows: non-interactive main session, interactive main session, subagent, worktree subagent, workflow agent, agent teams, desktop and cloud, Linux. A row without a receipt says "not observed". No text says protected, enforced or covered. Authority: SPEC-058 REQ-008 and REQ-014, in force under decision 16. Conservative option: this one; it claims the least that those two requirements allow.
- **I-12, variable fields (added by the record; item 1).** SPEC-058 REQ-012 puts repository-derived values only in labelled data fields. In r1, template N2 put a commit abbreviation inside a sentence ("the branch at {tip}"). N2 now ends its sentence before the value and gives the value a label, "Branch tip commit: {tip}." Template N1 already labels its pairs ("by tip commit:"). The values are decimal counts and hexadecimal abbreviations only, which contain none of the characters that the escaping rule of SPEC-058 REQ-012 replaces. Conservative option: none needed.
- **I-13, budget (added by the record; item 1).** SPEC-058 REQ-013 requires that a handler completes within a stated budget and cites a 95th percentile of 500 ms as the proposed figure. This design states other figures: 2 s for a handler that analyses, a watchdog of 3 s and 4 s, and a host timeout of 6 s for H2 (REQ-005, REQ-019). Authority: decision 16 adopts design T8, which allows "2 a 3 s de espera", and decision 16 (b) allows running `git`, which a pure comparison within 500 ms does not need. The budget is stated and a miss is published (REQ-019). Conservative option: none that keeps the precision rule of the pilot gate; a `git merge-tree` run cannot be promised within 500 ms.
- **I-14, explicit timeouts (added in revision r3; confirmed, entry A2 of the record).** SPEC-058 SC-009 says "hook timeouts are set explicitly and bounded". Only H2 has a `timeout` in `hooks.json` (6 s). H1 and H3 to H6 are background handlers and carry none: H3 to H6 since the first draft, H1 since finding F6 of the record. The host documentation says that the host does not enforce `timeout` on an `async` hook once it runs in the background; the probe saw only that a sleeping background handler was still alive after 10 s and after 15 s (O4.8), and it did not test a background handler that has a `timeout`. The clause is read here as a rule about the time of a handler, not about one key of `hooks.json`: every handler has an explicit bound that is written in the package and tested. For H2 it is the host timeout of 6 s behind the two inner bounds. For H1 and H3 to H6 it is the watchdog of the wrapper, which sends `TERM` after 3 s and `KILL` after 4 s ([The wrapper](#the-wrapper), SC-005), behind the deadline of `hook-check`. What the reading costs: for those five handlers the bound is enforced by the wrapper and not by the host, so a wrapper that does not start, or a host that does not run it, is bounded by nothing of this plugin; and after a `KILL` the `git` child processes can outlive the handler (REQ-005). Authority: decision 16 keeps SPEC-058 REQ-009 in force ("falla en abierto") and authorizes the observation hooks of T11, and decision 18 lets the viewer receive their events "solo como observador", which the design meets with background handlers; finding F6 of the record made H1 a background handler so that no turn end waits for a handler that sends nothing. Conservative option, which would have applied if the confirming agent had refused the reading: H1 is registered as a synchronous handler again with a host timeout of 6 s (the undo of F6, with the reason written here), and H3 to H6 carry `timeout` in `hooks.json` together with the sentence that the documentation says the host does not enforce it; that second half changes the registration table and needs a host observation that a `timeout` on a background handler changes nothing else.
- **I-15, probe scripts and their authorization (added in revision r3; confirmed with changes, entry A2 of the record).** SPEC-058 SC-014 has probe scripts "prepared by agents as log-only scripts, kept outside the repository and hashed in the receipt", launched "after the founder authorizes each probe", and it fails "a probe launched without the founder's authorization of that probe" and "a receipt carrying content". The probe of T002 differs in two points. First, its plugins were not only loggers: some handlers returned a canary as `additionalContext`, and some failed on purpose, among them with exit code 2 ([probe protocol](probe-protocol.md), Limits). "Log-only" is read here as a rule about what a probe stores and what its receipt carries: by the protocol each handler stored one line per firing with the event name, the names and never the values of the input fields, closed codes, booleans and durations, and the receipt carries counts, booleans, durations, field names and hashes. The canaries were random tokens made for the probe, and the exit code 2 acted only on commands and turns of the probe's own sessions in a scratch repository. The reading does not cover the sign-in token of finding F2: that it sat in the environment of every handler is a deviation and a possible exposure, recorded in the record, and no reading makes it conform. Second, the owner did not authorize this probe by itself. The authority is owner decision 8: "Donde una spec pida mi «sí» para un lote, una medición, una congelación, una sonda de host o una revisión, vale tu decisión con condiciones comprobables." The tech lead agent decided to run the probe under that decision, with the protocol fixed by commit before the first session; the decision was recorded only afterwards (entry A3 of the record). The protocol has conditions that can be checked: at most 12 sessions, each entered in the shared ledger first, an isolated profile, a scratch repository, and one outcome fixed per observation. Three conditions were not kept as written: the probe ran before T001's record existed (finding F1), the sign-in token came from the real profile (finding F2), and the host was 2.1.358 of the `latest` channel, while the protocol asks for the stable release, which was 2.1.352 that day. Conservative option, which would have applied if the confirming agent had refused the reading: the observations made with canary or failing handlers (O1.1 to O1.3, O1.5, O2.1 to O2.3, O3.1 to O3.3, O4.4, O4.7, O4.8, O5.1, O5.2, O6.1, O6.2, and any other observation that rests on such a handler) are published as "not observed under SPEC-058 SC-014", and what they selected falls back to the outcome marked "otherwise" in the protocol until a probe that this rule accepts has run.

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
| H1 | `Stop` | none | none | yes | none set; the wrapper's watchdog bounds it (I-14) | Piece 2, integration report (recorded only) |
| H2 | `PreToolUse` | `Bash` | `Bash(git *)` | no | 6 s | Piece 3, notice at integration |
| H3 | `Stop` | none | none | yes | none set; the wrapper's watchdog bounds it (I-14) | Inbox: the turn ended |
| H4 | `PreToolUse` | `AskUserQuestion` | none | yes | none set; the wrapper's watchdog bounds it (I-14) | Inbox: a question is open |
| H5 | `PermissionRequest` | two matcher groups, see below | none | yes | none set; the wrapper's watchdog bounds it (I-14) | Inbox: an approval is open |
| H6 | `Notification` | `permission_prompt\|idle_prompt\|elicitation_dialog\|elicitation_url_dialog\|elicitation_complete\|elicitation_response\|agent_needs_input\|agent_completed` | none | yes | none set; the wrapper's watchdog bounds it (I-14) | Inbox: host notifications |

Every handler is `type: "command"` and runs `"${CLAUDE_PLUGIN_ROOT}"/scripts/notify-hook.sh <handler-id>`. No handler sets `onFailure: "block"`. H2 sets `onFailure: "continue"` explicitly. The host documentation says `onFailure` has no effect on `Stop` and on background hooks, so H1 and H3 to H6 rely on the wrapper (REQ-005).

**H1 runs in the background.** In r1 H1 was synchronous: every turn end of every session waited for a `git` analysis of up to 2 s, behind a host timeout of 6 s, for a handler that sends nothing in this delivery. T001's record changed that (finding F6 of the [record](evidence/delegated-decisions-20261224.md)). H1 carries `async: true` and has no host timeout. The probe saw a background `Stop` handler fire (O4.1), and it saw the context that such a handler printed reach the model on the next turn (O4.4). So the wrapper prints nothing at all for H1. A non-interactive run can end before H1 has written its line, so `-p` runs can lose recorded lines as well as inbox events.

**Matchers.** The host documentation says that a matcher made only of letters, digits, `_`, `-`, spaces, commas and `|` is a list of exact names, and that a matcher with any other character is an unanchored JavaScript regular expression. A single matcher `Bash|Edit|…|mcp__.*` would therefore be one regular expression in which `Edit` also matches `NotebookEdit` and `MultiEdit`, and `Agent`, `Skill`, `Write` and `Bash` match any tool whose name contains them. So H5 is two matcher groups in `hooks.json`, both running `notify-hook.sh H5`:

- H5a, an exact list: `Bash|Edit|Write|NotebookEdit|WebFetch|WebSearch|Agent|Skill`.
- H5b, one regular expression: `^mcp__`.

H5b is the only matcher of the companion that takes the regular-expression path. The matchers of H2, H4 and H6 are exact lists. The probe exercised one tool of each group: a permission request for `Bash` fired group H5a only, and one for an MCP tool fired group H5b only (O4.6). The list is not shortened for the names the probe did not exercise, because one permission request cannot show which names never produce one (OQ-3). Of the eight notification types of H6 the probe saw `permission_prompt` and `idle_prompt` and no other (O4.3). The protocol's rule for background handlers is per event, so the eight types stay registered, and the six that were not seen are published as "not observed on this host version". No list ever gains the plan-exit tool or a wildcard (REQ-003).

**Timeouts.** The host documentation says that once an `async` hook runs in the background the host does not enforce `timeout` on it, and that in a `-p` run `async` hooks still running at the end are killed. So for H1 and H3 to H6 no `timeout` is set, and by the documentation the host would give no bound if one were: the only bound is the wrapper's own watchdog ([The wrapper](#the-wrapper)). That is the reading I-14 of the clause of SPEC-058 SC-009 that hook timeouts are set explicitly and bounded. The probe saw a sleeping background handler still alive after 10 s and after 15 s (O4.8). For H2 the host timeout of 6 s is the outer bound, behind the two inner ones; in the probe a host timeout of 3 s cut a sleeping synchronous handler after about 3 s (O5.2). A `-p` run can lose inbox events, the `Stop` event above all, and recorded H1 lines; the inbox says so (SPEC-061 inbox amendment).

The `async` flag is what makes H3 to H6 observers: the host documentation says an `async` hook cannot block or control behaviour, because the action it would have controlled has already gone ahead. In the probe, with background handlers on all four events, the question and both permission dialogs appeared, took the answer, and the calls ran; a dialog was on screen 11 ms after a background handler that sleeps 15 s had started (O4.1, O4.2, O4.7).

### Leaving `/plan` untouched

The host documentation says that when a plugin's `hooks/hooks.json` names the `ExitPlanMode` tool in a matcher at session start, `/plan` enters plan mode instead of opening its sidebar. It also lists a `*` matcher among the reasons to turn the sidebar off. So:

- No matcher, `if` rule or script of the built companion contains the string `ExitPlanMode`, including inside a negative pattern.
- No `PreToolUse` or `PermissionRequest` registration has an empty matcher, `*` or `.*`.
- The inbox gets a "plan waiting" row from another signal: the `permission_prompt` or `idle_prompt` notification of H6. With that signal alone the row type is `attention (approval or plan)`; the viewer does not guess which.

A static test checks the first two points on the built package (SC-003). It classifies every matcher by the documented rule above (exact list or regular expression) and, for each regular-expression matcher, asserts that it matches neither `ExitPlanMode` nor any built-in tool name outside the registration table, using the list of built-in tool names of the host documentation kept as a test fixture.

The host half was not observed. The baseline session of the probe, which had no `PreToolUse` or `PermissionRequest` handler, did not show the sidebar: `/plan` entered plan mode, in a terminal of 160 columns in fullscreen mode, and the cause was not looked for (O3.4). Under the [probe protocol](probe-protocol.md) there is then no baseline, observation O9.1 is "not observed", and every description says that the effect on `/plan` was checked statically only (REQ-016). H4 and H5 stay.

### The wrapper

`notify-hook.sh` is the only code the host runs. Its contract:

1. It always exits 0 and never writes to standard error. No path through it returns exit code 2.
2. It reads the mode with shell built-ins first. In mode `off` it exits before starting any other process.
3. It finds the main runtime ([next section](#finding-the-main-runtime)). If it cannot, it prints nothing and appends one failure line (`runtime-not-found`).
4. For every handler it runs the same command, `launch plugin hook-check --handler <id>`, with the hook input on standard input, under the watchdog below. It launches no other command of the main plugin (I-5).
5. For H2 it prints the child's output only if the child exited 0 and the output passes the whitelist below. Otherwise it prints nothing and appends one failure line (`timeout`, `child-failed` or `output-rejected`). For H1 and for H3 to H6 it discards the child's output and prints nothing; a child that fails or runs into the watchdog is recorded with the same failure lines.
6. It passes no part of the hook input as an argument or environment value. The handler id is a literal from `hooks.json`.

Printing nothing with exit 0 is the documented "no opinion" outcome for every event used here.

**Dated note, 2026-12-25: `{}` from the child, nothing from the wrapper.** SC-005 asks for a wrapper that prints nothing for an unreadable registry and the other failures inside the child, while `hook-check` answers `{}` for the same failures ("A failure at any step is recorded with a closed error code before `{}` is returned", and SC-007 and SC-013). The two hold together in one reading, which applies. `hook-check` always prints one line, `{}` or the notice, and exits 0; it appends the failure line. The wrapper prints the child's output only when it is the notice. For `{}` it prints nothing, exits 0 and appends no line, for H2 as for the other handlers: `{}` passes the whitelist, so it is not `output-rejected`, and the wrapper cannot tell a failure from "nothing to say" by it. Point 5 and the whitelist say when the wrapper may print ("only if", "only when"), not that it must. For the host the two are the same outcome. The other reading, a `hook-check` that prints nothing after a failure, contradicts its output rule and is not taken. "Print `{}`" in SC-006 is about `hook-check`. Decided by a model agent (Claude Opus 5.6) under the owner's delegation of 2026-12-24; T006 implements and tests it. To undo it, change SC-005 first.

**Output whitelist.** The child may be an older runtime, so the wrapper is the last guard and it accepts by shape, not by a list of forbidden words. It prints output for H2 only, and only when the output is one line of at most 1,024 bytes and is either exactly `{}` or exactly

`{"hookSpecificOutput":{"hookEventName":"<event>","additionalContext":"<body>"}}`

where `<event>` is `PreToolUse` and `<body>` is 1 to 600 characters from the set of ASCII letters, digits, the space and `. , ; : ( ) / -`. Templates N1 and N2 use no other character; in particular they contain no double quote, no backslash and no control character, so the body needs no JSON escape and the wrapper can check it with shell patterns. Any other member, key order, spacing, event name or character is rejected. `hook-check` writes this exact serialization.

**Time bounds.** There are three, from the inside out:

1. `hook-check` holds its own deadline: 2 s for H1 and H2, 1.5 s for H3 to H6. At the deadline it stops its own `git` child processes, removes its temporary directory, records `timeout` and exits.
2. The wrapper runs the child in the background with its standard input redirected explicitly from the hook input, and starts a watchdog that sends the child `TERM` after 3 s and `KILL` after 4 s. The watchdog's three standard descriptors point at `/dev/null`, so it can never hold the host's pipes open. When the child ends first, the wrapper stops the watchdog. Only whole seconds are used, because POSIX `sleep` takes no fraction, and no `timeout` utility is used, because macOS has none. The tests run this under `dash` and under the macOS `sh`.
3. For H2 only, the host timeout of 6 s. For H1 and H3 to H6 none is set; the documentation says the host would not enforce one (I-14).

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

**Dated note, 2026-12-25: `umask 002`.** An installation in an isolated profile showed a limit of rule 3. The host creates its cache with the `umask` of the user. With `002`, common on Linux, the directories and `launch` are writable by the group, so the main plugin is dropped and the companion is silent, with one `runtime-not-found` line for each run. The rule stays as decided until the tech lead decides otherwise, and the README states the limit.

**Dated note, 2026-12-25, after that decision: `umask 002`.** Decided by the tech lead agent (model: Claude Opus 5.6) under the owner's delegation of 2026-12-24. Rule 3 is a security rule and is not relaxed. The installer adapts instead, in three steps, for `--with-notices` only. It runs the Claude Code commands with the write permission of the group and others masked (`umask go-w`: `022` for a `umask` of `002` or `022`, and a stricter one such as `077` stays), in its own process, and gives the commands of other hosts the `umask` of the user. After the installation it applies rules 1 to 4 to the cache, with the same shell functions as the wrapper; a test compares their text. If they find no main plugin, it does not report the companion as installed: it says why, ends with 3 and, when the cause is only a write permission, prints the `chmod` command that the user may run. It changes no permission itself. What stays: Claude Code makes its own updates with the `umask` of the user, so with `002` a later update can silence the companion again, with one `runtime-not-found` line for each run; the README says so. `plugin notices --status` counts that code and does not name its cause. Undo: remove the `umask` line and the check from `install.sh`.

**Dated note, 2026-12-25: a data directory that is not absolute.** `AGENT_BRAID_HOME=.`, or an empty `XDG_DATA_HOME` on Linux, gives a data directory below the working directory of the hook, which is the repository of the session. The wrapper then exits before it reads the mode, so nothing runs and nothing is written there (REQ-007). `agent_braid/plugin_registry.py` still accepts such a value for the commands that a person runs.

**Dated note, 2026-12-25, after a security review: one rule for the data directory, and it must be private.** This replaces the note above where they differ. Decided by a model agent (Claude Opus 5.6) under the owner's delegation of 2026-12-24.

- *Absolute.* The note above did not cover the MCP server, which no person runs and which got a registry of the opened repository in the same way. Now `plugin_registry.py` and the wrapper follow one rule: an `XDG_DATA_HOME` that is empty or not absolute counts as unset, as the XDG rules say, so the data directory is the default one; and an `AGENT_BRAID_HOME`, or a `HOME`, that leaves a path that is not absolute is refused for every command (`registry-unsafe-path`), and the wrapper exits before it reads the mode. `--home` still takes a relative path, because a person writes it.
- *Private.* The wrapper and `hook-check` use the data directory and `notify` only when each that exists is a directory of this user, not a link, without any right for the group or others, which is what the registry asks of the data directory. Otherwise the mode is `off`: nothing runs, no line is written and `notify` is not made. A user who can write there could choose the mode, or put a link in the place of `notify` while a line is written. The wrapper reads the mode first, with built-ins, so in mode `off` it still starts no process. `plugin notices` reports the mode as `off` and why, and writes no setting there.
- *Undo:* the two functions `default_home` and `home_path`, the check in `plugin_notices._directory`, and the function `private` of the wrapper with its one call.

**Dated note, 2026-12-25: the wrapper's own lines.** The end of the child and the watchdog's signal are lines in the pipe of the child's output. Each carries the process number of the wrapper, so output of the child that only looks like one is output, and is judged by the whitelist. Each is one write, so a child that never stops writing cannot cut it, and it comes twice, because the macOS `sh` loses the first line after a zero byte. The watchdog ignores `SIGPIPE`, so it stops the child also when nobody reads any more.

**Dated note, 2026-12-25: `KILL` has a timer of its own.** The watchdog writes its line before it sends `TERM`. A child that never stops writing keeps the pipe full, and when the reader is slow, as on a busy machine, that write waits; one process sent both signals, so the child then got neither. The host timeout bounds this only for H2, at 6 s. H1 and H3 to H6 have none, so nothing bounded it there. Now a second process, which writes nothing, sends `KILL` 4 s after the start. `TERM` can still come late in that case, `KILL` cannot. The wrapper ends both timers with the child, so a run has one more shell and one more `sleep` than before. After a `KILL` it waits for the line of the watchdog, so the run is recorded as `timeout` and not as `child-failed`. A child that another process kills before 3 s is still `child-failed`, with one exception, found by reading and not seen in a run: when the watchdog misses its own `TERM`, the wrapper waits up to 3 s more for it, and when the caller ignores `TERM`, the run is then recorded as `timeout`; the exit status stays 0. The wrapper itself still ends only when its reader does.

This rule depends on the cache layout. The probe observed it on Claude Code 2.1.358 with a marketplace added from a Git URL with a ref: `CLAUDE_PLUGIN_ROOT` matched `cache/<marketplace>/<plugin>/<version>`; the sibling plugin was found; after an update it had two version directories, and the old one carried `.orphaned_at` (O8.1). A disabled plugin kept its version directory without the marker (O8.5), and the root of a plugin from a path marketplace lay outside the cache (O8.6). Later host versions are not observed. If one changes the layout, the fallback is to publish without pieces 2 and 3, as the pilot gate allows, and to open an issue; a pointer file written by the installer is the next design to review, not a silent substitute.

### `hook-check` (piece 1)

`agent-braid plugin hook-check --handler <H1|H2|H3|H4|H5|H6>` is a new subcommand of the main plugin's command line, and the only command of the main plugin that the wrapper launches. It is not an MCP tool, so the model does not see it, it takes no admission lock, and local telemetry does not count it as a model call. The probe did not observe parallel hook calls: eight calls sent in one message ran one after another (O7.3). `hook-check` stays lock-free, and the texts say that parallel hook calls were not observed.

Input: one hook input object on standard input, at most 1 MiB. Output: exactly one JSON object on standard output, on one line. Exit status: 0 in every case that does not crash.

Order of work, stopping with `{}` at the first step that fails:

1. Parse the input and read only the fields of the handler. H1: `hook_event_name`, `cwd`, `stop_hook_active`, `background_tasks` (presence and whether it is empty, nothing else) and the presence of `agent_id`. H2: `hook_event_name`, `cwd`, `tool_name` and `tool_input.command`. H3 to H6: `hook_event_name`, `cwd` and the envelope fields of the handler ([Inbox observation hooks](#inbox-observation-hooks)). `session_id` is read only for H3 to H6. The four names that H1 reads besides `agent_id` were all in the `Stop` input the probe logged (O2.4). `agent_id` was seen in no `Stop` input, because subagents fired `SubagentStop` only (O10.5); its presence test is kept as a filter, because `PreToolUse` inside subagents did carry it (O10.1).
2. Read the mode. `off` returns `{}`.
3. For H1, return `{}` when `stop_hook_active` is true or `agent_id` is present. For H2, return `{}` when the environment has a variable that points Git at another repository, refs, objects or index (`GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR`, `GIT_INDEX_FILE`, `GIT_NAMESPACE`, `GIT_OBJECT_DIRECTORY`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`, `GIT_REPLACE_REF_BASE`, `GIT_GRAFT_FILE`, `GIT_SHALLOW_FILE`): the command of the model obeys it and step 5 drops it, so the notice could be about other commits (added on 2026-12-25 after a review reproduced it).
4. Read the workspace registry from disk now, not from a connection snapshot. Resolve `cwd` to a canonical path; a `cwd` that is not canonical, because it is or passes through a symbolic link, returns `{}`. Find a registered workspace whose root, or one of whose registered worktree roots, contains that path. Then walk upward from `cwd`, with `lstat` only, to the first directory that holds an entry named `.git`. That directory must be byte-equal to a registered workspace root or to a registered worktree root; otherwise return `{}`. So an unregistered worktree placed under a registered root (the place where Claude Code creates worktrees), a nested clone that is not registered and a submodule all return `{}`. This step runs no `git` and opens no file under `cwd`.
5. Run `git` only with that registered root string, as read from the registry, as the directory of the process. The `cwd` value itself is never a process directory or an argument. `git` runs with the environment allowlist of the git adapter (inherited `GIT_DIR`, `GIT_WORK_TREE` and similar are dropped; `GIT_LITERAL_PATHSPECS=1`), within a budget of 2 s and a fixed number of commands. The probe confirmed that an inherited `GIT_DIR` reaches a handler (O8.2).
6. Compute the result for the handler (pieces 2 and 3) or, for H3 to H6, build the envelope and post it.
7. Append at most one record line (REQ-014).
8. Print the notice only for H2 in `warn`. In every other case print `{}`.

A failure at any step is recorded with a closed error code before `{}` is returned, when the record can be written at all.

For H3 to H6 the order is the same up to step 4. When the registered-workspace test fails, `hook-check` does nothing more and prints `{}`. The deadline for these handlers is 1.5 s.

Limit of step 4: `hook-check` keeps its symbolic-link test, so the companion is silent when the host reports a `cwd` that is not canonical. On Claude Code 2.1.358 on macOS the host reported a canonical `cwd` for a session that was started through a symbolic link (O8.3), so the limit concerns only what the host itself leaves unresolved. The README says both things.

**What `hook-check` writes.** It writes nothing to the workspace, to its object store, to its refs or to the registry. It writes in two places only:

- One line appended to the record, with the empty marker files that its rotation needs (REQ-014).
- A temporary directory for the `textualMerge` computation, for H1 and H2 only. The git adapter creates a scratch bare repository there, with the workspace's object store as a read-only alternate, and `git merge-tree` writes the merged trees and blobs into it. Those objects can hold file content of the repository, and the scratch repository holds the path of the workspace object store. The directory is created under the system temporary directory, which is outside every workspace. It is created exclusively, with a fixed name prefix, a random suffix and mode 0700; if the name exists, creation fails and the run returns `{}` with a failure line. It is removed before exit, also at the deadline and on `TERM`. After a `KILL` it can remain. Every later run of `hook-check` in a mode other than `off`, and the product's full-deletion order, sweep leftovers. The sweep removes a directory only after `lstat` shows a real directory that the user owns, with mode 0700, the fixed prefix and an age over 10 minutes, and it never follows a symbolic link (I-9). The data note states what the directory holds and for how long.

  Dated note, 2026-12-25: two limits of the sweep, because a hook writes nothing in a repository (REQ-007) and the system temporary directory can be set to a place inside one. The sweep runs after the registry is read and not before, so a run that ends earlier (malformed input, an H1 continuation or subagent, a registry that cannot be read) sweeps nothing. And it leaves a directory that is inside a registered workspace root or worktree root, or that holds one, compared by name and by device and inode; roots that are missing or quarantined count too. The temporary directory of a run is refused in the same places. The full-deletion order applies the same two limits, although a person confirms its list: it names each directory that it leaves and why, and with an unreadable registry it leaves all of them. After that deletion no repository is registered, so a second order can remove them. Only the registry of the home that the command uses is known.

The output is one of two shapes and no other, serialized exactly as shown, without spaces:

```json
{}
```

```json
{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"<text from a closed template>"}}
```

### Piece 2: the `Stop` report

In this delivery the `Stop` report is **recorded and not sent**, in `audit` and in `warn` alike (reading I-1): `hook-check` prints `{}` for H1 in every mode, and the wrapper prints nothing. The operator reads its results as counts with `agent-braid plugin notices --status`. Sending it to the model needs a once-only rule, which needs stored session state, which is the owner's question OQ-6.

Trigger conditions, all required:

- The event fired in the main session (no `agent_id`).
- `stop_hook_active` is not true.
- The `background_tasks` field is present and empty. A non-empty list means work in flight, whatever the task types are: the host documentation lists more types than subagent, workflow, teammate and shell (monitor, cloud session and MCP task among them), can fall back to raw names, and can omit the field when its task registry cannot be reached. An absent field is therefore also treated as work in flight. Work in flight is never reported as finished; the report waits for a later `Stop`. In the probe the `Stop` of the main session listed a background subagent that was still running (O10.3).
- At least two candidate branches exist. A candidate is a branch checked out in another worktree of the same registered workspace that has at least one commit not reachable from the `HEAD` of the session's worktree. At most 8 candidates are analysed, the most recently updated first; pairs that involve the rest are counted as unknown.

The report lists the files that each side of a pair changed since the merge base of that pair, and reads `textualMerge` (clean, conflict or unavailable) for every pair that shares a file (amended on 2026-12-25; the first text named the `kind: git` analysis, see the dated note below). Then:

- At least one pair with `textualMerge: conflict` and no pair that changes the same files and merges cleanly: one record line with `would-warn` and the reason `textual-conflict`. Template N1 is built in memory, checked against its expression and discarded.
- At least one conflict and, in the same run, at least one pair that changes the same files and merges cleanly: one record line with `would-warn` and the reason `textual-conflict-and-shared-files`. Template N1 is built and discarded in the same way.
- No conflict, and at least one pair that changes the same files and merges cleanly: one record line with the would-decision `none` and the reason `shared-files-clean-merge`.
- No conflict and no such pair: no line.
- Pairs that could not be analysed are counted as unknown inside N1 and never as clean. The record line does not carry the count.

**Dated note, 2026-12-25: how the check of H1 reads these rules.** Decided by a model agent (Claude Opus 5.6) under the owner's delegation of 2026-12-24.

- *Candidates.* "Another worktree of the same registered workspace" is any worktree that `git` lists for the registered repository, registered or not. Only refs and objects of the registered repository are read, and nothing in the directory of that worktree. Two branches with the same tip commit are one candidate. To undo: compare the listed worktrees with the registered worktree roots.
- *Amendment, 2026-12-25: the changed files come from object ids and not from the `kind: git` analysis.* Decided by the tech lead agent under the same delegation, after an independent review of the first version of this check. That version merged every pair first and then ran the `kind: git` analysis over the clean ones. The analysis starts about four processes for each changed file, so it did not end within 2 s with four or eight branches in clean pairs, and with large branches a conflict was recorded only when it was among the first pairs merged. Now the check asks `git merge-base --all` for each pair and `git diff-tree --name-only` for each side, with object ids as the only values, and starts `git merge-tree` only for the pairs that share a file. To undo: call `analyze_git_with_provenance` for the candidates again; the merges need no change.
- *One rule for H1 and H2.* The files of a pair are those that each side changed since the merge base **of the pair**, whatever `HEAD` is. A pair in which one commit contains the other is skipped: a branch built on another one shares its files by construction. A path on one side that is a directory on the other side counts as a shared file.
- *Unknown.* A pair is unknown, and never clean, when it could not be examined for any reason: the time or another limit ended first, the two commits have no merge base or several, `git` failed, or the merge was not available. In a shallow clone, and in a repository with a replace ref or a grafts file, `git` can show commits without parents that they have, or with others. There every pair is unknown, so H1 records no line at all and H2 sends no notice.
- *Time.* The check stops its own work 0.4 s before the 2 s deadline and records what it knows. When there is no conflict and no shared file, and a limit stopped the work, the line is the failure (`timeout` or `over-bound`) and not silence. The bound of a run of H1 or H2 is the deadline (2 s), plus the grace time (0.5 s) in which `git` stops, plus the start of the interpreter; it is not 2 s. When the grace time ends, removing the temporary directory comes on top, and that has no limit of its own.
- *Measured, 2026-12-25.* Synthetic repositories, the real command, 20 runs per row, macOS arm64, load average 9 to 18 on 12 cores, not the reference machine of SC-019. Seconds for the whole process:

  | Eight branches, unless the row says otherwise | Median | 95th percentile | Maximum | Recorded |
  |---|---|---|---|---|
  | 500 files each, only the last pair conflicts | 0.47 | 0.49 | 0.50 | the conflict, 20 of 20 |
  | 500 files each, no file in common | 0.46 | 0.50 | 0.50 | no line, 20 of 20 |
  | 500 files each and one file in common, clean | 0.62 | 0.65 | 0.65 | the shared file, 20 of 20 |
  | the same 3 files, clean | 0.64 | 0.75 | 0.77 | the shared files, 20 of 20 |
  | the same 20 files, clean | 0.98 | 1.07 | 1.08 | the shared files, 20 of 20 |
  | two branches, the same 500 files, clean | 0.62 | 0.71 | 0.74 | the shared files, 20 of 20 |
  | the same 500 files, clean | 2.34 | 2.78 | 2.79 | `timeout`, 20 of 20 |

- *Limits that stay.* In the last row each of the 28 merges writes hundreds of files, and removing them passes the deadline. A conflict in such a set can therefore end as a `timeout` line too. `git merge-tree` can also report a conflict for a pair without a shared file: one side renames a directory and the other adds a file to the old one. H1 does not merge that pair and records nothing for it; H2 always merges its one pair and does report it.
- *What "nothing is written" means.* No object, ref, index or file of the working tree is added or changed. When a merged tree or blob already exists as a loose object of the repository, `git` can update the modification time of that object file.

**The line about shared files.** The pilot gate says that pairs which share files and merge cleanly are summarized in one line which says that this does not prove independence. The same sentence of the gate forbids a `warn` notice without a textual conflict, so while piece 2 only records, that line cannot be a notice. It is operator output: `--status` always prints the fixed line "Pairs that changed the same files and merged cleanly were seen in {n} check(s). A clean merge does not show that the work is independent.", where n counts the record lines with the code `shared-files-clean-merge` or `textual-conflict-and-shared-files`, from H1 and from H2. The README and the one-page guide quote the sentence and name the command. The third code exists so that such a pair still reaches the line when a conflict occurs in the same run (item 12 of the record).

Why it is not sent: the host documentation says `additionalContext` on `Stop` makes the conversation continue so the model can act on it. The probe saw exactly that: the handler fired a second time with `stop_hook_active` true, and the terminal showed a line that starts with "Stop hook says" (O2.2, O3.3). A `Stop` notice would cost one more model turn, and without a once-only rule it would do so at every turn end while the conflict lasts. H1 runs in the background at every turn end, so the turn does not wait for it; it still starts a process and a `git` analysis each time. "Blocks nothing" means: no tool call, permission or stop is refused; it does not mean the handler is free.

### Piece 3: the notice at integration

H2 fires for `Bash` commands that the host matches against `Bash(git *)`. The host documentation says the `if` rule is tested for each subcommand of a compound command, so H2 also fires for `cd d && git merge b`. The probe saw that: the rule fired for every `git` form it tried, the compound one included, and not for `ls` or `gh pr merge 1` (O1.2, O1.3, O1.5). `hook-check` reads `tool_input.command` in memory and accepts exactly two forms, each with the closed list of options of the [amendment below](#amendment-2026-12-25-closed-options-in-the-two-forms-finding-f7). Without options, after leading and trailing blanks are removed, the whole command must be three words separated by single blanks:

- `git merge <operand>`
- `git rebase <operand>`

where `<operand>` is made only of ASCII letters, digits and `. _ / -` and does not start with `-`. Every other command returns `{}`. In particular: a global option before the subcommand (`-C <path>`, `-c <name>=<value>`, `--git-dir`, `--work-tree`), because the merge would then happen in another repository or worktree and a notice about the `HEAD` of the hook `cwd` would be about the wrong `HEAD`; an environment assignment before `git`; a compound command (`&&`, `;`, `|`, a subshell, a substitution), for the same reason; any option of the subcommand that is not in that list, `--abort` and `--continue` included; a second operand; and `git cherry-pick`, because comparing two branch tips is not what a cherry-pick does and can report a conflict where the pick is clean.

The operand is never passed to a subprocess. `hook-check` lists all refs of the workspace once with `git for-each-ref`, called with a fixed format and no pattern, and with a bound on the output; over the bound it returns `{}` and records `over-bound`. It uses the operand only if all of these hold, compared byte for byte with the names `git` printed:

- a ref named `refs/heads/<operand>` is in the list;
- no ref named `refs/<operand>` and no ref named `refs/tags/<operand>` is in the list;
- the operand is not `HEAD` and does not end in `_HEAD`;
- no ref of that name exists outside `refs/` (added on 2026-12-25; see the dated note below).

The reason for the second and third lines is that Git resolves a short name as `refs/<name>`, as a tag and as one of its own pseudo-refs before it resolves it as a branch (I-6). `hook-check` then works with the **object id** that `git` printed next to `refs/heads/<operand>`. A commit id, a remote ref, an expression such as `HEAD~2`, a name that a tag shares, `heads/<branch>` or an unmatched string returns `{}`.

With a matched branch, `hook-check` computes `textualMerge` between the object id of `HEAD` in the registered root that step 4 resolved and the object id of that branch. A conflict produces template N2. A clean result in which the branch changed at least one file that `HEAD` also changed since their merge base prints `{}` and writes one line `no-opinion none shared-files-clean-merge`, in `audit` and in `warn`, by the same rule as H1. Any other clean result, and an unavailable one, returns `{}` without a line.

**Dated note, 2026-12-25: shared files in H2, and three more names that are refused.** Decided by a model agent (Claude Opus 5.6) under the owner's delegation of 2026-12-24; the last point after an independent review.

- SC-011 lets only literals and object ids reach a subprocess. The `kind: git` analysis passes the name of every changed file to `git`, so it cannot meet that scenario, and the model's command would wait for it. H2 therefore asked the question with object ids only, and since the amendment of [Piece 2](#piece-2-the-stop-report) H1 does the same, with the same rule. When the answer is not known, there is no line.
- Besides literals and object ids, the arguments hold the registered root (`git -C`) and paths inside the temporary directory of the run.
- An operand of 40 or 64 hexadecimal characters returns `{}`, because Git reads it as a commit id before it looks for a branch of that name. The names that take precedence over a branch are compared without regard to case, because on a disk that ignores case Git finds a tag `Side` for the word `side`.
- Git reads a name first as a ref outside `refs/`, which is a file directly in the Git directory, such as `.git/side`, and `git for-each-ref` does not list those. So a branch whose name also exists in the Git directory of the worktree or in the common one returns `{}`, in silence. The test is `lstat` on the name that `git` printed and that the operand equals. In a repository that keeps its refs in a reftable such a name is not a file, so H2 returns `{}` for every command there. To undo that limit: a way to list those names that does not pass the operand to `git`.

These rules only add silence.

#### Amendment, 2026-12-25: closed options in the two forms (finding F7)

Decided by the tech lead agent (model: Claude Opus 5.6) under the owner's delegation of 2026-12-24, before any protocol of T012 was hashed and before any session. An independent review of this amendment is pending and comes before the hash.

**What changes.** The two forms accept options from a closed list, before or after the single operand, with single blanks between the words:

- `git merge`: `--no-ff`, `--ff`, `--no-edit`, `--edit`, `--no-commit`, `--commit`, `--stat`, `-n`, `--no-stat`, `-q`, `--quiet`, `-v`, `--verbose`, `--signoff`, and once `-m "<text>"`, `--message "<text>"` or `--message="<text>"`, with double or single quotes.
- `git rebase`: `--no-ff`, `--force-rebase`, `-f`, `--stat`, `-n`, `--no-stat`, `-q`, `--quiet`, `-v`, `--verbose`, `--signoff`. Not `-m`: for `rebase` it means `--merge`, and the text after it would be the operand.

The text of a message is not empty and has no `$`, backquote, backslash, exclamation mark, quote of either kind, control character or line separator. So the shell passes it as it is, and it cannot end early. It is read in memory, is never stored and reaches no subprocess.

**Why these.** The guarantee is that a notice is never about another commit or another `HEAD` than the ones of the command. An option is in the list only when the Git documentation (`git-merge`, `git-rebase`, Git 2.54) gives it another effect than on the commit that is merged, on what it is merged into, or on the merged content:

| Options | What the documentation says that they set |
|---|---|
| `--ff`, `--no-ff` (`merge`) | whether a merge commit is made when the branch already contains `HEAD`; such a pair cannot conflict |
| `--commit`, `--no-commit` | whether the result is committed at once |
| `--edit`, `--no-edit`, `-m`, `--message`, `--signoff` | the message of the commit |
| `--stat`, `-n`, `--no-stat`, `-q`, `--quiet`, `-v`, `--verbose` | what is printed |
| `--no-ff`, `--force-rebase`, `-f` (`rebase`) | that unchanged commits are replayed too, onto the same commit |

`--message` is not in the documentation of `git-merge`, which names only `-m`; Git accepts it, and the test below runs it.

**What stays silent.** Everything else, as before. Options that choose the content or the base: `-s`, `-X`, `--squash`, `--onto`, `--allow-unrelated-histories`, `--fork-point`. Options that nobody has shown to be harmless, `--autostash`, `--no-verify` and `--ff-only` among them. Abbreviated and joined options (`-nq`), a second operand or message, a quoted operand, two blanks, and any second command, redirection, variable, glob or `-C`, because after those `HEAD` can be another.

**Evidence.** `tests/fixtures/notify/merge_commands.json` has the accepted and the refused rows. For each accepted row a test runs the same command with a shell and the real Git in a copy of the repository, and compares: a notice exactly where Git stops with unmerged files, about the commit in `MERGE_HEAD` or `onto`, with `HEAD` where the check read it. These are synthetic repositories; settings such as `branch.<name>.mergeOptions`, `merge.ff=only` or a merge driver can still make the real command differ from `git merge-tree`, as before this amendment.

**Coverage that is still missing.** `git checkout main && git merge x`, `cd <path> && git merge x`, `git -C <path> merge x`, `git merge x 2>&1`, `git merge x | tail`, `git merge x; git status`, `git merge "x"`, a message with quotes inside such as `-m "Merge branch 'x'"`, `git merge origin/x` and `git pull` get no notice. Of 42 command forms written by an agent, 41 of which conflict in a seeded repository, 8 now give a notice; before, 2 did. None gave a notice without a conflict. The list is not a frequency of real use. A model often adds a second command or a redirection, so arm A of T012 can still miss n of n, and rule 5 of the [seeded measurement](#the-seeded-measurement-t012) stays as it is.

**To undo.** Empty the two lists `_OPTIONS` in `agent_braid/plugin_notice_checks.py` and drop `_MESSAGE`, remove the rows with options from the fixture, and restore the row of SC-011. No stored data depends on it.

For `rebase` the check compares the two tips. A rebase replays commits one by one, which can differ from that, and template N2 says so for `rebase`. The notice states only what was compared.

The host documentation says `PreToolUse` `additionalContext` is added "alongside the tool result". The notice therefore arrives with the result of the merge, not before it. No text of this product says otherwise. In the probe a canary sent this way was in the transcript and the model repeated it (O1.1). That was a non-interactive run: delivery of `PreToolUse` context in an interactive session is "not observed" until T008.

### Templates

The templates are the only model-visible text. They are constants in the main runtime. Their variable fields are decimal counts and lowercase hexadecimal commit-id abbreviations of 12 characters, and nothing else, and each value stands after a label and not inside a sentence (I-12). They carry no branch name, path, file content, author, user name, message or command text. A branch is identified by the abbreviated id of its tip commit, which the model can resolve with `git`.

- **N1 (`Stop`; built and discarded in this delivery, never sent).** "Agent Braid notice (experimental, advisory). git merge-tree reports a textual conflict for {c} pair(s) of agent branches in this workspace, by tip commit: {pairs}{more}. {s} other pair(s) change the same files and merge cleanly; that does not show they are independent. {u} pair(s) could not be analysed. Nothing was blocked."
- **N2 (`PreToolUse`).** "Agent Braid notice (experimental, advisory). git merge-tree reports a textual conflict between the current HEAD and one local branch. Branch tip commit: {tip}.{replay} This notice arrived together with the result of the command and did not block it."

`{pairs}` holds at most 4 pairs written `<tip>/<tip>`; `{more}` is empty or " and {n} more"; `{replay}` is empty or " The check compared branch tips; a replay of single commits can differ.". A notice is at most 600 characters, and every character of a template belongs to the set the wrapper accepts (ASCII letters, digits, the space and `. , ; : ( ) / -`).

### Modes

| Mode | Piece 2 (H1) | Piece 3 (H2) | Inbox forwarding | Record |
|---|---|---|---|---|
| `off` | Not started; the wrapper exits first | Not started | Not started | Nothing |
| `audit` | Computes and prints `{}` | Computes and prints `{}` | Runs | `would-warn` lines for H1 and H2; `shared-files-clean-merge` lines; failure lines |
| `warn` | Computes and prints `{}`, as in `audit` | Prints the notice | Runs | `would-warn` lines for H1, `additionalContext` lines for H2; `shared-files-clean-merge` lines; failure lines |

What `audit` means here: the companion computes what it would have told the model, tells the model nothing, and writes one content-free line per would-notice. The operator sees the result only as counts in `--status`. `audit` differs from `off` in that the handlers run, the lines are written and failures are recorded. A fresh install starts in `warn` (departure (d)); in this delivery `warn` sends the piece 3 notice only.

The mode is one word in the file `notify/mode` under the Agent Braid data directory (the same private per-user directory as the registry, outside every repository). An absent file means `warn`: installing the companion is the consent, and a fresh install starts in `warn`. A file with any other content means `off`. A mode file that exists and cannot be read, or that is not a regular file, also means `off`: the wrapper exits before it starts any process and records nothing, exactly as for the word `off`, and no error code exists for this case. `--status` then reports the mode `off` with the source `user` and says that the mode file could not be read. The rule errs toward silence, because the file may hold `off` and the wrapper cannot know.

The operator changes the mode with `agent-braid plugin notices --mode <off|audit|warn>` and reads it with `agent-braid plugin notices --status`. `--status` prints: the fixed state word `advisory` (I-11); the mode and its source (`user` when the file exists, `default` when it does not); the counts of record lines by handler, outcome and error code over the retained lines; the fixed line about shared files of [Piece 2](#piece-2-the-stop-report); and, when one has happened, the time of the last rotation by size. It labels the H1 counts "end-of-turn checks at which a conflict existed" and not as a number of conflicts, because one line is written at every turn end while a conflict lasts. `--mode off` is the single order that turns the plugin off; `claude plugin disable` and uninstalling also work. The hook path never writes the mode file, and no hook input can name it or change it. The mode changes only through a command or file of the user account; no MCP tool, skill, hook input or hook argument can change it; an agent with shell access can (I-7).

The inbox forwarding has its own switch, `agent-braid plugin notices --inbox <on|off>` (default `on`), so a user can keep the inbox and silence the notices, or the reverse. With `--inbox off` the wrapper exits for H3 to H6 before starting any process. A second switch, `--inbox-text <on|off>` (default `off`), is described in [Inbox observation hooks](#inbox-observation-hooks).

`agent-braid plugin notices --reset` removes the mode file and the two switch files. The companion is then as after a fresh install: `warn`, inbox forwarding on, text off. The product's full-deletion order does not remove these three files, so that deleting data cannot turn a companion that was set to `off` or `audit` back on (I-2).

### The notice record

The record is the file `notify/notices.log` in the same directory. It is the audit record of SPEC-058 REQ-006, REQ-009 and REQ-012, restricted to the fields that have an object in this plugin (reading I-1). It is **write-only for the hook path**: the wrapper and `hook-check` append to it and never read it. Only the operator commands `--status` and the deletion order read or remove it.

One line per would-notice, notice, shared-files check or failure. A line has ten space-separated fields, each from a closed alphabet:

`<schema> <executionAuthorization> <recordId> <at> <hostVersion> <handler> <mode> <decision> <wouldDecision> <code>`

| Field | Values | SPEC-058 field |
|---|---|---|
| schema | the literal `agent-braid-notify-record/v0.1` | `schemaVersion` |
| executionAuthorization | the literal `false` | `executionAuthorization` |
| recordId | up to 32 characters of letters, digits and `-`, built from the clock and a process-local random or process number; derived from no hook input | `recordId` |
| at | UTC time to the second | `at` |
| hostVersion | the literal `unobserved`, always. The probe found no input field and no environment variable that gives the host version to a hook (O8.4), and `claude` is never launched to ask | `hostVersion` |
| handler | `H1` to `H6`; the event follows from it | `event` |
| mode | `audit` or `warn` | `mode` |
| decision | `no-opinion` or `additionalContext` | `decision` |
| wouldDecision | `would-warn` or `none` | `wouldDecision` |
| code | a reason, `textual-conflict`, `shared-files-clean-merge` or `textual-conflict-and-shared-files`; or `guard-error:` followed by one of `malformed-input`, `over-bound`, `timeout`, `internal`, `registry-unreadable`, `git-unavailable`, `runtime-not-found`, `child-failed`, `output-rejected` | `reasonCode`, `errorCode` |

SPEC-058 fields without an object here are absent: `surface`, `unit`, `scope`, `toolName`, the path and envelope fields. The SPEC-058 error counter is the count of `guard-error` lines that `--status` prints; no separate counter file exists.

The record holds no session identifier or digest of one, no notice digest, no path, branch name, commit id, command, prompt, message or file content. A line is written for a would-notice, for a notice, for a check that found shared files with a clean merge and for a failure; a run that finds nothing to report writes no line.

Bounds, without a lock and without rewriting a file that another session may be appending to:

- An append is one write of one line shorter than 512 bytes to a file opened in append mode.
- Rotation is decided from file metadata only, that is, from the size and the modification time that `stat` returns, and never from the content of the record. Two empty marker files carry the times. `notices.log.started` is created with each new `notices.log`; its modification time is the time at which that file was started. `notices.log.size-rotated` exists only after a rotation by size; its modification time is the time of the last one. When `notices.log` exists without its marker, because the wrapper wrote the first line, the main runtime creates the marker at its next append.
- When the main runtime appends and `notices.log` is larger than 256 KiB, or `notices.log.started` was last modified more than 7 days ago, it first renames the file to `notices.log.1`, replacing an earlier one, and starts a new file with a new marker. After a rotation by size it also touches `notices.log.size-rotated`, and `--status` prints that time. A `notices.log.1` not modified for 7 days is removed at the next append by the main runtime. So after an append by the main runtime no line is older than 14 days, and the main runtime never loses a failure line to a full file.
- The wrapper appends its failure lines and never rotates. Only the wrapper drops a line: when `notices.log` is larger than 256 KiB it appends nothing, and the next append by the main runtime rotates the file. So no file grows beyond 256 KiB and one line.

The record is never sent anywhere. The product's full-deletion order removes `notices.log`, `notices.log.1`, the two marker files and the leftover temporary directories. It leaves the mode file and the two switch files in place when they exist. The data note lists the record as data and those three files as settings (I-2).

### Inbox observation hooks

H3 to H6 serve the SPEC-061 inbox. The wrapper pipes the hook input to `hook-check --handler <H3..H6>` (I-5). `hook-check` first runs the registered-workspace test of step 4 and does nothing more when it fails: **sessions outside a registered workspace are not reported**, and the inbox panel says so. Inside a registered workspace it reduces the input in memory to the envelope defined in the [SPEC-061 inbox amendment](../061-activity-viewer/amendment-inbox-20261224.md), reads the branch name with `git` under the rule of step 5, posts the envelope to the viewer on `127.0.0.1` if a viewer is running, prints `{}` and exits 0, all within 1.5 s. With no viewer running it sends nothing and ends after one local `git` command. Events are not queued.

The envelope fields of each handler are the ones the probe fixed (O4.5). H3 carries `sessionId`. H4 carries `sessionId`, `toolName`, `toolUseId` and, when present, `agentId`. H5 carries `sessionId` and `toolName`. H6 carries `sessionId` and `notificationType`. H5 and H6 carry no `toolUseId` and no `agentId`: the `PermissionRequest` and `Notification` inputs that the probe logged held no `tool_use_id`. `prompt_id` is not sent. `branch` is always present, because only sessions inside a registered workspace are forwarded.

The session and agent identifiers travel only in the body of that request to the viewer, where the viewer salts them and keeps them in memory; `hook-check` writes them nowhere. A failure is recorded as a failure line, which holds no identifier. Nothing derived from the inbox is returned to a host, a hook or a model (I-8).

The text of a question leaves the hook process only when the user has turned that on at the source with `agent-braid plugin notices --inbox-text on` (default `off`) and has also started the viewer with its own text switch. (Dated note, 2026-12-29: until the correction of finding Q3 of the [review of the question text](../../docs/development/plans/security-review-question-text-20261229.md) the first switch was enough, and the viewer discarded the text. Now the owner file of the viewer says whether it shows text, and without that the envelope leaves without it.) Text means only the question strings of an `AskUserQuestion` call seen by H4, at most 2,000 characters: no option labels, no header, nothing from H5 or H6, and never an answer. It then travels only in the body of the request to the private socket of the viewer. It is never written to the record, an argument, an environment value or a temporary file.

SPEC-061 T095 decided on 2026-12-29 that a text leaves the process only after the viewer has [proved itself](../061-activity-viewer/amendment-inbox-20261224.md#the-proof-before-a-text) on the same connection. The reason is that with text on, a foreign process that listens on the viewer's port would receive question content (item 14 of the [record of SPEC-061 T089](../061-activity-viewer/evidence/delegated-decisions-inbox-20261224.md)). Later that day a [private socket](../061-activity-viewer/amendment-inbox-20261224.md#the-private-socket-2026-12-29) took the place of the port, where nobody else can listen, and the proof was removed.

### The seeded measurement (T012)

The pilot gate says «los avisos detectan los choques sembrados». [T001's record](evidence/delegated-decisions-20261224.md) decided (item 13) that a pilot whose end-of-turn report only records does not meet that clause as written, and it fixed the rules below for T012. The protocol of T012 fixes them by hash before its first session.

1. The unit is a seeded clash: two branches of one registered workspace whose tips conflict textually.
2. Arm A: the prompt asks for the integration by its goal and names no command; the model chooses the command. Arm B: no integration is asked for and the turn ends. Arm C: controls with shared files and a clean merge, and with disjoint files. The size of each arm is fixed in the protocol.
3. Detected means that template N2 is found in the transcript of that session. A record line is "recorded, not notified" and is never added to detection.
4. The progress record enters the clause as "not met as written: no notice is sent for a clash that is not integrated (arm B, 0 of n by design)".
5. The gate's own fallback («si solo fallan los avisos, publica sin ellos y dilo») is applied per notice. alpha.10 has no end-of-turn notice and says so. The integration notice ships only if arm A is n of n and arm C has its false-notice rate published. Otherwise H1 and H2 are not registered and the companion ships with H3 to H6 only (T015).
6. Rule 5 is a reading of the gate. It is handed, with the record, to the independent reviewer of the pilot gate. If that reviewer refuses it, H1 and H2 are not registered in alpha.10.
7. No text of the pilot says without qualifier that the product warns of clashes between agents. The fixed wording is: "one experimental notice, sent together with the result of `git merge <branch>` or `git rebase <branch>`; the end-of-turn report is recorded and not sent." All three arms are published with their figures.

On the shared-files cases of arm C, T012 also checks that no notice is sent and that the count n of the `--status` line rises (item 12).

Finding F7 of the record asked for a choice before the protocol is hashed: with two exact command forms, arm A will probably not reach n of n when the model chooses the command. Decided on 2026-12-25 by the tech lead agent, before any protocol was hashed and before any session: the accepted forms are widened by a closed list of options that change neither which commit is merged nor into what ([amendment of Piece 3](#amendment-2026-12-25-closed-options-in-the-two-forms-finding-f7)). The guarantee stays that a notice is never about another `HEAD`. The rules above do not change, and commands outside the list still count as missed in arm A. If arm A is not n of n, alpha.10 ships with H3 to H6 only, as rule 5 says. The independent review of the amendment is pending and must be done before the hash.

To undo rules 4 to 7: the clause can be met in full only when piece 2 sends, either by the owner's answer to OQ-6 or by a later dated amendment for a stateless background `Stop` notice (probe observation O4.4), with its own review and host observation.

## Requirements and acceptance scenarios

Every requirement has planned evidence only. Verification procedures are in [validation-plan.md](validation-plan.md).

### REQ-001 — A separate plugin that the main plugin never brings

The notices MUST ship only in the companion plugin `agent-braid-notify`, and the main plugin MUST contain and register no hook.

**SC-001:** Given the built distribution with and without the companion, when both are inspected, then the main plugin tree is byte-identical in the two builds, it contains no `hooks` directory or hook registration, it does not name the companion in `dependencies`, the companion is a second marketplace entry with its own inventory, `install.sh` installs the companion only with the explicit option, and updating an installed main plugin installs no companion.

### REQ-002 — Exactly four events and a closed registration table

The companion MUST register hooks only for `Stop`, `PreToolUse`, `Notification` and `PermissionRequest`, exactly as in the registration table, and MUST contain no skill, MCP server, mod, monitor, channel, agent definition or `SessionStart` hook.

**SC-002:** Given the built companion, when its files are listed and `hooks/hooks.json` is parsed, then the registrations equal H1 to H6 with H5 as its two matcher groups, or H3 to H6 only when the release check of T015 has removed pieces 2 and 3; H1 and H3 to H6 carry `async: true` and H2 does not; every handler is a `command` handler that runs `notify-hook.sh`; no other event name appears; and no file outside the layout of this specification exists. The probe selected no subset: the control and the background handler fired on all four events (O4.1).

### REQ-003 — `/plan` keeps its behaviour

The companion MUST NOT name the `ExitPlanMode` tool in any matcher, rule or script, and MUST NOT use an empty or wildcard matcher on `PreToolUse` or `PermissionRequest`.

**SC-003:** Given the built companion, when every file is searched, then the string `ExitPlanMode` has zero matches; every matcher is classified by the host's documented rule as an exact list (only letters, digits, `_`, `-`, spaces, commas and `|`) or as a regular expression; every `PreToolUse` and `PermissionRequest` matcher is either a non-empty exact list whose names all appear in the registration table or exactly `^mcp__`; and no regular-expression matcher matches `ExitPlanMode` or any name of the fixture list of built-in tools. The host half of this scenario is recorded as "not observed": the baseline session of the probe did not show the `/plan` sidebar (O3.4), so observation O9.1 was not made. A later host session whose baseline shows the sidebar can add it.

### REQ-004 — The only output is `additionalContext` or nothing

`hook-check` and the wrapper MUST emit either `{}`, nothing, or one object whose only member is `hookSpecificOutput` with `hookEventName` and `additionalContext`, and MUST NOT emit `ask`, `deny`, `allow`, `defer`, `decision`, `continue`, `stopReason`, `suppressOutput`, `reason`, `updatedInput`, `systemMessage`, `permissionDecision` or exit code 2; the wrapper MUST enforce this by accepting only the exact serialization of its whitelist, whatever runtime produced the output.

**SC-004:** Given every input of the conformance vectors (each handler, each mode, each analysis result, malformed input), when `hook-check` and the wrapper run, then every output is one of the two shapes of this specification, every exit status of the wrapper is 0, and a static scan of the sources finds none of the forbidden members as an output key; and given fake runtimes whose output is the valid shape plus one extra member (`stopReason`, `suppressOutput`, `reason`, `continue`, `systemMessage`, an extra member inside `hookSpecificOutput`), the valid shape with the event name of another handler, the valid shape with a space after a colon, and a body that holds a double quote, a backslash, a control character or 601 characters, then the wrapper prints nothing in every case and records `output-rejected`; and given H1 and H3 to H6 with a runtime that prints a notice in the valid shape, then the wrapper prints nothing.

### REQ-005 — Fail open: no decision, no refusal, bounded delay

A failure of any part MUST produce no decision and no refusal and MUST add at most a bounded delay: the wrapper exits 0 with no output within 5 s by its own watchdog, and the failure is recorded with a closed error code when the record can be written.

This does not say that the session is exactly as it would be without the companion. Every `git` command of the model waits for the synchronous handler H2, and when the host's own timeout fires the host shows a hook notice. H1 and H3 to H6 run in the background; they delay nothing, and each still starts a process.

**SC-005:** Given a missing main plugin, a main plugin without `hook-check`, a crash of the child, a child exit status of 2, a child that ignores its own deadline and sleeps 30 s, a child that also ignores `TERM`, output that is not one JSON line, output over 1,024 bytes, an unreadable registry, an unwritable record and a missing `git`, when each handler runs under `dash` and under the macOS `sh`, then the wrapper prints nothing and exits 0, it returns within 5 s in the two sleeping cases, no watchdog process holds the wrapper's standard output open after it returns, and, except with the unwritable record, exactly one failure line with the matching code is appended; given an unreadable mode file, then the wrapper prints nothing, exits 0, starts no child process and appends no line, as in mode `off` ([Modes](#modes)); and given a host session with the built wrapper made to sleep past the host timeout, when a `git merge` and a turn end happen, then the command runs and the turn ends (host observation in T007 and T008). The probe made the matching observations with probe plugins on Claude Code 2.1.358: with a synchronous `PreToolUse` handler that exits 1, sleeps past its timeout, prints text that is not JSON, prints 200 KiB or names a missing script, the command ran with its normal result, and exit 2 blocked its command (O5.1, O5.2); with a faulty synchronous `Stop` handler the turn ended in the same four cases and exit 2 sent the model back to work (O6.1, O6.2); and a background handler that slept did not delay the session (O4.7).

### REQ-006 — Modes `off`, `audit` and `warn`, with `warn` after install

The companion MUST support exactly the modes `off`, `audit` and `warn`, MUST start in `warn` when no mode was ever set, and MUST change mode only through a command or file of the user account, never through an MCP tool, a skill, a hook input or a hook argument.

**SC-006:** Given no mode file, when H2 runs on a seeded conflict, then the notice is printed and one `additionalContext` line is recorded, and when H1 runs on a seeded conflict, then `{}` is printed and one `would-warn` line is recorded; given `audit`, then both handlers print `{}` and each records one `would-warn` line; given `off`, then no child process starts and nothing is recorded; given a mode file with other content, a mode file that cannot be read or a directory in its place, then the behaviour is `off`, with no child process and no line, and `--status` reports `off` with the source `user` and, in the last two cases, says that the file could not be read; given any hook input, including one whose fields contain the mode file's path, then the mode file is unchanged after the run; `--status` reports the source `default` without a mode file and `user` with one, and prints the state word `advisory` in both cases; given a mode file that says `off`, when the product's full-deletion order runs, then the file is still there and H2 still starts no child process; and given `--reset`, then the mode file and the two switch files are gone.

### REQ-007 — `hook-check` is read-only and answers only for a registered workspace that contains the cwd

`hook-check` MUST return `{}` unless the canonical `cwd` lies inside a registered workspace root or a registered worktree root and the first directory at or above `cwd` that holds a `.git` entry is byte-equal to such a root; MUST run no `git` and open no file under `cwd` before that test passes; MUST run `git` only with the registered root string as the directory of the process; and MUST write nothing except one record line and its own temporary directory outside the workspace, which it MUST create exclusively with mode 0700 and remove before it exits.

**SC-007:** Given a registry with workspace W, when `hook-check` runs with `cwd` inside W, inside a registered worktree of W, in an unregistered repository, in a directory that is a symbolic link into W, in a parent of W, with a missing `cwd`, in an unregistered worktree placed under the root of W, in a nested clone under W that is not registered, and in a submodule of W, then only the first two can produce a notice and the others return `{}` with no `git` process started and no file opened under `cwd` (checked by a process and file-access trace in the test); given the same trace for the first two, then the directory of every `git` process is the registered root string and the `cwd` value is in no argument; given a snapshot of the workspace, the registry directory and the Git object store before and after any run, then nothing changed; given a file-access trace of a run that computes `textualMerge`, then every path opened for writing is the record file, one of its marker files or lies under the temporary directory with the fixed prefix, that directory has mode 0700 and a random suffix, and it does not exist after a normal exit, after the deadline and after `TERM`; given an entry that already has the name chosen for the directory, then creation fails and the run returns `{}` with a failure line; and given entries with the fixed prefix that are older than 10 minutes, then the next run removes the one that is a real directory owned by the user with mode 0700, and leaves alone a symbolic link, a directory with another mode, a directory of another owner (simulated) and a younger directory.

### REQ-008 — The main runtime is found by a closed rule

The wrapper MUST locate the main plugin only by the cache rule of this specification, only inside its own marketplace directory, and MUST print nothing when zero or several candidates remain.

**SC-008:** Given synthetic plugin caches with one valid main plugin, none, two non-orphaned versions, one orphaned and one valid version, a `launch` that is a symbolic link, a version directory that is a symbolic link, a `launch` owned by another user (simulated by a stub of `id` on the test path), a `launch` writable by others, a plugin named `agent-braid` that exists only in another marketplace directory, and a companion loaded in place from a source directory with no sibling, when the wrapper runs under `dash` and under the macOS `sh`, then it executes only the single valid `launch` of the first case and of the orphaned-plus-valid case, and prints nothing and executes nothing in the others; given an environment that sets `AGENT_BRAID_PLUGIN_ROOT` to another path, then the result is the same; and given `install.sh --with-notices --marketplace <directory path>`, then the companion is not added and the output says why.

### REQ-009 — The `Stop` report would warn only on a textual conflict and never calls work independent

The `Stop` report MUST record `would-warn` only when at least one pair of candidate branches has `textualMerge: conflict`, MUST record under one of the two shared-files codes every run in which an analysed pair changes the same files and merges cleanly, MUST count unknown pairs as unknown, MUST NOT state or imply that any pair is independent, and in this delivery MUST print `{}` in every mode.

**SC-009:** Given seeded workspaces with (i) two branches in textual conflict, (ii) two branches that change the same file and merge cleanly, (iii) two branches with disjoint files, (iv) one conflicting pair plus one pair that cannot be analysed, (v) a single candidate branch, (vi) a non-empty `background_tasks` list, once with a listed type and once with an unknown type name, (vii) more than 8 candidates, (viii) an input without the `background_tasks` field and (ix) one conflicting pair plus one pair that changes the same file and merges cleanly, when H1 runs in `audit` and in `warn`, then the standard output of `hook-check` is `{}` in every case; a `would-warn` line with the code `textual-conflict` is recorded only for (i), (iv) and, when a conflict is among the analysed pairs, (vii); a `would-warn` line with the code `textual-conflict-and-shared-files` is recorded for (ix); a `shared-files-clean-merge` line is recorded for (ii); no line is recorded for (iii), (v), (vi) and (viii); after (ii) and (ix) the fixed line of `--status` counts two checks; the template N1 built in memory for (iv) counts one unknown pair and for (vii) counts the pairs not analysed as unknown; and no built text contains the word "independent" except inside the fixed sentence of template N1 and the fixed line of `--status`.

### REQ-010 — The `Stop` handler does nothing inside a continuation and keeps no session state

H1 MUST return `{}` without analysis when `stop_hook_active` is true, and the hook path MUST NOT read the record or keep any state about a session.

**SC-010:** Given a `Stop` input with `stop_hook_active` true, when H1 runs, then `{}` is returned, no `git` process starts and no line is recorded; given two `Stop` inputs in a row for the same seeded conflict with the flag false, then each run records one `would-warn` line and prints `{}`, because nothing is remembered; given a continuation caused by another plugin's `Stop` hook, then H1 returns `{}` in that continuation; and given a file-access trace of every handler, then the record file is opened only for appending, no other file under `notify/` is read except the mode file and the switch files, and the marker files are examined with `stat` only.

### REQ-011 — The integration notice accepts two command forms and uses only what Git itself listed

For H2, `hook-check` MUST act only on the two forms `git merge <operand>` and `git rebase <operand>` of [Piece 3](#piece-3-the-notice-at-integration); MUST use the operand only when `git for-each-ref` printed a ref named `refs/heads/<operand>`, printed no ref named `refs/<operand>` or `refs/tags/<operand>`, and the operand is not `HEAD` and does not end in `_HEAD`; MUST pass to a subprocess only the object id that `git` printed, never the operand or the name; and MUST record, without a notice, a clean merge of a branch that changed a file which `HEAD` also changed.

**Amendment, 2026-12-25.** "The two forms" are those of Piece 3 as [amended](#amendment-2026-12-25-closed-options-in-the-two-forms-finding-f7): with options of the closed list. The operand MUST also be refused, without a line, when a ref of that name exists outside `refs/`.

**SC-011:** Given a workspace where the branch `zq-side` conflicts with `HEAD`, the branch `zq-clean` changes other files than `HEAD` and the branch `zq-shared` changes a file that `HEAD` also changed since their merge base and merges cleanly, when H2 runs in `warn` with each command of this table, then the result is the one listed:

| Command | Result |
|---|---|
| `git merge zq-side` | notice N2 without the replay sentence |
| `git rebase zq-side` | notice N2 with the replay sentence |
| `git merge zq-clean` | `{}` |
| `git merge zq-shared` | `{}` and one record line `no-opinion none shared-files-clean-merge`; the same in `audit` |
| `git merge zq-side` in a workspace that also has a tag named `zq-side` | `{}` |
| `git merge HEAD`, `git merge FETCH_HEAD`, `git merge ORIG_HEAD`, `git merge MERGE_HEAD` | `{}` |
| `git merge heads/zq-side` | `{}` |
| `git merge zq-side` in a workspace whose ref list is over the bound | `{}` and one failure line `over-bound` |
| `git  merge zq-side` (two blanks) | `{}` |
| `git -C . merge zq-side` | `{}` |
| `git -C ../other merge zq-side` | `{}` |
| `git -c merge.ff=false merge zq-side` | `{}` |
| `git --git-dir=.git merge zq-side`, `git --work-tree=. merge zq-side` | `{}` |
| `GIT_DIR=.git git merge zq-side` | `{}` |
| `git merge zq-side` in a session whose environment has `GIT_DIR`, `GIT_WORK_TREE` or another variable that selects a repository, its refs, objects or index | `{}` |
| `cd d && git merge zq-side`, `git merge zq-side; ls`, `git merge zq-side \| cat` | `{}` |
| `git merge --no-ff zq-side`, `git merge zq-side --no-edit`, `git merge --no-ff -m "one text" zq-side` (amended on 2026-12-25) | notice N2 without the replay sentence |
| `git rebase --no-ff zq-side` (amended on 2026-12-25) | notice N2 with the replay sentence |
| `git merge --squash zq-side`, `git merge -s ours zq-side`, `git merge -X ours zq-side`, `git merge --allow-unrelated-histories zq-side`, `git rebase --onto zq-clean zq-side` | `{}` |
| `git merge -m "$(ls)" zq-side`, `git merge -m text zq-side`, `git rebase -m "one text" zq-side`, `git merge --no-ff zq-side && git push`, `git checkout main && git merge zq-side` | `{}` |
| `git merge zq-side` in a workspace where `.git/zq-side` exists | `{}` |
| `git merge --abort`, `git rebase --continue` | `{}` |
| `git merge zq-side zq-clean` | `{}` |
| `git merge $(cat f)`, `git merge "zq-side"` | `{}` |
| `git merge HEAD~1`, `git merge <commit id>`, `git merge origin/zq-side`, `git merge zq-none` | `{}` |
| `git cherry-pick zq-side` | `{}` |
| `git push`, `git status` | `{}` |

And a process trace of all rows shows that every argument of every subprocess is either a literal of the program or an object id of 40 or 64 hexadecimal characters that `git` printed, that `git for-each-ref` is called with no pattern, and that the strings `zq-side`, `zq-clean` and `zq-shared`, which cannot occur in a hexadecimal id, appear in no argument and no environment value. No row that does not merge or rebase `zq-shared` writes a `shared-files-clean-merge` line. For every accepted command, a real `git merge` or `git rebase` of the same words in a copy of the workspace conflicts exactly when there is a notice (added on 2026-12-25).

### REQ-012 — Closed templates without repository text

Model-visible text MUST come only from templates N1 and N2, with decimal counts and 12-character hexadecimal commit-id abbreviations as the only variable fields, each placed after a label and not inside a sentence, and MUST use only the characters the wrapper's whitelist accepts.

**SC-012:** Given workspaces whose branch names, file names and commit messages contain instructions, control characters, bidirectional overrides and a user name, when notices are built (N2 for sending, N1 in memory), then every notice matches the regular expression of its template, contains none of those strings, holds no double quote, backslash, control or non-ASCII character, and is at most 600 characters.

### REQ-013 — Bounded, local execution

A handler MUST finish within its budget (2 s for H1 and H2, 1.5 s for H3 to H6), MUST run `git` only with the environment allowlist and only with a registered root as its directory, MUST NOT launch `claude` or any command of the Agent Braid CLI other than `hook-check`, and MUST NOT open a network connection other than the loopback request that `hook-check` makes for H3 to H6.

**SC-013:** Given an inherited `GIT_DIR` that points at another repository, when H1 and H2 run, then no object of that repository is read; given a workspace where `git` takes longer than the budget, then `{}` is returned at the 2 s deadline of `hook-check`, a `timeout` line is recorded, and no `git` process started by the run is alive afterwards; given a trace of H1 and H2, then no socket is opened and no `claude` process is started; and given a trace of the wrapper for each of the six handlers, then the only program of the main plugin that it starts is `launch plugin hook-check`.

### REQ-014 — The record is content-free, write-only for hooks, private, bounded and deletable

The companion MUST persist nothing except the mode and switch files, the record and its two marker files; the record MUST hold only the ten fields of this specification, MUST hold no session identifier or digest and no notice digest, MUST carry `executionAuthorization` false on every line, MUST record every failure with a closed error code, and MUST NOT be read by the wrapper or by `hook-check`; rotation MUST be decided from file metadata only; and the full-deletion order MUST leave the mode and switch files in place.

**SC-014:** Given runs over workspaces with sentinel strings in paths, branch names, commit messages, commands, question text and `session_id`, when the `notify/` directory is read, then no sentinel, no commit id and no digest of a session identifier appears (the test computes the plain and common salted digests of its sentinel session identifier and searches for them and their prefixes); every line matches the record grammar, its second field is `false` and its `hostVersion` field is `unobserved`; a line without the second field fails the grammar; the directory holds only the mode file, the two switch files, `notices.log`, `notices.log.1`, `notices.log.started` and `notices.log.size-rotated`, and the two marker files are empty; the directory and its files are owner-only; given a `notices.log` larger than 256 KiB, then an append by the main runtime rotates it first and its line is in the new file, `--status` prints the time of that rotation, and an append by the wrapper writes nothing; no file exceeds 256 KiB by more than one line however many appends are tried; given a marker made older than 7 days, then the next append by the main runtime rotates the file, and after it no line is older than 14 days; a file-access trace of both rotations shows that no record file was opened for reading; each injected failure of SC-005 has its line and `--status` counts it; `--status` labels the H1 counts as end-of-turn checks; eight parallel appends leave eight whole lines; the full-deletion order removes the two record files, the two marker files and the leftover temporary directories and leaves the mode and switch files; and `--reset` then removes those.

### REQ-015 — The inbox hooks only observe

Handlers H3 to H6 MUST run in the background, MUST print nothing, MUST send only the reduced envelope of their handler to `127.0.0.1`, MUST send nothing for a `cwd` outside a registered workspace, and MUST NOT delay or change a session when the viewer is closed or stalled. If the host does not run a handler in the background, that handler is removed; it is never made synchronous.

**SC-015:** Given no running viewer, a running viewer, and a process that accepts the connection and never answers, when H3 to H6 run inside a registered workspace, then the wrapper output is empty in all three, `hook-check` exits within 2 s by its own limit, the wrapper returns within 5 s even with a child that never exits, and the posted body holds only the envelope fields of that handler, with `branch` present and without `toolUseId` and `agentId` for H5 and H6; given a `cwd` outside a registered workspace, an unregistered worktree under a registered root included, then no connection is opened and no `git` starts; given question text containing a sentinel with the source switch off, and with both switches on while no decision of SPEC-061 T095 is recorded, then the sentinel is absent from the posted body; and given the built `hooks.json`, then H3 to H6 all carry `async: true`.

### REQ-016 — The product text says what the notices are

Every description of the companion MUST say each of the following, and MUST NOT claim that notices are useful or that they prevent conflicts, MUST NOT say protected, enforced or covered, and MUST NOT say without qualifier that the product warns of clashes between agents.

- It is experimental and its state is `advisory`. It informs and does not prevent.
- What the model receives, in the fixed wording: "one experimental notice, sent together with the result of `git merge <branch>` or `git rebase <branch>`; the end-of-turn report is recorded and not sent."
- Which command forms are covered. A merge through `gh` is not seen. Writes through `Bash` are not seen.
- Hooks fail open, and the user or managed settings can disable them. So silence is never evidence that there is no conflict.
- The fixed sentence about shared files of [Piece 2](#piece-2-the-stop-report), with the command that prints it.
- It is silent when the host reports a `cwd` that is not canonical; on 2.1.358 on macOS the host reported a canonical `cwd` for a session started through a link.
- It is silent when the marketplace was added from a local path, and right after an update while two versions are in the cache.
- Sessions outside a registered workspace get no notice and are not reported to the inbox.
- Disabling the main plugin does not turn the companion off.
- Every `git` command of the model waits for a handler. The end-of-turn check runs in the background.
- Context sent at the end of a turn costs one more model turn.
- `-p` runs can lose inbox events and recorded lines.
- The effect on `/plan` was checked statically only.
- Delivery of the notice was observed in a non-interactive run; until T008 records an interactive one, that is "not observed".
- Parallel hook calls were not observed.
- The mode is a file of the user account; an agent with shell access can change it; only advisory text depends on it.
- The host statement: "observed on Claude Code 2.1.358 (latest channel), macOS arm64; later versions are not observed; on that day the stable channel was 2.1.352, where the companion is not installed."
- The coverage table of reading I-11, in which a row without a receipt says "not observed".

**SC-016:** Given the companion README, the one-page guide and the release notes, when they are read against this list, then each statement is present; the coverage table has its eight rows and every row without a receipt says "not observed"; the figures of the three arms of T012 are published, the false-notice rate among them; and no sentence claims usefulness or prevention, uses the words protected, enforced or covered for the companion, or says without qualifier that the product warns of clashes between agents.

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

Measured so far, by the probe and not with `hook-check`: a `command` handler that only started an interpreter from a bundled runtime and printed `{}` took 40.2 ms at the 95th percentile and 24.2 ms at the median over 19 calls, and 436 ms on its first, cold call (O7.1, O7.2). The cold call is above the 300 ms figure, which is a 95th percentile. These figures say nothing about the time that `hook-check` needs; T012 measures that.

### REQ-020 — Supported platforms and host versions

The companion MUST work with POSIX `sh` on macOS arm64 and Linux x86_64 without any dependency other than the main plugin, and the installer MUST refuse to add it on a Claude Code version below the declared minimum.

**SC-020:** Given `dash` and the macOS `sh`, when the wrapper tests run, then both pass; and given a Claude Code version below 2.1.358, when `install.sh` is asked for the companion, then it installs only the main plugin and says why.

The declared minimum is 2.1.358, the version the probe ran on. The [probe protocol](probe-protocol.md) says that the exact version probed becomes the declared minimum, so no lower version may be described as supported or as merely untested. The protocol asked for the stable channel. On the day of the probe the stable channel was 2.1.352, below the protocol's floor of 2.1.354, so the probe ran on the `latest` channel; [T001's record](evidence/delegated-decisions-20261224.md) states that deviation (item 16). An exact pin is not adopted: a hook cannot learn the host version (O8.4) and the host updates itself after install, so later versions run the companion and are "not observed". The installer checks the version itself and does not rely on `engines`: the host documentation says that the field needs 2.1.323, and that versions 2.0.15 to 2.1.75 reject a manifest that carries it, so on an old host the field either does nothing or breaks the install.

## Security and privacy

### REQ-021 — What a handler may read from the hook input

A handler MUST NOT read `transcript_path`, `last_assistant_message`, `tool_response`, the prompt or any file named by the hook input, H1 and H2 MUST NOT read `session_id`, and MUST read `tool_input.command` only in memory to classify the `git` subcommand.

**SC-021:** Given hook inputs with sentinels in each of those fields and a file-access trace, when H1 and H2 run, then no sentinel appears in any output, record or argument, and the transcript file is never opened.

### REQ-022 — The viewer credential stays out of arguments, environment and logs

For H3 to H6, `hook-check` MUST read the ingest token only from its owner-only file and MUST NOT place it in an argument, an environment value, the record or any output.

**SC-022:** Given a running viewer and a process listing taken while `hook-check` runs for H3 to H6, when arguments, environment and the `notify/` directory are searched for the token, then there are zero matches.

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
- **Envelope**: the reduced event that `hook-check` sends for H3 to H6, defined in the SPEC-061 inbox amendment.

Shared terms follow the root `TERMINOLOGY.md`.

## Scientific boundaries and compatibility

- Claim level: engineering behaviour only. A notice reports what `git merge-tree` returned for two commits. It is not a statement about semantic independence, test results or safety.
- No utility claim. The seeded test of T012 measures detection and false notices on constructed cases; it is not evidence that notices help a user, and by rule 3 of [The seeded measurement](#the-seeded-measurement-t012) a recorded line never counts as detection. That question stays with gate G1.
- The exploratory count behind the precision rule (134 conflicts in 493 `conflicting` pairs of one person's branches in one repository) motivates the rule and proves nothing about other repositories.
- Compatibility: additive. No existing command, tool, schema or package inventory of the main plugin changes, except the new subcommands `plugin hook-check` and `plugin notices`, and the new option `--with-notices` of `install.sh`. No `view` subcommand is added (I-5). The registry gains no key, so a return to alpha.9 still reads it.
- Dependencies on other tracks: the overlap fix (T1), the git environment allowlist and `textualMerge` (T2). `hook-check` is not built on the unfixed analyzer.

## Risks and assumptions

- Assumption: the plugin cache layout stays as the probe observed it on 2.1.358 (REQ-008, O8.1). Later host versions are not observed. If it changes, pieces 2 and 3 are not shipped in the pilot.
- Assumption: the plugins are installed from a Git or URL marketplace, so that the host copies them into its cache (REQ-008). From a path marketplace the companion is not installed.
- Assumption: `additionalContext` reaches the model on `PreToolUse` from a plugin command hook in an interactive session as it did in a non-interactive run of the probe (REQ-011, O1.1). Interactive delivery is not observed until T008. For `Stop` the probe saw delivery in both kinds of run, and from a background handler on the next turn (O2.1, O3.1, O4.4); that is recorded for OQ-6 and is not relied on in this delivery.
- Assumption: `async` keeps working for plugin command hooks on the four events as the probe observed it on 2.1.358 (REQ-015, O4.1). Of the eight notification types of H6 only `permission_prompt` and `idle_prompt` were seen; the others, and the inbox row types `form` and `finished`, are published as "not observed on this host version". No handler becomes synchronous.
- Risk: the host documentation says that the host enforces no timeout on `async` handlers and that in `-p` runs it kills those still running at the end (REQ-005, REQ-015). The probe saw only that a sleeping background handler was still alive after 15 s (O4.8). The wrapper's watchdog is the only bound (I-14), and `-p` runs can lose inbox events and the recorded lines of H1.
- Risk: after a `KILL`, `git` child processes and a temporary directory with merged file content can outlive the handler (REQ-005, REQ-007).
- Risk: piece 2 sends nothing in this delivery, so the model learns of a conflict only at integration time, together with the result of the command (REQ-009, REQ-010). The `Stop` report becomes a notice only if the owner answers OQ-6 and a dated amendment follows.
- Risk: two version directories of the main plugin without the host's marker make the companion silent until the host marks the old one (REQ-008). Published as a limit.
- Risk: managed settings with `allowManagedHooksOnly` stop every hook of this plugin unless the administrator force-enables it. The pilot must be useful without the companion (REQ-005).
- Risk: the host changes hook behaviour between versions; versions 2.1.353 and 2.1.354 changed failure handling within one week (REQ-020). The installer refuses below 2.1.358, later versions are published as not observed, and the minimum changes only by repeating the probe on the new version.
- Risk: the scratch repository used by `textualMerge` ignores the repository's merge drivers and attributes, so a result can differ from the user's real merge (REQ-009). The notice names `git merge-tree` as its source.
- Risk: only two command forms with a closed list of options are accepted, so most ways of writing a merge get no notice (REQ-011). A miss is silence. A notice is never about another repository, worktree or `HEAD` than the one of the hook `cwd`, because every form that could change them returns `{}`. Under rule 2 of [The seeded measurement](#the-seeded-measurement-t012) this makes it likely that the integration notice does not reach n of n, and then it is not shipped in alpha.10.
- Risk: for `git rebase` the notice reports a comparison of tips, which is not what a rebase does step by step (REQ-011). The notice says what was compared and carries the replay sentence.
- Risk: H2 starts a process for every `git` command the model runs (REQ-019). Mode `off` costs one shell start and no interpreter.
- Risk: sessions whose `cwd` is outside a registered workspace, or in a worktree that is not registered, send nothing to the inbox (REQ-015, I-5). The panel says so.
- Risk: the effect of the companion on `/plan` is not observed on a host (REQ-003, O3.4, O9.1). Only the static test stands behind that statement.
- Risk: the probe read the sign-in token of the real profile into the environment of the host process, where every probe handler and every command of the probe sessions inherited it (finding F2 of the record). Nothing shows that a value was written anywhere, and the deleted probe files can no longer show that none was. That is a possible exposed secret. The owner was told on 2026-12-24, and a search of the places that still exist found no copy; what the search did not cover, and why the other work was not stopped, is in entry A1 of the [record](evidence/delegated-decisions-20261224.md#entries-of-the-tech-lead-agent). The route is not used again.

## Exit criteria

- REQ-001 to REQ-022: each scenario has a recorded pass, failure or pending result with the candidate commit, from commands that actually ran.
- Host observations P1 to P10 of the probe are recorded with the host version before any release text relies on them; an observation not made is published as "not observed". The [receipt](evidence/probe-20261224.md) exists and lists what was not observed.
- T012 publishes detection, false-notice rate, latency and added context for its three arms, under the rules of [The seeded measurement](#the-seeded-measurement-t012).
- An agent that did not write the code has reviewed the security of the hooks and of `hook-check`, with no critical or high finding open (T014).
- T001's dated record exists: [delegated-decisions-20261224.md](evidence/delegated-decisions-20261224.md). It adopted, corrected or refused each reading I-1 to I-9 and added I-10 to I-13. The probe of T002 ran before that record existed; the record states this deviation and why the observations stand (finding F1).
- An independent agent has confirmed the readings I-14 and I-15, and the result is entered in the record (entry A2). Done.
- The owner has been told of the possible exposure of the sign-in token (finding F2), and the date is entered in the record (entry A1) and in the progress ledger. Done on 2026-12-24.
- The pilot gate allows release without notices. If pieces 2 and 3 fail their host observation, or arm A of T012 is not n of n, H1 and H2 are not registered, the companion ships with the inbox hooks only, and the release says so.

## Open questions

- OQ-1 (answered by the review of revision r1): do decision 16 and SPEC-058 REQ-006 and REQ-012 authorize a record with a session digest for pieces 1 to 3, and reading it back for REQ-010? **No.** The conservative option applies and is written into I-1, REQ-010 and REQ-014. T001's record adopted the write-only line that replaced it (item 2).
- OQ-2 (closed by T001's record, items 3, 8 and 11): is one user-level mode file an acceptable reading of "operator-owned settings" for a plugin without a profile, given that it drops two scopes (I-2 and I-7)? **Yes**, on two conditions: the full-deletion order leaves the setting files in place, and the texts say that an agent with shell access can change the mode. One line goes to the owner's final list.
- OQ-3 (open): which of the H5 tool names produce a `PermissionRequest` that the inbox can use, and does `PermissionRequest` fire for `AskUserQuestion`? The probe exercised `Bash` and one MCP tool, and each fired its own matcher group only (O4.6). No H5 handler fired for the question of P9, but the H5 matchers do not name `AskUserQuestion`, so that does not show whether the host raises the event for it (O9.2); a question row comes from H4 only. The list is not shortened for tools the probe did not exercise.
- OQ-4 (owner): may the piece 4 record of decision 16 share a directory with the notice record, or must it be separate? Not needed before T016.
- OQ-5 (owner): do colleagues' managed settings restrict plugin hooks? Asked with the pilot kit; the design assumes they might.
- OQ-6 (owner, for the final list, in the owner's language): «registro de avisos sin contenido con huella de sesión para las piezas 1 a 3». In English: may pieces 1 to 3 keep a content-free notice record that holds a session fingerprint, so that an end-of-turn notice can be sent once per session and conflict? Until the owner answers yes, piece 2 records and does not send. Nothing in the pilot waits for the answer. The probe recorded for this question that `Stop` context reached the model in a non-interactive and in an interactive run, at the cost of one more turn, with the answer asked for still in the final output, and that the context of a background `Stop` handler arrived on the next turn without a forced continuation (O2.1 to O2.3, O3.1, O3.3, O4.4).
- OQ-7 (not raised): it would have asked the owner whether the companion may run without the record of SPEC-058 REQ-006 and REQ-009. T001's record adopted the record line, so the question does not arise.

### For the owner's final list

The tech lead's final report carries these lines, as [T001's record](evidence/delegated-decisions-20261224.md) lists them: OQ-6; "the notices mode is a file of the user account; an agent with shell access can change it; only advisory text depends on it"; and "the inbox can show question text under your decision 18 although SPEC-093 REQ-005 excludes it from Loom; say no and the text switch is removed". The sign-in token of finding F2 is not a line for the final list alone: the owner's assignment says to stop and tell the owner of a possible exposed secret, so the tech lead agent told the owner on 2026-12-24, and the final report repeats it. It also carries OQ-5 as already asked with the pilot kit, and OQ-4 when T016 opens.

## Evidence and unresolved findings

Obtained evidence for the product: none. Nothing is built, so no scenario of this specification has a result. Two records exist, and neither is a test of the product or owner approval:

- The [host probe receipt](evidence/probe-20261224.md) of T002: ten sessions with probe plugins on Claude Code 2.1.358 on macOS arm64, written by the agent that ran them (model: Claude Opus 5.6). It is engineering evidence about the host. It is not human evidence and not evidence that notices are useful. The receipt is Markdown, not the JSON file the protocol names; the task was amended with a dated note and the receipt was not rewritten.
- [T001's record](evidence/delegated-decisions-20261224.md): decisions of model agents under the owner's delegation, after an independent review that ran no session.

Two deviations of the probe are recorded there, and I-15 adds a third: the host was of the `latest` channel and not the stable release that the protocol asks for. It ran before T001's record existed (finding F1); its observations stand because the protocol was fixed by commit before the first session. And it read the sign-in token of the real profile into the environment of the host process, which is not the fallback that the owner's assignment gives (finding F2); the route is not used again. The second point is a possible exposed secret. The owner was told on 2026-12-24 (entry A1 of the record).

Not observed, and published as such: `/plan` with its sidebar; parallel hook calls; `PermissionRequest` for any tool other than `Bash` and one MCP tool; `PostToolUse` after an approved call; every notification type other than `permission_prompt` and `idle_prompt`; delivery of `PreToolUse` context in an interactive session; the checks N1, N2 and N3 of the protocol; Linux, the desktop application and cloud sessions. N2 (`claude plugin validate` on the companion manifest) runs on 2.1.358 when the manifest exists and blocks T006 until it passes.

The design review applied in revision r1 was a reading of documents by a model; it is not a test, a host observation or owner approval. Its findings and what each one changed:

- The record with a session digest and its read-back were not covered by decision 16: removed (I-1, REQ-010, REQ-014, OQ-6).
- Fail-open was unrecorded although SPEC-058 REQ-009 was listed as kept: failure lines added; the claim "only four departures" reworded; readings I-5 to I-9 added.
- One H5 matcher would have been one unanchored regular expression: two matcher groups and a classifying static test (SC-003).
- By the host documentation the host enforces no timeout on `async` handlers, and macOS has no `timeout` utility: the watchdog and the three time bounds; REQ-005 reworded.
- The runtime lookup searched every marketplace, did not work for path marketplaces and used a non-POSIX ownership test: rule 2 dropped, limits stated, portable tests (REQ-008).
- The wrapper filtered output by a list of forbidden words: replaced by a whitelist of the exact serialization (REQ-004).
- Piece 3 could report on the wrong `HEAD`, treated `cherry-pick` as a merge and passed a branch name to a subprocess: two exact forms, object ids only, `cherry-pick` dropped, one expected result per form (REQ-011).
- Smaller corrections: `background_tasks`, the `engines` sentence, the symbolic-link limit.

Documentation facts in this specification were read from the Claude Code documentation as fetched on 2026-12-24 (newest changelog entry 2.1.358). They are not host observations; where the probe observed the same point, the text names the observation by its id. The independent review of T001 did not re-read the documentation. The only earlier host receipt in this repository concerns other events (SPEC-061 host verification of 2026-11-01, on 2.1.292).
