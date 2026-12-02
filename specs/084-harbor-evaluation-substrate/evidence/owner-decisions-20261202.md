# SPEC-084 owner decisions, 2026-12-02

On 2026-12-02 the owner answered the open questions Q1 to Q5 of the T006 and T005 gate plans
(merged in #1908). The questions were asked through the HAR orchestrator session. The labels
below are the owner's chosen answers, quoted verbatim.

This record authorizes no gate run, no container, no credential use and no quota use.
`executionAuthorization` stays false. Each gate still needs its own owner go (OQ-7).

## Q1. The T006 proxy address under OD-3 (a)

Answer: "Confirmar proxy (Recomendado)"

Effects:

- The agent allowlist of the T006 probe trial is `host.docker.internal` alone. This is how a
  host-side service is reached from Docker Desktop.
- During T006, a host control endpoint on `127.0.0.1:18406` stands in for the OD-3 (a) proxy.
- The agent must not reach the provider API host directly.
- `scripts/har_harbor_gates.py` already implements this (`T006_TASK`, `evidence/t006-network.json`).

## Q2. The T006 probe targets

Answer: "Aceptar (Recomendado)"

Effects:

- The probes are unauthenticated plain-HTTP GETs on port 80 to downloads.claude.ai,
  api.anthropic.com and 1.1.1.1, plus the host control endpoint and a spoofed-Host probe.
- The probes run in the install, agent and verifier phases, as `T006_TARGETS` and `T006_EXPECT` list them.
- Accepted risk: under SC-006, an install-phase outage of one of these targets records T006 as failed.

## Q3 and Q4. The account binding and the account label for T005

Answer: "Envoltorio + plan-1 (Recomendado)"

Effects:

- Each container trial is one D2 unit, as decision 16 already set.
- Until the SPEC-065 re-qualification adds an account field to the quota record (decision 16),
  the account is bound by a gate-level `{account, reading}` envelope.
  `agent_braid/harness_quota.py` is not changed.
- The account label is opaque, such as `plan-1`, and never an email.
- The gate now refuses any label that contains `@` (`account-label-not-opaque`), for both the
  credential's account and each reading's account. The credential's label is checked before the
  readings. Such a refusal records nothing.
- The record keeps only the label's sha256.

## Q5. The cohort for container trials

Answer: "Cohorte Harbor propia (Recomendado)"

Effects:

- Container trials count against their own Harbor D2 cohort. The question's alternative,
  sharing the SPEC-049 D2 cohort ledger, was not chosen.
- For T005, which runs no trial and uses no unit, the cohort is typed as
  `{"unitsUsed": 0, "cohortWeeklyPercent": 0}`.
- The cohort state for real trials is decided before T010.

## Still open

- Q6: the provider-terms check for the chosen OD-3 route, recorded before any authentication attempt.
- Q7: which proxy implements OD-3 (a), or confirmation of the OD-3 (b) fallback.
- Q8: the owner's go for the T004 credential use.
- Whether a live quota stop should exit with code 3 and record nothing, rather than recording T005 as failed.

## Limits

- The owner decides as owner, not as an independent reviewer.
- The T005 plan record (`evidence/t005-cost.json`) was regenerated because its hashed config
  now carries the label rule. Its `configSha256` therefore changed.

## Later the same day

Q6, Q7 and the live quota stop were answered in a second round on 2026-12-02:
`evidence/owner-decisions-20261202b.md`.
