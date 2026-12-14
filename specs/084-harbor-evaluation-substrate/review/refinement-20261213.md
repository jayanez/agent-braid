# SPEC-084 refinement, 2026-12-13

Documentation-only refinement with SpecTorque 0.4.0 (engine 0.1.37, rubric
`epic-heuristic-2`) and `python3 -m scripts.check_spec_references`. No gate rule,
owner decision, owner-quoted passage, ID, task order or evidence record changed.
ADR 0045 is untouched. This is a structural check, not a scientific review and not an
approval.

## Numbers

| Check | Before | After |
|---|---|---|
| Reference check | 0 errors, 0 warnings | 0 errors, 0 warnings |
| SpecTorque total | 15.3/30 (highest reachable 23.1), 10 findings | 17.7/30 (highest reachable 23.1), 9 findings |
| `validate_spec_kit` | not rerun before | passes; `assurance.json` mode `current`, no snapshot asked for |

The ceiling is 23.1 for a full scope. 17.7 is not a defect score: most practices stop
at partial without human confirmation in the workbench.

## Changes

1. `spec.md`: added `## Assumptions`, one list item per assumption, taken from the
   `assumptions` field of `assurance.json` (no new content).
2. `spec.md`: added `## Allowed values` listing the closed sets the spec already uses
   (REQ-007 outcome classes, REQ-009 and SC-009 shadow outcomes, gate result
   including "not run" from procedure_007, `executionAuthorization` false).
3. `plan.md`: added `## Technical context` (modules, Harbor 0.27.0, host, containment)
   from statements already in the plan and spec.
4. `plan.md`: added `## Data models` (record kinds and the REQ that defines each);
   versioning of the new formats is explicitly left to T008 and T009.
5. `plan.md`: added exit criteria for this PR with the two commands that exist.
6. `tasks.md` T008: "It builds the trial image" became "The job config builder builds
   the trial image" (pronoun subject). The 2026-12-01 owner requirement text after it
   is unchanged.

## Findings kept

- `spec.md:29,31,33,35,37,38` (I1.2, E2.1 at 31): the six bullets of "Exclusions
  (each is a MUST NOT)". Deliberate: they are scope exclusions that restate REQ-002,
  REQ-004, REQ-008 and REQ-011 and carry the owner's frozen wording. Giving them IDs
  would create a new ID family not defined in `assurance.json`; line 31 joins two
  facets of one rule (verdict, promotion input) that REQ-008 states once.
- `spec.md:192` (I1.2): "containers must be checked first." is the wrapped last line
  of the OD-3 bullet; the engine reads the continuation as a separate requirement.
  False positive, not edited.
- `spec.md:211` (I1.2): a Risks bullet ("may be infeasible or not allowed"). A risk,
  not a requirement. False positive.
- Practices still missing (E1.2, E2.5, E3.4 partly, P1.4, P2.3, I2.1): no source
  fixes a number, glossary or NFR; inventing one is not allowed. The wording of
  REQ-004's thresholds (stale/missing reading, 80 %) is already quantified; the
  engine pattern does not recognise it.

## Needs owner

- None applied. Optional, with exact proposed text, if the owner wants the engine
  findings at lines 29 to 38 cleared: prefix the six exclusion bullets `EX-1` to
  `EX-6` (new IDs, no existing ID changes). Not applied because it adds an ID family.
- The heading `## Owner decisions open` still holds OD-1 to OD-6, all decided
  (2026-11-24 and 2026-11-30). Proposed rename: `## Owner decisions`. Not applied
  (the heading is also a SpecTorque decision-section marker in `.spectorque.json`
  as "Open decisions"; renaming changes how the engine reads OD lines).

## Bearing on blocked T004 and T007

None. No finding changes the provider-terms block: OD-3 still requires provider
terms for subscription use in automated containers to be checked first (spec lines
188 to 192), and T004/T007 remain not run. Nothing in this refinement counts as
gate evidence.
