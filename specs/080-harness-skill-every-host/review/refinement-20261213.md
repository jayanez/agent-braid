# SPEC-080: refinement with SpecTorque 0.4.0 and the reference check (2026-12-13)

Base: develop `5d20247d`. Tools: `python3 -m scripts.check_spec_references`,
SpecTorque 0.4.0 (engine 0.1.37) with the declared decision markers. This is a
wording pass, not review or approval. No frozen record was touched.

## Numbers

| Check | Before | After |
|---|---|---|
| Reference check | 0 errors, 0 warnings | 0 errors, 0 warnings |
| SpecTorque total | 18.5/30 | 19.5/30 |
| Highest reachable | 23.1 | 23.1 |
| Findings | 7 | 7 |

`python3 -m scripts.validate_spec_kit` passes; `python3 -m unittest tests.test_harness_skill`
passes (24 tests). No snapshot was requested by the validator.

## Changes

1. `plan.md`: added a "Technical context" section (language and runtime, test
   framework, architecture, storage and interfaces), each fact taken from existing plan
   content, `pyproject.toml` and `tests/test_harness_skill.py`.
2. `spec.md` "Exit criteria": added the commands that exist for the checks
   (`validate_spec_kit`, the `quick` profile as already defined in `tasks.md`, the
   `unittest` module of T004) and a pointer to `evidence/t010-run-plan.json`. No gate or
   completion rule changed.

## Findings kept

- spec.md:37, 40, 49, 213, 262, 291 (I1.2, no stable identifier): false positives.
  They are introductory prose, an exclusion bullet group, a glossary entry, the
  owner-decision preamble and the non-goals text; none is a requirement, and each
  exclusion points to its REQ or is a recorded scope statement (owner-decisions-20261126.md).
- spec.md:50 (E2.1, independent obligations): deliberate. "No Pi or ThinkRail packaging
  and no native harness sessions" is one open scope statement, tracked in "Open
  questions"; splitting it would pre-empt that owner question.
- Practices still partial or missing (E1.2, E2.5, E3.3 and others): their patterns look
  for phrases (for example a test named for failure or boundary cases in the prose, or a
  MUST line with "privacy" or "secret"); the spec covers these through negative controls
  in the validation plan and the Security and privacy list. Not edited to satisfy a pattern.

## Needs owner

1. REQ-008 says "a timeout" is invalid with signature `no-evidence` but states no
   duration. The only source is the driver default, `--timeout` 300 (seconds, per host
   turn) in `scripts/spec080_heldout_runs.py`; the frozen run plan does not pass the flag.
   Proposed text for REQ-008, first bullet: "a timeout (the driver default of 300 s per
   turn)". Not applied: REQ-008 scoring is frozen with the set (T009) and the run plan
   binds it.
2. The open question on the Pi, ThinkRail and native-session exclusion (one scope
   statement or a requirement) remains for the owner. If a requirement, a proposed text:
   "The change MUST NOT add Pi or ThinkRail packaging or start a native harness session."
   with a new ID assigned by the owner.
