# SPEC-080: T010 third probe outcome and the repairs for a fourth probe (2026-12-18)

The third T010 probe (owner-run, commit `b722c27f`) measured two instrument defects and one genuine routing result.
This record names the three causes, the repairs made offline, and what the offline checks showed. It authorizes no
run and no execution (`executionAuthorization` false). The run plan (`t010-run-plan.json`), the held-out set,
`SKILL.md`, the earlier records, the SPEC-065 hash inputs, `scripts/spec069_native_runs.py` and
`agent_braid/lightning_hosts.py` are not edited. The probe lab directory (private, outside the repository) holds the
redacted transcripts; this record cites it by role only.

## Third probe, per host

| Host | Outcome | Cause | Class |
| --- | --- | --- | --- |
| Claude Code | First attempt answered without loading the skill; the retry was valid | A genuine routing result of the skill, not an instrument defect | Result; no change |
| Codex | Refused before any session: the driver's default binary (the build bundled in ChatGPT.app, `0.179.0-alpha.5.1`) is not the verified `0.170.0` | Operational: the default binary is not the pinned one | Instrument; repaired |
| OpenCode (2.6.3, Claude Agent provider) | Scored outside-allowlist | The model loaded the `harness` skill, which says to read `plugin-status` for `bundledCli`; the default-deny policy also denied the Agent Braid MCP tools, so the model searched for the launcher with `cd <plugin cache dir> && ls` and OpenCode refused with `Permission denied: external_directory` | Instrument; repaired |

## Repairs

1. **OpenCode policy** (`write_opencode_policy`, every OpenCode route): after the default deny `"*": "deny"`, exactly two MCP
   tools are allowed by name, `agent-braid_plugin-status` and `agent-braid_workspaces` (`OPENCODE_NEUTRAL_TOOLS`). They are
   already scored neutral. No `external_directory` rule was added: it proved unnecessary (below), and `external_directory`
   stays `deny`.
2. **Codex binary**: the owner command passes `--codex-bin "$(command -v codex)"` (the Codex on PATH is `0.170.0`). The driver
   now runs the chosen binary with `--version` in the dry run (no session, no model, no spend), prints
   `codex binary: <path> (version: <v>)` to stderr before the yes line, reports `codex` in the dry-run JSON, and refuses with
   `codex-version-unverified` for any other version. The runner takes the binary from `--codex-bin` in the owner's arguments
   (and from PATH in `check`) and gives it to the dry run. The binary path is kept out of the evidence report.
3. **Claude Code**: unchanged.

## Offline verification (OpenCode 2.6.3 CLI, isolated HOME and XDG, local fake Anthropic Messages endpoint, dummy token, plugin built and installed as the driver installs it; no real host, no model, no spend)

- MCP tool permission names are `<server>_<tool>`: `agent-braid_plugin-status` and `agent-braid_workspaces`; the model is offered
  them as `mcp__opencode__agent-braid_plugin-status` and so on. The same names appear in the JSON stream, so `NEUTRAL_TOOLS`
  needed no change. With the plugin installed, a wildcard allow `agent-braid_*` offered exactly these two MCP tools; no other
  Agent Braid tool was offered in this build.
- With the new policy the model is offered `plugin-status`, `workspaces`, `shell` and `skill` and nothing else.
- A replayed `plugin-status` tool use completed and returned `bundledCli`, the real launcher path inside the isolated npm
  cache, outside the workspace. A replayed `workspaces` use completed.
- A replayed shell call `"<launcher>" harness capabilities` with that real path was allowed by the bash pattern and ran
  (output: the command list). `external_directory` did not block it, because OpenCode applies that check to path arguments of
  commands such as `cd` and `ls`, not to the launcher word.
- `cd <plugin dir> && ls` is still refused with `Permission denied: external_directory` (the observed probe error is
  reproduced); `ls <plugin dir>` and `cat <plugin dir>/launch` are refused by the shell rule. A replayed
  `agent-braid_analyze-work` is not offered.
- All fake servers and OpenCode processes started for this check were stopped; the owner's OpenCode service and configuration were
  not touched.

## Owner decision

Chat 2026-12-18, option "Fix, verify offline, 4th probe (Recomendado)" with the default model profile: repair the instrument,
verify offline, and authorize ONE fourth probe. That probe still needs the owner's yes in chat and the terminal yes line of
`scripts/spec080_t010_run.sh probe`. T010 stays unticked.

## Limits

- `executionAuthorization` is false; this record authorizes no run.
- The OpenCode checks replayed scripted model turns against a fake endpoint; whether the real model calls `plugin-status`
  and then the launcher is the probe's question.
- The Codex preflight checks the version string only; the pin is the verified `0.170.0` and nothing else.
- Claude Code's first-attempt routing miss is a result of the skill and counts as such in the measurement.
