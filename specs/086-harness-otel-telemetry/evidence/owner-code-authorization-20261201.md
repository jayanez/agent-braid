# SPEC-086 owner code authorization (2026-12-01)

The owner (jayanez, founder) was asked in the HAR orchestrator session whether code may
be written for SPEC-086 T006, through a guided question with options, consequences
and a recommendation. Selected option, verbatim: "Sí, T006 conversor puro
(Recomendado)". The transcript is not stored in the repository; the derived track
records the answer as relayed by the orchestrator session.

| Scope | Authorized |
|---|---|
| T006: the pure converter and allowlist serializer `agent_braid/harness_otel.py` and its tests | yes |
| T007 onward: span store, consent mode, `harness trace` commands, export, audit route | no at the first answer; T007 to T011 authorized by the second answer below |

Limits: this authorizes writing and merging the T006 code only. It authorizes no
emission, store, export, release or adoption-track move. `executionAuthorization`
stays false.

## Second answer: T007 to T011 (2026-12-01)

Later the same day the owner was asked in the HAR orchestrator session, again through a
guided question with options, consequences and a recommendation, whether code may be
written for T007 to T011. Selected option, verbatim: "Autorizar T007-T011
(Recomendado)". The transcript is not stored in the repository; the derived track
records the answer as relayed by the orchestrator session.

| Scope | Authorized |
|---|---|
| T007: private span store, consent mode, retention and purge, `trace` commands | yes |
| T008: opt-in OTLP/HTTP JSON export, literal loopback only (OD-5), pending-batch retry | yes |
| T009: read-only span section in `telemetry audit-logs` and the `telemetry-audit` skill, with the narrow `audit-logs` route change allowed on 2026-11-30 | yes |
| T010: tests with one mutation control per guard | yes |
| T011: write-fault injection and overhead measurement against the emission-off run | yes |
| T012 onward | no; each needs a separate owner authorization |

Limits: everything stays local, opt-in and off by default. Export goes only to a
literal loopback address; no task sends anything off the machine. T011 reports the
measured overhead and sets no limit: the owner decides whether a limit applies after
the measurement. This authorizes no release, no adoption-track move and no content
capture. `executionAuthorization` stays false.

## Third answer: command placement (2026-12-01)

During T007 the derived track found that a `harness trace` subcommand changes the harness
help that `tests/test_harness_cli.py` pins under SPEC-049 evidence. The owner was asked in
the HAR orchestrator session and selected, verbatim: "Comando de nivel superior
(Recomendado)". The commands become `agent-braid trace ...` instead of
`agent-braid harness trace ...`; no frozen SPEC-049 test or evidence is touched. Only the
T007 text and the plan are amended. Behaviour is otherwise the same; this authorizes no
further scope.
