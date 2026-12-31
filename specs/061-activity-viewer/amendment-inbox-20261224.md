# SPEC-061 amendment: pending-attention inbox (2026-12-24)

**Status:** draft amendment. The viewer side is implemented and tested with synthetic envelopes ([Implementation notes](#implementation-notes-viewer-side-2026-12-24)). The forwarding module of the sender exists and is tested against a local viewer ([notes](#implementation-notes-sender-side-2026-12-24)); `hook-check` calls it for H3 to H6 since 2026-12-25 (SPEC-094 T010). No release has the companion that starts it, and nothing here was observed on a host. It adds REQ-037 to REQ-046, SC-037 to SC-047 and tasks T089 to T096 to SPEC-061. It renumbers nothing. Earlier approvals and snapshots of SPEC-061 do not cover it. It was drafted and corrected by Claude Fable 5.2 agents and decided by the tech lead agent (model: Claude Opus 5.6) under the owner's delegation of 2026-12-24; the owner's own decision is quoted below. Human review: pending.

**Revision r1 (2026-12-24).** That text applied the findings of a design review by a second Claude Fable 5.2 agent that did not write the first draft: the browser side of "memory only" (REQ-040, SC-040), the read cookie, the narrower SPEC-093 note, what `async` hooks do and do not guarantee (REQ-042), and the two matcher groups of H5. That review was not the record of T089.

**Revision r2 (2026-12-24).** This text applies the [record of T089](evidence/delegated-decisions-inbox-20261224.md) and what the [host probe receipt](../094-companion-notices/evidence/probe-20261224.md) of SPEC-094 selects. Three things changed. The sender is `hook-check` and no `view` subcommand is added, so only sessions inside a registered workspace report. The envelope fields and the proof table are the ones the probe fixed, and a turn end is no longer proof. Question text stays allowed as an owner-authorized exception, recorded in a dated note that does not edit SPEC-093, and it waits for the security review of T095. The record is a decision of model agents under the owner's delegation, not owner approval.

**Revision r3 (2026-12-24).** A second independent review of the corrected text found a contradiction and two sentences that said more than the probe receipt. Without the viewer's own hooks the viewer cannot know that a session ended, so the panel no longer says that such rows leave when the session ends. The sentence about a denial or an interrupt now says what was observed, once, on one host version, among six events. And what the host does with a background hook that runs too long is given as a documentation fact, apart from the one thing the probe saw. The [record of T089](evidence/delegated-decisions-inbox-20261224.md) lists these corrections.

This file is the amendment. The edits it requires in `spec.md`, `tasks.md`, `validation-plan.md`, `assurance.json` and the contracts are made by the implementing pull request (T093), not here. The one exception is a dated pointer to this file in `spec.md`, added on 2026-12-24; it changes no requirement.

**Note of 2026-12-29.** The [security review of the inbox](../../docs/development/plans/security-review-inbox-20261229.md) decided the case of the stale owner file: question text travels only after the viewer has proved itself ([The proof before a text](#the-proof-before-a-text)). Later the same day a private socket took the place of the port and of that proof ([The private socket](#the-private-socket-2026-12-29)). The source switch and the sender of T092 are built. No release has them, and no host session ran.

## Authority

Owner decision 18 of 2026-12-24, in the owner's words:

> **Bandeja de entregas en Loom.** Quiero un panel que avise de las preguntas, mensajes, decisiones y aprobaciones que los agentes tienen pendientes (T11). Autorizo la enmienda de SPEC-061 para que el visor reciba esos eventos solo como observador, y mostrar el texto de la pregunta únicamente en memoria y si el usuario lo activa. Primera versión: avisar, no contestar. Ni Loom ni el plugin complementario conceden permisos.

Other authorities: ADR 0032, amended for this by the [ADR 0051](../../docs/adr/0051-inbox-observer.md) (status Proposed); SPEC-094, whose companion plugin carries the observation hooks; owner decision 16 of the same date, which limits that plugin to the events `Stop`, `PreToolUse`, `Notification` and `PermissionRequest`.

## Why

With several sessions open, the time lost most often is an agent that waits for an answer nobody has seen. Loom shows "waiting" only when one unit of work depends on another. It cannot show that an agent waits for a person: REQ-005 refuses `PreToolUse`, `PermissionRequest`, `UserPromptSubmit` and `Stop` on purpose and drops question text.

## What changes and what does not

- **Unchanged:** the route `/hook/claude` still accepts only the five observational events and still refuses the decision events. The Loom event contract, `/events`, `/snapshot`, replay, recording and export are unchanged. The viewer still takes no part in a host decision and still has no control with an effect.
- **New:** a second ingest route, `/hook/pending`, receives a small **envelope** that `hook-check`, the read-only hook command of the main plugin (SPEC-094), derives from a hook input. The host never reads a response from the viewer: for these events `hook-check` runs from a background hook, discards the response, and its own output is not passed on. This is the sense in which the viewer receives these events "solo como observador".
- **New:** an in-memory inbox, a read route `/pending`, and an inbox panel on the page.
- **New, optional:** the text of a question, in memory only, when the user has turned it on in two places. This is an exception to SPEC-093 REQ-005 that the owner authorized in decision 18; see [Question text](#question-text).
- **First version:** it notifies. It does not answer, approve or deny, and no later version may grant a permission.

REQ-005 keeps its text. It gains one sentence, added by T093: "The pending-attention inbox (amendment of 2026-12-24) receives reduced envelopes on its own route under REQ-037 to REQ-046; this requirement still governs `/hook/claude`."

## Design

### Sender

The sender is `agent-braid plugin hook-check --handler <H3|H4|H5|H6>`, the hook command of SPEC-094. The companion of SPEC-094 runs it with the hook input on standard input. There is no `agent-braid view forward-pending` command and no new `view` subcommand: the [record of SPEC-094 T001](../094-companion-notices/evidence/delegated-decisions-20261224.md) refused a second command launched from a hook, because owner decision 16 (b) names one (item 6). The code that builds and posts the envelope may be its own module, which `hook-check` calls. In this text "the sender" means that path of `hook-check`.

1. It reads at most 1 MiB and parses it. On any error it prints `{}` and exits 0.
2. It runs the registered-workspace test of `hook-check` (SPEC-094, step 4). When the hook `cwd` is not inside a registered workspace or a registered worktree, it does nothing more. **Sessions outside a registered workspace are not reported.**
3. It builds the envelope from the closed field list below and drops everything else in memory.
4. It looks in the viewer runtime directory for files named `view-owner-<port>` that a running viewer holds locked. With none, or more than one, it stops. A file without that lock does not count ([The owner file and its lock](#the-owner-file-and-its-lock)).
5. It reads the ingest token from its owner-only file, connects to the private socket of that viewer (2026-12-29; before, to its port), looks at the lock again and only then posts the envelope to `/hook/pending`, with a total time limit of 1.5 s.
6. It prints `{}` and exits 0 in every case. It never retries and never queues. The companion's wrapper prints nothing for these handlers.

The sender is the only new code that opens a connection. It opens none to the network: [The private socket](#the-private-socket-2026-12-29).

The sender holds its own time limit, because nothing else is known to: the host documentation says the host enforces no timeout on an `async` hook once it runs in the background. The probe saw only that a sleeping background handler was still alive after 15 s (O4.8). The companion's wrapper adds a watchdog as a second bound (SPEC-094, The wrapper). The documentation also says that in a `-p` run `async` hooks still running at the end are killed, so a non-interactive run can lose events, the `Stop` event above all. A failure of the sender is recorded by the companion as a content-free failure line (SPEC-094 REQ-014) that holds no identifier.

To undo: if the owner names a second command that a hook may launch, a dated amendment restores a separate forwarder and forwarding from any directory. The envelope and the routes do not change either way.

### Envelope

| Field | Value | Note |
|---|---|---|
| `v` | `1` | Envelope version |
| `handler` | `H3` to `H6` | Literal from the companion. Both matcher groups of H5 (exact tool names, and MCP tools) send `H5` |
| `event` | `Stop`, `PreToolUse`, `PermissionRequest`, `Notification` | |
| `notificationType` | one of the eight types the companion registers | H6 only |
| `toolName` | at most 128 characters, letters, digits, `_`, `.`, `-` | H4 and H5 |
| `sessionId` | host identifier | All four handlers. Salted by the viewer on arrival, with the same per-instance key and input form as on `/hook/claude`, so that an event received there can match a row |
| `toolUseId` | host identifier | H4 only. Salted in the same way |
| `agentId` | host identifier | H4 only, and only when the input has it. Salted in the same way |
| `branch` | at most 256 characters, free-text rule | Always present, because only a `cwd` inside a registered workspace is forwarded; read with `git` under the same rule as the rest of `hook-check` in SPEC-094 |
| `text` | at most 2,000 characters, free-text rule | H4 only, and only with both switches on. Only the question strings of the `AskUserQuestion` call: no option labels, no header, never an answer |

The envelope never carries `cwd`, a path, `tool_input`, `tool_response`, a prompt, a message, `transcript_path`, the notification message or title, or a timestamp. Waiting time is measured by the viewer from the moment it receives the envelope.

The fields of each handler are what the probe fixed (O4.5). H3 carries `sessionId`. H4 carries `sessionId`, `toolName`, `toolUseId` and `agentId` when present. H5 carries `sessionId` and `toolName`. H6 carries `sessionId` and `notificationType`. The `PermissionRequest` and `Notification` inputs that the probe logged held no `tool_use_id`, so H5 and H6 carry no `toolUseId` and no `agentId`. `prompt_id` is not added.

### Rows

One row per pending matter. A row shows its type, the tool name where there is one, a session label, the branch where known, the waiting time and where to answer ("in the Claude Code session on branch …"). Rows are ordered oldest first. The page title carries the number of rows in state `pending` and nothing else from a row; rows in state `unconfirmed` are not in that number and are counted separately in the panel. A system notification is offered behind a button the user must press, because the browser asks for permission. A system notification says only that an agent waits and, at most, the row type and the count: never question text, a tool name or a branch name, because the operating system stores notifications on disk.

The session label is "Session" plus the short salted identifier, with the branch when known. No host field gives a readable session name on these events, and the panel says so.

| Row type | Opens on |
|---|---|
| `question` | H4: `PreToolUse` for `AskUserQuestion` |
| `approval` | H5: `PermissionRequest` |
| `attention` (approval or plan) | H6 `permission_prompt`, only when that session has no `approval`, `question` or `attention` row in state `pending` (implementation note 8) |
| `form` | H6 `elicitation_dialog`, `elicitation_url_dialog` |
| `idle` | H6 `idle_prompt`, `agent_needs_input` |
| `turn-ended` | H3: `Stop` of the main agent; one per session |
| `finished` | H6 `agent_completed` |

A plan that waits for a decision appears as `attention`. The companion does not hook the plan-exit tool, because naming it in a plugin matcher changes how `/plan` behaves (SPEC-094 REQ-003). The panel does not guess whether an `attention` row is a plan or an approval.

On Claude Code 2.1.358 the probe saw two notification types, `permission_prompt` and `idle_prompt`, and no elicitation. The eight types stay registered, because the protocol's rule for background handlers is per event. The row types `form` and `finished`, and the notification types that were not seen, are shown and published as "not observed on this host version".

Because `permission_prompt` follows each request by about 6 s, a `permission_prompt` or `idle_prompt` of the same session never changes the state of an open `question`, `approval`, `attention` or `form` row.

### Row lifecycle

States: `pending`, `unconfirmed`, and removed. No row is ever shown as "answered".

| Row type | Proof that removes it | Becomes `unconfirmed` when |
|---|---|---|
| `question` | `PostToolUse` with an equal salted tool-use identifier, or `SessionEnd` of the session; both reach the viewer only if the user has also set up the existing viewer hooks | An H3 envelope (turn end) of that session arrives, or another H4 envelope from the same session and agent |
| `approval`, `attention`, `form` | `SessionEnd` of the session only, if the user has set up the existing viewer hooks | An H3 envelope (turn end) of that session arrives |
| `idle`, `turn-ended`, `finished` | Any later event from that session that is not a subagent's (2026-12-31) | Never |

**Changed on 2026-12-31, before any host session of SC-047.** An event that carries an agent identifier is a subagent's: `SubagentStart`, `SubagentStop`, a `PostToolUse` inside a subagent, or the H4 envelope of a subagent's question. It says nothing about the main agent, so it removes no `idle`, `turn-ended` or `finished` row. An independent review found that the stop of an agent that the host runs for itself after a turn, such as the one for prompt suggestions, removed the `turn-ended` row. This was not observed on a host. H5 and H6 carry no agent identifier, so their envelopes still count as later events. A `PostToolUse` with the tool-use identifier of a subagent's question still removes that row. The price: when a new turn starts with a long foreground subagent, the `turn-ended` row of the turn before stays until an event of the main agent comes.

A `PreToolUse` for another call of the same agent is not proof, because calls can run in parallel. Age alone changes nothing: a question nobody answered stays `pending` and rises to the top. Unconfirmed rows stay visible, marked "not confirmed: the viewer saw later activity but no proof". The inbox holds at most 256 rows; beyond that it keeps the oldest and shows how many it could not hold.

The proof events are the ones that probe session P9 of SPEC-094 saw (O9.3): `PostToolUse` after an answer to a question, and `SessionEnd`. The protocol's rule is that an event not seen is removed from the proof table and leaves the row `unconfirmed`. Not seen, and therefore not proof: `PostToolUse` after an approved call, the elicitation events, and any event after a denial or after an interrupt. `Stop` is not proof for any matter row: it did not fire in P9 after the denial and the interrupt, and its firing in P4 selected nothing under the protocol. It would also be unsafe as proof, because an approval envelope carries no agent identifier and a turn end of the main session cannot be tied to one approval. So an H3 envelope turns the open `question`, `approval`, `attention` and `form` rows of its session to `unconfirmed`, and it still opens the `turn-ended` row.

That the tool-use identifier in the `PreToolUse` of a question equals the one in its `PostToolUse` was not observed: the probe logged field names, not values. If they differ, the row stays in place.

Without the viewer's own hooks no `PostToolUse` and no `SessionEnd` reaches the viewer, so the viewer cannot know that such a session ended. Its `question`, `approval`, `attention` and `form` rows can then only become `unconfirmed`, and they leave only when the viewer restarts.

### Saying what the panel cannot see

- No session has ever reported on the inbox route: "No session has reported to this inbox. This does not mean that nothing is pending."
- A session is known from other viewer events but has never reported on the inbox route: "No inbox connection with this session." This is what a user sees when plugin hooks are blocked by managed settings or the companion is not installed.
- After a viewer restart: "The inbox started when this viewer started. Earlier events are not known."
- Always visible: "Sessions outside a registered workspace are not reported."
- Always visible: "Without the viewer's own hooks, a question, approval, attention or form row can only become not confirmed, and it leaves only when the viewer restarts. With those hooks it also leaves when the session ends."
- Always visible: "Observed once, on Claude Code 2.1.358: after one denial and after one interrupt, none of Stop, PreToolUse, PermissionRequest, Notification, PostToolUse or SessionEnd was seen." The six events are the ones the probe plugin of session P9 registered, with the matchers of the companion; the probe looked at no other event (O9.3).
- Always visible, observed on Claude Code 2.1.358 in a terminal: the approval notification arrived 6.0 s after the request and the idle notification 60.1 s after the end of the turn; an approved command can look pending until the viewer sees proof.
- Always visible, marked "from the documentation, not observed": `agent_completed` arrives only with the agents view open; `agent_needs_input` also arrives without it, for a teammate's setup question and for an auto-mode notice, so an `idle` row of that kind does not always mean that an agent waits for an answer.
- Always visible: sessions run with `-p` can end before their events are sent, so the inbox can miss them.
- A row type that the probe did not see on the probed host version (`form` and `finished` on 2.1.358) is listed as "not observed on this host version", never as zero rows. The same holds for a row type whose hook a later host version does not run in the background.
- Codex and OpenCode: "not reported by this host", never a zero.

### Question text

Off by default. It is shown only when both are on: the source switch of the companion (`agent-braid plugin notices --inbox-text on`) and the viewer flag `serve --inbox-text`. With either off, it never leaves the hook process (since 2026-12-29 the sender reads the switch of the viewer in its owner file), and a viewer without its switch discards any text that arrives.

Text means only the question strings of an `AskUserQuestion` call seen by H4, at most 2,000 characters. It holds no option labels, no header, nothing from H5 or H6, and never an answer.

T095 decided on 2026-12-29 what happens before a text travels: the viewer proves itself first ([The proof before a text](#the-proof-before-a-text)). Without that, a foreign process that has the port of a viewer that has just ended could receive question content. Since the change to [the private socket](#the-private-socket-2026-12-29) no text goes to a port, so there is nothing to prove, and a relay from a container has nothing to pass on.

When on, the text lives only in the inbox object in process memory, is returned only by `GET /pending` to a client with the read cookie and the view key, and is destroyed with its row or earlier ([corrections of 2026-12-29](#corrections-after-the-review-of-the-question-text-2026-12-29)). It is never part of a Loom event, `/events`, `/snapshot`, a recording, a replay, an export, telemetry, a log line or standard output. Answers are never read.

Said plainly: with both switches on, every tab that opened the viewer with its link can read the question text (until 2026-12-29 the Loom read cookie alone was enough). SPEC-093 REQ-005 rejects a Loom read credential at every interactive endpoint, so this is weaker than REQ-005. It is the exception the owner authorized in decision 18. The specification file of SPEC-093 is not edited, because decision 18 authorizes the amendment of SPEC-061 and no other; the exception is recorded in a separate [dated note](../093-switchboard-pilot/req005-inbox-exception-note-20261224.md) in the SPEC-093 folder, limited to this inbox.

"Memory only" also binds the browser:

- Every `GET /pending` response carries `Cache-Control: no-store`.
- The page keeps inbox data only in script memory. It uses no `localStorage`, `sessionStorage`, IndexedDB, Cache API, service worker or cookie for it.
- Question text never enters the page title, a system notification, a URL, a download or the clipboard by an action of the page.

### Routes

| Route | Credential | Behaviour |
|---|---|---|
| `POST /hook/pending` | ingest bearer | Accepts one envelope of at most 16 KiB; the response body is always empty and the status is 204 or a refusal status; an invalid envelope, a raw hook payload among them, is refused with an empty body and counted |
| `GET /pending` | read cookie and view key (2026-12-29) | Returns the rows, the overflow count and the absence statements as JSON, with `Cache-Control: no-store`. With both text switches on the rows include question text |

Since 2026-12-29 `/hook/pending` is served on the private socket and answers `410` on the port. Both keep the existing checks of REQ-004: loopback bind, `Host`, `Origin` and cross-site refusal, method and size limits.

## Requirements

- REQ-037: The viewer MUST accept pending-attention input only as the closed envelope on `POST /hook/pending`, MUST answer every request on that route with an empty body and a status that is 204 or a refusal status, MUST refuse a raw hook payload on that route as an invalid envelope, and MUST keep refusing `PreToolUse`, `PermissionRequest`, `UserPromptSubmit` and `Stop` on `/hook/claude`.
- REQ-038: The inbox MUST show one row per pending matter with its type, tool name where present, session label, branch, waiting time and where to answer, ordered oldest first, MUST show in the page title the number of rows in state `pending` only, and MUST count `unconfirmed` rows separately in the panel.
- REQ-039: A row MUST be removed only by a later event that proves it is no longer pending, as listed in the lifecycle table; without such proof it MUST stay `pending` or become `unconfirmed`, and MUST NOT be shown as answered. An event that the probe did not see MUST NOT count as proof, and a turn end MUST NOT remove a `question`, `approval`, `attention` or `form` row.
- REQ-040: Question text MUST NOT be stored or shown unless both switches are on, MUST be only the question strings of an `AskUserQuestion` call, and when on MUST exist only in process memory and only in `GET /pending` responses; those responses MUST carry `Cache-Control: no-store`; the page MUST NOT put inbox data in web storage of any kind, and MUST NOT put question text in the page title or in a system notification; and the envelope MUST NOT carry text before the decision of T095 is recorded.
- REQ-041: The inbox MUST state what it cannot see, including that sessions outside a registered workspace are not reported, that without the viewer's own hooks a question, approval, attention or form row can only become not confirmed and leaves only when the viewer restarts, and what was observed after a denial and after an interrupt, in the wording of [Saying what the panel cannot see](#saying-what-the-panel-cannot-see), which names the host version and the events that were looked at; MUST NOT present the absence of events as "nothing pending"; and MUST show a host that reports nothing as absent, not as zero.
- REQ-042: For H3 to H6, `hook-check` MUST exit 0 within 2 s by its own time limit, with no output other than `{}`, whether the viewer is absent, running or stalled, MUST send nothing for a `cwd` outside a registered workspace, MUST NOT queue or retry, MUST NOT delay or change a host session, and MUST run only from a background (`async`) hook: a handler the host does not run in the background is removed, never made synchronous.
- REQ-043: The inbox, its routes and the sender MUST NOT grant, deny or answer anything: no route has an effect on a host, no row is a control, and every inbox response carries `executionAuthorization: false`. No later version may grant a permission.
- REQ-044: The inbox MUST hold at most 256 rows and at most 2,000 characters of text per row, and MUST show the count of rows it could not hold.
- REQ-045: The envelope MUST NOT carry a path, `cwd`, tool input, tool output, a prompt, a message or a timestamp; identifiers MUST be salted on arrival, with the same per-instance key and input form as on `/hook/claude`; and an envelope MUST be sent only for a `cwd` inside a registered workspace.
- REQ-046: The sender MUST read the ingest token only from its owner-only file, MUST send it only to the private socket of the viewer (2026-12-29; before, only to `127.0.0.1`), and MUST NOT place it in an argument, an environment value, a log or any output.

## Acceptance scenarios

**SC-037:** Given envelopes that are valid, that carry an extra field, that exceed 16 KiB and that name an event outside the four, given a raw `PreToolUse` hook payload posted to `/hook/pending`, and given a `PreToolUse` payload posted to `/hook/claude`, when they are posted, then only the valid envelope creates a row, every response body is empty, every status on `/hook/pending` is 204 or a refusal status, the raw payload is refused as an invalid envelope, and `/hook/claude` refuses the payload as before. Covers REQ-037.

**SC-038:** Given three envelopes received at known intervals for a question, an approval and a turn end in three sessions, when `GET /pending` is read and the page is rendered, then three rows appear oldest first with the correct type, session label and waiting time, and the page title shows 3; and when one of them becomes `unconfirmed`, then the title shows 2 and the panel counts one row as not confirmed. Covers REQ-038.

**SC-039:** Given a `question` row, when a `PostToolUse` with the same tool-use identifier arrives on `/hook/claude`, then the row is removed; when instead an H3 envelope of the same session arrives, then the row becomes `unconfirmed` and is not removed; when instead a `permission_prompt` or `idle_prompt` envelope of the same session arrives, then its state does not change; when nothing arrives for an hour, then it is still `pending`. Given an `approval` row, when a `PostToolUse` of the same session arrives, then the row stays; when an H3 envelope arrives, then it becomes `unconfirmed`; when `SessionEnd` of the session arrives, then every row of that session is removed. And no state or text contains "answered". Covers REQ-039.

**SC-040:** Given a question whose text holds a sentinel, when it is posted with each of the four combinations of the two switches after the decision of T095 is recorded, then the sentinel is returned by `GET /pending` only with both on, and a sentinel placed in an option label or a header is never returned; before that decision is recorded the sender puts no `text` in the envelope in any combination; and in all four it is absent from the runtime directory, the telemetry store, `/snapshot`, `/events`, a recording, an export and the process output; every `GET /pending` response has `Cache-Control: no-store`; a static scan of the page sources finds no use of `localStorage`, `sessionStorage`, `indexedDB`, `caches`, a service worker registration or `document.cookie` in the inbox code; and given the page loaded in a browser with a fresh profile directory, both switches on and the system notification enabled, when the row is shown and the browser is closed, then the page title and the notification body never held the sentinel and a search of every file of that profile directory finds no match. Covers REQ-040.

**SC-041:** Given a viewer that has received Loom events from session A but no envelope, an envelope from session B, and nothing from a Codex host, when the panel is rendered, then A shows "No inbox connection with this session", B shows its row, Codex shows "not reported by this host", the three always-visible statements about registered workspaces, the viewer's own hooks and the observation after a denial and an interrupt are present in their fixed wording, the last one with its host version and its six event names, the row types `form` and `finished` are listed as "not observed on this host version", and the text "nothing pending" appears nowhere. Covers REQ-041.

**SC-042:** Given no viewer, a running viewer and a listener that accepts and never answers, when `hook-check` runs for H3 to H6 inside a registered workspace, then it exits 0 within 2 s in all three with no output other than `{}`, and no file is created; given a `cwd` outside a registered workspace, then no connection is opened; and given the companion's built `hooks.json`, then H3 to H6 carry `async: true`. Covers REQ-042.

**SC-043:** Given the route table and the page, when they are inspected, then no route accepts an answer, an approval or a denial, no row has a control that sends anything to a host, and every `GET /pending` response has `executionAuthorization` false. Covers REQ-043.

**SC-044:** Given 300 envelopes for distinct matters and a text of 5,000 characters, when they are posted, then 256 rows are held, the overflow count is 44, and the stored text has at most 2,000 characters. Covers REQ-044.

**SC-045:** Given hook inputs with sentinels in `cwd`, `tool_input`, `tool_response`, the prompt and the notification message, in a registered and in an unregistered workspace, when the sender runs, then no sentinel is in the posted body, the body for the registered workspace holds the branch and only the fields of its handler, nothing is posted for the unregistered workspace, two viewer runs give different stored identifiers for the same session, and within one run the same session identifier received on `/hook/claude` and on `/hook/pending` gives the same stored value. Covers REQ-045.

**SC-046:** Given a running viewer and a process listing taken while the sender runs, when arguments, environment and output are searched for the token, then there are zero matches, and the sender opens no network connection (2026-12-29; before: a sender pointed at a non-loopback address sends nothing). Covers REQ-046.

**SC-047 (acceptance on a host):** Given three Claude Code sessions in an isolated profile with the companion enabled, each inside a registered workspace, one waiting for an approval, one waiting for an answer to a question whose text holds a sentinel, and one that has finished its turn, when the viewer is open, then three rows appear with the correct type and session; when each matter is answered in the host, then each row is removed or becomes `unconfirmed` without any action in the viewer; when the viewer is closed and the same three situations are repeated, then no session is delayed compared with a run without the companion; and the sentinel is found nowhere on disk under the isolated profile, the Agent Braid data and runtime directories and the browser profile directory used for the viewer. The host's own session transcript holds the question by the host's design, is host-owned storage, and is outside this search. Covers REQ-038, REQ-039, REQ-040, REQ-042.

## Tasks

- [x] T089 (REQ-037 SC-037 REQ-040 SC-040 REQ-043 SC-043): Independent review of this amendment and of the ADR 0051 draft by a Claude Fable agent that did not write them, together with the separate SPEC-093 REQ-005 proposal. A first review (revision r1) agreed narrowly: question text is covered by decision 18 as an exception limited to this inbox, and the scope sentence of the first SPEC-093 proposal was refused. This task writes the dated record of that check. If the record refuses showing question text, T092 is dropped and the inbox ships without text. Output: a dated decision record that names both models. Dependencies: none.
  Done 2026-12-24: [evidence/delegated-decisions-inbox-20261224.md](evidence/delegated-decisions-inbox-20261224.md). The record allows question text on four conditions (item 14), adopts the second route with conditions (15a), keeps "no grant, no answer" (15b), adopts the ADR after corrections (15c), keeps the refusal of the scope sentence (15d) and adopts the row lifecycle with the proof table the probe selected (15e). The SPEC-093 proposal became a [dated note](../093-switchboard-pilot/req005-inbox-exception-note-20261224.md) that edits no SPEC-093 text. The record is a decision of model agents; it is not owner approval and not human review.
  Dated note, 2026-12-24, after a second independent review: the record now names the model of the independent reviewer, which this task asks for. The panel sentence that item 15e fixed for rows without the viewer's own hooks did not hold against the proof table and is replaced, and the sentence of item 16 about a denial or an interrupt is reworded to what the probe saw; both changes are in the record under "Corrections after the second independent review".
- [x] T090 (REQ-037 SC-037 REQ-039 SC-039 REQ-042 SC-042 REQ-044 SC-044 REQ-045 SC-045 REQ-046 SC-046): Test first, then implement the inbox state machine with the proof table of revision r2, the two routes, and the forwarding module that `hook-check` calls for H3 to H6. No `view` subcommand is added. The empty-body guarantee is extended to the new hook route, and the route contract table and its test gain the two routes. Files: `agent_braid/view_inbox.py`, `agent_braid/view_forward.py`, `agent_braid/view_serve.py`, `agent_braid/view_hooks.py`, `tests/test_view_inbox.py`, `tests/test_view_forward.py`, `tests/test_view_serve.py`, `tests/test_view_boundaries.py`. Dependencies: T089 (done); SPEC-094 T002 for the proof events (done). The wiring into `hook-check` is SPEC-094 T010.
  Progress 2026-12-24: the state machine, the two routes, the empty-body guarantee and the contract table are in place, and `tests/test_view_inbox.py` covers SC-037, SC-039, SC-044 and the viewer half of SC-045. `tests/test_view_serve.py` is unchanged: its route-table test checks that both new routes have the documented credential and methods. Open: `agent_braid/view_forward.py` and its tests (SC-042, SC-046 and the sender half of SC-045).
  Progress 2026-12-24, the forwarding module: `agent_braid/view_forward.py` and `tests/test_view_forward.py` are in place, and the contract and `tests/test_view_boundaries.py` name the second module that uses the network. Tested with a real local viewer, a stalled and a slow listener, a dead port, several owner files and a foreign listener on the port of a killed viewer: the time limit and the silence of SC-042, SC-046 for the module, and of SC-045 that only the closed envelope leaves. The task stays open for what its scenarios say about `hook-check` itself: its exit within 2 s and its `{}`, no connection for a `cwd` outside a registered workspace, and the reduction of a hook input to the envelope. Those need SPEC-094 T010.
  Progress 2026-12-25, the stale owner file: the running viewer holds its owner file locked, and the sender, `view open` and the next start act on that lock ([The owner file and its lock](#the-owner-file-and-its-lock)). Tested with real processes: `SIGKILL`, `SIGHUP`, `SIGTERM`, starts at the same time, and a foreign listener on the old port that receives no byte. T095 still decides whether this is enough.
  Progress 2026-12-25, the wiring: `hook-check` calls the forwarding module (SPEC-094 T010), and `tests/test_plugin_hook_check_inbox.py` covers what the first progress note left to it: the exit within 2 s and the `{}` of SC-042 for no viewer, a running one and a stalled one, no connection for a `cwd` outside a registered workspace, and the reduction of a hook input to the envelope in SC-045. Not observed in a host session.
  Done 2026-12-29: nothing of the task text was left. `tests.test_plugin_hook_check_inbox` and `tests.test_view_forward` ran on macOS arm64 at this commit, and on Linux x86_64 in the CI run 52423000130 of `3adc60d1`. A host session is SC-047 (T094).
- [ ] T091 (REQ-038 SC-038 REQ-041 SC-041 REQ-043 SC-043): Test first, then implement the inbox panel: rows, order, title count, absence statements in English and Spanish, and the opt-in system notification. Both page test stubs learn the new fetch. Files: `integrations/agent-braid-view/web/inbox.js`, `integrations/agent-braid-view/web/index.html`, `integrations/agent-braid-view/web/loom.js`, `integrations/agent-braid-view/web/strings.js`, `integrations/agent-braid-view/web/style.css`, `tests/test_view_web_behaviour.py`, `tests/test_view_web_bundle.py`. Dependencies: T090.
  Progress 2026-12-24: the panel, the title count, the statements in English and Spanish and the opt-in notification are in place, and `tests/test_view_web_behaviour.py` covers SC-038, SC-041 and SC-043 with synthetic rows. The "always visible" statements stay in the panel without a row (implementation note 1, decided). Open: T090; and a look at a real system notification and with a screen reader.
  Progress 2026-12-29: T090 is done and `tests/test_view_web_behaviour.py` passes. The box stays open for one thing: nobody has looked at a real system notification, or used the panel with a screen reader.
- [ ] T092 (REQ-040 SC-040): Test first, then implement question text behind `serve --inbox-text` and the source switch, limited to the question strings of an `AskUserQuestion` call, with `Cache-Control: no-store`, no web storage, no text in the title or in notifications, and the sentinel test of SC-040 including the browser profile search. The sender puts no `text` in an envelope until the decision of T095 on the stale owner file is recorded. Files: `agent_braid/view_inbox.py`, `agent_braid/view_forward.py`, `agent_braid/view_cli.py`, `tests/test_view_inbox.py`, `tests/test_view_cli.py`. Dependencies: T090; T095 has recorded that decision; T089 allowed the text (done). The diff of this task gets its own security review before T094.
  Progress 2026-12-24: only the viewer half exists. `serve --inbox-text` (off by default) keeps the `text` of an envelope; without it the text is discarded on arrival. No released sender posts `text`, and none may before T095. Open: T095, the source switch, the sender and the full four-combination test of SC-040.
  Progress 2026-12-29: built. `hook-check` adds the question strings of H4 with `plugin notices --inbox-text on`, and the sender lets them go only after the [proof of the viewer](#the-proof-before-a-text). The four combinations run through the real command and a real viewer, with a search of the test home, the telemetry store and the output (`tests.test_plugin_hook_check_inbox`). The page was also opened once by hand in Chrome 159 with a new profile, four times: the text was on the page, not in its title, and in none of about 170 files of the profile. The body is UTF-8, so that 2,000 characters always fit into 16 KiB; half of a surrogate pair arrives as "?". Open: the security review of this diff by an agent that did not write it. A repeatable browser test is part of the acceptance script (T094).
  Progress 2026-12-29: checked again; the box stays open for the security review of this diff by an agent that did not write it.
- [ ] T093 (REQ-037 SC-037 REQ-041 SC-041): Apply the text edits this amendment requires: the sentence in REQ-005, the Security and privacy section, `contracts/ui-security-privacy.md` (decision events, data minimization, never-retained list, deviation table), rule 4 of `contracts/host-parity.md`, the surfaces matrix, `docs/tooling/VIEWER.md`, and the scenarios in `assurance.json`. Dependencies: T090, T091.
  Progress 2026-12-24: every edit is made except `assurance.json`. That record is frozen and carries the owner's approval of the VIS.1a closure, which does not cover this amendment, so the new scenarios go in with the freeze and review of this delivery.
  Progress 2026-12-29: the box stays open for the scenarios in `assurance.json`. That record is frozen with the approval of the VIS.1a closure, so they go in with the freeze and review of this delivery.
- [ ] T094 (REQ-038 SC-047 REQ-039 REQ-040 REQ-042): Host acceptance of SC-047 in an isolated profile, each session counted in the shared ledger. Record a receipt with the host version, counts and booleans only. If it is not met, publish the negative with its figure and open an issue with what is missing; the beta candidate is not frozen without one of the two. Dependencies: T091, T092 or its recorded drop; SPEC-094 T010.
  Progress 2026-12-29: the [protocol](acceptance-protocol-inbox-20261229.md) and its script `scripts/spec061_inbox_acceptance.py` exist and were tested with a stand-in for the host. No host session ran. Open: an independent review of the protocol, the signed-in profile, a candidate with H3 to H6, and the nine sessions.
  Progress 2026-12-31: the script ran once on a host and was `not-carried-out` (`no-prompt-shown`): 3 sessions started, 3 void, 0 of 13 checks. The box stays open. The cause, the probes and the changes to the script are in the note of that date in the [protocol](acceptance-protocol-inbox-20261229.md). Open: the queued prompt that the note describes, and a new run.
- [ ] T095 (REQ-045 SC-045 REQ-046 SC-046): Security review of the routes, the sender and the page by a Claude Fable agent that wrote none of them, given the diff only. No critical or high finding stays open. It decides and records, before any text travels, the stale owner-file case of ADR 0032: whether the owner file must be checked more strictly before the sender posts. Dependencies: T090, T091, T093.
  Progress 2026-12-29: the [record](../../docs/development/plans/security-review-inbox-20261229.md) reviews the code of `3adc60d1` and decides the case of the stale owner file. No critical, high or medium finding is open. The reviewer was a Claude Opus 5.6 agent, by the owner's permission of 2026-12-26, and it wrote the text path afterwards. **So the box stays open** until an agent that did not write that diff has reviewed it.
- [ ] T096 (REQ-041 SC-041): Record what Codex and OpenCode emit for pending attention, from their documentation and from one observation each if the session budget allows; until then both show "not reported by this host". Dependencies: T094.
  Progress 2026-12-29, the documentation only, read by a model; nothing was observed and nothing of it is built:
  - Codex, [hooks](https://learn.chatgpt.com/docs/hooks): `PermissionRequest` (with `tool_name`, without `tool_use_id`), `Stop`, `PreToolUse` and `PostToolUse` (with `tool_use_id`), `Interrupt` and `SessionEnd`. A plugin can bring hooks, and `async: true` runs a command in the background. The page names no event for a question to the user. The [configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference) has `notify` and `tui.notifications` and does not name their event types.
  - OpenCode, [source of its event schemas](https://github.com/anomalyco/opencode/blob/dev/packages/schema/src/permission.ts), development branch and not the version 2.6.7: `permission.asked` and `permission.replied`, both with the session, and the second with the request that it settles. So an approval could have an exact proof there, which Claude Code does not give. The name of an event for a question was not found.
  - Both hosts still show "not reported by this host", because nothing sends for them.
  Progress 2026-12-29: a second reading of public documents and source, by a model; nothing was observed. It answers two of the gaps above:
  - Codex, [advanced configuration](https://learn.chatgpt.com/docs/config-file/config-advanced): `notify` sends only `agent-turn-complete`. For `tui.notifications` the page gives `agent-turn-complete` and `approval-requested` as examples, not as a full list. None of the pages read names an event for a question to the user.
  - OpenCode, source at the tag `v2.6.7`: `permission.asked` and `permission.replied` are as [described above](https://github.com/anomalyco/opencode/blob/v2.6.7/packages/schema/src/permission.ts). [The question tool](https://github.com/anomalyco/opencode/blob/v2.6.7/packages/core/src/tool/plugin/question.ts) opens a form with `metadata.kind` equal to `question`, and [the form events](https://github.com/anomalyco/opencode/blob/v2.6.7/packages/schema/src/form.ts) are `form.created`, `form.replied` and `form.cancelled`. The last two carry the id of the form that they settle. Other forms use the same events.
  - The box stays open: it depends on T094, and the one observation for each host, if the session budget allows it, was not made. Both hosts still show "not reported by this host".

## Implementation notes, viewer side (2026-12-24)

Choices of the implementation that the text above leaves open or that need an owner's eye. None changes a requirement.

1. **No row, compact panel.** Decided by the tech lead agent under the owner's delegation of 2026-12-24 (model: Claude Opus 5.6), after the independent review of the viewer side (Claude Fable 5.2) asked for the decision to be recorded.
   - What: while the inbox is on, the panel stays visible without a row, in a compact form. It says that nothing reported to the inbox is waiting, or that no session has reported yet, and lists what the inbox cannot see in a short scrollable area. The page title and the rows are untouched. While the server has no inbox (`GET /pending` answers 404) the panel is hidden and nothing on the page changes. In this version `view serve` always has the inbox and has no option to turn it off.
   - Why: the task text asked for no visible change when nothing is pending, but REQ-041 requires the panel to say what it cannot see, and a requirement prevails over a task text. A hidden panel also reads as "nothing is pending", which REQ-041 forbids.
   - Undo: in `render()` of `inbox.js`, hide the panel when there is no row. The statements are in the Help tab at all times. That undo needs a change of REQ-041 or of the "always visible" wording first.
2. **Statements as codes.** `GET /pending` returns the statements as codes and the page holds their fixed wording in both languages, so the wording exists once.
3. **Missing branch.** The sender always states a branch. An envelope without one, or with one that breaks the free-text rule, still opens its row and the panel says that the branch is not known, because a detached worktree has no branch and losing the notice would be worse.
4. **Refusals.** An envelope outside the closed shape is refused with 400, one unknown field included, and so is an `H4` envelope for another tool. An internal failure answers 503, not 500, because the route may answer only 204 or a refusal status. Refusals before the envelope is read (credential, origin, size, malformed JSON) are not counted in the inbox.
5. **Quiet rows restart.** A quiet row leaves on any later event of its session that is not a subagent's (2026-12-31), so an `idle` row replaces a `turn-ended` row and its waiting time starts again.
6. **Late events.** An envelope that arrives after the `SessionEnd` of its session opens a row that no later event may remove. The order in which background hooks post was not observed. Such a row leaves when the viewer restarts. The same holds for an `H4` envelope that arrives, or arrives again, after the `PostToolUse` of its own call: the inbox does not remember finished calls, so the question row opens as `pending` and only a later `SessionEnd`, or a restart of the viewer, removes it.
7. **The "Waiting" tile** counts waits between agents. While the inbox is on it says "no agent waits on another" instead of "nobody waits", with or without a row, because the panel below it says that an agent may be waiting.
8. **One pending `attention` row per session.** A `permission_prompt` opens no row while its session has an `approval`, `question` or `attention` row in state `pending`: the first row stays, with its waiting time. An `unconfirmed` row does not hold back a new one, because after a turn end the notice is about something newer. So one session can hold several `attention` rows, at most one of them `pending`, and the others leave at `SessionEnd`. The price: two approvals that wait at the same time in one session, known only from their notices, are one row.
9. **Line breaks in question text.** With `--inbox-text`, each line break and tab in a question text becomes a space before the 2,000-character cut, and spaces at both ends are removed. A text that still breaks the free-text rule (another control character, a direction override, a lone surrogate) is not kept. Its row stays and says that its text was not kept; `GET /pending` marks it with `textNotKept`. The sender (T090, T092) can therefore join several question strings with a line break.
10. **A browser that refuses a notification.** Some browsers have the `Notification` constructor and throw when a page uses it. The page then turns the notifications off and says that the browser does not allow them; the inbox itself keeps reading.

## Implementation notes, sender side (2026-12-24)

1. **One function.** `forward(envelope, deadline)` takes the reduced envelope and a `time.monotonic()` value and returns one closed code. The [contract](contracts/ui-security-privacy.md#inbox-sender) lists the codes and what leaves the process in each case. It has no parameter for an address, a port or a directory.
2. **The viewer's own rules decide the shape.** The module runs the envelope through the parser of `view_inbox.py` before it opens anything, so a field that the viewer would refuse is never sent to anybody. A `text` field is refused before that, whatever the switches say. T092 changes that line after T095.
3. **Where it looks.** In the default runtime directory of `agent-braid view`. A viewer started with `serve --runtime-dir`, or with another `XDG_RUNTIME_DIR` than the host session, is not found, and its inbox stays empty.
4. **Two running viewers silence the inbox.** Step 4 of [Sender](#sender) stops with more than one running viewer in the runtime directory, and the panel does not say why. Files of viewers that have ended no longer count (2026-12-25); before that, one viewer that had been killed was enough.

### The owner file and its lock

The tech lead agent decided, under the owner's delegation of 2026-12-24 and after the sender's report showed what a stale owner file gave away: the lock for the whole life of the viewer, that a free lock means stale, the removal of stale files at a start, the cleanup on `SIGHUP` and the new token after an unclean end. The implementing agent chose the rest: the second look, the turns of point 3, the mark and the reading of older files in point 5, and points 6 and 7. An independent model review of 2026-12-25 approved it with minor findings, which are corrected here or listed below; it is not the security review of T095. Undo: revert the commit that adds this section; the case below then needs another answer before T095.

1. **The lock.** A viewer holds an exclusive `flock` on its own owner file, from before the token is in the file until just before it gives up its port. The kernel releases the lock however the process ends. The lock is on the file itself, because the file is never rewritten or moved, and because the deletion command accepts no other file name in that directory. A program that the viewer starts does not inherit the descriptor.
2. **Readers.** The sender and `view open` use only an owner file that passes the earlier checks (regular file, no link, one name, this user, mode 0600, private directory) and whose lock is held. They connect, look at the same open file again, and send only if the lock is still held. If the system cannot say who holds the lock, they send nothing. No earlier version checked a start time or a process id, and none is checked now.
3. **A start.** Starts take turns through a lock on the runtime directory; a start that waits longer than 5 s is refused. It removes an owner file only with proof that its viewer has ended: the file has the mark of point 5 and its lock is free, or it is the file of the port that this viewer has just bound. If it finds one, the end was unclean, and it writes a new ingest token before it removes the file. A viewer that stops cleanly removes its file first and releases the lock after, so it is never taken for a killed one.
4. **Signals.** `SIGHUP` cleans up like `SIGTERM`, unless the viewer was started with it ignored (`nohup`). Further signals do not interrupt the cleanup.
5. **Files of an older version.** A viewer up to 0.1.0-alpha.9 locks nothing. A new owner file therefore has a second line, the mark, that no older version writes. A file without the mark proves neither that its viewer runs nor that it has ended. The conservative reading: nobody sends anything to its port, nobody uses its token, nobody removes it, and it does not renew the ingest token. The price: `view open` does not find a running older viewer, which has to be restarted. The sender loses nothing, because no older version has the inbox.
6. **A start killed half way.** It can leave an empty owner file without the mark. It is read as in point 5: ignored and left in place.
7. **No lock, no viewer.** In a runtime directory that cannot be locked, on some network file systems for example, `serve` refuses to start and says why. The same holds where a lock is granted and excludes nobody: at its start a viewer checks that a second look at its own file sees the lock. A viewer on `::1` writes no owner file, because readers connect to `127.0.0.1`.
8. **The price of the new token.** A second viewer that was already running in the same directory keeps the old token and refuses the new one until it is restarted, as with `serve --rotate-token`.

### The stale owner file: input for T095

This is input, not the decision. T095 decides whether the lock is a strict enough check, and until then the envelope carries no `text`.

What was tested, on macOS arm64 (Python 3.12 and 3.13) and in a Linux arm64 container (Python 3.13), with this checkout. After `SIGKILL` the owner file stays with a free lock. A foreign listener on that port then received no connection from the sender, for H3 to H6, nor from `view open`. When the viewer was killed and its port taken between the first look at the lock and the connection, the listener received a connection and no byte. The next viewer, on another port, removed the file, wrote a new ingest token and received the next envelope; it refused the old token. A crash and a power loss were not tested; the kernel releases the lock in both.

What is left (as written on 2026-12-24 and 2026-12-25; what [The private socket](#the-private-socket-2026-12-29) changed is there):

- **The order in which the kernel closes a dying viewer.** The second look proves that the connection reached the viewer, because the viewer has its port for as long as it has the lock. When the process is killed, the kernel closes the port and the lock one after the other. If the port goes first, another process could bind it, receive the connection and pass the second look before the lock goes. That needs a process that keeps trying to bind the port and wins within that instant. It was not observed and not measured. It would then receive one envelope and the ingest token, as listed below.
- **Another network namespace.** A container that shares the runtime directory and the kernel with the host, but not its network, sees the lock held while `127.0.0.1` is its own. A process that listens on that port inside the container would receive the envelope and the token.
- **A process of the same user.** It can read the token file, or hold a lock on an owner file of its own making. The lock is no protection against it.
- **The hooks of `view env`.** They do not look at the owner file. They post to a fixed port with the token of that moment whether or not a viewer runs, as their printed text says. Another process on that port receives the full hook payload and the ingest token. A new token after an unclean end limits how long an old one is worth something, and a clean stop does not renew it.
- **Idle connections.** Any process of this machine, of any user and without a credential, can hold the 32 connections of the viewer open. The viewer then answers 503, the event is lost, and the record of `hook-check` gets `guard-error:internal`. A connection is freed after 10 s and can be taken again. Nothing is disclosed. A review reproduced it on 2026-12-25; the limit is older than the inbox.
- **The time until the next start.** The renewed token replaces one that may have leaked only when a viewer starts. A viewer that runs in the same directory at that moment goes on accepting the old one.

**Decided on 2026-12-29 (T095):** the lock is strict enough for an envelope without text. It is not strict enough for a text, because the order in which the kernel closes a dying viewer is not in our hands. See [The proof before a text](#the-proof-before-a-text).

What such a process would receive for one H3 to H6 event of a session in a registered workspace: the ingest token, in the `Authorization` header; the envelope as built (handler, event, `sessionId`, and, by handler, `toolName`, `notificationType`, `toolUseId` and `agentId`), with the identifiers of the host, because salting happens in the viewer; the branch name; and the moment of the event. It would not receive question text, `cwd` or any other path, the workspace identifier, tool input or output, a message, the owner token or a read cookie. If it answers `204` the sender reports `sent`.

What the token is worth. It opens the ingest routes only (`/hook/pending`, `/hook/claude`, `/v1/logs`, `/v1/metrics`), so its holder can show false rows and false activity, and a false `SessionEnd` removes the rows of a session whose identifier it has seen. It reads nothing: `/pending` and the open-code route answer 404. A loopback port is not limited to one user, so the holder that matters is a process of another user of the same machine.

### The proof before a text

**Removed on 2026-12-29, after [The private socket](#the-private-socket-2026-12-29) was built.** No release had it. The section stays as the reason for what replaced it.

Built on 2026-12-29, for an envelope with a `text` only. Undo: refuse a `text` in `view_forward._body` again; then question text needs another answer.

1. The sender opens its one connection, looks at the lock again and sends the head of the request with `Agent-Braid-Challenge`, 256 random bits, and without the body.
2. The viewer checks the ingest token and the size as always. Then it answers `100 Continue` with `Agent-Braid-Proof`, the HMAC-SHA256 of the challenge with its owner token as the key, and reads the body. The proof has another form when the viewer runs without `--inbox-text`.
3. The sender computes both answers from the owner file that it holds open. It sends the body only if the answer is equal to one of them, byte for byte, and without the text if it is the one of a viewer that shows none. With any other answer it stops with `refused`, and without one with `timeout`.

The owner token is new at every start and does not travel here. So whoever has the port of a viewer that has ended cannot give the answer, also with the ingest token in hand, and an answer to another challenge is worth nothing. This closes the first point of the list above, the dying viewer, for the text and for the rest of that envelope. **It does not close it for the ingest token, which is in the head, nor for an envelope without a text.**

**The second point, the other network namespace, is closed only against a listener that cannot reach the live viewer.** The proof is not bound to the connection: the viewer answers any challenge that comes with the ingest token, and the sender puts both in the head that it gives to the listener. So a listener in the container that can also reach the port of the viewer on the host, through a helper process or a forwarded port, can pass the head on, return the proof and receive the text. Since the correction of the same day it gets the text only from a sender whose live viewer runs with `--inbox-text`; without that switch it gets the envelope without the text. This was found in the review of 2026-12-29. The mechanism was reproduced on one computer, with the connection of the sender led to a listener; a real container was not tried. Do not turn on the switch at the source where a container shares the runtime directory.

A process of the same user can read the owner file, so against it nothing changes.

A viewer of `0.1.0-alpha.10` that still runs does not know the challenge. With the source switch on it gets no question, and the record gets `timeout`; restart the viewer after an update.

### The private socket (2026-12-29)

[Design V](../../docs/development/plans/security-rest-judgement-20261229.md#43-v-one-private-socket-to-the-viewer), for the findings I1, I2, I7 and the second half of I4. The
[contract](contracts/ui-security-privacy.md#the-private-socket) has the rules and what each mix of old and new does. What differs from the design, and why:

1. **The proof is removed.** It answered two questions. Whether the listener is the viewer: nobody but the user can listen in a directory to which nobody else has access (point 7), so the port that the proof guarded is not
   used any more. Whether the viewer shows text: a third line of the owner file says it, and the sender reads that line from the file whose lock it looks at before and after it connects.
   Without `--inbox-text` the file is byte for byte the one of `0.1.0-alpha.10`. Each attack that the proof stopped has a test that still stops it, and the relay, which it did not stop, gets nothing.
2. **The socket exists before the owner file** and goes before it, so no sender is sent to a socket that is not there yet. The design had the other order.
3. **A path that is too long works.** Viewer and senders make the checked directory their working directory for that call and use the name alone, in place of a refusal. That also ties the connection to
   the directory that was checked, and not to whatever has its path a moment later.
4. **Only a socket is taken for a leftover.** A link, a file, a pipe or a directory with that name stops the start and stays where it is. The design removed any file.
5. **A hook on the port gets `410` only with the right token**, and `404` without it, as any request there. Otherwise another user could make the page tell the user to replace the hooks.
6. **The inbox rows need the view key too.** The page and the acceptance script send it already, so nothing needed the rows without it, and another local web server with the cookie could read the type, the tool, the branch and the
   waiting time of each row. A tab without the key says how to get a link, as for the rest.
7. **Private means more than the mode** (after an independent review, the same day). The first version looked at the owner and the mode. On macOS a new directory gets the access list of the one
   above it, and with such a list another user may connect, read both tokens and replace the socket, by the entries that `ls -le` shows; no second account was there to try it. Then a
   text was sent, where the proof had still held it back from a user who could add and remove files and not read them. Now viewer, inbox sender, `view open` and `view env` ask
   `private_place.private`, which finding 38 of the table asked for. The printed hook cannot: the [contract](contracts/ui-security-privacy.md#the-private-socket) has that limit.
8. **A full queue is waited for** (the same review). A socket file turns a connection away at once where a port let it wait, so a burst lost notices with `unreachable`. With 60 senders at the same moment, two runs each: before, 57 and 50 were `sent`
   in the Linux container and 60 and 51 on macOS; now all, and also all of 120.

Both tokens and the second look at the lock stay. A program of the user that may connect and may not read files has no token, and the second look ties the answer to the owner file that was read.

What was run: macOS arm64 with Python 3.13, and Linux arm64 (Python 3.13.18, container without network) with the viewer and the senders as one user and the attacker as another. There the other user could not connect, make a socket,
list, remove, move or see anything in the directory; with its 32 connections on the port a question was `sent` and `view open` worked; on the port of a killed viewer it received no connection, while the hook of `0.1.0-alpha.10`
gave it payload and token; and a directory of its own in the place of the runtime directory received nothing. With the viewer in one container and the sender in another that shares only the runtime directory, the question reached the
viewer, and a listener of the other user on the same port number received nothing. Not run: a host session, an earlier macOS, a crash of the system, a container that shares a directory with a macOS computer.

What is left:

- **The port.** Any user can hold its 32 connections, and then the page does not load. No event is lost by that.
- **Hooks that `0.1.0-alpha.10` printed.** They post to the port until the user replaces them, also when the viewer is stopped and somebody else has the port.
- **A process of the same user**, also in a container that shares the runtime directory: it can read the tokens and put a socket of its own there.

Undo: revert the commit that adds this section, and with it the proof returns.

### Corrections after the review of the question text (2026-12-29)

The [review](../../docs/development/plans/security-review-question-text-20261229.md) found nine points about the text path. What changed here:

- **The page drops the text when the viewer does not answer (Q2).** After a failed request, a refusal or 10 seconds without an answer the rows stay, marked as out of date, and their texts go. The next good answer brings them back.
- **Both switches are needed for the text to leave the hook (Q3).** Since [The private socket](#the-private-socket-2026-12-29) a line of the owner file says it, and the rest of this point is history. See [The proof before a text](#the-proof-before-a-text). No release has a sender or a viewer with the proof, so no released version changes. Between builds: a sender with this correction and a viewer with the first form of the proof work as before, and the text leaves also when that viewer discards it; a sender of the first form gets `refused` from a viewer with this correction that runs without `--inbox-text`, and that question has no row. Sender and viewer are one package: restart the viewer after an update.
- **No question is taken for the name of a field (Q4).** The viewer's own hooks give the names of dropped fields to `/snapshot`. For an `AskUserQuestion` call it no longer looks below `tool_input` and `tool_response`.
- **A row that becomes `unconfirmed` loses its text (Q5).** The row and its state stay, so REQ-039 holds. The price: a question of a subagent that is still open when the main turn ends keeps its row without the text. Turning off the switch at the source does not remove a text that the viewer has; stopping the viewer does.
- **The browser is asked not to translate the text (Q6)**, with `translate="no"`.
- **The text cannot pass for a sentence of the panel (Q8).** A fixed line says that the agent asks, and the text has a border. A text with characters nobody sees is not kept.
- **No core file of the viewer (Q9).** With `--inbox-text` its limit is 0. So is the limit of the hook process, before it reads its input and whatever the switches say: first for H4, and later on 2026-12-29 for every handler.
- **The read cookie alone does not give the text (Q1).** A browser sends it to every port of `127.0.0.1`, so another local web server can hold it. The page of the open link has a second secret, the [view key](contracts/ui-security-privacy.md#the-view-key), and `GET /pending` returns a text only with it. Since [The private socket](#the-private-socket-2026-12-29) it returns nothing without it. The same key is needed for `/snapshot`, `/events`, the frames and `/v1/usage`. The page keeps the key in `sessionStorage`. That is not inbox data, so REQ-040 and the scan of SC-040 stay as they are.
- **A page that is still open does not believe another program (seen in the judgement of the private socket).** After the viewer has stopped, a program of another user can take the port and answer `/pending`. Every answer of the viewer now has a second secret, the [answer key](contracts/ui-security-privacy.md#the-answer-key), which the page never sends. An answer without it is not used and ends the page.

## Security and privacy

- The viewer still takes no part in a host decision (REQ-037, REQ-043).
- Question text is double opt-in and memory only, in the viewer process and in the browser (REQ-040). With both switches on, it takes the read cookie and the view key of an opened link to read it (2026-12-29). Answers are never read.
- The envelope is reduced at the source, before anything leaves the hook process, and it is sent only for a `cwd` inside a registered workspace (REQ-045).
- The ingest token stays out of arguments, environment and logs (REQ-046).
- Residual risk, already recorded in ADR 0032 for the existing hooks: another local process that holds the port of a viewer that has stopped receives what a hook sends there. For the sender, a stale owner file no longer leads there, because only a file that a running viewer holds locked counts; [what is left](#the-stale-owner-file-input-for-t095) is listed. With text on, such a process would also receive question content. So a text first travelled only after the proof of the viewer (T095, 2026-12-29; item 14 of the record of T089). Since [The private socket](#the-private-socket-2026-12-29) nothing that Agent Braid prints or runs now sends to a port.

## Risks and assumptions

- Assumption: plugin `async` command hooks keep firing for the four events as the probe observed on Claude Code 2.1.358 (SPEC-094 probe P4, O4.1). Later versions are not observed. If one does not, its handler is removed and the row type is shown as not observable on that host version.
- Risk: the host documentation says that the host enforces no timeout on `async` hooks and kills them at the end of a `-p` run; the probe saw only a sleeping background handler still alive after 15 s (O4.8). So the sender's own limit is the bound, and non-interactive runs can lose events (REQ-042).
- Risk: the probe saw only two proof events, `PostToolUse` after an answered question and `SessionEnd` (SPEC-094 probe P9, O9.3), and it did not compare the tool-use identifiers of a question's two events. If they differ, a question row leaves only at `SessionEnd`.
- Risk: approvals have no exact proof at all, because the `PermissionRequest` input carries no tool-use identifier. An approved command looks pending, then "not confirmed" after the turn ends. With the viewer's own hooks that lasts until the session ends; without them, until the viewer restarts (REQ-039). The panel says so (REQ-041).
- Risk: decision 16 limits the companion to four events, so `PostToolUse` and `SessionEnd` reach the inbox only if the user has set up the viewer's own hooks. Without them, the `question`, `approval`, `attention` and `form` rows of a session can only become `unconfirmed` and stay until the viewer restarts.
- Risk: sessions outside a registered workspace, and sessions in a worktree that is not registered, are invisible to the inbox, because the sender is `hook-check` (REQ-042).
- Risk: a background browser tab polls late, so the title count can lag (REQ-038).
- Risk: branch names are repository text. They are shown as text under the free-text rule and never interpreted (REQ-045).

## Open questions

- OQ-A (closed by the [record of T089](evidence/delegated-decisions-inbox-20261224.md), item 14): does decision 18 cover showing question text in the Loom page although SPEC-093 REQ-005 excludes question text from Loom? Yes, as an owner-authorized exception limited to this inbox and recorded in a dated note that does not edit SPEC-093; no, as a narrowing of REQ-005 (item 15d). One line goes to the owner's final list: the owner can say no, and then the text switch is removed.
- OQ-B (answered by the probe, O9.3): which events after an answer, a denial and an interrupt can serve as proof? After an answer, `PostToolUse`. After a denial and after an interrupt, none: in one session on Claude Code 2.1.358, after one denial and one interrupt, none of the six events the probe plugin registered (`Stop`, `PreToolUse`, `PermissionRequest`, `Notification`, `PostToolUse`, `SessionEnd`) was seen. At the end of the session, `SessionEnd`.
- OQ-C (owner, after the first version): answering from the panel, reusing the SPEC-093 guarantees. Not part of this amendment. Permission approvals stay in the host in every version.
