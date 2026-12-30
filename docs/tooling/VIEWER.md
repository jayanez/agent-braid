<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Activity viewer

**Status:** experimental. SPEC-061 VIS.1a with the VIS.1d dashboard (2026-11-05), a read-only
viewer of Agent Braid coordination artifacts and Claude Code hook events. It is a companion that ships with this
repository and its Python package; the native plugin (`integrations/agent-braid/`)
contains none of its code. See [SPEC-061](../../specs/061-activity-viewer/spec.md),
[ADR 0032](../adr/0032-activity-viewer-companion.md) and
[ADR 0033](../adr/0033-vendored-threejs-mit-boundary.md). The viewer reports what was
observed or declared. A shape, label, counter or compatibility class on the page is
**not a guarantee**, not a safety ordering and not permission to run, schedule or
interleave work: every event carries `executionAuthorization: false`.

## What it is and is not

- **Loopback only.** `view serve` binds `127.0.0.1` and no command-line option chooses
  another address. It makes no outbound connection and keeps no access log.
- **Read-only.** No page, route or key runs, schedules, grants or writes anything. It
  never writes to a repository, a plugin registry, a run directory or host
  configuration. It writes two small files of its own, in a private runtime directory: the
  ingest token, which is kept when the viewer stops and reused at the next start, and the
  owner token of [`view open`](#view-open), which is removed when it stops. With `--telemetry local` it also adds
  counts to the local telemetry store (see [Usage telemetry](#usage-telemetry)).
- **Observational hooks.** It answers Claude Code hooks with an empty body and never
  takes part in a host decision.
- **Live sessions come from Claude Code only, for now.** Plan maps work the same for
  Claude Code, Codex and OpenCode; live threads for Codex and OpenCode are planned
  (see [Hosts](#hosts)).
- **No effort measurement yet.** OpenTelemetry ingest, token and effort
  views, recording and export are **VIS.1b** and are not available. When they arrive,
  effort stays ephemeral (held in memory only), recording is explicit (`--record`),
  the default export is minimal, effort figures are labelled `host-estimate`, and no
  page or export claims a speedup. None of that exists in this release.

## Install

From a source checkout the viewer reads its web bundle from
`integrations/agent-braid-view/web`:

```bash
python3 -m agent_braid view serve
```

From a built wheel the build ships the same bundle, with the vendored Three.js files
and their manifest, inside the package (`agent_braid/view_assets/web`), so
`agent-braid view serve` works without a checkout:

```bash
python3 -m pip install '/absolute/artifacts/agent_braid-<version>-py3-none-any.whl'
agent-braid view serve
```

The viewer needs Python 3.12 or newer and uses only the standard library. The page opens on the dashboard and its
live loom, which need no WebGL; a browser with WebGL2 is needed only for the optional Explore 3D view.
The code of that view is loaded when you choose it. Chrome and Edge from 127, Firefox from 138 and Safari from 18 check that it is the packaged code;
older ones do not ([what that leaves open](../../specs/061-activity-viewer/contracts/ui-security-privacy.md#the-answer-key)).
The page language follows the browser or desktop-app locale, then the locale of the terminal that started
`view serve` (sent to the page as a bare `es` or `en`), then English; a manual choice overrides it. Three.js r186 is vendored under
`integrations/agent-braid-view/web/vendor/` with its licence and a hash manifest; the
page never loads code from another origin.

## Commands

```text
agent-braid view serve    [--replay FILE] [--watch DIR ...] [--no-discover]
                          [--port N] [--surface web] [--runtime-dir DIR]
                          [--telemetry off|local] [--rotate-token] [--inbox-text]
agent-braid view open     [--port N] [--runtime-dir DIR]
agent-braid view validate FILE
agent-braid view export   --from FILE --to PATH
agent-braid view env      --host claude [--port N] [--runtime-dir DIR]
```

### `view serve`

Starts the viewer and prints, once, the loopback address to open
(`http://127.0.0.1:<port>/open?code=...`), the owner-only ingest token file and any
watched roots. Open the printed address in a browser; the single-use code is
exchanged for a read-only session cookie named `braid_view_<port>`, so two viewers on
loopback keep separate sessions, and for a key that only this tab has. A browser sends the cookie to every program that
serves a page at `127.0.0.1`; without the key it opens the page files and nothing else. A reload keeps the key.
The page uses only answers of the viewer that opened it. When something else answers on that port, such as another program or a
viewer that was started again, the page ends and says so. Then close the tab and use a new link: do not reload it, because a reload shows whatever has the port.
A new tab needs a new link from [`view open`](#view-open). Stop it with Ctrl-C or SIGTERM, or close its terminal
(SIGHUP; under `nohup` it goes on running). The token
file is kept and reused at the next start while it is still a safe owner-only file, so
hosts that read it once keep working after a restart; the start text says
`Ingest token: reused ...` or `Ingest token: new ...` (only a new token needs a host
restart).

**After a kill, a crash or a power loss** the viewer cannot clean up. The next start notices it, removes what
the ended viewer left and writes a new ingest token, because another process may have taken the old port and
received the old token. The start text then says `Ingest token: new, because an earlier viewer ended without
cleaning up`. The hooks printed by `view env` read the token at every call and need nothing. Another viewer
that was already running in the same runtime directory keeps the old token and refuses the new one: restart it,
as after `--rotate-token`. The runtime directory must be on a local disk that supports file locks; otherwise
`serve` refuses to start and says so. With a home directory on a network file system, set `XDG_RUNTIME_DIR` to a private
directory on a local disk (`/run/user/<uid>` on most Linux systems), for the viewer and for the sessions that report to it.

| Option | Effect |
|---|---|
| `--replay FILE` | Load a recorded loom JSONL stream (`agent-braid-loom/v0.1`) before serving. A stream that does not validate is refused with exit code 1 and nothing starts. Replayed events are shown as unverified. |
| `--watch DIR` | Poll a directory for known artifacts (repeatable, at most 8 roots). Replaces automatic discovery. |
| `--no-discover` | Without `--watch`, do not look for roots in the plugin registry. |
| `--port N` | Loopback port, 0 to 65535. The default `0` lets the operating system choose one. (`view env --port` takes 1 to 65535: the port `serve` printed.) |
| `--runtime-dir DIR` | Absolute path of the private directory (mode 0700) for the ingest token and the socket. On macOS no access list may let other users in either: `serve` then does not start, and says how to take the list away. The default is `$XDG_RUNTIME_DIR/agent-braid-view`, else `~/.local/share/agent-braid-view`. |
| `--telemetry local` | Count viewer usage in the local telemetry store (default `off`); see [Usage telemetry](#usage-telemetry). |
| `--inbox-text` | Keep the text of pending questions in memory and show it in the [Pending attention](#pending-attention) panel (default off). |
| `--rotate-token` | Replace the ingest token instead of reusing it. Restart Claude Code (or export the variable again) afterwards. |
| `--surface S` | `web` is the only implemented surface. `mod`, `tui` and `mcp-app` report that they are planned and start nothing. |

**Watched artifacts.** `--watch` and discovery read only files with these exact names,
anywhere under a root: `analysis.json`, `git-replay-plan.json`,
`scheduler-preparation.json`, `operator-grant.json`, `state.json`, `hazard-notice.json`,
`ownership-receipt.json` and `gate-result.json`. Every other name is ignored. Each
artifact is read through its adapter and re-hashed (shown as verified by this session).
A symbolic link, a non-regular file or a path leaving its root is never read. The
watcher polls every 500 ms and is bounded: 4,096 directory entries per scan, 16 MiB per
file. When a bound is exceeded the viewer stores a visible gap instead of failing.

**Automatic discovery.** When neither `--watch` nor `--no-discover` is given, `serve`
reads the plugin registry (read-only, no lock, no write) and watches the private result
root of each registered workspace, so the viewer shows the plugin's `analyze-work`
reports without configuration. Only existing directories private to the user are kept.
A missing or invalid registry, or a result root that does not exist yet (restart the
viewer after the first analysis), is a note at start, never a failure.

**Private report copies.** Each successful `analyze-work` call of the plugin keeps a
local copy of its report in the workspace's result root as `analysis-<utc stamp>-<id>/analysis.json`,
for the viewer's watcher. Copies are private to the user (directories 0700, files 0600),
never uploaded, removed after 30 days, and removed oldest first beyond 64 MiB or 1,500
copies. The viewer reads copies newest first, so when a store limit is reached the oldest
copies are the ones left out, and a `stream-truncated` gap says so. A failure to write a
copy never changes the `analyze-work` result. See [plugin privacy](PLUGIN_PRIVACY.md).

**Root labels.** The page never shows a path. Each watched root gets a stable label,
`root 1` to `root 8`, in start order, and the start banner lists the mapping so you can
tell which directory a label stands for:

```text
Watching result roots discovered from the plugin registry (read-only); the page shows only these labels:
  root 1: /absolute/path/of/the/first/result/root
  root 2: /absolute/path/of/the/second/result/root
```

**What Agent Braid sends does not use the port.** Any user of a computer can connect to a port, and can listen on it when the
viewer has stopped. So the hooks, the inbox and `view open` reach the viewer through a socket file, `view-ingest-<port>`, in its private
runtime directory. The viewer removes it when it stops; after a kill the next start does. If something else has that name, `serve` says so
and does not start.

**Hooks.** `serve` accepts Claude Code hooks at `/hook/claude`, on that socket, for
`SessionStart`, `SessionEnd`, `SubagentStart`, `SubagentStop` and `PostToolUse` only.
Decision events are refused on that route. The viewer keeps an allowlist of payload field names and
drops every other field. A session or subagent that was shown as closed stays closed: if
Claude Code keeps sending events for it, the page shows
one gap naming that strand instead of new activity, so the missing activity is not mistaken
for none.

**Pending-attention inbox.** `serve` also accepts reduced envelopes at `/hook/pending`, on the same socket, that say an
agent waits for a person. **Nothing sends them yet:** the hooks that will are part of the companion
notices plugin of [SPEC-094](../../specs/094-companion-notices/spec.md) and are not released, so in this
version the inbox stays empty. See [Pending attention](#pending-attention).

### Usage telemetry

With `--telemetry local`, `serve` adds daily counters to the local telemetry store
([where it is](TELEMETRY.md#which-store-a-command-uses), 30 days, never uploaded): viewer starts, page
loads, hook and OTLP ingest requests by outcome, and which parts of the page are used
(Loom or Explore 3D, filters, a selection, Details, the side panel tabs, the 3D camera).
The page sends only a fixed interaction name to `POST /v1/usage`, at most once per name
per second; it never sends what was selected, filtered or shown. No session, agent,
path or repository is stored, so use across several repositories is summed. Read the
counts with `agent-braid telemetry report`. Without the flag the route still answers
and nothing is counted.

### `view open`

Prints a new single-use link to the viewer that is already running, so you can open it
in another tab or browser without a restart. Browsers that opened it earlier stay connected,
and the history in memory is kept. The link is valid for 120 seconds and works once.
The command reads the viewer's owner token from `<runtime dir>/view-owner-<port>`, a
file the viewer creates with mode 0600 at start, holds locked while it runs and removes when it stops. The token
is never printed. With more than one viewer running, pass its `--port`; `--runtime-dir`
is as for `serve`. The page itself never creates links.

A file without that lock belongs to a viewer that has ended: the command ignores it and sends nothing to its port.
A viewer of an older version (0.1.0-alpha.9 and earlier) locks nothing, so this command does not find it even while it
runs; restart that viewer with this version. Its file is left in place, because nothing proves that the viewer has ended,
and it does no harm. To remove it, stop every viewer and delete the `view-owner-<port>` files.
A viewer of 0.1.0-alpha.10 that still runs has no private socket: this command says that it must be started again.

### `view validate FILE`

Checks a recorded loom stream against the event contract and writes nothing. It prints
`ok: N events` on success.

### `view export --from FILE --to PATH`

Writes a redacted copy of an existing replay to a new file, for sharing a session
without sharing your machine's layout (SPEC-061 T021). The input must be a valid loom
stream as a whole; an invalid one exits 1 and creates nothing. The copy omits every
`effort.sample` event and every live-only tool duration, replaces every absolute path in
event text (`/…`, `~/…`, `C:\…`, `\\server\…`, and URL paths) with `<path>`, keeps each
event's source reference and hash, and writes each event in canonical form, so exporting
the same replay twice gives identical bytes. A path has no reliable end (a name may hold
spaces, quotes, brackets or shell escapes), so each path is replaced together with the rest
of its line, opening quote included; an option glued to a path (`-I/…`, `-isystem/…`) is
kept. Redaction errs on the side of removing text.
`PATH` must name a new file in an existing directory that you own, with no group or other
permissions, reached without a symbolic link, outside every Git repository (bare ones
included); an existing file or symbolic link is refused and left untouched. The file is created with owner-only
permissions. The copy opens with `view serve --replay` and grants no execution authority.

### `view env --host claude`

Prints observational command hook settings for you to merge into your user-level
Claude Code settings (`~/.claude/settings.json`). **It writes nothing**, contains no
credential and names only the observational hook events above. Each hook runs a short
stdlib Python command (the interpreter that ran `view env`) that reads the ingest token
from its owner-only file at every call and posts the hook payload to the private socket of the viewer,
never to the network; the token never appears in the settings, in process listings, in
the environment or in output. The command prints nothing and always exits 0, so it never
affects Claude Code. No environment variable is needed, so the hooks also work in the
Claude desktop app and IDE launches; an `export AGENT_BRAID_VIEW_TOKEN=...` line left in
your shell profile by an earlier version is unused and can be removed. Start `view serve`
first and pass its port with `--port`: the name of the socket has it. With the viewer stopped the hooks send nothing. Because the file is read at every call, a new token
(`Ingest token: new`) needs no Claude Code restart. If you reinstall Agent Braid under
another Python, print and merge the hooks again. `--host codex` is accepted and reports that it is not available yet; OpenCode has no `--host` value yet (both are planned in VIS.1e).

**Hooks that 0.1.0-alpha.10 or an earlier version printed** post to the port. This viewer refuses them with status 410, shows none of
their activity, and says so in the pending-attention panel. They also go on posting when the viewer is stopped, and then whatever program has the port, also one
of another user, receives the payload and the ingest token. After an update:

1. Stop the viewer and start it again with `view serve --rotate-token`, because the earlier token may have gone to somebody else.
2. Run `view env --host claude --port N` with its port.
3. In `~/.claude/settings.json`, put the hooks that it prints in the place of the earlier ones. Remove the earlier ones: each has `/hook/claude` in its command and an address that starts with `http://127.0.0.1`.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | Success. |
| 1 | A stream was read but is invalid (`validate`, or `serve --replay`). |
| 2 | Usage error, refusal or unavailable resource: a bad option, a planned `--surface`, a missing file, an unusable bundle or runtime directory, a port that cannot be bound. A refusal leaves nothing behind. |

## Reading the page

![The dashboard in dark mode with live Claude Code sessions: the Now sentence, KPI tiles, filter chips, the live loom and the details rail](../../specs/061-activity-viewer/vis1d/evidence/after-live-desktop-dark.png)

The page is a dashboard read from top to bottom. Every view, panel, tile and table row
drives the same selection and filters, and the URL hash keeps them.

**App bar.** The live badge says `Live · now m:ss` while the event stream is connected,
`Not live · last update m:ss` when it is lost (the page cannot know what happened
since), and `Replay · not live` for a replay. Next to it are the connection state, the
Loom and Explore 3D switch, the language and About.

**Now sentence and KPI tiles.** One sentence answers who is running, who waits on whom,
what may collide and the longest stated tool call. Each noun in it selects its agent or
pair. The tiles (Running, Waiting, May collide, Longest tool call; Planned operations
when nothing is live) apply their filter when clicked. There is no "collided" tile:
no source of observed collisions exists yet, and the page shows no zero it cannot back.

**Filters.** Sources, Agents and Status menus, "Only problems", one chip per pair class
and Clear filters. A hidden source is counted inside the Sources menu and stays in the
counters, so a hidden source never looks like an absent one.

**Live loom.** One thread per Claude Code session, on a real time axis; subagents branch
off their session. A running thread glows, a waiting one is dotted with a tether to what
it waits on, a finished one is muted. Tool calls are beads; a duration is shown only when
the host stated it, live only. Lanes are named `Session 7f3ab` or `Explore · 7f3ab`: a
short, salted id that is stable while the viewer runs. Untimed analysis plans are never
drawn on this axis. Zoom in, Zoom out and Fit move the time window; a zoomed window
that reaches "now" keeps following it.

**Delegation.** Above the timeline, the selected session branches into its observed subagents. A tool event highlights the node and timeline bead. Select either to inspect the agent or exact tool event. Closed nodes carry the recorded outcome, including unknown. Up to five children occupy individual slots; expand the overflow to inspect the rest. Use the session menu for another eligible session. Timeline only restores the full timeline and is remembered locally. Below 768 CSS pixels the switch alternates the full-width views. Reduced motion keeps the labels and selection.

To reproduce the walkthrough, run `agent-braid view serve --no-discover --replay examples/view/delegation.jsonl` from the checkout. Choose Start and step through the first twelve events in either layout. This is a synthetic replay. At T035 compare which agent was active, which event supports that answer, and whether an unknown closure was interpreted correctly.

**Plan map.** One analysis report at a time (choose it in the panel): operations in
columns by their declared waits, and pairs drawn as "may collide", "must wait",
"independent" or "unknown". It has no time axis and states no order of execution.
A report is named by its folder or by its operations, never by a generated id.

**Collisions and duration.** One panel beside the plan map with two tabs: Collisions
lists predicted pairs, most severe first; Duration shows running and waiting per lane,
longest first. Each list shows eight rows and a "Show all" button.

**Side rails.** Details and the Collisions and duration panel start collapsed to a thin
rail and give their width to the graph beside them; click the rail to open it. The
browser remembers that choice. Details opens by itself when you select something.

**Details.** The selected event, its class, verification and evidence reference, in
collapsible sections; the rail is as tall as the live loom or 3D panel and scrolls
inside. On a phone it becomes a bottom sheet with a close button.

**Playback.** Docked under the loom: step through events or play them by events or in
real time; "Go to now" returns to the end and follows new events.

**Explore 3D.** The same lanes in depth: time on x, lanes across. The toolbar holds the
Side, Top and Isometric presets, Frame all (F), Fly to selected (G or double click),
Reset view and Lock scene, with Help in the top-right corner. The scene is reframed to
fit whenever the window changes size. Below it, the element under the pointer and the
scene's facts. Class words appear on hover or selection only.

**Tabs.** Events (the complete text alternative of the views, filtered by element chips),
Summary, Legend and Help.
Playback reveals events in model order. Counters and absence markers always cover every
retained event (at most 50,000, with evicted ranges shown as gaps).

### Pending attention

Experimental. The panel is part of the viewer; the hooks that send to it are in a separate plugin, `agent-braid-notify`, which no release has yet.

A panel under the tiles lists the agents that wait for a person: a question, an
approval, a plan, a form, an idle session or a finished turn, oldest first, with the session, the branch, the
waiting time and where to answer. While there is a pending row the page title starts with the number of them.
With no row the panel stays in a compact form: it says that nothing reported is waiting, or that no session has
reported yet, and what it cannot see. It only notifies: you answer in the host session, and no row, button or
route of the viewer can answer, approve or deny.

- A row leaves only when an event proves that its matter is over. After later activity without proof it stays
  and is marked "not confirmed". It never leaves because of its age, and no row is ever shown as answered.
- A question leaves when its tool call ends, and every row of a session leaves when the session ends. Both facts
  arrive through the viewer's own hooks (`view env`); without them those rows stay until the viewer restarts.
- An empty inbox does not mean that no agent waits. The panel and the Help tab list what the inbox cannot see: sessions
  outside a registered workspace, events from before the viewer started, sessions that never reported, and Codex
  and OpenCode, which do not report.
- "Notify me" asks the browser for permission and shows a system notification for each new row while the page is
  open. It says only that an agent waits, the row type and the count, and the choice is not remembered.
- The rows live in memory, at most 256; beyond that the oldest are kept and the rest are counted. Question text
  is shown only if you turn it on twice: `agent-braid plugin notices --inbox-text on`, where the hooks run, and `--inbox-text`
  when you start the viewer. Otherwise it does not leave the hook. With both on, every tab that opened the
  viewer with its link can read the text; a tab without the key shows no row and says how to open a new link. Leave the first switch off where a container that you do not trust shares the runtime directory of the viewer and runs as your user: it could take the place of the viewer. It is never written to disk, a recording, an export or a log.
  Line breaks and tabs become spaces; a text with other control characters or with characters nobody sees is not kept, and its row says so.
- The text goes when its row leaves or becomes "not confirmed", and the page drops it when the viewer stops answering. Turning off the
  first switch stops new texts only. **To remove a text that the viewer already holds, stop the viewer.**

## Hosts

| What you see | Claude Code | Codex | OpenCode |
|---|---|---|---|
| Plan maps from `analyze-work` reports | yes | yes | yes |
| Result folders found from the plugin registry | yes | yes | yes |
| Live sessions, subagents, tool calls, waiting | yes (hooks) | planned (VIS.1e) | planned (VIS.1e) |
| Pending-attention inbox | viewer side only; no released hook sends to it | not reported | not reported |
| `view env --host` setup | `claude` | planned (VIS.1e) | planned (VIS.1e) |
| Tokens and effort | planned (VIS.1b) | planned (VIS.1b) | not planned yet |
| In-host surface | mod pane planned (VIS.2) | MCP App and terminal UI planned (VIS.3) | not planned yet |

A planned row does not exist in this release. Builds of VIS.1e start only when the owner
resumes viewer work ([REQ-029](../../specs/061-activity-viewer/spec.md)).

## Host verification status

The surfaces matrix ([contract](../../specs/061-activity-viewer/contracts/surfaces-matrix.json))
changes status only from an owner-run host-verification receipt
([runbook](../../specs/061-activity-viewer/host-verification-runbook.md)). Current
VIS.1 rows:

| Host | Client | Surface | Status |
|---|---|---|---|
| claude-code | desktop | web | verified |
| claude-code | terminal | web | verified |
| codex | cli | web | hv-pending |
| codex | desktop | mcp-app | hv-pending |

`verified` here is narrow: Claude Code 2.1.292 delivered hooks and OpenTelemetry under
`claude -p` only, and the desktop browser pane loaded a loopback fixture page; the real
viewer is opened again at the T035 checkpoint. Codex remains pending: its token-usage
names are unobserved, and MCP Apps rendering may record `unobserved`.

## Limits

The viewer makes no claim about what a host did beyond the events it received, and a
missing event is not evidence that nothing happened. Local unit tests and a fresh-clone
validation back this guide; they do not replace the owner's check of the viewer on real
sessions (the T035 go/no-go checkpoint for VIS.1b).
