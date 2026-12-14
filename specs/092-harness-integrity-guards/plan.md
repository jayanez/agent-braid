# Implementation plan: SPEC-092 Harness integrity guards and upstream deltas

## Technical context

- Language and runtime: Python 3.12+ standard library only (the repository's floor),
  tests with `unittest`; no new dependency (REQ-015).
- Architecture: the harness modules under `agent_braid/harness_*.py` are offline
  libraries with canonical JSON records and fixed refusal codes. New code follows the
  same pattern: pure functions, `executionAuthorization: false`, no clock, host,
  model or network.
- Existing seams reused: `harness_search._obtain`, `SearchContext` and the result
  record; `harness_refinement._decide` (unchanged); `harness_host_codex.ENV_ALLOWED`
  and `CodexLaunch.env`; `harness_hooks` registration and its payload bound;
  `harness_components.derive_admission` (keeps C6 `blocked`);
  `harness_experience.ExperienceStore.add` (stores proposals as `quarantined`);
  `harness_promotion.IDENTITY` through `toolSetSha256` (unchanged schema).
- Out of reach by design (REQ-014): the SPEC-065 component-hash inputs
  (`harness_containment_macos.py`, `harness_lab.py`, `harness_host_claude.py`,
  `harness_transport_claude.py`, `harness_quota.py`), the MDRV-04 pinned files in
  `harness_hosts_native.UNHASHED` (`harness_manifest.py`, `harness_context.py`,
  `harness_observation.py`, `system_one.py`), plugin hook files and host settings.

## Approach

- **U1, U2** in `agent_braid/harness_search.py`: count `proposerFailed` in `_expand_round`
  from `_obtain`'s `failed` outcome; after `_decide`, map "0 scored nodes and
  `proposerFailed` ≥ 1" to `inconclusive` / `no-scored-candidate`; add
  `RetryFeedback` and `SearchContext.retry_feedback` built inside `_obtain` from the
  previous attempt's ledger reason and in-surface path hashes; bump `RESULT_FORMAT`
  to v0.2. `harness_refinement.py` gets only its header line (U3).
- **U3**: `reviewedThrough` record in SPEC-048 `source-identity.json`, a dated
  paragraph in `upstream-adaptation.md`, header lines of `harness_search.py` and
  `harness_refinement.py`.
- **U4** in `agent_braid/harness_host_codex.py`: `attempt_env`, `AttemptEnvRegistry`,
  `check_attempt_dir`, two names added to `ENV_ALLOWED`.
- **G1–G4** in a new `agent_braid/harness_integrity.py`, with `to_hook_result` as the C6
  adapter.
- **G5, G6** in a new `agent_braid/harness_skill_admission.py` (not
  `harness_context.py`, which MDRV-04 pins), with the pinned corpus
  `tests/fixtures/spec092-skill-admission.json`.
- **G7** in a new `agent_braid/harness_config_lint.py`; drift reaches
  `check_drift` through `fold_tool_set` → `toolSetSha256` (`stale-tool`).
- **G8** as `tests/test_skill_gate_lint.py`.
- **Validation**: one test module per unit, each with a mutation control (rule
  removed → a test fails); `tests/test_harness_spec092_portfolio.py` runs all units
  together and asserts the 9 protected file hashes against the base commit and
  `UNHASHED`, the plugin hook files and C6 admission.

## Constitution and authority gates

- No grant, activation or promotion; `executionAuthorization` false everywhere.
- Offline, standard library, EUR 0. MIT notices in `docs/development/THIRD_PARTY.md`.
- Behaviour changes (U1, U2) versioned (search result v0.2); earlier records are not
  re-derived.

## Phases

- P0: T001 owner review (done), OD-5 confirmation of the revised text.
- P1: T002 U1+U2, then T003 U3 (same files' headers), T004 U4.
- P2: T005 G1+G2, T006 G3 and T007 trial, T008 G4.
- P3: T009 G5+G6, T010 G7, T011 G8.
- P4: T012 portfolio validation, capability report, HARNESSING.md.

## Risks

See spec. The guard catalogues are heuristic and advisory; they are not a security
boundary, and nothing here replaces containment.
