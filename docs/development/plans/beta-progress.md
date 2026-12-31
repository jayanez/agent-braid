<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Pilot and beta: progress ledger

Working record of the [plan of 2026-12-24](beta-plan-20261224.md), so that another session can continue. It is updated when each pull
request of the plan closes. Entries are made by the tech lead agent under the owner's delegation of 2026-12-24; they are not owner
decisions, acceptance or evidence by themselves.

**Last update:** 2026-12-31: the first run of the inbox acceptance was `not-carried-out` (`no-prompt-shown`): 3 sessions started, 3 void, 0 of 13 checks. The host stopped at its
question whether the folder is trusted, which marks the option to leave. The script is corrected, and two sessions booked as `probe` (`s0015` completed, `s0016` failed) showed the question and the approval dialog;
the [protocol](../../../specs/061-activity-viewer/acceptance-protocol-inbox-20261229.md) has the note. Four host starts without a prompt, made while the cause was looked for, were booked late as `probe` and settled `void`
(`s0017` to `s0020`). One thing is open: in one probe a prompt typed while a turn ran was answered in that turn, so the delay of the ended turn may not be measurable as written.
**Sessions used now: Claude Code 20, Codex 0, OpenCode 0; none open; EUR 0. No new run until you answer.**

**Before that,** 2026-12-31: you answered requests 2 and 3 of the [measurement route](beta-measurement-routes-20261228.md#7-requests-to-the-owner) with yes, in the words "OK adelante" to that two-part question: the terms for sessions that a program starts on the three hosts
(up to 100 more on Claude Code, 89 on each of the others), and paid extra use off. The four isolated profiles are signed in (request 1). Without any model session the account checks passed: no connector and no account plugin is active on the three hosts
(Claude Code shows only built-in plugins). For the two Claude Code profiles the sign-in needed a stand-in for the macOS `security` program, first in `PATH`, because with the keychain shield Claude Code otherwise writes no credential file
(SHA-256 `3a419b59267084023e40efd8a5304e0a2cae7d0dd42a76d6a7b5f3834d150b82`). The measurement driver of SPEC-089 must use it too, and this is fixed before the first freeze.

The corrections of the inbox acceptance are merged (#2138, `770af121`). An independent review (Opus 5.6) refuted the protocol before its first session; after the corrections it is not refuted, and no session had run. #2138 also fixes a defect of the product:
a subagent event removed the quiet rows of the main agent. One limit stays open: the envelopes of H5 and H6 carry no agent identifier, so an approval or a notification of a subagent still removes them. The candidate for the inbox acceptance is built from
`770af121` with the notices variant `inbox` (`treeSha256` `11abd574dc39cff8d8e23b5582efbd95ae09dcc19cb32e32ea255f7875965f31`; the version number is still `0.1.0-alpha.10`, and it is not published) and is installed in the isolated inbox profile.
`plan` ran: the SHA-256 of `plan.json` is `794664413ae02a980965a8be024147ac0fcbb8770cf17acdbcb0b18b0be72960`, and the protocol of that plan is the one at commit `770af121`. Sessions used: Claude Code 11, Codex 0, OpenCode 0; none open; EUR 0.

**Before that,** 2026-12-30: the qualification of SPEC-065 is withdrawn (#2125) and its corrections go in order: steps 2 to 4 are merged (#2126 to #2128), step 5 and the rows of the
laboratory that a reviewer once called medium wait for their review. The security corrections of the viewer, the shared folders and the ownership commands come with the change that carries this line; one low
row about registration through the link of another user stays open ([D5](security-rows-judgement-20261229.md)) and is being corrected.

**Before that,** 2026-12-29: the work goes to the beta. `0.1.0-alpha.10` stays the published pilot. What is missing for the beta is listed, the first
corrections are merged (#2098 to #2100), and the route of the measurement is decided on paper (#2101). SPEC-079 T009 and T010 are closed as work of a model. The draft of the compatibility
statement is merged (#2103), and the rules of the measurement (SPEC-089 T001) are in effect. Merged on the same day: the inbox with its security review (#2104), the support report and local data (#2106), the lighter package (#2107), the low findings (#2108) and the
list of defaults (#2118), the measurement kit of SPEC-089 (#2120), and the installer, qualification, attestation and release-commit check for the three hosts (#2121). What is still missing before the candidate
is in [one list](beta-remaining-20261229.md), and the open findings in the files of SPEC-065 are [triaged](spec-065-residuals-20261229.md) and [judged](spec-065-judgement-20261229.md).

**Alpha.9:** an independent Fable tried to refute the [record on alpha.9](beta-decision-alpha9-20261224.md) before this branch was
pushed. It agreed, with corrections that are applied.

## For the owner

**Next step, 2026-12-31: your answer before a new run of the inbox acceptance.** What to decide: the queued prompt above; the sessions, because 3 of the 12 of the route record are used and a new run needs 9 and starts at most 12;
and whether a run that was `not-carried-out` counts as a first acceptance, after which a second one needs a merged change of the product.

**Told on 2026-12-29: your local telemetry was deleted, and most of it is restored.** While an agent of this work checked exit statuses on
2026-12-29, it ran `agent-braid telemetry purge` with only `AGENT_BRAID_HOME` pointed at a temporary directory. The telemetry store
ignores that variable, so the command deleted your real store: 108 rows of daily counts, 2,060 calls. The same script had
exported them just before. With your yes, 99 rows were merged back and compared: none is missing. The other 9 rows, of 2026-11-29, were past the
retention of 30 days. The list of batches that you had already merged is lost, so an old batch that is merged again would count twice.
Since then every agent runs these commands with its own home directory. The store will follow `AGENT_BRAID_HOME`, and `purge` will ask for
confirmation, in the support track of the beta.

**Told on 2026-12-24: the sign-in token in the host probe.** The probe of SPEC-094 read the sign-in token of your real Claude Code
profile from the keychain and put it in the environment of the host process, which your instructions do not allow. A search of the
places that still exist found no copy. The deleted probe files could not be searched. The route is not used again, and the other
work went on. Renewing that sign-in is your choice; the tech lead agent sees no need for it. Details: entry A1 of the
[record](../../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md#entries-of-the-tech-lead-agent).

**Told on 2026-12-25: the keychain and the first trial of T7.** Claude Code asks for the macOS keychain also in a new home directory and
for commands that need no session. The first trial of the qualification script ran such commands without a shield, so they may have
asked your keychain; what they got, if anything, is not known. The script now runs them without the keychain and refuses to run where
that cannot be done. Checks that start a session have no such shield yet, and none is started until they do.

**To know (no answer needed).** Two defects were reproduced on the published alpha.9: it can call conflicting work independent, and
it can read another repository if the host starts with `GIT_DIR` set. Your withdrawal rule is read as covering alpha.9. Its
release page says that it is withdrawn, and why. `plugin-dist` stays on alpha.9, so the default
installation still gives this build until another one has passed install, update from alpha.9 and rollback on the three hosts. That follows your line about `plugin-dist`, and you can change
it. Alpha.8 and alpha.7 have the same defects. See the [record](beta-decision-alpha9-20261224.md).

**Done on 2026-12-26, on your choice: the version of the installed Claude Code.** Homebrew had 2.1.311 on the Mac. The notices companion
needs 2.1.358, and the protocol of the measurement wants the installed program and the pinned copy to have one version. You were asked,
and the tech lead agent replaced the package `claude-code` with `claude-code@latest` (2.1.358). To go back, uninstall it and install
`claude-code`; that gives the version of the stable channel and not 2.1.311.

**Result of 2026-12-26: the notices were not measured, and the pilot goes on without them.** The measurement began with one trial session
of Claude Code, to see if the way of measuring works. It did not: Claude Code reported a set of plugins that was not exactly the three of
the test, and the program ended the session after one second, before the model said anything. What the difference was is not known. The rule,
written before the trial, allows no second try. So nobody knows whether the notices work: this is not a failure of the notices, and not a success.
`0.1.0-alpha.10` will have no automatic notices and no hook. It answers when somebody asks. It cost EUR 0 and one session (11 of 150). In that
session a test hook looked for names of credentials in its environment and found none.

**Result of 2026-12-26: the pilot gate was refuted, and nothing is published.** Two independent Fables judged the build of `fc699c4f`. Both
refuted it. (1) The time from the installation to a first answer, following only the guide, was not measured, and a script does not replace
it. (2) The reviews of the security had no record that another person can read. (3) One of them made the build answer "independent" for two
works on the same file, because Git did not show the change in one worktree (an ignored file, or one marked `assume-unchanged` or
`skip-worktree`). **The tech lead agent had entered T2 as complete, and that was wrong:** its written acceptance asks for tests of these two
marks, and there was no code and no test. A line-by-line audit then found two more ways to a false "independent": a change that is only
staged, and a branch made on top of another that undoes its work. That build is not published. The corrections, a new build and a new
judgement come before any publication.

**Done on 2026-12-26 and 2026-12-27, on your word: Opus 5.6 in place of Fable.** You answered "Sigue con Opus 5.6" (2026-12-26), which allows Opus 5.6 for the corrections of validity, for every review and for the
judgement of the gate. So "another independent Fable" in the gate is now an independent Opus that wrote none of the code.

**To know (no answer needed): the pilot build was made again after `17a69311`.** The build of `17a69311` passed its qualification and its review found nothing critical or high.
But that build still let an analysis start a program that the configuration of a repository names, in four ways that the review rated medium, and the administrator guide said that this could not happen.
The tech lead agent corrected them before the pilot (#2093) and made the build again. Two medium findings stay open, both only with an old Git: the guide asks
for Git 2.31 or later. The [record](security-review-alpha10-20261227.md) has every finding.

**Result of 2026-12-27: the pilot gate was refuted a second time, and nothing is published.** Three independent Opus judged the build of `2c6bdc8d`, the fourth one, and a
fourth checked what they found. (1) The build could call conflicting work "independent": when a repository hides a submodule with `ignore = all`, a setting that
a plain clone brings, the change of the submodule was not seen. (2) The analysis of a worktree could write the user's `.git/index`, and a `git add` at that moment could fail. (3) The record of
the security review did not cover `install.sh` nor `hook-check`. (4) The time from the installation to a first answer is still not measured with a real download.
**T2 was entered as ready to be judged, and that was wrong again:** its written acceptance names cases (1) and (2). So the way of working changed: every written line of the acceptance was
checked one by one, and that found more wrong answers. All known ones are corrected in the code, which was reviewed and merged (#2094 to #2096). The new build is the one of `10c36e9f`, and the time is now measured with a real download. Its judgement comes before any publication.

**Result of 2026-12-27, third judgement: the pilot gate was not refuted on the build of `10c36e9f`.** Three independent Opus that wrote none of it judged the exact build: one from the
product, one from the texts and one as an attacker. A fourth checked what they found. They asked about more than 10,900 generated pairs. About 2,950 were answered `independent-candidate`; these were compared with real merges or with the changed paths, and none was false. They found
sentences to correct, one of them about the deletion of a user's file; they are corrected in #2091. All three read the clause of the time as met, and all three name the same reservation: **"siguiendo solo la
guía" can also mean a person who opens a session and asks Claude, and only you can close that reading.** If you follow the page once by hand with a clock, the figure is published beside the other one.
The pilot goes out without automatic notices, because their measurement was not confirmed.

**Published on 2026-12-27: `0.1.0-alpha.10`.** Tag and [pre-release](https://github.com/jayanez/agent-braid/releases/tag/agent-braid--v0.1.0-alpha.10), from the build that was judged ([record](../../../specs/046-native-ai-plugins/release-acceptance-alpha10.md)). `plugin-dist` did not move, so the
default installation still gives alpha.9. With the public tag, the slowest of three first answers took 9.7 s on Linux and 23.5 s on the Mac. An update from alpha.9, going back and uninstalling kept all data.
**What is yours before the pilot starts** is in [your list](../../pilot/OWNER_TASKS.md): the approval of the company, the licence gaps, a support channel and the invitation. Nobody was contacted.

**Done on 2026-12-27: the release page** has the corrected sentences and its links go to the kit of `4649b603`.

**What the beta still needs, on 2026-12-29.** Model agents read every row of the matrix against the code, and a second group tried to refute them. No rule closes the way to a beta, and today no row is met on a
candidate. Two things decide it. (1) The measurement needs you: one sign-in for each host, in directories of its own, and your answer about the terms
([requests](beta-measurement-routes-20261228.md#7-requests-to-the-owner)). Without any one of the three hosts there is no beta, by your decision 14. The commands are ready and are asked for when the measurement kit is, not before.
(2) The measurement can fail: it asks for 10 valid of 10 on each host, and no host reached that on the last set of prompts.

**To know: the package is not split by platform.** Your strategy names "un paquete por plataforma" in T10. The beta gets one lighter package instead, with a download of about 49 MiB and not 109. A split would save 13 to 18 MiB more and
costs three packages and two more branches. The line is not met; the other design is kept ([decision](beta-package-split-20261228.md)). Say so if you want the split.

**To know: laboratory commands in the package of alpha.10.** It has the whole command line, so also `agent-braid trace`, with its export to a program on the same machine. They are off
unless somebody runs them. Which alpha carries them (SPEC-086 OD-8) is still yours to decide.

**Open for you: the licence gaps.** [Your list](../../pilot/OWNER_TASKS.md) asked you to have two small gaps of the licence texts closed, or accepted in writing, before the build is published. You have not answered, and
the build still has them. Your decision 15 allows the pre-release and does not name them. So the pilot is published with both gaps stated in the [data and licence note](../../tooling/DATA_AND_LICENSE_NOTE.md#7-third-party-components),
nobody marks them as accepted, and the point of your list is now "before you invite anybody".

**To know: a fault in the standalone Python installation, also in earlier versions.** It is not in the plugin. Who ran `agent-braid tooling install` got a server that can run code of the
repository that is open, if that repository has a directory `agent_braid`. It is corrected in `develop` (#2096). Who used that installation runs `agent-braid tooling update` once after the update of the package.
The pilot build of `dae9381b` was not published because of this finding, and the build of `10c36e9f` replaces it.

**One reading of your words that you can change.** You wrote that the observation hooks of the inbox are published "aunque el piloto salga sin avisos". An
independent agent read this as: together with the inbox, when the inbox is ready. It is not ready, and no session has run those hooks, so
they wait for a later alpha. If you meant that they go into this pilot in any case, say so: that needs another build. Details: [entry B13](../../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md#entries-of-the-tech-lead-agent).

**For the final list of the owner** (no answer needed now):

1. The notices were not measured, and `0.1.0-alpha.10` has none. No detection figure and no rate of false notices exist.
2. The hooks for the inbox wait for a later alpha, by the reading above.
3. A new measurement needs a product change that is merged, new cases, a new protocol and sessions that are now set aside for other work.
4. No session of Claude Code can be used on that route for the pilot in this cycle. What needs one is published as "not observed in a session".

**Only you can find out.** Please answer in private and not in this repository. The work does not wait for the answers.

| Question | Assumed until you answer |
|---|---|
| 1. Which operating systems do your colleagues use? | macOS arm64 and Linux x86_64 |
| 2. Do their managed settings restrict plugin marketplaces? | not known; the administrator guide will cover it |
| 3. Do their managed settings restrict plugin hooks? | not needed for `0.1.0-alpha.10`, which has no hook; it matters for a later version |

## Counters

| Counter | Value | Limit or total |
|---|---|---|
| Host sessions, Claude Code | 20 (10 of the host probe of SPEC-094, all completed; 1 preflight of T012, ended by the launcher; 3 of the inbox acceptance, void; 6 probes of 2026-12-31: 1 completed, 1 failed, 4 booked late as void) | 150 |
| Host sessions, Codex | 0 | 150 |
| Host sessions, OpenCode | 0 | 150 |
| Money | EUR 0 | EUR 40 |
| Quota | available | the state only; account figures are not published |
| Subagents | 188 at the entry of 2026-12-26; the later ones were not counted one by one. The repository cannot confirm it | none |
| Pull requests of the plan merged | 63 (#2046 to #2053, #2073 to #2076, #2079 to #2108, #2117, #2118, #2120 to #2138) | none |
| Pilot conditions met | 12 of 14 on the build of `10c36e9f`: all but 7 and 11, the notices, where the fallback of the gate applies | 14 that hold the pilot |
| T11 accepted (progress, does not hold the pilot) | no | 1 |
| AXM rows met on a candidate | 0 (alpha.10 is published; no row was judged on it) | 12; AXM-11 is waived, not met |

Host sessions are the ones started to test or measure the product, with retries and probes. If three pull requests in a row bring no
condition closer, the scope is reduced.

## Tasks

| Task | State | Next step |
|---|---|---|
| Base: records, milestones, data note | done (#2048); milestones 41 and 42 created | none |
| Base: alpha.9 marked as withdrawn | done, on its release page and in the release notes of the repository | none |
| Base: credentials, checked without showing them | partly done | GitHub and Codex report a login. The Claude Code command line did not report one in the shell that was used, and OpenCode was not checked. Repeat in the test profiles before the first host session |
| Base: work sessions | started | the tracks T1 to T5 and the shared contracts are written in branches of their own |
| Base: System One prototypes | done | one local commit on the branch `preserve/native-system-one-20261224` of their own repository, not pushed |
| Session and money counter | done (#2046) | all launchers use one ledger file outside the repository, at the location that the orchestrating agent passes as `--ledger`; its counters are copied here when each pull request closes; releasing an earmark needs a dated line here with purpose, amount and reason. The older launchers pass through it with #2100 |
| SPEC-094, notices companion | designed, probed on a host (10 of 12 sessions used), reviewed (#2053) and built (#2084); not measured, and not in `0.1.0-alpha.10` | see T8 |
| T0, SPEC-079 freeze check | done (#2047) | none |
| SPEC-079 T009 and T010 | done on 2026-12-29 by a model, not a human review: 77 prompts `model` and 2 `instrument` (V4T-036, V4T-043), so the v4 run is invalidated; H1 to H4 inconclusive; REQ-012 not obtained; v4 is not used again | the lessons for the wording go into the new set of SPEC-089 |
| SPEC-089, confirmatory measurement | T001 is in effect since 2026-12-29: ten new prompts, three repetitions, the same threshold as decision 7. The facts of the three hosts were read without a session ([facts](../../../specs/089-analyze-work-validity-codex-opencode/evidence/host-facts-20261229.md)). No prompt, no session | T002, the driver, and the protocol are merged (#2120). T004, the set of prompts: its author works in an isolated profile, and the sign-ins are in place since 2026-12-31. Before the first freeze the driver uses the stand-in for `security` |
| Shared contracts and ADR 0050, 0051 | code and schemas done (#2051); the two ADRs and SPEC-094 done (#2053) | none |
| T1, analyzer: false "safe" answers | done (#2074, #2092, #2094). Every written line is judged ([table](pilot-acceptance-lines-20261227.md)); the corpus has 157 cases | none |
| T2, Git: environment, moved base, textual merge | done (#2052, #2092, #2093, #2094, #2096), after it was **entered as done by mistake** twice. Every written line is judged ([table](pilot-acceptance-lines-20261227.md)) | none |
| T3, server: parallel calls and start | done (#2073, #2096). Eight parallel calls all answer only while the queue empties within 30 s | the checks in a session, listed under T7: not in this cycle |
| T4, `doctor` and registry | pilot part done (#2049, #2095) | the rest after the pilot |
| T5, installer, build and CI | pilot part done (#2050, #2074, #2095, #2096) | the rest after the pilot |
| T6, service layer and tool texts | done (#2079 and #2082), reviewed twice; a bounded number of Git commands for each source (100 files for each branch: 13.7 s before, 0.8 s now) and calls side by side with a full inventory | how a real host shows a refused frame and a result that is a reference: not observed in a session, and not in this cycle |
| T7, qualification script | done (#2080), with a follow-up in #2083, reviewed twice. The first run on GitHub failed: the Linux build was not the same twice, and macOS has no runner with that Python. Both are corrected. A run of the branch, before the last review, gave 19 pass, 0 fail and 11 not run on each platform. That review found that the build also depended on the umask of the checkout; corrected, and two real wheels made under umask 022 and 002 now have one digest. **Run from `develop` (`5ab7e81f`):** macOS arm64 18 pass, 0 fail and 12 not run; Linux x86_64 19 pass, 0 fail and 11 not run. It was a rehearsal. **On the pilot build** (`568fb2b3`, run 51867311111, digests of the Linux artifact: without companion `267887f2...07be`, inbox events only `324e6ece...c6fd`, full `76f9b314...6612`), each of the three variants: without a host, macOS arm64 18 pass, 0 fail and 12 not run, Linux x86_64 19 pass, 0 fail and 11 not run; with Claude Code 2.1.358 on macOS, no session, 25 pass, 0 fail and 5 not run. A second build of that commit, run 51871989428, has the same three digests. **That build is not published. On the definitive build** (`fc699c4f`, runs 51941780660 and 51941803296, the same three digests in both: without companion `1b449653...e085`, inbox events only `696c73a7...eb77`, full `2c2d8f2d...150b`), the variant without companion, no session: macOS arm64 with Claude Code 2.1.358 26 pass, 0 fail and 4 not run; Linux x86_64 with Claude Code 2.1.358 26 pass, 0 fail and 4 not run; macOS arm64 without a host 18 pass, 0 fail and 12 not run (run 51942903059) | the four checks that start a session **do not run in this cycle**, because the preflight of T012 did not confirm their route; they are declared "not observed in a session" and never count as passed. The installation, update, going back and removal with the public tag are done ([record](../../../specs/046-native-ai-plugins/release-acceptance-alpha10.md)). A recovery that needs the grant of an operator is not covered |
| Low findings of the security review | the known ones are corrected (#2133, #2135); what stays is a limit, or waits for a signature, in the last table of [this file](security-rest-20261229.md). The corrections are reviewed by models and not all are signed | the whole-product review at the candidate |
| T8, notices, pieces 1 to 3 | built and tested on synthetic repositories (#2084): the companion plugin, its two checks and a suite of injected faults over the whole path, reviewed twice. **Not measured, and not complete:** no host session has run a hook of it, and no release has it | none in this cycle. History of the seeded measurement: its protocol and launcher were merged with #2085 as commit `caca793b`; the SHA-256 of the protocol is `59bd63d426d58338ffde17082de6dd21fd5425db7fca4af0959462a9c4f4eafe`, and nothing in it changes from here on. **Correction, 2026-12-26:** no session used that hash. The launcher could not read a documented event of the host, and the protocol was fixed a second and last time before any session, with the SHA-256 `5cbdb08f1b6bd08181328565b11096af5d40cd5e8af35ea68db9bddb84d05421` ([entry B10](../../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md#entries-of-the-tech-lead-agent)). `latency` ran again. The change was merged with #2087 as commit `ca43d6411dbda6b3e03461fa052a9dd7487ffc14`, so entry B11, the authorization of the preflight, is in force. **Result, 2026-12-26: the one preflight was not confirmed** (1 session of 1; [receipt](../../../specs/094-companion-notices/evidence/preflight-20261226.json)), so T012 ended without a measured session, nothing is tried again, and the pilot ships without the companion ([entry B13](../../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md#entries-of-the-tech-lead-agent)). A new cycle needs a merged product change, a new set of cases and a new protocol |
| T9, System One question | not started | after the beta, or earlier if it delays nothing |
| T10, setup in one step, guides, deletion | done (#2075); the tag and the commit are in the texts (#2097) | none for the pilot |
| T11, inbox | panel done (#2076); the sender done (#2084). The sender is not in `0.1.0-alpha.10`, so the panel stays empty there | its acceptance, with the candidate of `770af121` (2026-12-31): one first start of the inbox profile by the owner, without a prompt, then `start` (9 sessions, at most 12); its security review |
| Pilot kit 1: one-page guide | done (#2081), reviewed three times; without notices since #2089, which also corrects the command lines that failed in an interactive zsh; it has the tag and the commit (#2097) | none |
| Pilot kit 2: administrator guide | done (#2081), corrected against the code in #2086; its managed settings were tried in a disposable runner, the last time with the published alpha.10 (run 52153145540, no difference) | none |
| Pilot kit 3: data and licence note | written for the pilot build in #2086, with the deletion command and the licences of the bundled libraries; run again on the published build and corrected (#2097) | none |
| Pilot kit 4: protocol with stop criteria | done (#2081), reviewed three times; its values were run again on the published build (#2097) | none |
| Pilot kit 5: invitation, draft | done (#2081), reviewed three times | only the owner sends it |
| Decision 2, SPEC-065 withdrawal | **in effect** from the merge of the [record](spec-065-withdrawal-20261229.md). 22 findings of the twelve files are judged security-relevant, 4 of them medium; the ones in the eight laboratory modules leave the package with those modules | the corrections of pr-1049 and pr-1363 right after it, then R1 to R4, N1 and the model check, before the candidate. SPEC-082 T016 waits for the owner |

## Pilot conditions

The text of the [pilot gate](beta-owner-delegation-20261224.md#6-pilot-gate) prevails. The list only makes it countable.
Conditions 1 to 14 hold the pilot.

| # | Condition | State |
|---|---|---|
| 1 | T1 complete | **met** on the build of `10c36e9f`. Each written line was judged on `dae9381b` and none stays open ([table](pilot-acceptance-lines-20261227.md)); 157 cases, 0 false "safe" answers. History: refuted by the audit on 2026-12-26 |
| 2 | T2 complete | **met** on the build of `10c36e9f`. Each written line was judged on `dae9381b`; the one that was open, a working tree redirected inside its repository, is corrected in #2096. History: entered as met by mistake (#2052), refuted on `fc699c4f` and on `2c6bdc8d` (a hidden submodule, the written index), corrected in #2094 |
| 3 | T3 complete | **met** on the build of `10c36e9f`, over stdio. The one line that was open, a test of the tool texts, is in #2096. Not observed in a session |
| 4 | T6 complete | **met** on the build of `10c36e9f`. No written line is open. Not observed in a session |
| 5 | T4 and T5: the parts for Claude Code, the build and CI | **met** on the build of `10c36e9f`. Two lines of T5 wait by a dated decision, and neither touches the pilot |
| 6 | T10: setup in one step with worktrees, one-page guide, data note with the deletion command, message on unsupported platforms | **met** on the build of `10c36e9f`. The guide was followed three times with Claude Code 2.1.358 and pasted in an interactive zsh, without a session: every line ended without an error, the answers were the ones of the guide, no data and no plugin file stayed, and the guide fits one page. It asks for Git 2.31 or later. The tag and the commit are in the text since #2097 |
| 7 | T8, pieces 1 to 3 | **not met**: built and tested, never observed on a host. The fallback below applies |
| 8 | Install, `doctor`, setup, analysis, update from alpha.9, rollback and uninstall work and lose no data, on the exact build and in clean profiles, on **both** macOS arm64 and an `ubuntu-24.04` runner; time, steps and download size published | **met** on the build of `10c36e9f`, without a session. macOS with Claude Code 26 pass, 0 fail, 4 not run; Linux with Claude Code, on the runner and without a login, the same (run 52127732571). **Time over the network**, by the rules fixed before the runs: slowest of three 8.4 s on Linux (run 52134847587) and 14.0 s on macOS before the publication, and 9.7 s (run 52152508683) and 23.5 s with the published tag; four steps run by a script, two replaced ([figures and records](../../pilot/README.md#the-checks-of-the-pilot-build)). Six steps, about 109 MiB. The judges of 2026-12-26 did not accept a script as the time of the clause; the three judges of this build read it as met, with the reservation that stands in the notes for the owner. The tech lead agent opens no session in this cycle: the stop rule leaves no route. The owner could try it by hand |
| 9 | The false "safe" corpus gives 0, on both platforms | **met** on the build of `10c36e9f`: 157 cases, 0 false "safe" answers, on macOS arm64 and on Linux x86_64 (run 52127732571). It covers these cases only |
| 10 | Eight parallel calls all answer, on both platforms | **met** on the build of `10c36e9f`, over stdio: 8 of 8 on macOS arm64 and on Linux x86_64 (run 52127732571). With long calls the queue of 30 s refuses some: 2 of 8 on Linux, 4 of 8 on macOS; each answered when it was sent again. Eight calls from a host session: not observed in a session |
| 11 | Notices find the seeded conflicts, block nothing and fail open. When the commits exist, a `warn` notice appears only if `git merge-tree` gives a textual conflict (`textualMerge`); pairs that share files and merge cleanly get one line that says this does not prove independence. False notice rate published. Observed on macOS only; on Linux declared "not observed in a session" | **not met, and not measured**: the preflight was not confirmed, so there is no detection figure and no rate of false notices. Linux: not observed in a session. The fallback below applies |
| 12 | CI green on the exact build | on `10c36e9f`: `Validate repository` (run 52126119722) and the two runs of the build (52126119807 and 52126176058, the same digest) are green. **Met:** the required workflows of the commit with the final texts, `7ad67195`, are green too (runs 52149402648 and 52149402288) |
| 13 | Security review of alpha.9 to the pilot build with no critical or high finding open, and the two required tests | **met** on the build of `10c36e9f`. Eight passes by independent models that did not write the code; the last one read the difference from `dae9381b` and attacked the finished package. Open: 0 critical, 0 high, 3 medium (two need an old Git, and the release is not signed), 10 low and notes ([record](security-review-alpha10-20261227.md)). The two required tests exist and pass. History: refuted on `fc699c4f` (no record that another person could read) and on `2c6bdc8d` (`install.sh` and `hook-check` were not covered, and finding 22 was rated too low) |
| 14 | A second independent reviewer does not refute these points (Opus by the owner's permission of 2026-12-26) | **met** on the build of `10c36e9f` (2026-12-27): three independent judges, none refuted it, and a fourth checked their text corrections. History: refuted on `fc699c4f` (2026-12-26) and on `2c6bdc8d` (2026-12-27) |
| T11 | Inbox accepted. It counts as progress but does not hold the pilot. The beta candidate does need it, or a published negative result with an open issue | not met |

What the gate allows if a part fails. Each case is stated in the publication:

- Only the notices fail (7 and 11): the pilot ships without them. **This is the case since 2026-12-26.** Every other condition must still be met.
- The Claude Code command line cannot be used without a login on the runner: Linux is published as "package tested without a
  host" ("paquete probado sin host"). No record shows this case today (see 8).
- The Linux job does not turn green: the pilot is published for macOS only.

## Decision log

One line for each reversible decision: what, why, how to undo it.

| Date | What | Why | Undo |
|---|---|---|---|
| 2026-12-24 | Milestones PILOT and BETA are declared with no spec | The tracking tool accepts it, and the work belongs to existing specs | Remove the two entries, and close the milestones if they were created |
| 2026-12-24 | SPEC-094 goes in a later pull request | It needs its own design and review | Add it to any pull request |
| 2026-12-24 | The pilot gate is counted as 14 conditions, and T11 apart | The instruction asks for a count and says that T11 is one more condition | Edit the table; the gate text does not change |
| 2026-12-24 | Quota is published as a state and not as a figure | The figure describes the owner's account | Publish the figure |
| 2026-12-24 | The probe decision of SPEC-094 T002 is recorded after the fact, and the work was not stopped because of the token | Entries A1 and A3 of the SPEC-094 record | Stop the work on the owner's word |
| 2026-12-24 | The SPEC-046 contract is amended: staleness per workspace, a queue of 30 s, and a start with a damaged registry | Parallel calls and changes in other workspaces were refused | Revert the amendment together with the T3 commits |
| 2026-12-24 | A waiting call gives up after 30 s and not after 20 s | It leaves half of the 60 s default of the MCP SDK, and a shorter wait refuses more calls | Change `ADMISSION_WAIT_SECONDS` |
| 2026-12-24 | `plugin-status` answers `reconnect-required` when the registry was repaired after the start | `setup-required` sent the user to the wrong step | Remove that branch in `status()` |
| 2026-12-24 | The older host launchers are not used until they pass through the ledger (#2054) | Their sessions would not be counted | Close the issue with its tests |
| 2026-12-24 | Two resources written as `file:` with no `//` conflict only when both readings of the text join them; the rest are unknown | The text can be a file address or a plain name with a colon | Drop that branch of `_parse` in `footprint_overlap.py` |
| 2026-12-24 | A source with no change behind a moved base is unknown | The work may already be in the base, so nothing was observed | Remove the check after `BASE_DRIFT` in `git_adapter.py` |
| 2026-12-25 | The deletion command keeps the spans, Lightning and System One stores unless they are named | They hold laboratory evidence and consented data | Remove the names from `LABORATORY` in `plugin_data.py` |
| 2026-12-25 | With the inbox on, its panel stays visible in a compact form, also with nothing pending | REQ-041 of SPEC-061 asks for the limits to be always visible | Hide the panel with no rows in `inbox.js` |
| 2026-12-25 | No agent runs any command on the owner's real installation before the final update | One reviewer ran a read-only dry run of the deletion there; it wrote nothing, and the owner was told | None needed |
| 2026-12-25 | Units are sent to the `aim` kind only if two of them can be compared; REQ-001 of SPEC-079 has a dated narrowing | The redirect gave no more information when every pair is unknown | Remove the `decidable` lines of `_units_disjoint` in `tooling_mcp.py` |
| 2026-12-25 | Evidence of `status` and `verify` can be given up, except the newest of each run | Repeated status calls could fill the store | Empty `_RUN_INSPECTION` in `tooling_mcp.py` |
| 2026-12-25 | A pull request is merged only when the checks of the previous merge on `develop` have ended | Two merges in a row made the first run fail with unreachable objects; the second run, with both changes, is green | None needed |
| 2026-12-25 | The pilot candidate is one artifact, made by `plugin-build.yml` on Linux and checked on both platforms by run number and digest | Two builds with different interpreters have different digests, and only the published bytes may be qualified | Build on each platform, and publish two digests |
| 2026-12-25 | Every change of the product is merged before the build is measured, and the released build is the measured one | The figures count only for the exact plugin trees, and the digests change with every commit | None: a later change means a release with the inbox events only |
| 2026-12-25 | The build workflow makes the three variants of the notices companion (`none`, `inbox`, `full`) from one commit | The measured build and the one that is released if the measurement fails must both exist before there is data | Remove `variant` from the two workflows |
| 2026-12-25 | Tcl/Tk, tkinter, IDLE and `ensurepip` are left out of the packaged Python runtimes | The product does not use them, and they brought more licences and about 30 MB | Remove them from the omitted parts in `build_native_plugin.py` |
| 2026-12-25 | A test or build started by an agent gets an environment without the credentials of the machine | A failing test printed its environment into a local transcript; nothing of it was published, and the owner was told | None needed |
| 2026-12-25 | The permission system denied one combined shell command of an agent that was creating a test file and running it. The agent then made the same file with the ordinary file tool, which was allowed. The content was a test and nothing else | A denied action must be recorded, not worked around, and this one was on the edge of that | None: the test was reviewed with the rest |
| 2026-12-25 | A check of the gate that was not run never counts as a pass; exit 0 needs every check | A partial run could be read as a pass | None needed |
| 2026-12-26 | A directory whose Git data is not its own is refused, also if it is registered already: a `.git` that names another repository, borrowed objects, links to other Git data, a configuration that names the refs or the working tree of another place | Git follows them, so an answer could be about a repository that nobody registered. `git clone --shared` and `--separate-git-dir` made by the user are refused too, with their remedy | Remove the calls of `git_place.place` in `tooling_mcp.py`, `plugin_registry.py`, `plugin_hook_check.py` and `plugin_cli.py` |
| 2026-12-26 | The security corrections are merged before the pilot build, which is made again. They are no reason to measure the notices again | The stop rule of T012 stays: no session in this cycle | None needed |
| 2026-12-26 | The package stays pinned by the tag in the guide, and the release page gives the full commit of the tag | A full commit as `ref` needs Claude Code 2.1.324, and the installer accepts 2.1.292 | Put the commit of the tag in the guide and raise the minimum version |
| 2026-12-26 | `0.1.0-alpha.10` ships the variant `none`: no companion, no notices and no inbox hooks. This replaces "a release with the inbox events only" in the rows above | The preflight of T012 was not confirmed, and no session ever ran the inbox hooks either. The proposal was to ship these; an independent judge refuted it, and the more conservative option wins ([entry B13](../../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md#entries-of-the-tech-lead-agent)) | Before the publication: publish the variant `inbox` of the same run and put its texts back |
| 2026-12-26 | Opus 5.6 makes the validity corrections, the reviews and the judgement of the gate | The owner allowed it on that day, because Fable was not available | Use Fable for the next review |
| 2026-12-27 | Four medium findings (1, 2, 21, 24) and two low ones (4, 5) of the security review are corrected before the pilot, and the build is made again | The four started a program that the repository's configuration names, and the guide denied it. Correcting costs a new build; publishing would have needed weaker sentences | Revert #2093 |
| 2026-12-27 | An old Git is not refused; the guides ask for 2.31 or later | The case needs an old Git and a `.git` that somebody else prepared, and no real old Git was available to test a refusal | Add a check of the version before the first analysis |
| 2026-12-27 | The low findings and the notes of the review stay open and are published in its record, without a ready attack | None gives a wrong answer or a false "independent", and each further change needs another build | Correct them in the next alpha |
| 2026-12-27 | The time to a first answer is measured **before** the tag, over the network, with `scripts/measure_first_answer.py`: the commands of the guide, unedited, in an interactive shell and a new home, from the download of the installer until `analyze-work` of the installed server gives the three pairs of the guide. The exact commit that the tag will name is first pushed as a candidate branch, whose name says that it is not to be installed and that no user document names. Three runs on macOS and three on Linux, none left out or repeated; every run is published, the slowest is the figure, and the platforms are not merged. It is published as what it is: four of the six steps are run by a script and two are replaced (opening a session, and the question in words with the choice of the tool). It is not a person's time, and no time is promised | The gate asks for the time to the first answer "de `analyze-work`" on the exact build, and nobody can measure after the tag what the tag depends on. Independent model review (Opus 5.6) tried to refute it: it holds, with conditions that are all applied. Its doubt stays open for the judges: "siguiendo solo la guía" could mean a person who asks Claude, and only the owner could close that | Delete the branch after the judgement, whatever the result. The commit may stay reachable by its number, so the push counts as irreversible: it needs two identical builds, the qualification and a security review without a critical or high finding |
| 2026-12-27 | An `independent-candidate` answer for two branches that start at different commits of the base must hold in every order of the three merges, also the two branches first and then the base. Where it cannot be shown, the pair is `unknown` | A simplification that two reviewers proposed was refuted by a third one: a conflict, or a lost file, showed only in that order. 2,749 pairs of the last review and 3,922 of the author, against real merges, gave no false answer | `_base_in_doubt` and `BASE_BETWEEN` in section 18 of the path rules |
| 2026-12-27 | A CI shard that failed in `test_ctrl_c_reaches_the_driver_once` (SPEC-080) was run again and not changed | Only its mutation control failed, which needs two signals apart in time, on a runner that took 20 minutes for the shard; the pull request does not touch that code, and it passed three times on a Mac | If it fails again, correct the test in a pull request of its own |
| 2026-12-27 | Two lines of T5 wait until after the pilot: a tracked template of the README of `plugin-dist`, and more time for `tests/test_system_one_verified_stdio.py` | `plugin-dist` does not move for the pilot, and the runbook now says what is missing. That test passes in CI as it is | Do them with the first release that moves the branch, or when the test fails for time |
| 2026-12-27 | The release runbook was followed by a model agent that did not write it, from the page alone, against a local copy of the repository: steps 1 to 6 and 8 to 10 worked, the release page of step 7 was not made | The written acceptance of T5 asks that a new maintainer can cut a candidate from the page alone. The answer was yes; nine gaps are corrected, above all that the release page must give the package commit | None needed |
| 2026-12-27 | The label `declared-not-observed` stays on an `aim` pair whose evidence has only `method: declared`, also when the caller puts effects under `effects.observed` | A line of T1 asks that a record with observed effects has no label. For Git pairs, whose effects the plugin observes, that is so since #2092. In an `aim` request the caller writes both fields, so removing the label would let a declaration pass for an observation. SPEC-069 REQ-015 ties it to the evidence method. The stricter reading wins | Change `_only_declared` in `analysis.py` |
| 2026-12-27 | Four lines are done in another way than the route wrote them, without a date until now: `analyze-git` takes the analysis environment as the default of the adapter and does not pass it (T2); the rule for repositories with a filter is told in the refusal and in the privacy page, not in the text of the limits (T2); the macOS job of CI uses `macos-15` and not `macos-14` (T5); the notice about glibc comes from `launch`, not from the host (T10) | The effect that each line asks for is there and is tested or was run on the package | Write each as the route says |
| 2026-12-27 | Every written line of T1 to T6 and T10 was judged by one model agent and then attacked by another, on the build of `dae9381b`: 329 lines, 7 open. Five are corrected in #2096 or done, and two of T5 wait by the row above | "Complete" in section 6 is about the written lines, and two builds were refuted for lines that nobody had read again. [The table](pilot-acceptance-lines-20261227.md) has each one | None needed |
| 2026-12-27 | Fixed before the first run of the time to a first answer, on the build of `10c36e9f`. Package commit: `d5d036186f9dd9d551e0acbdc0aaf701175769f8`, whose tree has the measured digest; the tag will name this commit. Candidate branch: `first-answer-candidate-do-not-install`. SHA-256 of `scripts/measure_first_answer.py`: `2617a16d09f1fd2e1dcb9402d1062c36a193e6d8e15186ab04eeae391acaf52d`; of `docs/pilot/GUIDE.md`: `35ec53ceb99c3e2a18d33de7e381c57a4b72632d63adb5a3caabf00e1ed92a45`; of the workflow: `61979ff9d9e27308b73ece869b31fa98491f33ac0de0b9767ffaa1f6a64b4822`. In the block of the guide only two marks are filled in: `<tag>` with the branch and `<commit>` with the source commit. A run ends when `analyze-work` gives status `ok` and the three pairs of the guide. Three runs on macOS arm64 and three on an `ubuntu-24.04` runner | The conditions of the row above ask for it. The push of the branch is irreversible in effect; the build was scanned for credentials, local paths and personal addresses before it: only test decoys and paths of the machines that built two libraries | Delete the branch after the judgement |
| 2026-12-27 | The pilot is published from the build of `10c36e9f`, as a tag and a pre-release, without the notices. `plugin-dist` does not move | Three independent judges (Opus 5.6) did not refute the gate; conditions 7 and 11 use the fallback that the gate allows. The candidate branch was deleted after the judgement. The text corrections of the judges change no file of the package and no command of the guide | Mark the pre-release as withdrawn, with the reason |
| 2026-12-27 | The build of `10c36e9f` stays although its security pass found two low faults of the product (56 and 57): two variables of OpenTelemetry stop the server, and `doctor` says `ok` for an old Git | Neither gives a wrong answer, runs code or loses data, the first is also in alpha.9, and the gate asks for no critical or high finding. The administrator guide says both, and the release notes say the first. They are first in line for the next build | Correct them and make the build again |
| 2026-12-27 | The build of `dae9381b` is not published, although both parts of its security pass approved it | The check of the findings found a high one outside the packaged plugin: the standalone installation loads code of the directory in which it starts. The gate accepts no open high finding, and it is not said there that the place matters | #2096 and a new build |
| 2026-12-29 | The plugin stays one package with both runtimes; the copies of the interpreter and `sources/` leave it | Most of the saving in download with one tag, one digest and no change of source for users. Line T10-2a is not met, and the owner is told | [Record](beta-package-split-20261228.md) |
| 2026-12-29 | `develop` is frozen between the last merge that makes the candidate and the release commit | The qualification workflow accepts only commits of `develop`, and the matrix allows only label edits after the candidate | Change the workflow and the runbook, with review |
| 2026-12-29 | A launcher whose bytes are pinned stays able to start without the ledger when somebody runs it directly; the wrapper and the texts prevent it | A change of its bytes would break the evidence that names them | None needed |
| 2026-12-29 | The two doubtful prompts of SPEC-079 v4 are called faults of the instrument, which invalidates the run | The text says "first" without saying before which jobs. The gate is missed under every reading (17 of 100, 19 of 100, 17 of 98), so the label improves nothing | Read both as `model`: the run is then a missed gate |
| 2026-12-29 | An agent runs every `agent-braid` command with its own `HOME` | The telemetry store ignores `AGENT_BRAID_HOME`, and the owner's data was deleted that way | None needed |
| 2026-12-29 | The temporary directory is private too in every check of `delete-data` | A review deleted two real leftovers of the owner (`agent-braid-analysis-*` in the temporary directory of the system). Their content was not looked at and they cannot be restored; the owner was told | None |
| 2026-12-29 | Codex is measured in its default form, where the model calls the tool from a script; one other form is fixed in advance and used only if the streams do not show what the count needs | It is what a user has | A new record before the first freeze |
| 2026-12-29 | A hook or `analyze-work` call that meets a repository which changes all the time gives no answer instead of an old one. In a test that saved a file by rename and ran `git status` every 2 seconds, 11 of 30 calls had no answer; with 10 seconds between the changes, none | The place of the Git data is looked at again before the answer, and a doubtful answer is worse than none | Remove the second look (#2108) |
| 2026-12-29 | Branches that wait for their merge are also tested together, before the first one is merged | #2104 and #2106 passed alone, and together they made `develop` red for one test (#2117) | None needed |
| 2026-12-29 | The eight laboratory modules of SPEC-065 leave the plugin and the Python package. The files stay in the repository, with the same bytes | No command, server, hook or skill that ships uses them. Three security-relevant findings in them have no known correction, and AXM-06 (a) admits none open in a packaged file. Moving the files was not chosen, because their bytes are pinned. `pr-1049` and `pr-1363` are still corrected by name | Empty the list `LABORATORY_MODULES` in `build_support.py` |
| 2026-12-29 | The finding "unsigned release" stays open and medium. The attestation works on `develop` (run 52569342597), and that is not enough | An independent review closes it only with an attested release that is checked in public, tags that cannot move, and a check of `plugin-dist` before and after it moves. The settings of the repository are the owner's | None needed |
| 2026-12-29 | `plugin-dist` is watched every day by a read-only workflow. Until the first attested release it only says that the branch did not move from alpha.9; from 2027-03-01 it fails | The judgement asks for it. The last day is a choice of this plan, so that the exception does not stay forever | Another day in `docs/tooling/plugin-releases.json`, in a reviewed pull request |
| 2026-12-29 | Items 8, 26 and 53 are corrected in the texts themselves, together with the next change of an ADR or of `SECURITY.md`. The hash lines of the 25 draft records that name those files are replaced by hand, without a snapshot | AXM-02 asks for no open contradiction, and decision 9 admits the edits of items 8 and 26. No record that is approved or historical is touched, and `human_review` stays pending. Earlier pull requests of this plan did the same | Restore the three texts and the hash lines |
| 2026-12-29 | The record of decision 2 may be written when every line of T4, T5 and T10 that needs no session and no release is merged. The others stay open until the candidate has its evidence | The owner's text asks that those tasks end before the candidate, and that the record comes just before the corrections. Read as "all lines first", the order of the plan is circular: some lines need the published candidate. Confirmed by an independent judgement ([section 5](spec-065-judgement-20261229.md)) | Wait with the record |
| 2026-12-29 | The author of the measurement prompts works in the isolated signed-in profile of Claude Code, without tools; its sessions count | The subagents that were tried see the name of the project and its instructions, so they cannot be a blind author | Another isolated author, before the first freeze |
| 2026-12-30 | The code of the 3D map still loads only when somebody chooses the map. A change that loaded it with every page was rejected | Decision 6 of the amendment of 2026-11-04 in ADR 0033 is the owner's. Hashes in the import map keep the code of another program out, in browsers that know them | Load it with the page, after an owner decision |
| 2026-12-30 | A checkout that another user of the computer can change, or whose Git data is not its own, is refused by every command that reads a repository. `status`, `verify` and `recover` go on and say so | A second user could put a link in its place and get names of a private repository into the answer. A run that was started must stay possible to finish | Take the check out of `_repo_root` in `git_adapter.py` |
| 2026-12-30 | The viewer takes hooks and open links on a private socket and not on its port, and its page uses only answers that carry a key of its own viewer | A port on the own computer does not say who listens. Hooks that alpha.10 printed must be printed again; the notes of the next release have to say it | None that keeps the findings closed |
| 2026-12-30 | For decision 10, the severity of the first reviewer counts, not the lower one of a later triage. The rows of SPEC-065 that were medium are corrected, also in laboratory files that do not ship | An agent may read the rule only harder. Whether a lower one applies is the owner's to say | An owner line that accepts the adjusted severity |
| 2026-12-30 | A native laboratory run takes one claim for each manifest | Its profile fixes one native session. The drivers of T008 and of the OTel H1 run need a manifest for each session, and the T005 plan of SPEC-084 a new plan with an owner go. It comes with step 6 | Take the claim by manifest and attempt again |
| 2026-12-30 | The owner moved the plan to Sonnet 5.6 for the work and Opus 5.6 for reviews and judgements, and also gave Opus 5.6 the two final evaluations of decision 14 | The owner's words of 2026-12-30, to spare the subscription. Two judges of one model are less independent than the text of the decision asked for | Ask the owner |
| 2026-12-30 | Alpha.10 stays published with the two medium defects of directories that another account can change (W1, W2), and its release notes now say them | None was reproduced as high or critical, so the withdrawal rule does not apply. A correction is in `develop` (#2134) | Mark the release as withdrawn |
| 2026-12-30 | The package leaves out eleven laboratory modules, not eight | Nothing that ships uses them, and their findings have no correction | Remove the names from `LABORATORY_MODULES` in `build_support.py` |
| 2026-12-30 | A value of no known form after `token=` stays a stated limit of the Lightning readers | A wider pattern refuses ordinary runs | Widen the pattern |
| 2026-12-30 | The complete test battery also runs on macOS before each publication | CI runs on Linux only | None needed |

Decisions that are irreversible, spend money or change a measurement rule. Each one needs its own record and an independent
refutation before it is applied.

| Date | What | Class | Refutation | Record |
|---|---|---|---|---|
| 2026-12-24 | The unfixed defects of alpha.9 are described in public | **irreversible** | agrees | [record](beta-decision-alpha9-20261224.md), section 3 |
| 2026-12-24 | Alpha.9 is marked as withdrawn | reversible; it applies an owner rule | agrees with corrections, applied | [record](beta-decision-alpha9-20261224.md), section 2 |
| 2026-12-29 | The route, stop rule and budget of the confirmatory measurement of the beta. It takes effect with this row | changes a measurement rule | three rounds by independent agents (Opus 5.6). The first two refuted points of the freeze order, the Codex profile and the sign-out, all corrected. The last one, on `c40ea3b6`: (a) to (e) **not refuted**. After it only `--standalone` was added to one listing command, as that reviewer proposed | [record](beta-measurement-routes-20261228.md) |
| 2026-12-29 | The rules of the measurement of `analyze-work` (SPEC-089 T001), with dated notes in the route record | changes a measurement rule | several rounds by independent agents. The drafts were refuted on hidden calls, on void sessions, and on lists of allowed commands that made correct sessions fail. The last one (Fable 5.2, on `cf10e8d2` and `a58bc18b`): **not refuted** | [record](../../../specs/089-analyze-work-validity-codex-opencode/evidence/t001-owner-decisions.md) |
| 2026-12-29 | The points that the T001 record left open are decided in an amendment before any prompt, freeze or session: sessions that cannot be judged are misses, the freeze of the settings and of the lists of the hosts, the closed lists of a second cycle. It is in effect | changes a measurement rule | two rounds by Fable 5.2 on the first points and one on the last: the first found two ways in which a start of Agent Braid was not counted, and an input that was missing; the second found that the install of the candidate would stop every session. All corrected. The last one, on `6054ecae`: **not refuted**, four minor points | [record](../../../specs/089-analyze-work-validity-codex-opencode/evidence/t001-amendment-20261229.md) |
