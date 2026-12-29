> **Candidate boundary:** The commands and behavior documented here describe the telemetry source change reconstructed on rewritten develop `e474320eb763c33846665a0870677977b47d7a06`. They do not record an installation or native-host observation on this new candidate. Historical evidence remains bound to `4f0a6bf40779` / `b3809cbbaa0a`; current candidate validation and admission are pending. Pilot **NO-GO**.

<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Local technical telemetry

The [canonical owner decisions](../../specs/046-local-technical-telemetry/owner-decisions-20261016.md) keep the pilot **NO-GO** and T017/T018/T010 open. They grant no host/provider launch or collection consent and do not change the preview/digest installation flow or default-off telemetry.

**Status:** SPEC-047 source integration candidate; [existing b2cf Luna review](../../specs/047-local-technical-telemetry/integration-review.md) completed. Integration-delta review/validation, native admission and final acceptance remain separate. Telemetry is **off by default**, uses only local storage and has no upload service, daemon or additional provider cost.

## Choose consent

For one analysis, choose `--telemetry local`. Omit it or use `--telemetry off` to collect nothing. No environment variable, skill or report command enables collection.

```sh
agent-braid analyze /absolute/input.json --format text --telemetry local
agent-braid analyze-git /absolute/git-request.json \
  --provenance-output /absolute/private/provenance.json --telemetry local
```

The opt-in `system-one` CLI group accepts the same flag on the group and on each subcommand (`capabilities`, `decide`, `report`, `purge`), for example `agent-braid system-one decide /absolute/input.json --telemetry local`. It records one operation, `system-one`, on surface `cli`, with the `calls` and `duration` metrics only: no classification or missing-summary metric, and no subcommand name. A `decide` abstain or defer counts as `ok`; a refusal or a declined `purge` counts as `refused`. This telemetry is separate from the System One shadow store, which is enabled only by `tooling serve --system-one shadow` and never by this flag.

The experimental `harness` CLI group accepts the same flag on the group and on each subcommand, for example `agent-braid harness capabilities --telemetry local`. It records one operation per subcommand on surface `cli` (`harness-inspect`, `harness-validate`, `harness-prepare`, `harness-status`, `harness-recover-inspect`, `harness-compare`, `harness-capabilities`, `harness-registry-status`, `harness-evaluation-summary`, `harness-evidence`), with the `calls` and `duration` metrics only. Exit 0 counts as `ok`, the sanitized refusal envelope (exit 2) as `refused` and an uncaught failure as `error`. No record, path, hash, attempt id, argument or verdict is stored. These names are [batch v4](../../specs/047-local-technical-telemetry/data-contract.md#batch-v4-additions-har-wave-1) vocabulary.

The new portable MCP service accepts `agent-braid tooling serve --source-root /absolute/repository --result-root /absolute/private/results --telemetry local`. To persist that choice in its host configuration, add `--telemetry local` to `tooling configure|install|update`, inspect the preview and repeat the exact selection with its digest to apply. Preview and installation do not start collection. Consent belongs to that configured server process; direct CLI analyses still require their own flag. Repeat the flag on updates to retain local consent; the default selection is off. Use a previewed update with `--telemetry off` to disable future server collection. Restart the configured server separately when authorized; this documentation does not launch it.

The native plugin persists its consent with a previewed `plugin setup --telemetry local|off` and records its delegated workspace calls as surface `mcp`; see [native plugins](NATIVE_PLUGINS.md#local-telemetry-consent). `tooling doctor` reports requested and statically configured modes from the selected server arguments, retention and no-upload policy without reading or creating metrics. `telemetry status` describes storage and default consent; it cannot infer modes of other running processes. Skills only guide existing tools and never activate telemetry or collect metrics themselves. The legacy `agent_braid.mcp_runtime` endpoint is outside coverage.

The activity viewer has its own opt-in: `agent-braid view serve --telemetry local` counts viewer starts, page loads, accepted or refused hook and OTLP ingest requests, and which parts of the page are used (Loom or Explore 3D, filters, a selection, Details, the side panel tabs, the 3D camera), by calls only. It never stores what was selected or filtered, a session, agent, path or repository; activity from several repositories is summed. See [the viewer guide](VIEWER.md#usage-telemetry) and [batch v3](../../specs/047-local-technical-telemetry/data-contract.md#batch-v3-additions-spec-061).

## What is retained

The store is at `~/.local/share/agent-braid/telemetry/`, or at `telemetry/` in `AGENT_BRAID_HOME` when that variable is set ([which store a command uses](#which-store-a-command-uses)). It contains SQLite daily counters and coarse duration histograms for portable MCP tool invocations and CLI `analyze` / `analyze-git` / `system-one` / `harness`. CLI timing begins after argument parsing and covers dispatched input reading, analysis and output; MCP timing covers the service invocation through its envelope (for the native plugin, the router call including its own checks). Exact durations exclude the final store write, whose added cost is measured separately. `ok` means interface completion, not execution authorization or a positive domain verdict. Protocol and schema refusals that never reach a tool are outside coverage, but every refusal inside the plugin router is counted as a `refused` call (reconnect-required after a registry change, unknown workspace, malformed arguments, busy admission, full inventory), and the plugin `plugin-status` and `workspaces` calls are counted too, by `calls` only. It counts reliability outcomes (ok/refused/error/cancelled/unknown), a closed `refusal-reason` for each refused plugin call and each degraded plugin start, and only the four analyzer summary categories: independent-candidate, ordered, conflicting, unknown. Missing/incomplete summaries, including results returned by artifact reference, are counted as unavailable. Internal calls are not counted again. Discovery, prompts, resources, parsing errors before CLI dispatch, forecasts and external hosts are outside coverage.

### Which store a command uses

This is not in a published version yet. `0.1.0-alpha.10` and earlier always use `~/.local/share/agent-braid/telemetry/`, also with
`AGENT_BRAID_HOME` set.

- **Without `AGENT_BRAID_HOME`** nothing changes: the store and its data stay where they were.
- **With it,** every writer and every `telemetry` command uses `$AGENT_BRAID_HOME/telemetry/`, and the harness spans use
  `$AGENT_BRAID_HOME/otel-spans/`. So a test or a script that sets the variable does not reach the data of the user. A value that
  is not an absolute path is refused: nothing is counted or deleted, and the other store is not used in its place.
- **If you had the variable set before the update,** your earlier counters are still in the old place and the reports begin
  empty. To see them, run the command once without the variable: `env -u AGENT_BRAID_HOME agent-braid telemetry report`.
- **The server and your shell can differ:** a host can keep the variable from its MCP server, or give it one that your shell does not
  have. `telemetry.store.location` of the MCP tool `plugin-status` shows the store that the server writes. `plugin doctor` shows
  there the store of its own shell. If the location of the server is `~/.local/share/agent-braid/telemetry`, run the `telemetry` commands without
  the variable; if it is another directory, set the variable to the directory that contains that `telemetry`. Do not use
  `registryHome` as the value: without the variable, or with `--home`, the store is not in that directory, and the report would be empty.
- `telemetry purge` does not withdraw a consent, so a server that has it creates the store again at its next call.
- The [System One shadow store](SYSTEM_ONE_SHADOW.md) does not follow the variable.

## Refusal reasons and plugin starts

Every refused MCP call through the native plugin, and every refused plugin start, adds one `refusal-reason` count in a fixed bucket: `registry-root-missing`, `registry-unsafe-path`, `registry-shape`, `migration-required`, `reconnect-required`, `workspace-unregistered`, `admission-busy`, `inventory-full`, `grant-missing`, `arguments-invalid` or `other`. The bucket is chosen where the refusal is raised, never from message text, and no message, path, workspace identifier or tool argument is stored. The standalone `tooling serve` adds the same reasons for refusals raised inside the service. `telemetry report` shows them as metric `refusal-reason` next to the refused `calls`.

The plugin server also counts one `serve-start` per start (surface `lifecycle`) with outcome `ok` (every registered workspace served) or `refused` (a registered workspace was quarantined or unavailable) and its bucket. It is written only with consent `local` and only after the registry passed schema, privacy and shape validation, so a corrupt, non-private or not-yet-migrated registry leaves no trace, and `plugin doctor` or status reads never count as starts. There is no stop event, session duration or build/version dimension.

No requests, full results, exceptions, code, prompts/responses, paths, URLs, names, commits, credentials or repository/user/team identifiers or hashes enter the store. Durations become fixed bins: ≤1, ≤10, ≤100, ≤1000, ≤10000 and >10000 ms; exact durations and individual event order are discarded. Daily aggregates can still reveal activity patterns and do not guarantee anonymity.

Storage uses private 0700/0600 permissions and refuses symlink/hardlink, repository, public, corrupt, oversized or busy destinations. It is intended for owner-controlled local POSIX filesystems (macOS/Linux); it refuses telemetry on unsupported systems while leaving analysis results intact. The main SQLite file is capped at 4 MiB with headroom for its DELETE rollback journal and lock under a 10 MiB total. FULL auto-vacuum and secure deletion reclaim free pages on commit without creating a VACUUM transient database. Each of the local-total, unexported-delta and imported tables has at most 4096 cells; at most 2048 unexpired batch IDs are retained. Capacity failures drop optional measurements and never change the product response.

The current UTC date and previous 29 dates are retained. Enabled writes and management commands expire data; no background process deletes inactive files exactly at their anniversary. Existing expired rows are securely deleted on the next successful operation. Collector faults leave product outputs, permissions, MCP envelopes and exit codes intact. Known failures are available only in the observing process's memory; a later CLI process reports its own count, not a recovered lifetime total. Crashes before finalization and other-process losses remain unknown. The store lock waits at most 250 ms; this can add latency under contention. SQLite also has a 250 ms busy timeout, and stalled filesystem calls have no separate hard deadline.

## Inspect and exchange aggregates manually

```sh
agent-braid telemetry status --format json
agent-braid telemetry report
agent-braid telemetry report --format json
agent-braid telemetry export /absolute/private/telemetry-batch.json --format json
agent-braid telemetry merge /absolute/private/received-batch.json --format json
agent-braid telemetry purge          # deletes nothing: it says what it would delete, and where
agent-braid telemetry purge --yes --format json
```

Create/select a private parent directory outside repositories for export. Export creates a private local file; it never sends it anywhere. Only incremental, previously unexported local cells are drained. Two batches may cover the same date but contain disjoint measurement sets. Imports contribute to reports and are never re-exported, avoiding transitive overlap. Copy a batch unchanged to another local store for explicit merge. Strict schema, finite integer bounds, fixed enums, valid dates, row and 1 MiB input limits apply. Exports use batch schema v4; merge accepts v1 to v4. The store format is unchanged, so an older build still writes to and reports the same store, but it refuses newer batches and cannot export a store that holds cells of a newer vocabulary: export and merge with a current build. Imported aggregates are self-reported; these checks cannot authenticate their origin or detect copies deliberately assigned a different ID. Unknown fields and duplicate JSON members refuse (exit 2 with a fixed diagnosis); successful management commands return 0.

A fresh random UUID v4 identifies each batch; there is no persistent installation identifier. Reimporting an unchanged batch is a no-op; the same ID with altered data refuses. Local exports are remembered so importing your own export cannot double-count it. A failed write retains the same pending batch for retry; retry to a valid new file, or the same file if it contains the complete matching bytes. Resolve/remove a partial user-owned output explicitly before retry. A pending batch is discarded whole when its oldest date expires, and its discarded call count is reported; delivery before a failed acknowledgement can remain unknown. This may discard newer export deltas in that batch; the report's retained local totals remain separate.

Each retry synchronizes the matching file itself and its parent directory before clearing the pending export. A synchronization failure preserves the pending batch. Import and retry reads validate the opened regular file with no-follow/nonblocking flags, so a final-path replacement by a symlink or special file is refused. Imported inputs need not be private or outside repositories. When required secure-opening flags are unavailable, management commands return the fixed refusal diagnosis; export checks directory-sync support before draining a batch. Failed export-writer initialization closes the descriptor and retains the pending batch for retry. Keep parent directories under owner control; protection against a hostile process rewriting ancestor paths under the same OS identity is outside this storage domain. Merge deduplication compares canonical JSON content: whitespace/object-key order is insignificant, while row order remains significant.

Uninstall removes receipt-owned integration assets and keeps metrics. `purge` needs the option `--yes`: without it the command deletes nothing, names the directory and the files that it would delete, and ends with exit status 2 (`0.1.0-alpha.10` and earlier delete at once). It removes the database file with the local cells, pending exports and deduplication; the lock file stays. It does not open the database, so it also removes a damaged one. The file is deleted and not overwritten: its old content can stay on the disk until the system uses the space again. It does not change the consent. A command on the store that is refused names the store directory. Stop/disable separately authorized active collectors first if you need it to remain empty. Purge resets deduplication, so importing old batches afterwards can count them again. Exported files, filesystem snapshots and backups are user-managed and are not removed or revoked by purge. Unexpired batch IDs are retained until their last contained date expires; expired imports refuse.

## Audit host logs against the store

The packaged `telemetry-audit` plugin skill, or `agent-braid telemetry audit-logs [--since YYYY-MM-DD] [--format json] [--cache-root DIR]`, compares this plugin's host MCP logs with the store. It reads only `mcp-logs-plugin-agent-braid-agent-braid/*.jsonl` under the host CLI cache (bounded: regular non-symlink files, 4 MiB per file, 128 MiB total), keeps only the UTC day, the event kind, a per-run salted hash of the session and a closed class (tool name from the fixed operation list, ok/refused/error, a fixed failure class, a startup refusal class), and discards paths, working directories, project directory names, arguments and free text. It prints to the terminal, writes nothing, never uploads and runs without the MCP server. The default window is the last seven UTC days.

It reports startup refusals by class and distinct session (the same refusal is logged twice by the host and counted once), connection failures, ok/refused/error per operation per day, and a per-day, per-operation reconciliation of log `Calling MCP tool` events against the store's `calls`, flagging every gap inside the 30-day retention. Without a host log cache the comparison is `unavailable`, not a gap. Alerts are `startup-refusals`, `reconciliation-gap` and `store-empty`. Log classes are matched on fixed phrases and may mis-bucket; the audit takes the exact refusal bucket only from the store. A gap is a prompt to inspect, not a cause: it can come from consent being off, a session that predates consent, a build that did not yet count `plugin-status`/`workspaces`, or a death before the store write. It also lists what telemetry cannot see. Run it before each wave next to `analyze-work`; it grants nothing.

## Harness spans (SPEC-086, experimental)

Harness spans are a separate, opt-in path with its own private store. They are not
part of the store above and never enter it: the SPEC-047 store, batch v4, vocabulary
and consent rules are unchanged, and no span id, hash or sub-day time is written
there. The mapping contract is `agent-braid-otel-genai/v0.1`, pinned to one
OpenTelemetry GenAI convention revision (status Development, so expect it to change).
The owner adopted the metadata mapping on 2026-12-17 (SPEC-086 T015, ADR 0047 Accepted) for
the measured records only: one machine, Claude Haiku. It stays opt-in and off by default. The code is in the plugin package
from `0.1.0-alpha.10`, because the package has the whole command line. ADR 0047 authorizes no default, activation or release,
and the owner has not named the alpha that carries it (SPEC-086 OD-8).

**Emission.** Off by default. The only writer is the offline command
`agent-braid trace derive`: running it is the explicit local mode and its consent.
It reads existing harness records (SPEC-048 journals and observations, SPEC-049
evaluation reports with their registrations, SPEC-082 trial records) and writes one
span file. No other command writes spans, including one run with `--telemetry local`.
`OTEL_*` environment variables are never read, skills cannot enable it, and no host
exporter is configured or host OTLP ingested. Spans carry outcome classes, hashes,
counts and recorded times only, plus `agent_braid.execution_authorization = false`;
never a score, verdict, prompt, message, tool argument or result, path, user, host or
repository name. Untimed tool events are counted, never given invented times, and a
required attribute missing from a record is flagged as a conformance gap, never
guessed.

**Store.** A private directory beside the telemetry store (`otel-spans`, also in `AGENT_BRAID_HOME` when it is set;
0700 directory, 0600 files, no links, outside any repository), bounded by the SPEC-047
size limits, with the current UTC date and 29 earlier dates kept (30 UTC days) when
`trace derive` writes.

```sh
agent-braid trace derive --journal /absolute/private/journal \
  --evaluation /absolute/report.json /absolute/registration.json
agent-braid trace status
agent-braid trace purge
```

`trace status` is read-only. `trace purge` removes every local span file.

**Export.** A separate command sends the pending span files as OTLP/HTTP JSON:

```sh
agent-braid trace export --endpoint http://127.0.0.1:4318/v1/traces
```

It never runs during a harness run. In v0.1 the endpoint must be a literal
`http://127.0.0.1` or `http://[::1]` URL: host names (including `localhost`), other
addresses, redirects and proxies are refused or ignored and the request body is
bounded. A file is marked sent only after a 2xx response. A refused, unreachable or
unacknowledged send keeps the file pending; the retry carries the same bytes and span
ids, so a receiver may see a duplicate and drop it by id.

**Exported spans cannot be recalled.** `trace purge` deletes local files only. Once a
span has been sent, the receiver owns that copy; Agent Braid cannot delete, revoke or
correct it, and a receiver that stored a body without acknowledging it may hold a
copy that Agent Braid never marked as sent. Send only to a receiver you control and
trust with per-event times, candidate hashes and outcome classes,
which are more identifying than daily aggregates.

**Audit.** `agent-braid telemetry audit-logs` and the `telemetry-audit` skill add a
read-only span section: span mode, span files per UTC day, dropped-attribute counts
and export state (pending and exported files). The audit writes nothing, takes no
retention pass and opens no socket. Every audit result,
refusal included, carries `executionAuthorization: false`. It cannot show span
content (none is stored) or what a receiver holds after export.

Spans are observation, not verdicts: no command turns a span, a backend dashboard or a
score into a promotion or a grant. The fixture check of SPEC-086 H1 is recorded
separately and is not a performance or quality claim.

## Evidence boundary

These are product diagnostics. They are not complete native process receipts, complete-cost accounting, experimental rows, learned-model inputs, anonymity certification or scientific results. SPEC-034–037/045 keep their own consent/admission contracts. SPEC-044 keeps native inventory/loading/use, 108 attempts, CLI baseline, human evaluation and founder acceptance separate. The prior SPEC-044/T004 closure remains bound to `482fbcc`; [new-candidate admission](../../specs/044-ai-tooling-evaluation/candidate-admission-matrix.md) remains pending.

See [SPEC-047](../../specs/047-local-technical-telemetry/spec.md), [data contract](../../specs/047-local-technical-telemetry/data-contract.md), [validation plan](../../specs/047-local-technical-telemetry/validation-plan.md) and [M4.5 alignment](M45_ALIGNMENT.md).

The [synthetic overhead procedure](../../specs/046-local-technical-telemetry/measure_overhead.py) measures warm CLI/MCP calls with alternating off/local modes. [Recorded measurements](../../specs/046-local-technical-telemetry/evidence/review-overhead-final.json) are descriptive for one local synthetic fixture, not a production or native-host latency guarantee.
