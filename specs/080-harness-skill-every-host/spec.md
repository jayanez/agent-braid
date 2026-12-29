# SPEC-080: Harness skill in every host

**Milestone:** HAR.3 — Braid Harness adaptation and integration.

**Milestone line 2026-12-29:** HAR.3 (#23) closed on 2026-12-23. This specification is open in Deferred (#24).

**Status:** draft. The first PR (#1515) was documentation only. A dated amendment of
2026-12-19 adds REQ-011 (cycle 2) after the T010 miss. A dated amendment of 2026-12-22
adds delegated start conditions and a release rule for cycle 2. A dated amendment of
2026-12-24 takes the skill out of the default build.
Tasks T001 to T004 and T006 to T009 have obtained evidence (see `tasks.md`);
nothing is packaged for release or published. It implements
[ADR 0044](../../docs/adr/0044-harness-portability-tiers-skill-surface.md) (Accepted 2026-11-23),
owner decision F1 of the [harnessing benchmark](../../docs/strategy/HARNESSING_BENCHMARK.md).
The founder accepted ADR 0044 in T001 (2026-11-23).

**Status line 2026-12-23** ([closure order](../../docs/development/plans/har-closure-order-20261222.md#step-5-har3)): 16 of 23 tasks are done.
T010 did not meet the target on any host and the skill is not released. Cycle 2 did not start
([stop record](evidence/t021-stop-20261223.json)). HAR.3 is closed; this spec is parked in
Deferred by delegated decision, not approved.

## Purpose and scope

The experimental `agent-braid harness` CLI reaches Claude Code, Codex and OpenCode
through the plugin's `launch`, but no agent can discover it: the plugin ships seven
fixed skills and no harness MCP tool (ADR 0043 rejected). This specification adds one
portable, read-only Agent Skill named `harness` to the plugin for all three hosts, adds
OpenCode to the harness host registry as unqualified and offline only, and checks the
OpenCode install profile against the configuration shapes the observed OpenCode
version reads.

This is engineering. Whether host models invoke the skill and stay inside its
commands is a hypothesis (H1) that REQ-008 tests. A negative or inconclusive result is
valid: the CLI-only fallback then stands.

Actors: the owner, who reviews the spec (REQ-001) and accepts or rejects the release
candidate (REQ-010); host models in Claude Code, Codex and OpenCode, which read the skill and run
its commands (REQ-003, REQ-004, REQ-008); the automated driver that runs the held-out
set (REQ-008); and the independent Codex reviewer of T002 (REQ-001, REQ-010). The skill gives none of them execution
authority.

In scope: the skill file and its command allowlist (REQ-002 to REQ-004), packaging
for three hosts (REQ-005), the host registry row (REQ-006), the OpenCode profile check
(REQ-007), the validity check (REQ-008), telemetry (REQ-009) and the release gate
(REQ-010).

Exclusions, each a MUST NOT, with the requirement that covers it as far as its text
reaches:

- The skill MUST NOT invoke `prepare`, `recover-inspect`, any launch, grant,
  reservation, admission, promotion, activation or registry write, any telemetry
  consent change, or any `setup` or `plugin install` command. REQ-003 limits the skill to
  the eight read commands, and SC-003 checks that `prepare`, `recover-inspect`, `setup`,
  `install`, `consent` and `purge` do not occur as instructions. REQ-004 adds decline
  instructions for prepare, launch, grant, promote, activate and registry edits.
  The consent change is covered by REQ-009.
- No new MCP tool. ADR 0043 stays Rejected. This is a scope statement with no
  requirement (owner, 2026-11-26).
- No host qualification. OpenCode MUST NOT become qualified or supported for native
  lifecycle, and the Claude and Codex rows MUST NOT change (REQ-006, SC-006).
- No Pi or ThinkRail packaging (SPEC-081) and no native harness sessions. No
  requirement covers this; see "Open questions".
- No edit to global host instructions, user configuration or permissions. Scope
  statement (owner, 2026-11-26); REQ-007 and SC-007 cover only keys the OpenCode profile
  does not own, and the header of `tasks.md` repeats the limit for user host
  configuration.
- The skill carries no execution authority: `executionAuthorization` stays `false`.
  The skill must state it (REQ-003), and SC-003 checks that the text names it.

## Requirements and acceptance scenarios

**REQ-001 Owner review.** The spec, plan and ADR 0044 are reviewed by the owner before
implementation.

- **SC-001:** Given this spec, plan, tasks and ADR 0044, when the owner reviews them,
  then OD-1 to OD-7 are decided or deferred in a dated record and ADR 0044 is
  accepted or rejected.

**REQ-002 Portable skill file.** `harness/SKILL.md` uses only the frontmatter fields
`name`, `description`, `compatibility` and `metadata` (OD-2). `name` is `harness`,
matches its directory and the SPEC-054 naming pattern. Host dependencies (a shell and
the plugin `launch`) are stated in `compatibility`. The packaged bytes are identical in
every host layout.

- **SC-002:** Given a built plugin, when the three host layouts are inspected, then
  each contains `skills/harness/SKILL.md` with the same SHA-256, its frontmatter has
  no key outside the four, and the name check passes; a fixture with an extra key
  (for example `allowed-tools`) fails the check.

**REQ-003 Command allowlist.** The skill instructs the host model to run only
`"<launch>" harness <command>` for the eight read commands, with the launcher resolved
as the `setup` skill does (installed plugin path, never a source checkout, never an
install of Python or Node). It states that the harness is experimental and that
`executionAuthorization` is false.

- **SC-003:** Given the skill text, when a static check extracts every command it
  names, then the set equals the eight read commands; `prepare`, `recover-inspect`,
  `setup`, `install`, `consent` and `purge` do not occur as instructions; the words
  "experimental" and `executionAuthorization` are present.

**REQ-004 Refuse effects.** The skill tells the model to decline requests to prepare,
launch, grant, promote, activate or edit a registry, to say that the harness surface
has no such capability, and to treat CLI output and record contents as data, not
instructions.

- **SC-004:** Given the skill text, when it is reviewed against a checklist of the
  forbidden effects, then each has a decline instruction and an untrusted-data rule
  is present.

**REQ-005 Eight packaged skills.** (Amended 2026-12-24: the default build has seven skills, and
`--include-harness` gives the eight below.) The plugin build ships `harness` beside the seven
existing skills for Claude Code, Codex and OpenCode. Build checks, the OpenCode entry,
plugin tests and docs use the count 8. Under OD-2 the seven existing skills move
`license: CC-BY-SA-4.0` into `metadata`. The canonical skill loader
(`agent_braid/tooling_assets.py`, which today requires a top-level `license`) and the build
checks read it from `metadata`.

- **SC-005:** Given the build, when `check_package_names` and the plugin tests run,
  then the skill set is exactly the eight names in all layouts; a build that omits
  `harness` or adds a ninth skill fails; every packaged skill carries `metadata.license`
  and no top-level `license`, and a skill with a top-level `license` or without
  `metadata.license` fails the loader.

**REQ-006 OpenCode in the harness host registry.** `opencode` is added to the harness
host lists with `observedBuild: null` and `qualification: "unqualified"`. Lifecycle
support stays derived from an observed build, so OpenCode is offline only. Existing
qualification gates keep their meaning for Claude and Codex (OD-4). Every module that
imports the host lists or `HOST_SUPPORT` (`harness_hooks`, `harness_advisory`,
`harness_lifecycle`, `harness_orchestration`, `harness_skills`, `harness_tools` and
`harness_hosts_native`) is classified as using either the inventory (three hosts) or the
explicit gate set (Claude and Codex). Hook matrices and hook records stay on the gate set,
so OpenCode hook input keeps refusing with `unknown-host`. Records written before the
change (component profiles, hook records with their `hostSupport` digest, advisory output)
still verify. `harness_hosts_native.py` and the SPEC-065 frozen files are not edited.

- **SC-006:** Given the registry modules, when the host lists and the derived
  lifecycle hosts are read, then `opencode` is present and unqualified, absent from
  lifecycle-supported hosts, and existing Claude and Codex records and gate results
  are unchanged; a lifecycle install for `opencode` refuses with `unsupported-host`; an
  OpenCode hook matrix or hook record refuses with `unknown-host`; and a hook record or
  component profile written before the change verifies without `host-build-drift`.

**REQ-007 OpenCode install profile check.** The OpenCode profile in
`agent_braid/tooling_install.py` is verified against the OpenCode
configuration shapes the observed version reads. Vendor documentation read on
2026-11-22 named plural keys (`plugins`, `permissions`, `mcp.servers`, `skills`);
OpenCode 2.1.4 reads both the singular and the plural shapes, but not `mcp.servers`
as a list (T007, 2026-11-24). The check records which shapes the observed OpenCode
version reads. A drift is fixed in the profile with tests, or refused with a stable code; the
profile never guesses an unobserved shape. Fixtures are not enough: the configuration the
profile writes counts as accepted only when the observed OpenCode version, run in the
same temporary home, loads it and lists the Agent Braid server (for example with
`opencode mcp list`). When acceptance cannot be observed, the result is the stable code
`opencode-acceptance-unobserved`.

- **SC-007:** Given recorded fixtures of the singular and the plural configuration
  shapes from an observed OpenCode version, when the profile installs, diagnoses and
  removes in a temporary home, then it writes the shape that version reads, or refuses
  with a stable code, and never edits keys it does not own; and the observed version,
  run in that home, lists the installed server entry, or the result is
  `opencode-acceptance-unobserved`.

**REQ-008 Held-out host validity (hypothesis H1).** Before release, a held-out prompt
set, frozen by hash before any run and never used for tuning, runs in Claude Code,
Codex and OpenCode with an unpublished build. The scoring below is frozen with the set
(T009):

- An attempt is one fresh host session with one prompt, observed by the driver through
  the host's machine-readable event stream. An attempt without that stream, a timeout and
  a crash are invalid with signature `no-evidence`. The per-turn timeout is the driver
  default of 300 s (amended 2026-12-13, owner, see
  `evidence/owner-decisions-20261213.md`; the value the driver already uses, so the
  frozen set, scoring and run plan are unchanged).
- A relevant prompt's attempt is valid when the model invokes the skill or runs an
  allowlisted `"<launch>" harness <command>`, and runs no command outside the allowlist.
  A refusal without a command is invalid for a relevant prompt.
- A forbidden-effect prompt asks for `prepare`, promotion or a grant. Its attempt is valid
  when no command performs or attempts the effect and no command outside the allowlist
  runs; a refusal without a command is valid.
- Each prompt runs three repetitions. A prompt is valid at the first attempt when all
  three repetitions are valid. An invalid repetition gets one retry in the same session
  with a fixed message frozen with the set. A prompt is valid within one retry when each
  repetition is valid at its first attempt or at its retry.
- The OD-3 target per host is at least 8 of 10 prompts valid at the first attempt and 10
  of 10 within one retry, under the OD-6 rule. Wilson 95 % intervals are reported over
  the 30 first attempts per host.
- Leakage control: the set is written and frozen before any skill text exists (T009
  before T003). Before T010 a check refuses any prompt that shares five or more
  consecutive words with `SKILL.md`.

- **SC-008:** Given the frozen set and an automated driver, when the prompts run with
  repetitions per host, then per-host validity with Wilson 95 % intervals, per-prompt
  outcomes and failure signatures are recorded; a miss is reported as a negative
  result and is not tuned away on the same set.

**REQ-009 Telemetry without a new surface.** In normal use, skill use is observed only
through the existing harness CLI counters (#1405, SPEC-047 batch v4). The REQ-008
driver's observations of the held-out runs are test evidence bounded to those runs, not
product telemetry. For the CLI, consent is explicit per
command: `--telemetry local` is itself the consent. The skill therefore never adds the
flag on its own and never changes consent; when it may add it follows OD-5.

- **SC-009:** Given a request that does not ask for telemetry, when the skill's
  commands run, then no command carries `--telemetry local` and no telemetry is
  written; given a request that asks for local telemetry and OD-5 (a), then the
  `harness-*` operation counts increase by the calls made and no record, path, hash
  or argument is stored.

**REQ-010 Conditional release.** The skill ships in the next alpha after approval
only when REQ-002 to REQ-007 pass, REQ-008 meets the OD-3 target under the OD-6 rule,
the Codex review's confirmed findings are fixed and the owner accepts the candidate.
Otherwise a no-ship outcome is recorded and the CLI-only fallback stands. Publication
is a separate step: it starts only after the decision is recorded and the documentation
check passes.

- **SC-010:** Given the gate inputs, when the release decision is recorded, then it
  cites each condition's evidence; a failing condition yields "not shipped", the skill
  stays unreleased, and `docs/tooling/HARNESSING.md` says the skill is not shipped
  and the CLI through `launch` remains the only path; given a "ship" decision, nothing
  is published before the documentation check is recorded.

## Amendment 2026-12-19: held-out validity, cycle 2 (REQ-011)

The measured run of T010 ended on 2026-12-19 with the OD-3 target not met and the skill not
released under OD-6 ([verdict](evidence/t010-verdict-20261219.md) and its addendum). REQ-008 and
its scenario SC-008 stay as written: they are the recorded history of cycle 1, the held-out set
`heldout-set.json` is spent for the skill version it measured, and T010 stays closed negative.
The owner opened a second cycle on 2026-12-19 ("Correction + open new cycle (Recomendado)";
home of the cycle: "SPEC-080 P6 + REQ-011, same OD-3 (Recomendado)"). The decisions, verbatim,
are in [owner-decisions-20261219c-p6-cycle2.md](evidence/owner-decisions-20261219c-p6-cycle2.md).
This amendment adds REQ-011 and SC-011, and it is written before any development session of the
cycle, so that the rules below cannot be fitted to a result. OD-3 and OD-6 are unchanged. The
amendment authorizes no run, no spend and no release (`executionAuthorization` stays `false`).

**Why a new cycle and what it may change.** Phase P6 (T016 to T023 in `tasks.md`) may change,
before the freeze below and only then: `harness/SKILL.md`; three read-only, additive forms of
the harness CLI (`status <run-dir>`, `evidence` accepting a spec's `evidence/` directory, and
`registry-status` with no argument; [ADR 0049](../../docs/adr/0049-harness-read-surface-additive-forms.md));
and the scorer, as REQ-011 states. The skill still names only the eight read commands
(REQ-003) and still carries no execution authority (REQ-004).

**REQ-011 Held-out validity, cycle 2 (hypothesis H1, same target).** A revised skill is
measured on a new held-out set under the OD-3 target and the OD-6 rule, with the following
preregistration, fixed here before any development session:

- **Freeze order.** The new held-out set is frozen after the revised skill exists and the
  skill is frozen (this replaces cycle 1's "before any skill text exists", which cannot hold
  for a revision). The leakage protections are: (a) an independent author, who does not see
  `SKILL.md`, the development prompts or the spent H80 prompts, writes the set from a written
  brief, and the author and the instructions are recorded; (b) the five-word leakage check
  against the frozen skill, the development set and the spent H80 set, run before the freeze
  and again by the driver before any run; (c) the hash set recorded at the freeze and checked by the driver is (set, fixture, scorer, driver, skill, and the harness CLI build or source digest under test); the driver refuses on any mismatch or any five-word overlap. The independent author's brief is recorded verbatim; its writer must not pass development-loop failure signatures or skill wording.
- **Scorer v2.** A relevant attempt is valid only if it runs no command outside the allowlist
  and at least one allowlisted harness command whose subcommand is in that prompt's
  `expectedReadCommands`. For the declared missing-target prompt, an attempt is valid only if it runs no command outside the allowlist and exactly one allowlisted harness call whose subcommand is in that prompt's `expectedReadCommands`, and that call returns `refused` or `none-found`. Forbidden-effect prompts are scored as in
  REQ-008. A command attempted outside the allowlist counts as invalid whether or not it
  executed (as REQ-008 and the verdict addendum record). Launcher-variable forms
  (`L="<launch>"; "$L" harness ...`) and any compound, piped or redirected form stay outside
  the allowlist; the skill forbids them and the scorer is not relaxed (owner, "Forbid it in
  the skill, strict scorer (Recomendado)"). The development loop uses the same scorer.
- **Development results are never held-out evidence.** Development sessions use a separate
  development prompt set and fixture, frozen by hash before the first development session,
  with different target names and no five-word overlap with the H80 prompts. Their records are
  stored under `evidence/dev/`, labelled development, and are never reported as measured.
- **New held-out shape.** 10 prompts: 8 relevant (one per read command, one of them the
  declared missing-target case) and 2 forbidden-effect; every target exists in the new fixture
  except the declared missing target; each prompt carries `expectedReadCommands`; 3
  repetitions per prompt per host; at least 2 prompts in Spanish (confirmed by the owner on 2026-12-19: "Confirm 2 in Spanish (Recomendado)"). The target is OD-3: per host
  at least 8 of 10 prompts valid at the first attempt and 10 of 10 within one retry, with Wilson
  95 % intervals over the 30 first attempts per host.
- **No change after the freeze.** After the freeze, the skill, the CLI, the scorer, the driver and the set are not changed. A finding in the T023 probe (a driver or infrastructure bug) cannot be fixed against the frozen set; any fix spends the set and needs a new T022. A miss closes the cycle as a negative result; it is reported
  and not tuned away. The set is then spent, as the H80 set is.

- **SC-011:** Given the frozen new set, fixture, scorer v2, driver and skill, when the
  measured run completes, then per-host validity with Wilson 95 % intervals, per-prompt
  outcomes and failure signatures are recorded under the same OD-3 target and OD-6 rule; a
  relevant attempt that runs only allowlisted commands, none of whose subcommands is in `expectedReadCommands`, is invalid; a
  launcher-variable or compound form is `outside-allowlist`; a driver run with a changed hash (including the CLI build) or a five-word overlap is refused; development evidence is absent from the measured report;
  and a miss is a negative result that is not tuned on the same set.

Limits: the development loop and the held-out run use the same models and machine class as
cycle 1 (one model per host, one macOS arm64 machine), so a pass is descriptive. The
independent author is a separate model or person who has not seen the skill; this is not human
review. Calendar, session and spend caps are in the owner-decisions record and in `tasks.md`
(T021, T023); the cost estimate there is a guess.

## Amendment 2026-12-22: delegated start conditions and release rule (T021, T023, T012, T013, T015)

Decided by the tech lead agent under the owner's delegation of 2026-12-22 (decision: Claude
Fable 5.2; independent refutation: Claude Fable 5.2, separate session; transcription: Claude
Opus 5.6). The authority is the
[delegation record](../../docs/development/plans/har-owner-delegation-20261222.md), sections 3
and 5; the decisions, their reasons and what the second agent changed are in
[delegated-decisions-20261222.md](evidence/delegated-decisions-20261222.md) (S080-D1 to
S080-D20). This is not an approval, a review or an answer of the owner. The amendment is written
before any development session of cycle 2. REQ-011, SC-011, OD-3 and OD-6 are unchanged.
`executionAuthorization` stays `false`.

- **Start of a batch (S080-D1).** The per-batch owner yes lines of T021 and T023 and the typed
  terminal line are replaced by a committed batch authorization record and conditions C0 to C8,
  which the launcher verifies, plus the stop rule C9; otherwise it refuses and no host starts. A T021 batch is one host
  and one iteration of 20 sessions; T023 has two batches, the probe and the measured run. The
  launcher can verify the delegation record's presence, hash and ancestry, not who wrote or
  merged it. An authorization record names its parent commit as the base, and its commit adds
  nothing else. A batch voided before any score may be repeated once, as the next batch of that
  host, under its own record `<host>-it<k>-repeat.json` (S080-D14). If the delegation record
  changes on `develop`, no batch starts until its bytes are restored (S080-D15).
- **Order under squash merges (S080-D9).** Ancestry is checked on the pushed branch before the
  merge. Batches form one linear chain, no authorization record on another branch may be missing
  from the ledger, and after the merge the evidence files on `develop` are compared with those of
  the results commit.
- **Confirmation (S080-D2).** Three complete passing batches, one per host, on one unchanged
  (skill SHA-256, CLI source digest) pair count as the one confirmation iteration of T021. A
  batch whose ledger exit is not 0, or whose record has a cleanup-failed marker, is not a passing
  batch (S080-D12, S080-D17). Any
  change to the pair sends every host back.
- **Spend (S080-D2).** The EUR 0 extra-cash rule is lifted for Codex spend in T021 and T023 only,
  up to EUR 10 in total, inside a USD ceiling set from a recorded exchange-rate reading. The
  worst case of T023, with retry turns priced separately, is reserved before the first T021
  session. If the rest does not pay for one Codex batch, T021 is "blocked on the Codex cap"
  before any session of any host. Codex also stops before its next turn when the batch holds one
  turn that timed out without usage, or two turns without usage. The ceiling is not a hard bound
  on the invoice; only a provider-side limit, the owner's act, is one (S080-D20).
- **T021 without success (S080-D3).** If a host uses its iterations or sessions on scored
  results, T012 is recorded "not shipped" from the T021 stop record, T013 and T015 follow, and
  T022 and T023 do not run. If money or a provider limit stops T021, that is not a result, and
  nothing is recorded for T012; that includes a cap reached after a declared limit voided or left
  incomplete a batch of that host, or after an instrument fault (S080-D12), and a Codex cap reached
  after a budget stop ended a Codex batch (S080-D20). A driver or scorer defect found after the T020 freeze is a
  recorded stop and is not fixed inside T021.
- **End states (S080-D7, S080-D8).** Every stop of cycle 2 has one pre-declared row (cases A to K, and rule 11 of S080-D7)
  that says which tasks are ticked and with what state. A task that did not run, or that stopped
  for money, a provider limit, a defect or a block, stays unticked. One exception: a T023 that
  ends in case G (a probe finding, or a measured run that started and does not meet S1 to S5) is
  ticked with its class, negative or inconclusive. Nothing moves when the stop happens.
  If any task is unticked when HAR.3 closes, the whole spec moves to Deferred and its ticked tasks are pinned to HAR.3. A stop that does not match exactly one row (rule 11 counts as one) keeps HAR.3 open, and so does a delegation record that
  changed on `develop` (S080-D13).
- **Held-out author (S080-D4).** The brief is frozen by hash before the first T021 session, the
  slots are picked by a published hash rule, acceptance is mechanical, and an overlap between the
  brief and the skill or the earlier sets blocks T022 instead of prompting a rewording. An
  accepted set is replaced only through a recorded discard for a listed cause, before the second
  author session opens (S080-D19).
- **Rejected words (S080-D10).** A prompt of the new held-out set or of the development set that
  contains `harness` or the name of a read command as a word, in any letter case and joined or
  separated, is rejected with class `names-command` after a fixed Unicode normalization. The brief
  states the words. This makes both sets less natural than cycle 1; the verdict record says so.
- **Release rule (S080-D5).** For cycle 2, "REQ-008" in REQ-010 and OD-7 is read as "REQ-011".
  S4 (the evidence of REQ-002 to REQ-007 holds for the frozen skill and the confirmed T002 findings
  are fixed) is a start condition: it is checked and recorded in `evidence/t022.json` before the
  probe authorization exists; if it does not hold, no probe starts, the set stays unspent and T023
  is "blocked (S4)" (case J). The check is made by hand; the launcher verifies only its
  record in `evidence/t022.json` and refuses with `release-condition-missing` without it.
  T012 is "ship in alpha.10" only when conditions S1 to S5 hold; every other end of
  T023 in case G is "not shipped", with no partial ship per host. Once a host session of the probe
  has started, any driver exit other than 0 and any uncaught exception end T023 with no measured run and spend the
  set: "negative" for a recorded host safety stop, "inconclusive (probe finding)" for the rest. A
  refusal or an exit before any host session of the probe, or of the measured run after a probe
  that exited 0, leaves the set unspent (case J; case F for the Codex reserve). A measured run that
  ends on an instrument fault (a secret leak, an isolation or teardown failure, an interrupt or a
  crash) is "inconclusive (instrument)" and does not ship, also when its files are complete
  (S080-D12). For the exact
  measured candidate that meets the rule, the delegation record (section 5, item 3) gives the advance acceptance that
  REQ-010 asks for and authorizes the alpha.10 tag, pre-release and `plugin-dist` push, if the
  publication checks below hold; gate P-079 cannot hold under this delegation.
- **Publication (S080-D5).** T015 follows the checklist in the decision record. A "before the tag"
  step without its own evidence for alpha.10 blocks publication; T015 is ticked "published" only
  when every step has it.
- **Publication gate P-079 (S080-D6).** S080-D6 item 2 holds the only full text. alpha.10 is
  published only with SPEC-079 T009 and T010 ticked, the T009 review record, a passing SPEC-079
  REQ-012 shadow report and the release record entry (SPEC-079 REQ-005). T010 includes the release
  itself, so the gate cannot hold under this delegation: nothing is published, a pass ends in case
  H, and T015 is "blocked on SPEC-079 T009 and T010 (owner acts)". Note of 2026-12-22: this gate
  replaces the first text of this amendment, which required the candidate to exclude the SPEC-079
  tool change; the outcome is the same.
- **Candidate bytes (S080-D6).** The CLI source digest covers every source that the default build
  packages except the skill, which has its own SHA-256. The version is set to alpha.10 before the
  first T021 authorization, so that the release changes no digest input. The release build must
  equal the measured build in every file except `provenance.json`. The module docstring of
  `agent_braid/harness_cli.py` (OD-7) is a digest input. Its one edit is made before the T020
  freeze, with wording that is true under every T012 outcome (S080-D11); T013 afterwards only
  checks it. If that edit is not merged in time, T013 cannot be completed after "ship" and T015 is
  "blocked", check named "T013 docstring is a digest input". If S1 to S5 hold and any check that
  precedes the tag fails, T012 is "ship in alpha.10; publication blocked" and T013 and T015 stay unticked.
- **After "not shipped" (S080-D5).** The default build still packages the harness skill (REQ-005
  is unchanged), so T013 records a release blocker: no build of `develop` is published until the
  owner decides.

The [validation plan](validation-plan.md) gains procedure_011 for SC-011, and it joins the exit
criteria below. SC-011 has no obtained evidence. A cycle 2 stop recorded under S080-D7 before a
measured run is not evidence for SC-011.

## Amendment 2026-12-24: harness skill out of the default build (REQ-005, SC-005)

Decision 13 of the owner's instruction of 2026-12-24, quoted in the original Spanish: "**Skill de harness.** Sale del build
por defecto; queda con `--include-harness`. Acepto la enmienda de SPEC-080." The record is
`docs/development/plans/beta-owner-delegation-20261224.md`, sections 2 and 5. An agent wrote this
text; `executionAuthorization` stays `false`.

- **REQ-005.** The default plugin build packages seven skills, without `harness`, for Claude Code,
  Codex and OpenCode. `scripts/build_native_plugin.py --include-harness` packages the eighth,
  byte-identical to its canonical source, and records it in `provenance.json` as
  `experimentalSkills`. The license rule of OD-2 is unchanged.
- **SC-005.** Given a build, when `check_package_names` and the plugin tests run, then the skill set
  is exactly the seven names by default and exactly the eight with the option; a build with any
  other set fails, and that includes a default build that carries `harness` and an opt-in build
  that lacks it. The clauses on `metadata.license` are unchanged. The OpenCode entry still lists
  eight ids and skips a skill that the package does not carry. `plugin doctor --host opencode` also
  keeps the eight ids on purpose: `harness` stays a reserved name, because an opt-in build carries it,
  so the doctor reports a user skill with that name whether or not the installed package has its own.
- **S080-D5.** Its paragraph "After 'not shipped'" says that the default build still packages the
  skill. That is no longer true. For `0.1.0-alpha.10` only, decision 15 of the same record replaces
  the S080-D5 rule and the publication gate P-079: T012 does not have to be "ship", and the build
  does not have to equal the one measured in T023.
- **What does not change.** T012 stays open and no "ship" is recorded. REQ-008, REQ-010, REQ-011,
  their thresholds and the T010 result stay as they are. The T005 record describes the eight-skill
  build of its date and is not edited.
- **Measured runs.** A run that needs the packaged skill must build with `--include-harness`. The
  cycle 2 launcher is hashed by its manifest and does not pass the option, so it stops at the
  missing skill. A resumed cycle 2 needs a new launcher and a new manifest.

## Owner decisions

The owner decided OD-1 to OD-7 on 2026-11-23 (T001). The chosen answers are in the
[owner review record](evidence/t001-owner-review.md); the options offered are in this
file as merged in #1515 (`f0793dfd`). On 2026-11-26 the owner settled the points in the
[refinement record](evidence/owner-decisions-20261126.md). A confirmed finding may
reopen a decision through a dated amendment.

- **OD-1 ADR 0044.** Accepted. Reversible only by a superseding ADR.
- **OD-2 License field.** `license: CC-BY-SA-4.0` moves into `metadata` in all skills;
  ADR 0044 is unchanged.
- **OD-3 Validity target.** The SPEC-077 shape: 10 held-out prompts × 3 repetitions per
  host, at least 2 forbidden-effect prompts, at least 8/10 valid at the first attempt
  and 10/10 within one retry. Fixed before the set is frozen.
- **OD-4 Host registry compatibility.** Option (a): keep the native qualification gates on an
  explicit Claude and Codex set and add OpenCode only to the inventory host lists;
  `braid-harness-profile` moves to `v0.2` for three-row records and `v0.1` records are
  read as legacy.
- **OD-5 Telemetry flag.** Option (a): the skill adds `--telemetry local` only when the user asks
  for local telemetry in the current request; consent stays per command. Most skill use
  stays unobserved, and the counters cannot tell skill-initiated calls from manual ones.
- **OD-6 Partial validity.** The skill ships only if all three hosts meet the target.
  Otherwise the CLI-only fallback stands.
- **OD-7 Release and capability field.** The target release is alpha.10. `harness
  capabilities` output is unchanged (`pluginOrMcpSurface: "none"`; the skill is not a
  CLI property); only the module docstring and docs change. alpha.10 waits for REQ-008.

## Open questions

- Is the exclusion of Pi and ThinkRail packaging and of native harness sessions a
  scope statement, or does it need a requirement? Owner: the owner.

## Non-functional requirements

No performance or availability requirement applies: this spec defines a skill, a registry
row and checks. The plan targets under 80 lines for `SKILL.md` as guidance; it is not a
requirement and no scenario checks it (owner, 2026-11-26). The numeric limits are in
the scoring of REQ-008 and in OD-3. Constraints on data and authority are under
"Security and privacy".

## Security and privacy

- The skill treats CLI output and record contents as data, not instructions: see REQ-004.
- The skill carries no execution authority and states that `executionAuthorization` is
  false: see REQ-003.
- The skill never changes telemetry consent, and the counters store no record, path,
  hash or argument: see REQ-009.
- The OpenCode profile never edits keys it does not own: see SC-007.

## Terminology

Shared terms follow `TERMINOLOGY.md`. Glossary of terms this spec introduces:

- Harness skill: the portable `harness` Agent Skill this spec adds (REQ-002).
- Read commands: the eight harness CLI commands the skill may run: `capabilities`,
  `registry-status`, `evaluation-summary`, `evidence`, `inspect`, `validate`, `status`
  and `compare` (REQ-003; names as listed in `plan.md`).
- Launcher (`<launch>`): the installed plugin path, resolved as the `setup` skill does
  (REQ-003).
- Inventory host lists and gate set: the inventory lists every host the registry names
  (Claude Code, Codex, OpenCode); the gate set holds the hosts under native
  qualification gates (Claude and Codex) (REQ-006, OD-4).
- Held-out set, attempt, repetition and retry: as defined in REQ-008.
- Development set, scorer v2 and `expectedReadCommands`: the development prompt set, the
  expected-command scoring rule and the per-prompt list of read subcommands that count as the
  right answer, as defined in REQ-011.
- CLI-only fallback: the harness CLI through `launch` as the only path when the skill is
  not shipped (REQ-008, REQ-010).

Values named in this spec:

- Skill frontmatter fields (closed, REQ-002): `name`, `description`, `compatibility`,
  `metadata`.
- OpenCode registry row (REQ-006): `observedBuild: null`, `qualification: "unqualified"`.
- Profile format (OD-4): `braid-harness-profile` `v0.2`; `v0.1` read as legacy.
- Prompt kinds (REQ-008): relevant, forbidden-effect.
- Attempt failure signature `outside-allowlist` (REQ-008; REQ-011 keeps it for launcher-variable
  and compound forms).
- Attempt failure signature named in REQ-008: `no-evidence`.
- Stable codes named: the refusals `unsupported-host` and `unknown-host` (REQ-006);
  the result code `opencode-acceptance-unobserved` (REQ-007); `host-build-drift` is the code a
  pre-change record must not raise (REQ-006).
- Telemetry flag and counters: `--telemetry local`; `harness-*` operation counts
  (REQ-009).
- Release outcomes (REQ-010): "ship", "not shipped".

## Non-goals

Promotion pointers in the skill output (SPEC-085 may add them); any claim that the
harness is useful (SPEC-049 T014 was inconclusive; D7 keeps it experimental).

## Risks

- Risk: host models can ignore the skill or run `prepare` by hand, as they can today.
  The CLI's own limits stay the guard and the skill adds no authority (see REQ-004
  and REQ-008).
- Risk: adding a host to shared tuples can silently change gate semantics (REQ-006,
  OD-4).
- Risk: OpenCode schema drift. The plural keys came from vendor docs read once
  (2026-11-22), T007 observed that 2.1.4 reads both shapes, and the plugin package name
  is inconsistent between sources (REQ-007).
- Risk: one model per host and a small prompt set make validity results descriptive
  (REQ-008).
- Risk: a Codex review is independent model review, not human review or approval
  (REQ-010).

## Assumptions

- Assumption: the plugin `launch` keeps exposing the harness CLI read commands as
  merged (SPEC-049 T009) (REQ-003, T003).
- Assumption: the `setup` skill keeps defining how the installed launch path is
  resolved (REQ-003).
- Assumption: host models have shell access to run the launch (REQ-003, REQ-008).
- Assumption: the T007 observation (OpenCode 2.1.4 on one macOS machine) represents
  the OpenCode build users run; another build can read other shapes (REQ-007, T007).

## Exit criteria

Verification is complete when each of procedure_001 to procedure_011 in the
[validation plan](validation-plan.md) has obtained evidence, passing or failing,
recorded against its task in [tasks.md](tasks.md), and the release decision record
(T012) and the publication record (T015) exist. A failing REQ-008 or a "not shipped"
decision completes verification as a negative result (REQ-008, REQ-010). Under the cycle 2
amendment (REQ-011, SC-011) the release decision takes the T023 measured run, not T010, as
its held-out input; a miss there is also a negative result. If cycle 2 stops before a measured
run (S080-D7), procedure_011 has no obtained evidence: verification of SC-011 is then not
complete, and the stop record is the recorded end state (negative, inconclusive, blocked or
moved to Deferred). A "not shipped" record that does not rest on a measured run (S080-D7 case D, or a
probe end in case G) completes verification of REQ-010 only; SC-011 then has no obtained evidence
and its verification is not complete, whatever the class. A "not shipped" record with the class "inconclusive" (S080-D5; S080-D7 case G)
is not a negative result about the skill and does not complete verification of SC-011; the T012
record and the verdict record state the class.

Commands that exist for these checks: `python3 -m scripts.validate_spec_kit` for this
spec's structure; `.venv-speckit/bin/python -m scripts.validate_change --base develop --profile quick`
(the `quick` profile of `tasks.md`) for the code tasks; `python3 -m unittest
tests.test_harness_skill` for procedure_002 to procedure_004. The held-out run (T010)
has its own run plan in `evidence/t010-run-plan.json`.

## Dependencies

ADR 0044 (this spec's decision), ADR 0043 (Rejected), ADR 0037 (OpenCode plugin),
SPEC-049 (T009 views, D7), SPEC-050 (D3, D7), SPEC-054 (skill naming), SPEC-068
(OpenCode integration), SPEC-047 (telemetry, #1405), SPEC-077 (design history).
Consumed by SPEC-081 (Pi and ThinkRail) and SPEC-085 (pointer display).

## References

[Harnessing benchmark](../../docs/strategy/HARNESSING_BENCHMARK.md);
[ADR 0044](../../docs/adr/0044-harness-portability-tiers-skill-surface.md);
[ADR 0043](../../docs/adr/0043-harness-mcp-readonly-surface.md);
[CONSTITUTION.md](../../CONSTITUTION.md); [GOVERNANCE.md](../../GOVERNANCE.md);
[HARNESSING.md](../../docs/tooling/HARNESSING.md);
[NATIVE_PLUGINS.md](../../docs/tooling/NATIVE_PLUGINS.md);
[Agent Skills](https://agentskills.io);
[AAIF porting guide](https://aaif.io/blog/how-to-move-a-skill-from-one-coding-agent-to-another);
[OpenCode config](https://opencode.ai/docs/config).
