# SPEC-083 refinement with SpecTorque 0.4.0 and the reference check (2026-12-13)

Scope: precision only. No requirement, scenario, owner decision, frozen value (δ, α, T,
k, thresholds, seeds), task order or `evidence/` record changed. No ID was renumbered
or deleted. SpecTorque is a structural text analysis (engine 0.1.37, rubric from the
0.4.0 package), not evidence that the protocol is valid. Configuration:
`.spectorque.json` from `claude/spectorque-0.4.0` (not committed).

## Results

| Check | Before | After |
|---|---|---|
| `python3 -m scripts.check_spec_references specs/083-capability-regression-evals` | 1 error (SPEC-049 task 14 cited bare, as a task of this feature, spec.md:291), 0 warnings | 0 errors, 0 warnings |
| SpecTorque total | 17.4/30 | 19.4/30 (highest reachable 23.1) |
| SpecTorque findings | 5 (1 error, 4 warnings) | 1 (warning) |
| E3 Verifiability | 1/3 | 1.5/3 |
| C2 Implementation planning | 1/3 | 2.5/3 |
| Other dimensions | unchanged | unchanged |
| `python3 -m scripts.validate_spec_kit` | pass | pass (no snapshot requested) |

The final analyze output is `evidence/spectorque-report-20261213.txt`.

## Changes

1. spec.md Non-goals: the bare task reference after `reanalysing` now carries the
   `SPEC-049` prefix. That task is a SPEC-049 task (as in Purpose and scope); the bare form read as a task of this
   feature and failed the reference check.
2. spec.md Exclusions, three bullets (frozen values, claim boundary, margin): each now
   opens with `Under REQ-0xx,` so every normative line carries its covering
   requirement on its own line. Same obligations and the same IDs; REQ-012 leads the
   claim bullet, REQ-002 and REQ-007 stay as trailing references.
3. spec.md REQ-004: `(SPEC-082` / `REQ-005)` re-wrapped to `(see` / `SPEC-082 REQ-005)`.
   The line started with `REQ-005`, which the engine read as a second definition of
   REQ-005 (error). Text only reflowed, plus the word `see`.
4. spec.md Exit criteria: added the commands that exist (`python3 -m
   scripts.validate_spec_kit`; `python3 -m unittest tests.test_harness_regression
   tests.test_harness_trials`, as in T006 evidence) and what they do not show.
5. validation-plan.md: added the commands that exist and noted that no T007 test
   command exists yet (procedure_002 and procedure_012 as read by T007 and T008).
6. plan.md: added `Technical context` (Python >= 3.12, no third-party dependencies,
   stdlib and two repository modules, in-module PCG64, unittest, offline) and `Data
   model` (the four record formats and trial input, from the contract section 1). All
   facts taken from `pyproject.toml`, `agent_braid/harness_regression.py`, the
   contract and T006 evidence.

## Findings kept

- I1.2 at spec.md:214 ("A confirmed finding may reopen a decision through a dated
  amendment."): deliberate. It is process text inside the Owner decisions paragraph,
  which records owner decisions and their provenance; it is not a requirement of the
  protocol. Adding a REQ reference would attribute it to a requirement, which is an
  owner call (see below).
- Remaining `partial` practices (E1.1 to E1.5, E2.2 to E2.4, E3.1, E3.4, P1.1 to P1.3,
  P2.1 to P2.5, I1.1 to I1.3, I2.x, I3.x, C1.x): textual signals only, with no
  finding raised. The engine names no defect and the text already carries the numbers
  fixed by the spec, contract and owner decisions. Not edited.
- Remaining `missing` practices (after the changes E3.2, C2.1 and C2.4 are no longer
  missing): E2.5 (singular security and privacy properties), E3.3 (verification
  coverage) and P1.4 (dependency verification and failure handling). Judged not real
  defects for this draft: the Security and privacy section lists three properties by
  reference, every REQ has a scenario and a procedure, and dependencies are verified
  by the SPEC-082 and SPEC-049 evidence they cite. Closing them would need new
  obligations, which are out of scope.
- The ceiling of 23.1 reflects practices the rubric cannot mark supported for a spec
  of this shape; 19.4 is 84 % of it.

## Needs owner

1. spec.md:214: if the owner wants the line identified, proposed text:
   `A confirmed finding may reopen a decision through a dated amendment (REQ-001).`
   This attaches the reopening rule to the owner-review requirement; not applied.
2. validation-plan.md header still says `Status: draft; no procedure has obtained
   evidence`, while T001 to T006 recorded evidence. Proposed text: `Status: draft;
   procedures procedure_001 to procedure_012 are partly evidenced by T001 to T006
   (see tasks.md); T007 to T010 have none.` Left as is: status wording is an owner
   call.
3. T007 needs a named test command (for example a case in `tests/test_harness_cli.py`);
   the choice belongs to the T007 implementation task.
