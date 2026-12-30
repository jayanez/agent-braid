# Activity viewer UI, security and privacy contract (draft)

This is the "Embedded visual interaction" contract that SPEC-039
[program](../../039-ai-tooling-program/program.md) requires before any embedded
or host-native view. It binds VIS.1. Later VIS tracks start from it but each needs
its own boundary review where it widens a route, an origin or a credential (see
[Later surfaces](#later-surfaces)).

## Authority and effect

- The viewer is read-only. No route, message, button or keyboard action executes,
  schedules, retries, cancels, grants, writes to a repository, registry, run
  directory or host configuration, or calls an Agent Braid command with effects.
- The viewer never takes part in a host decision. Hook routes accept only
  observational events and every response to a hook route has an empty body, so a
  host cannot read an approval, a denial, a rewritten input or a continuation
  instruction from it. Decision events (`PreToolUse`, `PermissionRequest`,
  `UserPromptSubmit`, `Stop` and any event not listed below) are refused on `/hook/claude`.
- The pending-attention inbox ([amendment of 2026-12-24](../amendment-inbox-20261224.md)) is told that
  an agent waits for a person through `/hook/pending`, which accepts a reduced envelope and never a hook
  payload. It notifies only: no route, row or button answers, approves or denies, and its responses to
  the sender are always empty.
- Every event carries `executionAuthorization: false`. A rendered class, colour or
  counter is never an authorization, a guarantee, a safety ordering or permission
  to interleave work.

## Network boundary

- Bind to `127.0.0.1` or `::1` only, on an OS-assigned port unless the user passes
  `--port`. No `0.0.0.0`, no remote listener, no outbound connection. Access
  logging is disabled. One viewer module uses the network: the server (`view_serve.py`).
- What Agent Braid itself sends to a viewer does not use the port. It goes through [the private socket](#the-private-socket) (2026-12-29).
- Credentials (each at least 128 bits from `secrets`, valid for one server
  session, with separate rights):
  - **Open code.** Printed once at start as `http://127.0.0.1:<port>/open?code=<c>`.
    The first valid request exchanges it for an `HttpOnly; SameSite=Strict; Path=/`
    session cookie, a view key and an answer key, and answers `200` with the page; the code is then invalid. The cookie is
    named `braid_view_<port>` (the viewer's own port), because browsers share cookies
    across loopback ports and two viewers must not overwrite each other's session.
    The cookie grants read routes only, and alone it opens only the page files.
  - **View key** (2026-12-29, finding Q1 of the
    [review of the question text](../../../docs/development/plans/security-review-question-text-20261229.md)). A browser sends the
    cookie to every port of the same host name, so the server of any page that the user opens at `127.0.0.1` receives it, also one of another
    user of the computer. `HttpOnly` and `SameSite=Strict` do not prevent that. So every route with observed data needs a
    second secret, 256 new random bits for each opened link, in the header `Agent-Braid-View-Key`. It is only in the page that answers the open
    code, in `<meta name="view-key">`; `GET /` never has one, so the cookie cannot obtain it. The page takes it out of the document, replaces the
    address with `/`, and keeps the key in `sessionStorage`, which belongs to one tab and one origin with its port. It is never in a cookie, an
    address or a log. The server accepts any live key with any live cookie, because a second link in the same browser replaces the cookie of every
    tab. [What it does and does not do](#the-view-key).
  - **Answer key** (2026-12-29). The same for the other direction: 256 more random bits for each opened link, which come and stay as the view key
    does (`<meta name="answer-key">`, `sessionStorage`), and which the page never sends. Every answer to a request of the page for `/snapshot`, `/events`,
    `/pending`, `/v1/usage` or a frame, with a valid cookie and view key, has it in the header `Agent-Braid-Answer-Key`. The page uses no answer to the
    first four without it. [What it does and does not do](#the-answer-key).
  - **Open code on demand** (amendment 2026-11-05, VIS.1d T067). The owner can ask a
    running viewer for a new open code with `agent-braid view open`, so another browser
    can open it without a restart. Such a code is single use and expires 120 seconds
    after it is issued. At most 4 issued codes are pending at once; the oldest is
    dropped beyond that. Each exchange of any open code creates its own read cookie
    value, view key and answer key, so a browser that opened the viewer earlier stays connected. At most 8 such
    sets are valid at once; the oldest is dropped beyond that. The read cookie
    never mints a code, and the page has no control that does.
  - **Owner token** (amendment 2026-11-05, VIS.1d T067). New at every start and written
    to `<runtime dir>/view-owner-<port>`, created exclusively with mode 0600. The viewer
    holds an exclusive lock on the file for as long as it has the port, and removes the
    file when it stops, also on `SIGTERM` and `SIGHUP`. A file whose lock is free is stale:
    nobody uses it, and the next start removes it when it is a safe file of the user that
    says that its viewer locks it (its second line). A file without that line, from an
    older version, is not used and not removed, except by the viewer that has bound its
    port ([owner file](../amendment-inbox-20261224.md#the-owner-file-and-its-lock), 2026-12-25).
    With `--inbox-text` the file has a third line that says so, for the inbox sender (2026-12-29).
    The token is sent only by
    `agent-braid view open` as `Authorization: Bearer <token>` on the private socket, after
    the connection is open and the lock was seen held again. It
    grants only the open-code route: it cannot read and cannot ingest. It is never printed, never put in a URL and never written into host configuration.
  - **Ingest token.** Kept in a file with owner-only permissions in a per-user
    runtime directory. At start an existing file is reused when it is a regular file
    (no symbolic link, one link) owned by the user, mode 0600, holding one well-formed
    token; otherwise, with `serve --rotate-token`, or when an earlier viewer ended
    without cleaning up, a new token is written to a file
    created exclusively and moved into place. The file is kept when the viewer stops,
    so hosts that read it once keep working across restarts (amendment 2026-11-04 in
    the spec). The start text says whether it was reused or is new. It is sent as `Authorization: Bearer <token>`. It grants ingest
    routes only and cannot read. It is never printed, never put in a URL and never
    written into host configuration; printed configuration reads it from the file.
    The printed Claude Code hooks (amendment 2026-11-04b) are commands that read the
    file at every call and pass the token to the request on the private socket only inside the
    hook process: never in the settings, in argv, in the environment or in output,
    and never to the network. The hook command always exits 0 and prints nothing.
    The inbox sender reads the file in the same way for each envelope (below).
- Allowed `Host` values are exactly `127.0.0.1:<port>`, `[::1]:<port>` and
  `localhost:<port>`. A request whose `Origin`, when present, is not the same
  loopback origin, or whose `Sec-Fetch-Site` is `cross-site`, is refused. OTLP and
  hook posts from host processes carry no `Origin` and must carry the ingest token.
- Response headers on every response: `Content-Security-Policy: default-src 'self';
  script-src 'self' 'sha256-<import map>'; style-src 'self'; img-src 'self' data:;
  connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self';
  require-trusted-types-for 'script'`, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: no-referrer`, `Cache-Control: no-store`. The `<import map>`
  hash is the SHA-256 of the single inline import map in `index.html`, which has the
  hashes of [the 3D code](#the-answer-key). A `<meta>`
  copy of the policy, if present for file-based viewing, omits `frame-ancestors`,
  which browsers ignore in meta.
- Bodies: OTLP at most 1 MiB, hooks at most 256 KiB, inbox envelopes at most 16 KiB, a `Content-Length` is
  required, and only the identity content encoding is accepted. JSON parsing
  refuses duplicate members, non-finite numbers (including overflowing literals
  such as `1e400`) and depth beyond 64, checked without recursion.
- At most 8 Server-Sent Events subscribers (each receives a heartbeat every 15
  seconds and is dropped when it cannot be written), at most 32 concurrent
  connections on the port, as many again on the private socket, and a 10-second socket timeout. The timeout also bounds the whole request: reading
  the request line, headers and body stops at one 10-second deadline, so a client that sends one
  byte at a time does not keep a connection slot. Up to 32 connections wait to be accepted
  (2026-12-29): the page asks for all its modules at once, and a reset one leaves it without a script.

### The private socket

Any user of the computer can connect to a port, and can listen on one when the viewer has stopped. So `/hook/claude`, `/hook/pending` and
`/v1/open-code` are served on a socket file, `view-ingest-<port>`, in the runtime directory, and not on the port (2026-12-29, findings I1, I2, I7
and the second half of I4 of the [table](../../../docs/development/plans/security-rest-20261229.md)). That directory belongs to the user and gives
nobody else any access, and the socket has mode 0600, so no other user can connect to it, put one there or replace it. All of it rests on that directory, so:

- **What private means** (`private_place.private`): the owner is the user, the mode is 0700, on macOS no access list lets another user do anything, and the
  volume does not ignore ownership. macOS gives a new directory the list of the one above it, whatever its mode. `view serve` does not start with a directory that
  others can use, the inbox sender sends nothing, and `view open` and `view env` refuse and say what to do. An entry that denies, as macOS puts on every home, is no reason.
- **The printed hook looks at the owner and the mode, and not at a list,** which its one line cannot read. `view env` prints no hook for a directory with such a list and no viewer
  starts there, but somebody can add one later. So the hook also looks at the owner of the socket file before it connects, and sends nothing to one of another user (2026-12-29).
  What stays: with a list that lets him do it, another user can move a socket between that look and the connection, or read the token. A hook that was printed earlier does not look; print it again.

- **The senders** are the inbox sender, `agent-braid view open` and the hooks that `view env` prints. None of them opens a network connection. Each one
  checks that the directory is not a link and is private, the hook as said above, makes it its working directory and connects to the name alone.
  So it reaches the directory that it checked, and the length of the path does not matter.
- **The viewer** makes the socket in its turn to start, when it has the port and before its owner file sends anybody there. A socket with that name is
  left over, because the name has the port, and is removed. Anything else there stops the start and stays. A stop removes the socket first and then the owner
  file. After a kill nothing listens on it, and the next start removes it with the owner file that proves the end.
- **A burst.** A socket file turns a connection away at once when its queue is full, where a port lets it wait. The queue has 128 places, and the inbox sender and
  `view open` ask again every few milliseconds until their time is over. They send nothing before they are connected. The printed hook asks once, so beyond
  128 waiting connections its event is lost. As on the port, one connection more than the 32 that are served at once gets `503`.
- **The credentials stay.** Who can connect can usually read the tokens too; they still stop a program of the user that may connect and may not read files.
- **On the port** the three routes answer `410` to a sender with the right credential, read no body, and `/pending` then has the statement `earlierHooks`: the page says
  that the hooks must be printed and merged again. Any other sender gets `404`, so another user cannot make the page say it.
- A viewer on `::1` has no owner file and no private socket. No command starts one.

It does not stop a process of the same user, which can read both tokens and take the place of the socket. A container that shares the runtime directory and
runs as the same user is such a process; another user there is not. It does not cover the port: any user can still keep the page from loading by holding its
32 connections, and [what the user makes the host export](#data-minimization) goes there.

| Sender | Viewer | What happens |
|---|---|---|
| this version | this version | through the socket |
| hooks printed by 0.1.0-alpha.10 or earlier | this version | `410`; the page says what to do. The hook exits 0 |
| hooks printed by 0.1.0-alpha.10 or earlier | stopped | as before: whoever has the port receives the payload and the ingest token. Only new hooks end this |
| inbox sender of 0.1.0-alpha.10 | this version | `410` and the page says it; with `--inbox-text` it does not know the owner file and sends nothing |
| `view open` of 0.1.0-alpha.10 | this version | `410`; with `--inbox-text`, "no running viewer found". No link |
| this version | 0.1.0-alpha.10 | nothing is sent: there is no socket. The inbox sender gives `unreachable`, `view open` says that the viewer must be started again |
| this version | 0.1.0-alpha.10, on the port of a viewer of this version that was killed and whose socket is still there | nothing is sent. On macOS this looks like a full queue, so the inbox sender waits for its limit and gives `timeout` |

### The view key

| Case | What happens |
|---|---|
| Reload of the tab, or a tab that the browser restores or duplicates | it works while the viewer runs: the browser keeps `sessionStorage` with the tab |
| A new tab at `http://127.0.0.1:<port>/` | the page files and nothing else; it says that `agent-braid view open` gives a new link |
| A second link in the same browser | both tabs work |
| Another browser | it needs its own link and gets its own cookie and key |
| The viewer stops or starts again | every cookie and key is void |
| Storage is blocked in the browser | it works until a reload |
| Another local web server with the cookie, taken before or after the page was opened | page files. `/pending`, `/snapshot`, `/events`, the frames and `/v1/usage` answer `404` |
| A page of another port | it cannot frame the viewer (`frame-ancestors`), cannot send the header (the browser first asks, and a foreign `Origin` gets `403`) and cannot read an answer. `/open` without a code gives nothing |

What it does not stop:

- A process of the same user, which can read the owner file and ask for a link.
- A page that was served from the **same port** before the viewer had it. It is the same origin. A tab of it that is still open reads what the
  cookie alone reads, but not the `sessionStorage` of another tab. A service worker that it registered would answer for the viewer and read
  everything. The viewer takes a random port unless `--port` is given; with a fixed port, do not open pages of other programs on that port.
- The browser itself: it can write `sessionStorage` to its profile on disk. The key is worth nothing once the viewer has stopped, and question text is not there.

### The answer key

A page can stay open after its viewer has stopped, and it keeps asking the port. Any user of the computer can listen there by then. Until 2026-12-29 the page
showed what such a program answered: its rows under "The agent asks", its model of the work, and the badge "live".

| Case | What the page does |
|---|---|
| An answer without the answer key, or with another one: another program, a viewer that was started again on the port, or a viewer that dropped the keys of this page | it uses nothing of the answer, also not its status, ends for good, and says how to get a new page. The rows stay without their texts, marked as out of date |
| No answer | it asks again, less and less often, as before |
| `503` without the key: the viewer answers it before it reads the request, when 32 connections are open | the same as no answer. Ending would let any user of the computer end the page |
| A tab without both keys: a new one, or one with the page of an earlier version | it asks nothing and says that the tab is not open |
| A second tab, or a second link in the same browser | each one has its own two keys |

All that the page asks goes through one function (`ask` in `session.js`): `/snapshot`, `/events`, `/pending`, `/v1/usage` and, once, the file of the 3D map. The viewer puts
the key in every answer to a request that has the read cookie and the view key; the requests with which a browser loads a page have no view key.
The key is never in an address, a request, a log or an error.

**The code of the 3D map** (2026-12-30) is the only code that an open page loads. It is loaded when somebody chooses the map or opens the page at it, as decision 6 of the
2026-11-04 amendment of [ADR 0033](../../../docs/adr/0033-vendored-threejs-mit-boundary.md) says. A page cannot look at a header of the answer to an import, so there are two steps:

1. The page asks for `/web/braid-scene.js` with `ask`. An answer of somebody else ends the page, and nothing is imported. Without an answer, or with a `503`, nothing is imported either, and
   the map is not available until the page is loaded again.
2. It imports the file. The import map in `index.html` has, in its `integrity` member, the SHA-256 of this file and of the three modules that it brings (`three.module.js`, `three.core.js`
   and `OrbitControls.js`). The browser runs none of them when its bytes are others, whoever sent them. The map came with the page, and the policy allows it by its hash as before.

A browser knows `integrity` in an import map from Chrome 127, Edge 127, Firefox 138 and Safari 18 ([compatibility data of MDN](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/script/type/importmap),
read on 2026-12-30). An older one ignores it and has the first step only. **What stays open there:** the viewer stops, and another program takes the port, between the answer to the
first step and the last of the four files that follow it. What that program sends then runs in the page. The map is offered there all the same: another user cannot stop the viewer, so he cannot choose that
moment, and no function tells a page whether the browser knows `integrity`. To find out, each page would have to import a file with a wrong hash.

There is another way, which is not taken. Between the two steps the page could add a `<link rel="modulepreload">` with the hash for each of the four files, and import only after all of them had loaded.
Chrome 66, Edge 79, Firefox 115 and Safari 17 know that link (same data), so it could make the gap smaller in most of the older browsers. Not in all: Firefox 108 and Safari 16.4 know import maps and not that link.
It would be more code, only for browsers that in December 2026 are more than a year and a half old, and it was not tried in any of them.

Nothing else is loaded after the page is open. The style sheet names no other file, the icon is in the page, and there is no frame, image, font or worker; a test holds this
for the first-party files. The vendored modules can load images and files when they are told to, and `braid-scene.js` never does.

What it does not stop:

- **Loading.** `GET /`, the page files and `/open` come from whatever has the port. A reload, or a link that is opened after the viewer has stopped, shows what that program sends,
  and its scripts run in the origin of the viewer. They can read both keys of that tab, which are worth nothing by then. A new link from `agent-braid view open` is of a viewer that runs.
  The page files that a page asks for while it loads are the same case.
- **What was sent before.** The program sees the cookie, the view key, the number of the last event and the names of used controls in the requests that reach it, until the page has ended.
  A program that answers only `503`, or accepts requests and never answers, does not end the page, so it can see these for as long as the tab is open. The keys are worth nothing by then.
- **A page of the same origin** in another tab, a service worker, and a process of the same user: as for [the view key](#the-view-key).

### Inbox sender

`view_forward.forward(envelope, deadline)` posts one envelope to `/hook/pending` (inbox amendment, T090). It is
called inside a hook process, so it never raises, prints or writes anything, and it never waits past the deadline of
its caller. It opens at most one connection, to [the private socket](#the-private-socket), and sends at most one request: no second try and no queue
of its own. While the queue of the viewer is full it waits for a place, until the deadline.
It opens no network connection. The response is used for the code only.

| Situation | Code | What leaves the process |
|---|---|---|
| No runtime directory, one that is not private to the user, or no safe `view-owner-<port>` file that a running viewer holds locked | `no-viewer` | nothing |
| More than one such file | `several-viewers` | nothing |
| The lock is no longer held once the connection is open | `no-viewer` | a connection without a byte |
| `view-ingest-token` missing or not a safe owner-only file | `no-token` | nothing |
| Not the closed envelope, or a body over 16 KiB | `invalid` | nothing |
| A viewer runs and nothing listens on its private socket: it is of an earlier version. On macOS a socket file that nobody listens on gives `timeout` | `unreachable` | nothing |
| The other side answers anything but `204`, or breaks the connection | `refused` | the envelope and the ingest token |
| The deadline passes, also while the queue of the viewer is full | `timeout` | nothing, or the envelope and the ingest token |
| The other side answers `204` | `sent` | the envelope and the ingest token |
| Any other error | `internal` | as far as it got |

A `text` leaves only when the owner file of the viewer has its third line, which a viewer with `--inbox-text` writes; for any other viewer the
envelope leaves without it. The sender reads that line from the file whose lock it looks at before and after it connects, so the viewer that answers is
the one that wrote it. Until 2026-12-29 the envelope went to the port, and a viewer first had to prove that it held the owner token. The socket stops
what that proof stopped, and also the relay that it did not stop, so the proof was removed.

### Refusal statuses

| Condition | Status | State change |
|---|---|---|
| Unknown path, missing or wrong credential, reused open code | 404 | none |
| Read cookie without a valid view key on a route that needs it | 404 | none |
| The right credential on the port for a route of the [private socket](#the-private-socket) | 410, empty body | none; for a hook route `/pending` says that an earlier sender posted |
| Read credential on an ingest route or ingest credential on a read route | 404 | none |
| Any credential other than the owner token on the open-code route | 404 | none |
| A body on the open-code route | 413 | none |
| A usage body that is not exactly `{"event": <closed name>}` | 400 | none |
| Method not allowed on a known path | 405 | none |
| Foreign `Host`, foreign `Origin` or cross-site `Sec-Fetch-Site` | 403 | none |
| Decision hook event | 403, empty body | none |
| Malformed JSON, duplicate members, non-finite number, excessive depth, schema violation | 400 | none |
| Missing `Content-Length` | 411 | none |
| Body over its limit | 413 | none |
| Content type other than `application/json` or a content encoding other than identity (ingest) | 415 | none |
| Ninth subscriber or connection limit reached | 503 | none; the second is answered before the request is read, so without the answer key |
| An inbox envelope outside its closed shape, a raw hook payload included | 400, empty body | none; counted in memory and shown in `/pending` |
| An internal failure while handling an inbox envelope | 503, empty body | none |
| Per-kind cap reached on ingest | 503 | input beyond the cap is not stored; one `stream-truncated` gap |

A wrong credential returns 404 so the route space is not revealed. Every response
on a hook route, including a refusal, has an empty body. Host verification T030
records whether the installed Claude Code treats these responses as non-blocking.

## Routes

| Method | Route | Credential | Effect |
|---|---|---|---|
| GET | `/open?code=<c>` | open code | sets the read cookie and answers `200` with the page, its view key and its answer key (2026-12-29; before, `303` to `/`) |
| GET | `/` and `/web/<file>` | read cookie | static bundle, without a key; only the first-party files the viewer lists (`BUNDLE_FILES`, pinned to the source bundle by a test); the vendored files by the vendor manifest below |
| GET | `/events` | read cookie and view key | SSE, resumes from `Last-Event-ID` |
| GET | `/snapshot` | read cookie and view key | current viewer model and the dropped-attribute names inventory |
| GET | `/pending` | read cookie and view key | the pending-attention inbox: its rows, the count it could not hold and codes for what it cannot see (inbox amendment, 2026-12-24); question text only with `serve --inbox-text`. Until 2026-12-29 the cookie alone gave the rows without text |
| GET | `/frame.svg`, `/frame.txt` | read cookie and view key | pure frame rendering |
| POST | `/v1/logs`, `/v1/metrics` | ingest token | planned (VIS.1b): OTLP HTTP/JSON ingest, append to memory. `view serve` registers no handler, so today every `POST` gets `404`, with the right token too |
| POST | `/hook/claude` | ingest token | private socket: observational Claude Code hook ingest, empty response body |
| POST | `/hook/pending` | ingest token | private socket: one reduced envelope of the pending-attention inbox (at most 16 KiB), `204` or a refusal, always with an empty body |
| POST | `/v1/open-code` | owner token | private socket: issues one open code (single use, 120 s) and answers `{"url", "ttlSeconds"}`; no body accepted |
| POST | `/v1/usage` | read cookie and view key | body `{"event": "<name>"}` with one closed UI interaction name (at most 256 bytes); `204`, no state change in the viewer; counted only when `view serve --telemetry local` (added 2026-11-05) |

Any other path returns 404 without state change, and so does every route of the port on the private socket. VIS.1 has no route that accepts
loom lines from another process and no Codex `notify` or hook route (VIS.3).

## Verification status

`source.verification` is assigned by the viewer when it ingests an event and is
never taken from a file or a post:

- `rehashed`: an adapter read the artifact under a root the user named and the
  `evidenceRef` hash was computed by this viewer session;
- `derived`: the viewer derived the event from rehashed events (a grant expiry);
- `unverified`: every replayed event and every host-reported event (OTLP, hooks).

Unverified crossings and gate results carry a distinct unverified marker in every
view and are never counted as verified facts.

## Data minimization

Canonical allowlist (the only attributes whose values are kept), applied at every
OTLP level (resource, scope, log record, metric data point and exemplar):

- Claude Code OpenTelemetry: `model`, `cost_usd`, `input_tokens`, `output_tokens`,
  `cache_read_tokens`, `cache_creation_tokens`, `duration_ms`, `session.id`,
  `prompt.id` (salted, used only to group a turn), `tool_name`, `decision`, `query_source`.
  Host verification T030 found no `agent_id` or `parent_agent_id` attribute in Claude Code
  OpenTelemetry, so subagent attribution comes from the hook `agent_id` below.
- Codex OpenTelemetry: the per-turn token usage attributes (input, cached input,
  output, reasoning output, total), `model`, conversation and thread identifiers
  (salted). Exact names are pinned by host verification T031; until then unpinned
  names produce `shape-unpinned`.
- Claude Code hooks: `hook_event_name` (observational events `SessionStart`,
  `SessionEnd`, `SubagentStart`, `SubagentStop`, `PostToolUse` only), `agent_id`,
  `agent_type`, `session_id`, `tool_name`, `tool_use_id` (identifiers salted), and
  `duration_ms` on `PostToolUse` only (T062, 2026-11-04: the T030 receipt names it and the
  owner accepted that evidence when closing T053; only a JSON integer from 0 to 86,400,000 is
  kept, as the in-memory `toolDurationMs`, and any other shape is dropped with one
  `shape-unpinned` gap; on any other event the name is inventoried as dropped). Pinned from the
  T030 receipt. An HTTP `SessionStart` was not delivered under `claude -p`, so nothing
  depends on it: a strand opens on the first event that mentions it. A strand that was
  closed stays closed: an event that would continue it adds one `shape-unpinned` gap naming the
  strand instead of activity, and a repeated `SessionEnd` or `SubagentStop` adds nothing. At most
  1,024 strand identifiers are tracked; beyond that no new strand opens and one
  `stream-truncated` gap says so. Every other payload
  name (for example `tool_input.*`, `tool_response.*`, `last_assistant_message`, `cwd`,
  `transcript_path`, `agent_transcript_path`, `scratchpad_dir`, prompt fields) is dropped and
  only its name enters the dropped-attribute inventory.
- Inbox envelopes on `/hook/pending` (a closed shape; one unknown field refuses the envelope):
  `v`, `handler` (`H3` to `H6`), `event`, `notificationType` (one of eight registered types), `toolName`
  (at most 128 letters, digits, `_`, `.`, `-`), `branch` (free-text rule), `sessionId`, `toolUseId` and
  `agentId` (salted on arrival with the key and input form of `/hook/claude`), and `text` on `H4` only:
  the question strings of an `AskUserQuestion` call, discarded on arrival unless `view serve --inbox-text`
  is on. When it is on, line breaks and tabs become spaces, the text is cut to 2,000 characters, and a
  text that still breaks the free-text rule, or that has a character nobody sees (U+00AD, U+061C, U+200B, U+200E, U+200F, U+2028, U+2029, U+2060 to U+2064,
  U+206A to U+206F, U+FEFF, U+E0000 to U+E007F; not the joiners U+200C and U+200D), is dropped and its row says that it was not kept. The inbox also compares the salted `tool_use_id` of an accepted
  `PostToolUse` with the call of an open question. At most 256 rows are held, the oldest are kept and the
  rest are counted; at most 256 salted session identifiers are remembered to say which sessions never
  reported.
- Host stream events (`claude -p` stream-json, `codex exec --json`): event type,
  usage counts, model and identifiers (salted); every message, prompt, tool input
  and tool output field is dropped before any other processing.

Rules:

- Never retained: prompt or message text (with one exception that is off by default: the question text of
  the inbox, in memory only, see the deviations below), an answer to a question, OTLP log bodies, tool input, tool output,
  file content, `transcript_path`, user e-mail or account identifiers,
  organisation identifiers, terminal type, absolute timestamps.
- Kept string values are at most 256 characters and follow the free-text rule: no
  C0 or C1 control character, no DEL and no bidirectional override.
- Identifiers are replaced by `HMAC-SHA256(sessionSalt, value)` truncated to 16 hex
  characters. The salt lives in memory for one server session.
- Names of dropped attributes (never their values) are kept in an in-memory
  inventory of at most 256 names of at most 64 characters, shown in `/snapshot`
  for host verification and never exported. Nothing below `tool_input` and `tool_response` of an
  `AskUserQuestion` call is inventoried, because the host uses the questions as keys there (2026-12-29). For any other
  tool, a key of an object that looks like a name (letters, digits and `_`) is taken for one.
- Time is `relMs` from a monotonic clock started with the server.
- `evidenceRef.path` is relative to the root the user named, with no `..` segment
  and no drive prefix; absolute paths are kept only in memory for the evidence
  panel. Default export also replaces absolute-path-like values in every other
  string field with a fixed marker.

What the minimization does not cover: a hook still sends its full payload to the
viewer before the viewer drops fields; since 2026-12-29 it goes to the private socket, where
nobody else can receive it. An exporter of the host that the user points at the loopback port sends its full payload there, and the viewer
takes none of it today: `/v1/logs` and `/v1/metrics` are planned (VIS.1b) and answer `404`. Whatever
process listens on that port receives it; if the viewer is not running and another process,
also one of another user, holds the port, the host sends its telemetry and the ingest token to that process. That is code
of the host and a setting of the user. Agent Braid prints no such setting, and this version has no handler for it.

The inbox sender, `view open` and the printed hooks send nothing without a viewer: they connect only to
[the private socket](#the-private-socket). What was left before 2026-12-29, a process that takes the port of a killed viewer and a container that
shares the runtime directory and not the network, no longer receives anything from them.

### Deviations from the never-collect list

The SPEC-057 never-collect list and the [telemetry policy](../../../docs/tooling/TELEMETRY.md)
govern telemetry about Agent Braid commands. The viewer writes no telemetry, but
it holds the following categories outside that policy, under owner decision D4:

| Category | Held in | Retention | Default export | With `--record-effort` / `--include-effort` | Why |
|---|---|---|---|---|---|
| Token counts and cost | process memory | server session | omitted | recorded exactly / exported per arm, strand, host and model | effort view and comparison |
| Exact durations | process memory | server session | omitted | recorded exactly / exported as buckets | effort view; buckets limit precision in packs |
| Exact model identifier | process memory | server session | omitted | recorded / exported | comparisons are meaningless across models |
| Salted identifiers | memory, recordings | server session or recording file | kept (salted, unlinkable across sessions) | same | strand identity |
| Relative artifact paths and SHA-256 hashes | memory, recordings | server session or recording file | kept | same | Article 14 evidence inspection |
| Question text of an `AskUserQuestion` call (inbox, `serve --inbox-text`, off by default) | process memory and `GET /pending` responses with the view key only | until its row leaves or becomes `unconfirmed`, or the viewer stops; the page drops it when a request for `/pending` fails or has no answer after 10 seconds | omitted | omitted | owner decision 18 of 2026-12-24: see what an agent asks |
| Branch name and tool name of an inbox row | process memory and `GET /pending` responses only | until its row leaves or the viewer stops | omitted | omitted | say where to answer |
| Sub-day relative time (`relMs`) | memory, recordings | server session or recording file | kept | same | ordering and playback |

### Contract v0.2 amendment (2026-11-04, T052)

`agent-braid-loom/v0.2` ([schema](loom-event.v0.2.schema.json)) passed the G3 privacy
review recorded in
[contract-v0.2-privacy-review.md](../vis1c/contract-v0.2-privacy-review.md). The v0.1
[schema](loom-event.schema.json) is frozen and stays valid input: the viewer and
`view validate` accept both versions, `view validate` reports how many events of each it
read, and this package's adapters emit v0.1 except where they set a v0.2 member (T061, T062). v0.2 adds three optional members to
`strand.update` and nothing else; none carries content, a path or an absolute time:

- `toolDurationMs`: an integer from 0 to 86,400,000 that a host reported for one tool
  call. It is never derived from the interval between events (that interval is labelled
  as such, never as a duration). Under owner decision OD-V4 (a) it is held in process
  memory only: a replayed stream loses it on load, and no recording or export, with or
  without `--record-effort` or `--include-effort`, carries it. Wider retention needs a new
  owner decision. No host payload name is added to the allowlist by this amendment; a
  hook or OTLP source is pinned only through the task that implements it (T062), from a
  probe receipt. T062 pinned the hook `PostToolUse.duration_ms` on 2026-11-04 (see the
  Claude Code hooks allowlist above); the adapters add `toolDurationMs` in v0.2 events only.
- `waitingOn`: one salted strand identifier (the identifier class above), present only
  when `state` is `waiting` and always together with `waitingBasis`. It is never parsed
  from host text. A strand never waits on itself; an adapter drops a target that is not a
  strand of the same session and adds one `shape-unpinned` gap.
- `waitingBasis`: `declared` (ordered by a plan, scheduler or analysis) or `observed` (a
  host reported the wait). A declared wait is never shown as an observed one.

The snapshot `axis` may gain `nowMs` (the viewer's monotonic clock at snapshot time,
same basis as `relMs`, never earlier than the last event) and `live` (`false` for a
replay, where `nowMs` equals the last event time). They describe the snapshot, are not
events and are never recorded. Since T060 (2026-11-04) `/snapshot` always carries both: `live` is
true while `view serve` runs without `--replay`, and `nowMs` is then the server clock, clamped
to the last event time. The `collision.observed` kind of the draft is **not** in
v0.2: its per-adapter observation boundary must be written first (T063).

| Category | Held in | Retention | Default export | With `--record-effort` / `--include-effort` | Why |
|---|---|---|---|---|---|
| Tool call duration (`toolDurationMs`, v0.2) | process memory | server session | omitted | omitted (OD-V4 (a)) | how long a tool call took, live only |

Recordings and exports are private files on the user's machine. Sharing one is
the user's decision; presenting a pack as evidence of Agent Braid's effect is a
public claim under [GOVERNANCE.md](../../../GOVERNANCE.md).

## Persistence

- `serve` writes nothing unless the user passes `--record FILE`; effort events are
  recorded only with `--record-effort`. `export --to PATH` writes only to the named
  destination. Both use SPEC-043 destination rules (absolute path, new, private
  user-owned parent, outside repositories, no symlink) and create files
  exclusively without following a symbolic link (`O_CREAT | O_EXCL |
  O_NOFOLLOW`, mode 0600); an export directory is created with mode 0700 and
  written relative to its directory descriptor.
- `--watch` reads only known artifact names, opens regular files without
  following symbolic links and refuses any file whose resolved path leaves the
  named root.
- The viewer never reads or writes the SPEC-047 telemetry store.
- The inbox is never written anywhere: not to a recording, an export, the telemetry store, a log or
  standard output. The page keeps it in script memory only, with no web storage, cookie or service worker,
  and question text never enters the page title or a system notification. The two keys in `sessionStorage` are not inbox data.
- With `serve --inbox-text` the viewer sets its limit for core files to 0, so that a crash writes no file with the text. That does not cover a
  dump that another program takes, swap or hibernation, nor a Linux system that gives core dumps to a program, which can ignore the limit.
  The hook process does the same for every handler, `H1` to `H6`, before it reads its input, whatever the switches say: the input has the question, the command or the
  last message of the agent (2026-12-29).

## Rendering

- Static bundle with vendored Three.js (ADR 0033) and a hash manifest; first-party
  files contain no remote URL, no `eval`, no `Function` constructor and no inline
  script other than the hashed import map; no import, `src`, `href` or fetch in
  first-party files or the import map targets a remote origin. Vendored files are
  checked by manifest hash only; runtime remote loads are also blocked by the CSP.
- `/web/vendor/<path>` serves a nested vendored file only when `web/vendor/manifest.json` lists it and its SHA-256 matches at request time, and refuses everything else (unlisted, mismatched, symbolic link, traversal) with the same headers; owner approval 2026-11-02 (T025): "Sí, solo lo del manifest (Recommended)".
- Question text comes after a fixed line that says that the agent asks, in a border of its own, and carries `translate="no"`, so that a browser that
  translates pages through a service is asked not to send it there.
- Text from events is inserted as text nodes, never as HTML; the trusted-types
  directive makes the browser refuse HTML sinks.
- Exported HTML and SVG escape every text and attribute value; exported
  `index.html` carries `<meta http-equiv="Content-Security-Policy"
  content="default-src 'none'; img-src 'self' data:; style-src 'self'">`;
  `summary.md` escapes Markdown and contains no link or image syntax.
- Terminal frames escape C0 and C1 control characters, DEL and bidirectional
  overrides.
- A table view presents the same facts without WebGL; colour is never the only
  carrier of a classification or class (shape and label also differ).

## Later surfaces

VIS.2 (Claude Code mod), VIS.3 (Codex hooks and `notify`, MCP App, terminal UI)
and VIS.4 keep the authority, minimization and rendering rules above. They do not
inherit a route, origin or credential VIS.1 lacks:

- A mod handler observes only: it passes every event on unchanged and returns no
  decision. Any route that accepts loom lines from a mod is specified, with its
  own credential and verification status (`unverified`), in SPEC-062.
- An MCP App runs in a host iframe with a foreign `Origin`, which this contract
  refuses, and inlining Three.js leaves the ADR 0033 boundary. SPEC-063 needs its
  own boundary decision (and an ADR 0033 amendment if it inlines vendored code).
- A Codex `notify` or hook shim must exit 0 with empty output on every path.
- Opening the viewer in an agent-driven browser pane can bring page text (labels,
  effort) into a model's context; host verification T032 is run with the owner
  opening the page, and documentation states this exposure.
