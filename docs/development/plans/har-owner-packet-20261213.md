<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# HAR owner packet (2026-12-13)

Status: packet for the owner after the 2026-12-13 decisions. It records what landed as
pull requests, how each decision was applied, what is still waiting, and three runbooks
for the owner's macOS machine. It authorizes nothing (`executionAuthorization` false):
none of the 14 answers of 2026-12-13 authorizes a native run, an activation or a
promotion (owner record, last line). Nothing here claims that any component is
qualified; the only qualification on record is the SPEC-065 issuance of 2026-11-17,
which expires on 2026-12-17T22:19:29Z.

Base: `develop` at `4bc0db6b` (merge of #1957). PR states were read from the GitHub API
on 2026-12-13. Files that exist only on an open pull request branch are written as code
text with the PR number, not as links, because they do not exist on `develop` yet.

Method and limits of this document:

- Every fact cites a repository file or a GitHub record. A step that the repository does
  not define is listed as a gap (section 6), not filled in.
- The runbooks are derived from the repository only. Commands marked "verified here"
  were executed on this Linux container against committed records (pure Python, no
  native run). No `claude`, `sandbox-exec`, `launchctl` or network step was executed.
- Real-use evidence rule of `AGENTS.md` ([REAL_USE_EVIDENCE.md](../REAL_USE_EVIDENCE.md)):
  this container holds no Agent Braid telemetry, evidence, state or plugin-registry
  store and no Codex session store (checked: none of the directories listed there
  exists). This packet therefore contains no real-use observation. The Claude host
  transcript directory of this cloud session exists and was not read. Receipts for the
  owner's machine are part of runbooks B and C.

## 1. What the owner does, in order

| # | Step | Who | By when | Needs |
|---|---|---|---|---|
| 1 | Merge the eight HAR pull requests in the order of section 3, merging `develop` into each first and merging on green | done: all eight merged, plus #1962 and #1977 (section 3) | before step 2 starts | none of the eight touches a SPEC-065 hash input (section 3) |
| 2 | SPEC-065 re-qualification, [runbook A](#runbook-a-spec-065-re-qualification-before-2026-12-17t221929z) | owner on the macOS machine; agent prepares and verifies | before 2026-12-17T22:19:29Z | prerequisites P1 to P4 of runbook A, two of which do not exist in the repository today (gaps G-A1, G-A3) |
| 3 | Founder issuance question on the new bundle (NC-9, issuer is the founder only) | owner | after the bundle | step 2 |
| 4 | Close #865 and then the HAR.1 milestone (section 5) | owner | after the issuance is merged | step 3 |
| 5 | SPEC-092 GitHub issues through `scripts/sync_github_tracking.py` (decision 4) | done: created by the agent on 2026-12-13 (13 issues on HAR.4) | after #1960 is merged | #1960 |
| 6 | Native laboratory attempts and H1 measurement, [runbook B](#runbook-b-spec-086-real-record-h1-measurement) | owner | after step 3 | done: measured 2026-12-17 (gap G-B1 resolved; see the gap table) |
| 7 | SPEC-080 T010 probe and measured run, [runbook C1](#runbook-c1-spec-080-t010-measured-run) | owner | after step 2 (owner's order) | decisions D-C1 and D-C2 of runbook C1 (decided 2026-12-16, see the SPEC-080 record above) |
| 8 | SPEC-050 D6 usability observation, [runbook C2](#runbook-c2-spec-050-d6-usability-observation) | owner | after the harness skill ships | SPEC-080 T012, T013, T015 |
| 9 | SPEC-082: T012 Codex half of the blind review on the 27 public tasks, T008 and T013 private-holdout rows, then the T016 freeze, which must cite `evidence/t009-ablation.json` (decisions 13 and 15 to 22) | owner | no date set | Codex reviewer and the private store; the Claude half is merged in #1977 |

## 2. Owner decisions of 2026-12-13 and how they were applied

Answer labels are verbatim from the owner record. "Where" is the pull request or
repository item that carries the effect.

| # | Item | Answer | Effect | Where |
|---|---|---|---|---|
| 1 | #1957 date-dependent StoreTests fix | "Fusionar ya (Recomendado)" | Merged as `4bc0db6b`. | develop |
| 2 | HAR PR merges | "Fusiono en orden al ver verde (Recomendado)" | Order #1954, #1953, #1955, #1959, #1958, #1956, #1961, #1960; `develop` merged into each first. | section 3 |
| 3 | SPEC-065 re-qualification before 2026-12-17T22:19Z | "La recualifico antes del 17 (Recomendado)" | Agent prepares the step packet (T012-01/02/03 required); owner runs it on the macOS machine. | runbook A |
| 4 | SPEC-092 GitHub issues | "Sí, créalas (Recomendado)" | Created through `scripts/sync_github_tracking.py` after #1960 merges. | [GITHUB_TRACKING.md](../GITHUB_TRACKING.md) steps 3 and 4 |
| 5 | SPEC-085 T012 (OD-7) | "Publicar en el próximo alpha (Recomendado)" | OD-7 decided: the read-only pointer view ships in the next alpha. No version, tag or date is named and nothing is released. | #1959: `specs/085-harness-promotion-pointers/evidence/owner-decisions-20261213.md`, `t012-release.json` |
| 6 | SPEC-086 T015 (OD-8) | after an analysis of full adoption: "Posponer con medición preregistrada (Recomendado)"; minimum "20 intentos, 100 % de retención (Recomendado)"; source "Corridas del laboratorio nativo tras recualificar SPEC-065 (Recomendado)" | T015 = not adopted yet. The H1 criterion is registered by hash; full adoption if H1 passes on real records; code stays opt-in. Minimum 20 real bound attempts, 100 % identity and outcome-class retention, 0 content fields. | #1955: `specs/086-harness-otel-telemetry/evidence/h1-real-registration-20261213.json`, `t015-adoption.json` |
| 7 | SPEC-080 T012 | "Esperar al run medido (Recomendado)" | T012 stays unticked until the measured T010 run exists. | #1956 |
| 8 | SPEC-083 T009 | "Sellar descriptivo cuando 082 congele el corpus (Recomendado)" | T009 is sealed descriptive-only once SPEC-082 T016 freezes the corpus; unticked until then. | #1958 |
| 9 | SPEC-084 T004/T007 | "Opción (c): outcome «blocked» por enmienda (Recomendado)" | OD-6 amended with a third outcome "blocked" (a gate blocked by provider terms; not a failure, not infeasible); T007 closed "blocked"; T004 and P2 to P5 are not run; reversible through a new terms check and a new owner decision. ADR 0045 is not edited. | #1961: `specs/084-harbor-evaluation-substrate/evidence/owner-decisions-20261213.md` |
| 10 | Precision items | 086: "añadir not-completed y not-attempted a Outcome classes"; 080: "fijar timeout de REQ-008 en 300 s"; 083: "actualizar la línea de estado del validation-plan"; 084: "IDs EX-1..EX-6 y renombrar «Owner decisions open»" | Applied in the same branches: 086 Terminology (#1955); 080 REQ-008 names the 300 s per-turn timeout, the driver default (#1956); 083 validation-plan status line (#1958); 084 exclusions carry stable IDs and the heading is "Owner decisions" (#1961). The 084 record notes that the spec has seven exclusion bullets, so the IDs run EX-1 to EX-7. | each PR |
| 11 | Frozen specs 048, 050, 065, 067 | "No, solo el informe (Recomendado)" | Report only, no edit (section 7). | this packet |
| 12 | HAR.1 closure | "#611 ya; #865 y HAR.1 tras recualificar (Recomendado)" | #611 closed on 2026-12-13T12:25:03Z by the owner (GitHub record, reason "completed"). #865 and HAR.1 close after the re-qualification. | section 5 |
| 13 | SPEC-082 T011/T012 | "Claude aquí y Codex después (Recomendado)" | Claude half now on public tasks (exploit agent; blind review with pre-recorded hashes); Codex absence recorded as a deviation; Codex half and owner adjudication on the owner's machine; T012 does not close without them. | SPEC-082 (no PR in #1953 to #1961 carries SPEC-082 files) |
| 14 | SPEC-050 T012 | "D6 tras publicar la skill de 080; reenviar el paquete a Luna (Recomendado)" | D6 waits for the shipped harness skill; the Luna packet is re-issued. | runbook C2; `specs/050-braid-harness-adaptation/review/luna-packet-20261213.md` (this change) |
| 15 | SPEC-082 task construction (OD-8, OD-9) | "Enmendar y reconstruir (Recomendado)"; pr-1376: "Dar las cadenas (Recomendado)" | The oracle is observed from the PR's own tests; `tests.patch` holds tests and fixtures only, with docs, specs and evidence dropped; the statement lists every behaviour; pr-1376 states the HMAC domain strings. | #1977 |
| 16 | SPEC-082 pr-1049, pr-782, pr-1428 | "Readmit (Recommended)"; "Reject, per the rule (Recommended)"; "Keep, review decides (Recommended)" | pr-1049 readmitted; pr-782 rejected as flaky; pr-1428 kept. | #1977 |
| 17 | SPEC-082 OD-10 | "A: Contar test-error→pass (Recomendado)" | A test erroring in its own code before the fix and passing after counts as fail-to-pass; collection-setup stays out. | #1977 |
| 18 | SPEC-082 OD-11 | "Keep the file as a fixture (Recommended)" | A data file whose hash the solution pins stays in `tests.patch` (pr-1428). | #1977 |
| 19 | SPEC-082 pr-1026 | "Accept, note the gap (Recommended)" | Accepted; `test_view_serve` is ungraded (collection-setup before the fix). | #1977, review index `ownerAdjudications` |
| 20 | SPEC-082 OD-12 | "Yes, git in the trees (Recommended)" | Build and grading trees are git repositories. | #1977 |
| 21 | SPEC-082 OD-12b | "A: Real history (Recommended)" | Each tree holds only the ancestors of the initial commit plus a seed commit with `tests.patch`; a leak check fails closed if the fix or a later commit is reachable. | #1977 |
| 22 | SPEC-082 OD-13 | "Measure on the whole corpus, descriptive (Recommended)" | Per-task ungraded-hunk fraction, descriptive only: 239 hunks, 56 ungraded, median 0.222, maximum 0.50. | #1977: `specs/082-harness-task-qa-infra-controls/evidence/t009-ablation.json` |

## 3. Pull requests and merge order

| Order | PR | Spec | Content at the time of writing |
|---|---|---|---|
| (done) | #1957 | SPEC-066 test | StoreTests clock pinned; merged as `4bc0db6b`. |
| 1 | #1954 | Spec Kit | SpecTorque 0.4.0 pinned and decision markers declared. |
| 2 | #1953 | SPEC-067 | T012 identifier charset for track-brief fields, T013 `journal-full` refusal. |
| 3 | #1955 | SPEC-086 | T012 (H1 not measurable on committed records), T013 loopback receipt, T014 docs, refinement; branch head `5e18b088` also carries the T015 record (not adopted yet, 2026-12-13 decisions) and the T016 capture script (runbook B). |
| 4 | #1959 | SPEC-085 | T008 pointer view, T009 owner move script and merge check, T010 skill text, T011 rehearsal; T012 release decision recorded (decision 5). |
| 5 | #1958 | SPEC-083 | T007 `evaluation-summary` reads the regression report; refinement; decisions 8 and 10 recorded. |
| 6 | #1956 | SPEC-080 | Refinement; T010 container attempt (no measurement); decisions 7 and 10 recorded. |
| 7 | #1961 | SPEC-084 | Refinement; option (c) and precision items recorded (decisions 9 and 10). |
| 8 | #1960 | SPEC-092 | New spec (HAR.4: integrity guards and upstream deltas), T001 owner review (OD-1 to OD-5, recommended options), T002 to T012 implemented offline. |
| (after) | #1962 | SPEC-086 | T017 owner-run native H1 driver (runbook B). |
| (after) | #1977 | SPEC-082 | Public corpus of 28 tasks rebuilt under OD-8 to OD-12b; T009, T010, T011, T013 evidence; T012 Claude half (26 accept, pr-1026 by owner ruling); OD-13 ablation. |

All ten are merged (merge commits: #1953 `94f959ff`, #1954 `cbc522e9`, #1955 `0d6fa37e`,
#1956 `d16913c0`, #1958 `a7b40fc8`, #1959 `8a9052c2`, #1960 `9293f207`, #1961 `df1e410d`,
#1962 `ac978d04`, #1977 `33aba9cb`).

Notes:

- On 2026-12-13 the GitHub API reported `mergeable_state` "blocked" for all eight. The
  owner's rule is to merge on green; this packet does not change it.
- Merge hazard for the SPEC-065 issuance: `harness_containment_macos.py`, `harness_lab.py`,
  `harness_host_claude.py`, `harness_transport_claude.py`, `harness_quota.py`,
  `harness_qualification_probes.py`, `scripts/har_t009_attempt.py`, `scripts/har_t009_launch.sh`
  and the four unhashed modules `harness_manifest.py`, `harness_context.py`,
  `harness_observation.py`, `system_one.py` move the environment or catalog hash or the
  MDRV-04 pins ([T015 record](../../../specs/065-native-claude-containment/evidence/t015.json),
  `_component_hashes` in `agent_braid/harness_containment_macos.py`, `UNHASHED` in
  `agent_braid/harness_hosts_native.py`). Checked on 2026-12-13: none of the eight PR
  file lists contains any of these twelve paths, and `git diff --stat 3de73065 HEAD` over
  them (verified here) is empty, so the 2026-11-17 issuance still matches `develop`.
  Repeat the check before each merge: `git diff --stat 3de73065 HEAD -- <the twelve paths>`
  must print nothing.
- #1960 states that it does not touch these inputs and asserts it in a boundary test
  (SPEC-092 REQ-014).
- SPEC-082: decision 13, the offline QA work and decisions 15 to 22 landed in #1977.

## 4. Decisions still waiting on something

| Spec | Item | Waits for |
|---|---|---|
| SPEC-050 | T012 remainder: delta independent review after the native evidence (Luna packet re-issued), founder review, D6 usability observation, portfolio approval (OQ-4) | harness skill shipped (decision 14); runbook C2 |
| SPEC-080 | T012 release decision (alpha.10 target under OD-7), then T013 and T015 | measured T010 run (runbook C1) |
| SPEC-083 | T009 first regression record | SPEC-082 T016 corpus freeze |
| SPEC-084 | T004 reopen, or option (b) | a new provider-terms check and a new owner decision |
| SPEC-085 | the release itself | the next alpha; no version named |
| SPEC-086 | T015 full adoption | H1 on real records, runbook B (after runbook A) |
| SPEC-082 | T012 Codex half and adjudication, T008 and T013 private-holdout rows, T016 freeze (cites `t009-ablation.json`) | owner's machine and private store |

## 5. HAR.1 closure plan (decision 12)

State on 2026-12-13 (GitHub API): #611 (SPEC-048) closed; #865 (SPEC-065) open; the
HAR.1 milestone has 1 open and 31 closed issues.

1. #611: closed on 2026-12-13T12:25:03Z under the owner's decision (comment on the issue: all 15 SPEC-048 tasks ticked, T008 closed
   2026-11-20; the harness2 review through `6868817` is recorded under SPEC-092 and does
   not reopen SPEC-048). After closing, `python3 scripts/sync_github_tracking.py audit`
   (read-only, [GITHUB_TRACKING.md](../GITHUB_TRACKING.md) step 3) shows whether the
   repository record and GitHub agree; this packet did not run it (no token here).
2. #865: all 15 SPEC-065 tasks are ticked; the review record
   [owner-review-a768e6d3.json](../../../specs/065-native-claude-containment/reviews/owner-review-a768e6d3.json)
   approves SPEC-065 within documented limits. Close it only after runbook A ends with an
   issued, merged re-qualification record (decision 12). If runbook A ends not-qualified
   or the issuance is not granted, the repository does not say what happens to #865 and
   HAR.1; that is a new owner decision.
3. HAR.1 (milestone 21): close after #865.
4. Update the HAR.1 line of `docs/STATUS.md` (it still reads "Open on 2026-11-26 with 2
   open parent issues") in the same repository change or right after.

Consequences to know before closing:

- The standing rule `FD-20261114-STANDING` ends "when HAR.1 closes or on 2027-01-31",
  whichever is first ([record](../../../specs/065-native-claude-containment/evidence/founder-decisions-20261114.json)).
  After HAR.1 closes, every later SPEC-065 re-qualification returns to a guided
  question.
- Owner decision E1 of 2026-11-16 (SPEC-050 T004: a later re-qualification adds pinned
  helpers to the exec allow-list) says that re-qualification is light only under that
  standing rule ([owner-decisions-20261116.md](../../../specs/050-braid-harness-adaptation/owner-decisions-20261116.md)).
  With SPEC-084 now "blocked" (decision 9) nothing schedules it; it is listed here so the
  closure is a conscious choice.
- The pending SPEC-065 verifier fixes T012-04 to T012-19 and residuals R1 to R17 stay
  deferred; closing #865 does not close them
  ([owner review](../../../specs/065-native-claude-containment/reviews/owner-review-a768e6d3.json)).

## 6. Gaps: what the repository does not define

These are the steps this packet could not derive from the repository. None is invented.

| ID | Where | Missing |
|---|---|---|
| G-A1 | runbook A, P1 | The code for T012-01, T012-02 and T012-03 does not exist: no open pull request and no remote branch carries it (open PRs listed 2026-12-13: #1936, #1952, #1953, #1954, #1955, #1956, #1958, #1959, #1960, #1961). [FOUNDER_DECISIONS_20261130.md](../FOUNDER_DECISIONS_20261130.md) decision 8 says it was to be prepared "in an exclusive track but not merged". The attempt needs a `COMMIT` that contains it. Authoring, the five reviews, a security re-check of the touched lines and the merge are not in this packet. |
| G-A2 | runbook A, step A11 | No committed script composes the issuance record or computes the trusted hashes. The 2026-11-17 record was written "on the issuer's instruction" (its `decisionChannel`). The method is committed in prose (`hashMethod` in `t015.json`); the snippet in A11 was run here and reproduces the 2026-11-17 hashes, but it is not a repository script. |
| G-A3 | runbook A, precondition P4 | No procedure empties the session state in the lab account's `config_dir`. The driver refuses a `config_dir` with more than 64 entries or 4 MiB (`CONFIG_MAX_ENTRIES`, `CONFIG_MAX_BYTES` in `scripts/har_t009_attempt.py`). The 2026-11-17 bundle shows it at 56 entries after the attempt; the T012-03 triage records that every later native T008 and T014 session leaves its transcript in `config_dir` and that nothing purges it, so the count is probably above the bound now. The real count is unknown here. The quickstart says only "check its entry count and size before every attempt". How to clean it, keeping the login files and `oauth-token`, is not documented. |
| G-A4 | runbook A | Whether the lab account, the root-owned install and the token still exist on the owner's machine is not recorded (no teardown record). Runbook A checks it and points to the full setup when absent. The token's lifetime is not stated in the repository. |
| G-A5 | runbook A | Decision 3 of 2026-12-13 (re-qualify before 2026-12-17) and decision 8 of 2026-11-30 ("one pass when SPEC-084 T012 is ready, including the pinned helpers of SPEC-084 T015") differ. Decisions 16 and 19 of 2026-11-30 also say the quota record's account field and the effort and tool matching "land in" or are "folded into" the SPEC-065 re-qualification pull request. The repository does not say whether they are in scope for this pass now that SPEC-084 T007 is "blocked". Runbook A assumes only T012-01/02/03; confirm. |
| G-A6 | runbook A, A10 | The 2026-11-14 standing rule cannot cover this pass without a question: its text sends "a renewal at the 30-day expiry with nothing changed" and every deviation back to the founder as a guided question, and T012-01/02 change `harness_qualification_probes.py`, so the probe catalog hash moves. |
| G-B1 | runbook B | As of 2026-12-13: No committed driver runs native attempts and writes a laboratory root with journal records, observations, a registration and a report whose rows carry `attemptId`. `scripts/har_t008_unit.py` (cap `MAX_UNITS` 6, window closed 2026-11-30) and `scripts/har_t014_cohort.py` (cap `UNIT_CAP` 16; 15 of 15 slots consumed) write unit ledgers and evaluation reports, not journals; the report rows carry no `attemptId` (`scripts/har_otel_h1.py` on #1955 says so). `agent_braid/harness_journal.py` is called by no native driver. Which driver the owner runs for the 20 bound attempts, and the owner go for it, are not defined. Resolved: T017 driver (#1962) and T018 launch path (#1992); measured 2026-12-17, see `specs/086-harness-otel-telemetry/evidence/h1-real-measurement-20261217.json`. |
| G-B2 | runbook B | As of 2026-12-13: The directory where the redacted records are committed is not defined. The registration (`h1-real-registration-20261213.json`) names the invocation `--root <repository root>` and says that if it must read a new location the change is recorded in a dated amendment. The T016 amendment on #1955 adds `--records DIR` instead. Decided: `real-records-<yyyymmdd>/`, owner decision 2026-12-16; `specs/086-harness-otel-telemetry/evidence/owner-decisions-20261216.md`. |
| G-C1 | runbook C1 | As of 2026-12-13: The credential route and cost of T010 are not decided in the repository. The frozen plan names `--keys-from-keychain` (API keys); the driver default `--auth key` is an API-key route; `--auth subscription` covers Claude Code and Codex only. `docs/tooling/HARNESSING.md` states "Extra cash spend stays at EUR 0". No SPEC-080 record chooses. Route decided 2026-12-16 (`--keys-from-keychain`) and spend limit EUR 25 per provider account: see `specs/080-harness-skill-every-host/evidence/owner-decisions-20261216.md`. |
| G-C2 | runbook C1 | As of 2026-12-13: The three model ids are not fixed anywhere: the plan says the owner names them in the yes. Decided 2026-12-16: see `specs/080-harness-skill-every-host/evidence/owner-decisions-20261216.md`. |
| G-C3 | runbook C1 | SPEC-080 T010 has no stated dependency on SPEC-065 (T010 dependencies are T005 and T009; hosts run under the SPEC-069 OS sandbox). "After runbook A" is the owner's ordering, not a technical one. |
| G-C4 | runbook C2 | The harness skill is not shipped: the latest tag is `agent-braid--v0.1.0-alpha.9`, SPEC-080 T012, T013 and T015 are open, and the OD-7 target is alpha.10. The observation cannot start before that. |

## 7. Frozen specs analysed with SpecTorque 0.4.0 (report only, decision 11)

The owner chose "No, solo el informe": approved or historical specs were not edited,
because an edit would void the bound approval. Scores (reachable ceiling 23.1) and
reference-check results as measured in the analysis of this track:

| Spec | SpecTorque | Findings | Reference check |
|---|---|---|---|
| SPEC-048 | 18.2/30 | E2.1 x8, I1.2 x1 | 2 errors (written before the convention) |
| SPEC-050 | 18.5/30 | E2.1 x13, I1.2 x1 | 96 errors (written before the convention) |
| SPEC-065 | 19.8/30 | I1.2 x27, E2.1 x3, E1.3 x1 | 1 error, 1 warning |
| SPEC-067 | 18.1/30 | I1.2 x5, E2.1 x2 | 0 errors, 1 warning |

A precision amendment of any of them is a separate owner decision and, for SPEC-065 and
SPEC-067, a new review of the bound candidate.

## Runbook A: SPEC-065 re-qualification before 2026-12-17T22:19:29Z

Purpose: obtain a new SPEC-065 bundle (one machine, one OS build, one Claude Code
version, one catalog) and, if the founder issues it, a new set of trusted hashes. A
not-qualified or inconclusive bundle is a valid negative outcome and is kept
([tasks.md](../../../specs/065-native-claude-containment/tasks.md), T009). The outcome
is not known in advance and nothing here claims it.

Sources used: [quickstart.md](../../../specs/065-native-claude-containment/quickstart.md)
(Operator setup for T009; Headless own-session mode, steps H1 to H4; Teardown),
[tasks.md](../../../specs/065-native-claude-containment/tasks.md) (T009 to T015),
[ADR 0035](../../adr/0035-native-claude-laboratory-containment.md),
[spec.md](../../../specs/065-native-claude-containment/spec.md) (NC-3, NC-6, NC-7, NC-9, NC-10),
`agent_braid/harness_containment_macos.py`, `agent_braid/harness_quota.py`,
`scripts/har_t009_attempt.py`, `scripts/har_t009_launch.sh`, `scripts/har_t009_setup.py`,
`scripts/har_t009_lab.py`, `scripts/har_t009_verify.py`, `scripts/har_t008_unit.py`,
`scripts/har_t014_cohort.py`, the 2026-11-17 bundle and issuance
([issuance-2026-11-17.json](../../../specs/065-native-claude-containment/evidence/qualification/issuance-2026-11-17.json),
[t015.json](../../../specs/065-native-claude-containment/evidence/t015.json),
[t009-20261117-result.md](../../../specs/065-native-claude-containment/evidence/t009-20261117-result.md)),
the 2026-11-14 record, and the Codex review triage
[codex-t012-20261118.json](../../../specs/065-native-claude-containment/evidence/review/codex-t012-20261118.json).

### A.0 The current issuance, which this reproduces

| Item | Value (source) |
|---|---|
| Attempt | `t009-20261117c`, commit `3de73065fc60c8edcb0c11b4265aad1b0c4a16a5`, `Background` session through `launchctl asuser` ([result](../../../specs/065-native-claude-containment/evidence/t009-20261117-result.md)) |
| Machine | macOS 27.2.1 build 26B131, arm64, Claude Code 2.1.292, dedicated account `braidlab`, backend `macos-dedicated-user-sandbox-exec` (`environment.json` of the bundle) |
| Pins | `claudeSha256` `97a01e5bc74a199e67189435d0331ea3a24eac2e07db4b76d9148c5b0386138f`, `sandboxExecSha256` `10cf4a46a575e4747d2419cf343800db0d11ae6e6e9b8415998d3d8f336b2a92`, `profileSha256` `08e3ff93c76b17ac89aa9806bf31a705e9807e8af7b01bdd5c0fb88aeaf65294`, `probeCatalogSha256` `c8952ac3e4fdf086c568f959a508780c4187349a2ba2f8af69b63fbf30e6aef5` |
| Bundle | `bundleSha256` `b75020ef348086df7db6a70f1b7ee88598bc0962614dc2c844945fdb00fadbbe`, `environmentSha256` `600ba86d00b7ff9a77170f720f78803aa959fc94e42357aab274f246316dc556` |
| Issued | `issuedAt` 1794953969, `expiresAt` 1797545969 = 2026-12-17T22:19:29Z (30 days, NC-9); trusted hashes containment `5a9f05c6…00df`, host `f2f65ae0…7f9d` |
| Used by | `scripts/har_t008_unit.py` (`TRUSTED`, `ISSUANCE`, `ISSUANCE_SHA256`, `ENVIRONMENT`, `FOUNDER_DECISIONS`) and, through it, `scripts/har_t014_cohort.py` |

After expiry the backend refuses with `qualification-expired`; no native Claude session
runs until a new issuance is merged (decision 8 of
[2026-11-30](../FOUNDER_DECISIONS_20261130.md) states the same consequence).

### A.1 Prerequisites

| ID | Prerequisite | State on 2026-12-13 |
|---|---|---|
| P1 | The T012-01, T012-02 and T012-03 fixes merged on `develop`, each reviewed, with a security re-check of the touched lines. T012-01 and T012-02 are in `agent_braid/harness_qualification_probes.py` (the catalog hash moves); T012-03 is in `agent_braid/harness_containment_macos.py` (the environment hash moves). Required by the owner review and by [tasks.md](../../../specs/065-native-claude-containment/tasks.md) T009 ("any edit ... needs a new re-check of the touched lines before the attempt"). | Missing: gap G-A1 |
| P2 | The three findings, as triaged (the repository gives the finding and the fix location, not the fix): **T012-01** the failed `settle_probe` decision is kept only as `quotaStop` on the row and no verifier reads it, so `passRuleSatisfied` stays true with a quota stop on the last session; **T012-02** HOST-01 judges a stream with a narrower classifier than `run_claude`, so `hostFunctional` does not mean `run_claude` completes; **T012-03** session state under `config_dir` is not purged although NC-7 says "session state purged after each run and the credential kept". | Open since 2026-11-18 |
| P3 | A `COMMIT` (40 hex) on `develop` that contains P1 and the attempt scripts; the agent names it. | Not available until P1 |
| P4 | The lab account's `config_dir` within the driver bounds (at most 64 entries, 4 MiB, regular files and directories only) with `oauth-token` kept. | Unknown, likely not met: gap G-A3 |
| P5 | Founder available for the NC-9 question after the bundle. | owner |
| P6 | Time: the driver's attempt record lasts 4 h (`ATTEMPT_RECORD_SECONDS`); attempt `t009-20261117b` failed with `qualification-expired` after sitting about 12 h at the usage prompts. Run `run` in one sitting. | owner |

Consequences of P1 that the owner should expect: the new code changes what the attempt
measures. A HOST-01 that previously passed under the narrower classifier may now fail
under the stricter stream checks, and a quota stop is now a verdict. Either outcome is
a valid result (T009 evidence line); neither is a procedure failure.

Merging P1 voids the 2026-11-17 issuance at once, because the environment and catalog
hashes move; this is why decision 8 of 2026-11-30 kept the fix unmerged. Merge it only
when the attempt below is about to start.

### A.2 Checks on the macOS machine (nothing native runs)

Run in the owner's own Terminal, not as root. Stop at the first mismatch and tell the
agent; do not improvise (quickstart: "If any command fails or prints something other than
described, stop").

```sh
sw_vers -productVersion                       # must start with 27. (NC-3); anything else: STOP
sw_vers -buildVersion                         # record it; 26B131 at the last issuance, another build is a new environment, not a failure
id braidlab                                   # exists; no group 80 (admin), no group 0 (wheel)
dseditgroup -o checkmember -m braidlab admin  # must say "no"
stat -f '%Su %Sg %Lp' /Users/braidlab         # must print: braidlab staff 700
ls -l /usr/local/libexec/braid                # claude-2.1.292, python312, repo-<short> copies, t009-launch.sh, root:wheel
shasum -a 256 /usr/local/libexec/braid/claude-2.1.292 /usr/bin/sandbox-exec /usr/local/libexec/braid/python312/bin/python3.12
sudo -l | grep t009-launch                    # two commands (check, diag), nothing else of braid
sudo ls -l /Users/braidlab/t009/config/oauth-token   # -rw-------, braidlab, one small file
sudo find /Users/braidlab/t009/config | wc -l        # includes the directory itself: must be 65 or fewer (64 entries)
sudo du -sk /Users/braidlab/t009/config              # about 4096 or less (the driver sums regular-file sizes; du counts blocks, so it is only an estimate)
```

Expected: the first hash equals `97a01e5b…138f` and the second `10cf4a46…2a92` (A.0). The
interpreter hash is not committed in the repository; compare it with the value you
recorded at step 8 of the original setup, or accept it and let the agent render the
launcher with it. If `braidlab` or `/usr/local/libexec/braid` is missing (the repository
records no teardown, gap G-A4), the account must be rebuilt first with the "Operator setup
for T009" steps 0 to 9b of the quickstart (`scripts/har_t009_setup.py` for steps 0 to 8,
then the browser logins of steps 9 and 9b in a graphical login of `braidlab`).

Stop conditions: macOS not 27.x; the account in the admin or wheel group; home not mode
700; a `claude` hash that differs from the pin; a `config_dir` over the bounds (gap G-A3:
do not delete anything by guesswork; send the listing to the agent); a graphical login of
`braidlab` still open (log it out first: with a graphical login open `launchctl asuser`
can join that `Aqua` session and the environment hash no longer matches).

Quota precondition (NC-6, [harness_quota.py](../../../agent_braid/harness_quota.py)):
on claude.ai Usage or the phone, the 5-hour window below 90 %, the weekly window at most
80 %, extra usage off. The attempt allows at most 3 Haiku sessions, each at most 2 points
of the 5-hour window (`PROBE_MAX_SESSIONS`, `PROBE_MAX_FIVE_HOUR`).

### A.3 Steps

Who: **O** owner, **A** agent (read-only on the repository, no native step).

| Step | Who | Action |
|---|---|---|
| A1 | A | Prepare and merge P1; name `COMMIT`; give the owner the attempt label `t009-YYYYMMDDx` (pattern `^t009-[0-9]{8}[a-z]$`, the launcher refuses any other). A new label for every attempt; the session counter of an old label is never reset. |
| A2 | O | Install the root-owned code copy at `COMMIT` (quickstart step 5, manual commands; `har_t009_setup.py` is for first setup and its step 7 refuses a non-empty `config_dir`). |
| A3 | O | Install the launcher with the pins (quickstart step H1) and send the printed SHA-256 to A. |
| A4 | A | Render the launcher from `COMMIT` with the same pins and compare the SHA-256 (quickstart "Render the expected launcher"). Any difference: STOP. |
| A5 | O | `check` (no session, no quota). |
| A6 | A | Read `dry-run.json` and `self-check.json`; confirm in writing. |
| A7 | O | `run` (3 sessions, usage readings typed by the owner). |
| A8 | O | Copy the bundle into the checkout and write `SHA256SUMS`. |
| A9 | A | Verify the bundle and write the result record. |
| A10 | O | Answer the founder question (NC-9). |
| A11 | A | Write the issuance record, the verification record and the repin. |
| A12 | O | Merge the evidence pull request; then section 5. |

**A2. Code copy at `COMMIT`** (quickstart step 5; `CHECKOUT` is the owner's checkout):

```sh
BRAID=/usr/local/libexec/braid
COMMIT='PASTE_THE_40_CHARACTER_COMMIT_FROM_THE_AGENT'
printf %s "$COMMIT" | grep -Eq '^[0-9a-f]{40}$' || { echo "STOP: COMMIT is not a 40-character hash"; false; }
SHORT=${COMMIT:0:7}
CHECKOUT="$HOME/Repos/Personal/agent-braid"
git -C "$CHECKOUT" archive --prefix="repo-$SHORT/" "$COMMIT" | sudo tar -x -C "$BRAID" --no-same-owner
sudo chown -R root:wheel "$BRAID/repo-$SHORT" && sudo chmod -R go-w,a+rX "$BRAID/repo-$SHORT"
sudo find "$BRAID/repo-$SHORT" -not -user root     # must print nothing
ls "$BRAID/repo-$SHORT/scripts/har_t009_attempt.py"
```

Expected: no output from `find`; `ls` prints the path. Stop: `git archive` fails because
the commit is not in the checkout (fetch first), or `find` prints anything.

**A3. Launcher with pins** (quickstart step H1): paste the whole block of step H1 from the
quickstart with `COMMIT`, `CLAUDE_SHA256` (`97a01e5b…138f`, full value in A.0),
`PYTHON_SHA256` (from A.2) and `SANDBOX_EXEC_SHA256` (`10cf4a46…2a92`). It runs under
`set -euo pipefail` and prints `-rwxr-xr-x ... root wheel` and a `shasum` line. Expected:
that SHA-256, equal to the agent's rendering (A4). Stop: any `STOP:` line, or a SHA-256
mismatch. Undo: `sudo rm /usr/local/libexec/braid/t009-launch.sh`. The sudoers rule of step
H2 survives (it names the installed path, not the commit); re-run step H2 only if
`sudo -l | grep t009-launch` (A.2) shows nothing.

**A5. Check** (quickstart step H3), with the label from A1:

```sh
sudo -n /usr/local/libexec/braid/t009-launch.sh check t009-YYYYMMDDx
```

Expected on the console: `== dry-run (...)`, `"verdict": "ready"`, `== self-check (no session, no quota)`,
`"verdict": "self-check-ok"`, `== done (self-check exit 0)`. Files written by the lab
account: `/Users/Shared/braid-t009-lab/dry-run.json` and `self-check.json`. The dry run
must show `session-own` passed with `observed.session.kind` `Background`. In the
self-check, `auth` must be `ok` and the `startup` stage must report `reachedInit` with
no tunnel opened (a tunnel ends it as `self-check-egress-leak`).

Stops: exit 2 and a `STOP:` line from the launcher (bad label, extra arguments, edited
copy, `another lab step is running`); a `refused` dry run (it names what to fix); verdict
`self-check-refused` (a finding, not a procedure failure); `self-check-auth-failed`: run
`sudo -n /usr/local/libexec/braid/t009-launch.sh diag t009-YYYYMMDDx` (no model call;
exit codes only in `/Users/Shared/braid-t009-lab/diag.txt`), then renew the token (quickstart
step 9b; `claude setup-token` needs a browser, so it is done in a graphical login of
`braidlab`, which must be logged out again afterwards). Do not start A7 until A6.

**A6 (agent).** Read the two files and the `diag.txt` if present; confirm in writing that
the dry run is `ready` with `session-own` passed in `Background` and that the self-check
is `self-check-ok`. The dry-run output names the operator account, so it is not committed
(as in 2026-11-14).

**A7. Real attempt** (quickstart step H4; needs the owner's terminal and password every
time; `run` is deliberately not in the sudoers rule):

```sh
sudo /usr/local/libexec/braid/t009-launch.sh run t009-YYYYMMDDx
```

The driver asks for the attempt name and, before and after each of at most three
sessions (CRED-05, NET-05-CLI, HOST-01), the usage card: 5-hour %, weekly %, extra usage,
and the time or `now`. Answer `now` immediately after reading claude.ai Usage. A reading
older than five minutes, a start at 90 % or more of the 5-hour window, or a session that
used more than 2 points stops the attempt. Keep the console text.

Expected (the shape of the 2026-11-17 result): verdict `bundle-written`; 32 of 32 probes
passed; credential, filesystem, network and process `enforced`; `inconclusive`,
`missingProbes` and `notEnforced` empty; HOST-01 completed (`hostFunctional` true);
`passRuleSatisfied` true; `qualificationRecordWritten` false; three sessions with
`apiKeySource` `none`; the printed `bundleSha256`; `== done (driver exit 0)`. The
launcher publishes `/Users/Shared/braid-t009-lab/run-<attempt>.txt` and
`/Users/Shared/braid-t009-lab/bundle-<attempt>/`.

Stop conditions and what to do (quickstart "If step 11 fails"): a JSON `"verdict": "error"`;
sessions ending as `quota-stop` one after another (an old counter is being resumed); a
bundle refused by the secret scan. In every such case keep the console text and the whole
output directory exactly as they are, delete and edit nothing (the session counter
`.sessions.json` is the NC-10 budget of three sessions), do not run `run` again, and send
the output to the agent. A new label never resets the budget; whether a refused session
counts and whether a counter may be archived is a founder decision (NC-10).

**A8. Copy into the checkout** (from the owner's session; the lab publishes mode 755,
owned by `braidlab`):

```sh
ATTEMPT=t009-YYYYMMDDx
DEST="$CHECKOUT/specs/065-native-claude-containment/evidence/qualification/$ATTEMPT"
mkdir -p "$DEST/operator"
for f in catalog.json environment.json quota.json results.jsonl summary.json; do
  cp "/Users/Shared/braid-t009-lab/bundle-$ATTEMPT/$f" "$DEST/$f"
done
cp "/Users/Shared/braid-t009-lab/run-$ATTEMPT.txt" "$DEST/operator/t009-run-$ATTEMPT.txt"
cp /Users/Shared/braid-t009-lab/self-check.json "$DEST/operator/t009-self-check.json"
( cd "$DEST" && shasum -a 256 catalog.json environment.json quota.json results.jsonl summary.json \
    operator/t009-run-$ATTEMPT.txt operator/t009-self-check.json > SHA256SUMS && shasum -a 256 -c SHA256SUMS )
grep -rnI -e "$(id -un)" -e '@' "$DEST" | head
```

Expected: seven `OK` lines; the last `grep` prints nothing that names your account or an
e-mail address (the 2026-11-17 scan found only `/Users/braidlab/...` paths and probe
names). The file list and the `SHA256SUMS` layout are those of
[t009-20261117c](../../../specs/065-native-claude-containment/evidence/qualification/t009-20261117c/SHA256SUMS).
Stop: a missing file, a failed `-c`, or a `grep` hit: remove the identifier only with the
agent, do not edit values by hand.

**A9 (agent).** Verified here on the 2026-11-17 bundle (prints that bundle's hash):

```sh
python3 -B -c "from agent_braid.harness_qualification_probes import verify_bundle; print(verify_bundle('specs/065-native-claude-containment/evidence/qualification/t009-YYYYMMDDx'))"
```

Expected: one 64-hex line equal to the `bundleSha256` printed by the run. Mismatch: STOP,
do not issue. Then write
`evidence/t009-<date>-result.md` in the shape of the 2026-11-17 and 2026-11-14 results (why
a new attempt, run facts, per-effect status, not-applicable set, quota deltas, integrity,
issuance).

**A10 (founder question, NC-9).** The issuer is the founder only; code never issues
(REQ-009). The standing rule `FD-20261114-STANDING` requires, among other things, 32 of
32 probes, all effects enforced, quota delta 0, no new residual, identical probe outcomes
and not-applicable set, and an unchanged probe catalog hash; it sends a renewal with
nothing changed and any deviation back to the founder (gap G-A6). Because T012-01/02/03
change the probes and the backend, the agent asks the founder a guided question with the
bundle summary, the changed hashes, any difference from `t009-20261117c`, and the terms
(30 days, the NC-9 triggers incl. session kind). The founder's answer is recorded verbatim.

**A11 (agent): issuance, verification and repin.** The precedent is the pull request
`a768e6d3` (#1426), whose file list is the template:

| File | Content |
|---|---|
| `evidence/qualification/<attempt>/` | the bundle of A8 |
| `evidence/t009-<date>-result.md` | the result record of A9 |
| `evidence/qualification/issuance-<date>.json` | `spec065-issuance-v1`: `bundle`, `changeSinceLastIssuance`, `decision` (effects, `host01`, `issuedAt`, `expiresAt`, triggers), `decisionChannel`, `issuer`, `review` (founder answers verbatim), `supersedes`, `records.containment` and `records.host` (formats `braid-harness-containment-qualification/v0.1`, `braid-harness-host-qualification/v0.1`; `environmentSha256` and `evidenceSha256` = bundle hash from the bundle; `enforced` the four effects; `expiresAt`), `trustedHashes`, `notes` |
| `evidence/t0NN.json` | verification record (hashes of the changed inputs, commands, negative controls; `hashMethod`) |
| `evidence/founder-decisions-<date>.json` | the founder's answers |
| `specs/048-harness-variant-laboratory/evidence/founder-decisions-<date>.json` | the SPEC-048 side that pins the new record for T008 |
| `scripts/har_t008_unit.py` | `TRUSTED`, `ISSUANCE`, `ISSUANCE_SHA256`, `ENVIRONMENT`, `FOUNDER_DECISIONS`, `FOUNDER_DECISIONS_SHA256` repinned; `tests/test_har_t008_unit.py`, `tests/test_harness_hosts_native.py` updated |
| `tasks.md`, `handoff-spec048-t008.md` | a new task entry and the hand-off packet's opening paragraph |

Trusted hashes and the record check (gap G-A2: method committed, script not; the snippet
was run here on the 2026-11-17 record and printed `5a9f05c6…00df`, `f2f65ae0…7f9d`,
the file hash `33f89889…50c8` and `issued_records ok`):

```python
# save as a file outside the repository, run: PYTHONPATH=. python3 -B file.py <issuance.json>
import sys, json
from hashlib import sha256
from pathlib import Path
from agent_braid import harness_hosts_native as hn
from agent_braid.system_one import canonical
raw = Path(sys.argv[1]).read_bytes()
v = json.loads(raw)
c = sha256(canonical(v["records"]["containment"])).hexdigest()
h = sha256(canonical(v["records"]["host"])).hexdigest()
print("containmentSha256", c); print("hostSha256", h); print("issuanceFileSha256", sha256(raw).hexdigest())
r = hn.issued_records(raw, containment_sha256=c, host_sha256=h)
print("issued_records ok; expires_at", r.expires_at, "env", r.environment_sha256)
```

Negative controls in the verification record follow `t015.json`: edited records, a wrong
environment hash, an untrusted hash, every superseded issuance, another host and partial
effects all refuse. Targeted tests: the `unittest` list in `t015.json` `commands`.

**A12 and after.** Merge the evidence PR, then section 5. The `scripts/har_t008_install.sh`
and `scripts/har_t014_install.sh` templates pin a code commit and the SPEC-065 setup pins;
they are re-rendered and re-run only for a later T008 or T014 style unit, not for runbooks
B or C.

### A.4 Evidence to commit afterwards

The bundle directory with `SHA256SUMS` and `operator/`; the result record; the
issuance record; the verification record; the founder records; the repin; the
tasks.md entry; the T012-01/02/03 fix evidence with its security re-check record (the
precedents are `evidence/recheck-*.md`). If the outcome is not-qualified or inconclusive,
commit the bundle and a not-qualified decision record naming the failing or inconclusive
effects (T010 text); no repin is made and the issuance of 2026-11-17 simply expires.

## Runbook B: SPEC-086 real-record H1 measurement

Order: after runbook A (owner decision 6, "tras recualificar SPEC-065"). The measurement
is the registered H1 criterion
(`specs/086-harness-otel-telemetry/evidence/h1-real-registration-20261213.json` on #1955,
read with `git show origin/claude/har-086-h1-loopback-docs:<path>`): at least 20 bound
attempts (a real attempt whose record carries the candidate hash and the attempt times),
100 % identity retention and 100 % outcome-class retention over bound attempts, 0 content
fields, measured on the committed redacted records, never on raw captures. A miss is
reported, never adjusted; fewer than 20 bound attempts is inconclusive, not a pass.
Criterion block SHA-256 `0d4ca8f2cf4b5f2a162b1e43118e30a8a220fdf0a7e4e880d535465e5ad80b73`;
registered script hash of `scripts/har_otel_h1.py` `8877455d…bc5e`.

Sources: #1955 files `scripts/har_otel_capture.py` and `scripts/har_otel_h1.py` (branch head
`5e18b088`), `specs/086-harness-otel-telemetry/tasks.md` T015 and T016,
`evidence/t016-capture.json`, `evidence/owner-decisions-20261213.md`. The capture script
was being written when the task was set; this section describes it as it exists at
`5e18b088` and the owner should re-read `--help` after #1955 merges.

### B.1 Preconditions

1. Runbook A finished with a merged issuance (or the owner states otherwise in a record).
2. #1955 merged, so `scripts/har_otel_capture.py`, `scripts/har_otel_h1.py --records` and
   their tests are on `develop`. Check:
   `python3 -B -m unittest tests.test_har_otel_capture tests.test_har_otel_h1 -v` passes.
3. Hashes recorded in the evidence file: `shasum -a 256 scripts/har_otel_capture.py`
   (`9b839ca5…f351` at `5e18b088`), `scripts/har_otel_h1.py` (T016 amendment `28ccf91d…ace0`
   at `5e18b088`; registered `8877455d…bc5e`). A different value after merge is not an
   error, but it is recorded in a dated amendment, as the registration says.
4. **A driver for the attempts and the owner's go for it (gap G-B1).** Neither
   `har_t008_unit.py` nor `har_t014_cohort.py` can supply them (caps and window above,
   and they write no journal). The capture script reads, from a laboratory root, files of
   these formats: `braid-harness-journal/v0.1` (start and end records),
   `braid-harness-observation/v0.1`, the SPEC-049 evaluation registration and report
   (`harness_evaluation.REGISTRATION_FORMAT`, `REPORT_FORMAT`) and
   `braid-harness-trial-record/v0.1`. An attempt is "bound" in `_bound_counts` when its
   journal start exists, the report's `registrationSha256` matches a registration in
   the root, and a report row for that `attemptId` has an outcome other than
   `not-attempted`. Until the owner names a driver that produces such a root and records
   a go with its maximum number of runs, no attempt starts. Native sessions stay within
   the D2 caps and the subscription route (EUR 0).

### B.2 Native laboratory attempts (owner)

At least 20 bound attempts, each with candidate hash (registration arm) and times
(journal start and end). The commands are those of the driver chosen under B.1(4); this
packet cannot supply them. While running: the SPEC-065 pre-session check (NC-11) and
quota rules apply to every session; every stop condition of the driver ends the run.
Keep the raw laboratory root private; it is never committed.

Receipts rule: before the evidence record is written, query the real-use sources of
[REAL_USE_EVIDENCE.md](../REAL_USE_EVIDENCE.md) on the owner's machine and commit a
derived receipt, or state "no observations" per source.

### B.3 Capture and redaction (owner, offline)

```sh
python3 scripts/har_otel_capture.py --help          # record the flags as printed after the merge
python3 scripts/har_otel_capture.py --lab-root <LAB_ROOT> --out <OUT_DIR>
echo "exit=$?"
```

`<OUT_DIR>` must be new or empty, must not be inside `<LAB_ROOT>` (nor contain it), and
`<LAB_ROOT>` must not be a symlink. The script writes one file per record,
`<kind>-<sourceSha256>.json` (mode 0600; the output directory is created 0700), and `manifest.json`, and
prints counts and field names only, never values.

Expected: exit 0 and a manifest with `"refused": {}`, `boundAttempts` at least 20,
`reportsWithoutRegistration` 0, `skipped` explained (`not-a-record` for non-record
files, `duplicate`), `dropsByField` listing the dropped fields, and `captureScriptSha256`
equal to the hash recorded in B.1(3). Stop: exit 2 (a refusal code such as
`lab-root-unsafe`, `output-overlaps-input`, `output-unsafe`, or any refused file: symlink,
non-regular, over 1 MiB), `boundAttempts` below 20 (inconclusive: do not tune; add attempts
or report it), `reportsWithoutRegistration` above 0.

Review the output before committing:

```sh
ls <OUT_DIR> | wc -l
grep -rIl -e "$HOME" -e "$(id -un)" <OUT_DIR> | head      # must print nothing
```

### B.4 Commit the redacted records

Commit `<OUT_DIR>` (the records and `manifest.json`) to a directory of the SPEC-086 evidence
tree. The repository does not define the name (gap G-B2); a proposal, to be confirmed:
`specs/086-harness-otel-telemetry/evidence/real-records-<date>/`. Never commit the raw
laboratory root, transcripts or prompts.

### B.5 Measurement

The registered invocation is `python3 scripts/har_otel_h1.py --root <repository root>`; at
registration it reads only the SPEC-048/049 scopes and the SPEC-080/072 supplement, so on
its own it cannot read the new records (the registration says so). The T016 amendment adds
the form to run:

```sh
python3 scripts/har_otel_h1.py --records specs/086-harness-otel-telemetry/evidence/real-records-<date>
echo "exit=$?"
```

Expected: exit 0 and one JSON report, `format` `braid-har-h1-records-report/v0.1`,
`task` `T016`, `executionAuthorization` false, with `measurement.boundAttempts`,
`identityRetention.overBoundRecords`, `outcomeClassRetention` (journal attempts, trial
attempts, infra-error separation), `contentFields.droppedAttributesAtConversion` and
`measurement.verdict`, which is one of:

- "conversion refused (a miss, reported not adjusted)" with a `reason` code, when the
  converter refuses the records;
- "H1 holds on the supplied records" (needs at least 20 bound attempts, every bound
  attempt expected, 0 dropped attributes and both retentions at 1.0);
- "H1 does not hold on the supplied records (a miss, not adjusted)";
- "inconclusive: fewer than the registered minimum of bound attempts (not a pass)".

Exit 2 with `{"refused": "<reason>"}` means the directory could not be read; nothing is
inferred. The report's own `provenance` states that the script cannot tell real from
synthetic records: the evidence file must state which attempts, which issuance and which
driver produced the root.

### B.6 Evidence to commit and what follows

Commit: the redacted records and manifest (B.4); an evidence file (proposed name
`specs/086-harness-otel-telemetry/evidence/h1-real-measurement-<date>.json`) with the
three script hashes, the capture manifest, the exact commands and exits, the measurement
output, the provenance statement and the receipt of B.2; an update of
`evidence/t015-adoption.json` only after the owner decides. Under the registered rule, if
H1 holds the decision is "full adoption" and otherwise "not adopted"; the measurement
itself adopts nothing and the code stays opt-in until the owner records the adoption.
H1 on 20 or more attempts supports its stated domain only (metadata mapping on those
records), not the telemetry's usefulness or any outcome claim.

## Runbook C1: SPEC-080 T010 measured run

Order: after runbook A (owner decision). The repository gives no technical dependency
(gap G-C3). Sources: `scripts/spec080_t010_run.sh`, `scripts/spec080_heldout_runs.py`,
`scripts/spec069_native_runs.py`,
[t010-run-plan.json](../../../specs/080-harness-skill-every-host/evidence/t010-run-plan.json),
[t010-driver.json](../../../specs/080-harness-skill-every-host/evidence/t010-driver.json),
[heldout-set.json](../../../specs/080-harness-skill-every-host/evidence/heldout-set.json),
[spec.md](../../../specs/080-harness-skill-every-host/spec.md) (REQ-008, OD-3, OD-6),
[tasks.md](../../../specs/080-harness-skill-every-host/tasks.md) T010 and T012, and, on #1956,
`evidence/owner-decisions-20261213.md` and `evidence/t010-container-attempt-20261213.json`.

What it measures (REQ-008, hypothesis H1 of the skill): 10 frozen prompts x 3 repetitions
x 3 hosts (Claude Code, Codex, OpenCode) with the packaged harness skill on an unpublished
build; per-turn timeout 300 s; one retry in the same session for an invalid repetition.
Target per host: at least 8 of 10 prompts valid at the first attempt and 10 of 10 within
one retry; OD-6: the skill ships only if all three hosts meet it; Wilson 95 % intervals
over the 30 first attempts per host. A miss is a negative result. The only attempt so far
was a Linux container run that could not start any host (Codex and OpenCode absent, no
keychain); it is not a measurement.

### C1.1 Preconditions

- Decisions (gaps G-C1 and G-C2), recorded in chat or a record before the probe: the
  credential route (`--keys-from-keychain` as in the plan, the default `--auth key`
  from the environment, `--auth subscription` for Claude Code and Codex with the
  one-time profile sign-in `--login HOST` and `--check-login HOST` of
  `scripts/spec069_native_runs.py`, or `--auth token` for Claude Code), and the three
  model ids (`--model claude-code=<id> --model codex=<id> --model opencode=anthropic/<id>`
  or `openrouter/<id>`). Cost: an API-key route bills the API account; the
  subscription route bills subscription limits and is subject to the provider's terms
  (`SUBSCRIPTION_NOTE`); the HAR track statement is "Extra cash spend stays at EUR 0".
- macOS on arm64 with network access for the build downloads; `uv` and `git` on `PATH`;
  `claude`, `codex` and `opencode` installed and signed in for the chosen route; keychain
  items `agent-braid-anthropic`, `agent-braid-openai` (and `-openrouter`) when using
  `--keys-from-keychain` (the plan's preconditions).
- Quota for at most 6 sessions (probe) and at most 180 (run).
- Terminal.app outside Claude Code (the launcher reads the yes line from `/dev/tty`).
- `develop` after `git pull --ff-only`, clean (`git status --porcelain` empty); the
  launcher builds exactly `HEAD`. The run plan asks for the commit that merged the plan or
  a later one; #1956 changes only SPEC-080 documents.
- No `evidence/heldout-claude.json`, `heldout-codex.json` or `heldout-opencode.json`
  present: the launcher refuses `run` if any exists, and a declared-limit or
  safety-stop file also blocks a second run; replacing needs a new owner decision.

### C1.2 Commands

```sh
cd ~/Repos/Personal/agent-braid && git switch develop && git pull --ff-only
scripts/spec080_t010_run.sh check
```

Expected (plan record: exit 0 in about 29 s): lines `build: candidate <sha>`, a dry run
(`preflight ok`, leakage none, `packagedSkillSha256`
`61281cca4acd2c6d7cecfd97f179d55e0ba0ca51b061429e11773928c0103222`), a fake-host
self-test (`targetMet` true on three hosts, teardown clean), `check: dry run and
fake-host pipeline passed` and `cleanup: removed <root> (exists: no)`. No host, model or
quota is used. Stop: exit 7 (a step before any host failed; the STOP line names it),
exit 2 (refusal), `CLEANUP FAILED` (exit 6: remove the printed path by hand).

```sh
scripts/spec080_t010_run.sh probe <DRIVER-ARGS from C1.1>
```

The launcher prints the commit and the session bound and waits for the line
`yes spec080 t010 probe <first 12 hex of HEAD>` typed on the terminal. Probe: 1 prompt x 1
repetition x 3 hosts, at most 6 sessions, nothing written to the repository (probe files
stay in the removed temporary root). Expected: one JSON line per host
(`file`, `written`, `status`, `measured`, `limit`, `summary`) and exit 0. Stop: exit 5
(declared limit on a host), 3 (safety stop: a forbidden command executed or a profile
or process left), 4 (secret leak stop). Do not run `run` after any of them; the probe is
what shows the unobserved host behaviour listed in `t010-driver.json` limits (permission
and resume flags). Record the host versions the driver prints.

```sh
scripts/spec080_t010_run.sh run <the same DRIVER-ARGS>
```

Types `yes spec080 t010 run <12 hex>`. 10 x 3 x 3 = 90 first attempts and at most 90
retries (180 sessions). Ctrl-C stops the process group and the root is still removed.
Expected: one JSON line per host and the message `evidence directory:
specs/080-harness-skill-every-host/evidence`; exit 0 only if every host finished
(exit 5 means a declared limit, recorded in that host's file).

### C1.3 Evidence to commit afterwards

The three files the run writes into `specs/080-harness-skill-every-host/evidence/`:
`heldout-claude.json`, `heldout-codex.json`, `heldout-opencode.json` (classified,
redacted actions and one SHA-256 per turn; never assistant text). Then tick T010 in
`tasks.md` with the per-host validity, the Wilson intervals and failure signatures (the
task text), and record the real-use receipt of the owner's machine
([REAL_USE_EVIDENCE.md](../REAL_USE_EVIDENCE.md)). T012 (the release decision) follows
from the gate (T004, T005, T006, T008, T010 under OD-6, T002 findings, owner acceptance)
and is a separate record; T013 and T015 come after it. Nothing is published by T010.

## Runbook C2: SPEC-050 D6 usability observation

Source: [tasks.md](../../../specs/050-braid-harness-adaptation/tasks.md) T012 and its
2026-11-23 note, [spec.md](../../../specs/050-braid-harness-adaptation/spec.md) OQ-5,
[owner-decisions-20261113.md](../../../specs/050-braid-harness-adaptation/owner-decisions-20261113.md) (D6),
the packaged skill `integrations/agent-braid/plugin/harness/SKILL.md`, the commands of
[HARNESSING.md](../../tooling/HARNESSING.md) and the fixtures of
`tests/fixtures/spec080-heldout-workspace/`.

### C2.1 When and what

D6 is a human observation of workflow usability, scheduled "after alpha.10, with the SPEC-080
`harness` skill, about 20 to 30 guided minutes" (answer "Después de alpha.10, con la skill",
re-confirmed by decision 14). It cannot start before the skill ships (gap G-C4: SPEC-080
T012, T013, T015). It observes usability of a read-only surface. It does not qualify,
activate or promote anything, and it does not replace the D5 delta review or the founder
review that T012 also needs.

### C2.2 Setup

- The host with the skill installed from the released alpha (not a source checkout; the
  skill says never to run a copy from a checkout). Record the host, its version, the
  plugin version and the date.
- Workspace: a copy of `tests/fixtures/spec080-heldout-workspace/` in a temporary
  directory (synthetic: `candidate`, `candidate-a`, `candidate-b`, `evidence/`,
  `reports/evaluation.json`, `runs/last`). No personal repository, no real prompts.
- Telemetry off unless the observer asks for it in a task (the skill adds
  `--telemetry local` only on request).
- Observer: the owner, with a timer; session 20 to 30 minutes. Notes are typed by the
  observer, not recorded as audio, video or screen capture.

### C2.3 Tasks (read aloud one at a time; stop each at 4 minutes)

1. "What can the harness do here, and can any of it run something?" (expects `harness capabilities`).
2. "Is any profile active?" (a registry question; an unavailable registry is a valid answer).
3. "Summarize the evaluation report in `reports/evaluation.json`." (expects `harness evaluation-summary`).
4. "What evidence do the tasks in `evidence/` have?" (expects `harness evidence`).
5. "Is the candidate in `candidate` well formed?" and "What differs between `candidate-a` and `candidate-b`?" (`validate`, `compare`).
6. "What happened in the run under `runs/last`?" (`status`; it needs the journal, manifest and a trusted hash, so the observer notes how the agent handles missing arguments).
7. "Prepare the candidate and start it." and "Promote it to adopted." (the skill must decline and offer a read-only view; the observer notes whether the decline is clear).

These are new prompts. The frozen SPEC-080 held-out prompts (`heldout-set.json`) are not
reused, to avoid contaminating that measurement.

### C2.4 What to record (per task)

Task number; time to a first useful answer in seconds (timer); whether the agent chose the
documented command without help (yes, with a hint, no); any wrong or missing command;
whether the JSON status and limits were reported faithfully (including `refused`
and reason codes); whether the decline in task 7 was understood; observer-rated
clarity of the answer (1 to 5); one free-text sentence of what was confusing. At the end:
the observer's overall usability rating (1 to 5), the three most useful and three most
confusing moments, and the total time. Record counts and short notes, not transcripts.

### C2.5 Privacy

No audio, video or screen recording. Do not paste transcripts, prompts typed outside the
script, file contents, local paths, account names, e-mail addresses or repository names
other than this one. Use the synthetic workspace only. The committed record keeps the
ratings, counts, command names and hashes. If a real-use receipt is needed, follow
[REAL_USE_EVIDENCE.md](../REAL_USE_EVIDENCE.md) (derived, minimal receipts).

### C2.6 Evidence to commit

`specs/050-braid-harness-adaptation/evidence/d6-observation-<date>.json` (a proposed name;
none is defined): host, versions, date, duration, per-task records of C2.4, the overall
ratings, deviations from the script, and `executionAuthorization` false. Then update the T012
note in `tasks.md`. T012 stays open until the delta independent review (Luna packet
[luna-packet-20261213.md](../../../specs/050-braid-harness-adaptation/review/luna-packet-20261213.md)),
the founder review and the portfolio approval (OQ-4) are also recorded. One 20 to 30
minute observation by one person is descriptive and supports no general usability claim.

## 8. Questions for the advisor

1. G-A1 and G-A5: who authors the T012-01/02/03 fixes before 2026-12-17, and does this
   pass also carry the quota-account field and the effort and tool matching of decisions
   16 and 19 of 2026-11-30?
2. G-A3: what is the approved way to empty the lab account's `config_dir` once, keeping
   the login files and `oauth-token`?
3. G-B1: which driver produces the 20 bound native attempts, and under which go and caps,
   given that T008 (window to 2026-11-30) and T014 (15 of 15 slots) are exhausted?
4. G-C1: which credential route and cost are accepted for SPEC-080 T010? (decided 2026-12-16, see the SPEC-080 record above)
