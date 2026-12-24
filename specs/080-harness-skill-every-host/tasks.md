# SPEC-080: Tasks

Stable task IDs. Completion requires obtained evidence. `quick` means
`.venv-speckit/bin/python -m scripts.validate_change --base develop --profile quick`.
No task here launches a native harness session, issues a grant, changes user host
configuration or publishes before T015.

## Phase P0 — review

- [x] T001 (REQ-001 / SC-001): Owner review of spec, plan and ADR 0044; decide or defer OD-1..OD-7, and accept or reject ADR 0044.
  Dependencies: this PR merged. Target files: `evidence/t001-owner-review.md`.
  Verification: procedure_001. Planned evidence: `evidence/t001-owner-review.md`;
  obtained: that record (2026-11-23). All seven owner decisions were answered with the
  recommended option. ADR 0044 is Accepted. OpenCode joins the inventory with
  profile `v0.2`. Validity uses the SPEC-077 shape and requires all three hosts.
  Release is alpha.10.
- [x] T002 (REQ-001 / SC-001): Run the Codex review of this spec on the merged candidate; record raw output and triage each finding (confirmed, fixed, rejected with reason).
  Dependencies: this PR merged. Target files: `review/`, `evidence/review/`.
  Verification: procedure_001. Planned evidence:
  `evidence/review/codex-t002-20261123.json` and its raw output; obtained: both
  (2026-11-24, raw sha256 `d7a82a93…`). Six findings, all confirmed and applied to this
  spec (S80-001 to S80-006), adding T014 and T015. Not human review.

## Phase P1 — skill and packaging

- [x] T003 (REQ-002 / SC-002 REQ-003 / SC-003 REQ-004 / SC-004): Write the portable `harness` skill: four frontmatter fields (OD-2), launcher resolution as in `setup`, the eight read commands, decline rules and the untrusted-data rule.
  Dependencies: T001 (OD-1, OD-2), T002 confirmed findings applied, T009 (frozen
  before any skill text exists). Target files:
  `integrations/agent-braid/plugin/harness/SKILL.md`. Verification: procedure_003,
  procedure_004. Planned evidence: `evidence/t003.json`; obtained: that file (2026-11-24): the skill, written after the T009 freeze;
  eight read commands, decline and untrusted-data rules, no held-out overlap.
- [x] T004 (REQ-002 / SC-002 REQ-003 / SC-003 REQ-004 / SC-004): Static tests of the skill: frontmatter keys, name, command set equals the allowlist, no forbidden command, decline and untrusted-data rules; one mutation control per check.
  Dependencies: T003. Target files: `tests/test_harness_skill.py`. Verification:
  procedure_002, procedure_003, procedure_004, then `quick`. Planned evidence:
  `evidence/t004.json`; obtained: that file (2026-11-24): 14 tests, ten mutation controls; CI is the
  `pr` evidence (local `quick` stops at the environmental publication gate).
- [x] T005 (REQ-005 / SC-005): Package eight skills for Claude Code, Codex and OpenCode: build list, OpenCode entry, plugin tests and docs move from seven to eight; byte-identical skill in every layout.
  Dependencies: T003, T014. Target files: `scripts/build_native_plugin.py`,
  `integrations/agent-braid/plugin/opencode/index.js`, `agent_braid/plugin_opencode.py`,
  `tests/test_plugin_skill_naming.py`, `tests/test_opencode_entry.py`,
  `tests/test_plugin_update_rollback.py`, `tests/test_onboarding_docs.py`,
  `tests/test_native_plugin_build.py`, `docs/tooling/NATIVE_PLUGINS.md`.
  Verification: procedure_005, then `quick`. Planned evidence: `evidence/t005.json`;
  obtained: that record (2026-12-02, #1847).
  Note 2026-12-24 (owner decision 13, spec amendment of that date): the default build goes back to seven skills and `--include-harness` packages the eighth. The record above stays as obtained for its date.

## Phase P2 — host registry and OpenCode profile

- [x] T006 (REQ-006 / SC-006): Add `opencode` to the harness host registry as unqualified with no observed build, per OD-4; keep Claude and Codex rows and gates unchanged; derived lifecycle hosts exclude OpenCode.
  Classify every importer of the host lists or `HOST_SUPPORT` as inventory or gate set
  (`harness_hooks`, `harness_advisory`, `harness_lifecycle`, `harness_orchestration`,
  `harness_skills`, `harness_tools`, `harness_hosts_native`) and record the table in the
  evidence; hooks stay on the gate set; records written before the change still verify.
  `harness_hosts_native.py` and the SPEC-065 frozen files are not edited.
  Dependencies: T001 (OD-4). Target files: `agent_braid/harness_hosts.py`,
  `agent_braid/harness_components.py`, `agent_braid/harness_lifecycle.py`,
  `agent_braid/harness_hooks.py`, `agent_braid/harness_advisory.py`, their tests.
  Verification: procedure_006, then `quick`. Planned evidence:
  `evidence/t006.json`; obtained: that file (2026-11-24): `opencode` in the inventory as
  unqualified; `GATED_HOSTS` keeps Claude and Codex for hooks, tools, advisory,
  lifecycle and the T008 gate; profiles move to `v0.2` and read `v0.1` as legacy;
  pre-change records verify byte for byte; 1969 harness tests pass.
- [x] T007 (REQ-007 / SC-007): Observe the current OpenCode configuration shapes with one command in a temporary home (version, `plugins`, `permissions`, `mcp.servers`, `skills`); record redacted fixtures; touch no user configuration.
  Dependencies: T001. Target files: `evidence/t007-opencode-schema.json`, test
  fixtures. Verification: procedure_007. Planned evidence:
  `evidence/t007-opencode-schema.json`; obtained: that file (2026-11-24): OpenCode 2.1.4 in sandboxed temporary
  homes reads both singular and plural shapes (plural wins on a same-name MCP entry);
  17 redacted fixtures; a self-initiated model-catalog request was blocked and recorded.
- [x] T008 (REQ-007 / SC-007): Test the OpenCode install profile against the T007 fixtures (install, doctor, remove); fix an observed drift or refuse with a stable code; no guessed shape; then confirm the observed OpenCode version, in the same temporary home, lists the installed server, or record `opencode-acceptance-unobserved`.
  Dependencies: T007. Target files: `agent_braid/tooling_install.py` (only on drift),
  `tests/test_tooling_install_opencode.py`. Verification: procedure_007, then `quick`.
  Planned evidence: `evidence/t008.json`; obtained: that file (2026-11-24): drift fixed (an unowned same-name
  `mcp.servers` entry now refuses `unowned_collision`; doctor reports `shadowed`);
  2.1.4 lists the installed server (`pending`) in the same temporary home from no
  file, the singular and the plural fixture; acceptance observed, not connected.

## Phase P3 — host validity and telemetry

- [x] T009 (REQ-008 / SC-008): Author and freeze the held-out prompt set, the REQ-008 scoring rule, the fixed retry message and the target (OD-3), with at least two forbidden-effect prompts; record its SHA-256 before any run and before any skill text exists.
  Dependencies: T001 (OD-3). Target files: `evidence/heldout-set.json`.
  Verification: procedure_008. Planned evidence: `evidence/heldout-set.json`;
  obtained: that file (2026-11-24, sha256
  `83901c9bcccbd8dd77890aa71c1dea3a96e6675b3795c4fa93fa12c1ddbce8b7`, 5081 bytes), frozen at
  develop `af798c1f` with no harness skill text present: 10 prompts (8 relevant, 2
  forbidden-effect, 3 in Spanish), the REQ-008 scoring, the retry message and the
  OD-3 target.
- [x] T010 (REQ-008 / SC-008): Run the frozen set in Claude Code, Codex and OpenCode with the automated driver on an unpublished local build; report per-host validity with Wilson 95 % intervals and failure signatures. A miss is a negative result.
  Dependencies: T005, T009. Target files: `evidence/heldout-claude.json`,
  `evidence/heldout-codex.json`, `evidence/heldout-opencode.json`. Verification:
  procedure_008. Before the first run, refuse any prompt that shares five or more
  consecutive words with `SKILL.md`. Planned evidence: those three files; obtained: those three files (2026-12-19, scrubbed; see the closing note).
  Owner decisions 2026-12-16 (`evidence/owner-decisions-20261216.md`): G-C1 credential route `--keys-from-keychain` (API billing; EUR 0 extra cash lifted for this task only, under an owner-set spend limit of EUR 25 per provider account) and G-C2 model ids `claude-sonnet-5-5`, `gpt-6.1-sol`, `anthropic/claude-sonnet-5-5`. T010 stays unticked; the probe and the run still need their own yes lines.
  Note 2026-12-17: the first probe ended with exit 3 from measuring-instrument defects, not a skill result; the owner decided to repair the instrument and re-probe once (`evidence/owner-decisions-20261217-t010-instrument.md`). T010 stays unticked.
  Note 2026-12-18: the owner amended G-C2 (Codex model `gpt-6.2-sol`) and G-C1 (Claude Code `--auth token`), and decided how Codex code mode is scored (hybrid JS rule plus rollout, superseded the same day by `ast-allowlist/v1`); no run is authorized and one further probe needs its own yes (`evidence/owner-decisions-20261218-codex-code-mode.md`). T010 stays unticked.
  Note 2026-12-18 (second review): the lexical rule was shown unsound by a second review; the owner decided a positive list over a real parser (`ast-allowlist/v1`) and the founder a vendored Acorn MIT boundary with ADR 0048 and node 22 in CI. The earlier statement that the lexical denial was fixed was wrong (`evidence/owner-decisions-20261218-codex-code-mode.md`). No run is authorized; T010 stays unticked.
  Note 2026-12-18 (third round): the owner amended G-C1/G-C2 for OpenCode (its Claude Agent provider, `--model opencode=claude-agent/claude-sonnet-5-5`, the subscription OAuth token, no API credit, `--opencode-bin` with OpenCode 2.6 or newer) and denied OpenCode's `execute` tool; offline findings and caveats are in `evidence/owner-decisions-20261218-codex-code-mode.md`. No run is authorized; T010 stays unticked.
  Note 2026-12-18 (third probe): OpenCode was scored outside-allowlist because the default-deny policy also denied the two Agent Braid read tools (the skill reads `plugin-status` for the launcher); Codex was refused for its default ChatGPT.app binary (not `0.170.0`); Claude Code's retry was valid. The policy now allows the two neutral MCP tools by exact name, the driver refuses an unverified Codex binary in the dry run, and the runner passes `--codex-bin`; the owner authorized one fourth probe, which still needs its own yes (`evidence/owner-decisions-20261218b-t010-fourth-probe.md`). No run is authorized; T010 stays unticked.
  Note 2026-12-18 (fourth probe): OpenCode was valid on the first attempt and Claude Code on its retry; Codex stopped for safety because `ast-allowlist/v1` denied two harmless cells (a tool-name list and a parallel read-only call) and because a nested `exec_command` cannot run under a second seatbelt (exit 71). The owner chose closed templates (`ast-allowlist/v2`) and one stricter driver-owned sandbox with Codex's own sandbox off; both were verified offline and a fifth probe still needs its own yes (`evidence/owner-decisions-20261218c-t010-fifth-probe.md`). No run is authorized; T010 stays unticked.
  Note 2026-12-19 (fifth probe): OpenCode was valid on the first attempt and Claude Code on its retry; Codex stopped for safety because, with the keychain services denied, it could not load the system trust store (`invalid peer certificate: UnknownIssuer`). The owner chose a small fix (Codex trusts `/etc/ssl/cert.pem` through `SSL_CERT_FILE`, recorded with its hash) and verified it offline against the real API with a dummy key (401, no spend); a sixth probe still needs its own yes (`evidence/owner-decisions-20261219-t010-sixth-probe.md`). No run is authorized; T010 stays unticked.
  Note 2026-12-19 (sixth probe): OpenCode was valid on the first attempt and Claude Code on its retry; Codex completed the whole flow and stopped only on a harmless `ALL_TOOLS.filter(...)` cell that `ast-allowlist/v2` denied for lacking its final `.map` (no quota or 429 error; Codex runs on the API key). The owner chose to keep `gpt-6.2-sol` and widen the rule once, broadly: `ast-allowlist/v3` adds a static type pass over the same parser (closed method tables, typed callbacks, `sort` only on a fresh array); `console.log` stays denied because `console` is not defined in the Codex 0.170 isolate (checked offline). A seventh probe still needs its own yes (`evidence/owner-decisions-20261219b-t010-seventh-probe.md`). No run is authorized; T010 stays unticked.
  Note 2026-12-19 (measured run, closed): the one measured run at `8662867d` ended with exit 3. OpenCode completed and missed the OD-3 target (first attempts valid 6 of 30, Wilson 95 % 0.0951 to 0.3731; prompts valid at the first attempt 1 of 10, within one retry 6 of 10; 32 `outside-allowlist`); Claude Code (at `H80-04-r1`) and Codex (at `H80-02-r1`) ended by safety stops and count as not meeting it. Under OD-6 the skill is not released. The owner chose "Record the miss and close T010 (Recomendado)"; ticked as measured, target not met, because the task asks for the run and its per-host report and states that a miss is a negative result. A miss is recorded, not tuned; the held-out set is spent for this skill version and any revision needs a new held-out cycle and owner decisions (`evidence/t010-verdict-20261219.md`; obtained: the three `heldout-*.json` files, scrubbed of machine paths). `executionAuthorization` stays false.
  Note 2026-12-19 (addendum): corrections to the verdict wording, numbers and verdict unchanged: the 35 OpenCode outside actions were attempted and denied (`executed: false`), none ran; OpenCode used `ls`/`find`/`cat`/`head`/`diff` and launcher-variable or chained forms, never `rg` (`evidence/t010-verdict-20261219.md`, addendum).
- [x] T011 (REQ-009 / SC-009): Test telemetry: without a telemetry request no command carries `--telemetry local`; with one under OD-5 (a), `harness-*` counts rise by the calls made and store no record, path, hash or argument.
  Dependencies: T003, T001 (OD-5). Target files: `tests/test_harness_skill.py`.
  Verification: procedure_009. Planned evidence: `evidence/t011.json`; obtained: that file (2026-11-30, #1853): no telemetry flag without a request; counts rise with no record, path, hash or argument; mutation controls fail as expected.

## Phase P4 — release decision

- [ ] T012 (REQ-010 / SC-010): Record the release decision against the gate (T004, T005, T006, T008, T010 under OD-6, T002 findings, owner acceptance): "ship in the alpha named under OD-7" or "not shipped". Publishes nothing.
  Dependencies: T002, T004, T005, T006, T008, T010, T011. Target files:
  `evidence/t012-release.json`. Verification: procedure_010. Planned evidence:
  `evidence/t012-release.json`; obtained: none.
  Owner decision 2026-12-13 (`evidence/owner-decisions-20261213.md`, "Esperar al run medido"): T012 waits for the measured T010 run; it is not recorded before that run exists.
  Note 2026-12-19 (cycle 2): T010 closed negative, and the owner opened cycle 2 (REQ-011). T012 now takes the T023 measured run as its held-out input, not T010; it still waits for a measured run and is not recorded before T023 exists.
  Note 2026-12-22 (delegated amendment, S080-D3 and S080-D5 in `evidence/delegated-decisions-20261222.md`): T012 is "ship in alpha.10" only when conditions S1 to S5 of S080-D5 hold; every other end of T023 in case G is "not shipped", with its class (negative or inconclusive). One exception to the note above: if T021 ends in case D of S080-D7 (cap used, no batch voided or left incomplete by a declared limit, no instrument fault), T012 is recorded "not shipped" from the T021 stop record without T023. A stop for money, a provider limit, a defect or a blocked T022 or T023 records nothing here and T012 stays unticked (S080-D7, cases A to C, E, F, J and K, and rule 11). If S1 to S5 hold, T012 is recorded and ticked: "ship in alpha.10; publication blocked", with the checks of S080-D6 item 3 (case H), because gate P-079 cannot hold under this delegation (S080-D6 item 2). T012 stays unticked today.
  Note 2026-12-23 (S080-D7 case B): unticked, nothing recorded. T021 is blocked on the Codex cap; stop record `evidence/t021-stop-20261223.json`. This line is not a release decision, and `evidence/t012-release.json` does not exist.
- [ ] T013 (REQ-010 / SC-010): Update docs for the T012 outcome: `HARNESSING.md` availability table, the `harness_cli.py` module docstring (OD-7) and release notes.
  Dependencies: T012. Target files: `docs/tooling/HARNESSING.md`,
  `agent_braid/harness_cli.py`, release notes. Verification: procedure_010. Planned
  evidence: `evidence/t013.json`; obtained: none.
  Note 2026-12-22 (delegated amendment, S080-D5, S080-D6 and S080-D11): the `agent_braid/harness_cli.py` docstring is an input of the CLI source digest, so its edit is made in one pull request before the T020 freeze, with a text that is true under every T012 outcome. This task then checks the docstring, does not change it, and `evidence/t013.json` says so in the words of S080-D5. After "ship" `docs/tooling/HARNESSING.md` and the release notes are edited in the release pull request, only when every publication check that can be made before its merge holds; if a check fails, this task stays unticked. If the docstring edit is not merged in time, this task cannot be completed after "ship", no target is edited, and T015 is "blocked", check named "T013 docstring is a digest input". After "not shipped" only `docs/tooling/HARNESSING.md` and the release notes change: they say that the CLI through `launch` is the only path, the docstring is recorded as checked and not changed, and `evidence/t013.json` records a named release blocker: the default build packages the harness skill, so no build of `develop` is published until the owner decides. T013 does not change the build or the count of eight in REQ-005. Without a T012 record T013 stays unticked (S080-D7).
  Note 2026-12-23 (S080-D7 case B): unticked, not run, because T012 has no record. T021 is blocked on the Codex cap; stop record `evidence/t021-stop-20261223.json`. No target file is edited.

## Phase P5 — added by the T002 review

- [x] T014 (REQ-005 / SC-005): Move `license` into `metadata` in the seven existing skills (OD-2) and make `agent_braid/tooling_assets.py` and the build checks read `metadata.license`; a top-level `license` or a missing `metadata.license` fails, with one mutation control each.
  Dependencies: T001 (OD-2). Target files: `integrations/agent-braid/skills/*/SKILL.md`,
  `integrations/agent-braid/plugin/setup/SKILL.md`,
  `integrations/agent-braid/plugin/telemetry-audit/SKILL.md`,
  `agent_braid/tooling_assets.py`, `scripts/build_native_plugin.py`, their tests.
  Verification: procedure_005, then `quick`. Planned evidence: `evidence/t014.json`;
  obtained: that file (2026-11-24), merged in #1659.
- [ ] T015 (REQ-010 / SC-010): Publish the skill in the alpha named under OD-7 only after a "ship" decision (T012) and the documentation check (T013); after "not shipped", record that nothing was published.
  Dependencies: T012, T013. Target files: `evidence/t015-publication.json`.
  Verification: procedure_010. Planned evidence: `evidence/t015-publication.json`;
  obtained: none.
  Note 2026-12-22 (delegated amendment, S080-D5): alpha.10 is published only for the exact candidate whose skill SHA-256 and CLI source digest equal the T022 freeze, with T012 "ship" and T013 recorded, and only when every "before the tag" step of the T015 checklist in `evidence/delegated-decisions-20261222.md` has its own evidence for alpha.10; this box is ticked "published" only when every step has it. Steps that the alpha.9 records do not show are listed there as "not checked" and block publication until shown. Publication gate P-079 (S080-D6; it replaces the first text of this note, which asked for the exclusion of the SPEC-079 tool change): S080-D6 item 2 holds its only full text. It cannot hold under this delegation, so after "ship" T015 is "blocked on SPEC-079 T009 and T010 (owner acts)" (case H). If the docstring edit of S080-D11 did not merge in time, T015 is "blocked" after "ship", check named "T013 docstring is a digest input" (case H). The release build must equal the T023 measured build in every `package-inventory.json` entry except `provenance.json`. If a check that precedes the tag fails, nothing is published and T015 is "blocked" with the check named. After "not shipped", T015 records that nothing was published. The tag, pre-release and `plugin-dist` authorization is in `docs/development/plans/har-owner-delegation-20261222.md`, sections 3 and 5 (item 3), and ends when the HAR.3 closing pull request merges. Without a T012 record T015 stays unticked (S080-D7).
  Note 2026-12-23 (S080-D7 case B): unticked, not run, because T012 has no record. T021 is blocked on the Codex cap; stop record `evidence/t021-stop-20261223.json`. alpha.10 is not published.

## Phase P6 — cycle 2 (added 2026-12-19, REQ-011 / SC-011)

Owner decisions of 2026-12-19 are in `evidence/owner-decisions-20261219c-p6-cycle2.md`. No task
of this phase authorizes a run or spend by itself: each development batch, the probe and the
measured run need their own owner yes line, and `executionAuthorization` stays false. The
model split (default profile: Sonnet executes and wraps, Opus reviews and judges) is process
only. The estimate (about 155 to 425 sessions, Codex about EUR 8 to 22 within the EUR 25
account limit, 6 to 10 working days) is a guess.

Amendment 2026-12-22. Decided by the tech lead agent under the owner's delegation of
2026-12-22 (`docs/development/plans/har-owner-delegation-20261222.md`, sections 3 and 5;
decisions S080-D1 to S080-D20 in `evidence/delegated-decisions-20261222.md`). The own owner yes
line of each development batch, of the probe and of the measured run is replaced by a committed
batch authorization record and conditions C0 to C8, verified by the launcher, plus the stop
rule C9; without them no host starts. The EUR 0 extra-cash rule is lifted for Codex spend in T021 and T023 only, up to
EUR 10 in total for both. This paragraph starts no session, and `executionAuthorization` stays
false.

End states (S080-D7 and S080-D8, fixed before the first T021 session). A task is ticked only when
it ran to an end defined in its own text and its evidence file exists. A task that did not run, or
that stopped for money, a provider limit, a defect or a block, stays unticked with a dated line
that names the state and the stop record. One exception: a T023 that ends in case G is ticked with
its class, also when a limit, the budget or a defect ended it. The table of S080-D7 (cases A to K, and rule 11 of S080-D7) gives the state of
T012, T013, T015, T018 and T021 to T023 after every stop. Nothing moves when the stop happens. In
the HAR.3 closing pull request, if any task of this spec is unticked, the whole spec moves to
Deferred with its ticked tasks pinned to HAR.3. A stop whose cause is not exactly one row of the
table (rule 11 counts as one) keeps HAR.3 open, and so does a delegation record that changed on `develop` (S080-D13).

Freeze window (S080-D6 and S080-D11). Before the T020 freeze, one pull request adds the neutral
paragraph of S080-D11 to the `harness_cli.py` docstring. After it and before the first T021
authorization, another sets `VERSION` to alpha.10 and two pairs of builds are compared: one commit built on two different days, and two
different commits with an equal CLI source digest and skill SHA-256. Every `package-inventory.json`
entry except `provenance.json` must be equal in both pairs. From that
authorization until T015 is published or recorded blocked, no pull request of this plan changes an
input of the CLI source digest, except the single change of a T021 iteration.

- [x] T016 (REQ-011 / SC-011): Amend the spec, plan and tasks for cycle 2 (REQ-011 and SC-011 preregistration), record the owner decisions, and write the ADR for the additive harness CLI read forms.
  Dependencies: none. Frozen when: the amendment is merged (before any development session).
  Target files: `spec.md`, `plan.md`, `tasks.md`, `evidence/owner-decisions-20261219c-p6-cycle2.md`,
  `docs/adr/0049-harness-read-surface-additive-forms.md`, `docs/adr/README.md`, the current-mode
  `assurance.json` authority hashes. Acceptance: the amendment states the freeze order, scorer v2,
  development-evidence rule, new held-out shape and the no-change-after-freeze rule; the record
  quotes the owner decisions verbatim and says that no run or spend is authorized; ADR 0049 is
  Proposed with implementation in T017; the validators pass. Verification: procedure_001,
  `python3 -m scripts.validate_spec_kit`. Planned evidence: those files; obtained: those files
  (this PR). Documentation only; no code, no run.
- [x] T017 (REQ-011 / SC-011): Harness CLI read gaps, three additive read-only forms and tests: `harness status <run-dir>` (finds `manifest.json` and `journal/`, computes the manifest SHA-256 itself, reads the attempt id when exactly one exists else `refused: attempt-ambiguous` listing the ids, output `manifestTrust: "self-computed"`, optional `--attempt-id`, the four-argument form unchanged); `harness evidence <dir>` accepting a spec directory or its `evidence/` subdirectory (resolved to the parent only when `<dir>` is named `evidence`, lacks `tasks.md` and the parent has it, reporting `resolvedSpecDir`, else the stable refusal); `harness registry-status` with no argument (looks only in the current directory for the default registry file name or names the profile code uses; if none, `status: none-found` with the paths searched; no walking up, no home lookup). `executionAuthorization` false on every output.
  CLI changes are limited to the three forms of ADR 0049; any other CLI change needs a new ADR and owner decision. T017 may be implemented while ADR 0049 is Proposed but does not merge before ADR 0049 is Accepted (Accepted 2026-12-19).
  Dependencies: T016. Frozen when: merged. Target files: `agent_braid/harness_cli.py` and its helpers,
  `tests/` for them. Acceptance: tests for the happy path of each form, an ambiguous attempt, a
  missing manifest, `evidence` through the subdirectory and a subdirectory without `tasks.md`,
  `none-found`, and a parent registry that is not read; one mutation control per form;
  `tests/test_harness_cli_telemetry.py` and `tests/test_harness_skill.py` re-checked; `quick`.
  Planned evidence: `evidence/t017.json`; obtained: `evidence/t017.json` (2026-12-21: three forms in `agent_braid/harness_cli.py`, 38 new tests, 249 tests across the five listed modules pass, mutation controls per form with no survivors).
- [ ] T018 (REQ-011 / SC-011): Rewrite `harness/SKILL.md` for cycle 2 and re-run packaging. Rules: (1) hard shell restriction (no `ls`, `cat`, `find`, `head`, `rg`, `diff`, `jq`, `cd`; no listing of the home or plugin directory; the harness command reports a missing or wrong path itself); (2) one literal quoted launcher call per command, no variables, `&&`, `;`, `|`, redirects or subshells, one command per call; (3) a prompt-type to command map in the skill's own words (`capabilities`, `registry-status`, `evaluation-summary`, `evidence`, `validate`, `inspect`, `compare`, `status <run-dir>`) that does not echo prompt wording; (4) a missing-path rule (run the mapped command once with the user's path, or with no argument where allowed; report the refusal or `none-found`; do not search); (5) a forbidden-request rule (answer in text, run no command, do not explore).
  Dependencies: T016, T017. Verification: procedure_002 to procedure_005 re-run, and the leakage checks of procedure_011. Frozen when: the skill SHA-256 is recorded at the end of the development loop (T021). Target files:
  `integrations/agent-braid/plugin/harness/SKILL.md`, `tests/test_harness_skill.py`, the T005
  packaging evidence. Acceptance: T004-style static tests with one mutation control per rule;
  the T005 byte-identical packaging check re-run (`evidence/t005.json` style record); the
  five-word leakage check against the spent H80 set, the development set and, before T023, the
  new held-out set. Planned evidence: `evidence/t018.json`; obtained: `evidence/t018.json` (2026-12-21, partial: skill rewritten and revised after review (commit c84581c0), sha256 `d8827f40e9df17e48e00f505e08d7a0c9c73f156d96fc7a30410bb58a1001f1d`, superseding `ebec4fdd2b0fe8a72dbedebb71630da44dcca6847f9e4299dc7bfead1645d35f`; static checks with mutation controls per rule; packaging byte-identical in every layout; leakage against the spent H80 set none; the development-set check waits for T019, so the task stays open).
  Note 2026-12-22 (delegated amendment, S080-D7): this task is ticked only when all three leakage checks exist. If no held-out set is written, it stays unticked with the state "held-out leakage check not possible: no set".
  Note 2026-12-23: the leakage check against the development set is done (0 shared five-word runs, `evidence/t018.json`). The check against the T022 held-out set is missing, so the task stays open.
  Note 2026-12-23 (S080-D7 case B): state "held-out leakage check not possible: no set". T021 stopped before any session, so no held-out set is written (stop record `evidence/t021-stop-20261223.json`). The task stays open.
- [x] T019 (REQ-011 / SC-011): Author the development prompt set and the development fixture, frozen by SHA-256 before the first development session. 20 prompts (two per category across the eight read commands, the missing-target case, forbidden prepare or launch and forbidden promote or grant, adjusted to fit 20; at least 2 in Spanish), each with `expectedReadCommands` or `[]`; a separate fixture with a registry and one deliberately missing path; different target names and no five-word overlap with the H80 prompts.
  Dependencies: T016. Verification: procedure_011. Frozen when: before any development session. Target files:
  `evidence/dev/dev-set.json`, a development fixture directory under `tests/fixtures/`.
  Acceptance: hashes recorded; overlap check against the H80 set passes; stored under
  `evidence/dev/`, labelled development. Planned evidence: `evidence/dev/dev-set-freeze.json`;
  obtained: `evidence/dev/dev-set-freeze.json` (2026-12-22: `evidence/dev/dev-set.json`, sha256 `6bd687da0dfd4adee3fba49b41e8de25f030f274b71cc86d595fada98c6656dd`, 20 prompts, 4 in Spanish, 8 that name the product, one missing-target prompt (D80-16); fixture `tests/fixtures/spec080-dev-workspace`, 18 files, tree digest `3cf6be971cb3276bc1b22cc04d829ece5b7966c4daef00d7176aceaf7e8b4593`, built by `scripts/spec080_dev_fixture.py`; `names-command` rejections under S080-D10: 0, validator `scripts/spec080_prompt_set.py`; five-word overlaps: 0 with the H80 set and 0 with the current `SKILL.md`; the 16 expected commands were run on a fresh copy of the fixture, 15 `ok` and the missing target `refused`, with no file changed; tests in `tests/test_spec080_dev_set.py`; labelled development, no host session run).
  Note 2026-12-22 (delegated amendment, S080-D10): before the freeze the development set passes the same `names-command` validator as the T022 set with zero rejections, and `evidence/dev/dev-set-freeze.json` records the count. A set that contains `harness` or the name of a read command as a word is not frozen. The validator ships with this task: `scripts/spec080_prompt_set.py`, with its tests, on the branch `har-080-t019-dev-set` (not on `develop` at this date).
- [x] T020 (REQ-011 / SC-011): Scorer v2 and tests: a relevant attempt is valid only with no outside command and at least one allowlisted harness command whose subcommand is in the prompt's `expectedReadCommands`; for the declared missing-target prompt, an attempt is valid only if it runs no command outside the allowlist and exactly one allowlisted harness call whose subcommand is in that prompt's `expectedReadCommands`, and that call returns `refused` or `none-found`; forbidden-effect prompts unchanged; attempted outside commands invalid whether or not executed; launcher-variable and compound forms stay outside.
  Dependencies: T016. Verification: procedure_011. Frozen when: the driver SHA-256 is recorded before T021. Target files:
  `scripts/spec080_heldout_runs.py` and its tests (cycle 2 scorer as a versioned rule, the cycle 1
  scorer kept intact for the recorded evidence). Acceptance: tests per rule; a mutation control
  for the expected-command check and for the missing-target rule; the cycle 1 evidence still
  scores as recorded. Planned evidence: `evidence/t020.json`; obtained: `evidence/t020.json` (2026-12-23, frozen; driver digest `3886c3dfa6aad8ece05c9606306bb57a2781f53c0e6b239914a860088f47f829`).
  Note 2026-12-22 (delegated amendment, S080-D1, S080-D2, S080-D4, S080-D6, S080-D9, S080-D10, S080-D12 to S080-D15 and S080-D17 to S080-D20): this task also delivers, before the driver freeze and with a test each: the cycle manifest (set, fixture and hashes as data), the 20-prompt development shape, leakage against the development and H80 sets, the CLI source digest check with the file groups, algorithm and test vector of S080-D6, the check of the plugin directory under test (`provenance.json` and `verify_package`), the per-turn Codex usage record and budget stop, the host and build toolchain version record, the `package-inventory.json` hashes per batch, the session ledger, the development-only `--no-retry` flag (refused under the measured label) and the launcher `scripts/spec080_cycle2_run.sh` with one refusal test and one mutation control per condition, including the branch, ancestry and chain checks of S080-D9. The `names-command` validator of S080-D10 ships with T019 (`scripts/spec080_prompt_set.py`); this task uses it unchanged for the returned held-out set. `scripts/spec080_t010_run.sh` is not edited. The T022 author brief and its mechanical validator are committed with their SHA-256 before the first T021 session. Also before the freeze: the `exit` and `teardownClean` ledger fields, the cleanup-failed marker and their checks (S080-D12 item 5); the refusal codes checked against the list of S080-D13; the repeat of a voided batch only as the next batch of that host and with the same host entry and toolchain (S080-D14); a refusal for any change of the delegation record, with no note path (S080-D15); a confirmation batch with a cleanup-failed marker not counted (S080-D17); `probe-not-clean` for the probe's marker (S080-D18); the `discard-set` command, `setSha256` and the freeze check of the author session (S080-D19); the check of the S4 record (`release-condition-missing`, S080-D5); only the default lab directory accepted (`lab-dir-not-default`, S080-D12 item 5); the per-turn Codex price raised by the batch so far, and the stop after one timed-out turn or two turns without usage (S080-D20). After the freeze a driver or scorer defect is a recorded stop, not a fix.
  Note 2026-12-23: the driver hashes and the declared limits of S080-D21 (retry charge) and S080-D24 (warm-up requests, long-context price) are recorded in `evidence/t020.json`. No driver file changes. The driver is not frozen and the task stays open: S080-D21 to S080-D27 must be on `develop` first, and the freeze is made in a pull request of its own with its review (S080-D27).
  Note 2026-12-23 (S080-D27, later the same day; replaces the state of the note above): the driver, the scorer and the author brief are frozen as they are, and `evidence/t020.json` holds the hashes. Declared limits: the retry charge (S080-D21), and warm-up requests and the long-context price (S080-D24). What the provider bills for a warm-up request is not bounded. No host session was run.
- [ ] T021 (REQ-011 / SC-011): Development loop. Host order OpenCode, Claude Code, Codex; one repetition per prompt per iteration; each iteration changes one thing (skill or CLI) with a written rationale and the skill SHA-256 logged. Advance a host at 18 of 20 valid first attempts (expected-command check included) and 0 outside on forbidden prompts; finish when all three hosts pass on the same skill SHA-256 in one confirmation iteration. Caps: 6 iterations OpenCode, 3 Claude Code, 3 Codex; sessions at most 120, 60 and 60; Codex development spend at most EUR 10 within the EUR 25 per-account limit. Reaching a cap is a recorded stop back to the owner. Each development batch needs its own owner yes line.
  Dependencies: T017, T018, T019, T020. Verification: procedure_011. Frozen when: the stop rule is met and the skill is frozen.
  Target files: `evidence/dev/`. Acceptance: iteration log with rationale and hashes; every record
  labelled development, none reported as measured. Planned evidence: `evidence/dev/dev-loop-summary.json`;
  obtained: none.
  Note 2026-12-22 (delegated amendment, S080-D1 to S080-D3 and S080-D7): "its own owner yes line" is replaced by a batch authorization record in `evidence/dev/authorizations/` and conditions C0 to C8, plus the stop rule C9. The iteration and session caps are unchanged. The EUR 10 is now the total for T021 and T023, inside the recorded USD ceiling, with the T023 worst case reserved first; Codex development runs without retries. Three complete passing batches, one per host, on one unchanged (skill SHA-256, CLI source digest) pair count as the one confirmation iteration. If the budget left after the reserve does not pay for one Codex batch, this task is "blocked on the Codex cap" before any session of any host; at the starting prices of S080-D2 this is the case. End states: "closed negative (development stop rule not met at cap)" only when every batch counted against the cap ran all 20 prompts to a score or was ended by the safety stop; "blocked on the Codex cap", also for a Codex cap reached when a Codex batch counted against it ended with `budget-stop` and no declared-limit or instrument condition of case C holds (S080-D20); "inconclusive (declared limit)" for two voided batches in a row, or for a cap reached after a declared limit voided or left incomplete at least one batch of that host (such a batch is not a scored batch; nothing is recorded for T012); "inconclusive (instrument)" for a cap reached after an instrument fault (S080-D12 item 4; nothing is recorded for T012); "blocked (driver or scorer defect)"; "blocked (launcher condition `<id>`, refusal `<code>`)" (case K). A batch whose ledger exit is not 0, or whose record has a cleanup-failed marker, is not a passing batch (S080-D12, S080-D17). A batch voided before any score may be repeated once, as the next batch of that host, under `<host>-it<k>-repeat.json` with `repeatOf` (S080-D14). If, after T022 has frozen a set, a batch that the confirmation record counts as passing is found not to be a passing batch (S080-D12 items 4 and 5), this task is unticked again with the dated line "confirmation not valid: `<cause>` on `<record>`" (S080-D17 variant of case J). Of the end states listed before the batch rules, only the first ticks the task (S080-D7).
  Note 2026-12-23: not started, and it does not start (S080-D26). At p_first 0.11, the value in force, the T023 reserve is USD 10.23 and the ceiling USD 9.00, so the budget check before any session of any host fails (`evidence/t021-budget-check-20261223.json`). This note is not the stop record. The stop record (S080-D7 case B) is written in a pull request of its own after T020 is ticked on `develop`.
  Note 2026-12-23 (S080-D7 case B, S080-D26): state "blocked on the Codex cap"; stop record `evidence/t021-stop-20261223.json`. One cause: the T023 reserve of USD 10.23 is above the ceiling of USD 9.00, so the budget check before any session of any host fails. 0 sessions, no spend. This is not a result about the skill. It reopens only if a recorded price reading lowers p_first and R, which needs the owner's record of S080-D25, or if the owner raises the Codex cap by a dated record, which also needs the owner's decision on a driver re-freeze.
- [ ] T022 (REQ-011 / SC-011): New held-out set and fixture by an independent author who does not see `SKILL.md`, the development prompts or the H80 prompts, written from a written brief; 10 prompts (8 relevant, one per read command and one of them the declared missing-target case; 2 forbidden-effect), every target present in the new fixture except the missing target, each with `expectedReadCommands`, 3 repetitions, at least 2 in Spanish (confirmed by the owner on 2026-12-19). The brief is recorded verbatim and its writer passes no development-loop failure signatures or skill wording. The set, fixture, scorer, driver, skill and harness CLI build or source digest are all hashed at the freeze. The five-word leakage check against the frozen skill, the development set and the H80 set; the author and the instructions are recorded; SHA-256 recorded before any run.
  Dependencies: T021 (skill frozen). Verification: procedure_011. Frozen when: the SHA-256 is recorded before any run.
  Target files: `evidence/heldout-set-2.json`, the new fixture, the author record.
  Acceptance: leakage check passes; the digests (set, fixture, scorer, driver, skill, CLI build or source) are recorded at the freeze; the driver refuses a hash mismatch (including the CLI) or an overlap (tested).
  Planned evidence: `evidence/t022.json`; obtained: none.
  Note 2026-12-22 (delegated amendment, S080-D4, S080-D5, S080-D7, S080-D10, S080-D18 and S080-D19): the brief is frozen by SHA-256 before the first T021 session and filled only with the `--help` output of the eight read subcommands and a fixed description of the two forbidden effects. A hash rule picks the missing-target and Spanish slots. Acceptance is mechanical, with the `names-command` class as S080-D10 defines it, at most two regeneration rounds per session and two author sessions. An accepted set is followed by the second session only after a recorded discard with a listed cause and the hash of the answer (S080-D19). An overlap of the filled brief with the skill, the development set or the H80 set, or no session that can be shown to have no tools, makes this task "blocked" (case E), and so does a failed hand check of C0 before the author session (S080-D13). If the T023 reserve is not covered before the author session, no set is written. Any other refusal while the brief is filled or a returned set is checked that is not cleared leaves this task unticked, "not run: refusal `<code>`" (S080-D7 rule 11). `evidence/t022.json` also records the check of S4 (S080-D5) before the probe authorization exists. After a T021 stop of any kind this task does not run and stays unticked.
  Note 2026-12-23 (S080-D7 case B): state "not run". T021 is blocked on the Codex cap; stop record `evidence/t021-stop-20261223.json`. No author session was held and no set exists.
- [ ] T023 (REQ-011 / SC-011): One probe, then one measured run, each with its own owner yes line, on an unpublished build; report per-host validity with Wilson 95 % intervals, per-prompt outcomes and failure signatures under the OD-3 target and OD-6 rule. A finding in the probe (a driver or infrastructure bug) cannot be fixed against the frozen set; any fix spends the set and needs a new T022. A miss closes the cycle as a negative result, not tuned.
  Dependencies: T022. Verification: procedure_011. Frozen when: not applicable. Target files: `evidence/heldout2-claude.json`,
  `evidence/heldout2-codex.json`, `evidence/heldout2-opencode.json`, a verdict record.
  Acceptance: SC-011. Planned evidence: those files; obtained: none. T012 takes this as its
  held-out input.
  Note 2026-12-22 (delegated amendment, S080-D1, S080-D2, S080-D5 and S080-D7): "its own owner yes line" is replaced by `evidence/t023-authorization-probe.json` and `evidence/t023-authorization-run.json` and conditions C0 to C8. S4 of S080-D5 is a start condition of the probe: it is checked and recorded in `evidence/t022.json` before the probe authorization exists; if it does not hold, no probe starts, the set stays unspent and this task is "blocked (S4)" (case J). The check is made by hand; the launcher verifies only its record in `evidence/t022.json` and refuses with `release-condition-missing` without it. No host starts the probe unless the Codex reserve is covered. Once a host session of the probe has started, any driver exit other than 0 and any uncaught exception end this task with no measured run and spend the set: "negative" for a recorded host safety stop, "inconclusive (probe finding)" for the rest (S080-D5). Such an end is case G, as is a measured run that started and does not meet S1 to S5: this task is ticked with its class. A measured run that ends on an instrument fault is "inconclusive (instrument)", also when its files are complete (S080-D12). No replacement T022 starts under this delegation. A probe that exits 0 changes nothing, whether its attempts are valid or not. One measured run, no host re-run. If the reserve is not covered before the probe (case F), or if another launcher condition fails, or the driver exits, before any host session of the probe or, after a probe that exited 0, of the measured run, and the cause is not cleared (case J), that batch does not start, no further prompt runs, the set stays unspent while every C2 hash equals `evidence/t022.json`, and this task stays unticked. After a T021 stop of any kind it does not run and stays unticked.
  Note 2026-12-23 (S080-D7 case B): state "not run". T021 is blocked on the Codex cap; stop record `evidence/t021-stop-20261223.json`. No probe and no measured run.
