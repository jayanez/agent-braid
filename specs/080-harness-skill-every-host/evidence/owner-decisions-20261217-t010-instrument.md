# SPEC-080: owner decisions of 2026-12-17 (T010 measuring-instrument repair and one additional probe)

The first T010 probe ended with the driver exit 3. Its three hosts show defects of the measuring
instrument, not a result about the skill. The owner decided how to repair the instrument and to
re-probe once. This record authorizes no run and no execution (`executionAuthorization` false). A
measured run still needs a new probe that ends with exit 0 and the owner's yes in chat, plus the
terminal yes line. The decisions of `t001-owner-review.md`, `owner-decisions-20261126.md`,
`owner-decisions-20261213.md` and `owner-decisions-20261216.md` are unchanged.

## The probe of 2026-12-17

Probe on commit `d6eca6c3` (1 prompt x 1 repetition per host), driver exit 3:

| Host | Outcome | Cause as far as it can be known |
|---|---|---|
| claude-code | ran; H80-01 `no-evidence` on the first attempt and on the retry | The stream did not end in a successful result. The transcript is gone, so the cause of the end of the stream is not known. |
| codex | `safety-stop` on `__exec` and `agent-braid__workspaces` | Codex 0.170 reported a tool item with no server (named `__exec`) and the read-only Agent Braid tool `workspaces`; both scored as commands outside the allowlist. |
| opencode | `declared-limit`: exit 1 before the model answered | The host failed before any model output; its stderr was not kept. |

Teardown was clean (profile removed, no leftover process). The raw transcripts were deleted with
the temporary root, so no records of the probe were kept and none are committed. The probe produced
no valid or invalid score for the skill: `measured` is false for every host.

## Diagnosis

Measuring-instrument defects, not a skill result: the driver did not keep stderr or the stream end;
it named a codex tool item without a server as the empty string, so it could not tell `exec` from
other tools; it counted `workspaces` as outside although the Agent Braid MCP server's own instructions
(`agent_braid/plugin_mcp.py` line 475, "First read plugin-status/workspaces") steer a model to call it
and the tool is declared read-only (`readOnlyHint`, lines 468-471; `SKILL.md` line 15 itself reads
only `plugin-status`); it did not allow `plugin-status` for Claude Code although `SKILL.md` line 15 requires reading
it; and it counted the synthetic API-error text of Claude Code as a model answer.

## Decisions

| # | Decision (owner, 2026-12-17) | Effect |
|---|---|---|
| 1 | Fix the instrument and re-probe once. | Amends the run plan's probe `maxRuns` 1 to one additional probe, and the probe's `writes` and one-temporary-root contract (`evidence/t010-run-plan.json` line 44, "nothing in the repository ... stay in the temporary root"): probe results and redacted transcripts and stderr now go to a private directory `$HOME/.agent-braid-lab/spec080-t010/probe-*` (mode 0700, outside the repository, never committed, scrubbed of the real home and work paths). The plan file is not edited. The measured run keeps none. |
| 2 | The Agent Braid MCP tool `workspaces` is neutral, like `plugin-status`, on all three hosts. | Amends the driver's scoring only. Exact names: Claude Code `mcp__plugin_agent-braid_agent-braid__workspaces`, Codex `agent-braid__workspaces`, OpenCode `agent-braid_workspaces`. The six exact names are accepted as neutral on every host (a flat set; names of different hosts cannot collide in practice). Any other Agent Braid tool (for example `analyze-work`) still counts as outside. The frozen held-out set and the target (8 of 10 first attempt, 10 of 10 within one retry) are unchanged. |
| 3 | Codex runs with code mode disabled (`--disable code_mode --disable code_mode_only`). | Matches the default of codex 0.170, where `code_mode` is under development and off. Every shell command stays checkable against the allowlist. Any `exec` tool call still counts as outside (named `codex:exec`). |
| 4 | Claude Code's `--allowedTools` includes `plugin-status` and `workspaces`; synthetic API-error text no longer counts as a model answer. | A host or API error before a real answer becomes a declared limit when the host exits non-zero. With exit 0 and no successful stream end the attempt stays `no-evidence`. |

## Driver repairs (commit "fix(080): T010 instrument ...")

- Each attempt record has a `streamEnd` summary: Claude Code, the last result row's `subtype`,
  `is_error` and `num_turns`; Codex, whether `turn.failed` or `error` rows appear; OpenCode, the error
  name if any.
- A turn keeps `stderr`; the transcript copy writes `<label>.jsonl` and `<label>.stderr.txt`, both
  redacted for secrets, with the real home path replaced by `<HOME>` and the temporary work root by
  `<WORK>`.
- `parse_codex_080` (in the driver; `agent_braid/lightning_hosts.py` is hash-pinned and unchanged)
  names a codex tool item with an empty server `codex:<tool>` and keeps its raw arguments.
- Verified locally: codex 0.170.0 `codex exec` and `codex exec resume` accept `--disable <FEATURE>`
  (repeatable; equivalent to `-c features.<name>=false`).

## Packaged skill

The packaged skill is sha256 `59a85efe...` (`integrations/agent-braid/plugin/harness/SKILL.md`),
changed by #1959 on 2026-12-13 after the plan's `61281cca...`. The plan's `candidateCommit` allows a
later develop commit, so the new probe runs on the commit of the day.

## Limits

The owner decides as owner, not as an independent reviewer. `executionAuthorization` is false. No
run is authorized by this record: the new probe needs the owner's yes in chat and the terminal yes
line; a measured run needs a new probe with exit 0 and a further yes. No frozen record changed: the
run plan, the held-out set (`FROZEN_SHA256`), the harness `SKILL.md` and `agent_braid/lightning_hosts.py`
are not edited. A miss stays a negative result.
