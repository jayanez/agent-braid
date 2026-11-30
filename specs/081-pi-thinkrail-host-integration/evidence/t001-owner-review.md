# SPEC-081 T001: owner review (2026-11-30)

The owner (Juan Antonio Yáñez García, founder) reviewed `spec.md` and `plan.md` interactively on develop, as merged in #1844 (`85d17bc5`). The options offered for OD-1 to OD-7 and OQ-1 are listed in `spec.md`, section "Owner decisions (open)", as merged in #1844. This spec has no ADR yet (OD-6). The review was one grouped question that summarized the recommended option of OD-1 to OD-5, the deferral of OD-6 and OD-7, OQ-1 and the authorized task; the owner was offered a one-by-one review and a wait for T002 as alternatives. The answer below is the option the owner selected, quoted verbatim: "Aprobar recomendadas (Recomendado)". It approved the spec and plan with the spec's recommended options. It is decision 6 of [FOUNDER_DECISIONS_20261130.md](../../../docs/development/FOUNDER_DECISIONS_20261130.md).

This review settles only the open decisions. Beyond T003 (the capture script), it authorizes no code, no install, no capture run and no execution (`executionAuthorization` false).

| Decision | Answer | Meaning | Status |
|---|---|---|---|
| OD-1 Channel | (a) | Git install from `plugin-dist` with the bundled runtime, no npm. | Decided |
| OD-2 Skill names | (a) | Unprefixed skill names with doctor warnings. | Provisional until the owner's real capture (T004) |
| OD-3 Fallback without Pi core MCP | (a) | If Pi has no core MCP reader, the fallback is skills plus the plugin `launch` CLI only. | Provisional until T004 |
| OD-4 Extension | (a) | No TypeScript extension in the first release. | Decided |
| OD-5 Installer scopes | User and project scopes | User and project scopes. | Provisional until T004 |
| OD-6 Pi surface ADR | not decided | Deferred. | Deferred |
| OD-7 Release | not decided | Deferred. | Deferred |
| OQ-1 Check for REQ-012 | not decided | The track drafts a method for the owner's review; OQ-1 stays open until then. | Open |

## Authorized tasks

- T003 only: the capture script with a dry-run mode.
- T004 (the owner's capture run) needs its own owner yes.
- T002 (the Codex review) was already scheduled by decision 2 of the same day; this record does not change that.

## Limits

- The owner decides as owner, not as an independent reviewer.
- T002 has not run yet. A confirmed finding may reopen a decision through a dated amendment.
- This record authorizes no code beyond T003, no install, no capture run and no release. `executionAuthorization` stays false.
