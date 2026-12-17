# SPEC-086 owner decisions, 2026-12-16 and 2026-12-17

- Owner: jayanez
- Dates: 2026-12-16 (rows 1 and 2) and 2026-12-17 (rows 3 to 6); each row carries its own date.
- How: guided questions with options in the HAR orchestrator session. The selected
  labels are quoted verbatim below. The transcript is not stored in the repository.

| Item | Date | Answer | Effect |
|---|---|---|---|
| G-B2. Where the redacted H1 records are committed | 2026-12-16 | "real-records-<fecha>/ (Recomendado)" | The records of the real H1 run go to `specs/086-harness-otel-telemetry/evidence/real-records-<yyyymmdd>/` (the date of the attempt label). |
| C blocked. The T017 driver has no launch path | 2026-12-16 | "Construir la vía de lanzamiento ya (Recomendado)" | The lab launch path is built as T018: a root launcher and installer, siblings of the SPEC-048 T008 pair, and an operator-side import of the records. |
| T018 design | 2026-12-17 | "Aprobar el diseño tal cual (Recomendado)" | The design is approved as written, including the removal of `scripts/har_otel_h1_run.sh` and keeping the SPEC-048 T008-13 cohort record as the host gate, unchanged from T017. |
| OD-9. Source of the usage readings of the H1 run | 2026-12-17 | "Sí, lectura automática (Recomendado)" | The readings are agent-read from the desktop usage API, as for SPEC-048 T008-14. Machine-read record: [owner-decisions-20261217-h1-readings.json](owner-decisions-20261217-h1-readings.json). |
| T015 and ADR 0047. Adoption after the H1 measurement | 2026-12-17 | "Adopción completa (Recomendado)" | T015 is adopted under the registered rule (H1 holds on 20 real bound attempts, [measurement](h1-real-measurement-20261217.json); infrastructure-error separation was not exercised (no infrastructure errors in these records); the registered thresholds cover identity, outcome class and content fields only) and ADR 0047 is Accepted ([adoption record](t015-adoption-20261217.json)). Scope: what was measured (metadata mapping on these records, one machine, Claude Haiku). No default, activation or release follows unless decided separately. |
| AT-2026-004. How to record the T015 adoption in the adoption-track registry | 2026-12-17 | "Track en watch y nota de adopción (Recomendado)" | AT-2026-004 keeps decision watch with a dated 2026-12-17 note citing t015-adoption-20261217.json and ADR 0047; moving it to adopted waits for a SPEC-011 change; the guard test is unchanged. Question asked: "How to record the T015 adoption in the adoption-track registry, given the SPEC-011 guard test test_seeded_registry_is_valid_and_has_no_adoption forbids an adopted track in the seeded registry". |

## How the answers were applied

- [tasks.md](../tasks.md) T018 lists the launch path; [plan.md](../plan.md) has the amendment section.
- [owner-decisions-20261217-h1-readings.json](owner-decisions-20261217-h1-readings.json) is pinned by
  SHA-256 in `scripts/har_otel_h1_run.py`; a changed or missing record refuses before the yes line.
- [t017-driver-amendment-20261217.json](t017-driver-amendment-20261217.json) records the driver
  hashes that the T018 change moves.
- [h1-real-measurement-20261217.json](h1-real-measurement-20261217.json) records the run, the export, the import and the
  measurement; [t015-adoption-20261217.json](t015-adoption-20261217.json) supersedes `t015-adoption.json` (left unchanged).

## Accepted risk (OD-9)

The orchestrator's own use of the subscription between a reading before and a reading after an
attempt counts in that attempt's quota delta. The reading loop is kept lean to limit it; the
D2 caps and the run stop of 15 weekly points apply unchanged.

## Limits

- None of these answers authorizes a native run. The owner still runs the install and the run
  with `sudo` and types the yes line. `executionAuthorization` stays false.
- The registered H1 criterion, `scripts/har_otel_h1.py` and the SPEC-065 hashed files are unchanged.
- Deleting the raw laboratory root in the lab account's home is outside this decision.
