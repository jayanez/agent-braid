# Implementation plan: SPEC-092 Harness integrity guards and upstream deltas

## Technical context

- Language and runtime: Python 3.12+ standard library only (the repository's floor),
  tests with `unittest`; no new dependency (REQ-015).
- Architecture: the harness modules under `agent_braid/harness_*.py` are offline
  libraries with canonical JSON records and fixed refusal codes. New code follows the
  same pattern: pure functions, `executionAuthorization: false`, no clock, host,
  model or network.
- Existing seams reused: `harness_hooks.EVENT_VOCAB` and the hook dispatch doubles,
  `harness_components.derive_admission` (keeps C6/C7 `blocked`),
  `harness_search.SearchContext` and its decision function, `harness_host_codex`
  environment builder, `harness_context` budgets, `harness_experience` quarantine,
  `harness_lifecycle.check_drift` identity fields.
- Out of reach by design: the 4 SPEC-065 environment-hash inputs, plugin hook files
  and host settings (REQ-014).

## Approach

- **Pure functions, modeled events.** Guards (G1–G4) live in a new module
  `agent_braid/harness_guards.py`. Each takes one modeled hook event (the shapes in
  `harness_hooks.EVENT_VOCAB`) or one text and returns a canonical record with a
  decision or findings, a fixed reason code and `executionAuthorization: false`. They
  read no file, start no process and open no connection. They can be registered as
  C6 hook doubles through `harness_hooks`; admission stays `blocked`
  (`harness_components.derive_admission`).
- **Upstream deltas in place.** U1 and U2 change `agent_braid/harness_search.py`
  (decision for all-failed rounds; `SearchContext.retryFeedback` with a fixed reason
  vocabulary and in-surface change hashes; search policy version bump). U4 changes the
  environment builder of `agent_braid/harness_host_codex.py`. U3 edits
  `specs/048-harness-variant-laboratory/research-evidence/source-identity.json`,
  `upstream-adaptation.md` and adapted-module headers.
- **Context.** G5 adds `admit_skill` to `agent_braid/harness_context.py` (Okapi BM25
  over a closed tokenizer, constants `FLOOR`, `MIN_TERMS`, `MARGIN`), with a pinned
  synthetic corpus `tests/fixtures/spec092-skill-admission.json` whose SHA-256 is
  recorded. G6 adds `context_checkpoint` (thresholds 0.90 and 0.96, once each per
  session) producing an experience entry that `harness_experience` stores as
  quarantined.
- **Lints.** G7: new `agent_braid/harness_config_lint.py` (read-only walk of caller
  paths, no symlinks, bounded size) with a rule catalogue (broad allowlists such as
  `Bash(*)`, injection phrases, secret-like tokens) and `hook_fingerprint`; drift
  surfaced through `harness_lifecycle.check_drift` as an extra identity field. G8:
  `tests/test_skill_gate_lint.py` scanning `integrations/agent-braid/plugin/**/SKILL.md`.
- **Validation.** One test module per unit, each with a mutation control (rule removed
  → test fails), plus `tests/test_harness_spec092_portfolio.py` running all units
  together and the boundary checks of REQ-014 (SPEC-065 input hashes, plugin hook
  files unchanged, admission `blocked`).

## Constitution and authority gates

- No grant, activation or promotion; `executionAuthorization` false everywhere.
- SPEC-065 environment-hash inputs untouched (re-qualification is the owner's).
- Offline, standard library, EUR 0. MIT notices in `docs/development/THIRD_PARTY.md`.
- Behaviour changes (U1, U2) versioned and recorded; earlier records not re-derived.

## Phases

- P0: T001 owner review.
- P1: T002 U1+U2, T003 U3, T004 U4.
- P2: T005 G1+G2, T006 G3 (+ T007 trial), T008 G4.
- P3: T009 G5+G6, T010 G7, T011 G8.
- P4: T012 portfolio validation and capability report; HARNESSING.md update.

## Risks

See spec. The guard catalogues are heuristic and advisory; they are not a security
boundary, and nothing here replaces containment.
