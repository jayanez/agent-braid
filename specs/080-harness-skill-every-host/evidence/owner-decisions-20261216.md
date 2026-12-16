# SPEC-080: owner decisions of 2026-12-16 (T010 credential route and model ids)

The owner answered gaps G-C1 and G-C2 of `docs/development/plans/har-owner-packet-20261213.md`
(section 6; runbook C1) interactively in the orchestrator session. This record authorizes
no code, no run and no execution (`executionAuthorization` false). The probe and the
measured run each still need their own yes line, typed by the owner at the launcher. The
decisions of `t001-owner-review.md`, `owner-decisions-20261126.md` and
`owner-decisions-20261213.md` are unchanged.

| Point | Question shown to the owner | Answer (verbatim label) | Effect on this spec |
|---|---|---|---|
| G-C1 (credential route) | Which credentials the measured run uses. OpenCode always needs a paid API key, so T010 breaks the EUR 0 extra-cash statement in any route. | "Claves API del llavero (Recomendado)" | The driver argument is `--keys-from-keychain`, the route frozen in `evidence/t010-run-plan.json`. All three hosts bill the API account. The EUR 0 extra-cash statement (`docs/tooling/HARNESSING.md`, line 20) is lifted for SPEC-080 T010 only, bounded by a spend limit that the owner sets at each provider before the probe. |
| G-C2 (model ids) | Which three model ids the run names in its yes. | "Sonnet 5.5 + gpt-6.1-sol (Recomendado)" | Driver arguments `--model claude-code=claude-sonnet-5-5 --model codex=gpt-6.1-sol --model opencode=anthropic/claude-sonnet-5-5`. |

## Notes on G-C1

- Spend limit. The precedent is an independently verified EUR 25 per-pass limit that must
  cover every route and the maximum in-flight call
  (`specs/069-aim-request-authoring/runbook.md`, line 217). The driver has no hard cap of
  its own. The amount for T010 is the owner's to set at each provider; this record does not
  fix it.
- Estimated cost, by analogy with SPEC-069 and not a record for T010: about 3.8 USD notional
  on Claude Code for the SPEC-069 development rounds
  (`specs/069-aim-request-authoring/validation-plan.md`, line 70). About 1 USD for OpenCode
  on the direct API and the Codex cost are estimates only: no SPEC-069 line states them
  (OpenCode ran through OpenRouter with no cost reported, and Codex ran on the subscription).
- Rejected alternatives:
  - `--auth token`: the terms of use of a subscription token in an automated paid-style run
    are ambiguous, and it covers Claude Code only.
  - `--auth subscription`: the Claude Code subscription session fails on macOS because of
    the keychain caveat (`specs/069-aim-request-authoring/runbook.md`, line 136), and that
    would sink OD-6.
  - Defer: leaves T010 and, through it, T012 without a measured run.

## Notes on G-C2

- `gpt-6.1-sol` appears in the repository only as the Codex host default observed in SPEC-069
  (`specs/069-aim-request-authoring/validation-plan.md`, line 39), read from the Codex
  session logs. It was never passed as `--model`.
- If the probe shows `gpt-6.1-sol` unavailable on the API-key route, the run stops and the
  owner is asked again. No model is substituted silently.

## Limits

The owner decides as owner, not as an independent reviewer. No native run, activation or
promotion is authorized, and no frozen record changed: the run plan, the held-out set and
the authority snapshot in `assurance.json` are not edited.
