# SPEC-086 T005: contract review (2026-12-01)

Wrote [`contracts/otel-genai-mapping.md`](../contracts/otel-genai-mapping.md),
`agent-braid-otel-genai/v0.1`, pinned to `otel-semconv-genai-v0.1.0`
([`source-pins.json`](../source-pins.json)). It covers the T002 triage items: per-
attribute source and gap behavior (S86-006, §2 and §4); closed values for span names,
resource fields, tool names, `error.type` and the host attribute (S86-009, §3 to §5);
the outcome table with the five SPEC-049 outcomes, the SPEC-083 missing outcomes and
one `error.type` per SPEC-082 infrastructure subclass (S86-012, §5); the UTC-day basis
and unmatched operations (S86-003, §8); id change under a new pin or mapping version
(S86-008, §6).

Input fields were read on develop the same day from the modules named in §2; the review added the anchor, binding, precedence, loss and time rules. Findings
recorded in the contract: observation events have no times (no `execute_tool` span in
v0.1), no record carries a host (always a gap), and no tool-name field exists (every
tool is `other`).

Limits: drafted by a derived track and reviewed by one independent model pass, not by
the owner. procedure_004, 005, 008 and 009 run in T010. `executionAuthorization` false.
