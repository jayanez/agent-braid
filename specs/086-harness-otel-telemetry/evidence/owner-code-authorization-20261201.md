# SPEC-086 owner code authorization (2026-12-01)

The owner (jayanez, founder) was asked in the HAR orchestrator session whether code may
be written for SPEC-086 T006, through a guided question with options, consequences
and a recommendation. Selected option, verbatim: "Sí, T006 conversor puro
(Recomendado)". The transcript is not stored in the repository; the derived track
records the answer as relayed by the orchestrator session.

| Scope | Authorized |
|---|---|
| T006: the pure converter and allowlist serializer `agent_braid/harness_otel.py` and its tests | yes |
| T007 onward: span store, consent mode, `harness trace` commands, export, audit route | no; each needs a separate owner authorization |

Limits: this authorizes writing and merging the T006 code only. It authorizes no
emission, store, export, release or adoption-track move. `executionAuthorization`
stays false.
