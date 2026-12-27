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

The corpus is `examples/analysis/false-safe-corpus.json`: 155 cases, SHA-256
`102c2dbb6930778f41a5af97ca8291e31f6f9b44cab5174b021caa16daf9dc18`. The command is
`python3.13 scripts/run_false_safe_corpus.py`, and the same with `--service` for the MCP service. The threshold does not change.
The count on a candidate belongs to the record of that candidate and is not written here. A later version of the corpus only adds
cases, and gets a line of its own with its hash.
