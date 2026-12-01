# SPEC-086 T003: ADR draft (2026-12-01)

Drafted [ADR 0047](../../../docs/adr/0047-harness-otel-genai-output-and-export.md),
status Proposed, and its row in `docs/adr/README.md`. The ADR records OD-1 to OD-7
(T001, 2026-11-24) and OQ-1 to OQ-6 with the loopback confirmation (T002 answers,
2026-11-30). It covers the store location (decision 6), the egress path (decision 7)
and the AT-2026-004 move (decision 10), which reconciles the track's ingest-scoped
capability delta and radar-cadence `nextDecision` with the egress path (T002 finding
S86-013).

Limits: drafted by a derived track, not reviewed by the owner. The ADR stays Proposed
until the T015 adoption decision. Nothing is implemented, emitted, exported or moved;
AT-2026-004 stays at `watch`. procedure_012 completes only with T015.
`executionAuthorization` stays false.
