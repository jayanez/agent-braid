# SPEC-092 refinement record (2026-12-13)

Tools: `python3 -m scripts.check_spec_references` (repository conventions) and
SpecTorque 0.4.0 (engine 0.1.37, rubric `epic-heuristic-2`, highest reachable total
23.1/30 for a full scope) with the root `.spectorque.json` decision markers, then one
adversarial and one counterfactual review by an independent Opus subagent (read
only). The checks show that IDs resolve and sections exist, not that the content is
right; the review is model review, not human review.

## Round 1: reference check and SpecTorque

| Step | Reference check | SpecTorque |
|---|---|---|
| Draft | 21 errors (OD items not in the `**OD-<id>` form; a SPEC-086 task cited without its feature) | 17.7/30, 5 findings (4 lines read as requirements without an ID, 1 duplicate REQ-016 definition) |
| After round 1 | 0 errors | 21/30 of 23.1, 18 findings, all E2.1 |

Changes: OD items in the convention form with their answers; requirements rewritten
with explicit MUST / MUST NOT and the contract's bounds; constraints and
observability in Non-functional requirements; allowed values in Terminology; risks
as list items; the test command in Exit criteria; a Technical context section in the
plan.

## Round 2: adversarial and counterfactual review (S92-001 to S92-022)

All 22 findings were confirmed against the code and fixed; the owner confirmed the
revised text and the enumerated lists under OD-5 (`evidence/t001-owner-review.md`).

| Finding | Fix |
|---|---|
| S92-001 blocker: wrong SPEC-065 input list; `harness_context.py` and `harness_manifest.py` pinned by MDRV-04 | REQ-014 lists the 9 files from `_component_hashes` and `UNHASHED`; G5/G6 moved to `harness_skill_admission`; U3 spares `harness_manifest.py` |
| S92-002 blocker: a new identity field would break `harness_promotion.IDENTITY` | hook fingerprint folded into `toolSetSha256` (`stale-tool`), no schema change |
| S92-003 blocker: `_decide` lives in `harness_refinement`, decisions are per search | U1 restated at search level, reuses `no-scored-candidate`, `run_round` unchanged, `proposerFailed` ⊆ `unfilled` |
| S92-004 blocker: no Codex environment builder or attempt directory | `attempt_env`, `AttemptEnvRegistry`, `ENV_ALLOWED` additions, `CODEX_HOME` kept |
| S92-005 policy identity cannot change by code | result format v0.2; `retry_feedback` field; reason codes named |
| S92-006 SC-002 could not hold | fixtures pinned with expected `(decision, reasons, proposerFailed)` |
| S92-007 commit vs fix counts; missing `deferred` | per-fix dispositions (11 fixes), `deferred` added, `reviewedThrough` record |
| S92-008 "component" vacuous; C6 result shape | component defined; `to_hook_result` adapter; C6 `blocked` asserted |
| S92-009 G2 contradictions | opt-in scrubbed text exempt from REQ-016; code-point index; UTF-8 bound |
| S92-010 G4 naming and state | one field name; `deny`; caller-held state per `turn_id`; scenarios for all branches |
| S92-011 hash of a short secret | `secret-like` records length only |
| S92-012 G8 false positives and scope | negation rule; portable skills in scope; shipped skills must pass |
| S92-013 lists approved before enumeration | lists written in the contract; OD-5 confirmation |
| S92-014 assurance drift | assurance texts regenerated from spec.md |
| S92-015 T003/T002 file overlap | T003 depends on T002; header files listed |
| S92-016 line vs offset; walk vs given paths | `line` for G7, index for G2; given paths only |
| S92-017 symlinked attempt dir | caller check `attempt-dir-symlink`; lexical limit stated |
| S92-018 over 4,096 targets | `target-budget-exceeded` until a new gate |
| S92-019 unusual names, Bash writes, force variants | patterns, normalization, Bash write forms and force variants listed; limit stated |
| S92-020 RTL and emoji false positives | `advisory` class; Trojan Source set only for `bidi-control` |
| S92-021 float scores | `Fraction` BM25; runner-up 0; SC-010 named a regression pin |
| S92-022 G6 entry fields; G7 bounds | checkpoint record format and proposal through `ExperienceStore.add`; `lstat`, read limit, call bound, no nested quantifiers |

## Findings kept

- E2.1 warnings ("may contain independent obligations"): each flagged requirement
  states the parts of one mechanism, tested by one scenario and implemented by one
  task. Kept; a later amendment can split one if a part needs its own test.
