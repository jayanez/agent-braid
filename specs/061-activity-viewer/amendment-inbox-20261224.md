# SPEC-061 amendment: pending-attention inbox (2026-12-24)

**Status:** draft amendment. Nothing here is implemented or observed on a host. It adds REQ-037 to REQ-046, SC-037 to SC-047 and tasks T089 to T096 to SPEC-061. It renumbers nothing. Earlier approvals and snapshots of SPEC-061 do not cover it. It was drafted by the tech lead agent (model: Claude Fable 5.2) under the owner's delegation of 2026-12-24; the owner's own decision is quoted below. Human review: pending.

**Revision r1 (2026-12-24).** This text applies the findings of a design review by a second Claude Fable 5.2 agent that did not write the first draft: the browser side of "memory only" (REQ-040, SC-040), the read cookie, the narrower SPEC-093 note, what `async` hooks do and do not guarantee (REQ-042), and the two matcher groups of H5. The dated record of T089 is not written yet.

This file is the amendment. The edits it requires in `spec.md`, `tasks.md`, `validation-plan.md`, `assurance.json` and the contracts are made by the implementing pull request (T093), not here.

## Authority

Owner decision 18 of 2026-12-24, in the owner's words:

> **Bandeja de entregas en Loom.** Quiero un panel que avise de las preguntas, mensajes, decisiones y aprobaciones que los agentes tienen pendientes (T11). Autorizo la enmienda de SPEC-061 para que el visor reciba esos eventos solo como observador, y mostrar el texto de la pregunta únicamente en memoria y si el usuario lo activa. Primera versión: avisar, no contestar. Ni Loom ni el plugin complementario conceden permisos.

Other authorities: ADR 0032, amended for this by the [ADR 0051 draft](../094-companion-notices/drafts/adr-0051-inbox-observer-draft.md); SPEC-094, whose companion plugin carries the observation hooks; owner decision 16 of the same date, which limits that plugin to the events `Stop`, `PreToolUse`, `Notification` and `PermissionRequest`.

## Why

With several sessions open, the time lost most often is an agent that waits for an answer nobody has seen. Loom shows "waiting" only when one unit of work depends on another. It cannot show that an agent waits for a person: REQ-005 refuses `PreToolUse`, `PermissionRequest`, `UserPromptSubmit` and `Stop` on purpose and drops question text.

## What changes and what does not

- **Unchanged:** the route `/hook/claude` still accepts only the five observational events and still refuses the decision events. The Loom event contract, `/events`, `/snapshot`, replay, recording and export are unchanged. The viewer still takes no part in a host decision and still has no control with an effect.
- **New:** a second ingest route, `/hook/pending`, receives a small **envelope** that a separate process, the forwarder, derives from a hook input. The host never reads a response from the viewer: the forwarder runs as a background hook, discards the response and prints nothing. This is the sense in which the viewer receives these events "solo como observador".
- **New:** an in-memory inbox, a read route `/pending`, and an inbox panel on the page.
- **New, optional:** the text of a question, in memory only, when the user has turned it on in two places. This is an exception to SPEC-093 REQ-005 that the owner authorized in decision 18; see [Question text](#question-text).
- **First version:** it notifies. It does not answer, approve or deny, and no later version may grant a permission.

REQ-005 keeps its text. It gains one sentence, added by T093: "The pending-attention inbox (amendment of 2026-12-24) receives reduced envelopes on its own route under REQ-037 to REQ-046; this requirement still governs `/hook/claude`."

## Design

### Forwarder

`agent-braid view forward-pending --handler <H3|H4|H5|H6>` is a new subcommand of the viewer command group. The SPEC-094 companion runs it with the hook input on standard input.

1. It reads at most 1 MiB and parses it. On any error it exits 0.
2. It builds the envelope from the closed field list below and drops everything else in memory.
3. It looks in the viewer runtime directory for files named `view-owner-<port>`. With none, or more than one, it exits 0.
4. It reads the ingest token from its owner-only file and posts the envelope to `http://127.0.0.1:<port>/hook/pending`, with proxies disabled and a total time limit of 1.5 s.
5. It prints nothing and exits 0 in every case. It never retries and never queues.

The forwarder is the only new code that opens a connection, and only to `127.0.0.1`.

The forwarder holds its own time limit, because nothing else does: the host documentation says the host enforces no timeout on an `async` hook once it runs in the background. The companion's wrapper adds a watchdog as a second bound (SPEC-094, The wrapper). The documentation also says that in a `-p` run `async` hooks still running at the end are killed, so a non-interactive run can lose events, the `Stop` event above all. A failure of the forwarder is recorded by the companion as a content-free failure line (SPEC-094 REQ-014) that holds no identifier.

Launching this command from a hook is a reading of owner decision 16 (b), which names `hook-check` and sending events to the viewer but not this command (SPEC-094 reading I-5). If the check of SPEC-094 T001 refuses it, the forwarder becomes handlers of `hook-check` and this section is corrected; the envelope and the routes do not change.

### Envelope

| Field | Value | Note |
|---|---|---|
| `v` | `1` | Envelope version |
| `handler` | `H3` to `H6` | Literal from the companion. Both matcher groups of H5 (exact tool names, and MCP tools) send `H5` |
| `event` | `Stop`, `PreToolUse`, `PermissionRequest`, `Notification` | |
| `notificationType` | one of the eight types the companion registers | Only for `Notification` |
| `toolName` | at most 128 characters, letters, digits, `_`, `.`, `-` | Only for tool events |
| `sessionId`, `agentId`, `toolUseId` | host identifiers | Salted by the viewer on arrival, like every other identifier |
| `branch` | at most 256 characters, free-text rule | Only when the hook `cwd` lies inside a registered workspace; read with `git` under the same rule as `hook-check` in SPEC-094 |
| `text` | at most 2,000 characters, free-text rule | Only with both switches on; question text only, never an answer |

The envelope never carries `cwd`, a path, `tool_input`, `tool_response`, a prompt, a message, `transcript_path`, the notification message or title, or a timestamp. Waiting time is measured by the viewer from the moment it receives the envelope.

### Rows

One row per pending matter. A row shows its type, the tool name where there is one, a session label, the branch where known, the waiting time and where to answer ("in the Claude Code session on branch …"). Rows are ordered oldest first. The page title carries the number of pending rows and nothing else from a row. A system notification is offered behind a button the user must press, because the browser asks for permission. A system notification says only that an agent waits and, at most, the row type and the count: never question text, a tool name or a branch name, because the operating system stores notifications on disk.

The session label is "Session" plus the short salted identifier, with the branch when known. No host field gives a readable session name on these events, and the panel says so.

| Row type | Opens on |
|---|---|
| `question` | H4: `PreToolUse` for `AskUserQuestion` |
| `approval` | H5: `PermissionRequest` |
| `attention` (approval or plan) | H6 `permission_prompt`, only when that session has no open `approval` or `question` row |
| `form` | H6 `elicitation_dialog`, `elicitation_url_dialog` |
| `idle` | H6 `idle_prompt`, `agent_needs_input` |
| `turn-ended` | H3: `Stop` of the main agent; one per session |
| `finished` | H6 `agent_completed` |

A plan that waits for a decision appears as `attention`. The companion does not hook the plan-exit tool, because naming it in a plugin matcher changes how `/plan` behaves (SPEC-094 REQ-003). The panel does not guess whether an `attention` row is a plan or an approval.

### Row lifecycle

States: `pending`, `unconfirmed`, and removed. No row is ever shown as "answered".

| Row type | Proof that removes it | Becomes `unconfirmed` when |
|---|---|---|
| `question` | `PostToolUse` with the same tool-use identifier, if the user has also set up the existing viewer hooks; or `Stop` of the same agent ("turn ended") | Another event arrives from the same session and agent without that proof |
| `approval`, `attention` | `PostToolUse` for the same session, agent and tool, if exactly one such row is open; or `Stop` of the same agent | Another event arrives from the same session and agent without that proof, or two rows match |
| `form` | `elicitation_complete` or `elicitation_response`, if exactly one form row is open in the session | More than one form row is open, or another event arrives without that proof |
| `idle`, `turn-ended`, `finished` | Any later event from that session | Never |
| every type | `SessionEnd` of the session, if the user has set up the existing viewer hooks | |

A `PreToolUse` for another call of the same agent is not proof, because calls can run in parallel. Age alone changes nothing: a question nobody answered stays `pending` and rises to the top. Unconfirmed rows stay visible, marked "not confirmed: the viewer saw later activity but no proof". The inbox holds at most 256 rows; beyond that it keeps the oldest and shows how many it could not hold.

The exact proof events are fixed after probe session P9 of SPEC-094. An event that the probe does not observe is not used as proof.

### Saying what the panel cannot see

- No session has ever reported on the inbox route: "No session has reported to this inbox. This does not mean that nothing is pending."
- A session is known from other viewer events but has never reported on the inbox route: "No inbox connection with this session." This is what a user sees when plugin hooks are blocked by managed settings or the companion is not installed.
- After a viewer restart: "The inbox started when this viewer started. Earlier events are not known."
- Always visible: in a terminal, the approval notification arrives after about 6 s without typing and the idle notification after about 60 s; `agent_completed` arrives only with the agents view open; `agent_needs_input` also arrives without it, for a teammate's setup question and for an auto-mode notice, so an `idle` row of that kind does not always mean that an agent waits for an answer; an approved command can look pending until the viewer sees proof.
- Always visible: sessions run with `-p` can end before their events are sent, so the inbox can miss them.
- A row type whose hook the host did not run in the background on the probed version is listed as "not observable on this host version", never as zero rows.
- Codex and OpenCode: "not reported by this host", never a zero.

### Question text

Off by default. It is shown only when both are on: the source switch of the companion (`agent-braid plugin notices --inbox-text on`) and the viewer flag `serve --inbox-text`. With either off, the text is dropped: at the source it never leaves the hook process, and at the viewer it is discarded before the row is stored.

When on, the text lives only in the inbox object in process memory, is returned only by `GET /pending` to a client with the read credential, and is destroyed with its row. It is never part of a Loom event, `/events`, `/snapshot`, a recording, a replay, an export, telemetry, a log line or standard output. Answers are never read.

Said plainly: with both switches on, every client that holds the Loom read cookie can read the question text. SPEC-093 REQ-005 rejects a Loom read credential at every interactive endpoint, so this is weaker than REQ-005. It is the exception the owner authorized in decision 18, and the [SPEC-093 note](../093-switchboard-pilot/amendment-proposal-req005-20261224.md) records it as that, limited to this inbox.

"Memory only" also binds the browser:

- Every `GET /pending` response carries `Cache-Control: no-store`.
- The page keeps inbox data only in script memory. It uses no `localStorage`, `sessionStorage`, IndexedDB, Cache API, service worker or cookie for it.
- Question text never enters the page title, a system notification, a URL, a download or the clipboard by an action of the page.

### Routes

| Route | Credential | Behaviour |
|---|---|---|
| `POST /hook/pending` | ingest bearer | Accepts one envelope of at most 16 KiB; the response body is always empty; an invalid envelope is refused with an empty body and counted |
| `GET /pending` | read cookie | Returns the rows, the overflow count and the absence statements as JSON, with `Cache-Control: no-store`. With both text switches on, the rows include question text |

Both keep the existing checks of REQ-004: loopback bind, `Host`, `Origin` and cross-site refusal, method and size limits.

## Requirements

- REQ-037: The viewer MUST accept pending-attention input only as the closed envelope on `POST /hook/pending`, MUST answer every request on that route with an empty body, and MUST keep refusing `PreToolUse`, `PermissionRequest`, `UserPromptSubmit` and `Stop` on `/hook/claude`.
- REQ-038: The inbox MUST show one row per pending matter with its type, tool name where present, session label, branch where known, waiting time and where to answer, ordered oldest first, and MUST show the number of pending rows in the page title.
- REQ-039: A row MUST be removed only by a later event that proves it is no longer pending, as listed in the lifecycle table; without such proof it MUST stay `pending` or become `unconfirmed`, and MUST NOT be shown as answered.
- REQ-040: Question text MUST NOT be stored or shown unless both switches are on, and when on MUST exist only in process memory and only in `GET /pending` responses; those responses MUST carry `Cache-Control: no-store`; the page MUST NOT put inbox data in web storage of any kind, and MUST NOT put question text in the page title or in a system notification.
- REQ-041: The inbox MUST state what it cannot see, MUST NOT present the absence of events as "nothing pending", and MUST show a host that reports nothing as absent, not as zero.
- REQ-042: The forwarder MUST exit 0 without output within 2 s by its own time limit whether the viewer is absent, running or stalled, MUST NOT queue or retry, MUST NOT delay or change a host session, and MUST run only from a background (`async`) hook: a handler the host does not run in the background is removed, never made synchronous.
- REQ-043: The inbox, its routes and the forwarder MUST NOT grant, deny or answer anything: no route has an effect on a host, no row is a control, and every inbox response carries `executionAuthorization: false`.
- REQ-044: The inbox MUST hold at most 256 rows and at most 2,000 characters of text per row, and MUST show the count of rows it could not hold.
- REQ-045: The envelope MUST NOT carry a path, `cwd`, tool input, tool output, a prompt, a message or a timestamp; identifiers MUST be salted on arrival; and a branch name MUST be sent only for a `cwd` inside a registered workspace.
- REQ-046: The forwarder MUST read the ingest token only from its owner-only file, MUST send it only to `127.0.0.1`, and MUST NOT place it in an argument, an environment value, a log or any output.

## Acceptance scenarios

**SC-037:** Given envelopes that are valid, that carry an extra field, that exceed 16 KiB and that name an event outside the four, and given a `PreToolUse` payload posted to `/hook/claude`, when they are posted, then only the valid envelope creates a row, every response body is empty, and `/hook/claude` refuses the payload as before. Covers REQ-037.

**SC-038:** Given three envelopes received at known intervals for a question, an approval and a turn end in three sessions, when `GET /pending` is read and the page is rendered, then three rows appear oldest first with the correct type, session label and waiting time, and the page title shows 3. Covers REQ-038.

**SC-039:** Given a `question` row, when a `PostToolUse` with the same tool-use identifier arrives, then the row is removed; when instead a different event from the same agent arrives, then the row becomes `unconfirmed`; when nothing arrives for an hour, then it is still `pending`; and no state or text contains "answered". Covers REQ-039.

**SC-040:** Given a question whose text holds a sentinel, when it is posted with each of the four combinations of the two switches, then the sentinel is returned by `GET /pending` only with both on, and in all four it is absent from the runtime directory, the telemetry store, `/snapshot`, `/events`, a recording, an export and the process output; every `GET /pending` response has `Cache-Control: no-store`; a static scan of the page sources finds no use of `localStorage`, `sessionStorage`, `indexedDB`, `caches`, a service worker registration or `document.cookie` in the inbox code; and given the page loaded in a browser with a fresh profile directory, both switches on and the system notification enabled, when the row is shown and the browser is closed, then the page title and the notification body never held the sentinel and a search of every file of that profile directory finds no match. Covers REQ-040.

**SC-041:** Given a viewer that has received Loom events from session A but no envelope, an envelope from session B, and nothing from a Codex host, when the panel is rendered, then A shows "No inbox connection with this session", B shows its row, Codex shows "not reported by this host", and the text "nothing pending" appears nowhere. Covers REQ-041.

**SC-042:** Given no viewer, a running viewer and a listener that accepts and never answers, when the forwarder runs, then it exits 0 with empty output within 2 s in all three, and no file is created; and given the companion's built `hooks.json`, then every handler that runs the forwarder carries `async: true`. Covers REQ-042.

**SC-043:** Given the route table and the page, when they are inspected, then no route accepts an answer, an approval or a denial, no row has a control that sends anything to a host, and every `GET /pending` response has `executionAuthorization` false. Covers REQ-043.

**SC-044:** Given 300 envelopes for distinct matters and a text of 5,000 characters, when they are posted, then 256 rows are held, the overflow count is 44, and the stored text has at most 2,000 characters. Covers REQ-044.

**SC-045:** Given hook inputs with sentinels in `cwd`, `tool_input`, `tool_response`, the prompt and the notification message, in a registered and in an unregistered workspace, when the forwarder builds the envelope, then no sentinel is in the posted body, the branch is present only for the registered workspace, and two viewer runs give different stored identifiers for the same session. Covers REQ-045.

**SC-046:** Given a running viewer and a process listing taken while the forwarder runs, when arguments, environment and output are searched for the token, then there are zero matches, and a forwarder pointed at a non-loopback address sends nothing. Covers REQ-046.

**SC-047 (acceptance on a host):** Given three Claude Code sessions in an isolated profile with the companion enabled, one waiting for an approval, one waiting for an answer to a question whose text holds a sentinel, and one that has finished its turn, when the viewer is open, then three rows appear with the correct type and session; when each matter is answered in the host, then each row is removed or becomes `unconfirmed` without any action in the viewer; when the viewer is closed and the same three situations are repeated, then no session is delayed compared with a run without the companion; and the sentinel is found nowhere on disk under the isolated profile, the Agent Braid data and runtime directories and the browser profile directory used for the viewer. The host's own session transcript holds the question by the host's design, is host-owned storage, and is outside this search. Covers REQ-038, REQ-039, REQ-040, REQ-042.

## Tasks

- [ ] T089 (REQ-037 SC-037 REQ-040 SC-040 REQ-043 SC-043): Independent review of this amendment and of the ADR 0051 draft by a Claude Fable agent that did not write them, together with the separate [SPEC-093 REQ-005 proposal](../093-switchboard-pilot/amendment-proposal-req005-20261224.md). A first review (revision r1) agreed narrowly: question text is covered by decision 18 as an exception limited to this inbox, and the scope sentence of the first SPEC-093 proposal was refused. This task writes the dated record of that check. If the record refuses showing question text, T092 is dropped and the inbox ships without text. Output: a dated decision record that names both models. Dependencies: none.
- [ ] T090 (REQ-037 SC-037 REQ-039 SC-039 REQ-042 SC-042 REQ-044 SC-044 REQ-045 SC-045 REQ-046 SC-046): Test first, then implement the inbox state machine, the two routes and the forwarder. The empty-body guarantee is extended to the new hook route, and the route contract table and its test gain the two routes. Files: `agent_braid/view_inbox.py`, `agent_braid/view_forward.py`, `agent_braid/view_serve.py`, `agent_braid/view_cli.py`, `agent_braid/view_hooks.py`, `tests/test_view_inbox.py`, `tests/test_view_forward.py`, `tests/test_view_serve.py`, `tests/test_view_cli.py`, `tests/test_view_boundaries.py`. Dependencies: T089; SPEC-094 T002 for the proof events.
- [ ] T091 (REQ-038 SC-038 REQ-041 SC-041 REQ-043 SC-043): Test first, then implement the inbox panel: rows, order, title count, absence statements in English and Spanish, and the opt-in system notification. Both page test stubs learn the new fetch. Files: `integrations/agent-braid-view/web/inbox.js`, `integrations/agent-braid-view/web/index.html`, `integrations/agent-braid-view/web/loom.js`, `integrations/agent-braid-view/web/strings.js`, `integrations/agent-braid-view/web/style.css`, `tests/test_view_web_behaviour.py`, `tests/test_view_web_bundle.py`. Dependencies: T090.
- [ ] T092 (REQ-040 SC-040): Test first, then implement question text behind `serve --inbox-text` and the source switch, with `Cache-Control: no-store`, no web storage, no text in the title or in notifications, and the sentinel test of SC-040 including the browser profile search. Files: `agent_braid/view_inbox.py`, `agent_braid/view_forward.py`, `agent_braid/view_cli.py`, `tests/test_view_inbox.py`. Dependencies: T090; T089 did not refute the text.
- [ ] T093 (REQ-037 SC-037 REQ-041 SC-041): Apply the text edits this amendment requires: the sentence in REQ-005, the Security and privacy section, `contracts/ui-security-privacy.md` (decision events, data minimization, never-retained list, deviation table), rule 4 of `contracts/host-parity.md`, the surfaces matrix, `docs/tooling/VIEWER.md`, and the scenarios in `assurance.json`. Dependencies: T090, T091.
- [ ] T094 (REQ-038 SC-047 REQ-039 REQ-040 REQ-042): Host acceptance of SC-047 in an isolated profile, each session counted in the shared ledger. Record a receipt with the host version, counts and booleans only. If it is not met, publish the negative with its figure and open an issue with what is missing; the beta candidate is not frozen without one of the two. Dependencies: T091, T092 or its recorded drop; SPEC-094 T010.
- [ ] T095 (REQ-045 SC-045 REQ-046 SC-046): Security review of the routes, the forwarder and the page by a Claude Fable agent that wrote none of them, given the diff only. No critical or high finding stays open. Dependencies: T092, T093.
- [ ] T096 (REQ-041 SC-041): Record what Codex and OpenCode emit for pending attention, from their documentation and from one observation each if the session budget allows; until then both show "not reported by this host". Dependencies: T094.

## Security and privacy

- The viewer still takes no part in a host decision (REQ-037, REQ-043).
- Question text is double opt-in and memory only, in the viewer process and in the browser (REQ-040). With both switches on, the Loom read cookie is enough to read it. Answers are never read.
- The envelope is reduced at the source, before anything leaves the hook process (REQ-045).
- The ingest token stays out of arguments, environment and logs (REQ-046).
- Residual risk, already recorded in ADR 0032 for the existing hooks: if the viewer has stopped and another local process holds its port while a stale owner file remains, that process receives the envelope and the bearer token. The envelope is small and text-free unless the user turned text on; the forwarder exits when no owner file exists. T095 reviews whether the owner file should be checked more strictly.

## Risks and assumptions

- Assumption: plugin `async` command hooks fire for the four events (SPEC-094 probe P4). If one does not, its handler is removed and the row type is shown as not observable on that host version.
- Risk: the host enforces no timeout on `async` hooks and kills them at the end of a `-p` run, so the forwarder's own limit is the bound and non-interactive runs can lose events (REQ-042).
- Assumption: the proof events of the lifecycle table exist as documented (SPEC-094 probe P9). Unobserved ones are removed from the table.
- Risk: without the existing viewer hooks, approvals have no exact proof, so approved long commands look pending until the turn ends (REQ-039). The panel says so (REQ-041).
- Risk: decision 16 limits the companion to four events, so `PostToolUse` and `SessionEnd` reach the inbox only if the user has set up the viewer's own hooks. More rows end as `unconfirmed` without them.
- Risk: a background browser tab polls late, so the title count can lag (REQ-038).
- Risk: branch names are repository text. They are shown as text under the free-text rule and never interpreted (REQ-045).

## Open questions

- OQ-A (independent reviewer, T089): does decision 18 cover showing question text in the Loom page although SPEC-093 REQ-005 excludes question text from Loom? The review of revision r1 answered: yes, as an owner-authorized exception limited to this inbox and recorded as a dated note in SPEC-093; no, as a narrowing of REQ-005. See the separate proposal. T092 stays blocked until T089's dated record exists.
- OQ-B (probe, SPEC-094 T002): which events after an answer, a denial and an interrupt can serve as proof?
- OQ-C (owner, after the first version): answering from the panel, reusing the SPEC-093 guarantees. Not part of this amendment. Permission approvals stay in the host in every version.
