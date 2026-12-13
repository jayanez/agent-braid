# SPEC-092 refinement record (2026-12-13)

Tools: `python3 -m scripts.check_spec_references` (repository conventions) and
SpecTorque 0.4.0 (engine 0.1.37, rubric `epic-heuristic-2`, highest reachable total
23.1/30 for a full scope) with the root `.spectorque.json` decision markers. Both are
heuristic aids: a passing check shows that IDs resolve and sections exist, not that
the content is right.

## Scores

| Step | Reference check | SpecTorque |
|---|---|---|
| Draft, before refinement | 21 errors (OD items not in the `**OD-<id>` form; `T015` cited without `SPEC-086`) | 17.7/30, 5 findings (4 I1.2 lines without an ID, 1 duplicate REQ-016 definition) |
| After refinement | 0 errors, 0 warnings | 21/30 of 23.1, 18 findings, all E2.1 |

## Changes (no requirement, scenario, decision or task order changed)

- Owner decisions in the `**OD-<id>` form with their recorded answers; the status line
  cites the T001 record.
- Each requirement rewritten with explicit MUST / MUST NOT and the bounds already in
  the contract (1 MiB, 256 files, 4,096 targets, 4 environment variables, 18 upstream
  commits, at most 1 skill, at most 1 checkpoint per threshold).
- Lines that read as unidentified requirements reworded: the exclusions header, the
  SC-002 "may", the bounds sentence and the security sentence that started with
  `REQ-016` (read as a second definition).
- Added: constraints and observability in Non-functional requirements; allowed values
  in Terminology (including the hidden-character classes); risks as list items with a
  fourth, edge-case risk for REQ-006; the test command in Exit criteria; a Technical
  context section in the plan.

## Findings kept

- E2.1 (18 warnings, "may contain independent obligations"): each flagged requirement
  states the parts of one mechanism (for example REQ-002: the decision, its refusal
  of `keep-base` and the count it reports). Its scenario tests the parts together and
  the tasks implement them together, so splitting would add IDs without changing a
  test. Kept as is; a later amendment can split one if a part needs its own test.

## Reviews

The adversarial and counterfactual reviews of the review sequence are run on this
text before the pull request; their triage is appended below.
