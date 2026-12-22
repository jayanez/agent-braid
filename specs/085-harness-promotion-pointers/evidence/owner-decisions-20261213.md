# SPEC-085 owner decisions, 2026-12-13

- Owner: jayanez
- Date: 2026-12-13
- How: guided questions with options in the HAR orchestrator session. The selected
  label is quoted verbatim below. The transcript is not stored in the repository.

| Item | Answer | Effect |
|---|---|---|
| 5. SPEC-085 T012 (OD-7) | "Publicar en el próximo alpha (Recomendado)" | OD-7 is decided: the read-only pointer view is to ship in the next alpha. T012 records the decision in [t012-release.json](t012-release.json). Nothing is released by this record. |

## How the answers were applied

- [t012-release.json](t012-release.json) records the release decision "ship in the
  next alpha", citing this record, T002 and T011.
- T012 is ticked as a decision record. The HARNESSING.md pointer-view text now says the
  view is to ship in the next alpha and is not yet released, so it claims no released
  surface (procedure_012).

## Limits

- The decision names the next alpha as the carrier; it does not name a version, tag or
  date, and no release is cut, published or verified here.
- Other 2026-12-13 items (merges, SPEC-065 re-qualification, other specs) do not
  concern this spec and are not applied here.
- No native run, activation, label move or promotion is authorized.
  `executionAuthorization` stays false.
