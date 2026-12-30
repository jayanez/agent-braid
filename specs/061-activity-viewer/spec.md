# SPEC-061: Read-only local activity and concurrency viewer

**Track:** VIS.1 — Activity viewer (independent track; never a gate of the core,
of M4.x or of HAR)

**Status:** `assurance.json` has stage `draft` and `human_review` approved
([review record](owner-review-vis1a-closure-20261103.json)); it lists REQ-001 to
REQ-015 only. Owner reviews: T001 accepted 2026-11-01
([review record](owner-review-20261101.json), frozen candidate `530a5f39`); VIS.1a
closure accepted 2026-11-03 (reviewed commit `62a44fb7`); VIS.1d closure accepted
2026-11-05 ([review record](owner-review-vis1d-closure-20261105.json), reviewed
commit `9b3a93a5`), with the T073 VoiceOver pass pending. The decisions below were
requested in the planning session of 2026-10-31 and accepted in the T001 review.
[ADR 0032](../../docs/adr/0032-activity-viewer-companion.md) (companion boundary)
and [ADR 0033](../../docs/adr/0033-vendored-threejs-mit-boundary.md) (vendored
third-party code, Three.js pinned at r186) were accepted on 2026-11-01. Per
[tasks.md](tasks.md): the VIS.1a slice is done except T009, T031 and T033. T035 is recorded; VIS.1b is scoped to replay export (T021); VIS.1c
has T050 to T062 and T067 done and T063 to T066 open; VIS.1d has T068 to T072 and
T074 done and T073 and T075 open; VIS.1e has T076 done and T077 to T086 open; the
closure tasks T036 and T037 stay open until the VIS.1b closure. Each acceptance
binds its reviewed commit only, and later changes need a new review. No
screen-reader evidence, host verification of Codex or release is claimed. The
review records name commits, not a `spec.md` hash; this refinement changes the
structure, wording and traceability of `spec.md`, adds no requirement and
changes no scope.

## Purpose and scope

Agent Braid computes which operations commute, conflict, depend on conditions or
remain unknown, how work is grouped into waves, which grants authorize a run,
which ownership hazards were noticed and what a workflow gate decided. Today these
facts exist only as JSON artifacts and a static presentation layer (SPEC-043).
People who run several Claude Code or Codex agents cannot watch them, and the
coordination layer, which is the product's distinctive value, stays invisible.

This specification defines an opt-in, read-only, local companion (working name
"Loom", command `agent-braid view`) that:

1. translates existing Agent Braid artifacts and host telemetry into one versioned,
   ordered event stream, contract `agent-braid-loom/v0.1`;
2. serves that stream on the loopback interface, live (Server-Sent Events) and as
   replay;
3. renders it in a local web viewer as a braid in three dimensions (Three.js),
   where every visible element is bound to one event, and an element is shown as
   a verified fact only when the viewer itself re-hashed its source artifact;
4. keeps effort data (tokens, cost, durations) in memory, records it only on
   explicit request, and exports it only as a comparative evidence pack.

Claim level (Article 17): inspiration. The braid picture is a structural analogy
(Article 18) used as a representation; it is neither a formalism nor a theorem
claim. This is engineering work with one recorded open question (Q-VIS1) that is
not an acceptance condition. VIS.1 covers the contract, adapters, ingest, server, replay,
web viewer, export and pure text/SVG frame rendering, in two deliveries (below).
Later tracks are planned in [tracks.md](tracks.md); each may be re-scoped or closed
as Deferred only by an owner decision recorded at a checkpoint: VIS.2 (SPEC-062, Claude Code mod
pane), VIS.3 (SPEC-063, Codex hooks and `notify`, a Codex MCP App and a terminal
UI) and
VIS.4 (SPEC-064, other hosts such as Cursor, OpenCode and Pi).

Exclusions: no execution, scheduling, grant issuance, retry, cancellation or any
write to a repository, registry, run directory or host configuration; no change to
the analyzer, runtime, ownership commands, plugin package (`integrations/agent-braid/`),
portable MCP contract or SPEC-047 telemetry store; no remote service, upload,
account or network listener outside loopback; no claim of speedup, cost saving or
safety; no reading of prompts, messages or transcripts in VIS.1 beyond the
allowlisted usage and identifier fields of host stream events; no participation in
any host permission or tool decision.

## Deliveries and checkpoint

VIS.1 is one milestone with two deliveries (VIS.1a, VIS.1b) and three amendment deliveries: VIS.1c (2026-11-04), VIS.1d (2026-11-05) and VIS.1e (host parity, 2026-11-05), each below:

- **VIS.1a — coordination slice:** owner-run host probes and an artifact census
  first, then the contract, coordination adapters (analysis, plans, scheduler,
  grants, runtime, ownership, workflow gate), store, loopback server, Server-Sent
  Events, `--watch` and replay, observational Claude Code hooks, the table view
  and evidence panel, the Three.js scene (with ADR 0033), `serve`, `validate` and
  `env --host claude`. REQ-001 to REQ-004, REQ-006, REQ-010, REQ-013 to REQ-015,
  the hook part of REQ-005 and the matching parts of REQ-011 and REQ-012.
- **VIS.1b — local replay export (T035 scope, 2026-12-14):** T021 implements
  REQ-008 from an existing replay. Host stream adapters, OTLP ingest, recording,
  effort packs and frames are deferred. The original requirements and task IDs
  remain traceable for a future owner decision. See the
  [checkpoint record](evidence/checkpoint-2026-12-14.md).

- **VIS.1c — viewer redesign (amendment of 2026-11-04):** shared state model, 2D
  timeline as default view, repaired 3D map, design system and copy, contract
  `agent-braid-loom/v0.2` fields. REQ-016 to REQ-023, tasks T050 to T066. It is
  independent of the T035 decision on VIS.1b: it changes the VIS.1a surface only and
  needs no effort, recording or export work. See the
  [VIS.1c amendment](#vis1c-amendment-2026-11-04).

- **VIS.1d — dashboard relaunch (amendment of 2026-11-05):** one design direction,
  dashboard page structure, live loom of sessions separated from a plan map of
  analysis reports, distinct lane labels, accessibility and an on-demand open link.
  REQ-024 to REQ-028, tasks T068 to T074. See the
  [VIS.1d amendment](#vis1d-amendment-2026-11-05).

After VIS.1a the owner holds a go/no-go checkpoint (T035) by a date set in T001:
the census result against a threshold set in T001, a descriptive Q-VIS1
observation on real or census sessions, and a recorded decision to keep,
re-scope or close as Deferred VIS.1b and VIS.2–VIS.4. If the date passes without a
VIS.1a slice, VIS.1 closes as Deferred. An ingest path whose host probe does not
match its documentation is removed from VIS.1 and marked `not-matching`.

## Authorities

Constitution clause zero and Articles 6, 11, 13, 14, 17, 18, 19, 20, 21, 22 and
24;
[GOVERNANCE.md](../../GOVERNANCE.md) (license boundary, public contract change);
[claim discipline](../../docs/theory/CLAIM_DISCIPLINE.md); ADR 0012, ADR 0021,
ADR 0024 and ADR 0029 (no hooks, mods, monitors, agents or channels in the plugin
package); ADR 0032 and ADR 0033 (accepted 2026-11-01); SPEC-039
[program](../039-ai-tooling-program/program.md) route "Embedded visual
interaction"; SPEC-043 presentation layer; SPEC-047
[data contract](../047-local-technical-telemetry/data-contract.md) and
[telemetry policy](../../docs/tooling/TELEMETRY.md); the SPEC-057 never-collect
list, which is scoped to telemetry about the SPEC-057 commands. This viewer writes
no telemetry, but it does not follow the same minimization: it holds several
never-collect categories in memory and, on explicit request, on disk. Each
deviation is listed in the
[deviation table](contracts/ui-security-privacy.md#deviations-from-the-never-collect-list).

## Owner decisions (accepted in T001)

Accepted without changes in T001 on 2026-11-01.

| ID | Decision requested on 2026-10-31 |
|---|---|
| D1 | The viewer is an opt-in companion inside this repository, never inside the `agent-braid` plugin package. |
| D2 | First surface: web 3D with Three.js on loopback. The Claude Code mod pane, a terminal UI and a Codex MCP App are planned; the surface is selectable by configuration; the design stays host-agnostic for Cursor, OpenCode, Pi and others (a design aim, not delivered parity; see the host parity amendment of 2026-11-05). Vendoring Three.js is conditional on ADR 0033; without it VIS.1 ships the table view and SVG frames only. |
| D3 | Live-capable from VIS.1: contract, loopback server, Server-Sent Events, `--watch`, observational Claude Code HTTP hooks, replay and the web viewer in VIS.1a; OTLP/JSON ingest for Claude Code and Codex in VIS.1b (amended 2026-10-31 after the counterfactual review). |
| D4 | Effort data is ephemeral in memory. Export omits it by default; `--include-effort` builds, in VIS.1b, a comparative evidence pack aligned with `agent-braid harness compare`, so recorded sessions can be compared as host estimates. Presenting a pack as evidence of Agent Braid's effect is a public claim under GOVERNANCE.md. |
| D5 | Track documentation (ROADMAP, STATUS, milestone index, program, GitHub tracking) is updated from the start. |
| D6 | Tracking as independent track VIS.1–VIS.4, with GitHub milestone, issues and Project 6 entries created through the reviewed tracking reconciliation after merge. VIS.1 is one milestone with deliveries VIS.1a and VIS.1b and a go/no-go checkpoint between them (amended 2026-10-31). |

## VIS.1a amendment (2026-11-03)

Owner decisions after the T028 and T025 reviews, quoted verbatim:

| ID | Decision |
|---|---|
| A1 | Watch sources (2026-11-02): "Descubrir solas (Recommended),Casillas en la web". The viewer discovers watch roots from the registered plugin workspaces' result roots (REQ-006) and the page offers multi-select source checkboxes (REQ-010). |
| A2 | Data for discovery (2026-11-03): "Copia: 30 días y 64 MB (Recommended)". The registered result roots were empty because `analyze-work` returns its report inline; the plugin therefore keeps a private local copy of each report, retained 30 days and capped at 64 MiB (REQ-006, T040). This is plugin behaviour, not viewer code inside the plugin (D1 unchanged). |
| A3 | Packaging (2026-11-03): "Sí, ahora en VIS.1a (Recommended)". The built package ships the web bundle and vendored files (REQ-012, T043). |
| A4 | Watch names (2026-11-02): "Por nombre (Recommended)". `--watch` reads known artifact names only (REQ-006, unchanged). |

This amendment extends REQ-006, REQ-010 and REQ-012 and adds T040–T043. The T001 approval and the historical snapshot at b21c1c3b do not cover it; it is reviewed at the VIS.1a closure (T037).

## VIS.1c amendment (2026-11-04)

A UX audit of the shipped VIS.1a viewer ([audit](vis1c/audit/report.es.md), `develop` at `e8060ac5`,
synthetic fixture) found that the viewer is faithful to the contract but answers the model's question
("which compatibility class does each pair have") and not the user's ("which agent did what, when, for
how long, and where did it conflict"). VIS.1c is a third delivery that redesigns the viewer surface
(requirements REQ-016 to REQ-023, tasks T050 to T066). It is an amendment of this specification and not a
new spec number: see [vis1c/README.md](vis1c/README.md#why-this-is-vis1c-inside-spec-061-and-not-a-new-spec).
This change is a plan only; it implements nothing.

Owner decisions (2026-11-04), quoted verbatim:

| ID | Question | Answer |
|---|---|---|
| D7 | "¿La vista 2D pasa a ser la vista por defecto del visor?" | "Sí, 2D por defecto (Recommended)" |
| D8 | "¿Qué debe significar 'conflicto' en el visor?" | "Ambos, distinguidos (Recommended)" |
| D9 | contract fields | "axis.nowMs, waitingOn, Duración de herramienta, Sugiéreme alguno más que marque un valor diferencial para este visor y además revisa el diseño de las secciones, títulos y botones para que sea todo coherente y con un diseño moderno" |
| D10 | vendor | "No, overlays HTML propios (Recommended)" |

Effects: D7 supersedes only the default-surface clause of REQ-010 (and the ADR 0033 alternatives line that kept
SVG 2D as a fallback), through the ADR 0033 amendment ([draft](vis1c/adr-0033-amendment-draft.md); accepted
by the owner on 2026-11-04, see below, and applied to the ADR); REQ-010 is otherwise unchanged and applies to the 2D view.
D8 requires two distinct conflict meanings. D9 is drafted as contract
[`agent-braid-loom/v0.2`](vis1c/contract-v0.2-amendment-draft.md) with privacy review items, and
proposes further differential fields as owner-decision items ([owner-decisions.md](vis1c/owner-decisions.md));
nothing in D9 beyond the three named fields is accepted. D10 keeps the vendor list of ADR 0033 unchanged.
Open decisions (UI language, governance-text placement, differential fields, tool-duration retention,
observed-collision source, 3D after 2D) are in [owner-decisions.md](vis1c/owner-decisions.md).
The T001 approval, the VIS.1a closure approval and the historical snapshots (b21c1c3b, advanced to 62a44fb7) do not cover this
amendment; it is reviewed at the VIS.1c closure (T066) and its requirements have no obtained evidence yet.

Owner answers (2026-11-04, second session, after the plan merged in #1050), quoted verbatim; the full
record and the effects are in [owner-decisions.md](vis1c/owner-decisions.md#gate-answers-recorded-2026-11-04-second-session-verbatim):

| Gate | Answer |
|---|---|
| G1 "¿Aceptas el plan VIS.1c con las recomendaciones para las decisiones abiertas?" | "Me parece todo correcto pero me gustaría si no es mucha complicación que el idioma fuese el que se detecte del TUI, Desktop App del usuario y el fallback al inglés. Es muy complicado?" |
| G2 ADR 0033 amendment | "Aceptar (Recommended)" |
| OD-V3 differential fields | F1, F2, F3 and F4 accepted (F4 not before T035) |
| G3 contract v0.2 privacy review (T052) and G4 host probe (T053) | "Sí, ambas (Recommended)" |

Effects: OD-V2, OD-V4, OD-V5 and OD-V6 are accepted as recommended. OD-V1 is changed: the UI language is
detected (browser or desktop-app locale, then a language-tag hint from the `view serve` process locale, then
English), with a manual choice remembered per viewer. The ADR 0033 amendment is accepted and applied to
`docs/adr/0033-vendored-threejs-mit-boundary.md`, so REQ-017's gate G2 is met. The privacy review (T052) and
the host probe (T053) were authorised and not yet done as of 2026-11-04; contract v0.2 stayed a draft until T052 concluded. T052 and T053 are done per [tasks.md](tasks.md).

## VIS.1d amendment (2026-11-05)

The owner judged the viewer very poor after VIS.1c was merged (T050 to T062). On
2026-11-05 the owner asked for a viewer that impresses the owner and anyone who
sees or uses it, with its page, panels and selectors following a dashboard
structure. VIS.1d is a fourth delivery that relaunches the viewer surface: one
design direction ([vis1d/direction.md](vis1d/direction.md)), requirements REQ-024 to
REQ-028 and tasks T068 to T074. Like VIS.1c, it is an amendment of this specification
and not a new spec number.

VIS.1d keeps every decision in force:

- D7: 2D is the default view.
- D8: predicted and observed conflicts use two visual languages.
- D10: no new vendored files.
- OD-V1: language detection and es/en key parity.
- OD-V2: the read-only statement stays as one quiet line plus the About panel.
- OD-V4: tool duration is shown live only.
- OD-V5 and SC-023: the observed-collision source is unchanged, and no observed
  counter or zero is shown without a source.
- The CSP, loopback-only binding, the never-collect list and the hook allowlist do
  not change.

VIS.1d changes how the page presents these facts, not what is collected. Before and
after captures are in `vis1d/evidence/`. On 2026-11-05 the owner chose "Dashboard + 3D renovado
(Recomendado)", which reopens OD-V6 for T072; see
[vis1d/README.md](vis1d/README.md#owner-decision-recorded-2026-11-05).

The T001 approval, the VIS.1a closure approval, the VIS.1c gate answers and the
historical snapshots do not cover this amendment. It is reviewed at its own closure
(T074).

## Host parity amendment (2026-11-05)

The owner asked for the same viewer experience in Claude Code, Codex and OpenCode. A review
on 2026-11-05 found parity only for plan maps from `analyze-work` report copies and for
result-root discovery, which all three native plugins share. Live sessions, subagents,
tool calls, durations and waiting reach the viewer from Claude Code hooks only
(`/hook/claude`). Codex live data was split between VIS.1b (OTLP) and VIS.3 (hooks and
`notify`); OpenCode had no task, probe or route, only a VIS.4 research row.

The owner chose to plan parity now and to build it only when the owner resumes viewer
work. This amendment adds REQ-029 and tasks T076 to T083 (VIS.1e). It does not change
D7, D8, D10, OD-V1 to OD-V6, the CSP, loopback binding, the never-collect list or any
allowlist; each new host source passes its own probe and privacy review first.

## Ingest token amendment (2026-11-04)

Real use on 2026-11-04 showed that a new ingest token at every `view serve` start breaks Claude Code
hooks silently: Claude Code reads `AGENT_BRAID_VIEW_TOKEN` once, from the shell that started it, so after
any viewer restart every hook was refused (404, no visible symptom) until Claude Code was restarted. The
owner approved fixing it on 2026-11-04 ("OK, adelante"). From this amendment the ingest token is
**stable across restarts**: `serve` reuses the existing token file when it is a regular file (not a
symbolic link, one link), owned by the user, mode exactly 0600, in the owner-only runtime directory and
holding one well-formed token; otherwise it writes a new one as before. `serve --rotate-token` replaces it
explicitly. The file is no longer deleted when the viewer stops, and the start text says whether the token
was reused or is new (never the token itself), so the user knows when hosts need a restart. The read
credential is unchanged: one open code and one cookie per start. Trade-off accepted: a token that outlives a
viewer run grants ingest only (it cannot read), stays owner-only on disk, and is the same secret a running
host already holds in its environment; rotation is one flag away. This changes REQ-004 and REQ-012 and the
ingest-token clause of [ui-security-privacy.md](contracts/ui-security-privacy.md).

## Hook command amendment (2026-11-04b)

Real use on 2026-11-04 showed a second silent failure: `view env --host claude` printed `type: "http"`
hooks whose header read `Bearer $AGENT_BRAID_VIEW_TOKEN` through `allowedEnvVars`, relying on an `export`
line in the shell profile. The Claude desktop app and IDE launches start from the GUI and never read the
shell profile, so the variable was absent in every Claude process; hooks sent an empty bearer and the
viewer answered 404 without a visible symptom. Asked "¿Cómo hacemos que los hooks de la app de escritorio
lleven el token?", the owner answered on 2026-11-04: "Arreglo en el producto (Recommended)".

From this amendment `view env --host claude` prints `type: "command"` hooks for the same observational
events (PostToolUse, SessionStart, SessionEnd, SubagentStart, SubagentStop), timeout 5 seconds. Each
command runs a stdlib Python one-liner with the interpreter that ran `view env` (`-I`, isolated mode).
At every call it reads the token from its owner-only file, whose path is the only argument besides the
loopback URL, and POSTs the hook payload from stdin to `http://127.0.0.1:<port>/hook/claude` with proxies
disabled. The token never enters the settings, argv (so it is not visible in process listings), the
environment or the output. The command discards its own stdout and stderr and ends with `|| true`, so it
always exits 0 and Claude Code never reads a decision or added context from it. No environment variable
is needed; the `export` line of the shell profile is no longer used and can be removed. `view env` still
writes nothing. Options considered and not taken: `curl` with the token in a `-H` argument (visible in
process listings), `curl -H @file` (the file holds the raw token, not a header line) and `curl --config -`
(stdin carries the payload). Trade-off: the printed command names an absolute interpreter path, so
reinstalling Agent Braid under another interpreter means printing and merging the hooks again. This
changes REQ-012 (printed host configuration) and the credential clause of
[ui-security-privacy.md](contracts/ui-security-privacy.md).

## Pending-attention inbox amendment (2026-12-24)

Owner decision 18 of 2026-12-24 authorizes an amendment of this specification so that the viewer
receives "an agent waits for a person" events as an observer and can show the text of a question, in
memory only and only when the user turns it on. The amendment is a separate dated file,
[amendment-inbox-20261224.md](amendment-inbox-20261224.md). It adds REQ-037 to REQ-046, SC-037 to SC-047
and tasks T089 to T096 and renumbers nothing. Its design details were decided by the tech lead agent
under the owner's delegation of that date
([record of T089](evidence/delegated-decisions-inbox-20261224.md)); they are not owner approval, and
human review is pending. [ADR 0051](../../docs/adr/0051-inbox-observer.md) (status Proposed) amends
ADR 0032 for it, and the hooks that send the events belong to the companion plugin of
[SPEC-094](../094-companion-notices/spec.md).

This section is a pointer only. It changes no requirement, scenario or task of this file. The viewer side
(the two routes, the inbox and its panel) is implemented and tested with synthetic envelopes. The forwarding
module of the sender is implemented and tested against a local viewer; `hook-check` calls it for H3 to H6 since
2026-12-25 (SPEC-094 T010), and nothing of the inbox was observed on a host. The edits that the amendment requires here
(the sentence in REQ-005, the security and privacy section, the contracts and `assurance.json`) are made by
its task T093, which says what is still missing. Earlier approvals and historical snapshots of this specification do not cover the amendment.

## Requirements and acceptance scenarios

### REQ-001 — Versioned event contract

Every event is one JSON object per line with `schemaVersion`
`agent-braid-loom/v0.1`, a strictly increasing integer `seq`, a `kind` from a
closed list, a relative monotonic time `at` (`relMs`, `basis`), a `source`
(`adapter`, `evidenceRef`, `host`, `verification`), an `assurance` block
(`compatibilityClass`, `notAGuarantee: true`) and `executionAuthorization`
fixed to `false`. `compatibilityClass` is the Article 13 class declared by the
per-pair analysis fact a crossing carries, `0` for workflow-gate results (their
source declares `0-heuristic`) and `null` for every other kind. `verification`
(`rehashed`, `unverified`, `derived`) is assigned by the viewer when it ingests an
event and is never trusted from a file or a post. Free-text fields reject C0 and
C1 control characters, DEL and bidirectional overrides. Source identifiers such as `sha256:` analysis and plan
digests are carried verbatim. The closed kinds are `session.origin`,
`analysis.report`, `strand.open`, `strand.update`, `strand.close`,
`crossing.classified`, `wave.planned`, `wave.started`, `wave.finished`,
`grant.issued`, `grant.consumed`, `grant.expired`, `grant.refused`,
`hazard.noticed`, `gate.phase`, `gate.result`, `runtime.phase`, `effort.sample`
and `observation.gap`. Status, mode, action and phase values are copied verbatim
from their source contracts (for example the six Git runtime phases). Lines are at
most 16 KiB. A file with more than 50 000 events is refused; the live in-memory ring instead evicts old events and
announces each evicted range (REQ-006). The schema and an illustrative example are
in [contracts/](contracts/).

**SC-001:** Given the schema and a corpus of valid and seeded invalid events, when
each line is validated, then valid lines pass and every line with an unknown kind,
a missing or non-false `executionAuthorization`, a crossing without an integer
class, a gate result with a class other than 0, an effort event with a class, a
status, action or phase outside its source enum, free text with a control or
bidirectional-override character,
an `evidenceRef` path that is absolute, has a drive prefix or contains `..`,
`notAGuarantee` false, a non-increasing `seq`,
duplicate JSON members, a non-finite number or an oversized line is refused with a
stable reason and no partial acceptance.

Verification: [procedure_001](validation-plan.md#procedure_001); T010.

### REQ-002 — Artifact adapters bound to evidence

Deterministic adapters translate, without recomputing or reinterpreting them:
analysis reports (report-level summary, uncertainty and limits; per pair the
classification, shared resources, reasons, constraints, evidence method, coverage,
rule set and compatibility class), Git replay plans, scheduler preparations (waves
and workers), runtime grants and phases, ownership pre-flight notices and receipts
read as JSON files, workflow-gate phases and results (gate pairs carry no
per-pair evidence block and are not drawn as crossings) and host stream events
(`claude -p` stream-json, `codex exec --json`) through a field allowlist that
keeps only usage counts, model and identifiers. Each event carries an
`evidenceRef` (artifact path relative to its declared root, plus a SHA-256 of the
artifact bytes) and `verification: rehashed`. Events the viewer derives rather
than reads (a grant expiry observed after its recorded validity) carry
`derived: true` and `verification: derived`. Each adapter lists the source schema
versions it supports; another version yields a `source-unsupported` gap instead
of a guess. Grants keep the source `action`;
hazards keep every unit they name; runtime phases keep the `manifestDigest`;
scheduler waves keep the `scheduleDigest` and are joined to a Git plan only where
an artifact records the join. A pair whose shared resources, reasons or
constraints exceed the per-field caps is not emitted; a `stream-truncated` gap
names its report instead. Viewer modules do not import
`agent_braid.ownership` and contain no ownership command name.

**SC-002:** Given the owned fixtures for each artifact family, when each adapter
runs twice, then both outputs are byte-identical, every crossing equals one pair of
the source analysis with the same classification, shared resources, evidence block
and class, every oversized pair is replaced by a `stream-truncated` gap, every
status, action and phase equals its source value, every hazard keeps all its units,
host stream messages, prompts and tool data are absent, every event's `evidenceRef` hash
matches the artifact, and a static import check finds no ownership import in any
viewer module.

Verification: [procedure_002](validation-plan.md#procedure_002); T012–T014.

### REQ-003 — Absence never looks clean

`unknown` classifications, `not-observed` hazards, partial coverage, unparsed host
shapes, truncated streams and ring eviction are carried as events and rendered
distinctly from independent or clean results. `observation.gap` reasons form a
closed list: `subagent-usage-unattributed`, `stream-truncated`, `shape-unpinned`,
`source-unsupported`, `ring-evicted`, `host-unverified`, `not-observed`.

**SC-003:** Given fixtures with each absence case, when they are adapted and the
viewer model is built, then each produces its event or gap, no absence case is
counted as independent, clean or conflict-free, and the counters report it
separately.

Verification: [procedure_003](validation-plan.md#procedure_003); T013, T020.

### REQ-004 — Loopback server boundary

`agent-braid view serve` binds only to `127.0.0.1` (or `::1`) and uses two
credentials with separate rights: a one-time open code, printed at
start, that the browser exchanges once for an `HttpOnly`, `SameSite=Strict`
session cookie granting read routes only; and an ingest token, kept in an
owner-only file (reused across restarts, replaced by `serve --rotate-token`) and sent by host exporters as an `Authorization: Bearer` header,
granting ingest routes only. No credential remains in a URL after the exchange,
in an access log or in printed host configuration. Requests with a `Host` other
than the bound loopback names, a foreign `Origin`, a cross-site `Sec-Fetch-Site`,
a missing or wrong credential, an oversized body, a missing `Content-Length`, a
content encoding other than identity, a wrong content type, duplicate JSON members
or non-finite numbers are refused with the statuses in the
[UI, security and privacy contract](contracts/ui-security-privacy.md#refusal-statuses).
Responses carry the contract's Content Security Policy with no remote origins.
Every response to a hook route has an empty body. The server exposes no route
that executes, schedules, grants, writes to a repository or changes host
configuration. Limits: 256 strands, 4 096 crossings, 64 waves, 1 024 grants,
8 concurrent subscribers, 32 concurrent connections and a 10-second socket
timeout; OTLP bodies at most 1 MiB and hook bodies at most 256 KiB. Input beyond a per-kind cap (for example a report with more than
4 096 pairs) is not stored and is announced by a `stream-truncated` gap.

**SC-004:** Given a running server, when requests are sent with each refused
condition, when a ninth subscriber connects, when the open code is reused, when the
read cookie is used on an ingest route and the ingest token on a read route, and
when the route table is listed, then each is refused with its contract status and
no state change, every hook response body is empty, no access log line is
written, the socket is bound to a loopback address only, and every route is
read-only or an ingest route that only appends events to memory.

Verification: [procedure_004](validation-plan.md#procedure_004); T016, T017.

### REQ-005 — Live host ingest with an attribute allowlist

The server accepts OTLP HTTP/JSON logs and metrics (Claude Code
`CLAUDE_CODE_ENABLE_TELEMETRY` export; Codex `[otel]` export) and Claude Code HTTP
hook payloads for observational events only (`SessionStart`, `SessionEnd`,
`SubagentStart`, `SubagentStop`, `PostToolUse`). Decision events such as
`PreToolUse`, `PermissionRequest`, `UserPromptSubmit` and `Stop` are refused, and
the viewer never takes part in a host decision. The pending-attention inbox
(amendment of 2026-12-24) receives reduced envelopes on its own route under REQ-037
to REQ-046; this requirement still governs `/hook/claude`. Codex `notify` and command hooks
need a local shim and belong to VIS.3. Only the attributes of the canonical
allowlist in the
[UI, security and privacy contract](contracts/ui-security-privacy.md#data-minimization)
keep their values, at every OTLP level (resource, scope, record and data point);
log bodies are dropped and only the event name is kept; kept values are
length-bounded and follow the free-text rule. Identifiers are replaced by values salted per server session.
Prompt text, message text, tool input, tool output and file content are dropped
before storage. The names (never values) of dropped attributes are kept in a
bounded in-memory inventory for host verification. An unrecognized shape yields
`observation.gap` `shape-unpinned` instead of a guess.

**SC-005:** Given recorded payload fixtures for each host shape, including payloads
carrying prompt text, tool output and unknown attributes, when they are posted,
then only allowlisted attributes keep values in events, decision hook events are
refused with an empty body, log bodies are absent, no dropped value is present
in the store, in any response or in any export, unknown attribute names appear only
in the names inventory, identifiers differ between two server sessions, and unknown
shapes produce a `shape-unpinned` gap.

Verification: [procedure_005](validation-plan.md#procedure_005); T018, T019.

### REQ-006 — Replay and live delivery

The same viewer consumes a recorded loom file (`--replay`) and the live store.
Server-Sent Events resume from `Last-Event-ID`; evicted events are announced by a
`ring-evicted` gap; `/snapshot` returns the current state. Artifact directories
named with `--watch` are polled with fixed bounds: at most 8 roots, 4 096 files,
16 MiB read per file, known artifact names only, regular files opened without
following symbolic links and resolving inside their root, every 500 ms. Replayed
events and adapter events whose artifact cannot be re-hashed are marked
`unverified` and rendered with a distinct unverified marker. Without `--watch`, `serve` discovers watch roots read-only from the `resultRoot` of each Agent Braid plugin workspace registered for the user (the registry is read, never written; `--no-discover` turns discovery off; discovered roots share the same bounds and are listed at start). The plugin keeps a private local copy of each `analyze-work` report in that workspace's result root, never uploaded, retained 30 days and capped at 64 MiB in total with the oldest copies removed first.

**SC-006:** Given a replay file, a watched fixture directory and a live store fed
by fixtures, when a client connects, disconnects and resumes with `Last-Event-ID`,
when the ring overflows, and when a watched root exceeds a bound, then the client
receives every retained event exactly once in `seq` order, receives a gap for
evicted ranges, the exceeded bound yields a `stream-truncated` gap, a symbolic link
in a watched root is not read, every replayed event is `unverified`, and the replay
and live views of the same events produce identical viewer models. With no `--watch`, the registered result roots are discovered, a report copy written by the plugin appears in the viewer, and copies older than 30 days or beyond 64 MiB in total are removed oldest first.

Verification: [procedure_006](validation-plan.md#procedure_006); T015, T017, T040, T041.

### REQ-007 — Ephemeral effort and explicit recording

Effort data (tokens, cost, durations) lives in process memory, is labeled
`basis: host-estimate`, uses relative monotonic time and is never written to the
SPEC-047 telemetry store or to a repository. `serve` writes nothing unless the user
passes `--record FILE`, which writes the loom stream to a new private file outside
repositories (destination rules of REQ-008); effort events are recorded only with
the additional flag `--record-effort`. A recording holds at most 49 999 events
followed by one `stream-truncated` gap, so every recording stays replayable and
exportable. Recording files are created exclusively, without following a symbolic
link, with owner-only permissions.

**SC-007:** Given a session with effort samples, when the server stops after runs
without `--record`, with `--record` and with `--record --record-effort`, then the
first run created or modified no file, the second wrote only the named file without
effort events, the third wrote effort events labeled `host-estimate`, and the
telemetry store is byte-identical in all three.

Verification: [procedure_007](validation-plan.md#procedure_007); T039, T021.

### REQ-008 — Explicit, minimal export

`agent-braid view export --from FILE --to PATH` reads a recorded or replay loom
file and writes to a new private destination outside repositories, refusing
existing, symlinked, repository or public destinations as in SPEC-043, and creates
the destination exclusively with owner-only permissions. By default it omits
`effort.sample` events and replaces absolute-path-like values in every string
field with a fixed marker. Output is deterministic for the same input. Under
T035 the export always omits effort, retains permitted source references and
hashes, and depends on no recording command or live ingestion. An invalid
replay fails before creating a destination. The exported replay remains
readable by Loom and gains no execution authority.

**SC-008:** Given an existing replay with effort and path-bearing events, when export runs
twice to fresh destinations and once to each refused destination, then the two
outputs are byte-identical, contain no effort event and no absolute path in any
field (including paths seeded in free-text fields), and each
refused destination is left untouched with a nonzero exit.

Verification: [procedure_008](validation-plan.md#procedure_008); T021.

### REQ-009 — Comparative effort evidence pack

With `--include-effort`, a `--baseline NAME` and two or more `--arm NAME=FILE`
recordings made with `--record-effort`, each with an `--arm-note NAME=TEXT`
selection note, export adds effort totals per arm, strand, host and model, a
summary and a static HTML/SVG rendering without scripts or remote resources. Arm
names match `[A-Za-z0-9_-]{1,32}`. All text in HTML, SVG and Markdown outputs is
escaped, `index.html` carries a restrictive meta Content Security Policy, and
`summary.md` contains no link or image syntax. The non-claim statement and the
`host-estimate` label appear in `index.html` and in every SVG chart as well as in
`summary.md` and `manifest.json`. Comparisons are
pairwise between the baseline arm and each other arm. The pack records how each
arm was selected and states that arms are unmatched unless the owner records a
matching. Each comparison uses the shape of `agent-braid harness compare`: a
`differences` list of `{field, left, right}` rows, where a field absent from one
arm appears as `null` on that side and never as zero, and comparison-level
`identical` and `unlistedChange`. Every figure is labeled
`host-estimate` and `empirical` and carries no compatibility class; the pack
states that it is not a speedup, saving or causal claim. Registering the pack as
a Braid Harness record kind is a HAR decision outside VIS.1. The contract is in
[contracts/effort-evidence-pack.md](contracts/effort-evidence-pack.md).

**SC-009:** Given three recorded arms, when the pack is exported with one baseline,
then it holds two pairwise comparisons in the harness comparison shape, every
figure carries its labels and no class, fields missing from an arm appear as
`null` and never as zero, the arm selection notes and the unmatched statement are
present, for a corpus of hostile text inputs the HTML and SVG contain no script
element, event-handler attribute, `javascript:` URL or remote URL and the Markdown
renders the text inertly, and the summary, `index.html` and every SVG chart
contain the non-claim statement.

Verification: [procedure_009](validation-plan.md#procedure_009); T022.

### REQ-010 — Web viewer bound to facts

The viewer renders strands, crossings, waves, grants, gates, hazards, effort and
gaps following the visual grammar in [research.md](research.md#visual-grammar).
Every visible element maps to one event; selecting it shows the event, its
compatibility class as a categorical label, shared resources, evidence method,
coverage, reasons, constraints, the report's uncertainty and limits, the
`evidenceRef` and its verification status. Unverified crossings and gate results
carry a distinct unverified marker. Only `independent-candidate` pairs are drawn as strand swaps;
ordered, conflicting and unknown pairs have their own glyphs and never look like a
clean swap; strands that pass between non-adjacent lanes are drawn as visibly
uncrossed bridges. Classes are shown categorically, never as a safety ordering, and
the legend states that a class is not a guarantee. Counters show only measures the
events support: conflicts flagged, ordered pairs, independent candidates, unknown
pairs, planned wave width shown alone and labeled "advisory plan, not a runtime
measurement", hazards, gaps, gates and grants. No counter shows speedup or a ratio
against serial execution. Lane ordering is
a layout choice and never a braid simplification. Three.js is vendored at a pinned
version with a hash manifest; first-party files reference no remote origin and the
bundle performs no remote load. If ADR 0033 is not accepted, the table view and
SVG frames are the VIS.1 surface. A text table view of the same model is available
without WebGL. The page offers one checkbox per event source (each watched root, the replay file and hook ingest), all selected by default; unselecting a source hides its elements in both the scene and the table and the page shows how many events are hidden, so a hidden source never looks like an absent one.

**SC-010:** Given `contracts/loom-event.example.jsonl`, when the viewer model is built and the
bundle is checked, then every rendered element has exactly one source event, every
event of a rendered kind has an element or a table row, no non-independent pair is
drawn as a swap, the vendored files match the manifest hashes, first-party files
contain no remote URL, `eval(` or `new Function`, no import, `src`, `href` or fetch
in first-party files or the import map targets a remote origin, the CSP names no
remote origin and allows no inline script other than the hash of the single import
map, unverified elements carry the unverified marker, and the table view lists the
same facts. Unselecting a source hides its elements in both views and shows the hidden count.

Verification: [procedure_010](validation-plan.md#procedure_010); T023–T026, T042.

### REQ-011 — Configurable surfaces and pure frame rendering

`--surface web` is implemented in VIS.1; `mod`, `tui` and `mcp-app` are accepted
names that report "planned" without effect. A pure layout function produces the
same model as text (ASCII and braille), SVG and RGBA frames for later surfaces,
escaping terminal control characters. The host and surface matrix with statuses
`planned`, `hv-pending`, `verified` and `unobserved` is in
[contracts/surfaces-matrix.json](contracts/surfaces-matrix.json).

**SC-011:** Given the example model, when each frame format is rendered twice and
when an event carries control characters, then outputs are deterministic, control
characters are escaped, the SVG has no script, and planned surfaces exit with the
planned message and no side effect.

Verification: [procedure_011](validation-plan.md#procedure_011); T027, T028.

### REQ-012 — Command line and host configuration guidance

`agent-braid view` offers `serve` (with `--replay`, `--watch`, `--port`,
`--surface`, `--record` and `--record-effort`), `export` (with `--from`, `--to`,
`--include-effort`, `--arm`, `--arm-note` and `--baseline`), `validate` and `env`.
`view env --host claude|codex` prints configuration a user may paste into
user-level host settings (OpenTelemetry endpoint with an `Authorization` header
read from the ingest-token file at shell start, observational HTTP hook entries for
Claude Code, `[otel]` TOML for Codex) and writes nothing. The printed
configuration never contains a credential value and is never meant for repository
settings. The built package includes the web bundle and the vendored files with their manifest, so `serve` works from an installed package.

**SC-012:** Given each subcommand, when it runs with valid, invalid and missing
arguments, then exit codes and messages are stable, `env` writes no file, and the
printed configuration targets only the loopback endpoint, contains no credential
value and names no decision hook event. A built wheel contains every bundle and vendored file with its manifest hash, and `serve` finds them from the installed package.

Verification: [procedure_012](validation-plan.md#procedure_012); T028, T043.

### REQ-013 — Repository and governance boundaries

Viewer code lives in `agent_braid/view_*.py` and `integrations/agent-braid-view/`.
Network code exists only in `view_serve.py`. The plugin package has one bounded
change (amendment A2, T040): after each `analyze-work` it keeps a private local copy
of the report, never uploaded, retained 30 days, 64 MiB and 1,500 copies. It gets no
hooks, mods or monitors and no viewer code. A validation rule `activity-viewer`
classifies the new paths. The vendored Three.js license is recorded in `LICENSE`,
`LICENSES/` and `docs/development/THIRD_PARTY.md` under ADR 0033.

**SC-013:** Given the change set, when governance, plugin package and validation
profile tests run, then they pass unchanged except for the added rule and its test
and the plugin's local report copy (A2, T040) with its tests,
no socket or HTTP import appears outside `view_serve.py`, every new viewer code,
test, asset and documentation path has `activity-viewer` among its classifier
matches with no unknown path (license files and evidence receipts keep their
existing classification), and the full escalation set of each new path is
recorded.

Verification: [procedure_013](validation-plan.md#procedure_013); T011, T029.

### REQ-014 — Host verification recorded separately

Owner-run probes run before the matching ingest code is written, with a throwaway
listener and no viewer code; an ingest path whose probe does not match is removed
from VIS.1 and marked `not-matching`. Before the documentation claims a host path
works, an owner-run observation records
the Claude Code OpenTelemetry attribute names of the installed version, the Codex
`[otel]` export shape, loading of the loopback viewer in the Claude desktop browser
pane, that empty-bodied HTTP hook responses are non-blocking in the installed
Claude Code version, and whether Codex Desktop renders MCP Apps (`unobserved` is a
valid outcome).

**SC-014:** Given an owner-authorized probe per host, when it runs, then a receipt
records version, command, outcome and limits, and the surfaces matrix status changes
only from that receipt.

Verification: [procedure_014](validation-plan.md#procedure_014); T030–T033.

### REQ-015 — Documentation

English documentation (`docs/tooling/VIEWER.md`, tooling index, track pages)
describes installation, privacy, limits, host configuration, export and the
non-claims, and links the contract.

**SC-015:** Given the documentation, when it is searched, then it states loopback
only, read-only, ephemeral effort, default-minimal export, `host-estimate` labels,
no speedup claim and the HV status of each host, and every link resolves.

Verification: [procedure_015](validation-plan.md#procedure_015); T034, T035.

### REQ-016 — One state model for timeline, 3D map and table (VIS.1c)

The viewer keeps one state (model, view, playback cursor, selection, hover, source and agent and status
filters, viewport) and one derived model (agents with opening, closing, state, duration and parent;
conflicts; time overlaps) from which the 2D timeline, the 3D map and the event table render. No view keeps its own
selection or filter. Selecting an agent or event in one view selects it in the others; a filter or hidden
source acts identically on all three, and hidden events stay counted. View, selection and viewport are
restorable from the URL hash, which carries no event values. Lanes with the same agent type are told apart by
an ordinal computed from opening time; no new data is collected for this.

**SC-016:** Given `vis1c/audit/fixture/rich.jsonl`, when a lane is selected in the timeline, then the same
event is selected in the 3D map and the table; when a source is hidden, then the same events disappear from
all three and the hidden count is shown; the derived opening, closing and duration of every lane equal the
`relMs` values of its `strand.open` and `strand.close` events.

Verification: T054, T057, T058; [vis1c/timeline-2d.md](vis1c/timeline-2d.md#shared-state-model-req-016).

### REQ-017 — 2D timeline as the default view (VIS.1c)

After the ADR 0033 amendment is accepted (gate G2) the default view is a first-party SVG timeline with one
lane per agent, children under their parent, a time axis proportional to elapsed time in `m:ss`, a visible
labelled break wherever the model compressed a gap (`axis.compressions`), and for every lane its start, end,
duration and state (running, waiting, finished, or unknown) with outcome shown honestly (a hook-closed lane is
"unknown", never success). Predicted conflict (analysis class `conflicting`) and observed collision (the same
resource touched by two agents, available only when its source exists) have distinct glyphs, words and
counters; a predicted conflict is never worded as having happened, and an observed collision is never inferred
from a prediction. Independent, ordered and unknown crossings keep the REQ-010 rules; unknown, unobserved and
gap information is never drawn as clean (REQ-003). The 3D map remains selectable. The timeline needs no WebGL
and no new third-party code, and works under the existing CSP.

**SC-017:** Given the audit fixture, when the timeline is opened, then each bar's start, end and duration equal
the model's `relMs` values; every gap listed in `axis.compressions` appears as a labelled break with its omitted time; the
two ROADMAP edits show a connector worded "possible conflict, per analysis" and no observed-collision counter
is rendered; a lane without a close event is drawn running with an open end and the label "(inferido)" when no
`axis.nowMs` exists; no zero is shown for a quantity the viewer cannot observe; and the page has no `style=`
markup and no CSP violation in the console.

Verification: T057, T059; [vis1c/timeline-2d.md](vis1c/timeline-2d.md).

### REQ-018 — Guided and legible 3D map (VIS.1c)

The 3D map frames only agents and their events (governance objects never enter the framing), offers presets
(side, top, isometric), a "Frame all" action that also works after the user has moved the camera, a reset, damped
orbit, zoom limits derived from the scene size, cursor-centred zoom, keyboard control, and a help overlay listing
pointer, touch and keyboard controls. The page scrolls normally over the canvas unless the user zooms with
Ctrl or Cmd, focuses the canvas or locks the scene. Labels are first-party HTML of fixed pixel size positioned by
projection, with collision handling and agent labels pinned at the left edge; no new vendored file is used.
Camera motion eases for at most 300 ms, is interruptible and honours reduced motion.

**SC-018:** Given the audit fixture at 1440 x 900 and 390 x 844, when the 3D map opens, then all lanes are
inside the frame and no lane label overlaps another without interaction; "Frame all" restores the framing in
under 400 ms; wheel over the page scrolls the page without Ctrl or Cmd; Tab reaches the canvas and the arrow
keys, F and Esc act; the vendored files match the manifest unchanged.

Verification: T055, T056; [vis1c/three-d-fixes.md](vis1c/three-d-fixes.md).

### REQ-019 — Shared legend, filters and labels (VIS.1c)

One glyph set (SVG symbols defined once) and one vocabulary serve the timeline, the 3D map, the legend, the
tooltip and the table. The legend shows the real glyphs with a short sentence and a count, is clickable as a
filter, and keeps the long explanations in help. Filters (sources, agent, status, problems only) and labels
behave the same in every view. Source-level unverified status is stated once; a per-element marker remains for
crossings and gate results as REQ-010 requires, and for the exceptions.

**SC-019:** Given a legend entry clicked, then the matching elements are filtered in 2D, 3D and table alike;
every glyph in the legend renders identically in the timeline and in the HUD of the 3D map.

Verification: T056, T058.

### REQ-020 — Page structure, design system and copy (VIS.1c)

The page follows [vis1c/design-system.md](vis1c/design-system.md): header with a one-line summary, a boundary
strip that keeps "read-only, does not authorize execution" and `executionAuthorization: false` visible on every
screen, a toolbar with the view switch and filters, one main view, a sticky detail panel (bottom sheet on narrow
screens), a playback bar and tabs (events, summary, legend, help and about). Titles, sections and buttons use the
single vocabulary of the copy guide, with all user-facing text in one string module with a Spanish and an English
table and a key-parity test (language and the placement of the long governance text are owner decisions OD-V1
and OD-V2). The essential task fits one screen at 1440 x 900 without scrolling. The no-claim statements of
REQ-010 are shown once in the strip and in full in help; no wording states a guarantee, ordering or speedup.

**SC-020:** Given the page at 1440 x 900, then the timeline, the detail panel, the playback bar and the boundary
strip are visible without scrolling; every user-facing string comes from the string module; the Spanish and
English tables have identical keys; the boundary strip is present in every view.

Verification: T058, T065.

### REQ-021 — Accessibility and motion of the redesigned viewer (VIS.1c)

Every function has a keyboard path and a non-gesture alternative; timeline agents are one roving-tabindex listbox
and the table remains the complete text alternative with shared selection; focus is visible and never covered by
sticky regions; text meets 4.5:1 and graphics 3:1 in both themes; no meaning rests on colour alone; targets and
reflow meet the design-system baseline (no horizontal page scroll at 320 CSS px and 200 % zoom); reduced motion,
reduced transparency, increased contrast and forced colors are honoured; animations use transform and opacity,
stay under 300 ms, are interruptible and are absent for keyboard-repeated actions. Verification evidence states
that no screen-reader run exists until the T066 VoiceOver pass is recorded.

**SC-021:** Given the audit fixture, when the page is walked by keyboard only, then every agent, conflict,
filter, view switch, playback control and the help overlay is reachable and operable, the focus order equals the
visual order, and an automated accessibility scan and a contrast re-measure report no critical finding.

Verification: T065, T066.

### REQ-022 — Contract v0.2 additive fields (VIS.1c)

Subject to gate G3 and privacy review: `axis.nowMs` and `axis.live` in the snapshot, optional `waitingOn` with
`waitingBasis` (declared or observed) on a waiting `strand.update`, and optional `toolDurationMs` on a
`strand.update`, per the [draft](vis1c/contract-v0.2-amendment-draft.md). Every field is optional, bounded and
content-free; no host payload name enters the allowlist before an owner-run probe shows it exists (REQ-014);
tool duration follows the "Exact durations" retention of the deviation table (memory only, omitted from default
export, buckets in packs); v0.1 files stay valid; the UI degrades honestly when a field is absent, and labels
anything inferred.

**SC-022:** Given v0.2 fixtures with and without the fields, then fields are validated and bounded, absent fields
never produce an invented value, a malformed value is dropped with a `shape-unpinned` gap, default export contains
no tool duration, and the dropped-attribute inventory is unchanged.

Verification: T052, T053, T060, T061, T062.

### REQ-023 — Observed collision and differential fields (VIS.1c, later phase)

Only after the owner confirms the source (OD-V5) and accepts each field (OD-V3): an observed-collision event
derived from ownership evidence, never from a prediction, and any accepted differential field (lane parallelism
and overlap, waiting time, prediction-versus-observation link, effort per lane). Each is descriptive, carries its
own privacy justification, and is never presented as speedup, efficiency, validation of the analysis, or safety.

**SC-023:** Given an ownership receipt fixture with two agents touching one resource, then an observed collision
is shown with its own glyph and counter, separate from predicted conflicts; given no such source, no observed
counter and no zero is rendered; no accepted field produces a ratio against serial execution.

Verification: T063, T064; [vis1c/owner-decisions.md](vis1c/owner-decisions.md#proposed-differential-fields-not-accepted).

### REQ-024 — Dashboard page structure (VIS.1d)

The page is a dashboard. In order, it has:

1. An app bar.
2. A Now sentence that answers who is running, who waits on whom, what may collide
   or collided, and the longest tool call.
3. A strip of KPI tiles that act as filter shortcuts.
4. Filter chips.
5. A hero panel with the active view.
6. A details rail.
7. Plan, collision and duration panels.
8. A collapsible events table.

All of these drive the one state model of REQ-016, and help text lives in one help
popover. Tool durations (the "Longest tool call" tile, bead and rail durations)
appear only in live mode and are absent in replays, recordings and exports (OD-V4).
At 1440×900, the Now sentence, the KPIs, the filters, the hero and the rail
fit in the first screen.

**SC-024:** Given the baseline instance data, at 1440×900 the Now sentence, the KPI
tiles (four, or five when an observed-collision source exists), the hero and the details rail are visible without scrolling. Clicking a
KPI tile, a Now-sentence noun, a plan node or a collision row selects or filters the
same element in every view and in the table. The page shows no explanatory paragraph
outside the help popover and the About panel.

Verification: T068, T070, T073.

### REQ-025 — Live loom separated from the plan map (VIS.1d)

Host sessions and subagents are drawn on a real time axis as threads, showing
running, waiting (with a tether to `waitingOn`), finished, tool beads and the now
edge. Analysis-report operations are drawn in a separate plan map in dependency
order, with their predicted pairs. Untimed events never make the session axis fall
back to event order, and the plan map never shows a duration.

**SC-025:** Given untimed analysis reports and timed hook sessions together, the
loom shows a time ruler, not sequence numbers, and contains no analysis operation.
The plan map shows every operation and every classified pair of the selected report.
With reports only, the plan map becomes the hero and the loom shows its empty line.

Verification: T069, T071.

### REQ-026 — Distinct lane labels (VIS.1d, folds T064 labels)

Every hook lane has a visible label that tells it apart: "Session" plus a short
id taken from the salted strand hash (stable within one server session, since the
salt is per session), a subagent's type with its parent's short id, and an ordinal
for repeats. When two short ids collide, both are lengthened until they differ. No new data is collected for the labels. The
same text is the accessible name in 2D and 3D.

**SC-026:** Given four hook sessions and three subagents, every lane label in the
loom, the details rail, the 3D view and the table is unique (also with two
hashes forced to share their first characters), and VoiceOver reads it in the same form.

Verification: T069, T072.

### REQ-027 — One visual language, motion and states (VIS.1d)

The page uses the tokens, type scale and copy of
[vis1d/direction.md](vis1d/direction.md) in both themes. Motion is limited to the
first-load draw-in and the now edge, and reduced motion turns both off. The empty,
untimed, live and disconnected states each have their defined content. Both views
apply the visual language. The 3D scope follows the owner's option.

**SC-027:** Captures at 1440×900 and 390×844, in dark and light, show the four
states. The palette test passes in both themes. Every finding of a Web Interface Guidelines
audit of the result is fixed or explicitly waived, with a reason, in the evidence. A keyboard-only walk reaches every control with a
visible focus.

Verification: T068, T072, T073.

### REQ-028 — Open link on demand (VIS.1d, carries T067)

A running viewer can issue a fresh single-use, short-lived open code without a
restart. `agent-braid view open` asks the running server for one over loopback,
using an owner-only credential (the ingest-token file's directory permissions, or a
separate owner token). The read cookie never mints codes. The page's "Copy link"
action only copies a link the owner obtained from `view open`, or it is omitted.
This needs an amendment of `contracts/ui-security-privacy.md` ("printed once at
start") before any code. Existing cookies stay valid, and nothing is logged.

**SC-028:** A second browser opens the live view through a new link while the first
stays connected. The in-memory history is kept, and the code is refused on reuse.

Verification: T067, T070.

### REQ-029 — Host parity (VIS.1e)

Claude Code, Codex and OpenCode get the same viewer experience wherever the host emits
the data: plan maps; one live thread per session; subagents as branches; tool calls as
beads with durations only when the host states them; waiting where the host signals it;
a `view env --host <host>` setup command that writes nothing; the same page, labels,
filters and telemetry counts; and the same two agent skills in each host: one that starts
or opens the viewer with any of its options, and one that answers general and specific
questions about what the viewer holds (sessions, lanes, running and waiting agents,
predicted collisions, durations, usage counts) from a read-only summary. A capability a host cannot provide is shown as absent for
that host, never as zero, and documented per host. Each host source is admitted only
after an owner-run probe that records field names (never values) and a privacy review of
its allowlist.

**SC-029:** Given one recorded fixture per host with two sessions, one subagent and one
stated tool call, the viewer derives the same lanes, branches, beads and labels for each
host; `view env --host` exists for each host and writes nothing; the launch and stats
skills are installed and answer the same questions in each host; a capability missing on
one host is documented in `docs/tooling/VIEWER.md` and shown as absent, not zero.

Verification: T076 to T086.

## Scientific boundaries and compatibility

*Analogy* (Article 18; claim level inspiration under Article 17): the braid
picture is a representation. Crossings encode only computed pairwise
classifications (Article 11); the picture adds no semantics and no braid relation
is applied. A drawn swap or wave is not permission to interleave (Article 6).
*Open question* Q-VIS1 (neither a hypothesis nor a requirement): does seeing the
braid shorten the time an operator needs to find a hazard or a conflicting pair
compared with reading the JSON receipt? It restates the SPEC-043 comprehension
question, has no falsification condition yet and supports no claim; an optional
owner-run descriptive observation is described in the validation plan, and a null
or inconclusive result is valid. *Empirical*: effort figures are host
estimates. *Formal*: none.

Domain: local machine, loopback, Agent Braid artifacts of the current contracts,
Claude Code and Codex telemetry shapes recorded in fixtures. Not covered in VIS.1:
transcripts, Codex hooks and `notify`, cloud sessions, IDE extensions, other
hosts.

Compatibility: new contract `agent-braid-loom/v0.1`; new optional command group
`view`; no change to existing contracts, the plugin, the telemetry store or frozen
evidence. Python standard library only; Three.js is vendored static content, not a
Python dependency.

## Evidence and unresolved questions

Planned procedures are not obtained evidence; see [validation-plan.md](validation-plan.md)
and `assurance.json`. A throwaway spike (scratchpad only, 2026-10-31) produced 87
events from real repository computations and rendered them; it is design input in
[research.md](research.md), not evidence. Open decisions are listed in
[plan.md](plan.md#human-review-and-unresolved-decisions).

## Non-functional requirements

No throughput or CPU threshold is stated in this specification; the only time bounds are those listed below, and the
constraints it does state, each cited to the REQ that covers it (owner decision in
[owner-decisions-20261126.md](evidence/owner-decisions-20261126.md)):

- Local only: the server binds `127.0.0.1` or `::1`, and the CSP names no remote origin (REQ-004, REQ-010).
- Resource limits: 256 strands, 4 096 crossings, 64 waves, 1 024 grants, 8 subscribers, 32 connections, a 10-second socket timeout, OTLP bodies at most 1 MiB and hook bodies at most 256 KiB (REQ-004).
- Event size: lines at most 16 KiB; a file with more than 50 000 events is refused; a recording holds at most 49 999 events plus one gap (REQ-001, REQ-007).
- Watching: at most 8 roots, 4 096 files, 16 MiB per file, polled every 500 ms; plugin report copies kept 30 days within 64 MiB (REQ-006); the plugin copy is also capped at 1,500 copies (REQ-013).
- Determinism: adapter output, export output and frame rendering are byte-identical for the same input (REQ-002, REQ-008, REQ-011); replay and live views of the same events give identical models (REQ-006).
- Compatibility: Python 3.12+, standard library only, with Three.js vendored as static content ([plan.md](plan.md); Scientific boundaries and compatibility); v0.1 files stay valid under v0.2 (REQ-022).
- Interface quality: contrast 4.5:1 for text and 3:1 for graphics, no horizontal scroll at 320 CSS px and 200 % zoom, animations under 300 ms and interruptible, reduced motion honoured (REQ-021); the essential task fits 1440 x 900 without scrolling (REQ-020, REQ-024); "Frame all" restores the framing in under 400 ms (SC-018, REQ-018).

## Security and privacy

Each obligation is already stated in the REQ cited; no new REQ is added.
The deviations from the SPEC-057 never-collect list are in the
[deviation table](contracts/ui-security-privacy.md#deviations-from-the-never-collect-list).

- Prompt text, message text, tool input, tool output and file content are dropped before storage; only allowlisted attributes keep values, and identifiers are salted per server session (REQ-005).
- Free text rejects control characters and bidirectional overrides; `evidenceRef` paths are relative (REQ-001).
- Two credentials with separate rights; no credential remains in a URL, an access log or printed host configuration (REQ-004, REQ-012).
- The viewer takes no part in a host decision: decision hook events are refused and hook responses have an empty body (REQ-004, REQ-005).
- The pending-attention inbox receives reduced envelopes on its own route, notifies only and grants, denies or answers nothing. Question text is off by default; when the user turns it on it stays in process memory and in `GET /pending` responses, where every client with the read cookie and the view key can read it ([inbox amendment](amendment-inbox-20261224.md), REQ-037 to REQ-046).
- Dated note, 2026-12-29, to REQ-004: a browser sends the read cookie to every port of `127.0.0.1`, so the cookie alone no longer opens observed data. The open code also gives a [view key](contracts/ui-security-privacy.md#the-view-key), and its exchange answers with the page in place of a redirect.
- Dated note, 2026-12-29, to REQ-004: any program can take the port of a viewer that has stopped, so an open page uses only answers with the [answer key](contracts/ui-security-privacy.md#the-answer-key) that came with its open code.
- Dated note, 2026-12-29, to REQ-004 and REQ-005: `/hook/claude`, `/hook/pending` and `/v1/open-code` are served on a [private socket](contracts/ui-security-privacy.md#the-private-socket) in the runtime directory, where no other user can connect or listen. On the port they answer `410` to a sender with the right credential.
- Effort data stays in memory unless `--record-effort` is passed; export omits it by default and replaces absolute-path-like values (REQ-007, REQ-008).
- Tool duration is memory only, omitted from default export (REQ-022).
- Files are created exclusively with owner-only permissions and without following symbolic links (REQ-007, REQ-008).
- `executionAuthorization` is fixed to `false` and the server exposes no route that executes, schedules, grants or writes to a repository (REQ-001, REQ-004).

## Terminology

Shared terms, such as Braid, follow the root [TERMINOLOGY.md](../../TERMINOLOGY.md). Feature terms:

- Loom: working name of the viewer, command `agent-braid view` (Authorities; plan.md OD-3).
- Event kinds: the closed list of REQ-001.
- `verification`: `rehashed`, `unverified`, `derived` (REQ-001).
- Gap reasons: `subagent-usage-unattributed`, `stream-truncated`, `shape-unpinned`, `source-unsupported`, `ring-evicted`, `host-unverified`, `not-observed` (REQ-003).
- Surfaces: `web`, `mod`, `tui`, `mcp-app`; matrix statuses `planned`, `hv-pending`, `verified`, `unobserved` (REQ-011).
- Lane state: running, waiting, finished, unknown (REQ-017).
- `waitingBasis`: declared or observed (REQ-022).
- Predicted conflict versus observed collision (REQ-017, REQ-023).
- Deliveries: VIS.1a to VIS.1e (Deliveries and checkpoint and the amendments).

## Risks and assumptions

- Assumption: hosts keep exporting OTLP HTTP/JSON and posting hooks as documented on 2026-10-31, and the viewer runs on the same machine as the hosts (`assurance.json` assumptions; REQ-005, REQ-014).
- Assumption: the Claude desktop browser pane loads loopback pages; T032 recorded it with console errors unobserved, to be rechecked at T035 (REQ-014).
- Risk: a host path may not match its documentation; it is then removed and marked `not-matching` (REQ-014). T031 is partial, with Codex token-usage names unobserved, and T033 is open.
- Risk: the viewer holds never-collect categories in memory and, on request, on disk (REQ-005, REQ-007; deviation table).
- Risk: the braid picture is read as a safety ordering or permission to interleave (REQ-010; Scientific boundaries and compatibility).
- Risk: the stable ingest token outlives a viewer run (Ingest token amendment; REQ-004).
- Risk: the printed hook command names an absolute interpreter path (Hook command amendment; REQ-012).
- Risk: no screen-reader evidence exists until the VoiceOver passes of T066 and T073 are recorded (REQ-021, REQ-026).
- Risk: REQ-016 to REQ-029 are not in `assurance.json`, so they have no scenarios there until the closure task of each delivery records them (T037, T066, T074).
- Risk: if the T035 date passes without a VIS.1a slice, VIS.1 closes as Deferred (Deliveries and checkpoint; T035).

## Exit criteria

Verification is complete when the evidence below exists. Obtained so far, all present in `evidence/`: `census-20261101.json`, `hv-t030-20261101.json`, `hv-t031-20261101.json` (partial), `hv-t032-20261101.json`, `hv-t053-20261104.json`, `vendor-threejs-20261102.json`, `vis1a-local-tests-20261103.json` and `vis1a-fixes-tests-20261103.json`; the VIS.1d audit records [audit-2026-11-05.md](vis1d/audit-2026-11-05.md) and [a11y-2026-11-05.md](vis1d/a11y-2026-11-05.md) with captures in `vis1d/evidence/`.

- Each scenario SC-001 to SC-029 has a verification line in its REQ (procedures in [validation-plan.md](validation-plan.md) for REQ-001 to REQ-015, tasks for REQ-016 to REQ-029); `assurance.json` covers REQ-001 to REQ-015 only (T037, T066).
- Host probes: `evidence/hv-t033-<date>.json` is planned (T033) and absent; `evidence/hv-t031-<date>.json` is to be rerun (T031).
- VIS.1b: T021 merged on 2026-12-16 (#1985). T035 defers T014, T018, T022, T027 and T039.
- [T035 owner checkpoint](evidence/checkpoint-2026-12-14.md) records the disposition and limits.
- The VoiceOver pass of T073 and T066 is planned and absent (SC-021, SC-026).
- Closure records exist for VIS.1a ([owner-review-vis1a-closure-20261103.json](owner-review-vis1a-closure-20261103.json)) and VIS.1d ([owner-review-vis1d-closure-20261105.json](owner-review-vis1d-closure-20261105.json)); the VIS.1b, VIS.1c and VIS.1e closures are not recorded (T036, T037, T066).

Passing tests do not show that the viewer shortens locating hazards (Q-VIS1).

## Open questions

Only what the sources leave open; all belong to the owner. Task states are as [tasks.md](tasks.md) records them.

- Q-VIS1: does seeing the braid shorten the time to find a hazard or conflicting pair? It is not a requirement (Scientific boundaries and compatibility).
- T035: keep, re-scope or close as Deferred VIS.1b and VIS.2 to VIS.4, by 2027-01-31; owner note 2026-11-05: decide after real use, with a review reminder on 2026-11-19.
- Public name: decide before VIS.1 release notes (plan.md OD-3).
- T063 and T064: paused until the owner resumes them; F4 (effort per lane) not before T035 (OD-V3).
- VoiceOver passes of T066 and T073.
- T031 rerun and T033 Codex Desktop MCP Apps rendering.
- T075: opt-in viewer usage telemetry, open.
- VIS.1e: Codex and OpenCode probes T077 and T078, privacy review T079, and the T085 gate on where viewer skills live (options (a) and (b); the recommendation is (a)).

## Synchronized delegation overview (candidate amendment)

## Requirements and acceptance criteria
- REQ-030: With at least one visible child strand, Loom must render the delegation map above the timeline on desktop. Given a session without observed children, the timeline occupies the primary area.
- REQ-031: Both panels must render the same visible event prefix.
  Acceptance: A forward step followed by its reverse must restore the identical visible event prefix.
- REQ-032: Selecting a tool event must preserve its sequence number in Details.
  Event selection highlights its strand. Strand selection highlights the corresponding row. Neither action changes the playback cursor.
- REQ-033: The map must display only parent relations supplied by the adapter. An unknown parent stays unlinked. A close with unknown outcome shows “Closed · outcome unknown”; a close alone never animates successful delivery.
- REQ-034: Each visible node must show its label and latest visible activity. Show up to five child nodes plus the session. Prioritize a selected child, then most recently active children at initial layout; break ties by opening sequence. Keep occupied slots stable during ingest. Explicit selection of a grouped child replaces the last unselected visible slot. Provide a count and expandable list of remaining filtered children.
- REQ-035: The session must stay selected during live updates. At initial load prefer a valid explicit session, otherwise the eligible session with the latest retained event in model order. A disconnect must surface the existing stale indicator.
- REQ-036: A user must be able to select Timeline only, inspect events with the keyboard and disable motion through the system preference. Below 768 CSS pixels expose one full-width view at a time; switching preserves session, cursor and event selection.
## Acceptance scenarios
**SC-030:** Given a desktop session with three observed children, when the user opens Loom, then one session root and three child nodes appear above the timeline. Covers REQ-030.

**SC-031:** Given a replay positioned before a known close, when the operator steps forward and backward, then the original visible event prefix is restored. Covers REQ-031.

**SC-032:** Given two tool calls on the same strand, when the second marker is selected, then Details shows the second event sequence and the cursor remains at its original position. Covers REQ-032.

**SC-033:** Given a close event with unknown outcome, when the renderer processes it, then the node closes with unknown outcome and zero result-delivery pulses. Covers REQ-033.

**SC-034:** Given six visible children, when the overview first opens, then five individual children and one grouped child are accounted for. Covers REQ-034.

**SC-035:** Given a user inspecting a past event, when a second session receives a newer event, then the original session and replay position remain selected. Covers REQ-035.

**SC-036:** Given a viewport of 767 CSS pixels, when the operator switches views with the keyboard, then both views expose the same selection and event prefix. Covers REQ-036.


The [T035 checkpoint](evidence/checkpoint-2026-12-14.md) records the operator observations and scope decision. T087 lacks a per-view observation breakdown. The historical assurance covers its original candidate.
