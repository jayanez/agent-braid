# SPEC-089: Analyze-work validity on Claude Code, Codex and OpenCode

**Milestone:** Host parity (owner decision of 2026-11-27, phase F7 of the cleanup plan).
Third specification of the umbrella, home of the measurement of
[issue #1700](https://github.com/jayanez/agent-braid/issues/1700), and the confirmatory
measurement of the beta (step 7 of the
[owner's instruction of 2026-12-24](../../docs/development/plans/beta-owner-delegation-20261224.md)).
The folder name is older than the scope and stays, because identifiers and links use it.

**Status:** draft. The decisions of T001 are written in a
[dated record](evidence/t001-owner-decisions.md) of 2026-12-29, "the T001 record" below. They take
effect when an independent agent has failed to refute them. No prompt, protocol, freeze, session or
result exists. The record was changed on the same day to agree with the
[host facts](evidence/host-facts-20261229.md), and lists which changes make an earlier draft less strict.
Nothing here authorizes a run.

## Purpose and scope

The measurement answers one question: when the user names the tool, does a host model send a valid
`analyze-work` request? It covers Claude Code, Codex and OpenCode on macOS arm64 with the candidate
build of the beta. One measurement serves two rows of the
[exit matrix](../../docs/development/plans/alpha-exit-matrix-20261222.md): AXM-03 (one confirmed target,
the capability is `analyze-work`) and AXM-04 (request validity for each host).

[SPEC-079](../079-kind-choice-tool-fix/spec.md) measured another thing, on Claude Code only: if a natural
request leads to a call. Its result does not transfer here.

Evidence (SPEC-069 T010 held-out run, set `spec069-held-out-v1`, 10 prompts by 3
repetitions, arm `final`; the set is spent; source:
`docs/tooling/NATIVE_PLUGINS.md` section "Measured host validity",
`specs/069-aim-request-authoring/evidence/native-runs-t010-heldout-final*.json`, and
#1343):

| Host | Valid at first attempt (Wilson 95%) | Prompts valid (of 10) | Missed prompts |
|---|---|---|---|
| Claude Code | 27/30 (0.74 to 0.97) | 9 | HELD-04 |
| OpenCode | 27/30 (0.74 to 0.97) | 9 | HELD-04 |
| Codex | 24/30 (0.63 to 0.90) | 7 | HELD-02, HELD-04, HELD-05 |

The D4 target was not met on any host and the owner accepted that as a documented
deviation on 2026-11-12; it is not a pass. HELD-04 failed on every host with one
signature. On 2026-11-20 (BL.2b, `docs/tooling/NATIVE_PLUGINS.md`) the owner attributed
HELD-04 to the analyze skill's dependency rule and the skill changed; no host run has
measured that change, and the table above predates it; the causes of HELD-02 and
HELD-05 on Codex are unexplained.

Not measured yet:

- the three hosts after the changes of SPEC-079 and `0.1.0-alpha.10`;
- the unexplained HELD-02 and HELD-05 results on Codex. This measurement uses a new set and does not explain them.

Out of scope (each is stated as a requirement with its REQ ID below):

- Any tool, skill or scorer change (REQ-003).
- Reusing a spent set, including `spec069-held-out-v1` (REQ-002).
- A claim for a host that was not measured (REQ-004).
- A route trial, or a session of a cycle, before its own dated authorization (REQ-007).
- The Braid Lightning runner (REQ-008).

## Authorities

[CONSTITUTION.md](../../CONSTITUTION.md) clause zero and Articles 0, 5, 13, 14, 19, 20;
[GOVERNANCE.md](../../GOVERNANCE.md);
[ADR 0021](../../docs/adr/0021-codex-claude-tooling-integration.md) (EUR 0
subscription route); the owner's decisions 4, 6, 7, 8 and 14, his limits and step 7
([record](../../docs/development/plans/beta-owner-delegation-20261224.md)); the exit matrix, AXM-V, AXM-03,
AXM-04 and AXM-07. Read, not edited: SPEC-069, SPEC-078, SPEC-079, SPEC-088. Document hashes are
kept in `assurance.json`.

## Requirements and acceptance scenarios

Amended on 2026-12-29. The T001 record has the text before the amendment, the reason and the words of
the authority for each change.

**REQ-001 Decisions before prompts.** The T001 record fixes OD-A to OD-E, and an independent agent tries to
refute it, before any prompt of the measurement exists.

- **SC-001:** Given the commit that adds the T001 record and the review of that record, when their dates are
  compared with the date of the first prompt, then both are earlier, and the review says that the record was
  not refuted.

**REQ-002 New set and package check.** The measurement MUST NOT use a prompt of an earlier set, development
sets included. Its set is new, is frozen before any session, and passes the package check of the T001 record
(section 3), which replaces Gate 0.

- **SC-002:** Given the frozen set, when the package check runs on it and on every earlier set, then no
  prompt, no run of 8 words and no set of tasks is shared, and its six checks pass on the candidate build.

**REQ-003 No tool, skill or scorer change.** The measurement MUST NOT change the MCP tool, the skills, the
guidance bytes under test or the scoring rules. It uses `scripts/spec069_scoring.py` unchanged. The driver and
its checks around the scorer are a separate change, and they can only lower a result.

- **SC-003:** Given the change set of this specification and the one of the driver, when their paths are
  listed, then none is a tool, skill, guidance or scorer file, the scorer has the SHA-256 of the T001 record,
  and a test shows that the driver never gives `meets` where the scorer does not.

**REQ-004 No claim for an unmeasured host.** The report MUST NOT state a validity result for a cell without
recorded results.

- **SC-004:** Given the final report, when each claim is traced, then it names a host, model, build and set
  that has recorded results.

**REQ-005 Unmeasurable host is `unobserved`.** A host that cannot be measured (for example a
`route-unverified` host or one without an executable) is recorded as `unobserved` with the reason, and is
neither dropped silently nor filled in.

- **SC-005:** Given a host that cannot run, when the report is produced, then the host appears with outcome
  `unobserved` and its reason.

**REQ-006 Every result is published.** Each cycle is published with its figures, also a missed, inconclusive
or ended one, with the content that section 10 of the T001 record lists. A missed threshold is a valid outcome
and is reported as missed.

- **SC-006:** Given a cycle that misses or ends early, when its report is produced, then it has every item of
  the list, the word used is missed or inconclusive, and the specification is still complete.

**REQ-007 Cycles, route and authorization.** The measurement has at most two cycles. The second one needs a
merged product change, a new set and a new candidate. Subscription comes first; the API is only for Codex or
OpenCode, only when their subscription does not serve, and is chosen before the first freeze record. The
route trials start only after a dated authorization of their own, and each cycle only after another one. Each
shows its conditions of section 5 of the T001 record. This specification grants no execution authority.

- **SC-007:** Given any run record, when it is inspected, then it cites the authorization that covers it,
  the one of the route trials or the one of its cycle, with an earlier date, the route of each host and the
  session ledger, no third cycle exists, no session of Claude Code used an API route, and
  `executionAuthorization` is `false` in every output.

**REQ-008 Dependencies.** SPEC-079 T010 ([#1513](https://github.com/jayanez/agent-braid/issues/1513)) has
converged before any prompt is written. The measurement MUST NOT use the Lightning runner; SPEC-088 is a
condition only for a run that would use it.

- **SC-008:** Given the dependency records and the driver, when the first prompt is written, then SPEC-079
  T010 is converged, and the driver does not start a run through
  `agent_braid/lightning_runner.py`.

**REQ-009 Three hosts.** Each cycle measures Claude Code, Codex and OpenCode on macOS arm64 with the candidate
build and the same ten prompts. If one of them has no complete result, the measurement does not meet its
threshold.

- **SC-009:** Given the results of a cycle in which one host has 29 sessions or none, when the verdict is
  computed, then it is not `meets`.

**REQ-010 Threshold.** For each host, over 10 prompts and 3 repetitions with explicit invocation, 10 of 10
prompts are valid with at most one retry after a refusal by Agent Braid, and at least 8 of 10 are valid at the
first attempt. A prompt counts only if all three repetitions are valid. Every `analyze-work` call that was
started is an attempt, also one that a script of the host makes, and a session with an unreadable line, or with
a script that may hide a request for an analysis, is a miss. A request for an analysis in another way, or for a
tool that is in no closed list, before the first call has ended leaves no valid first attempt. Where the stream does not show the order or the
number of the calls, the reading that counts against the host is taken. No prompt misses the first attempt on
all three hosts. The words valid, first attempt, retry and void session have the meaning of section 2 of the
T001 record.

- **SC-010:** Given synthetic results with 30 valid sessions on each host, when three prompts of one host each
  miss the first attempt in one different repetition, or one session is not valid within a retry, or one
  prompt misses the first attempt on the three hosts, or in one session a valid call follows one that was only
  started, one on an unreadable line, or one inside another tool than the script tool of Codex, or a refused one that a script
  hides or that the same script made, or a refused call of the tool `analyze` or of the
  command line, or overlaps a refused one that could be the first, or follows a request for a tool that is in no closed list, also one that the router of the host stopped and that the stream never shows, or the independent count of a session differs from its stream, then the verdict is a miss in each case, and without them it is `meets`.

**REQ-011 Prompts and their author.** Each prompt is one fixed sentence that names the tool, followed by plain
English without AIM vocabulary. Its author has no access to the guidance, the tool text, the scorer, this
repository or an earlier set. Section 7 of the T001 record fixes the sentence, the content, the mix and the
roles.

- **SC-011:** Given the frozen package and the list of its readers, when the package check and the roles are
  inspected, then the fixed sentence is the same in all prompts, no forbidden word is in the text of the
  author, the mix is right, and no role was held by the same agent as another one.

**REQ-012 Freeze and pins.** Prompts, references, brief, T001 record, protocol, scorer, driver, fixture
repository, host programs and versions, model ids, settings and the order of the sessions are fixed by SHA-256 on `develop` before the
candidate; the candidate and the result of its package check, before the first route trial; the closed lists
of plugins, tools, servers and stream fields, before the first preflight. Nothing fixed earlier changes later.
No session gets a note, a file or a transcript of an earlier one; section 8 of the T001 record has the check.
Until the last session of the cycle the repository MUST NOT contain the prompts, only their hashes.

- **SC-012:** Given the three freeze records, the route trials and the first event of the cycle, when hashes
  and dates are compared, then each record is earlier than what it must precede, nothing fixed in one changed
  in a later one, one model id is written for each host, no commit before the last session has a prompt of
  the set, and every session passed the check between sessions.

## Non-functional requirements

- Cost: EUR 0 by subscription. By API, only as REQ-007 allows, within the owner's cap of EUR 40, of which EUR
  24 are kept for the measurement.
- Sessions: for each host and cycle at most 35: one preflight, 30 measured and at most 4 void (REQ-007).
- Reproducibility: every input is fixed by hash (REQ-012). The answers of a hosted model cannot be reproduced exactly.

## Security and privacy

- No credential is read from a file, written or logged. An agent never asks for, sees or enters a key or a
  sign-in; only the owner
  signs in (REQ-007).
- Prompts and the repository of the sessions are invented and hold no personal data (REQ-011). Transcripts are
  redacted and scanned for secrets
  before any of their text is kept.
- Transcripts follow the SPEC-074 consent and redaction rules; no unconsented content-bearing trace is written.
- A capability flag is not an authorization (SPEC-087 REQ-014; REQ-007).

## Terminology

- **Valid, first attempt, retry, void session:** section 2 of the T001 record (REQ-010).
- **Spent set:** a set whose prompts have been run or revealed (REQ-002).
- **Package check:** the six checks without a host that replace Gate 0 (REQ-002).
- **Cycle:** the preflights, the measured sessions and the void ones on the three hosts with one frozen package (REQ-007).
- **Verdict of a host or cycle:** `meets`, `misses` (for the cycle `negative-result`), `inconclusive` or
  `unobserved`, as the scorer names them.
- Shared terms follow the root [TERMINOLOGY.md](../../TERMINOLOGY.md).

## Scientific boundaries and compatibility

- **Hypothesis:** for each host, the threshold of REQ-010 is met. It is a decision rule on a fixed set, not a
  statistical test.
- **Domain:** ten invented prompts in English about one small invented repository; one model, one version and
  one machine for each host;
  explicit invocation.
- **Observation contract:** the ordered `analyze-work` calls of a session with their answers, scored by the
  unchanged SPEC-069 scorer.
- **Limits:** the prompts and references are model work. Repetitions of a prompt are not independent, so the
  Wilson intervals are
  descriptive. A pass says nothing about whether a host calls the tool by itself, about usefulness or speed,
  or about other models.
  The SPEC-069 T010 figures are from another set, build and form of prompt and are not compared with the new ones.
- **Compatibility:** none affected; this specification changes no product code.

## Owner decisions

The threshold is the owner's decision 7 of 2026-12-24. The rest is decided by the tech lead agent under his
delegation, in the
[T001 record](evidence/t001-owner-decisions.md), and is not an owner's answer.

- **OD-A Validity definition.** Decision 7, counted by the strict reading (REQ-010).
- **OD-B Fresh split.** Ten new prompts, the same on every host, with the package check (REQ-002, REQ-011).
- **OD-C Run authorization.** One dated authorization for the route trials and one for each cycle, under
  decision 8 (REQ-007).
- **OD-D Out of scope instead.** Not used.
- **OD-E OpenCode route.** Subscription first; the API only as REQ-007 says; no free hosted model.

## Risks and assumptions

- Risk: a miss is a real possibility. No host met this threshold in the last held-out run (REQ-006, REQ-010).
- Risk: a host has no working subscription route. Then it is `unobserved`, or it is measured by API and AXM-07
  stays open (REQ-005, REQ-007).
- Risk: the stream of a host does not show what the count needs, for example a request that the router of the host
  stopped. A start event for the other calls does not show that nothing is hidden. Unless the stream carries every request as the
  model wrote it, the record of the host is compared for each session, and a difference is a miss; a host that needs such a count and has none
  has no route (REQ-005, REQ-010, REQ-012).
- Risk: Codex reaches the tool only through a script that the model writes. The driver reads each script for a request that the stream does not show;
  a few harmless scripts are then a miss (REQ-010).
- Risk: a prompt has two right answers. The reader of the package check looks for it (REQ-002).
- Risk: a result is read as a claim about all builds or models of a host (REQ-004).
- Assumption: SPEC-079 T010 converges (REQ-008).

## Exit criteria

One cycle is published as met; or two cycles are published; or the first cycle is published and the plan ends
without a second one. In every
case the report has the content of REQ-006. A miss completes this specification and does not meet AXM-03 or AXM-04.

## Open questions

No question on OD-A to OD-E is open. Two are open for the owner, and both are in the route record of the beta:
the sign-ins with the
terms of the providers, and whether an API route would also count for AXM-07.

## Dependencies

- SPEC-079 T010 ([#1513](https://github.com/jayanez/agent-braid/issues/1513)) before any prompt (REQ-008).
- The session ledger for every launcher ([#2054](https://github.com/jayanez/agent-braid/issues/2054)) before
  any session (REQ-007).
- The published candidate before the first route trial (REQ-012).
- Read, not edited: SPEC-069 (scorer, fixture repository, evidence), SPEC-078 and SPEC-079 (earlier sets).
- Related host-parity gaps, not owned here: #1125, #842, #843, #1126, #1129.

## References

- [CONSTITUTION.md](../../CONSTITUTION.md), [GOVERNANCE.md](../../GOVERNANCE.md).
- [T001 record](evidence/t001-owner-decisions.md), [plan](plan.md), [tasks](tasks.md), [validation plan](validation-plan.md).
- [Native plugins, measured host validity](../../docs/tooling/NATIVE_PLUGINS.md).
- [Issue #1700](https://github.com/jayanez/agent-braid/issues/1700).
