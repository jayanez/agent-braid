<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Alpha exit matrix: addendum

Append-only list of items found after the freeze, as section 1, item 3 of the
[matrix](alpha-exit-matrix-20261222.md) asks. The matrix is not edited. This file can add items or tighten a row; it cannot
remove or relax anything. New entries go at the end, with their date.

Prepared by a model agent (Claude Opus 5.6) under the owner's [delegation of 2026-12-22](har-owner-delegation-20261222.md). It is
a draft like the matrix, binding only on founder adoption. It approves nothing and declares nothing; `executionAuthorization`
stays false.

## 2026-12-23

Line numbers are those of the pull request that adds this entry. These items were written after the
[evaluation of 2026-12-23](alpha-exit-evaluation-20261223.md) and change none of its results: AXM-02 and AXM-13 were already
"not met", and AXM-09 "not evaluable".

### Contradictions, added to section 4.1 (AXM-02)

48. **Milestones HAR.3 and HAR.4 (resolved the same day).** `docs/STATUS.md:76`, `docs/STATUS.md:90`, `docs/STATUS.md:302` and
    `docs/STATUS.md:303` say closed. GitHub still showed both open at 2026-12-23T09:04Z. Resolved by #2033 and #2035 and their GitHub
    operations: #37 closed at 13:53Z and #23 at 14:54Z.
49. **SPEC-079 T008.** `docs/STATUS.md:310` lists T008 as open and gives no result. `specs/079-kind-choice-tool-fix/tasks.md`
    has it ticked, with 17 of 100 prompts against a gate of 88.
50. **SPEC-066 go packet.** `docs/STATUS.md:428` says "not live (owner go packet 2026-11-30)". That date is past and no outcome
    is given.
51. **Milestone line of seven specs.** Line 3 of the `spec.md` of SPEC-050, SPEC-080 and SPEC-082 to SPEC-086 names HAR.3 or HAR.4.
    The tracking file places them in Deferred.
52. **SPEC-080 packaging.** `specs/080-harness-skill-every-host/spec.md:9` says that nothing is packaged for release.
    `scripts/build_native_plugin.py:78` puts the `harness` skill in the default build, as `docs/STATUS.md:126` says.
53. **ADR 0045 in the architecture.** `ARCHITECTURE.md:21` says that ADR 0045 is Proposed and that nothing is implemented. The ADR
    is Accepted since 2026-11-30, and SPEC-080 has code. The file is an assurance authority: an edit moves the hash that the records
    of other specs hold.
54. **Validation plans.** The status lines at the top of `validation-plan.md` in SPEC-067, SPEC-085, SPEC-086 and SPEC-092 say that
    few or no procedures have evidence. The evidence indexes of 2026-12-23 and the task records say otherwise. The SPEC-067 file falls
    under owner decision 11 of 2026-12-13.
55. **SPEC-067 risks and limits.** `specs/067-assurance-profiles/spec.md` lines 348, 349, 361 and 368 also treat T012 and T013 as open.
    This extends item 14, with the same owner decision.
56. **Activation status in the CLI.** `agent_braid/harness_cli.py:82` still awaits the SPEC-049 T007 decisions. T007 was a no-go on
    2026-11-22. The file is an input of the SPEC-080 CLI source digest.

### Validation wording, added to AXM-09

57. **SPEC-045.** `specs/045-local-forecasting-capabilities/delivery-readiness.md:27` uses the words "independently validated" for a cost
    candidate. No identified external reviewer was looked for. It counts against the threshold of 0 uses until a reading shows
    that it does not.

### Dated obligations, added to section 4.5 (AXM-13)

| Id | Date | Obligation | Decided by | Recorded state |
|---|---|---|---|---|
| O8 | 2027-04-25 | SPEC-084 T004, read the provider terms again; a check only, and no date implies permission (`parked_reviews` in `docs/development/github-tracking.json`; S084-4 in the SPEC-084 record) | an agent reads; only the owner can reopen | pending |

## 2026-12-24

Prepared by a model agent (Claude Opus 5.6). The founder's decisions below are quoted in the
[owner decisions and delegation of 2026-12-24](beta-owner-delegation-20261224.md), and that record prevails over this text. This
entry evaluates no row.

### Adoption by the founder

Decision 1 of that record adopts the matrix (SHA-256 `e4a93be4afb947764f92ff2d6bf0283402ada90466b2354a29b1276e0b1385fa`) and this
addendum for the beta, with the changes in its list of 18 decisions. The hash was computed again on 2026-12-24 and matches. From
now on it is the exit rule for the beta. The matrix and the earlier entries of this file keep the word "draft" as written at their
date.

This file still cannot relax a row. The two relaxations below, the date limit and the waiver, come from the founder's record;
this entry only points to them.

### Date limit of AXM-06 and AXM-P (decision 2)

Decision 2 replaces the date limit `2027-01-14T14:51:03Z` in AXM-06 ("Date limit") and in AXM-P (the ban on touching a path that
SPEC-065 hashes or pins). The new limit is an event:

- **The event.** A separate dated record that quotes decision 2 and says that the withdrawal of the SPEC-065 qualification takes
  effect. It is written just before the pull requests that fix pr-1049 and pr-1363 are opened.
- **State on 2026-12-24: the event has not happened.** The qualification stands, and no file that SPEC-065 hashes or pins is
  edited.
- **Order.** Both fixes merge before the beta candidate commit is fixed, and they update the limits record of SPEC-092.
- **Unchanged.** Part (a) of AXM-06 still asks for 0 open confirmed defects. The pilot is not the beta: it ships with both
  findings open and names them.

### Waiver of AXM-11 (decisions 3 and 14)

The founder waives AXM-11 for the beta. The reason in the record: no independent human observation is available before the beta,
and it is not simulated. For item 8 of AXM-V:

- **Label.** The row keeps its evaluated label, `not met` or `not evaluable`, with the note "waived by founder record
  2026-12-24". It is published as "row waived", never as "row met".
- **Prepared outcome.** "not ready under the rule; 1 row waived by the founder". It is never "ready".
- **Use by colleagues.** Real use in the pilot is reported as it is. It is not the D6 observation.
- **No other row is waived.** `independent_validation` stays `pending`, and `human_review` stays as it is.

### Features, added to section 4.4 (AXM-12)

Decision 11 adds the three new features and says what "off by default" means for them: **the main plugin installs and registers
no hook.** Parts (b) and (c) of the AXM-12 threshold, 0 automatic uploads and 0 activations without a founder line apply to them
without change. None of the three exists on 2026-12-24, so their documentation line and their test are not written.

| Id | Feature | What its test must show, on the candidate | Documentation line | Test found |
|---|---|---|---|---|
| F17 | Automatic notices, in a separate companion plugin | The main plugin has no hook on any host. The installer adds the companion only with an explicit option, and no update of the main plugin adds it. It starts in `warn`, one command turns it off, and it never blocks or grants a permission | none yet | partial: `tests/test_plugin_package.py:410` checks that the packaged main plugin declares and contains no hook |
| F18 | `hook-check`, a check in the main plugin | It is read-only. It answers only for a registered workspace that contains the `cwd`, and gives `{}` in any other case. The main plugin does not register it as a hook | none yet | none |
| F19 | Delivery inbox in the viewer | It only observes: it does not answer and grants nothing. Its hooks are in the companion, not in the main plugin. The text of a question is shown only if the user turns it on, and is kept only in memory | none yet | none |

Installing the companion is activating it. For that reason its documentation must say "experimental" in the place where it gives
the install option.

### Dated obligations, added to section 4.5 (AXM-13)

| Id | Date | Obligation | Decided by | Recorded state |
|---|---|---|---|---|
| O9 | 2027-02-15 | Owner's checkpoint on the future of SPEC-066 S1.5, listed under "Not decided here" in the [T406 record](../FOUNDER_DECISIONS_20261224.md) | owner only | pending |

Two obligations of the matrix changed state. O1 and O2: the owner reviewed SPEC-066 T406 on 2026-12-24 and did not renew the DP-1
`advise` go, so DP-1 is in `shadow` (same record). That record also says that a go of 2026-12-16 existed when O2 said that none
was recorded. O3 and O4: decision 2 can end the SPEC-065 qualification, and with it SPEC-048 T008-15, before
2027-01-14T14:51:03Z. If its record is never written, both lapse on that date as before.

## 2026-12-27

### Corpus of false independent answers, added to AXM-05

The corpus is `examples/analysis/false-safe-corpus.json`: 157 cases, SHA-256
`b73f85ca9ae0ca671716bed59b7768796946c1b16ab05c21091dd65e9a250db4`. The command is
`python3.13 scripts/run_false_safe_corpus.py`, and the same with `--service` for the MCP service. The threshold does not change.
The count on a candidate belongs to the record of that candidate and is not written here. A later version of the corpus only adds
cases, and gets a line of its own with its hash.

## 2026-12-29

Prepared by a model agent (Claude Opus 5.6). It evaluates no row and changes no item of section 4.1. The numbers are those of that section.

### Items that stay open because an edit would need a snapshot

Items 8, 26 and 53 are texts in `docs/adr` and `ARCHITECTURE.md`. The validator hashes those files, and 25 `specs/*/assurance.json` records in
`current` mode, all with `human_review: pending`, hold the hashes. An edit makes the 25 stale. The documented way to renew them is
`python3 scripts/validate_spec_kit.py snapshot`, which this delivery may not run, so no file of the three items was edited. What the texts should say:

- **Item 8.** `docs/adr/0045-hybrid-harness-evaluation-substrate.md:114` says that no gate has run. The gate of SPEC-084 T003 ran and passed on
  2026-12-01 (`specs/084-harbor-evaluation-substrate/evidence/t003-runtime-pinning.json`).
- **Item 26.** `docs/adr/0034-system-one-shadow-advisory-boundary.md:123-124`, `scripts/spec066_go_packet.py:30` and
  `specs/066-system-one-shadow/release-acceptance-alpha9.md:88-89` keep 2026-11-28 and 2026-11-30. `specs/066-system-one-shadow/tasks.md:461-462`
  moved them to 2026-11-30 and 2026-12-02. T406 was then reviewed on 2026-12-24, and the DP-1 `advise` go was not renewed
  ([record](../FOUNDER_DECISIONS_20261224.md)).
- **Item 53.** `ARCHITECTURE.md:21` says that ADR 0045 is Proposed and that nothing is implemented. It is Accepted since 2026-11-30, and SPEC-080
  has code.

To close them: one commit with the three edits and the renewed hashes of the 25 records, by somebody who may run the snapshot. `human_review` stays
`pending` in each record.

### Items answered here, because a record holds the hash of the file

- **Item 20.** `specs/050-braid-harness-adaptation/tasks.md:3` says that all tasks remain pending. T001 to T011 are ticked and T012 is open.
  `evidence/t012-refresh-20261222.json` and `evidence/integration/portfolio-20261222.json` hold the SHA-256 of the file, so it was not edited.
- **Item 21.** `specs/050-braid-harness-adaptation/capability-report.md` lists as pending an entry in `THIRD_PARTY.md` that exists since #1326, and
  work of SPEC-048 and SPEC-049 that is closed. The same two records hold its hash. `t012-refresh-20261222.json`, `staleStatements`, answers each of
  these lines.
- **Item 51, two of the seven.** SPEC-050 and SPEC-082 name a closed milestone in line 3 of `spec.md`. HAR.3 (#23) and HAR.4 (#37) closed on
  2026-12-23, and `github-tracking.json` places both specs in Deferred (#24), open. The first file is hashed by `t012-refresh-20261222.json`, the second by
  `specs/082-harness-task-qa-infra-controls/corpus/reviews/adjudication/adjudication.json`. The other five specs (080, 083, 084, 085, 086) have a dated
  line in the file.

### Items that are not a contradiction

- **Item 34.** The seven private commitments are placeholders. Real ones go into a new manifest version, not into this one
  (`specs/082-harness-task-qa-infra-controls/evidence/t016-freeze.json`, `privateCommitments`).
- **Item 35.** pr-1074 and pr-1084 were rejected as not expressible and never built, so they have no record (same file, `recordValidation`).
- **Item 37.** The index describes the critiques of 2026-12-14. The live files give 21 rejected and 6 accepted (same file, first entry of `errata`).
- **Item 38.** 56 hunks and 0.222 are superseded by 55 and 0.20 in `t009-ablation.json` (same file, second entry of `errata`).
- **Item 43.** The body of #1961 describes that pull request. Its record `specs/084-harbor-evaluation-substrate/evidence/t007-feasibility.json` was
  corrected on 2026-12-22, and lines 5 to 7 of the record say what was wrong and who corrected it.
- **Item 45.** #1571 is open for a task that will not be done. `specs/083-capability-regression-evals/tasks.md:80-86` says so, with the dated line of
  2026-12-23: the task is in Deferred, its issue stays open, and the box stays unticked.

### Items corrected in their file

- **Items 14 and 55.** Dated notes in `specs/067-assurance-profiles/spec.md`. The approval of 2026-11-22 is bound to commit `2b48a5d6`, not to the
  current bytes.
- **Item 54.** The last of its files, `specs/067-assurance-profiles/validation-plan.md`, has a dated line.
- **Item 44.** The result of SPEC-091 T007 was compared with the task and has each thing that it asks for. The task is ticked, with its evidence. It
  was never skipped, so it is rightly missing from the list in `evidence/converge.md`. Issue #1786 is still open.

### Item 27, a proposal

`GOVERNANCE.md` says what a release record must declare. It does not say in words that each plugin version needs a record. Proposed reading, for
the owner: a file in `docs/releases/records` is for a milestone release (M0.5 to M3 today), and a plugin pre-release has its published release and its
release notes. If the owner reads the rule the other way, each plugin version needs a record. The item stays open until the owner decides.

### Features F17 to F19, for section 4.4 (AXM-12)

The table of 2026-12-24 says "none yet" for three documentation lines and "none" for two tests. They exist now. Full names of the tests:
`tests/test_beta_defaults.py`; list with each clause: [defaults](beta-defaults-20261229.md).

| Id | Documentation line | Test |
|---|---|---|
| F17 | `docs/tooling/NATIVE_PLUGINS.md`, where the install option is: "experimental, unreleased" | `test_a_build_carries_the_companion_only_on_request` and seven more |
| F18 | `docs/tooling/COMPATIBILITY.md:111-113`: "Experimental and not covered" | `test_only_a_registered_root_that_holds_the_cwd_is_read`; `test_a_run_changes_nothing_but_the_record` |
| F19 | `docs/tooling/VIEWER.md:294`: "Experimental" | `test_the_inbox_is_wired_to_both_hook_routes_and_keeps_text_only_with_the_option` and three more |

The three tests that had not been tried with a change on purpose (F08, F13, F04) were tried on this date, and each one failed as it should
([what was run](beta-defaults-20261229.md#what-was-run)). None of this ran on a candidate, which the row needs.

### The withdrawal of the SPEC-065 qualification

The section of 2026-12-24 says that the event has not happened. It happens with the merge of the [record of 2026-12-29](spec-065-withdrawal-20261229.md). From
then on AXM-06 and AXM-P no longer wait for `2027-01-14T14:51:03Z`, as decision 2 says, and O3 and O4 of that section are answered: the qualification and the
verdict T008-15 end with that merge. No other text of a row changes.

## 2026-12-30

Written by a model agent. It evaluates no row and changes no item.

### The event of decision 2 has happened

The [record that withdraws the SPEC-065 qualification](spec-065-withdrawal-20261229.md), which quotes decision 2, was merged in #2125 at
2026-12-29T23:07:07Z (2026-12-30 at UTC+1). It is in effect from that merge. So, as the section of 2026-12-24 and the last part of the section
of 2026-12-29 say: AXM-06 and AXM-P no longer wait for `2027-01-14T14:51:03Z`, and the qualification and the verdict T008-15, obligations O3
and O4, ended with the merge. The corrections of pr-1049 and pr-1363 were merged after it (#2126). No other text of a row changes.
