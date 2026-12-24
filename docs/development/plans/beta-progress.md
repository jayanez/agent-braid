<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Pilot and beta: progress ledger

Working record of the [plan of 2026-12-24](beta-plan-20261224.md), so that another session can continue. It is updated when each pull
request of the plan closes. Entries are made by the tech lead agent under the owner's delegation of 2026-12-24; they are not owner
decisions, acceptance or evidence by themselves.

**Last update:** 2026-12-24, with pull request 1 (Base) prepared and not merged.

## Counters

| Counter | Value | Limit or total |
|---|---|---|
| Host sessions, Claude Code | 0 | 150 |
| Host sessions, Codex | 0 | 150 |
| Host sessions, OpenCode | 0 | 150 |
| Money | EUR 0 | EUR 40 |
| Quota | available | the state only; account figures are not published |
| Subagents | 9 before the first work wave | none |
| Pull requests of the plan merged | 0 | none |
| Pilot conditions met | 0 | 15 |
| AXM rows met on a candidate | 0 (no candidate exists) | 12; AXM-11 is waived, not met |

Host sessions are the ones started to test or measure the product, with retries and probes. If three pull requests in a row bring no
condition closer, the scope is reduced.

## Tasks

| Task | State | Next step |
|---|---|---|
| Base: records, milestones, data note | prepared | review, merge, then create the two milestones and record their numbers |
| Session and money counter | not started | needed before the first host session |
| SPEC-094, notices companion | not started | write the spec |
| T0, SPEC-079 freeze check | not started | merge alone, before any frozen file is edited |
| Shared contracts and ADR 0050, 0051 | not started | host probe, then one pull request |
| T1, analyzer: false "safe" answers | not started | write the failing corpus first |
| T2, Git: environment, moved base, textual merge | not started | write the failing tests first |
| T3, server: parallel calls and start | not started | |
| T4, `doctor` and registry | not started | pilot part first |
| T5, installer, build and CI | not started | pilot part first |
| T6, service layer and tool texts | not started | waits for T1 and T2 |
| T7, qualification script | not started | version and host as parameters |
| T8, notices, pieces 1 to 3 | not started | waits for the host probe and ADR 0050 |
| T9, System One question | not started | after the beta, or earlier if it delays nothing |
| T10, setup in one step, guides, deletion | not started | pilot part first |
| T11, inbox | not started | design, then the SPEC-061 amendment |
| Decision 2, SPEC-065 withdrawal | **not in effect** | a dated record, just before the pr-1049 and pr-1363 fixes |

## Pilot conditions

The text of the [pilot gate](beta-owner-delegation-20261224.md#6-pilot-gate) prevails. The list only makes it countable.

| # | Condition | State |
|---|---|---|
| 1 | T1 complete | not met |
| 2 | T2 complete | not met |
| 3 | T3 complete | not met |
| 4 | T6 complete | not met |
| 5 | T4 and T5: the parts for Claude Code, the build and CI | not met |
| 6 | T10: setup in one step with worktrees, one-page guide, data note with the deletion command, message on unsupported platforms | not met |
| 7 | T8, pieces 1 to 3 | not met |
| 8 | Install, `doctor`, setup, analysis, update from alpha.9, rollback and uninstall lose no data; time, steps and download size published | not met |
| 9 | The false "safe" corpus gives 0 | not met |
| 10 | Eight parallel calls all answer | not met |
| 11 | Notices find the seeded conflicts, block nothing and fail open; false notice rate published | not met |
| 12 | CI green on the exact build | not met |
| 13 | Security review of alpha.9 to the pilot build with no critical or high finding open, and the two required tests | not met |
| 14 | A second Fable does not refute these points | not met |
| 15 | T11 accepted. It counts as progress but does not hold the pilot | not met |

If only the notices fail (7 and 11), the pilot ships without them and says so.

## Decision log

One line for each reversible decision: what, why, how to undo it.

| Date | What | Why | Undo |
|---|---|---|---|
| 2026-12-24 | Milestones PILOT and BETA are declared with no spec | The tracking tool accepts it, and the work belongs to existing specs | Remove the two entries, and close the milestones if they were created |
| 2026-12-24 | SPEC-094 goes in a later pull request | It needs its own design and review | Add it to any pull request |
| 2026-12-24 | The pilot gate is counted as 15 conditions, with T11 as the last | The instruction asks for a count and says that T11 is one more condition | Edit the table; the gate text does not change |
| 2026-12-24 | Quota is published as a state and not as a figure | The figure describes the owner's account | Publish the figure |
| 2026-12-24 | The data note states the alpha.9 defects that were reproduced | A security reader must know them before installing | Replace the section when a fixed release exists |
