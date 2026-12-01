# SPEC-081: Tasks

Stable task IDs. Completion requires obtained evidence; task completion does not
imply native-host, release or founder acceptance. `quick` means
`.venv-speckit/bin/python -m scripts.validate_change --base develop --profile quick`.
No task here grants execution authority, starts a native harness session, writes the
owner's real host configuration or publishes before T012. Every advisory output
keeps `executionAuthorization` false.

## Phase P0 — review

- [x] T001 (REQ-001 / SC-001): Owner review of spec, plan (and ADR if any); decide or defer OD-1 to OD-7 and name the authorized tasks.
  Dependencies: none. Target files: `spec.md`, `plan.md`, a new dated owner record.
  Verification: procedure_001. Planned evidence: `evidence/t001-owner-review.md`;
  obtained: that record (2026-11-30). OD-1 to OD-7 reviewed: OD-1, OD-2, OD-3, OD-4
  and OD-5 took the recommended option, with
  OD-2, OD-3 and OD-5 provisional until T004; OD-6 and OD-7 deferred; OQ-1 open.
  Authorized: T003 only; T004 needs its own owner yes.
- [x] T002 (REQ-001 / SC-001): Run the Codex review of this spec on the merged candidate; record raw output and triage.
  Each finding is confirmed, fixed or rejected with a reason. Independent model
  review, not human review. Dependencies: this PR merged. Target files:
  `review/codex-t002-20261130.md` (packet). Verification: procedure_001. Planned
  evidence: `evidence/t002-codex-review.json` and its raw output; obtained: both
  (owner run 2026-11-30 on `a8a3d7be`, raw sha256 `7c5f8e67…`). 22 findings: 13
  confirmed and fixed in this spec's documents, 2 confirmed and partly fixed (S81-003,
  S81-015), 1 confirmed with no change (S81-022), 6 confirmed and waiting for an
  owner decision (S81-008, S81-011, S81-014, S81-018, S81-019, S81-020;
  `ownerQuestions` in the record), 0 rejected. The owner answered all six and OQ-1
  on 2026-11-30 with the recommended options (`evidence/owner-decisions-20261130.md`).

## Phase P1 — observation

- [x] T003 (REQ-002 / SC-002 REQ-014 / SC-015 REQ-015 / SC-016): Write the one-command Pi and ThinkRail capture script with a dry-run mode and a disposable profile.
  Modelled on `scripts/har_codex_capture.py` (#1421): pinned binary hash and
  version, environment built from scratch, raw output private (mode 0700), redacted
  shape summary with hashes. Sign-in: the owner signs in once, in their own
  terminal, into a dedicated sign-in location that only the capture uses (as
  `~/agent-braid-auth/codex` in #1421), never the real Pi configuration; the script
  checks its presence only, refuses without it and never falls back to ambient
  credentials; rows that need a provider stay `unobserved` if no such location
  works. Tests use a fake binary that records its argv and stdin, so a dry run that
  invokes a prompt fails. Dependencies: T001, T002. Target files: `scripts/pi_host_capture.py`,
  `tests/test_pi_host_capture.py`. Verification: procedure_002, then `quick`.
  Planned evidence: `evidence/t003.json`; obtained: that file (2026-12-01, #1867): `scripts/pi_host_capture.py` with `--dry-run`, Pi rows driven in a disposable HOME; the T004 owner capture run is not done.
- [ ] T004 (REQ-002 / SC-002 SC-003 REQ-013 / SC-014 REQ-014 / SC-015 REQ-015 / SC-016): Owner runs the capture; commit the redacted Pi and ThinkRail matrix and amend the spec where a row contradicts it.
  Rows: `pi install` from npm, Git and local path; skill and extension loading; Pi
  core `mcp.json` support; configuration and session paths; session JSONL shape;
  ThinkRail package install, MCP per-call approval and skill import. Each row names
  its probe, the expected observable and its control. Unobserved rows stay
  `unobserved`. A missing Pi core MCP reader selects OD-3 only when it is observed:
  Pi core and ThinkRail MCP discovery are probed separately with a fixture server
  that answers a direct stdio client, at a configuration location Pi is observed to
  read; a failed control leaves the row `unobserved`, never absent. Dependencies: T003.
  Target files: `evidence/pi-capture/`, `spec.md`. Verification: procedure_002,
  procedure_003. Planned evidence: `evidence/pi-capture/summary.json`; obtained: none.

## Phase P2 — design

- [ ] T005 (REQ-003 / SC-004 REQ-004 / SC-005): Draft the Pi surface contract and the Pi surface ADR (OD-6) from the T004 matrix; owner review.
  The contract names, from the observed rows: the Pi package root (the existing
  `package.json` is OpenCode's and stays unchanged), the single owner of the Pi
  server registration and its command, and how Pi enters the harness inventory
  without making existing `braid-harness-profile/v0.2` records refuse.
  Dependencies: T004. Target files: `contracts/pi-surface.md`, a new ADR under
  `docs/adr/`. Verification: procedure_003 (design checked against the T004 matrix)
  and the owner review record; procedure_004 and procedure_005 verify the built
  artifacts in T006 and T007. Planned evidence:
  `evidence/t005-owner-review.md`; obtained: none.

## Phase P3 — build

- [ ] T006 (REQ-003 / SC-004 REQ-011 / SC-012 REQ-012 / SC-013): Add the Pi package target to the plugin build with the packaged skills (eight when the baseline artifact packages the SPEC-080 `harness` skill) and byte-identity checks for the other hosts.
  The skill set is the one the baseline artifact ships to the other hosts (seven
  until SPEC-080 T005 packages `harness`), not the skill sources present.
  Dependencies: T005, OD-1, OD-2, OD-4. Target files:
  `scripts/build_native_plugin.py`, plugin build tests. Verification:
  procedure_004, procedure_010, then `quick`. Planned evidence: `evidence/t006.json`; obtained: none.
- [ ] T007 (REQ-004 / SC-005 REQ-010 / SC-011): Register the unchanged `agent-braid` server in Pi's `mcp.json` through the bundled launcher, or implement the OD-3 fallback.
  Explicit `workspaceId`, `reconnect-required` kept; differential test against the
  Codex and Claude results. Registration uses the bundled launcher's
  `plugin serve` command, never `Selection.server()`'s legacy `tooling serve` with
  fixed roots; only the owner named in T005 writes the entry, and no MCP entry is
  written in the OD-3 fallback. Dependencies: T005, T006, OD-3. Target files:
  `scripts/build_native_plugin.py`, `agent_braid/tooling_install.py`, tests.
  Verification: procedure_005, procedure_008 (route-boundary behaviour). Planned
  evidence: `evidence/t007.json`; obtained: none.
- [ ] T008 (REQ-005 / SC-006 REQ-009 / SC-010): Add the `pi` installer profile and Pi to the host lists; add Pi to the harness host registry as unqualified, offline only.
  Receipt-owned edits only; install and update refuse a modified owned entry with
  `changed_digest`, uninstall keeps it and reports it as a residual (SC-006 as
  amended 2026-11-30). The registry refuses native sessions identified as Pi or as
  ThinkRail before any launcher call (default until the OD-6 ADR decides ThinkRail's
  host identity). Pi's `hosts.json` entry and the digests it changes are the only
  shared-byte change (REQ-011 as amended). OpenCode is already in the registry (SPEC-080 T006); Pi enters as T005
  specifies, keeping the Claude and Codex gate set and existing `v0.2` profile reads.
  The exact host lists in `tooling_install.py` (asset metadata check) and
  `scripts/reproduce_native_plugin.py` (provenance hosts) move with `hosts.json`.
  Tests with fake binaries cover `install.sh` explicit `pi`, absent Pi, `all`,
  `auto`, deprecated `both` and dry run. Dependencies: T005, OD-5.
  Target files: `agent_braid/tooling_install.py`, `agent_braid/tooling_cli.py`,
  `agent_braid/plugin_cli.py`, `install.sh`, `integrations/agent-braid/hosts.json`,
  `agent_braid/harness_hosts.py`, `agent_braid/harness_components.py`,
  `agent_braid/harness_lifecycle.py`, `scripts/reproduce_native_plugin.py`, tests.
  Verification: procedure_006, then
  `quick`. Planned evidence: `evidence/t008.json`; obtained: none.
- [ ] T009 (REQ-006 / SC-007): Implement the read-only `plugin doctor --host pi` diagnosis for skill and server collisions, ThinkRail-imported duplicates and Gentle AI rewrites.
  Runs under a write monitor in tests; one mutation control per finding kind.
  Findings use only discovery and import locations that T004 observed; a source it
  could not observe reports `unknown`. A missing or modified receipt-owned entry is
  reported without naming the process that changed it. Separate fixtures for server
  collision, removal and rewrite. Dependencies: T004, T008. Target files: `agent_braid/plugin_pi.py`,
  `agent_braid/plugin_cli.py`, `tests/test_plugin_pi.py`. Verification:
  procedure_007, then `quick`. Planned evidence: `evidence/t009.json`; obtained: none.
- [ ] T010 (REQ-007 / SC-008 REQ-010 / SC-011): State in setup and docs that Pi has no permission layer and that Agent Braid adds no execution authority; check that no packaged text issues a grant.
  The limit goes only in Pi-only material (the Pi package's own files, the Pi section
  of `docs/tooling/INSTALL.md`) and `docs/tooling/NATIVE_PLUGINS.md`; the shared
  setup skill stays unchanged (SC-008 as amended 2026-11-30).
  Dependencies: T006, T007. Target files: Pi package files,
  `docs/tooling/NATIVE_PLUGINS.md`, `docs/tooling/INSTALL.md`,
  `docs/tooling/HOSTS.md`, plugin tests. Verification: procedure_008. Planned
  evidence: `evidence/t010.json`; obtained: none.

## Phase P4 — candidate and release

- [ ] T011 (REQ-008 / SC-009): Run the native observation runbook on the built candidate in disposable Pi and ThinkRail profiles.
  Each row observed, contradicted or `unobserved`; a contradiction blocks release.
  Before the run, T011 freezes, bound to the candidate artifact hash, the mandatory
  rows (Pi package install and skill load, ThinkRail package install and skill
  import, and the MCP or fallback route selected by OD-3) and the conditional rows.
  Dependencies: T006 to T010. Target files: `t011-runbook.md`,
  `evidence/native-observation.json`. Verification: procedure_009. Planned
  evidence: `evidence/native-observation.json`; obtained: none.
- [ ] T012 (REQ-008 / SC-009): Record the owner release decision for the first alpha after alpha.10 that carries Pi (OD-7), or a no-go.
  Refuses release when a mandatory row is unobserved or any row is contradicted; the
  owner decision cites the same candidate hash as T011.
  Dependencies: T011, green CI on the release candidate. Target files:
  `release-acceptance.md`. Verification: procedure_009. Planned evidence:
  `evidence/release.json`; obtained: none.
