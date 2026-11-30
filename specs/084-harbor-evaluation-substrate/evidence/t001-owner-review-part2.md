# SPEC-084 T001: owner review, part 2 (2026-11-30)

The owner (Juan Antonio Yáñez García, founder) answered OD-1 and the T002 owner
questions OQ-1 to OQ-8 (`review/t002-codex.json`, `ownerQuestions`) in a Claude Code
session on 2026-11-30, through guided questions with options, consequences and a
recommendation. The answers below are the options the owner selected, quoted verbatim.
Part 1 (`t001-owner-review.md`, 2026-11-24) decided OD-2 to OD-6. With this record
T001 is complete. This record authorizes no install, no job and no execution
(`executionAuthorization` false).

| Decision | Answer | Meaning |
|---|---|---|
| OD-1 / OQ-8 ADR 0045 | "Enmendar A1-A3 y aceptar (Recomendado)" | ADR 0045 is amended with A1 to A3 as written in `adr0045.amendments` of the triage record and set Accepted (A5, the status line, is applied as part of acceptance). A1: network policy is the fourth gate; runtime, Harbor and adapters pinned by version and digest; missing or inconclusive gate evidence counts as infeasible. A2: the agent reaches only the host proxy, which alone reaches the provider API; any other host needs an owner decision. A3: a new decision 5 states that acceptance authorizes no job and keeps ADR 0035's admission rules; the relation line no longer calls containers native evaluation. The question stated that a gate with missing or doubtful evidence counts as infeasible, so the fail-closed rules of SC-006 and SC-002 listed under OQ-8 are confirmed. A4 is not adopted into the ADR (see below). |
| OQ-1 Gate order | "Red y cuota antes (Recomendado)" | Order T003, T006 (network), T005 (quota), T004 (credential), T007. A credential never enters a container whose egress is unverified. No gate runs without the owner's yes. |
| OQ-2 Quota unit | "Un ensayo = una unidad (Recomendado)" | Each container trial is one SPEC-049 D2 unit, with readings before and after, bound to the subscription account whose credential the container uses. The quota record needs an account field; it lands in the SPEC-065 re-qualification pull request (decision 8 of `docs/development/FOUNDER_DECISIONS_20261130.md`), because `agent_braid/harness_quota.py` is a SPEC-065 environment-hash input. |
| OQ-3 Agreement rule | "3 por lado, dudoso bloquea (Recomendado)" | 3 trials per task per side. A tie or a missing outcome is `inconclusive`, and `inconclusive` blocks promotion like a disagreement. |
| OQ-4 Who clears a block | "Solo tu registro firmado (Recomendado)" | Only a dated record signed by the owner, bound to the task, the candidate and the evidence, clears a shadow block. No agent can clear it. |
| OQ-5 Shadow fidelity | "Añadirlo a la re-cualificación (Recomendado)" | Passing effort and the tools the tasks need on the native path is folded into the single SPEC-065 re-qualification already planned (decision 8). A shadow comparison whose task, model or effort cannot be matched is recorded as `blocked`, not as agreement. `agent_braid/harness_host_claude.py` is not edited before that pull request. |
| OQ-6 T015 adoption evidence | "Solo corrida SPEC-065 (Recomendado)" | Only a run inside SPEC-065 containment adopts SPEC-050 `contracts/interface.md` §13; a Harbor container run is supplemental evidence. |
| OQ-7 What one go covers | "Uno por tarea (Recomendado)" | One owner yes per task, naming the config hash, the scope and the maximum number of runs; the launcher refuses anything outside it. |

## A4

A4 (decision 3 of the ADR: like-for-like comparison, a `blocked` outcome, a registered
rule and a bound clearing record) is not applied to the ADR. The owner's OD-1 answer
selected A1 to A3 only. The same content is decided at spec level by OQ-3 to OQ-5
above and applied to SPEC-084 (REQ-009, SC-009, T012, T013, procedure_012 and
procedure_013); ADR 0045 decision 3 keeps its original wording. A later dated amendment
may carry it into the ADR.

## Limits

- The owner decides as owner, not as an independent reviewer.
- This record authorizes no install, no gate run, no job, no credential use, no quota
  use and no promotion. Each gate and job still needs the owner's yes for that task.
- No code changes here. The account field (OQ-2) and effort and tool passing (OQ-5)
  land in the SPEC-065 re-qualification pull request, not before.
