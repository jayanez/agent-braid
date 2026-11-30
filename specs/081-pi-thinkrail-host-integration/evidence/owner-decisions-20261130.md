# SPEC-081 owner decisions (2026-11-30)

Answers to the owner questions of the T002 Codex triage
([`t002-codex-review.json`](t002-codex-review.json), `ownerQuestions`) and to OQ-1 of
the spec. The owner (jayanez, founder) answered in a Claude Code session through
guided questions, each with options, consequences and a recommendation; every answer
was the recommended option. The transcript is not stored in the repository. Labels
are quoted verbatim. These are direction decisions, not a review, acceptance or
release; `executionAuthorization` stays false and nothing is implemented or observed.

| Question | Answer | Effect |
|---|---|---|
| OQ-T002-1 (S81-008) fallback without MCP | "Esperar a la captura T004 (Recomendado)" | Wait for T004. Only if Pi has no core MCP reader does T005, before T007, add a Pi-only setup scenario under REQ-004 that finds the installed `launch` without MCP and names the read-only CLI commands, tested with MCP absent. |
| OQ-T002-2 (S81-014) shared bytes under REQ-011 | "Solo la entrada de hosts.json (Recomendado)" | Pi's added `integrations/agent-braid/hosts.json` entry and the digests it changes (wheel, provenance, inventory) are an allowed inventory change; the no-permission-layer notice goes only in Pi-only material and docs, and the shared setup skill stays unchanged. Dated amendment of REQ-011's exception wording and of "appears in setup" in SC-008. |
| OQ-T002-3 (S81-018) ThinkRail in the registry | "Decidir en la ADR de Pi (Recomendado)" | Decided in the OD-6 Pi surface ADR after T004; until then procedure_006 tests "ThinkRail is the Pi host" by default (native session requests identified as Pi and as ThinkRail refuse before any launcher call). |
| OQ-T002-4 and OQ-1 (S81-019) method for REQ-012 | "Método redactado (Recomendado)" | procedure_010: compare `tools/list` names and input schemas between the previous release (pinned by hash) and the candidate; compare both contract files by hash; check no npm publication without an OD-1 record, with a denied case as negative control. procedure_010 joins the exit criteria. OQ-1 is closed. |
| OQ-T002-5 (S81-020) release gate | "Filas obligatorias (Recomendado)" | T011 freezes, bound to the candidate artifact hash, mandatory rows (Pi install and skill load, ThinkRail install and skill import, MCP or fallback route) and conditional rows; T012 refuses release if a mandatory row is unobserved or any row is contradicted, citing the same hash. OD-7 stays deferred. |
| OQ-T002-6 (S81-011) SC-006 on uninstall | "Enmendar SC-006 al comportamiento real (Recomendado)" | Dated amendment of SC-006: install and update refuse a modified owned entry with `changed_digest`; uninstall keeps the entry with its bytes unchanged and reports it as a residual. |

Amended texts (spec.md and the `assurance.json` mirror): REQ-011, SC-006, SC-008.
Plan, tasks (T006, T008, T010, T011, T012) and validation plan (procedure_006,
procedure_008, procedure_009, procedure_010) follow these answers. Still open: OD-6
and OD-7.
