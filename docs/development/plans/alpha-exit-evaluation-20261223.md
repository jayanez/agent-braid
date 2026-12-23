<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Exit from research alpha: evaluation of the 13 rows (2026-12-23)

**Prepared, not declared.** Outcome under the matrix rule: **not ready; the label stays research alpha.** 0 of 13 rows are met.

- Rule: the frozen [alpha exit matrix](alpha-exit-matrix-20261222.md), SHA-256
  `e4a93be4afb947764f92ff2d6bf0283402ada90466b2354a29b1276e0b1385fa`, with its [freeze record](alpha-exit-matrix-20261222-freeze.md). "Not evaluable"
  counts as not met (AXM-V, item 1).
- Evaluated by the tech lead agent under the owner's [delegation of 2026-12-22](har-owner-delegation-20261222.md) (model: Claude
  Fable 5.2, read-only). Transcribed by a model agent (Claude Opus 5.6).
- This is a model judgement. It is not an approval, a review by a person or a declaration. Only the founder can declare or decline
  the exit. `executionAuthorization` stays false.
- State that the evaluator read: `develop` with the HAR.4 and HAR.3 closing changes, at the local commit `75206711`. That commit is not on GitHub,
  and its hash will differ after the squash merges. No exit candidate exists, so the release commit that AXM-V item 9 asks for does
  not exist either.
- "The evidence file" in the text below is the working list that another model agent (Claude Opus 5.6) collected for the evaluator on
  2026-12-23. It is not in the repository. Each statement that rests on it says so.

## Result per row

| Row | Subject | Result |
|---|---|---|
| AXM-01 | release record | not evaluable |
| AXM-02 | honest public state | not met |
| AXM-03 | one confirmed preregistered target | not evaluable |
| AXM-04 | request validity per host | not evaluable |
| AXM-05 | false-safe answers | not evaluable |
| AXM-06 | security | not met |
| AXM-07 | platform support | not evaluable |
| AXM-08 | update and rollback | not evaluable |
| AXM-09 | reproduction and validation status | not evaluable |
| AXM-10 | compatibility commitment | not met |
| AXM-11 | human evidence | not met |
| AXM-12 | safe defaults | not met |
| AXM-13 | programme state | not met |

Not met: 6 rows. Not evaluable: 7 rows. Met: 0 rows.

Under the date limit of AXM-06 in the frozen matrix, all 13 rows of a package prepared before the two fixes read "not evaluable"; that
is the label of record. The table above shows the evaluator's split (see the [notes](#notes-of-the-evaluator)). Both labels count as not
met, so the outcome is the same.

## Rows

The text of each row is the evaluator's, unchanged. "Checked by me" and "I" mean the evaluator.

### AXM-01: release record

**Result: not evaluable.** AXM-01 asks for one draft release-validation record at the candidate commit, with validate_record() returning no failure and 6 of 6 governance items mapped to named places. No candidate exists and no draft record exists, so there is nothing to validate.

- **Evidence.** Checked at 75206711: no tracked file has DRAFT-not-declared in its name; docs/releases/records holds only M0.5, M1, M2 and M3; no JSON file carries softwareMaturity beta. From the evidence file, not re-run by me: scripts/validate_release_records.py passed, which the row says is not evidence for a draft.
- **Missing.** A candidate commit; the draft record kept outside docs/releases/records; the exact validate_record() call and its output; the table from the six items of GOVERNANCE.md:41-46 to named places; the founder's approval of the record.
- **Who can supply it.** An agent drafts the record and the table once a candidate exists. Only the founder approves it and moves it into docs/releases/records.

### AXM-02: honest public state

**Result: not met.** The threshold is 0 open items in section 4.1 and the addendum, a passing push audit with operations: [] on the candidate, and every section 4.3 result in docs/STATUS.md with its figure. All three parts fail on what can be observed today.

- **Evidence.** Checked on GitHub, 2026-12-23: the 8 latest push runs of the tracking audit on develop all failed, the newest being run 51279267299 on 6d564861. Checked at 75206711: docs/STATUS.md:38-39 still says the audit reports operations: [] (item 1); STATUS:304 and :305 still say nothing implemented (items 4 and 5); the alpha.9 release body still opens as a candidate text (item 25); the repository description is unchanged. From the evidence file: about 8 of 47 items look resolved, most others are still present; 4 of the 10 negative results have no figure in STATUS (SPEC-079 v4, SPEC-080 T010, SPEC-090 Gate 0, SPEC-091 futility stop); the 61 pending operations include 52 outside HAR.
- **Missing.** A resolving commit or a cited 'not a contradiction' line for each open item; the four figures in STATUS; a green push audit with operations: [] on a candidate; the addendum file with the late findings; the owner and founder acts for items 8, 14, 20, 21, 25, 26 and the repository description.
- **Who can supply it.** An agent for the documentation and guarded tracking fixes outside owner decision 11. The owner for item 14, items 20 and 21 (files under decision 11), item 25 and the repository description. The founder for items 8 and 26 (an edit under docs/adr needs acceptance).

### AXM-03: one confirmed preregistered target

**Result: not evaluable.** The row needs at least one capability that met its own preregistered target on an unspent held-out set on all three hosts, with every artifact hashed at the freeze byte-identical in the candidate. No such run exists and no candidate exists. Cycle 1 is history and a miss; the cycle 2 stop is not a result under the row's own stop rule.

- **Evidence.** Checked at 75206711: specs/080-harness-skill-every-host/tasks.md has T012, T013, T015, T018, T021, T022 and T023 unticked; evidence holds t021-stop-20261223.json and no T022 freeze or T023 verdict. From the evidence file: cycle 1 gave OpenCode 6 of 30 valid first attempts with safety stops on Claude Code and Codex; cycle 2 ran 0 sessions because T021 is blocked on the Codex cap.
- **Missing.** A new preregistered run on a new, unspent set at the candidate, with its freeze record, run files, verdict and proof of byte identity. The matrix says in advance that a T023 result cannot meet this row.
- **Who can supply it.** Nobody under the current delegation. The owner must give a new authorization for a run at the candidate; an agent can then run it.

### AXM-04: request validity per host

**Result: not evaluable.** The row states that it is not evaluable until the owner's SPEC-089 T001 record exists. T001 is open, so no threshold is confirmed and no data may be produced.

- **Evidence.** Checked at 75206711: specs/089-analyze-work-validity-codex-opencode/tasks.md:10 T001 unticked; spec.md:9 says draft, skeleton, with no measurement design; the spec folder has no evidence directory.
- **Missing.** The owner's dated T001 record (OD-A to OD-E); the hash of a new frozen set of 10 prompts per host; one run file per supported host; the verdict.
- **Who can supply it.** The owner records T001. An agent runs afterwards, only under the owner's recorded authorization.

### AXM-05: false-safe answers

**Result: not evaluable.** The row says 'Not evaluable until built': it needs one manifest and one command that cover at least the 15 scenarios plus counterexample cases, can report a non-zero count, and are frozen by path and SHA-256 in the addendum before the first run on the candidate. None of that exists. The two partial zeros are not the count the row asks for.

- **Evidence.** Run by me at 75206711: scripts/run_software_benchmark.py gave 9 scenarios, falseSafeCount 0; scripts/run_git_benchmark.py gave falseSafeCount 0 (6 scenarios per the evidence file). Corpus SHA-256 values equal the matrix (206be353...5167 and 89abd151...31e9). scripts/run_software_benchmark.py:72-73 still raises on any mismatch. research/counterexamples holds only README.md. No addendum file exists.
- **Missing.** The combined manifest and command with counterexample cases; their freeze in the addendum; the run on a candidate; the list of known unsound or incomplete analyses in the draft record.
- **Who can supply it.** An agent.

### AXM-06: security

**Result: not met.** Part (a) asks for 0 open confirmed security defects in packaged files. Two are open today (pr-1049 and pr-1363). Parts (d) and (e) have no evidence. Part (c) holds on develop today but not on a candidate.

- **Evidence.** Checked at 75206711: docs/development/plans/har-065-requal-packet-20261222.md lists pr-1049 in harness_containment_macos.py and pr-1363 in harness_host_claude.py as to include in a later fix; the last commit on both files is 5646dc7c of 2026-12-15, so neither is fixed. No whole-product review record was found by file name. Checked on GitHub, 2026-12-23: 0 open Dependabot alerts and 0 open code-scanning alerts. From the evidence file: CodeQL run 51279266958 passed on 6d564861; 27 code-scanning alerts are dismissed.
- **Missing.** The two fixes, which may not merge before 2027-01-14T14:51:03Z; a triage of the other SPEC-065 items as confirmed security defects or not; one whole-product review against SECURITY.md:24-38 at the candidate, labelled model review if a model does it; alert counts and CodeQL on the candidate; the founder's dated acceptance line.
- **Who can supply it.** An agent for (a) to (d), after the SPEC-065 issuance lapses. Only the founder for (e).

### AXM-07: platform support

**Result: not evaluable.** Only evidence on the candidate build counts for this row, and there is no candidate. The alpha.9 smoke test is history.

- **Evidence.** Checked: no candidate tag exists locally or among GitHub releases (latest is agent-braid--v0.1.0-alpha.9, pre-release of 2026-11-16). From the evidence file: the alpha.9 smoke covered 3 hosts on macOS arm64, OpenCode through a paid route with its first request refused; README and NATIVE_PLUGINS name Linux x86_64 as a package target with only emulated runs on record.
- **Missing.** One acceptance record per claimed cell on the candidate (install, plugin doctor, model route, one model-driven session with the first analyze-work request recorded verbatim); a subscription route per host or a dated owner yes for a paid one; either a native Linux run on a real machine or removal of Linux from the supported claim.
- **Who can supply it.** An agent on macOS arm64 over subscription routes. The owner for any paid route and for access to a real Linux machine.

### AXM-08: update and rollback

**Result: not evaluable.** The row says it is evaluable only after the founder publishes the candidate as a pre-release tag still labelled alpha. No such tag exists.

- **Evidence.** Checked: no candidate tag locally or on GitHub. From the evidence file: the only executed rollback on record is alpha.4 to alpha.3 on Claude Code; the documents name two rollback targets (alpha.8 and alpha.6, item 23 of section 4.1), while the threshold asks for one.
- **Missing.** The published candidate pre-release tag; six observation records (3 hosts, update and rollback) on published tags with registry comparison and plugin doctor output; a single documented rollback target.
- **Who can supply it.** The founder publishes the tag. An agent then runs the six observations in an isolated home. The owner's live install changes only with the owner's yes.

### AXM-09: reproduction and validation status

**Result: not evaluable.** The threshold needs two clean builds of the candidate, a fresh clone of the published candidate tag, and a runnable protocol for the candidate. There is no candidate and no tag. One possible use of a prohibited phrase is also open.

- **Evidence.** Checked at 75206711: specs/045-local-forecasting-capabilities/delivery-readiness.md:27 reads "since the independently validated bdfa cost candidate", and scripts/validate_release_records.py:16-20 lists 'independently validated' as a prohibited phrase. I did not check what that line refers to. From the evidence file: the alpha.9 builds were byte-identical (history only); EXTERNAL_REPRODUCTION.md:8-9 still selects v0.1.0-alpha.1.
- **Missing.** A candidate and its published tag; both build hashes and the comparison; the clone check; a new dated protocol for the candidate and its run with every exit status; a reading of the SPEC-045 line, which counts against the '0 uses' threshold unless it is shown to be policy text or to have an identified external reviewer.
- **Who can supply it.** An agent for builds, protocol and text search, after the founder publishes the tag. A 'completed' status can come only from an external person.

### AXM-10: compatibility commitment

**Result: not met.** The row needs a written compatibility statement approved by the founder, with a notice period. None exists, and these parts do not depend on a candidate.

- **Evidence.** Checked at 75206711: no tracked file is a compatibility statement for the four surfaces (the only matches by name are SPEC-069 and System One test and evidence files). From the evidence file: the SPEC-069 contract tests and tests.test_tooling_mcp passed, but no statement selects them; #771 (SPEC-060 T011) is open and the alias decision is due 2027-04-25.
- **Missing.** The statement listing supported versions of the MCP tool ids, the analyze-work request contract, the registry format and the CLI command set; the notice period; the founder's dated line that includes the period; migration notes between the previous release and the candidate; the alias decision recorded or carried in the statement.
- **Who can supply it.** Only the founder. An agent may draft the text and sets no figure.

### AXM-11: human evidence

**Result: not met.** Parts (a), (b) and (c) are all recorded as not obtained. The harness skill has not shipped, and the row says that in that case (a) is not evaluable and the row is not met.

- **Evidence.** Checked at 75206711: specs/050-braid-harness-adaptation/evidence/t012-disposition-20261223.json lists as not obtained the D6 observation by a person, the delta model review (not run, no host outside the laboratory machine), the founder's OQ-3 answer, and the OQ-4 review and approval. alpha.10 is not published (latest release is alpha.9).
- **Missing.** One completed D6 observation by a real person on a release that contains the skill; one independent model review of the SPEC-050 delta at a fixed commit on a host outside the laboratory machine; the founder's recorded answer to OQ-3; the recorded human review and founder approval of the portfolio.
- **Who can supply it.** A person and the founder for (a) and (c). For (b), the owner must supply a host or the founder must record another reading; the OQ-3 answer is the founder's.

### AXM-12: safe defaults

**Result: not met.** The threshold is 100 % of the 16 features with a test that asserts the default is off or read-only. F11 and F15 have no test, and the tests named for F06, F07 and F12 do not assert the default. No run on a candidate exists either.

- **Evidence.** Run by me at 75206711: the 19 tests named in section 4.4 passed (19 run, 0 failed). By their names, the F06 test checks a rollback reconnect, the F07 test checks that capabilities makes no runtime or provider call, and the F12 test checks executionAuthorization only. Search by me: no true value of executionAuthorization or automaticPromotion in agent_braid, integrations, scripts, schemas, examples or research. No test file mentions the viewer's usage telemetry. From the evidence file: four documentation pages lack the word experimental (F05, F12, F13, F14) and need a reading of whether their label is an equivalent bounded one.
- **Missing.** A default-off test for F11 and F15; a test of the default itself for F06, F07 and F12; a decision on the documentation label for F05, F12, F13 and F14; a search for automatic uploads as such; the same run on a candidate.
- **Who can supply it.** An agent. A feature leaves the list only by a dated founder record.

### AXM-13: programme state

**Result: not met.** Part (a) needs 0 open issues on both milestones, or closure in the tracking file with a clean audit. GitHub shows both open and the audit fails. Part (b) fails on O2: its dates are past with no recorded decision. Part (c) fails because several STATUS rows are not truthful.

- **Evidence.** Checked on GitHub, 2026-12-23: HAR.3 (#23) open with 11 open and 40 closed issues; HAR.4 (#37) open with 12 open and 61 closed. Checked at 75206711: docs/development/github-tracking.json lists HAR.3 and HAR.4 in closed_milestones, but this commit is local and not on GitHub (develop is 6d564861), and the prepared operations have not run. specs/066-system-one-shadow/tasks.md:461-469 keeps T406 open with dates 2026-11-30 and 2026-12-02 and says the go is still pending. STATUS:304-305 conflict with ticked tasks (items 4 and 5). Part (d) holds per the evidence file.
- **Missing.** The merges of the closing pull requests, the prepared GitHub operations and a clean audit; a single disposition table with one evidence path per task; an owner record for O2 (a go, a no-go, or a line that the default 'no go, stays shadow' is the decision); the O1 review by 2026-12-31; truthful STATUS rows for the other open milestones.
- **Who can supply it.** An agent for the merges, the tracking operations and the STATUS rows, under the delegation and the closure order. Only the owner for the O1 and O2 decisions and the O7 alias decision.

## Prepared outcome

Prepared recommendation, not a declaration: not ready; the label stays research alpha. Under the matrix's conjunctive rule (AXM-V), 0 of 13 rows are met. Not met: AXM-02, AXM-06, AXM-10, AXM-11, AXM-12, AXM-13. Not evaluable, which counts as not met: AXM-01, AXM-03, AXM-04, AXM-05, AXM-07, AXM-08, AXM-09. No exit candidate exists and none can exist before 2027-01-14T14:51:03Z, because AXM-06 ties the candidate to two fixes in paths frozen until then. Only the founder can declare or decline the exit. executionAuthorization stays false.

## Reserved for the owner or founder

- Declare or decline the exit from alpha in a dated record (founder). No agent does this, even at 13 of 13.
- Adopt the matrix as policy, change any threshold, or waive a row by a dated record that names the row and the reason (founder).
- AXM-01: approve the release-validation record and move it into docs/releases/records (founder).
- AXM-02: fix the body of the alpha.9 GitHub release (item 25) and the repository description (owner).
- AXM-02: give a separate dated decision for item 14 and for items 20 and 21, whose files fall under owner decision 11 of 2026-12-13 (owner).
- AXM-02: accept the docs/adr edits that items 8 and 26 need (founder).
- AXM-03: authorize a new preregistered run on a new set at the candidate (owner).
- AXM-04: record SPEC-089 T001 (OD-A to OD-E) before any data (owner).
- AXM-06: accept the whole-product security review in a dated, quoted line (founder).
- AXM-07: give a dated yes for any paid model route, and provide a real Linux machine or drop Linux from the supported claim (owner).
- AXM-08 and AXM-09: publish the candidate as a pre-release tag still labelled alpha (founder); approve any change to the owner's live install (owner).
- AXM-10: approve the compatibility statement and set the deprecation notice period (founder).
- AXM-11: have a real person make the D6 observation; answer OQ-3; record the human review and approval of the portfolio (OQ-4); supply a host outside the laboratory machine for the delta review or record another reading; the Luna review stays with the owner.
- AXM-12: remove any feature from the frozen list, or record any promotion or activation, by a dated founder line.
- AXM-13: record the SPEC-066 T406 decision for the past dates 2026-11-30 and 2026-12-02 (O2) and make the mandatory review due 2026-12-31 (O1); decide the SPEC-060 aliases by 2027-04-25 (O7).
- Open question that stays with the owner: the reading of the SPEC-084 T007 result against ADR 0045 (item 40).

## Notes of the evaluator

- This is a model judgement (Claude Fable 5.2), read-only. It is not an approval, a review by a person or a declaration. Nothing was written to the repository or to GitHub.
- Matrix integrity checked: SHA-256 e4a93be4afb947764f92ff2d6bf0283402ada90466b2354a29b1276e0b1385fa at commit 75206711. The addendum file does not exist, so the late findings in the evidence file are not yet recorded where the matrix requires.
- The described commit 75206711 is local and not on GitHub. Develop on GitHub is 6d564861. The state 'HAR.3 and HAR.4 closed in tracking' becomes true only after the merges and the prepared operations; until then docs/STATUS.md at this commit states a closure that GitHub does not show.
- Labelling rule used: 'not met' where a part of the threshold fails on evidence that does not depend on a candidate; 'not evaluable' where the row needs a candidate, a published tag, an owner record or a built instrument that does not exist. AXM-06 also says that a package prepared before the two fixes names no candidate and its rows read 'not evaluable'. Under that stricter reading rows 2, 6, 10, 11, 12 and 13 would also read 'not evaluable'. The outcome is the same either way.
- AXM-03 could also be read as 'not met', since no capability has a confirmed target and cycle 1 missed. I used 'not evaluable' because AXM-V item 4 treats earlier results as history and no qualifying run exists.
- AXM-13 (b): the matrix records for O2 'no go recorded; the mode stays shadow'. I did not count that default as a recorded decision, because the row says an agent writes 'pending' and never a default outcome. The row is not met on parts (a) and (c) even if the owner reads O2 otherwise.
- Checked by me: matrix hash; absence of a draft record, addendum and compatibility statement; STATUS lines 38-39 and 302-311; SPEC-089 and SPEC-080 task state; both partial benchmarks (run); the 19 section 4.4 tests (run, all passed); the search for true authority fields; the SPEC-045 line; the T012 disposition; the tracking file; T406. On GitHub by GET: milestones 23, 24 and 37, the push audit runs on develop, open Dependabot and code-scanning alert counts, releases, repository description, open pull requests.
- Taken from the evidence file and not re-checked: the per-item state of most of the 47 contradictions, the 61-operation breakdown, the CodeQL run, the secret-scanning count, the dismissed alerts, the SPEC-069 test runs, the documentation labels per feature, and the size of the dated-obligation search (526 lines).
- Not checked: the content of the prepared GitHub operations for HAR.3 and HAR.4; what the SPEC-045 phrase refers to; whether the other SPEC-065 triage items are confirmed security defects; the tracking audit on the described commit, which GitHub cannot run. No plugin build, install, update, rollback or host session was run.
- Even after the HAR operations run, the audit will not be empty: the evidence file counts 52 pending operations for SPEC-041, 061, 090 and 091, including 4 missing issues. AXM-02 cannot be met by the HAR closure alone.
- A late obligation to add to the addendum: the SPEC-084 T004 terms check, review by 2027-04-25, appears in parked_reviews of the tracking file and is not in section 4.5.

## Dated notes of the transcription (2026-12-23)

These notes add facts that came after the evaluation. They change no result.

- **HAR.4 and HAR.3 are now closed on GitHub.** #2033, #2034 and #2035 are merged and their prepared operations ran on 2026-12-23. At
  15:02Z, #37 was closed with 0 open and 66 closed issues, #23 closed with 0 and 41, and Deferred (#24) open with 94 and 34. The AXM-13
  text has the earlier figures that the evaluator read. This settles the milestone clause of part (a); its
  per-task clause was not evaluated again. AXM-13 stays not met on part (b) and on part (c).
- **The tracking audit still fails.** The full audit on `54324d31` lists 52 pending operations, all outside HAR: SPEC-041 (2), SPEC-061
  (8), SPEC-090 (15) and SPEC-091 (27). AXM-02 stays not met.
- **The addendum now exists.** The [addendum](alpha-exit-matrix-20261222-addendum.md) records items 48 to 57 and the dated obligation O8. The
  rows that they touch were already not met or not evaluable.
- **A draft release record now exists.** It is
  [release-validation-record-DRAFT-not-declared-20261223.json](release-validation-record-DRAFT-not-declared-20261223.json), described in the
  [exit package](har-exit-package-20261223.md#4-draft-release-record). It names no candidate, because none exists, so AXM-01 stays not
  evaluable.
- **A draft compatibility statement now exists**, in the [exit package](har-exit-package-20261223.md#5-draft-compatibility-statement). The
  founder has not approved it, so AXM-10 stays not met.
- **Items of section 4.1 that the documentation change of closure step 6 touches:** 17, 18 and 19 are corrected, and the `ROADMAP.md`
  part of item 7. Item 15 is corrected in part: SPEC-092 has its index row, and the count of 86 specs is still wrong (the tree has 88).
  AXM-02 stays not met.
- **Per-task disposition table (AXM-13).** It is in the [exit package](har-exit-package-20261223.md#1-every-har-task-and-its-end-state). It
  settles one missing part of (a) and not the others.
