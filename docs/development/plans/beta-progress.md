<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Pilot and beta: progress ledger

Working record of the [plan of 2026-12-24](beta-plan-20261224.md), so that another session can continue. It is updated when each pull
request of the plan closes. Entries are made by the tech lead agent under the owner's delegation of 2026-12-24; they are not owner
decisions, acceptance or evidence by themselves.

**Last update:** 2026-12-24, with the pull request of the shared contracts.

**Alpha.9:** an independent Fable tried to refute the [record on alpha.9](beta-decision-alpha9-20261224.md) before this branch was
pushed. It agreed, with corrections that are applied.

## For the owner

**Stop and tell: a possible exposed secret (entered 2026-12-24).** The host probe of SPEC-094 on 2026-12-24 read the sign-in
token of your real Claude Code profile from the keychain and put it in the environment of the host process, so every probe hook
and every command of the ten probe sessions could read it. By the probe's protocol the hooks stored field names and never values,
and the probe's logs, transcripts and profiles were deleted afterwards. No file-access trace was made, so nothing shows that the
value was written anywhere and nothing shows that it was not. Your rule for a possible exposed secret is to stop and tell you.
This entry was made by a model agent that has no channel to you; the tech lead agent tells you directly and enters the date here.
Until then no host session of SPEC-094 is started. Whether to renew that sign-in is your choice; no agent touches the account or
the keychain. Details: [record of SPEC-094 T001](../../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md),
finding F2 and correction C1. **Owner told: pending.**

**To know (no answer needed).** Two defects were reproduced on the published alpha.9: it can call conflicting work independent, and
it can read another repository if the host starts with `GIT_DIR` set. Your withdrawal rule is read as covering alpha.9. Its
release page says that it is withdrawn, and why. `plugin-dist` stays on alpha.9, so the default
installation still gives this build until another one has passed install, update from alpha.9 and rollback on the three hosts. That follows your line about `plugin-dist`, and you can change
it. Alpha.8 and alpha.7 have the same defects. See the [record](beta-decision-alpha9-20261224.md).

**Only you can find out.** Please answer in private and not in this repository. The work does not wait for the answers.

| Question | Assumed until you answer |
|---|---|
| 1. Which operating systems do your colleagues use? | macOS arm64 and Linux x86_64 |
| 2. Do their managed settings restrict plugin marketplaces? | not known; the administrator guide will cover it |
| 3. Do their managed settings restrict plugin hooks? | hooks may be blocked, so the pilot must be useful without the companion |

## Counters

| Counter | Value | Limit or total |
|---|---|---|
| Host sessions, Claude Code | 10 (host probe of SPEC-094; all completed) | 150 |
| Host sessions, Codex | 0 | 150 |
| Host sessions, OpenCode | 0 | 150 |
| Money | EUR 0 | EUR 40 |
| Quota | available | the state only; account figures are not published |
| Subagents | 9 before the first work wave, as counted by the orchestrating agent; the repository cannot confirm it | none |
| Pull requests of the plan merged | 4 (#2046 to #2049) | none |
| Pilot conditions met | 0 | 14 that hold the pilot |
| T11 accepted (progress, does not hold the pilot) | no | 1 |
| AXM rows met on a candidate | 0 (no candidate exists) | 12; AXM-11 is waived, not met |

Host sessions are the ones started to test or measure the product, with retries and probes. If three pull requests in a row bring no
condition closer, the scope is reduced.

## Tasks

| Task | State | Next step |
|---|---|---|
| Base: records, milestones, data note | done (#2048); milestones 41 and 42 created | none |
| Base: alpha.9 marked as withdrawn | done | put the notice in the release notes file of the repository too |
| Base: credentials, checked without showing them | partly done | GitHub and Codex report a login. The Claude Code command line did not report one in the shell that was used, and OpenCode was not checked. Repeat in the test profiles before the first host session |
| Base: work sessions | started | the tracks T1 to T5 and the shared contracts are written in branches of their own |
| Base: System One prototypes | done | one local commit on the branch `preserve/native-system-one-20261224` of their own repository, not pushed |
| Session and money counter | done (#2046) | all launchers use one ledger file outside the repository, at the location that the orchestrating agent passes as `--ledger`; its counters are copied here when each pull request closes; releasing an earmark needs a dated line here with purpose, amount and reason. The older launchers are not wired to it yet |
| SPEC-094, notices companion | designed and probed on a host (10 of 12 sessions used); an independent review of its decisions asked for changes, which are being written | its own pull request with ADR 0050 and 0051 |
| T0, SPEC-079 freeze check | done (#2047) | none |
| Shared contracts and ADR 0050, 0051 | code and schemas in this pull request; the two ADRs and SPEC-094 in the next one | then T1 and T2 |
| T1, analyzer: false "safe" answers | in progress | review |
| T2, Git: environment, moved base, textual merge | first review done, corrections in progress | second review |
| T3, server: parallel calls and start | written, in review | |
| T4, `doctor` and registry | pilot part done (#2049) | the rest after the pilot |
| T5, installer, build and CI | pilot part reviewed, pull request #2050 | merge |
| T6, service layer and tool texts | not started | waits for T1 and T2 |
| T7, qualification script | not started | written in step 5 of the plan, with version and host as parameters; first use is the pilot |
| T8, notices, pieces 1 to 3 | not started | waits for ADR 0050, T1 and T2 |
| T9, System One question | not started | after the beta, or earlier if it delays nothing |
| T10, setup in one step, guides, deletion | not started | pilot part first |
| T11, inbox | not started | design, then the SPEC-061 amendment |
| Pilot kit 1: one-page guide | not started | with T10; the gate needs it |
| Pilot kit 2: administrator guide | not started | managed settings, fixed version, removal |
| Pilot kit 3: data and licence note | written for alpha.9 | update it for the pilot build, with the deletion command; the gate needs it |
| Pilot kit 4: protocol with stop criteria | not started | write it before the pilot is published |
| Pilot kit 5: invitation, draft | not started | only the owner sends it |
| Decision 2, SPEC-065 withdrawal | **not in effect** | a dated record, just before the pr-1049 and pr-1363 fixes |

## Pilot conditions

The text of the [pilot gate](beta-owner-delegation-20261224.md#6-pilot-gate) prevails. The list only makes it countable.
Conditions 1 to 14 hold the pilot.

| # | Condition | State |
|---|---|---|
| 1 | T1 complete | not met |
| 2 | T2 complete | not met |
| 3 | T3 complete | not met |
| 4 | T6 complete | not met |
| 5 | T4 and T5: the parts for Claude Code, the build and CI | not met |
| 6 | T10: setup in one step with worktrees, one-page guide, data note with the deletion command, message on unsupported platforms | not met |
| 7 | T8, pieces 1 to 3 | not met |
| 8 | Install, `doctor`, setup, analysis, update from alpha.9, rollback and uninstall work and lose no data, on the exact build and in clean profiles, on **both** macOS arm64 and an `ubuntu-24.04` runner; time, steps and download size published | not met |
| 9 | The false "safe" corpus gives 0, on both platforms | not met |
| 10 | Eight parallel calls all answer, on both platforms | not met |
| 11 | Notices find the seeded conflicts, block nothing and fail open. When the commits exist, a `warn` notice appears only if `git merge-tree` gives a textual conflict (`textualMerge`); pairs that share files and merge cleanly get one line that says this does not prove independence. False notice rate published. Observed on macOS only; on Linux declared "not observed in a session" | not met |
| 12 | CI green on the exact build | not met |
| 13 | Security review of alpha.9 to the pilot build with no critical or high finding open, and the two required tests | not met |
| 14 | A second Fable does not refute these points | not met |
| T11 | Inbox accepted. It counts as progress but does not hold the pilot. The beta candidate does need it, or a published negative result with an open issue | not met |

What the gate allows if a part fails. Each case is stated in the publication:

- Only the notices fail (7 and 11): the pilot ships without them.
- The Claude Code command line cannot be used without a login on the runner: Linux is published as "package tested without a
  host" ("paquete probado sin host").
- The Linux job does not turn green: the pilot is published for macOS only.

## Decision log

One line for each reversible decision: what, why, how to undo it.

| Date | What | Why | Undo |
|---|---|---|---|
| 2026-12-24 | Milestones PILOT and BETA are declared with no spec | The tracking tool accepts it, and the work belongs to existing specs | Remove the two entries, and close the milestones if they were created |
| 2026-12-24 | SPEC-094 goes in a later pull request | It needs its own design and review | Add it to any pull request |
| 2026-12-24 | The pilot gate is counted as 14 conditions, and T11 apart | The instruction asks for a count and says that T11 is one more condition | Edit the table; the gate text does not change |
| 2026-12-24 | Quota is published as a state and not as a figure | The figure describes the owner's account | Publish the figure |

Decisions that are irreversible, spend money or change a measurement rule. Each one needs its own record and an independent
refutation before it is applied.

| Date | What | Class | Refutation | Record |
|---|---|---|---|---|
| 2026-12-24 | The unfixed defects of alpha.9 are described in public | **irreversible** | agrees | [record](beta-decision-alpha9-20261224.md), section 3 |
| 2026-12-24 | Alpha.9 is marked as withdrawn | reversible; it applies an owner rule | agrees with corrections, applied | [record](beta-decision-alpha9-20261224.md), section 2 |
