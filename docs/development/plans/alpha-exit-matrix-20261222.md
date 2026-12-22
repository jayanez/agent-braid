<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Exit from research alpha: evaluation matrix (2026-12-22)

**Draft prepared by an agent; binding only on founder adoption.**

Decided by the tech lead agent under the owner's delegation of 2026-12-22.

- Models: decision, Claude Fable 5.2; independent refutation, Claude Fable 5.2 in a separate session; transcription, Claude
  Opus 5.6.
- Delegation record: [har-owner-delegation-20261222.md](har-owner-delegation-20261222.md). Its section 2 does not let the
  tech lead declare the exit from alpha, and its section 6 keeps that exit with the owner or founder.
- These are decisions of an agent. They are not an approval, a review or an answer of the owner, the founder or any person.
  The refutation is a model review, not human review.
- `executionAuthorization` stays false. This file evaluates no row, announces no verdict and changes no label, version, tag
  or release.
- Method: the second agent asked for an amendment on all 16 decisions. Its conservative text replaces the first decision
  wherever they differ. Where the owner's instruction or an approved reading settles a point, that reading applies and is
  named.
- **Addition by the transcription, not yet confirmed by the tech lead agent:** the narrowing of (b) in AXM-11. The tech
  lead agent confirms or changes it, with a dated line in the decision, before the freeze of section 1 and so before the matrix
  evaluation of wave 5; until then neither starts. The reviewer of this pull request is not the one who confirms it.
- Citations of the form `path:line` are at commit `ba7588d4`. GitHub facts were read on 2026-12-22, read-only.

## 1. Freeze

1. The merge commit of this file and its SHA-256 will be recorded in a second commit, in
   `docs/development/plans/alpha-exit-matrix-20261222-freeze.md`, before any row is evaluated. They cannot be written here,
   because writing them would change the hash. A pull request body is not a freeze anchor, because it can be edited later.
2. After the freeze this file is not edited. A threshold changes only by a dated founder record made before the affected
   evidence is produced.
3. Items found later (contradictions, features, dated obligations) go in a dated, append-only addendum,
   `docs/development/plans/alpha-exit-matrix-20261222-addendum.md`. The addendum can add items or tighten a row. It cannot
   remove or relax anything.
4. Section 6 records the state known when the thresholds were written. It is not an evaluation and no evaluation may cite it
   as one.

## 2. Meaning, verdict rule and package

### AXM-00: what the exit means

**Question.** What does "leaving research alpha" mean, which artifact does it apply to, and where is the matrix recorded?

**Decision as applied.** Exit means one thing: a release declared by the founder whose release-validation record carries
`softwareMaturity` `beta`, covering the native plugin and the Python package together as one product at one commit. The
contract versions (`0.1.0-alpha`, `0.2.0-draft`) are not promoted. `stable` is out of scope. This matrix is a draft plan file
under `docs/development/plans/`. The declaration stays with the founder.

**Reason.** The repository defines four maturity values and no criteria for any of them
(`schemas/governance/release-validation-record.schema.json:18`). `beta` is the next value after `alpha` and gives the exit a
checkable meaning. Policy, releases and public claims need founder approval (`GOVERNANCE.md:7`), so an agent can freeze a
draft and cannot adopt policy.

**Alternatives discarded.** A label change with no release record (not measurable). Exit to `stable` (no stable contract
exists, `README.md:481-482`). Separate exits for plugin, package and contracts (users install one product). An ADR now (it
needs founder acceptance).

**Risk.** The founder may mean something other than `beta`. The thresholds then stay useful and the target label changes.

**How to undo it.** Supersede this file by pull request. Nothing depends on it until the founder adopts it.

**What forces a review.** A founder record with another target, or governance text that defines maturity criteria.

**What the second agent changed.** The freeze anchor became a commit and a hash in a second commit. The state known today
moved to its own section. A fixed count of affected assurance records was removed: editing `GOVERNANCE.md`,
`ARCHITECTURE.md`, `docs/adr` or `schemas` moves the authority hashes of current-mode assurance records
(`scripts/validate_spec_kit.py:21-23`, `scripts/validate_spec_kit.py:47-48`), and the count is computed when such an edit is
proposed. It also asked the header to
say whether the delegation is recorded; the record now exists and is cited above.

### AXM-V: verdict rule

**Question.** How do the rows combine, on what evidence, and who says what?

**Decision as applied.**

1. The rule is conjunctive, with no compensation. Each row AXM-01 to AXM-13 gets exactly one of `met`, `not met` or
   `not evaluable`. `not evaluable` counts as not met. There is no partial label, weight or majority.
2. The prepared outcome is "ready for founder decision" only with 13 of 13 rows met at one candidate commit. Otherwise it is
   "not ready; the label stays research alpha", with the unmet rows listed.
3. For AXM-07, AXM-08 and AXM-09 only evidence on the candidate counts. AXM-08 and the clone check of AXM-09 are evaluable
   only after the founder has published the candidate as a pre-release tag still labelled alpha.
4. For AXM-03 and AXM-04 only runs whose freeze record predates their sessions count. A run on an earlier build counts only
   if every artifact hashed at its freeze is byte-identical in the candidate. Otherwise the row is not evaluable. Earlier
   results are history and never a pass.
5. Every row cites `path:line`, a commit or a run id.
6. These items are met only by a dated, quoted record of the person named: AXM-01 record approval, AXM-04 validity definition
   (SPEC-089 T001), AXM-02 (item 14, the files under owner decision 11, the founder's acceptance for items 8 and 26, and the
   owner's write for item 25 and the repository description), AXM-06(e), AXM-07 (a paid route), AXM-10, AXM-11(a), the
   OQ-3 answer of AXM-11(b), AXM-11(c), and the owner decisions of AXM-13.
7. The evaluator writes "prepared", never "approved", "declared" or "exited". The founder declares or declines in a dated
   record, and may decline at 13 of 13.
8. A waiver is a dated founder record that names the row and the reason. It is reported publicly as "row waived", not "row
   met". It cannot cover a requirement that the constitution or `GOVERNANCE.md` states as an obligation (the
   `independent_validation` declaration, the six release items, the ban on implying independent validation, disclosure of
   negative results) without the amendment procedure (`CONSTITUTION.md:251`, `GOVERNANCE.md:23-24`). A waived row keeps its
   evaluated label (`not met` or `not evaluable`) with the note "waived by founder record `<date>`". The prepared outcome is
   then "not ready under the rule; N rows waived by the founder", never "ready". Only the founder's own dated declaration can
   proceed on a waiver, and it names each waived row.
9. The release that the founder may declare is the candidate commit plus only the edits of the AXM-P item 5 list, the tests that
   pin those strings, and the release record and release notes. The evaluation record names both commits and shows with
   `git diff <candidate> <release>` that nothing else changed, line by line in the listed files. The evidence of AXM-03 and
   AXM-07 to AXM-09 is reported as obtained on the candidate, before the label edits. Any other difference makes those rows not
   evaluable for that release.

**Reason.** Each row guards a different harm (false safety, false claims, no way back, no confirmed capability), so a strong
row cannot pay for a weak one. Counting missing evidence as not met is the position of
`docs/adr/0045-hybrid-harness-evaluation-substrate.md:68-69` for its own gates.

**Alternatives discarded.** A weighted score or "at least N of 13" (trades safety for convenience). Core and optional rows
(no governance basis for the split). A declaration by the agent when all rows are met (outside the delegation). Evaluation on
evidence already in the repository (invites thresholds set to what passes, and mixes builds).

**Risk.** Thirteen conjunctive rows may not be met in this cycle. "Not ready" is then the honest result, not a failure of the
rule.

**How to undo it.** Supersede the draft before adoption. After adoption only a founder record changes it.

**What forces a review.** A founder record with another combination rule, or maturity criteria in governance or an ADR.

**What the second agent changed.** The first text required candidate-build evidence for AXM-03 although T023 runs before the
candidate exists; item 4 replaces it. Items 3 and 6 were completed and item 8 was bounded. It also listed owner yes lines for
AXM-03; reading 2 of the delegation record replaces those lines for SPEC-080 T021 and T023 only.

**What the pull request review changed.** Item 8 now says what the outcome is with a waived row, and item 9 says how evidence on
the candidate carries to the release that has the label edits.

### AXM-P: exit package

**Question.** What does the package contain while nothing is published, and what must it not touch?

**Decision as applied.** The package is labelled "prepared, not declared" and lives under `docs/development/plans/`. It
contains:

1. this matrix, its freeze record and any addendum, with their SHA-256;
2. one evaluation record with 13 rows, written after the freeze. AXM-08 and the clone check of AXM-09 read "not evaluable: no
   published candidate tag" until such a tag exists, and the record says that publishing a candidate pre-release is a
   separate founder decision;
3. a draft release-validation record with `softwareMaturity` `beta` and `independent_validation` `pending`, whose file name
   contains `DRAFT-not-declared`, kept outside `docs/releases/records`. The package states the read-only call used to check
   it: `validate_record()` from `scripts/validate_release_records.py`, because the script's own run covers only
   `docs/releases/records` (`scripts/validate_release_records.py:13`);
4. the draft compatibility statement (AXM-10) and the whole-product security review record (AXM-06);
5. an edit list, not applied, of the maturity and version labels:

   | Location | Label today |
   |---|---|
   | `README.md:14` | maturity badge and its alternative text |
   | `README.md:481-482` | contract and package versions |
   | `pyproject.toml:7`, `pyproject.toml:14` | package version and classifier |
   | `agent_braid/__init__.py:4`, `scripts/verify_installed_tooling_v2.py:27` | package version |
   | `scripts/build_native_plugin.py:27` | plugin version |
   | `docs/STATUS.md:235` | "Research alpha." |
   | `docs/STATUS.md:25-26` | plugin and package versions |
   | `docs/tooling/PLUGIN_PACKAGE_README.md:11` | "research-alpha engineering package" |
   | `SECURITY.md:5` | production readiness not established |
   | `docs/tooling/README.md:6`, `docs/tooling/README.md:72` | "experimental source candidate", "experimental candidate" |
   | `ARCHITECTURE.md:3-5`, `ARCHITECTURE.md:19` | experimental wording; no "research alpha" line was found |
   | GitHub repository description | "Experimental MCP/skills tooling", "remain gated" |

6. the side effects of each edit, without a fixed count, computed when the edit is proposed. Whether historical evidence
   binds `README.md`, `pyproject.toml` or `docs/tooling/NATIVE_PLUGINS.md` by hash, and whether that is enforced, is checked
   first;
7. a founder decision sheet with three options: declare, decline, or "not ready: keep research alpha" with the unmet rows. It
   recommends the third whenever any row is not met;
8. a statement of what was not checked.

The package must not change a badge, classifier, version, published `softwareMaturity` value, tag, GitHub release or
repository description; edit `GOVERNANCE.md`, `ARCHITECTURE.md`, `docs/adr` or `schemas`; touch a path hashed or pinned by
SPEC-065 before 2027-01-14T14:51:03Z; contain private corpus content, secrets, account names or e-mail addresses; set
`executionAuthorization` true; or present a model review or a simulated observation as human. The JSON value
`"softwareMaturity": "beta"` appears in exactly one JSON file, the draft record; of the other files, only this matrix and the
evaluation record may name it, in prose. A screen for private content, secrets, account
names and e-mail addresses is run, and its command and result are recorded, before the pull request opens.

Publishing alpha.10 is a separate act with its own rule (reading 3 of the delegation record and the [SPEC-080 delegated
decisions](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md)). It is not part of this
package and alpha.10 stays `softwareMaturity` `alpha`.

**Reason.** The instruction is to prepare, not to declare. An unapplied edit list keeps every public claim unchanged until
the founder decides (`GOVERNANCE.md:7`, `GOVERNANCE.md:54-55`).

**Alternatives discarded.** A pull request ready to flip the labels (one click from a declaration). A package outside the
repository (loses the dated, hashed record). Folding the exit into alpha.10 (it has another rule).

**Risk.** The repository is public, so a merged package is visible. The file name, the label and the absence of any label
change keep it from being a public claim.

**How to undo it.** Revert the documentation pull request.

**What forces a review.** The founder asks to keep the package off the public repository, or adopts criteria elsewhere.

**What the second agent changed.** The draft label moved into the file name, the validation call is named, the two rows that
need a published tag say so, the unverified hash count was dropped, and the third decision option was added.

## 3. Rows

"HAR" means milestones HAR.3 (#23) and HAR.4 (#37). "Agent" means that an agent can prepare or produce the evidence; it never
means that an agent can declare the row for the founder.

| Row | Subject | Threshold in short | Who can satisfy it | Covered by |
|---|---|---|---|---|
| AXM-01 | Release record | 6 of 6 items, 0 validator failures | agent drafts, founder approves | no open milestone |
| AXM-02 | Honest public state | 0 open contradictions, audit green | agent; owner for two GitHub texts and for items under decision 11 | partly HAR; rest BL.6, Host parity, M4.9, S1.5, VIS.1 |
| AXM-03 | One confirmed preregistered target | at least 1 capability, its own target | agent for T023 only; the run at the candidate needs a new owner authorization | HAR.3 (SPEC-080) for T023 only; the run at the candidate is covered by no milestone |
| AXM-04 | Request validity per host | SPEC-069 D4 and D9, every supported host | owner definition, then agent | Host parity #39 (SPEC-089) |
| AXM-05 | False-safe answers | 0 on the frozen corpus | agent | no open milestone |
| AXM-06 | Security | 0 open confirmed defects in packaged files, 1 review | agent, founder accepts | not HAR |
| AXM-07 | Platform support | claimed cells equal observed cells | agent; Linux needs a real machine | not HAR; Host parity #39 adjacent |
| AXM-08 | Update and rollback | 3 of 3 hosts, both directions, 0 loss | agent, after a founder publication | none |
| AXM-09 | Reproduction and validation status | 2 of 2 builds, 1 clone, truthful status | agent, after a founder publication | none |
| AXM-10 | Compatibility commitment | founder-approved statement, 0 failures | founder | Deferred #24 (SPEC-060 T011 only) |
| AXM-11 | Human evidence | 1 observation, portfolio review | a person and the founder | HAR.3 (SPEC-050 T012) |
| AXM-12 | Safe defaults | 100 % of the frozen feature list | agent | partly HAR |
| AXM-13 | Programme state | 0 tasks without outcome, 0 overdue dates | agent; owner for dated decisions | HAR; S1.5 and Deferred for dates |

### AXM-01: release record

**Question.** What record must the exit candidate carry?

- **Criterion.** The candidate has a draft release-validation record that validates and states the six items that
  `GOVERNANCE.md` requires.
- **Threshold.** 1 record, kept outside `docs/releases/records` and marked draft, for which `validate_record()` returns no
  failure. `scientificOrBenchmarkClaims` is true. `independent_validation.status` is `pending` or `completed`;
  `not_applicable` is barred (`GOVERNANCE.md:53-54`). 6 of 6 items (`GOVERNANCE.md:41-46`) each map to a named `limits` entry
  or a named section of a file listed in `internalEvidence`. An item without such a place is "not present".
- **Evidence.** The JSON, the exact call and its output at the candidate commit, and a table from item to place. The exit
  code of the script is not evidence for the draft, because it reads only `docs/releases/records`.
- **Who can satisfy it.** An agent drafts. The founder approves; the record enters `docs/releases/records` only by the
  founder's release decision. Before that the row is at most "prepared: met" for the draft.
- **Coverage.** No open milestone.
- **Why this threshold.** It copies the governance rule and adds no judgement. The schema is closed
  (`schemas/governance/release-validation-record.schema.json:6`), so the six items need named places.
- **Alternatives discarded.** Per-spec release acceptance files as the record (they do not declare `independent_validation`).
  `not_applicable` (barred).
- **Risk.** Items spread over linked files can drift; the mapping table names each place. **Undo.** Delete the draft.
  **Review if** the founder changes the release rules or the record contract.
- **What the second agent changed.** The check is the function call, not the script's exit code, and each item needs a named
  place.

### AXM-02: honest public state

**Question.** How consistent must status text and tracking be?

- **Criterion.** Every public status surface agrees with the repository evidence and with GitHub, and negative results are
  disclosed.
- **Threshold.** 0 open items in the frozen list of section 4.1 and in the addendum. The push-triggered "Audit Spec Kit
  GitHub tracking" workflow passes on the candidate commit with `operations: []`. Every result of section 4.3 appears in
  `docs/STATUS.md` with its figure.
- **Evidence.** The audit run id, the output of `scripts/validate_repository.py`, and one line per item: the resolving
  commit, or "not a contradiction" with a citation.
- **Who can satisfy it.** An agent, by reviewed pull requests and guarded tracking updates. The body of the alpha.9 GitHub
  release and the repository description stay with the owner. Item 14, and any item whose fix edits a file of SPEC-048,
  SPEC-050, SPEC-065 or SPEC-067 covered by owner decision 11 of 2026-12-13
  (`docs/development/plans/har-owner-packet-20261213.md:61`, section 7), is resolved only after a separate dated owner
  decision. Until then the item is open and the row is not met. Items 8 and 26 are resolved only by an edit under `docs/adr`. No
  pull request of the HAR closure plan makes one; such an edit needs the founder's acceptance and a recomputation of the
  affected assurance authority hashes. Until then both items are open and the row is not met.
- **Coverage.** HAR for its own rows. The rest belongs to BL.6 #40, Host parity #39, M4.9 #38, S1.5 #26 and VIS.1 #25.
- **Why this threshold.** `GOVERNANCE.md:28-35` requires disclosure of failed experiments and prompt correction of material
  errors. Any number above zero would accept a known false statement.
- **Alternatives discarded.** A tolerance of a few stale lines. A limit to HAR rows (the label covers the whole project).
- **Risk.** The list can miss contradictions; it is a minimum and the addendum adds to it. **Undo.** Documentation changes
  revert; tracking is reapplied from the earlier map. **Review if** the tracking tool or the audit workflow is replaced.
- **What the second agent changed.** Late findings go to the addendum, not to the frozen list. No count of pending operations
  is written here, because two counts in circulation were never reconciled.

### AXM-03: one confirmed preregistered capability target

**Question.** What positive result is required?

- **Criterion.** At least one user-facing capability advertised in `README.md` has met its own target, fixed before the data,
  on an unspent held-out set, on every host listed as supported.
- **Threshold.** At least 1 capability, with the target taken unchanged from its spec. For SPEC-080 T023 that is OD-3 per
  host: at least 8 of 10 prompts valid at the first attempt and 10 of 10 within one retry
  (`specs/080-harness-skill-every-host/spec.md:255-260`, `specs/080-harness-skill-every-host/spec.md:288-290`), on all three
  hosts (OD-6, `specs/080-harness-skill-every-host/spec.md:298-299`). A result on a development set or a spent set never
  counts.
- **Evidence.** The freeze record with hashes, the run files, the verdict record, and proof that every artifact hashed at the
  T022 freeze is byte-identical in the candidate. Without that identity the row is not evaluable, and a new preregistered run
  on a new set is needed.
- **Who can satisfy it.** Nobody under this delegation. An agent runs T021 and T023 under the checkable conditions that replace
  the per-batch yes lines (reading 2), but that result cannot meet this row (see Coverage). The run at the candidate needs a
  new owner authorization. Caps for T021 and T023: 120 OpenCode, 60 Claude Code and 60 Codex development sessions, and at most EUR
  10 of Codex spend for T021 and T023 together, with the T023 need reserved before T021 starts (section 3 of the delegation
  record).
- **Coverage.** HAR.3, SPEC-080 T019 to T023, for the measurement only. AXM-06(a) puts two inputs of the CLI source digest into
  every candidate, so a T023 result cannot meet the byte-identity rule of this row. The row needs a new preregistered run on a
  new set at the candidate, which no open milestone covers and the delegation does not authorize. SPEC-089 (Host parity #39)
  has no measurement design.
- **Why this threshold.** The number is the spec's own and was fixed before the data, so it is not set from what passes. One
  capability is the minimum at which the label rests on a confirmed result.
- **How a pass is worded.** With the spec's limit, a descriptive result on one model per host and one machine
  (`specs/080-harness-skill-every-host/spec.md:271-275`). It is never worded as utility, speedup or value on real workloads.
  Article 19 measures success by correctness, conflicts prevented and safe parallelism recovered (`CONSTITUTION.md:199`). No
  such measure has a positive confirmatory result in this repository today, and the exit documentation says so.
- **Stops.** A miss is negative and is not rerun on the same set. If T021 exhausts its iterations or sessions on scored
  results, SPEC-080 T012 is recorded "not shipped" from the T021 stop record. If money or a provider limit stops it, that is
  not a result (reading 5); neither is a stop for an instrument fault, a defect or a launcher refusal, or a cap reached after a
  declared limit voided or left incomplete a batch (S080-D7). A stop leaves the tasks concerned unticked and moves nothing; if
  any task is unticked, the whole
  spec moves to Deferred in the HAR.3 closing pull request (S080-D7 and S080-D8 in the SPEC-080 delegated decisions). In every
  such case this row has no evidence from SPEC-080.
- **Alternatives discarded.** No such row (a product with only negative results is not a beta). Parallel speedup as the
  requirement (SPEC-021 G4 is a recorded NO-GO and governance does not require it). The SPEC-079 share of valid calls among
  calls made (it depends on invocation and was not a preregistered target).
- **Risk.** T023 can miss; that is a reportable outcome. **Undo.** None for a criterion. **Review if** the founder approves a
  confirmatory measurement of another capability with its own preregistered target.
- **What the second agent changed.** The title no longer says "demonstrated utility", the byte-identity rule and the wording
  limit were added, and the T023 reserve entered the caps. It also required typed owner yes lines; reading 2 replaces them.

### AXM-04: first-request validity of `analyze-work` per host

**Question.** What must the validity of `analyze-work` requests show?

- **Criterion.** First-request validity of `analyze-work` on each supported host, on the candidate build or on an earlier build
  admitted by item 4 of AXM-V.
- **Threshold.** Proposed, to be confirmed by the owner in SPEC-089 T001 before any data: SPEC-069 D4, quoted from
  `specs/069-aim-request-authoring/spec.md:103-105`,

  > Per host, over a fixed set of N = 10 prompts in a disposable profile: 10/10 valid requests with at most one
  > refusal-guided retry, and at least 8/10 valid at the first attempt

  together with D9 (three repetitions per prompt, a held-out set frozen first, pinned models, confidence intervals;
  `specs/069-aim-request-authoring/spec.md:133-137`) and the scoring rules of
  `specs/069-aim-request-authoring/spec.md:370-382`. The set is new and unspent, 10 prompts per host, the threshold is met on
  every supported host, and no held-out case fails on all hosts.
- **Evidence.** The owner's T001 record, the hash of the frozen set, one run file per host and the verdict.
- **Who can satisfy it.** The owner records T001 (OD-A to OD-E). An agent then runs under the owner's recorded authorization.
  Until T001 exists the row is not evaluable.
- **Coverage.** Not HAR. Host parity #39 (SPEC-089); issue #1700 is in Deferred #24.
- **Why this threshold.** It is the owner's own decision of 2026-11-05 (`specs/069-aim-request-authoring/spec.md:86-87`), not
  a number derived from current results. `analyze-work` is the central tool, so a known miss on a supported host would
  mislead users.
- **If SPEC-089 closes as out of scope.** The row stays not met unless the hosts concerned leave the supported list (AXM-07).
  No run is made under SPEC-069; its set is spent.
- **Alternatives discarded.** The alpha.8 held-out set (spent). The SPEC-079 v4 result (it measures invocation). Exempting a
  host here instead of removing it from the supported list.
- **Risk.** The row waits on an owner decision with no date. **Undo.** None for a criterion. **Review if** T001 records
  another validity definition before data.
- **What the second agent changed.** D9 was added, the threshold became a proposal that the owner confirms, and the path
  "under SPEC-069" was removed.

### AXM-05: false-safe answers

**Question.** What must hold for unsound "safe" answers?

- **Criterion.** The analyzer never reports a pair as `independent-candidate` when the frozen conformance and counterexample
  corpus says that it conflicts, is ordered or is unknown.
- **Threshold.** 0 false-safe classifications on the whole frozen corpus at the candidate commit. The count, the corpus hash
  and the list of known unsound or incomplete analyses are written in the draft record (AXM-01). A non-empty list is
  disclosed and never counted as zero.
- **Corpus and command.** **Not evaluable until built.** No single command and corpus give this count today. Two partial ones
  exist:

  | Command | Corpus | Scenarios | SHA-256 of the corpus file |
  |---|---|---|---|
  | `python3 scripts/run_software_benchmark.py` | `examples/analysis/software-benchmark.json` (`software-m1-v2`) | 9 |
  `206be3534e27f6cbdccaf4c8de146ba3c26e26ab877aa369541134fbf7535167` |
  | `python3 scripts/run_git_benchmark.py` | `examples/analysis/git-benchmark.json` (`git-m1-v2`) | 6 |
  `89abd151feb34f7c93912b361bcd869932ba32157b90942af786f9cf0d7831e9` |

  Both print a field `falseSafeCount`. The software command raises an error on any mismatch
  (`scripts/run_software_benchmark.py:72-73`), so it can never print a count above zero; a false-safe case ends as a failed
  run. Neither covers counterexamples, and `research/counterexamples` holds only a `README.md`. The row becomes evaluable
  when one manifest and one command exist that cover at least these 15 scenarios and a set of counterexample cases, report a
  non-zero count instead of stopping, and are frozen by path and SHA-256 in the addendum before the first run on the
  candidate.
- **Evidence.** The manifest hash, the command output on the candidate and the known-unsound list.
- **Who can satisfy it.** An agent.
- **Coverage.** No open milestone. The command and manifest are new work.
- **Why this threshold.** A false "safe" is the worst harm to a user, because it invites concurrent edits that damage work.
  Article 4 asks for verification (`CONSTITUTION.md:35-39`) and the strategy prefers unknown to unsupported safety
  (`docs/strategy/OPEN_TOOLING_STRATEGY.md:57-58`). Zero is the only defensible value on a known corpus. The record states
  that zero on a finite corpus does not show soundness outside it.
- **Alternatives discarded.** A small tolerated rate. A proof of soundness (Article 4 asks for scope and limits).
- **Risk.** A thin corpus makes zero easy; the minimum above and the counterexample cases limit that. **Undo.** None for a
  criterion. **Review if** the corpus grows; the threshold stays 0.
- **What the second agent changed.** "CI is green" is no longer evidence. The corpus and the command must be named and frozen
  first.

### AXM-06: security

**Question.** What security state is required?

- **Criterion.** No known open security defect in shipped code, and one security review of the whole product on the
  candidate.
- **Threshold.**
  - (a) 0 open confirmed security-relevant defects in any file packaged in the plugin or the Python distribution, with no
    exception for laboratory code that ships. The findings pr-1049 and pr-1363 are in packaged files,
    `agent_braid/harness_containment_macos.py` and `agent_braid/harness_host_claude.py`
    (`docs/development/plans/har-065-requal-packet-20261222.md:85-86`, `pyproject.toml:28`), so they are fixed in the
    candidate. If a finding is judged not security-relevant, the triage table says so with the reason and the reviewer.
  - (b) Confirmed defects in code that is not packaged are fixed or listed in the security section of the record.
  - (c) 0 open Dependabot alerts, 0 open code-scanning alerts and a green CodeQL run on the candidate.
  - (d) 1 whole-product review record against the threat model of `SECURITY.md:24-38` at the candidate commit, every finding
    triaged and every confirmed high finding fixed. It is labelled "model review" if a model did it.
  - (e) Founder acceptance of that review as a dated, quoted line.
- **Date limit.** The two fixes touch files hashed by SPEC-065. They merge only after 2027-01-14T14:51:03Z, under normal
  review, and no commit touches a hashed path before then
  (`docs/development/plans/har-065-requal-packet-20261222.md:105-107`). No candidate is evaluated before they are merged. A
  package prepared earlier names no candidate, and its rows read `not evaluable`.
- **Evidence.** The review record with commit and triage table, alert counts with their date, the CodeQL run id and the fix
  commits.
- **Who can satisfy it.** An agent for (a) to (d). The founder for (e).
- **Coverage.** Not HAR. The two fixes sit in the SPEC-065 re-qualification packet.
- **Why this threshold.** `SECURITY.md:5` says that production readiness is not established. A higher label brings more
  users, so known defects in what they install are closed first. An external audit is not required, because
  `GOVERNANCE.md:51-52` lets a release proceed with independent validation pending.
- **Alternatives discarded.** An external audit (cost, and not required). Fixing both findings now (it changes hashed files
  while the issuance is in force). Counting earlier partial reviews as the whole-product review.
- **Risk.** A model review can miss what a human auditor would find; the record says so. **Undo.** Fixes are ordinary
  revertible pull requests. **Review if** a high finding appears or the founder commissions an audit.
- **What the second agent changed.** The first text let both findings wait for a re-qualification without a date. They are
  now a condition of the candidate.

### AXM-07: platform support

**Question.** What must be observed per host and operating system?

- **Criterion.** Every (host, system and architecture) cell that the exit documentation lists as supported was observed
  natively on the candidate build.
- **Threshold.** Claimed cells equal observed cells, 100 %. The minimum claim is Claude Code, Codex and OpenCode on macOS
  arm64, 3 cells. Each cell records the install from the candidate, a passing `plugin doctor`, the model route, and one
  model-driven session in which the first `analyze-work` request and its outcome are recorded verbatim as valid or refused.
  The session needs at least one valid envelope. A refused first request is disclosed and is not rewritten as a pass;
  first-request validity is judged in AXM-04. Every other platform is listed as "fallback install, not observed" or "not
  supported".
- **Evidence.** One acceptance record per cell with versions and commit.
- **Who can satisfy it.** An agent on macOS arm64, on subscription routes. A route that costs money (OpenRouter, metered
  Codex) needs its own dated owner yes and is outside the EUR 10 of SPEC-080. If no subscription route exists for a host, its
  cell is not observed and the host is not listed. Linux needs a native run on a real machine, not an emulated one.
- **Coverage.** Not HAR. Host parity #39 and M4.9 #38 are adjacent; Pi and ThinkRail stay unlisted.
- **Why this threshold.** "Claim equals observation" sets no arbitrary number and cannot be tuned. The only way to pass an
  unobserved cell is to stop claiming it.
- **Alternatives discarded.** Native Linux as a condition of the exit (no rule demands a given platform). The emulated
  alpha.2 run as evidence (old and emulated).
- **Risk.** The beta may ship for macOS arm64 only; that is disclosed. If fewer than 3 cells can be observed, the minimum
  claim is not met. **Undo.** None for a criterion. **Review if** a host or platform joins the supported list before the
  verdict.
- **What the second agent changed.** The row says which request counts and requires the model route, because the last smoke
  test reached OpenCode through a paid route.

### AXM-08: update and rollback

**Question.** What must be executed?

- **Criterion.** On each supported host, an executed update from the previous published release to the candidate and an
  executed rollback, with registry, registered workspaces, results and telemetry consent preserved.
- **Threshold.** 3 of 3 minimum hosts, both directions, 0 data loss, on published tags. The documented rollback target in
  `docs/STATUS.md` and `docs/tooling/NATIVE_PLUGINS.md` names one release only. A fixture, a local marketplace or an install
  from build output never satisfies the row.
- **When it can be evaluated.** Only after the founder publishes the candidate as a pre-release tag whose record and labels
  still say alpha. Until then it is not evaluable. That publication is not part of the package.
- **Evidence.** Six observation records with versions before and after, `plugin doctor` output and a comparison of the
  registry.
- **Who can satisfy it.** An agent, in an isolated home. The owner's live install changes only with the owner's yes.
- **Coverage.** None.
- **Why this threshold.** A user must be able to go back. A rollback that is documented and never executed is an untested
  claim, and host behaviour differs (`docs/tooling/NATIVE_PLUGINS.md:383-391`), so one host does not stand for three.
- **Alternatives discarded.** The fixture test alone (`tests/test_plugin_update_rollback.py`; it does not exercise host
  marketplaces). One host only.
- **Risk.** Someone may later offer a local marketplace as a substitute; the threshold excludes it. **Undo.** Reinstall the
  candidate. **Review if** a host changes its update mechanism.
- **What the second agent changed.** The row states when it can be evaluated, because it needs a tag that the package may not
  create.

### AXM-09: reproduction and validation status

**Question.** What reproduction and validation status is required?

- **Criterion.** The candidate can be reproduced from the public tag and its validation status is stated truthfully.
- **Threshold.** 2 of 2 clean builds at different paths byte-identical. 1 fresh public clone of the published candidate tag
  equal to the build, the root `README.md` excepted. The `reproductionProtocol` of the draft record points to a runnable
  protocol for the candidate, added as a new dated section or file; the `v0.1.0-alpha.1` step of
  `docs/releases/EXTERNAL_REPRODUCTION.md:8-9` stays unchanged. The protocol runs in a fresh clone and every exit status is
  recorded, failures included. `independent_validation` is `pending` unless an identified external reviewer and immutable
  evidence exist. 0 uses of the prohibited phrases (`scripts/validate_release_records.py:16-20`) or equivalent wording
  outside policy text.
- **When it can be evaluated.** The clone check only after the founder publishes the candidate as a pre-release tag still
  labelled alpha.
- **Evidence.** Both build hashes, the comparison output, the protocol run and the text search.
- **Who can satisfy it.** An agent. `completed` can come only from an external person. An external reproduction is not
  required.
- **Coverage.** None.
- **Why this threshold.** `GOVERNANCE.md:51-52` says that a pending reproduction does not block a release and blocks any
  claim of independent validation. `docs/releases/VALIDATION_POLICY.md:20-31` asks a pending record to link a runnable
  protocol. The row copies those rules.
- **Alternatives discarded.** A completed external reproduction (governance says that it does not block). Retargeting the
  alpha.1 guide (it would erase the entry point of the preview).
- **Risk.** Identical bytes say nothing about scientific validity; the record keeps that sentence. **Undo.** Revert the
  protocol change. **Review if** an external person reproduces the candidate.
- **What the second agent changed.** The candidate gets its own protocol, exit statuses are recorded and not required to be
  zero, and the clone check waits for a tag.

### AXM-10: compatibility commitment

**Question.** What must a beta promise about interfaces?

- **Criterion.** A written, founder-approved compatibility statement for the surfaces that users script against, backed by
  tests.
- **Threshold.** (a) It lists the supported versions of the MCP tool ids, the `analyze-work` request contract, the registry
  format and the CLI command set. (b) It gives a deprecation notice period, which is a founder decision; the draft proposes
  no less than 180 days, the SPEC-060 precedent (`specs/060-portable-prompt-names/spec.md:346`), and at least one published
  release, whichever is longer. (c) Contract tests accept every request version named, at least everything that
  `docs/adr/0038-analyze-work-request-contract.md:70-72` keeps accepted since alpha.7, with 0 failures. (d) Every breaking
  change between the previous release and the candidate has a migration note. (e) The SPEC-060 alias decision due on
  2027-04-25 is recorded or carried in the statement. The contracts may keep their `-alpha` and `-draft` strings.
- **Evidence.** The statement, a dated founder line that includes the period, the test output and the migration notes.
- **Who can satisfy it.** The founder. An agent drafts and sets no figure. The statement is not cited publicly before
  approval.
- **Coverage.** Deferred #24 holds SPEC-060 T011 (#771). Nothing else.
- **Why this threshold.** Public API changes need a migration note and a statement of versioning impact (`GOVERNANCE.md:20`).
  A beta sits between no promise and semantic versioning (`GOVERNANCE.md:57`). The proposed period is a recorded precedent,
  not a new number.
- **Alternatives discarded.** Semantic versioning now (that is the stable gate). No row (a beta without a promise looks like
  an alpha). "One published release" as the only floor (alpha.8 and alpha.9 were three days apart).
- **Risk.** 180 days binds a small project for a long time; the founder may choose otherwise. **Undo.** The founder withdraws
  the statement by record. **Review if** a contract reaches a first stable version or ADR 0038 is superseded.
- **What the second agent changed.** The notice period became a founder decision with a longer proposed floor.

### AXM-11: human evidence

**Question.** What human observation and review is required?

- **Criterion.** At least one real person used the shipped product under observation, and the founder reviewed the harness
  portfolio.
- **Threshold.**
  - (a) 1 completed D6 usability observation. D6 was set on 2026-11-13
    (`specs/050-braid-harness-adaptation/owner-decisions-20261113.md:21`) and rescheduled on 2026-11-23 to follow alpha.10
    with the SPEC-080 `harness` skill, about 20 to 30 guided minutes (`specs/050-braid-harness-adaptation/tasks.md:44`,
    `docs/development/plans/har-owner-packet-20261213.md:725-732`). Every guided task is marked completed or not completed.
    Proposed by the agent, binding only on founder adoption: 0 open findings of the class "the person could not complete the
    task and no workaround is documented".
  - (b) 1 independent model review of the SPEC-050 delta at a fixed commit, labelled model review, with every finding
    triaged, and the founder's recorded answer to OQ-3 on whether the reviews obtained meet D5
    (`specs/050-braid-harness-adaptation/spec.md:120`).
  - (c) Human review and founder approval of the portfolio, recorded (OQ-4,
    `specs/050-braid-harness-adaptation/spec.md:121`).
- **Evidence.** A dated D6 record that names the release and gives the roles of participant and observer without personal
  data, the review file, and the quoted approval line. If the founder is the participant, the record says so.
- **Who can satisfy it.** (a) and (c) only a person and the founder. For (b) an agent may run a Codex or Claude Code model at
  a fixed commit, as the owner allowed on 2026-11-26 (`specs/050-braid-harness-adaptation/spec.md:112`), but only on a host
  outside the laboratory machine. The agent has none, so the review is not obtained until the owner supplies a host or the
  founder records another reading (S050-O5 in the [SPEC-050 delegated
  decisions](../../../specs/050-braid-harness-adaptation/evidence/delegated-decisions-20261222.md)). The Luna review
  stays with the owner (section 6 of the delegation record). A simulated observation or a model review never satisfies (a) or
  (c).
- **Coverage.** HAR.3, SPEC-050 T012 (#653).
- **Why this threshold.** One observation is what the owner fixed. The finding rule is tied to harm to the user and not to a
  satisfaction score that could be tuned. One observation is reported as one observation, never as evidence of usability in
  general.
- **If the harness skill does not ship.** (a) is not evaluable and the row is not met.
- **Alternatives discarded.** The three-case Loom comparison (another product, not D6). An agent playing the observer (barred
  by the delegation). N of 5 external users (no such group exists).
- **Risk.** The row depends on T023 and on the alpha.10 publication, which also needs SPEC-079 T009 and T010, owner acts (gate
  P-079, S080-D6 item 2). That gate cannot hold under the delegation, so a pass publishes nothing and leaves (a) not
  evaluable. **Undo.** None for a criterion.
  **Review if** the
  founder records another D6 definition.
- **What the second agent changed.** Both D6 records are cited, the finding rule is marked as proposed, and roles are
  disclosed. The transcription narrowed (b), because section 6 of the delegation record leaves the Luna review with the
  owner.

### AXM-12: safe defaults

**Question.** How must unproven features be contained?

- **Criterion.** Every feature whose confirmatory evidence is negative, inconclusive or absent is off by default or
  read-only, is labelled experimental in its user documentation, and grants no execution authority.
- **Threshold.** 100 % of the features of section 4.4 and the addendum have (a) a test, passing on the candidate, that
  asserts the default is off or read-only; (b) the word "experimental" or an equivalent bounded label in their documentation;
  (c) `executionAuthorization` false and `automaticPromotion` false wherever those fields exist. 0 automatic uploads. 0
  promotions or activations recorded without a founder line.
- **Evidence.** One named test per feature with its output, the documentation line, and a search for both fields.
- **Who can satisfy it.** An agent. A feature leaves the list only by a dated founder record and, for the harness, the ADR
  that D7 requires (`specs/050-braid-harness-adaptation/owner-decisions-20261113.md:22`).
- **Coverage.** Partly HAR.
- **Why this threshold.** Analysis and execution are separate products (`CONSTITUTION.md:201-203`). With negative results on
  record, unproven features can ship under a higher label only if they are off and labelled. A share below 100 % would leave
  one of them on without a reason.
- **Alternatives discarded.** Removing the features (not needed for safety if off and labelled). Documentation without tests
  (a default can change without notice).
- **Risk.** The list can omit a feature; the addendum adds it under the same conditions. **Undo.** None for a criterion.
  **Review if** a feature meets a preregistered target and the founder promotes it.
- **What the second agent changed.** The harness views and skill stay experimental under D7 whatever T023 gives. A pass lets
  the skill ship under OD-6; it does not remove the label.

### AXM-13: programme state

**Question.** What must be closed or dispositioned in HAR and at dated obligations?

- **Criterion.** The harness milestones end with evidence, and no dated obligation is overdue.
- **Threshold.**
  - (a) Every task of HAR.3 (#23) and HAR.4 (#37) ends as done, negative, inconclusive, blocked or moved, with an evidence
    path. Both milestones show 0 open issues, or are closed in `docs/development/github-tracking.json` with a clean audit.
    Closing is never recorded as approval.
  - (b) 0 dated obligations of section 4.5 and the addendum in the past without a recorded decision at verdict time.
  - (c) The other open milestones (VIS.1 #25, S1.5 #26, BL.3 #32, BL.2c #36, M4.9 #38, Host parity #39, BL.6 #40, Deferred
    #24) do not need to close. Each has a current and truthful row in `docs/STATUS.md`.
  - (d) SPEC-083 T008 stays not done and SPEC-077 stays closed. The SPEC-084 T007 record is corrected by a dated correction
    entry, not edited silently.
- **Evidence.** Milestone counts with their date, the disposition table and the dated decision records.
- **Who can satisfy it.** An agent for (a), (c) and (d) under the delegation. Owner-only decisions are recorded only by the
  owner; an agent writes "pending" and never a default outcome.
- **Coverage.** HAR for (a) and (d). S1.5 and Deferred for (b).
- **Why this threshold.** The delegation asks for a named outcome with evidence for each task and says that closing is not
  approving. An overdue mandatory review at the moment of a public maturity claim is a governance defect. Independent tracks
  do not gate the core, so they need truthful rows and not closure.
- **Alternatives discarded.** Closing every open milestone (ties the exit to unrelated work). Ignoring dates.
- **Risk.** A milestone can reach 0 open issues by moving them; the disposition table with paths guards against that.
  **Undo.** Tracking changes are reversible. **Review if** the founder moves scope or changes a date by record.
- **What the second agent changed.** (b) became a list from a stated search, taken as a minimum, instead of three named
  dates.

## 4. Frozen lists

Each list is a minimum. The addendum can add to it.

### 4.1 Contradictions for AXM-02

Each item was checked at `ba7588d4` or on GitHub on 2026-12-22. Abbreviations: "STATUS" is `docs/STATUS.md`, "TRACK" is
`docs/development/github-tracking.json`, "SMI" is `docs/development/SPEC_MILESTONE_INDEX.md`. A path that starts with a spec
number is under `specs/`.

1. **Tracking audit.** STATUS:38-39 says that the audit reports `operations: []`. The push run 51057666396 on `ba7588d4`
   failed, as did 51055018664 on `3584d764` and the scheduled run 50863263183 on `a482cc1d`.
2. **Milestone table, open/closed.** The STATUS figure comes first and the GitHub figure second. HAR.3 STATUS:67 13/30, 8/35.
   Deferred STATUS:68 58/34,
   61/34. S1.5 STATUS:70 31/27, 32/27. BL.2c STATUS:80 4/9, 3/10. HAR.4 STATUS:81 67/6, 27/61. M4.9 STATUS:82 13/0, 10/3.
   Host parity STATUS:83 26/0, 20/6. BL.6 STATUS:84 0/0, 27/20.
3. **BL.6 text.** STATUS:277 says that no rollout was run. `090-lightning-evaluation-v2/tasks.md:41`,
   `090-lightning-evaluation-v2/tasks.md:47` and `091-invocation-gate/evidence/converge.md:17-33` record runs, a failed Gate
   0 and a stop.
4. **Host parity text.** STATUS:271 says that nothing is implemented or measured. T002 to T006 are ticked in
   `087-host-registry/tasks.md:14-52`.
5. **M4.9 text.** STATUS:270 says "nothing implemented". T003 is ticked in `081-pi-thinkrail-host-integration/tasks.md:33`,
   and `scripts/pi_host_capture.py` exists.
6. **HAR.4 text.** STATUS:269 says 67 open and 6 closed, and that no implementation task is closed. GitHub shows 27 open and
   61 closed.
7. **ADR 0045 status.** STATUS:269, `ROADMAP.md:660` and `084-harbor-evaluation-substrate/spec.md:8-9` say Proposed.
   `docs/adr/0045-hybrid-harness-evaluation-substrate.md:3` and `docs/adr/README.md:62` say Accepted.
8. **SPEC-084 gates run.** `docs/adr/0045-hybrid-harness-evaluation-substrate.md:114` says that no gate has run.
   `084-harbor-evaluation-substrate/tasks.md:38-47` records T003 as passed, and `084-harbor-evaluation-substrate/spec.md:5-6`
   still says draft and documentation only.
9. **SPEC-061 T074.** STATUS:272 says that closure is pending. `061-activity-viewer/tasks.md:519-523` records acceptance on
   2026-11-05.
10. **Merged tasks left open.** SPEC-061 T021 merged as `dbbbe86f` (#1985) and is unticked at
    `061-activity-viewer/tasks.md:264`, with #845 open. SPEC-066 T407 merged as `77b90001` (#1705) and is unticked at
    `066-system-one-shadow/tasks.md:470`, with #1708 open.
11. **Ticked tasks with an open issue (19).** SPEC-061 T035 #841. SPEC-080 T010 #1529. SPEC-082 T009 #1555, T010 #1556, T011
    #1557. SPEC-090 T016 #1774, T019 #1772, T020 #1771, T021 #1773, T022 #1776, T023 #1775. SPEC-091 T005 #1784, T006 #1785,
    T008 #1788, T009 #1789, T011 #1791, T012 #1792, T017 #1801, T018 #1790.
12. **Tasks without an issue.** SPEC-080 T016 to T023, SPEC-086 T018, SPEC-061 T087 and T088, SPEC-065 T016, SPEC-090 T024,
    SPEC-091 T024.
13. **"Nothing is run" status lines.** `090-lightning-evaluation-v2/spec.md:5`, `091-invocation-gate/spec.md:5` and
    `087-host-registry/spec.md:7` against items 3 and 4.
14. **SPEC-067 T012 and T013.** `067-assurance-profiles/spec.md:9-10` and `067-assurance-profiles/spec.md:328` say open.
    `067-assurance-profiles/tasks.md:148`, `067-assurance-profiles/tasks.md:159` and STATUS:267 say done.
15. **Spec count.** STATUS:22 and SMI:94 say 86. The tree has 88 `specs/*/spec.md` files, and SMI has no row for SPEC-092.
16. **Milestone of SPEC-090 and SPEC-091.** SMI:90-91 says BL.2c (#36). GitHub places #1755 and #1779 in BL.6 (#40).
17. **SPEC-065 expiry.** `ROADMAP.md:638-639` and `docs/tooling/HARNESSING.md:14-15` say 2026-12-17. The issuance in force
    ends on 2027-01-14T14:51:03Z (`docs/development/plans/har-065-requal-packet-20261222.md:3`).
18. **HAR.2 and HAR.3 state.** `docs/tooling/HARNESSING.md:13` says that HAR.2 is ready to close; it closed on 2026-11-24
    (STATUS:267). `docs/tooling/HARNESSING.md:19` says that HAR.3 is planning only; 11 of 12 SPEC-050 tasks are done
    (STATUS:268). `docs/tooling/HARNESSING.md:3-4` still awaits the SPEC-049 T007 decision, which was a no-go.
19. **SPEC-086 adoption.** `docs/tooling/HARNESSING.md:232` and `docs/tooling/TELEMETRY.md:78` say pending.
    `086-harness-otel-telemetry/tasks.md:172-176` records full adoption on 2026-12-17 with ADR 0047 Accepted.
20. **SPEC-050 task header.** `050-braid-harness-adaptation/tasks.md:3` says that all tasks remain pending. 11 are ticked.
21. **SPEC-050 capability report.** `050-braid-harness-adaptation/capability-report.md:151` asks for a `THIRD_PARTY.md` entry
    that `050-braid-harness-adaptation/capability-report.md:111-114` treats as settled, and
    `050-braid-harness-adaptation/capability-report.md:94-96` lists SPEC-048 and SPEC-049 work as pending that STATUS:266-267
    says is closed.
22. **HAR.1 in the tracking file.** TRACK:272-274 and TRACK:320-322 keep SPEC-048 and SPEC-065 open, and HAR.1 is missing
    from the closed milestones (TRACK:48-77). GitHub closed milestone 21 on 2026-12-15 with 0 open issues.
23. **Rollback target.** STATUS:406-407 and `docs/tooling/NATIVE_PLUGINS.md:37` name alpha.8. STATUS:416-418 and
    `docs/tooling/NATIVE_PLUGINS.md:48-49` name alpha.6.
24. **Linux.** STATUS:412 says that Linux execution has not been observed.
    `046-native-ai-plugins/release-acceptance.md:12-20` records a run in an emulated container.
25. **GitHub release body of alpha.9.** It says "candidate, not published" on a pre-release published on 2026-11-16
    (`docs/tooling/RELEASE_NOTES_ALPHA9.md:4`). The fix is an owner write.
26. **SPEC-066 T406 dates.** `docs/adr/0034-system-one-shadow-advisory-boundary.md:123-124`,
    `066-system-one-shadow/release-acceptance-alpha9.md:88-89` and `scripts/spec066_go_packet.py:30` keep 2026-11-28 and
    2026-11-30. `066-system-one-shadow/tasks.md:461-462` moved them to 2026-11-30 and 2026-12-02.
27. **Release records.** `GOVERNANCE.md:48-50` requires `independent_validation` in every release record.
    `docs/releases/records` holds M0.5, M1, M2 and M3, and no plugin release from alpha.2 to alpha.9.
28. **Unpublished milestones.** STATUS:24 says 1. TRACK:79-81 also declares "Switchboard — single-host pilot".
29. **SPEC-080 cycle 2.** STATUS:268 does not mention it. `080-harness-skill-every-host/spec.md:212-275` defines it.
30. **SPEC-080 release requirement.** `080-harness-skill-every-host/spec.md:199-201` and
    `080-harness-skill-every-host/spec.md:302` name REQ-008. `080-harness-skill-every-host/spec.md:399-401` names REQ-011.
31. **SPEC-080 validation plan.** `080-harness-skill-every-host/validation-plan.md:9-18` ends at procedure_010 and
    `080-harness-skill-every-host/assurance.json:306` at SC-010. SC-011 is at `080-harness-skill-every-host/spec.md:264`.
    Resolved by the pull request that adds this file (procedure_011 and SC-011 added); the evaluation cites its merge commit.
32. **OD-31.** `082-harness-task-qa-infra-controls/spec.md:470-479` against the older rule in
    `082-harness-task-qa-infra-controls/plan.md:103-107` and `083-capability-regression-evals/tasks.md:93`.
33. **SPEC-083 stopped runs.** `083-capability-regression-evals/spec.md:190-193` says inconclusive or invalid.
    `083-capability-regression-evals/contracts/regression-protocol.md:213-214` and
    `agent_braid/harness_regression.py:510-513` give descriptive-only first.
34. **SPEC-082 private commitments.** `082-harness-task-qa-infra-controls/evidence/t006-partition.json:127` lets T008 replace
    them. `agent_braid/harness_task_corpus.py:318-320` refuses any change of the private section after an outcome.
35. **SPEC-082 corpus files.** `082-harness-task-qa-infra-controls/corpus/manifest.json:851` and
    `082-harness-task-qa-infra-controls/corpus/manifest.json:878` name two task files that are not in the tree.
36. **SPEC-082 T012.** `082-harness-task-qa-infra-controls/tasks.md:179-181` says that adjudication is still to be written.
    `082-harness-task-qa-infra-controls/evidence/t012-reviews.json` holds 27 adjudication entries.
37. **SPEC-082 cross-critique.**
    `082-harness-task-qa-infra-controls/corpus/reviews/cross-critiques/claude-on-codex/index.json:15-39` binds hashes and
    counts (22 reject, 5 accept) that differ from the live review index
    (`082-harness-task-qa-infra-controls/corpus/reviews/codex/index.json:33-34`: 21 and 6).
38. **SPEC-082 ablation figures.** `docs/development/plans/har-owner-packet-20261213.md:72` gives 56 ungraded and a median of
    0.222. `082-harness-task-qa-infra-controls/evidence/t009-ablation.json:12-18` gives 55 and 0.2.
39. **SPEC-084 T005 and T006.** `084-harbor-evaluation-substrate/evidence/t007-feasibility.json:12-13` says passed.
    `084-harbor-evaluation-substrate/evidence/t005-cost.json:77` and
    `084-harbor-evaluation-substrate/evidence/t006-network.json:165` say planned, and
    `084-harbor-evaluation-substrate/tasks.md:55` and `084-harbor-evaluation-substrate/tasks.md:63` are open.
40. **SPEC-084 T007 result.** `084-harbor-evaluation-substrate/evidence/t007-feasibility.json:28` says that the substrate is
    not infeasible. `docs/adr/0045-hybrid-harness-evaluation-substrate.md:68-69` says that missing evidence makes it
    infeasible. The reading for T007 stays with the owner (section 6 of the delegation record).
41. **SPEC-084 T007 state.** `084-harbor-evaluation-substrate/evidence/t004-outcome.json:23` says pending.
    `084-harbor-evaluation-substrate/tasks.md:70` is ticked.
42. **SPEC-084 properties not run.** `084-harbor-evaluation-substrate/evidence/t007-feasibility.json:16-21` lists P2 to P5
    and omits P7 (`084-harbor-evaluation-substrate/tasks.md:147-155`).
43. **Pull request #1961.** Its body says that nothing in it is gate evidence. Its file list adds `t007-feasibility.json`.
44. **SPEC-091 T007.** It is unticked at `091-invocation-gate/tasks.md:31` and missing from the skipped list at
    `091-invocation-gate/evidence/converge.md:22-27`, although `091-invocation-gate/evidence/sim-gate-b.json` exists.
45. **SPEC-083 T008.** #1571 is open. `083-capability-regression-evals/tasks.md:79-80` records "Not done by owner decision".
46. **Release condition of the SPEC-079 tool change.** `docs/tooling/NATIVE_PLUGINS.md:615-616` gives one condition, the
    recorded v4 result. `079-kind-choice-tool-fix/tasks.md:31` also requires a passing real-session shadow check.
47. **HAR.3 spend.** TRACK:27 (and the GitHub description of milestone 23), `docs/tooling/HARNESSING.md:19-20` and
    `ROADMAP.md:644` say EUR 0 extra spend. The delegation record (section 3 and reading 2) and S080-D2 allow up to EUR 10 of
    Codex spend for SPEC-080 T021 and T023.

### 4.2 Not on the list

**Could not be verified.** These were reported while the list was prepared. They are not items until someone verifies them
and adds them to the addendum.

- Whether the retry turns of the SPEC-080 driver count against the session caps, and which hashes the driver checks.
- The installed OpenCode version, which is outside the repository.
- Whether the SPEC-084 terms draft still matches the provider pages; the pages were not read for this file.
- A reference to an old issuance in the SPEC-050 Luna packet.
- Whether the retention text of the SPEC-050 capability report conflicts with the 30 days of D4.
- Whether the quota field asked for in SPEC-084 landed completely with #1981.
- What `scripts/` validation does with item 35; the refusal was not run.

**Checked and not a contradiction.**

- No commit holds a passing T005 or T006 record of SPEC-084: `git log --all` over `evidence/t005-cost.json` (d1e1658c, 5d759473,
  08faad34, 4af1f700) and `evidence/t006-network.json` (d1e1658c) shows status `planned` in every version.
- EUR 0, per-batch yes lines and the typed terminal line for SPEC-080 T021 and T023: replaced by sections 3 and 4 and
  reading 2 of the delegation record. The public texts that still say EUR 0 for HAR.3 are item 47 of 4.1.
- SPEC-065 file lists: reconciled by the later packet of 2026-12-22.
- SPEC-083 T009 descriptive and T010 closure: a consequence of the design.
- SPEC-085 T001 kept alpha.10 for the SPEC-080 skill only
  (`specs/085-harness-promotion-pointers/evidence/t001-owner-review.md:15`); the later owner decision of 2026-12-13 names the
  next alpha (`specs/085-harness-promotion-pointers/evidence/owner-decisions-20261213.md:10`).

### 4.3 Negative and inconclusive results for AXM-02

| Result | Figure | Source |
|---|---|---|
| SPEC-021 G4, NO-GO | median serial/parallel ratio 0.5581, 6 pairs | `specs/021-m4-alpha-runtime/g4-decision.json:26` |
| SPEC-022 | 3 of 3 independent diagnostic blocks negative, 88 of 88 pairs valid | `docs/STATUS.md:289-297` |
| SPEC-038 | median serial/parallel ratio 0.6538998702917553 | `docs/STATUS.md:310-313` |
| SPEC-072 held-out arms | A0 25 of 30, A1 23 of 30, A2 24 of 30; no arm met D4 | `specs/072-lightning-prompt-optimization/tasks.md:53-54` |
| SPEC-079 v4 | 17 of 100 against a gate of 88 | `specs/090-lightning-evaluation-v2/spec.md:10` |
| SPEC-080 T010 | OpenCode 6 of 30 valid first attempts, Wilson 95 % 0.0951 to 0.3731; safety stops on Claude Code and Codex | `specs/080-harness-skill-every-host/evidence/t010-verdict-20261219.md:36` |
| SPEC-090 Gate 0 | 16 of 20, 0.80 against 0.85 | `specs/090-lightning-evaluation-v2/evidence/gate0-report.json:28-32` |
| SPEC-091 futility stop | bounds 0.119, 0.313, 0.429 and 0.376, all below 0.5 | `specs/091-invocation-gate/evidence/converge.md:17-20` |
| Telemetry pilot | NO-GO | `specs/047-local-technical-telemetry/spec.md:7` |
| System One sibling-pair check (B0) | INFEASIBLE, 3,015 pairs with 4 unknown | `docs/STATUS.md:264` |

### 4.4 Features for AXM-12

Search, at `ba7588d4`, read together with the subcommands registered in `agent_braid/cli.py`:

```text
git grep -niE 'experimental|opt-in|off by default|default[- ]off' ba7588d4 -- README.md docs/tooling docs/forecast
docs/system-one/README.md
```

The test column names a test found by reading. It was not run for this file and is not judged sufficient. "None found" means
that this search found none.

| Id | Feature | Documentation line | Test found |
|---|---|---|---|
| F01 | Harness views and harness skill. Experimental and read-only under SPEC-050 D7, whatever T023 gives | `docs/tooling/HARNESSING.md:3-5`, `docs/tooling/HARNESSING.md:17-19` | `tests/test_harness_cli.py:320` |
| F02 | Harness promotion, automatic policy and lifecycle library | `docs/tooling/HARNESSING.md:248` | `tests/test_harness_promotion.py:82`, `tests/test_harness_auto_promotion.py:444`, `tests/test_harness_lifecycle.py:83` |
| F03 | Harness pointer view (SPEC-085) | `docs/tooling/HARNESSING.md:90-93` | `tests/test_harness_cli.py:455` |
| F04 | Harness spans and their export (SPEC-086) | `docs/tooling/HARNESSING.md:201`, `docs/tooling/TELEMETRY.md:81` | `tests/test_harness_otel_export.py:85` |
| F05 | System One shadow mode | `docs/tooling/SYSTEM_ONE_SHADOW.md:6` | `tests/test_system_one_shadow.py:106` |
| F06 | System One `advise` | `docs/tooling/NATIVE_PLUGINS.md:36-37` | `tests/test_system_one_promotion.py:305` (rollback only) |
| F07 | System One synthetic diagnostics (`system-one decide`) | `README.md:471` | `tests/test_system_one_cli.py:41` (related: no runtime or provider call) |
| F08 | Braid Lightning laboratory | `docs/tooling/LIGHTNING.md:1-3` | `tests/test_lightning_cli.py:101`, `tests/test_lightning_promote.py:891` |
| F09 | Lightning dataset export | `docs/tooling/LIGHTNING.md:94` | `tests/test_spec075_cli.py:90` |
| F10 | Local telemetry | `docs/tooling/TELEMETRY.md:8` | `tests/test_plugin_registry.py:175`, `tests/test_harness_cli_telemetry.py:37` |
| F11 | Usage telemetry of the activity viewer | `docs/tooling/TELEMETRY.md:28` | none found |
| F12 | Activity viewer and its `view export` | `docs/tooling/VIEWER.md:4-12`, `docs/tooling/VIEWER.md:163` | `tests/test_view_boundaries.py:111` |
| F13 | Parallel execution in the private Git runtime | `README.md:469-470` | `tests/test_m4_alpha_policy.py:87`, `tests/test_tooling_mcp.py:223` |
| F14 | Workload forecasting | `docs/forecast/OPERATIONS.md:3` | `tests/test_forecast_decisions.py:147` |
| F15 | Portable tooling surface (`tooling`) | `README.md:477` | none found |
| F16 | `braid-gate` workflow, unreleased | `docs/tooling/NATIVE_PLUGINS.md:331` | `tests/test_plugin_package.py:278` |

### 4.5 Dated obligations for AXM-13

Search, at `ba7588d4`:

```text
git grep -nE '2026-12-(2[2-9]|3[01])|2027-[0-9]{2}(-[0-9]{2})?|202[89]-[0-9]{2}|2030-' ba7588d4 -- docs specs ROADMAP.md README.md \
  GOVERNANCE.md SECURITY.md agent_braid scripts integrations .github schemas tests
```

It gives 156 lines. Every line outside `tests/` with a date after 2026-12-22 belongs to an obligation below; the dates found
only in `tests/` are fixture values. A second search read the open task lines of every `specs/*/tasks.md` for earlier due
dates and found O2. Obligations that exist only outside the repository, or that are written without a date, are not covered.

| Id | Date | Obligation | Decided by | Recorded state |
|---|---|---|---|---|
| O1 | 2026-12-31 | SPEC-066 T406, mandatory review of the `advise` go (`specs/066-system-one-shadow/tasks.md:461-462`, `specs/066-system-one-shadow/spec.md:267-268`) | owner only | pending |
| O2 | 2026-11-30 and 2026-12-02 | SPEC-066 T406, decision packet and `advise` live only on a recorded go (same lines) | owner only | no go recorded; with no go the mode stays `shadow` (`specs/066-system-one-shadow/tasks.md:464-465`) |
| O3 | 2027-01-14T14:51:03Z | SPEC-065 issuance of 2026-12-15 lapses | founder | decided on 2026-12-22: let it lapse (`docs/development/plans/har-065-requal-packet-20261222.md:3-5`) |
| O4 | 2027-01-14T14:51:03Z | SPEC-048 T008 qualification of the Claude profile lapses with O3 (`specs/048-harness-variant-laboratory/evidence/founder-decisions-20261216-verdict.json:37`) | follows O3 | follows O3, with no decision of its own |
| O5 | 2027-01-31 | SPEC-061 T035, go or no-go for VIS.1b (`specs/061-activity-viewer/tasks.md:206-211`) | owner | decided on 2026-12-14 (`specs/061-activity-viewer/evidence/checkpoint-2026-12-14.md`); #841 still open, item 11 of 4.1 |
| O6 | 2027-01-31T23:59:59Z or HAR.1 closure, whichever is first | Standing rule FD-20261114-STANDING ends (`specs/065-native-claude-containment/evidence/founder-decisions-20261114.json:39`) | founder | ended when HAR.1 closed on 2026-12-15 (`docs/development/plans/har-065-requal-packet-20261222.md:25`) |
| O7 | 2027-04-25 | SPEC-060 T011, decision on the prompt aliases (`specs/060-portable-prompt-names/spec.md:346`, `docs/STATUS.md:101`) | owner only | pending |

## 5. Evidence used for the thresholds

`GOVERNANCE.md`, `CONSTITUTION.md` (Articles 4, 14, 19, 20 and 21 and the amendment section), `SECURITY.md`,
`docs/releases/VALIDATION_POLICY.md`, the release-record schema and validator, SPEC-050, SPEC-060, SPEC-066, SPEC-069,
SPEC-080 and SPEC-089, ADR 0038 and ADR 0045, the SPEC-065 packet of 2026-12-22 and the delegation record. The rows give the
lines.

## 6. State known when the thresholds were written (not an evaluation)

These notes existed before the freeze, so a reader can judge whether a threshold was set to fit them. No row was evaluated,
and an evaluation must collect its own evidence on the candidate.

| Row | Known on 2026-12-22 |
|---|---|
| AXM-01 | No plugin release from alpha.2 to alpha.9 has a release-validation record. The four existing records are all `pending`. |
| AXM-02 | The push-triggered tracking audit fails on `ba7588d4`. Section 4.1 has 47 items; the pull request that adds this file resolves item 31. |
| AXM-03 | SPEC-080 cycle 1 missed on every host. Cycle 2 has run no session. |
| AXM-04 | D4 was missed in alpha.8 (`specs/069-aim-request-authoring/release-acceptance-alpha8.md:78`). SPEC-089 T001 is open and the spec has no measurement design. In the alpha.9 smoke test OpenCode's first `aim` request was refused (`specs/066-system-one-shadow/release-acceptance-alpha9.md:66-73`). |
| AXM-05 | No combined corpus or command exists. The two partial benchmarks were read and not run. |
| AXM-06 | No whole-product security review was found. pr-1049 and pr-1363 are open. GitHub showed 0 open Dependabot alerts and 0 open code-scanning alerts, and CodeQL run 51057667364 passed on `ba7588d4`. |
| AXM-07 | The alpha.9 smoke test covered three hosts on macOS arm64 and reached OpenCode through OpenRouter (`specs/066-system-one-shadow/release-acceptance-alpha9.md:57`). The Linux build was not executed (`specs/066-system-one-shadow/release-acceptance-alpha9.md:82`). |
| AXM-08 | The one executed rollback on record is alpha.4 to alpha.3 on Claude Code (`docs/tooling/NATIVE_PLUGINS.md:383-391`). |
| AXM-09 | The alpha.9 builds were byte-identical and the public clone matched (`specs/066-system-one-shadow/release-acceptance-alpha9.md:32-40`). No external reproduction is recorded. |
| AXM-10 | No compatibility statement was found. The alias decision is open. |
| AXM-11 | No D6 record, no delta review (not run: the agent has no host outside the laboratory machine, S050-O5) and no portfolio approval. D6 waits for a release that contains the skill. |
| AXM-12 | Section 4.4 names the tests found. For some features the search found none or only a related one. |
| AXM-13 | HAR.3 has 8 open and 35 closed issues, HAR.4 has 27 and 61. O1 is nine days away. |

**Consequence known in advance.** AXM-06 ties the candidate to fixes that cannot merge before 2027-01-14T14:51:03Z. Before
then there is no candidate to evaluate, and an alpha.10 published before that date cannot be the exit candidate. The two files
are also inputs of the CLI source digest that SPEC-080 T022 freezes (S080-D6 of the
[SPEC-080 delegated decisions](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md)), so a
candidate with the fixes is not byte-identical to what T023 measured. AXM-03 is then not evaluable from T023, whatever its
result, and needs a new preregistered run on a new set.
