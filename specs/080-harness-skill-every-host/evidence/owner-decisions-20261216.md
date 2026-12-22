# SPEC-080: owner decisions of 2026-12-16 (T010 credential route and model ids)

The owner answered gaps G-C1 and G-C2 of `docs/development/plans/har-owner-packet-20261213.md`
(section 6; runbook C1) interactively in the orchestrator session. This record authorizes
no code, no run and no execution (`executionAuthorization` false). The probe and the
measured run each still need their own yes line, typed by the owner at the launcher. The
decisions of `t001-owner-review.md`, `owner-decisions-20261126.md` and
`owner-decisions-20261213.md` are unchanged.

| Point | Question shown to the owner | Answer (verbatim label) | Effect on this spec |
|---|---|---|---|
| G-C1 (credential route) | Which credentials the measured run uses. OpenCode always needs a paid API key, so T010 breaks the EUR 0 extra-cash statement in any route. | "Claves API del llavero (Recomendado)" | The route is no `--auth` flag (default `key`) plus `--keys-from-keychain`, the route frozen in `evidence/t010-run-plan.json`. Claude Code and OpenCode bill the Anthropic API account; Codex bills the OpenAI API account. The EUR 0 extra-cash statement (`docs/tooling/HARNESSING.md`, line 20) is lifted for SPEC-080 T010 only, bounded by the spend limit of row G-C1b. |
| G-C1b (spend limit) | The preventive spend limit the owner sets at each provider console before the probe. | "25 € por cuenta (Recomendado)" | EUR 25 per provider account. With `--keys-from-keychain` there are two accounts: the Anthropic API account (keychain item `agent-braid-anthropic`; pays Claude Code and OpenCode `anthropic/…`) and the OpenAI API account (`agent-braid-openai`; pays Codex), as mapped in `scripts/spec069_native_runs.py` (lines 95-96 for the services, lines 182-196 for the credential choice). Maximum combined spend EUR 50. The limit is sized for the full bound of 180 sessions (90 first attempts plus 90 retries), not for the estimate. Verification: the owner sets it at each provider and confirms the amount in the chat yes before the probe (the orchestrator cannot read provider consoles). If a limit is reached mid-run, that host ends in a declared limit (launcher exit 5), recorded in that host's file (`docs/development/plans/har-owner-packet-20261213.md`, runbook C1.2, lines 689-691 and 703); a second run needs a new owner decision (C1.1, lines 660-665). |
| G-C2 (model ids) | Which three model ids the run names in its yes. | "Sonnet 5.5 + gpt-6.1-sol (Recomendado)" | Driver arguments `--model claude-code=claude-sonnet-5-5 --model codex=gpt-6.1-sol --model opencode=anthropic/claude-sonnet-5-5`. |

## Notes on G-C1

- Spend limit: EUR 25 per provider account (row G-C1b). The precedent is an independently verified EUR 25 per-pass
  limit (`specs/069-aim-request-authoring/runbook.md`, line 217). The driver has no hard cap of its own.
- Scope of the EUR 0 lift: SPEC-080 T010 only. `docs/tooling/HARNESSING.md` (line 20) is intentionally unchanged
  because it describes the HAR track default. Other EUR 0 rules (`docs/adr/0021-codex-claude-tooling-integration.md`,
  lines 88-89; SPEC-050 REQ-009, `specs/050-braid-harness-adaptation/spec.md`, lines 78-80) do not govern T010.
- Yes lines: the run plan requires, for both the probe and the run, a chat yes naming the mode, the commit, the three
  model ids and the maximum sessions (6 or 180), plus the terminal line `yes spec080 t010 <probe|run> <12 hex>`
  (`evidence/t010-run-plan.json`, key `yesLine`, lines 65-68).
- Probe stop rule: any probe exit 2, 3, 4 or 5 means no run (packet runbook C1.2, lines 687-692). An unavailable
  `claude-sonnet-5-5` on the Anthropic key follows the same stop rule as `gpt-6.1-sol`.
- Estimated cost, by analogy with SPEC-069 and not a record for T010: the single SPEC-069 T010 development-set ablation of
  2026-11-11, with several arms, shows about 3.8 USD notional on Claude Code
  (`specs/069-aim-request-authoring/validation-plan.md`, lines 70-71). Its Claude Code run used the subscription token, so
  the 3.8 USD is notional, not API billing. The same lines name a 60 USD SPEC-069 cap as a second precedent. About 1 USD
  for OpenCode on the direct API and the Codex cost are estimates only: no SPEC-069 line states them (OpenCode ran through
  OpenRouter with no cost reported, and Codex ran on the subscription).
- Rejected alternatives:
  - `--auth token`: SPEC-069 used it successfully (`specs/069-aim-request-authoring/validation-plan.md`, lines 38-39;
    `runbook.md`, line 136, caveat "resolved by `--auth token`"), and the driver supports token for Claude Code with keys for
    the other two (`scripts/spec069_native_runs.py`, `acquire_credential`, lines 178-197; line 1142). The owner chose the
    recommended option, whose description named one access path (API keys) for all hosts, the most comparable across
    hosts and with the lowest provider-terms risk
    (the terms question is open in `specs/084-harbor-evaluation-substrate/evidence/t004-terms-check-draft.md`, lines 82-88).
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
