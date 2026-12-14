# SPEC-086 refinement with SpecTorque 0.4.0 and the reference check (2026-12-13)

Owner request of 2026-12-13, advisor Opus. Base: `claude/har-086-h1-loopback-docs`
after T014 (`32694272`). Tools: `python3 -m scripts.check_spec_references` and
`npx spectorque@0.4.0 analyze --feature specs/086-harness-otel-telemetry` with the
`.spectorque.json` of branch `claude/spectorque-0.4.0` (not committed). The engine reads
text patterns; a score is not review and not approval. No obligation, ID, gate rule,
estimand, frozen value, owner-decision text, task order or evidence record was changed.
The plain analyze output after the fixes is `../evidence/spectorque-report-20261213.txt`.

## Before and after

| Measure | Before | After |
|---|---|---|
| Reference check | 1 error, 0 warnings | 0 errors, 0 warnings |
| SpecTorque total (highest reachable 23.1) | 17.2/30, 9 findings | 20/30, 7 findings |
| Practices `missing` | E1.2, E1.3, E2.2, E2.5, E3.2, E3.3, C2.1 | E1.2, E2.5 |
| `python3 -m scripts.validate_spec_kit` | passes | passes (no snapshot asked for) |

The "before" SpecTorque figures were measured after the one-line move listed first below,
which only cleared the reference-check error. The original wording was not scored
separately.

## Changes

1. `tasks.md` T006: moved the sentence "Owner code authorization for T006 only ..." before
   the `Dependencies:` clause; the clause read "T006" and the check reported T006 depends
   on itself. Same words, same dependencies (T003, T005 and the owner authorization).
2. `spec.md` Terminology, Export state: "delivers it" to "delivers that batch" (pronoun subject).
3. `spec.md` Terminology: added an "Allowed values" entry restating the closed values of
   the mapping contract (operation names, outcome classes, end basis, terminal, gap names,
   tool name) and naming the contract as governing.
4. `spec.md` Hypothesis: "This is a hypothesis" to "H1 is a hypothesis" (pronoun subject).
5. `spec.md` Exit criteria: added the test commands that exist (the unittest modules of
   T006 to T013 and `python3 scripts/validate_spec_kit.py`) and what the tests cover
   (invalid input, injected write failure, boundary cases), stated as checks, not review.
6. `plan.md`: added a "Technical context" section (standard library only, POSIX store,
   one line per module, compatibility with SPEC-047 and the pinned conventions,
   validation commands), all taken from the plan, contract and merged code.
7. `plan.md` Rollback: split one sentence in two ("... cannot be recalled. The docs must say so.").

## Findings kept

- `spec.md:32` "Exclusions (each is a MUST NOT, stated with its REQ ID below)": a lead-in
  to a list whose items cite REQ-004, REQ-007, REQ-005/006, REQ-012 and REQ-008/015; not a
  requirement. False positive.
- `spec.md:169` (REQ-013) and `spec.md:178` (REQ-014), compound obligation: each REQ states
  two or three MUST clauses that its SC (SC-014, SC-015) tests together. Splitting needs new
  IDs in `assurance.json`; see "needs owner".
- `spec.md` risk lines (I1.2, two lines) and the hypothesis line: risks, assumptions and H1
  are not requirements; the engine reads "may" or "must". Risks are already one per list
  item and name their REQ or task. False positive.
- `plan.md` Rollback, compound obligation: one fact (exported spans are the operator's and
  cannot be recalled) that cannot fail in two ways. Kept.
- Practice E1.2 (quantified requirements): no unbounded-wording finding exists; the figures
  in the spec (1 ms per record, 5 ms, 30 UTC days) are already fixed. The
  check found no cue it recognizes. Kept.
- Practice E2.5 (security as separate MUST lines): its pattern needs a list line with MUST
  and a privacy word. The Security and privacy list states the same properties without
  MUST, and each cites its REQ. Adding MUST would change wording of an owner-reviewed list.
  Kept.

## Needs owner

1. Terminology, "Outcome classes", lists "correct, incorrect, ungraded and infrastructure
   error, plus `unobserved`" while the contract (section 5) and the new Allowed values
   entry also have `not-completed` and `not-attempted`. Proposed text for the Terminology
   line: "Outcome classes: correct, incorrect, ungraded, not-completed, not-attempted and
   infrastructure error, plus `unobserved` for a missing outcome; ...". Not applied because
   it touches a definition the owner reviewed.
2. REQ-013 and REQ-014 could be split so each obligation has its own ID and scenario:
   proposed REQ-013a "every span carries `agent_braid.execution_authorization = false`" and
   REQ-013b "every command result keeps `executionAuthorization: false`"; REQ-014a
   loopback only, REQ-014b no redirects, REQ-014c bounded body. Not applied: it adds IDs to
   `assurance.json` and SC-014 and SC-015 and changes the traceability the owner approved.
3. `assurance.json` is in mode "current" and its `hypotheses` and requirement texts quote the
   spec; this refinement did not change them, and the validator asked for no snapshot.
