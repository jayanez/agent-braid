# SPEC-082: owner decisions on T008 to T013 (2026-12-13)

The owner answered the open questions of the T008 to T010 run in the orchestrator
session on 2026-12-13. Answer labels are quoted verbatim. This record authorizes no run
and no execution (`executionAuthorization` false). It names no private task, path or
salt. The same day the owner instructed that every verification runs on this repository
or on synthetic data and that the owner does no manual checks.

| Item | Answer (verbatim label) | What it means |
|---|---|---|
| 1. `passToPass` above 256 ids | "Rechazarlas como no expresables (Recomendado)" | `pr-1074` and `pr-1084` are rejected as not expressible under the frozen task schema (`testIds` maxItems 256). The schema does not change. This is a recorded limit of the corpus, not a QA result of a built task. |
| 2. Resource budget | "Aceptar la propuesta (Recomendado)" | `timeoutSeconds` 900, `cpus` 1, `memoryMiB` 2048, `diskMiB` 1024 for every task. |
| 3. Conventions | "Aceptarlas (Recomendado)" | The statement (the fixing change title without type, scope and number, plus the fail-to-pass ids), `family` (the conventional-commit scope, or `unscoped`), the initial-state commit (the fix's parent, with `tests.patch` applied on top) and the canary id (`braid-082-` and 24 random hex characters, kept on rebuild) are as defined in `scripts/har_corpus_tasks.py`. |
| 4. Host and flakiness | "Oráculo fijado al host de QA y flaky = rechazo (Recomendado)" | The oracle is pinned to the QA host (Linux, Python 3.13). Oracle and probe runs use no parallelism. QA was rerun serially; any remaining oracle failure rejects the task (REQ-006). `pr-1049` stays rejected. |
| 5. T012 order | "Claude aquí y Codex después (Recomendado)" | The Claude half of the OD-4 review runs in this session, the Codex half and the owner adjudication follow later. |

## How the answers were applied

- Item 1: both tasks are `rejected` in the manifest with no task record; the limit is in
  `evidence/t008-tasks.json`.
- Item 2: unchanged from the values built into the task records.
- Item 3: recorded as a dated decision in `spec.md` (REQ-002) and `plan.md`.
- Item 4: `scripts/har_task_qa.py run --jobs 1` over every built public task; results in
  `evidence/t009-oracle.json` and `evidence/t010-probes.json`.
- Item 5: see `evidence/t012-claude-half.json`.

## Limits

- The owner decides as owner, not as an independent reviewer.
- A pinned QA host means a task that depends on another host is rejected, not repaired.
