# Founder decisions — 2026-12-24

Successor of [FOUNDER_DECISIONS_20261201.md](FOUNDER_DECISIONS_20261201.md). This record
holds one decision of the owner (jayanez, founder): the mandatory review of the System One
DP-1 `advise` go (SPEC-066 T406, REQ-402 (g)), made before its due date of 2026-12-31. The
owner gave it interactively in a Claude Code session; the question offered options,
consequences and a recommendation. The transcript is not stored in the repository. This is
an operating decision, not a scientific finding, a review of the rule or an acceptance.

## Context observed before the decision

Read on the owner's machine on 2026-12-24 with plugin `0.1.0-alpha.9`. Counts only; the
stores are local and are not in the repository.

- **A go was already recorded.** The promotion registry holds one valid record: a go for
  DP-1 with `decidedOn` 2026-12-16. The configured and the active mode were both `advise`
  (reason `owner-go`). The repository said until today that no go existed. How the go was
  recorded was not established for this record.
- **No measured outcome.** `python -m scripts.spec066_go_packet` gives the verdict
  `no-evidence`: 19 retained live episodes, 139 `unknown` pairs, 56 of them answered
  `likely-independent` (40.3%), 0 joined live outcomes. The false-independence bound is
  uninformative. The 56 pairs come from 4 analyses of one day, 2026-12-03.
- **The automatic rollback had no input.** It acts only on joined live outcomes, and there
  were none.
- **No use seen after the go.** The last `analyze-work` call in the local records is of
  2026-12-15, so no advice is known to have been given.
- **The code does not enforce the review date.** Nothing turns `advise` off on 2026-12-31.

## Decision

The answer quotes the option the owner selected.

| # | Scope | Owner's answer | Recorded effect |
|---|---|---|---|
| 1 | SPEC-066 T406: review of the DP-1 `advise` go | "Volver a shadow (Recomendado)" | The go of 2026-12-16 is not renewed and ends with this review. DP-1 goes back to `shadow`: it keeps recording episodes and gives no advice. |

Applied on 2026-12-24 with `agent-braid plugin setup --system-one shadow` (preview, then
apply with its digest). The consent value was the only change in the registry. A host
session that was already running still reports `advise` in `plugin-status`, but by the code
its `analyze-work` calls are refused (`reconnect-required`) until its MCP server reconnects,
so it gives no advice.

## Limits that stay in force

- **The go record stays in the append-only promotion registry.** While it is there, setting
  the consent to `advise` again would make advice effective with no new go, as long as the
  installed rule manifest matches the one the go pins. Under this decision that needs a new owner decision first; the code does not check it.
- `system-one promote --rollback` was not used. It moves DP-1 to `off`, which also stops the
  recording.
- Every limit of [2026-12-01](FOUNDER_DECISIONS_20261201.md) stays in force.
  `executionAuthorization` stays `false`.

## Not decided here

- Whether the rule itself is confirmed, narrowed or retired ([ADR 0034](../adr/0034-system-one-shadow-advisory-boundary.md),
  addendum item 5). The question covered the go and the mode only.
- The future of S1.5 at the owner's checkpoint of 2027-02-15.
- SPEC-066 T402 and T403, and any learned backend.
- Any change to the code so that a go expires by itself, or so that live analyses join
  with merge outcomes.
