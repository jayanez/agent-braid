# Founder decisions — 2026-12-01

Successor of [FOUNDER_DECISIONS_20261130.md](FOUNDER_DECISIONS_20261130.md). This record
holds the owner's (jayanez, founder) decisions of 2026-12-01 during the harness delivery
wave. The owner gave them interactively in a Claude Code session; each question offered
options, consequences and a recommendation. The transcript is not stored in the
repository. These are direction, scope and authorization decisions, not scientific
findings, reviews or acceptance.

## Context observed before the decisions

Read on `develop` at `eae5991e` and on GitHub the same day.

- The SPEC-080 held-out driver (`scripts/spec080_heldout_runs.py`, #1858) holds a loose
  host collection that the SPEC-087 host scan flags; the scan exceptions were confirmed
  under OD-5 on [2026-11-27](../../specs/087-host-registry/evidence/owner-decisions-20261127.md).
- SPEC-086 T003 to T005 (ADR draft, pin, mapping contract) had merged; the spec Status
  required a recorded owner authorization before any code.
- SPEC-083 T008 had been approved on 2026-11-30 (decision 10); before the line was added,
  it was observed that the SPEC-049 protocol file is bound by whole-file hash in the
  SPEC-049 T005 evidence, so any added line changes that hash.
- SPEC-085 T005 (evidence gates) needed a definition of the corpus hash and of the
  registration seal hash a SPEC-083 report names.

## Decisions

Each answer quotes the option the owner selected.

| # | Scope | Owner's answer | Recorded effect |
|---|---|---|---|
| 1 | SPEC-087 host scan exception for the SPEC-080 held-out driver | "Excepción en el escáner (Recomendado)" | `scripts/spec080_heldout_runs.py` joins the SPEC-087 host-scan exceptions, extending OD-5 of 2026-11-27. Merged in #1863. |
| 2 | SPEC-086 code authorization | "Sí, T006 conversor puro (Recomendado)" | Code is authorized for SPEC-086 T006 only (the pure converter and allowlist serializer, merged in #1878). T007 onward needs a separate owner authorization. Record: [SPEC-086 owner code authorization](../../specs/086-harness-otel-telemetry/evidence/owner-code-authorization-20261201.md). |
| 3 | SPEC-083 T008 (cross-reference line in the SPEC-049 protocol) | "No añadir la línea (Recomendado)" | Supersedes decision 10 of 2026-11-30: the line is not added and SPEC-083 T008 is not done. The SPEC-049 protocol file is bound by whole-file hash in the SPEC-049 T005 evidence, and that binding stays intact. SC-002 of SPEC-083 stays without whole-file hash evidence. Spec record: pending (not on `develop` when this record was written). |
| 4 | SPEC-085 corpus hash | "Sí, SHA-256 del manifiesto (Recomendado)" | The SPEC-085 corpus hash is the SHA-256 of the corpus manifest file bytes. Spec record: pending (not on `develop` when this record was written). |
| 5 | SPEC-083 report seal and the SPEC-085 gate | "Exigir uno solo (Recomendado)" | A SPEC-083 report names the registration seal hash, and the SPEC-085 gate accepts only that hash. Spec record: pending (not on `develop` when this record was written). |

## Limits that stay in force

- Every limit of [2026-11-30](FOUNDER_DECISIONS_20261130.md) stays in force. Every real
  model or host run, every quota or laboratory step, every Codex run, and every freeze,
  seal, acceptance or release still needs the owner's own yes at that step.
- Decision 2 authorizes no code beyond SPEC-086 T006: no span store, no export and no
  audit change.
- Decision 1 adds one exception; it does not change the scan rule or any other exception.

## Not decided here

- SPEC-086 T007 onward, OD-8 and the overhead limit value.
- Any other way to give SPEC-083 SC-002 whole-file hash evidence.
- Every item listed as not decided on 2026-11-30.
