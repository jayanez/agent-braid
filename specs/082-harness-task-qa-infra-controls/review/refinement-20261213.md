# SPEC-082: refinement with SpecTorque 0.4.0 and the reference check (2026-12-13)

Owner request of 2026-12-13, run by the implementer (a Claude Code session, not an
independent or human review). It follows the "Reference check and review sequence" of
`docs/development/SPEC_KIT.md` (branch `claude/spectorque-0.4.0`) with that branch's
`.spectorque.json` (decision markers `OD-`, `OQ-`, `NEEDS OWNER DECISION`; headings
"Open questions", "Open decisions"). No requirement, scenario, gate rule, estimand,
frozen value, owner decision text or task order was changed, and no ID was renumbered
or removed. `executionAuthorization` stays false.

## Numbers

| Measure | Before | After |
|---|---|---|
| `scripts.check_spec_references` | 0 errors, 0 warnings | 0 errors, 0 warnings |
| SpecTorque 0.4.0 total (highest reachable 23.1) | 18 / 30 | 20.3 / 30 |
| SpecTorque findings | 6 (5 warnings, 1 error) | 3 (2 warnings, 1 error) |
| Decision markers recognized | 12 | 13 |
| Practices `missing` | E1.2, E2.5, E3.2, P1.4, C2.1 | E1.2, E2.5 |

After-run output: `evidence/spectorque-report-20261213.txt`. The 23.1 ceiling is the
highest this rubric can give; 20.3 is not the ceiling and the remaining gap is in the
kept findings and engine heuristics below.

## Changes

1. spec.md, three exclusion lines (verdict field, native-session relabeling, private
   bytes): each now carries the REQ ID of the requirement that covers it on its own
   line (REQ-002, REQ-002, REQ-005). Wording and obligation are unchanged.
2. spec.md, Security and privacy: the two "see REQ-n" pointers are now statements
   with MUST, each citing its requirement (REQ-005, REQ-013). They restate those
   requirements and add none.
3. spec.md, Open questions: the one open question has the label OQ-1 and its stale
   "Deferred to T003" now says it was raised at T003 and is still undecided, with the
   T003 evidence that the schemas do not depend on the answer.
4. spec.md, Dependencies: added the check and the failure handling of four
   dependencies, each taken from an existing rule (SPEC-049 record hash, selection
   rule hash, no SPEC-084 venue gives `qa-incomplete`, deleted private store gives
   `withdrawn`).
5. spec.md, Exit criteria: names the validation plan's test commands and the
   structural gate.
6. spec.md: blank line between the Risks list and the Assumptions heading.
7. validation-plan.md: a "Test commands" section with the commands that exist
   (`python3 -m unittest ...` per procedure), the statement that procedure_006 and
   procedure_007 have no test yet, and the record-inspection procedures; the header
   no longer says no procedure has evidence.
8. plan.md: a "Technical context" section (stdlib only, unittest, schemas, read-only
   local Git, interpreter recorded in the T005 evidence, additive modules, private
   store).

## Findings kept

- spec.md:24, "Duplicate requirement identifier REQ-008": false positive of the
  engine. The Purpose paragraph wraps so that a line begins with `REQ-008 and
  REQ-013.`, which the engine reads as a defining position. It is a reference, and
  the definition is at line 152. Not edited, as the sequence forbids editing a spec
  to silence a finding.
- spec.md:235, "A confirmed finding may reopen a decision": a deliberate statement
  about the review process in the Owner decisions introduction, not a requirement.
- spec.md:312, "models may have seen fixes": a hedge inside a risk, not a requirement.
- E1.2 `missing` and E2.5 `missing`: engine heuristics read one line at a time. The
  spec states its limits as declarative present tense ("the oracle passes 3/3"), and
  the security bullet puts MUST and the sensitive term on different wrapped lines.
  Rewriting the spec in MUST form would restate every requirement; not done.

## Needs owner

1. OQ-1 (private-holdout in `agent_braid/harness_verification.py`) is still
   undecided. No proposed text changes it.
2. (Addendum after T008, same day.) The task statements built by T008 quote
   fixing-change titles, and the reference check reads `corpus/` text.
   `corpus/tasks/pr-1299/statement.md` quotes a title that cites `T106` (a SPEC-066
   task), so the check now reports 1 error ("T106 is cited but not defined"). It is a
   false positive on quoted data, not a spec defect; the statement is left verbatim.
   The counts above are those at the refinement commit.
3. Optional wording, not applied because it restates every requirement and could be
   read as changing obligations: express REQ-001 to REQ-013 with MUST so the engine
   can read them as requirements. Proposed form, for example REQ-006: "The reference
   solution applied to the initial state MUST pass the verifier in 3 of 3 fresh
   runs; the unchanged initial state MUST fail it."
