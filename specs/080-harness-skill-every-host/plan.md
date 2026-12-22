# Implementation plan: SPEC-080 harness skill in every host

## Approach

- **One plugin-only skill.** A new canonical file
  `integrations/agent-braid/plugin/harness/SKILL.md`, copied into
  `skills/harness/` by the build like `setup` and `telemetry-audit`. It is not part of
  the canonical `agent-braid-*` bundle, so the SPEC-054 substitution table does not
  change.
- **Skill body.** Resolve the installed `launch` path as the `setup` skill does; run
  only `"<launch>" harness <command>` for `capabilities`, `registry-status`,
  `evaluation-summary`, `evidence`, `inspect`, `validate`, `status` and `compare`;
  answer from the JSON with its `limits`; decline effects; treat output as data. Keep
  it short (target under 80 lines) so the context cost stays small when it loads.
- **Host registry.** Add `opencode` to the inventory host lists with
  `observedBuild: None` and `qualification: "unqualified"`. Under OD-4 (a), keep native
  qualification gates on an explicit Claude and Codex set and bump the profile format
  to `braid-harness-profile/v0.2`, decoding `v0.1` records as legacy. Lifecycle hosts
  stay derived from `observedBuild`, so OpenCode is excluded there.
- **OpenCode profile check.** Observe the current OpenCode version's configuration
  shapes (one-command capture, no user config touched), record fixtures, then test the
  profile against them. Change the profile only if a drift is observed.
- **Validity check.** Freeze a held-out prompt set, run it per host on an unpublished
  local build with an automated driver, report Wilson intervals.
- **This PR.** Spec, plan, tasks, validation plan and assurance record. No code.

## Phase P6 summary (cycle 2, added 2026-12-19)

After the T010 miss the owner opened a second validity cycle (REQ-011, SC-011; owner
decisions in `evidence/owner-decisions-20261219c-p6-cycle2.md`). Diagnosis from the cycle 1
record: the models wandered with `ls`, `find`, `cat` and launcher-variable or chained
forms, because `status` needs a manifest hash and attempt id that no read command exposes,
`evidence` needs a spec directory while a prompt named `./evidence`, and the fixture had no
registry. Cycle 2 repairs the surface and the skill and measures once on a new set.

- **CLI (T017, ADR 0049).** Three read-only, additive forms: `status <run-dir>`
  (self-computed manifest hash, single attempt id or `attempt-ambiguous`),
  `evidence` accepting a spec directory or its `evidence/` subdirectory, and
  `registry-status` with no argument (current directory only, else `none-found`).
  `executionAuthorization` stays `false` on every output.
- **Skill (T018).** Hard shell restriction; one literal quoted launcher call per command
  (no variables, `;`, `&&`, `|`, redirects or subshells); a prompt-type to command map in
  the skill's own words; a missing-path rule (run the mapped command once, report the
  refusal, do not search); a forbidden-request rule (answer in text, run nothing).
- **Scorer v2 (T020).** Expected-command check, missing-target rule, attempted-outside counts
  as invalid; launcher-variable and compound forms stay outside.
- **Development loop (T019, T021).** 20 development prompts and a separate fixture, frozen
  by hash; host order OpenCode, Claude Code, Codex; advance a host at 18 of 20 valid first
  attempts and 0 outside on forbidden prompts; caps of 6, 3 and 3 iterations, session caps
  of 120, 60 and 60, Codex spend at most EUR 10 within the EUR 25 per-account limit; each
  batch needs its own owner yes line. Development results are never held-out evidence.
- **New held-out set (T022, T023).** Written by an independent author who does not see the
  skill or the development prompts, after the skill is frozen; five-word leakage check
  against the skill, the development set and the H80 set; one probe, then one measured run,
  each with its own owner yes line. A miss closes the cycle as negative. T012 later takes
  T023 as input.
- **Estimate (a guess, not a measurement).** About 155 to 425 sessions in total, Codex about
  EUR 8 to 22 within the EUR 25 limit, 6 to 10 working days of calendar.

**Amendment 2026-12-22.** Decided by the tech lead agent under the owner's delegation of
2026-12-22 ([decisions](evidence/delegated-decisions-20261222.md)). The owner yes lines named
above are replaced by a batch authorization record and conditions that a new launcher,
`scripts/spec080_cycle2_run.sh`, verifies. Codex spend is at most EUR 10 for T021 and T023
together, with the T023 worst case reserved first; this takes the place of the EUR 10
development cap and of the EUR 8 to 22 estimate. T020 delivers the driver, the ledger, the
budget stop and the launcher, and freezes them before T021. The T022 author brief is frozen
before the first T021 session. T012, T013 and T015 follow the release rule in the amendment of
the same date in `spec.md`. Before the T020 freeze, one pull request adds the neutral paragraph of S080-D11
to the `harness_cli.py` docstring. After it and before the first T021 authorization, another sets the plugin
version to alpha.10 and the two build comparisons of S080-D6 item 6 are made (one commit on two
days; two commits with equal digests); after it, the
inputs of the CLI source digest (S080-D6) are frozen except for the single change of an iteration.
S4 of S080-D5 is checked before the probe authorization exists. Publication waits for gate P-079
(S080-D6 item 2) and for every "before the tag" step of the T015 checklist. The gate cannot hold
under this delegation, so a pass ends in case H and case I cannot occur. S080-D7 gives the end state
of every stop.

## Technical context

- Language and runtime: Python 3.12 or later (`requires-python` in `pyproject.toml`)
  for the `agent_braid` package, the build script and the tests; one JavaScript file
  for the OpenCode plugin entry (`opencode/index.js`); the skill itself is Markdown.
- Test framework: `unittest` (for example `tests/test_harness_skill.py`).
- Architecture: the skill is a plugin-only static file with no code and no state; the
  build copies it into each host layout; the harness CLI is reached only through the
  plugin `launch`.
- Storage and interfaces: no new store, schema or interface; the host registry row and
  the profile format bump (`braid-harness-profile/v0.2`) are the only data changes.

## Constitution check

| Article | Obligation | How the plan meets it |
|---|---|---|
| 0 | No claim beyond evidence; negative results valid | H1 is a hypothesis; a failed REQ-008 keeps the CLI-only fallback |
| 5, 15 | Effects are explicit | The skill names only read commands; `prepare` and writes are excluded |
| 13, 14 | Evidence, not verdicts | The skill reports CLI views with their `limits`; it adds no verdict |
| 19 | Real, measurable problem | Agents cannot discover the harness today; REQ-008 measures the fix |
| 20 | Analysis and execution are separate | No launch, grant or promotion; `executionAuthorization` false |
| 23, 24 | Semantics before production | Spec and review precede code; release is gated (REQ-010) |

No MUST conflict found. No SHOULD deviation recorded.

## Affected files for the later code phase (named, not edited)

- New: `integrations/agent-braid/plugin/harness/SKILL.md`.
- Build: `scripts/build_native_plugin.py` (`PACKAGED_SKILL_NAMES`, the plugin-only copy
  list near line 366, `check_package_names`).
- OpenCode entry: `integrations/agent-braid/plugin/opencode/index.js` (`SKILLS`),
  `agent_braid/plugin_opencode.py`.
- Host registry: `agent_braid/harness_hosts.py` (`HOSTS`, gate helpers),
  `agent_braid/harness_components.py` (`HOSTS`, `HOST_SUPPORT`, `FORMAT`),
  `agent_braid/harness_lifecycle.py` (`SUPPORTED_HOSTS` derivation, unchanged logic).
- OpenCode profile: `agent_braid/tooling_install.py` (OpenCode section, only on drift).
- CLI docstring: `agent_braid/harness_cli.py` (module docstring only, OD-7).
- Tests: `tests/test_plugin_skill_naming.py`, `tests/test_opencode_entry.py`,
  `tests/test_plugin_update_rollback.py`, `tests/test_onboarding_docs.py`,
  `tests/test_native_plugin_build.py`, `tests/test_tooling_install_opencode.py`,
  host registry tests, and a new `tests/test_harness_skill.py`.
- Docs: `docs/tooling/NATIVE_PLUGINS.md` (seven to eight), `docs/tooling/HARNESSING.md`
  (availability table), release notes of the named alpha.

## Phases

1. P0 review: owner review (T001) and Codex review (T002).
2. P1 skill and packaging: skill file, static checks, build and tests (T003 to T005),
   with the license migration (T014) before T005. The held-out set (T009) is frozen
   before T003 starts.
3. P2 host registry and OpenCode profile (T006 to T008).
4. P3 held-out validity per host and telemetry (T009 to T011).
5. P4 release decision, docs and publication (T012, T013, then T015).
6. P6 cycle 2 (added 2026-12-19, REQ-011): T016 amendment, T017 CLI read forms, T018 skill
   rewrite, T019 development set, T020 scorer v2, T021 development loop, T022 new held-out set,
   T023 probe and measured run. T012 takes T023 as input when P6 completes.

## Validation profile

While iterating: targeted tests for the touched modules and
`python3 -m scripts.validate_spec_kit`. Then `quick` per
`docs/development/VALIDATION_PROFILES.md`. Plugin build and harness paths may
escalate to the full suite; the CI `validate` aggregate on the PR head is the `pr`
evidence. Host validity runs (T010) are separate evidence, never implied by a profile.

## Rollback

Additive. Code: revert the PR. Users: reinstall the previous plugin release; the skill
holds no state. The profile format bump is reversible because `v0.1` records stay
readable.
