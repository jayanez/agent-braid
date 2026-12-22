# SPEC-086 owner decisions, 2026-12-13

- Owner: jayanez
- Date: 2026-12-13
- How: guided questions with options in the HAR orchestrator session. The selected
  labels are quoted verbatim below. The transcript is not stored in the repository.

| Item | Answer | Effect |
|---|---|---|
| 6. SPEC-086 T015 (OD-8), first answer | asked for an analysis of full adoption after an H1 measurement | The analysis was prepared; the next three rows are the owner's choice after it. |
| 6. T015 outcome | "Posponer con medición preregistrada (Recomendado)" | T015 is "not adopted yet; deferred pending the registered real-record H1 measurement". The H1 criterion is registered by hash now; full adoption if H1 passes on real records; the code stays opt-in. |
| 6. Minimum | "20 intentos, 100 % de retención (Recomendado)" | At least 20 real bound attempts (candidate hash and times), 100 % identity and outcome-class retention, 0 content fields. |
| 6. Source | "Corridas del laboratorio nativo tras recualificar SPEC-065 (Recomendado)" | The owner runs native laboratory attempts after the SPEC-065 re-qualification; the agent prepares the capture and metadata-only redaction script (separate work); the measurement runs on the committed redacted records. |
| 10. Precision item | "086: añadir not-completed y not-attempted a Outcome classes (Recomendado)" | The Terminology entry "Outcome classes" in spec.md lists `not-completed` and `not-attempted`, matching the mapping contract. |

## How the answers were applied

- [h1-real-registration-20261213.json](h1-real-registration-20261213.json) registers the
  H1 criterion on real records, with the SHA-256 of its criterion block and of
  `scripts/har_otel_h1.py` at registration time, the measurement invocation and the
  decision rule.
- [t015-adoption.json](t015-adoption.json) records T015 as not adopted yet. T015 is
  ticked because its text allows a "not adopted" outcome.
- `research/adoption/2026-09-initial-triage.json` (AT-2026-004) carries a minimal dated
  note, as T015's text requires an update after the decision; its decision stays `watch`.
- spec.md Terminology "Outcome classes" now names `not-completed` and `not-attempted`
  (amended 2026-12-13, owner, see this record).

## Limits

- Not adopted yet is not adoption and not a rejection: no real record exists, and H1 on
  real records is untested. The code stays opt-in.
- The capture script is not written here; no native run is performed or authorized.
- Other 2026-12-13 items do not concern this spec and are not applied here.
  `executionAuthorization` stays false.
