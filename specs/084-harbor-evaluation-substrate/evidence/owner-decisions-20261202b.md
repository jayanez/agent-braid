# SPEC-084 owner decisions, 2026-12-02 (second round)

Later on 2026-12-02 the owner answered three of the questions that
`evidence/owner-decisions-20261202.md` left open. The questions were asked through the HAR
orchestrator session. The labels below are the owner's chosen answers, quoted verbatim.

This record authorizes no gate run, no container, no credential use and no quota use.
`executionAuthorization` stays false. Each gate still needs its own owner go (OQ-7).

## Q6. The provider-terms check for the chosen OD-3 route

Answer: "Prepárame borrador (Recomendado)"

Effects:

- The orchestrator drafts the terms check, with short quoted clauses and their links, in
  `evidence/t004-terms-check-draft.md` (status `draft-awaiting-owner`).
- The owner confirms the draft with a yes. Until then no terms check is recorded and T004
  stays blocked.
- The draft is not legal advice.
- If the terms do not allow the route, T004 closes as blocked. That is an outcome, not a
  gate failure: it records no failed T004. T004 and T007 then stay open; spec.md and tasks.md
  define no "blocked" outcome for T007 yet, so that would be a separate owner question.

## Q7. The T004 credential path

Answer: "(a) Proxy en el host (Recomendado)"

Effects:

- OD-3 (a) applies: a minimal host-side proxy injects the credential, so the credential never
  enters the container. The OD-3 (b) read-only mount fallback is not chosen; it stays available
  only by a new owner decision.
- The proxy listens on `127.0.0.1:18406`, the endpoint T006 already reaches as
  `host.docker.internal` (Q1 of the first round).
- Its upstream is the provider API host alone, on an explicit allowlist.
- It is implemented in a separate change and wired into the T004 gate plan. Building it runs
  nothing against the provider.

## Live quota stop

Answer: "Confirmar exit 3 (Recomendado)"

Effects:

- A T005 run whose live readings stop the unit exits with code 3 and records nothing.
- Such a stop is not a T005 failure: quota limits are not infeasibility, so it does not close
  the substrate under OD-6. The owner retries when the readings are within the D2 caps.
- `scripts/har_harbor_gates.py` already implements this (`QuotaStop`, exit 3); this answer
  confirms the behaviour instead of leaving it open.

## Still open

- The owner's yes on the Q6 draft, or its rejection, recorded before any authentication attempt.
- If T004 closes as blocked: whether T007 needs a "blocked" outcome, or a spec or tasks amendment.
- Q8: the owner's go for the T004 credential use, naming the T004 `configSha256`, the scope and
  the maximum number of runs.

## Limits

- The owner decides as owner, not as an independent reviewer.
- The terms draft is research by the orchestrator, not a legal opinion, and records no decision.

## Later the same day

The owner chose option C of the terms check: `evidence/owner-decisions-20261202c.md`.
