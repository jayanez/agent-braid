# Tasks — Companion plugin for automatic notices

All tasks are pending. Nothing is implemented, built, installed or observed on a host. Planned evidence only; obtained evidence: none.

Revision r1 (2026-12-24) applied the findings of a first design review; see the specification's [Evidence and unresolved findings](spec.md#evidence-and-unresolved-findings). That review is not T001's record: T001 stays open until its dated record exists.

Order: T001 and T002 come first. Each piece is observed on a host before the next one is built (T006 before T007 before T008). The inbox hooks (T010) do not wait for pieces 2 and 3.

## Decisions and probe

- [ ] T001 (REQ-002 SC-002 REQ-006 SC-006 REQ-010 SC-010 REQ-014 SC-014): Independent review of this design by a Claude Fable agent that did not write it, given the specification and the two ADR drafts only. It tries to refute: that the design, as revised, leaves SPEC-058 only in the four points of decision 16; readings I-1 to I-9, each with its stated authority; the write-only record line of I-1, which is a new reading and is adopted only if this record says so; open question OQ-2. Its record also carries OQ-6 to the owner's final list as one line, and OQ-7 if it refuses the record line. Where it disagrees, the conservative option named in the specification applies and the specification is corrected before any code. Output: a dated record `evidence/delegated-decisions-<date>.md` that opens "Decided by the tech lead agent under the owner's delegation of 2026-12-24", names both models, and gives for each item the question, the decision, the reason and how to undo it. Dependencies: none.
- [ ] T002 (REQ-003 SC-003 REQ-005 SC-005 REQ-008 SC-008 REQ-019 SC-019 REQ-020 SC-020): Run the host probe of [probe-protocol.md](probe-protocol.md) in an isolated profile, at most 12 sessions, each counted in the shared session ledger before it starts. Record `evidence/probe-<date>.json` with the host version, each observation as specified and the design option each result selects. The receipt holds the SHA-256 of every file of the probe plugins. Correct the registration table and the declared minimum version from the results; the H5 list is not shortened. An observation that was not made is recorded as not made. Dependencies: T001.
- [ ] T003 (REQ-001 SC-001): Move the ADR 0050 and ADR 0051 drafts to `docs/adr` with their README rows, in the single authority pull request that also refreshes the 24 current authority snapshots. Write this feature's `assurance.json` in the same pull request. Files: `docs/adr/0050-companion-notices.md`, `docs/adr/0051-inbox-observer.md`, `docs/adr/README.md`, `specs/094-companion-notices/assurance.json`. Dependencies: T001, T002.

## Piece 1: `hook-check`

- [ ] T004 (REQ-004 SC-004 REQ-007 SC-007 REQ-013 SC-013 REQ-021 SC-021): Test first, then implement `agent-braid plugin hook-check`: input parsing with the closed field list, fresh registry read, the containment test before any `git`, the git environment allowlist and the 2 s deadline that stops its own `git` children, the two output shapes in their exact serialization, the owner-only temporary directory with its removal on exit, deadline and `TERM` and the sweep of leftovers older than 10 minutes, and a process and file-access trace harness for the tests. `session_id` is not read. No MCP tool, no admission lock, no telemetry count. Files: `agent_braid/plugin_hook_check.py`, `agent_braid/plugin_cli.py`, `tests/test_plugin_hook_check.py`. Dependencies: T001; the overlap fix and the `textualMerge` field of the analysis tracks merged.
- [ ] T005 (REQ-006 SC-006 REQ-014 SC-014): Test first, then implement the mode and switch files, `agent-braid plugin notices --mode`, `--status` with the mode source and the counts by handler, outcome and error code, `--inbox` and `--inbox-text`, the ten-field record line appended in one write, the record grammar with `executionAuthorization` false, the failure lines with their closed codes, the 256 KiB bound, the 7-day rotation without a lock, and removal of `notify/` and of leftover temporary directories by the full-deletion order. No session digest, no notice digest, and no read of the record on the hook path. Files: `agent_braid/plugin_notices.py`, `agent_braid/plugin_cli.py`, `tests/test_plugin_notices.py`. Dependencies: T004; T001's record adopted the record line of reading I-1. If it refused it, this task is not built and OQ-7 goes to the owner.

## Companion package

- [ ] T006 (REQ-002 SC-002 REQ-003 SC-003 REQ-005 SC-005 REQ-008 SC-008 REQ-020 SC-020): Test first, then write the companion tree: manifest, `hooks/hooks.json` equal to the registration table as corrected by T002, with H5 as two matcher groups, and `notify-hook.sh` with the wrapper contract: the output whitelist, the watchdog, the failure lines and the runtime lookup rule limited to its own marketplace directory. Tests run the wrapper under `dash` and the macOS `sh` against synthetic plugin caches and fault-injecting fake runtimes (among them one that ignores `TERM`), classify every matcher by the host's documented rule, and scan the tree for the forbidden strings. Files: `integrations/agent-braid-notify/.claude-plugin/plugin.json`, `integrations/agent-braid-notify/hooks/hooks.json`, `integrations/agent-braid-notify/scripts/notify-hook.sh`, `integrations/agent-braid-notify/README.md`, `tests/test_notify_companion.py`. Dependencies: T002, T004.
- [ ] T009 (REQ-001 SC-001 REQ-018 SC-018 REQ-020 SC-020): Build and install: second marketplace entry, own inventory and verification, the package-name check extended to the two names, `install.sh --with-notices` with its own host version check and its refusal for a marketplace given as a directory path, a validation-profile rule for `integrations/agent-braid-notify/**`, and the test that the main plugin tree is byte-identical with and without the companion. The existing no-hooks assertions of `tests/test_plugin_package.py` and `tests/test_orchestration_governance.py` stay unchanged and passing. Files: `scripts/build_native_plugin.py`, `install.sh`, `scripts/validate_change.py`, `tests/test_plugin_skill_naming.py`, `tests/test_validation_profiles.py`, `tests/test_notify_package.py`. Dependencies: T006.

## Pieces 2 and 3

- [ ] T007 (REQ-009 SC-009 REQ-010 SC-010 REQ-012 SC-012): Test first, then implement the `Stop` report as recorded only: candidate selection, the cap of 8, the `kind: git` call, template N1 built in memory, the trigger conditions (with a non-empty or absent `background_tasks` as work in flight), the `would-warn` and `shared-files-clean-merge` lines, and `{}` on standard output in every mode. No once-only rule and no session state. Conformance vectors cover the eight seeded cases of SC-009 and the adversarial names of SC-012. Then observe on a host in an isolated profile, with a seeded conflict, that the turn ends as without the companion and that the line is recorded, and record the receipt. Files: `agent_braid/plugin_hook_check.py`, `tests/test_plugin_hook_check_stop.py`, `tests/fixtures/notify/`. Dependencies: T004, T005, T006.
- [ ] T008 (REQ-011 SC-011 REQ-012 SC-012): Test first, then implement the integration notice: the two accepted command forms, the byte-equal branch match, object ids as the only values passed to `git`, template N2 with the replay sentence for `rebase`, and the table of SC-011 as conformance vectors. Then observe it on a host and record the receipt. Files: `agent_braid/plugin_hook_check.py`, `tests/test_plugin_hook_check_merge.py`. Dependencies: T007 observed on a host.

## Inbox observation hooks

- [ ] T010 (REQ-015 SC-015 REQ-022 SC-022): Wire handlers H3 to H6 to `agent-braid view forward-pending` once the SPEC-061 inbox amendment tasks that define it are done, and test the three viewer states (absent, running, stalled) and the text switch at the source. Files: `integrations/agent-braid-notify/scripts/notify-hook.sh`, `tests/test_notify_companion.py`. Dependencies: T006; SPEC-061 T089 and T090.

## Verification and release

- [ ] T011 (REQ-005 SC-005 REQ-013 SC-013): Fault-injection suite across the whole path (wrapper, lookup, `hook-check`, forwarder): every failure of SC-005 and SC-013 yields no output, exit 0, a return within the watchdog bound and one failure line with the matching code. Files: `tests/test_notify_fail_open.py`. Dependencies: T007, T008, T010.
- [ ] T012 (REQ-009 SC-009 REQ-016 SC-016 REQ-019 SC-019): Seeded measurement on macOS arm64 in an isolated profile, with the protocol, the seeded cases and the scoring fixed by hash before the first session: detection of seeded conflicts at integration time (piece 3) and in the recorded `Stop` lines (piece 2), false-notice rate for each, latency percentiles and characters of context added, with and without the companion, including `claude plugin eval` where it applies. Publish every figure, negative ones included. Linux is recorded as "not observed in a session". Dependencies: T008, T009, T011.
- [ ] T013 (REQ-016 SC-016 REQ-018 SC-018): Texts: companion README, the notices section of the one-page guide, the data note entries for `notify/`, release notes, and the AXM-12 addendum evidence that the main plugin installs and registers no hook. Dependencies: T012.
- [ ] T014 (REQ-004 SC-004 REQ-007 SC-007 REQ-021 SC-021 REQ-022 SC-022): Security review of the hooks, the wrapper, `hook-check` and the forwarder by a Claude Fable agent that wrote none of them, given the diff only. No critical or high finding stays open; low findings are published. Dependencies: T011.
- [ ] T015 (REQ-001 SC-001 REQ-002 SC-002 REQ-017 SC-017 REQ-018 SC-018): Release check on the exact build: inventories, two identical builds, the closed registration table, absence of pieces 4 and 5, and the experimental labels. If pieces 2 and 3 failed their host observation, release the companion with H3 to H6 only and say so. Dependencies: T009, T012, T013, T014.

## Later (not part of the pilot)

- [ ] T016 (REQ-017 SC-017): Piece 4, blocked until the beta is published or declared not reached: design the cross-session record within the limits of decision 16 (path and session digests and timestamps only, private directory outside the repository, expiry, removal by the deletion order, no sending), with its own dated amendment of this specification, an independent review and a host probe, before any `Edit`, `Write` or `NotebookEdit` hook exists. Dependencies: T015; OQ-4 answered.
- [ ] T017 (REQ-017 SC-017): Piece 5, blocked until T016 is decided: ship the `braid-gate` workflow as a companion command that reports `unknown` or `refused` on failure and never clean, with its own amendment and review. Dependencies: T016.

## Verification matrix

| Requirement | Scenario | Tasks |
|---|---|---|
| REQ-001 | SC-001 | T003, T009, T015 |
| REQ-002 | SC-002 | T001, T006, T015 |
| REQ-003 | SC-003 | T002, T006 |
| REQ-004 | SC-004 | T004, T014 |
| REQ-005 | SC-005 | T002, T006, T011 |
| REQ-006 | SC-006 | T001, T005 |
| REQ-007 | SC-007 | T004, T014 |
| REQ-008 | SC-008 | T002, T006 |
| REQ-009 | SC-009 | T007, T012 |
| REQ-010 | SC-010 | T001, T005, T007 |
| REQ-011 | SC-011 | T008 |
| REQ-012 | SC-012 | T007, T008 |
| REQ-013 | SC-013 | T004, T011 |
| REQ-014 | SC-014 | T001, T005, T011 |
| REQ-015 | SC-015 | T010 |
| REQ-016 | SC-016 | T012, T013 |
| REQ-017 | SC-017 | T015, T016, T017 |
| REQ-018 | SC-018 | T009, T013, T015 |
| REQ-019 | SC-019 | T002, T012 |
| REQ-020 | SC-020 | T002, T006, T009 |
| REQ-021 | SC-021 | T004, T014 |
| REQ-022 | SC-022 | T010, T014 |
