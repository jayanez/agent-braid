<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# What is missing before the beta candidate, without the measurement

Prepared on 2026-12-29 by a model agent (Claude Opus 5.6). It evaluates no row of the matrix and decides nothing. Checked against the code
and texts of commit `4f6af927` plus the eight text corrections of this branch. That commit is ahead of `develop` (`8d0d2007`): it also has the
release tools and the measurement kit of SPEC-089, which are not merged.

Sources: the owner's instructions, route, plan of 2026-12-24 and deferred list; the [acceptance lines](pilot-acceptance-lines-20261227.md); the
[defaults](beta-defaults-20261229.md); the [security review](security-review-alpha10-20261227.md); the [matrix](alpha-exit-matrix-20261222.md), items
1 to 56, and its [addendum](alpha-exit-matrix-20261222-addendum.md). The sessions, prompts and scoring of the measurement (AXM-03, AXM-04) are left out.

**How to read it.** "Now" says if an agent can do the line today. "Needs": *session* is a session of a model host, *sign-in* is an act of the
owner in an isolated profile, *release* is a published tag. Size is small (S) or medium (M). The pull request is one of these:

| Key | Pull request |
|---|---|
| Tools | The release tools, on a branch that waits for its merge |
| Texts | Texts for the matrix: this branch, or the next one of the same kind |
| Status | `docs/STATUS.md`, `ROADMAP.md`, `github-tracking.json` and the writes on GitHub that follow |
| Plugin | Small lines of the installer, skills and scripts |
| D2 | Decision 2: first its dated record alone, then the corrections of the pinned files |
| Security | The triage, the review of the whole product and what they correct |
| Inbox | SPEC-061 and SPEC-094 |
| Candidate | The last pull request before the freeze: what is part of the next build and is not true before it |
| Records | Evidence of the candidate, after it exists |
| Release | The release commit: only the edits that item 9 of AXM-V allows |

**Order.**

1. Tools, Texts, Status, Plugin and the open part of Security, in any order. The sessions of the inbox can start as soon as the owner has signed in,
   and they are probably the longest wait.
2. The record of decision 2, then its corrections.
3. **The inbox is a condition of the freeze**: accepted in Claude Code, or a published negative with its figure and an open issue that says what is missing.
4. The pull request "Candidate", with the version and the texts of the next build. Its merge has to start the push audit (row "Audit").
5. The review of the whole product at that commit. A correction gives another commit, and the review covers it too. Then `develop` is frozen.

That is the candidate. It is published with an alpha label, and only then come AXM-07, AXM-08 and the public clone of AXM-09.

## Not done

### T4, T5 and T10

| Line | What is missing | Place | Now | Needs | Size | Pull request |
|---|---|---|---|---|---|---|
| T5-step-1c, 1d, 1g to 1j, T5-acc-1c | Written and tested, but not in `develop` | `install.sh`, `tests/test_plugin_installer.py` | yes, the merge | – | S | Tools |
| T5-step-3c | `reproduce_native_plugin.py` only looks at the inventory of the OpenCode files and has no step for that host. The qualification script has the three hosts. Add the step, or a dated line that the qualification takes its place | `scripts/reproduce_native_plugin.py:163-168`; `scripts/qualify_beta_candidate.py:728` | yes | – | S | Plugin |
| T5-step-6b | The table has the Codex commands. It does not say if Codex follows `plugin-dist` by itself and that a tag stops it. The claim of the route was never checked against Codex | `docs/tooling/NATIVE_PLUGINS.md`, "Update, pin, roll back, uninstall" | yes, from the public source of Codex | – | S | Plugin |
| T5-step-8b | More time for one test. By the row of 2026-12-27 it waits for the first release that moves `plugin-dist`, or for a failure | `tests/test_system_one_verified_stdio.py` | yes | – | S | Plugin |
| T3-corr-step1-b | Parallel and long calls were not run on a real host | `session-parallel-8` and `session-long-call` of the qualification | no | session, sign-in | S | Records |
| T4-issue-447 | The onboarding page does not name OpenCode, nor does its test. The receipt `sc-008.json` of SPEC-043 is missing; the one of SPEC-041 is another | `docs/tooling/ONBOARDING.md`, `tests/test_onboarding_docs.py` | the page and test: yes | the receipt: session, sign-in | S | Plugin, Records |
| T10-2a | One package for each platform: not met, answered with one lighter package. The owner has to be told | [decision](beta-package-split-20261228.md) | no | owner is told | S | Records |
| T10-6 | Duplicate servers and skills are found by `doctor`. No text names ECC, and living with it was not tried | `docs/tooling/NATIVE_PLUGINS.md`, "The same server or skills twice" | a check of names and hooks from its public source: yes | session for the rest | S | Plugin |
| T10-task | SPEC-046 T022 and T023 are open for their native part | `specs/046-native-ai-plugins/tasks.md:68,71`; #2077, #2078 | no | session, sign-in | S | Records |
| T024 of SPEC-046 | The six checks of the lighter package on the candidate: Linux at run time, the three hosts with this digest, the public tag, the sizes | `specs/046-native-ai-plugins/tasks.md:74`; [checks](beta-package-split-20261228.md#acceptance-checks) | builds, Linux without a session: yes, on the candidate | release for check 5 | M | Records |
| Texts of the lighter package | Three pages still say that the source is in `sources/` or that there is no list of components. Right for alpha.10, wrong for the next build | `docs/tooling/DATA_AND_LICENSE_NOTE.md:10,160,217`; `docs/pilot/ADMIN_GUIDE.md:315` | when the version changes | – | S | Candidate |
| Qualification baseline | The workflow updates from alpha.9 only. Check 4 of the decision asks for alpha.9 and alpha.10 | `.github/workflows/plugin-qualification.yml:44-46` | yes | – | S | Tools or Plugin |

### Decision 2

| Line | What is missing | Place | Now | Needs | Size | Pull request |
|---|---|---|---|---|---|---|
| Its record | The dated record that ends the SPEC-065 qualification and lets the pinned files change. Its condition is the end of the lines above | new file beside [the delegation](beta-owner-delegation-20261224.md); notes in SPEC-065 and SPEC-048 | when T4, T5 and T10 end | – | S | D2 |
| pr-1049 | `compileExit` is lost | `agent_braid/harness_containment_macos.py:1786-1816` | after the record | – | S | D2 |
| pr-1363 | `model_matches` accepts a value that is not a string | `agent_braid/harness_host_claude.py` | after the record | – | S | D2 |
| R1 to R4 (medium) and the low rests of SPEC-065 | Correct them or write in the triage why they are not security defects. They are in packaged files | `specs/065-native-claude-containment/evidence/t012.json:28-31` and the other rests in it | the triage: yes; the code: after the record | – | M | D2, Security |
| Limits of SPEC-092 | The record of limits is brought up to date with the corrections | `specs/092-harness-integrity-guards/` | after the corrections | – | S | D2 |

### Inbox

| Line | What is missing | Place | Now | Needs | Size | Pull request |
|---|---|---|---|---|---|---|
| Acceptance, SC-047 (T094) | Nine sessions in an isolated profile. The result is "accepted", or a negative with its figure and an issue. "Not carried out" does not meet the owner's condition | `scripts/spec061_inbox_acceptance.py`; `specs/061-activity-viewer/acceptance-protocol-inbox-20261229.md` | no | session, sign-in, and the terms accepted by the owner | M | Inbox |
| T095, SPEC-094 T014 | An independent review of the path of the question text. The review of 2026-12-29 approves only without it | [review](security-review-inbox-20261229.md#verdict); #2069 | yes, by an agent that did not write it | – | M | Security |
| T091 to T093, SPEC-094 T004 to T011, T013, T015 | Built, but the boxes are open. For each one: tick it with its evidence, or say what is missing. T010 also waits for a session, T011 for Linux | `specs/061-activity-viewer/amendment-inbox-20261224.md:204-209`; `specs/094-companion-notices/tasks.md` | yes; a tick changes an issue | – | S | Inbox, Status |
| T096 | What Codex and OpenCode emit for pending attention. Until then both show "not reported by this host" | `specs/061-activity-viewer/amendment-inbox-20261224.md:215` | from their documents: yes | session, only if the budget allows | S | Inbox |

### AXM-02: open contradictions

| Item | What is missing | Place | Now | Needs | Size | Pull request |
|---|---|---|---|---|---|---|
| 2 | Open and closed issues of the milestones; no line for #41 and #42 with counts | `docs/STATUS.md`, milestone table | yes | – | S | Status |
| 3 | The row of BL.6 says that no rollout was run | `docs/STATUS.md:313` | yes | – | S | Status |
| 4, 5 | "Nothing implemented" for Host parity and M4.9 | `docs/STATUS.md:304-305` | yes | – | S | Status |
| 8 | "None has run": the gate of T003 ran and passed | `docs/adr/0045-hybrid-harness-evaluation-substrate.md:114` | yes, by decision 9 of the [delegation](beta-owner-delegation-20261224.md), as a dated note. An edit makes assurance records stale, so do it once, together with 26 and 53 | – | S | Texts |
| 9 | "T074 closure pending owner review"; it was accepted on 2026-11-05 | `docs/STATUS.md:308` | yes | – | S | Status |
| 10 | SPEC-061 T021 and SPEC-066 T407 are merged and not ticked | `specs/061-activity-viewer/tasks.md:264`; `specs/066-system-one-shadow/tasks.md:474`; #845, #1708 | yes; both the box and the issue | – | S | Status |
| 14, 55 | Five places say that T012 and T013 are open. Both are done | `specs/067-assurance-profiles/spec.md:9,328,348-349,361,368` | a dated note, after a look at what the owner's approval binds | – | S | Texts |
| 20, 21 | "All tasks remain pending"; a request for an entry that exists; closed work listed as pending | `specs/050-braid-harness-adaptation/tasks.md:3`; `capability-report.md:96,146,151` | yes, but two evidence records have the SHA-256 of these files: a dated line in the addendum may be better | – | S | Texts |
| 23 | Corrected here in the plugin page. STATUS still calls alpha.6 the rollback target. AXM-08 needs one target, for the latest release, in both pages; neither names the one of alpha.10 | `docs/STATUS.md:454`; `docs/tooling/NATIVE_PLUGINS.md:39-50` | yes | – | S | Status, Texts |
| 26 | The old dates 2026-11-28 and 2026-11-30 | `docs/adr/0034-system-one-shadow-advisory-boundary.md:123-124`; `scripts/spec066_go_packet.py:30`; `specs/066-system-one-shadow/release-acceptance-alpha9.md:88` | yes, the ADR too, by decision 9 of the delegation; with 8 and 53 | – | S | Texts |
| 27 | No release record for a plugin version, or a line that the governance rule does not ask for one | `docs/releases/records` | yes, as a proposal | owner, for the reading | S | Texts |
| 28 | STATUS says one unpublished milestone; the tracking file has two | `docs/STATUS.md:24` | yes | – | S | Status |
| 33 | A stopped run is "inconclusive or invalid" in the spec; the protocol and code give `descriptive-only` first | `specs/083-capability-regression-evals/spec.md:197-202`; `contracts/regression-protocol.md:213-214`; `agent_braid/harness_regression.py:512` | no: which one holds is a decision that S083-D7 leaves open | owner | S | Texts |
| 34, 35, 37, 38 | The freeze record names the four and explains them. Each needs one line "not a contradiction", with that place | `specs/082-harness-task-qa-infra-controls/evidence/t016-freeze.json:161-168,175-205` | yes, in the evaluation or the addendum | – | S | Texts |
| 40 | Is T007 "blocked", or infeasible by point 4 of ADR 0045? | `specs/084-harbor-evaluation-substrate/tasks.md:96-98` | no | owner | S | Texts |
| 43 | The body of #1961 says that nothing in it is gate evidence. The later correction of the record needs a citation | `specs/084-harbor-evaluation-substrate/evidence/t007-feasibility.json:7` | yes, one line | – | S | Texts |
| 44 | T007 is not ticked and not in the list of skipped tasks, and its result exists | `specs/091-invocation-gate/tasks.md:31`; `evidence/converge.md:22-27` | yes: compare the result with the task | – | S | Texts, Status |
| 45 | #1571 stays open for a task that will not be done. A line "not a contradiction" with the dated note | `specs/083-capability-regression-evals/tasks.md:80-82` | yes | – | S | Texts |
| 49 | T008 of SPEC-079 in STATUS | `docs/STATUS.md:312` | yes | – | S | Status |
| 51 | Seven specs name a closed milestone and were moved to Deferred | line 3 of `spec.md` in SPEC-050, 080, 082, 083, 084, 085 and 086 | yes | – | S | Texts |
| 53 | "ADR 0045 is Proposed; nothing is implemented" | `ARCHITECTURE.md:21` | yes, but an edit makes the authority snapshots stale. Do it together with 8 and 26, once | – | S | Texts |
| 54 | Corrected here for SPEC-085, 086 and 092. SPEC-067 still says "planned, not run" | `specs/067-assurance-profiles/validation-plan.md:3` | with 14 and 55 | – | S | Texts |
| Section 4.3 | Four negative results have no figure in STATUS: SPEC-079 v4 17 of 100, SPEC-080 6 of 30, SPEC-090 Gate 0 16 of 20, SPEC-091 0.119, 0.313, 0.429 and 0.376 | `docs/STATUS.md` | yes | – | S | Status |
| New | Milestones #23 and others say that alpha.10 is not published | `docs/development/github-tracking.json:27,30`; GitHub | yes | – | S | Status |
| New | The description of the repository omits OpenCode | GitHub | yes, by decision 9 of the delegation | – | S | Status |
| New | "No CLI, server or UI yet" | `docs/assets/agent-braid-loom.archify.json:203`, and the drawing made from it | yes | – | S | Texts |
| New | The analyzer has "exact-resource" rules in old texts | the table of [section 9.5](analyzer-path-rule-set-20261224.md#95-texts-that-still-describe-the-analyzer-by-its-old-rule); `ARCHITECTURE.md` is done | yes, for those that nothing pins | – | S | Texts |
| Audit | The push audit on the candidate with `operations: []`. It passed on `4b0297f1`, run 52522764137 | `.github/workflows/audit-spec-tracking.yml:12-18` | on the candidate. The push run starts only when the merge changes `specs/**`, `github-tracking.json`, `sync_github_tracking.py` or that workflow, so the merge that becomes the candidate has to change one of them | – | S | Candidate, Records |

### The other rows

| Row | What is missing | Place | Now | Needs | Size | Pull request |
|---|---|---|---|---|---|---|
| AXM-01 | A new draft record with the six items of governance. The one of 2026-12-23 says that no corpus, protocol or review exists | [draft](release-validation-record-DRAFT-not-declared-20261223.json) | a first text: yes; the rest on the candidate | – | M | Records |
| AXM-05 | The corpus on the candidate, with and without `--service`, and the list of known incomplete analyses in the draft record | `scripts/run_false_safe_corpus.py` | on the candidate | – | S | Records |
| AXM-06 (a) | Every finding that is still open in a packaged file needs a correction or a line of triage with reason and reviewer: 14, 15, 16, 18, 20, 28, 31, 35 (its comment is corrected, #2104), 38 to 40, 48, 55, 60 and 61, the rests of 6 and 36, and I1 to I4 and I7 of the inbox. Also `check-ownership` and `audit-isolation`, which keep their own environment | [review](security-review-alpha10-20261227.md); [inbox](security-review-inbox-20261229.md) | yes, except in `agent_braid/ownership_cli.py` and the other pinned files | – | M | Security |
| AXM-06 (a) | The unsigned release, medium. The attestation is written and never ran on `develop`; then somebody who did not write it judges it | `.github/workflows/plugin-build.yml` | after the merge | – | S | Tools, Security |
| AXM-06 (c) | 0 open alerts of Dependabot and code scanning, and a green CodeQL run | GitHub | on the candidate | – | S | Records |
| AXM-06 (d), (e) | One review of the whole product at the candidate. The owner accepted it in advance only if 0 critical, high or medium findings stay open and the low ones are published ([decision 10](beta-owner-delegation-20261224.md)). So the unsigned release and R1 to R4, all medium, stop it while they are open. The record must not say that the owner read the review | new record | after the corrections of decision 2 | – | M | Security |
| AXM-07 | Three cells on macOS arm64: install, `doctor`, route and one session with a valid request. Linux is claimed only with a session | `docs/development/plans`, new records | no | session, sign-in | M | Records |
| AXM-08 | Six observations, update and rollback on three hosts, between published tags | `scripts/check_public_tags.py`, not merged | no | release | M | Records |
| AXM-09 | Two equal builds and the protocol in a new public clone, every exit status included | [protocol](../../releases/REPRODUCTION_PLUGIN_CANDIDATE.md) | the builds: on the candidate | release, for the clone | M | Records |
| AXM-10 | The statement is a draft that "promises nothing until the owner approves this text" | `docs/tooling/COMPATIBILITY.md:4` | no | owner, a dated line | S | Texts |
| AXM-12 | The addendum still says "none yet" for the documents of F17 to F19 and "none" for two tests. Both exist | [addendum](alpha-exit-matrix-20261222-addendum.md), lines 102 to 104; [defaults](beta-defaults-20261229.md) | yes, a new dated entry; the old lines stay | – | S | Texts |
| AXM-12 | Three of the listed tests were not tried with a change on purpose: the refusal of F08, the missing grant of F13, the delivery of F04. The run on the candidate | [defaults](beta-defaults-20261229.md) | the three trials: yes | – | S | Texts, Records |
| AXM-13 (c) | True rows for the open milestones: items 2 to 5 | `docs/STATUS.md` | yes | – | S | Status |
| AXM-13 (b) | O7 (2027-04-25) and O9 (2027-02-15) are the owner's. They matter only if the verdict comes later than their date | addendum, section 4.5 of the matrix | no | owner | S | Status |
| AXM-P | Evaluation of the 13 rows and its refutation, side effects of each label, decision sheet, what was not checked | new files | no, after the evidence. Decision 14 names the model that evaluates | – | M | Records |
| Versions | The next free alpha of the plugin. The Python package is `0.1.0a3`, unpublished, and may stay | `scripts/build_native_plugin.py:32`; `pyproject.toml:7` | yes, last: the version is part of the package, so it changes before the candidate commit is fixed | – | S | Candidate |
| Release commit | Only the labels of item 5 of AXM-P. A trial tool exists | `scripts/try_release_commit.py`, not merged | no | the candidate, met | S | Release |

### Deferred issues that the owner's list brings back

| Issue | What is missing | Place | Now | Needs | Size | Pull request |
|---|---|---|---|---|---|---|
| #1736 | It is still in Deferred; its work is AXM-07 and AXM-08 | GitHub, tracking file | yes | – | S | Status |
| #440 | The receipt `sc-001.json` of the offline journey, and a dated line that reopens it | `specs/043-ai-tooling-journey/evidence` | yes | – | S | Plugin |
| #442, #418, #423 | Three short sequences inside the sessions of AXM-07 | SPEC-041, SPEC-043 | no | session, sign-in | S | Records |
| #426, #448 | Bring `assurance.json` of SPEC-041 and SPEC-043 up to date with the check results of the candidate. No agent marks anything as reviewed by a person | `specs/041-ai-tooling-skills/assurance.json`, `specs/043-ai-tooling-journey/assurance.json` | after the evidence of #418, #423, #440, #442 and #447 | #427 and #449, the decisions that follow, are the owner's | S | Records |
| #1735 | The skill has to say that the audit reads only the logs of Claude Code. Today it says that the calls of the other two "can produce the gap" | `integrations/agent-braid/plugin/telemetry-audit/SKILL.md:31` | yes | – | S | Plugin |
| #760, #771 | The notice of the prompt aliases for users, with its date | `docs/tooling/COMPATIBILITY.md:135` has it, as a draft | with AXM-10 | owner decides the removal | S | Texts |
| #321 | A go for `advise` that was not renewed still allows it: `_point` looks at no date | `agent_braid/system_one_promotion.py:212-224` | a proposal: yes | owner, for the rule | S | Plugin |
| #1589, #1602 | What procedure_003 of SPEC-085 and procedures 004, 008 and 009 of SPEC-086 lack | the `evidence/` of both | 008 and 009: yes | owner, for 003 and 004 | S | Texts. No row waits for them |

## Only the owner

- Sign in once for each host in the isolated profiles, accept the terms and say that paid extra use is off
  ([requests](beta-measurement-routes-20261228.md#7-requests-to-the-owner)). The inbox, AXM-07 and the measurement all wait for it.
- Approve the compatibility statement (AXM-10).
- Items 33 and 40, and the rule for #321.
- The small licence gaps and the channel for support, in the [owner's tasks](../../pilot/OWNER_TASKS.md).

## Open in those files, and done now

"Branch" means that it is on this branch and not yet in `develop`.

| Line | Where it shows |
|---|---|
| T4-step-6, T4-acc-4 | `agent_braid/plugin_opencode.py:219`; `tests/test_plugin_doctor.py:140` (#2106) |
| T4-step-7 | `integrations/agent-braid/plugin/setup/SKILL.md:11` |
| T5-step-1c, 1d, 1g to 1j, T5-acc-1c | `install.sh:345,414,555-575,635-680` (branch) |
| T5-step-7b | `integrations/plugin-dist/README.md` (#2107) |
| T5-step-8a, AXM-12 tests F07, F11, F12, F15 | `tests/test_beta_defaults.py` (#2118) |
| T10-1e | `docs/tooling/NATIVE_PLUGINS.md:415-440` (#2106) |
| T10-4a | `scripts/build_native_plugin.py:490`, `sbom.cdx.json` (#2107) |
| T10-5 | `agent_braid/plugin_support.py`, `plugin doctor --support` (#2106) |
| #1519, harness skill out of the default build | `tests/test_plugin_package.py`, seven skills by default |
| #2054, older launchers in the ledger | closed by #2100 |
| Finding 9 | `_private_index` in `agent_braid/git_adapter.py:661`; closed by the seventh pass of the review |
| Finding 17 | `agent_braid/plugin_data.py:51,117`, `analysis-temporary` (#2106) |
| Finding 32 | `docs/tooling/NATIVE_PLUGINS.md:1119-1120`; `docs/tooling/DATA_AND_LICENSE_NOTE.md:33-35` (#2091) |
| Product defects of the corpus review of #1558, the check that the deferred list asks for before the freeze | Of the 11 that `reference-fixes-20261216.json` of SPEC-082 lists, 9 are corrected: their nine tests passed here on 2026-12-29. pr-1049 and pr-1363 are open, under decision 2 |
| Findings 3, 10, 11, 12, 13, 26, 56, 57, 59; 7 and 8; 6 and 36 in part | #2098, #2099, #2106, #2107, #2108; notes in the [review](security-review-alpha10-20261227.md) |
| Item 1 | the push audit passes: run 52522764137, `operations: []` |
| Item 7 | `specs/084-harbor-evaluation-substrate/spec.md:11`, dated line; `ROADMAP.md:669` |
| Item 15 | `docs/STATUS.md:22` and `docs/development/SPEC_MILESTONE_INDEX.md:96` say 89 (the second one: branch) |
| Items 13 and 16, and 23 and 54 in part | this branch |
| Item 6 | `docs/STATUS.md:90,303`: closed, 0 open and 66 closed. GitHub gives the same on 2026-12-29 |
| Item 12 | the 14 tasks have an issue: #2018 to #2027 and #2041 to #2044 |
| Item 24 | the sentence is gone; `docs/STATUS.md:211` names the emulated Linux check and `:448` the runner without a session |
| Item 46 | `docs/tooling/NATIVE_PLUGINS.md:985-988`: decision 6 replaces the condition; `specs/079-kind-choice-tool-fix/tasks.md`, T010, says that the shadow check no longer blocks |
| Items 17, 18, 19 | `ROADMAP.md:645`; `docs/tooling/HARNESSING.md:15-30,252`; `docs/tooling/TELEMETRY.md:98` |
| Items 11 and 22 | the 19 issues are closed on GitHub; `github-tracking.json` has HAR.1, SPEC-048 and SPEC-065 as closed |
| Item 25 | the page of the alpha.9 release now starts with its withdrawal |
| Item 32 | `specs/082-harness-task-qa-infra-controls/plan.md:108`; `specs/083-capability-regression-evals/tasks.md:113` |
| Items 29, 30, 31 | `docs/STATUS.md:126`; `specs/080-harness-skill-every-host/spec.md:345`; `validation-plan.md:19` |
| Items 36, 39, 41 | `specs/082-harness-task-qa-infra-controls/tasks.md:187`; `t007-feasibility.json:18-21` and `t004-outcome.json` of SPEC-084 |
| Items 42, 47, 48 | `t007-feasibility.json:33`; `ROADMAP.md:648` and `docs/tooling/HARNESSING.md:31`; the addendum says that 48 was resolved the same day |
| Items 50, 52 | `docs/STATUS.md:298`; `specs/080-harness-skill-every-host/spec.md:5-12` |
| Item 56 | `agent_braid/harness_cli.py:82` (#2098) |
| Item 57 | `specs/045-local-forecasting-capabilities/delivery-readiness.md:29` (#2103) |
| AXM-09, protocol for a candidate | `docs/releases/REPRODUCTION_PLUGIN_CANDIDATE.md` (#2103) |
| AXM-10, text | `docs/tooling/COMPATIBILITY.md` (#2103), a draft |

## Done after this list, on the branch of the key "Texts"

The rows above are not changed. "Addendum" is the entry of 2026-12-29 of the [addendum](alpha-exit-matrix-20261222-addendum.md#2026-12-29).

| Line | Result | Where it shows |
|---|---|---|
| Items 14, 54, 55 | done | dated notes in `specs/067-assurance-profiles/spec.md` and `validation-plan.md` |
| Items 20, 21 | answered; the files stay as they are, two records hold their hashes | addendum |
| Items 34, 35, 37, 38, 43, 45 | "not a contradiction", with the place | addendum |
| Item 44 | done; the box is ticked, and issue #1786 is open | `specs/091-invocation-gate/tasks.md`, T007 |
| Item 51 | done | line under the milestone in `spec.md` of SPEC-080, 083, 084, 085 and 086; for SPEC-050 and 082, addendum |
| Items 8, 26, 53 | **open.** An edit needs the snapshot of 25 assurance records | addendum, with what each text should say |
| Item 27 | **open.** A proposal for the owner | addendum |
| Items 33, 40 | **open**, the owner's | – |
| Item 23 | **open.** Another branch has the plugin page, and STATUS is of the key "Status" | – |
| Loom drawing | done | `docs/assets/agent-braid-loom.archify.json` and `.svg`, edited by hand with the same geometry; the tool that draws it was not run. It names no OTLP source: that ingest is VIS.1b. `tests/test_view_docs.py` checks this |
| "Exact-resource" texts | done where nothing pins the file: `docs/strategy/ECOSYSTEM.md`, `docs/tooling/M45_ALIGNMENT.md`, and the example output in `README.md`. Left: `docs/STATUS.md` (Status), the files that evidence pins, and `scripts/capture_feature_evidence.py:125`, which names the corpus and not the rule | those files |
| AXM-10; #760, #771 | the text is there, and waits for the owner | `docs/tooling/COMPATIBILITY.md` |
| AXM-12, F17 to F19 | done | addendum |
| AXM-12, the three trials | done; each test failed as it should. The run on the candidate is open | [defaults](beta-defaults-20261229.md#what-was-run) |
| #1589, #1602 | procedures 008 and 009 of SPEC-086 have a record. **Open**, the owner's: 003 of SPEC-085 and 004 of SPEC-086, so both issues stay open | `specs/086-harness-otel-telemetry/evidence/procedures-008-009-20261229.json` |
| SPEC-094 T004, T005 | done; the boxes are ticked, and issues #2059 and #2060 are open | `specs/094-companion-notices/tasks.md` |
| SPEC-094 T006 to T011, T013, T015 | **open**; a dated line says what each one lacks | the same file |
| SPEC-061 T091, T092, T093 | **open**; a dated line says what each one lacks | `specs/061-activity-viewer/amendment-inbox-20261224.md` |
| SPEC-061 T096 | **open.** The public documents and source are read; the observation, and T094 before it, are missing | the same file |


## Done after this list, for the keys "Plugin" and "Status"

Entry of 2026-12-29, by a model agent. The rows above are not changed; where this table says something else, this table is the later one. The files
were read for each line. No writing to GitHub was done.

| Line | Result | Where it shows |
|---|---|---|
| T5-step-1c, 1d, 1g to 1j, T5-acc-1c | done and in `develop`: #2121 was merged on 2026-12-29 | `install.sh`, `tests/test_plugin_installer.py` |
| T5-step-3c | done with a dated line: the qualification with `--host opencode` has the steps | `scripts/reproduce_native_plugin.py`, its introduction and `LIMITS`; `tests/test_reproduce_native_plugin.py` |
| T5-step-6b | done, read in the public source of Codex and not observed: Codex follows `plugin-dist` by itself, and a tag stops that | `docs/tooling/NATIVE_PLUGINS.md:267` |
| T5-step-8b | done: four times the time for the contexts that start a process | `tests/test_system_one_verified_stdio.py:33` |
| T4-issue-447, page and test | done. The receipt `sc-008.json` is still missing, so #447 stays open | `docs/tooling/ONBOARDING.md`, `tests/test_onboarding_docs.py` |
| T10-6, check of the public source | done. The two plugins were never run together | `docs/tooling/NATIVE_PLUGINS.md:710`, "Together with ECC" |
| Qualification baseline | done: alpha.9 and alpha.10, each with its digest. The workflow was not run here | `.github/workflows/plugin-qualification.yml:95-107` |
| #1735 | the skill says that it reads the logs of Claude Code only. The issue is open | `integrations/agent-braid/plugin/telemetry-audit/SKILL.md:17,31` |
| #440 | the receipt exists. The box of T001 is not ticked and the issue is open: no journey with a host was observed | `specs/043-ai-tooling-journey/evidence/sc-001.json`; `specs/043-ai-tooling-journey/tasks.md:7` |
| Item 23 | done: one target, `0.1.0-alpha.9`, equal in both pages | `docs/STATUS.md:435`; `docs/tooling/NATIVE_PLUGINS.md:43` |
| Item 2, AXM-13 (c) | done: each row was read from the milestones API on 2026-12-29, with #41 and #42 | `docs/STATUS.md:28` |
| Item 3 | done | `docs/STATUS.md:305` |
| Items 4, 5 | done | `docs/STATUS.md:297` and `:296` |
| Item 9 | done | `docs/STATUS.md:300`; the VIS table of `ROADMAP.md` |
| Item 10 | the boxes are ticked, after each verification passed. Issues #845 and #1708 are open until the tracking tool writes | `specs/061-activity-viewer/tasks.md`, T021; `specs/066-system-one-shadow/tasks.md`, T407 |
| Item 28 | done | `docs/STATUS.md:22`; `docs/development/GITHUB_TRACKING.md` |
| Item 44, for STATUS | done: SPEC-091 has 15 of 23 tasks | `docs/STATUS.md:305` |
| Item 49 | done | `docs/STATUS.md:304` |
| Section 4.3 | the four figures are there, each with its evidence file | `docs/STATUS.md:304` and `:305`, SPEC-079, 090 and 091; `:294`, SPEC-080 |
| Milestones that say that alpha.10 is not published | done in the source for #23, #24 and #41. The descriptions on GitHub need a write by hand, the tool does not compare them | `docs/development/github-tracking.json` |
| #1736 | STATUS says that it comes back. The move from Deferred to BETA is a write on GitHub by hand, not done: the tracking tool does not manage this issue | `docs/STATUS.md:297` |
| Second check of SPEC-091 T007, SPEC-094 T004 and T005 | the three boxes stay ticked, because the work of each task is done; a dated line says what was run. The coverage clause of SC-019 (T007) is **not met** in the 15 clustered cells of 30 | the `tasks.md` of both |
| The description of the repository omits OpenCode | **open.** It is a write on GitHub, not done. Proposed text, which only adds the host: "Building an open, model-agnostic coordination layer for AI agents: inspectable decisions, evidence-aware scheduling, authorized execution, recovery and verifiable results. Experimental MCP/skills tooling for Claude Code, Codex and OpenCode; native acceptance and further intelligence remain gated." | GitHub, read on 2026-12-29 |
| Items 8, 26, 53 | **open**, but earlier changes used a way without the snapshot: next section | – |

### Items 8, 26 and 53: how earlier changes did it

The addendum says that the documented way is the snapshot. `docs/development/SPEC_KIT.md` documents only that one, and it sets the human review
back to `pending`. Merged changes used another way: they replaced only the lines of the changed hashes, or of the added ADRs, in the records in
`current` mode: #1846 (22 records, four added lines each), #1856 (22 records, two replaced lines each), #2053 (24), #2074, #2084 and #2107
(25 each). #2074 also renewed four hashes of evidence files.

What the owner allowed in words:

- **New schema files, #1846 only.** Decision 13 of the [decisions of 2026-11-30](../FOUNDER_DECISIONS_20261130.md) allows the four added lines of
  the new SPEC-082 schemas "and nothing else in them". It does not cover the replaced hash of an edited file.
- **The hash of an edited ADR or of `ARCHITECTURE.md`.** No permission in words was found for it in the decision records, neither for #1856 nor for
  the later changes. #1856 says in its description that it replaces the two lines, and names no permission.
- **The text edits of items 8 and 26.** Decision 9 of the [delegation of 2026-12-24](beta-owner-delegation-20261224.md) accepts the changes under
  `docs/adr` that they ask for. It also says that, when an edit voids an approval or a hash, a separate dated note is added. It does not say that the
  hash lines of the records may be replaced, and it does not name item 53 or `ARCHITECTURE.md`.

No text makes it a general rule. So the steps below are how it was done, and not a permission to do it.

In one commit:

1. The three text edits that the addendum gives, as dated notes.
2. In each of the 25 records, `authority_snapshot.hashes`: the new SHA-256 of `ARCHITECTURE.md`,
   `docs/adr/0034-system-one-shadow-advisory-boundary.md` and `docs/adr/0045-hybrid-harness-evaluation-substrate.md`. That is 75 lines, and the diff
   of the records shows nothing else.
3. `python3 -m scripts.validate_spec_kit`, which compares the hashes.

The 25 records are `specs/*/assurance.json` of SPEC-047, 051, 052, 053, 057, 058, 059, 068, 076, 077 and 080 to 094. Each one has the authority in
`current` mode, the stage `draft`, `human_review` as `pending` and no review record. No approved or historical record has the hash of one of these
three files as something to compare with the present: those records are in `historical` mode and are not touched. The two other files of item 26,
`scripts/spec066_go_packet.py` and `specs/066-system-one-shadow/release-acceptance-alpha9.md`, are in no record.

### A proposal for #321: a go that ends

For the owner to decide; nothing of it is in the code. Today `_point` in `agent_braid/system_one_promotion.py` gives `advise` for any go whose
manifest digest is the current one, however old it is.

- A go gets a required date, `reviewBy`. The preview shows it, and it is part of the digest that the owner confirms, so the date cannot change
  between the preview and the record.
- After that day the active mode is `shadow`, with the reason `go-expired`. The day itself still counts. Recording goes on.
- A renewal is a new go, with a new preview and a new confirmation. Nothing renews itself.
- A go without a date counts as expired. So a go that exists today stops at the update, and its record stays valid and unchanged.
- Suggested longest time: 30 days after the decision. A later date is refused.

One consequence: a version from before the change refuses a registry that has the new field, and falls back to `shadow`. That is the safe side.

No host, build or session was run for this file.

## State on 2026-12-30

Entry of 2026-12-30, by a model agent. The rows above are not changed; where this table says something else, this table is the later one. No
host, build or session was run for it.

| Line | State | Where it shows |
|---|---|---|
| Decision 2: its record, pr-1049 and pr-1363 | done | [record](spec-065-withdrawal-20261229.md) (#2125), #2126 |
| R1 to R4 and the other rows of SPEC-065 that a first reviewer called medium | corrected (#2127, #2128, #2130, #2131), except DRV-09, which a model review ruled a closed record without a change, and the rest of R4, a stated limit; what stays, with its proposals, is in one file | [what stays open](spec-065-remaining-20261230.md) |
| Laboratory modules | eleven are not in the plugin or the Python package | `build_support.py`, `LABORATORY_MODULES` |
| Security corrections of the whole product | merged, #2129 to #2135, in no release | [ledger](beta-progress.md) |
| Alpha.10 | stays published; its release notes say two medium defects with shared directories | [release page](https://github.com/jayanez/agent-braid/releases/tag/agent-braid--v0.1.0-alpha.10) |
| Notes of the next build | **open**, a draft | [draft](next-release-notes-draft-20261230.md) |
| Unsigned release | **open**, medium | [ledger](beta-progress.md), row of 2026-12-29 |
| Measurement and the sessions of the hosts | **open.** Nothing is measured; no sign-in is done | [ledger](beta-progress.md) |
| Review of the whole product at the candidate | **open.** The reviews so far are model reviews; `independent_validation` stays `pending` | AXM-06 (d), (e) above |
| Home directory in tracked files | **open.** 296 tracked files name the home directory of the account on one machine, as a path or in its encoded form: 185 under `specs/`, 110 under `docs/` and 1 under `tests/`. Counted with `git grep -l` at `0d5ba6d4`. Some are evidence and reviewer texts, whose bytes are pinned, so a change needs its own decision | the repository |
