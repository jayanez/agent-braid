# SPEC-080: owner decisions of 2026-12-13

The owner answered these points interactively in the orchestrator session. This record
authorizes no code, no run and no execution (`executionAuthorization` false). The
decisions of `t001-owner-review.md` and `owner-decisions-20261126.md` are unchanged.

| Point | Answer (verbatim label) | Effect on this spec |
|---|---|---|
| T012 (release decision) | "Esperar al run medido (Recomendado)" | T012 waits for the measured T010 run. It stays unticked; `tasks.md` records the wait. |
| Precision item: REQ-008 timeout | "080: fijar timeout de REQ-008 en 300 s (Recomendado)" | REQ-008 names the per-turn timeout as the driver default of 300 s (`scripts/spec080_heldout_runs.py`, `--timeout` default 300). |

## How the answers were applied

- `spec.md` REQ-008 and the matching text in `assurance.json` carry a dated amendment
  naming the 300 s per-turn timeout. The value is the one the driver already uses.
- The held-out set (`evidence/heldout-set.json`), its scoring, the retry message and the
  run plan (`evidence/t010-run-plan.json`) are not edited: none of them states a numeric
  timeout, so no frozen record changed its bound text.
- `tasks.md` records under T012 that it waits for the measured T010 run. T010 and T012
  stay unticked.

Limits: the owner decides as owner, not as an independent reviewer. No native run,
activation or promotion is authorized. The authority snapshot in `assurance.json`
hashes only the authority documents and is unaffected.
