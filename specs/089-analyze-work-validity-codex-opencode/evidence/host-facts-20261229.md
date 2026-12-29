<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# SPEC-089 T005: host facts that can be known without a session

Read on 2026-12-29 by an agent, not by the owner. It is not human evidence, and it decides nothing: T005 fixes the settings.
**No session, sign-in or prompt was made.** Codex and OpenCode were started only for `--version` and `--help`, with an empty profile. No
program of Claude Code was started.

**Main result.**

1. **Codex:** with a ChatGPT sign-in, every model that the documentation offers and the catalogue of 0.180.0 lists puts MCP tools inside a script tool,
   `exec`. With the defaults, `analyze-work` can then be reached only through a tool that calls other tools, so by T001 (section 4, check 5) no session
   would have a valid first attempt. One documented setting should list the server directly. It has not been tried.
2. **OpenCode:** the stream never shows a call that was only started. `opencode session export` does not list it either when
   its step never ended. The unfiltered list of messages of `opencode api` should. `execute` has a documented setting that turns it off.
3. **Claude Code:** the stream shows the start of a call as a message of its own. No command of the host prints the saved record.

## Marks and sources

- **[D]** documented on an official page. **[S]** read in the source of that version. **[N]** not known. **Inference** marks a conclusion that no source states.
- A documentation page has no version. It was read on 2026-12-29 and may describe another version. So `page:line` is a line of the Markdown form of the page
  (its address with `.md`) with the hash in the last table. Several pages name the version that a feature needs.
- A path with a line is a file of the public repository at the tag:

| Host | Repository and tag | What can be read |
|---|---|---|
| Claude Code 2.1.358 | `anthropics/claude-code`, `v2.1.358` | Only `CHANGELOG.md` was read there. The program was not looked for in it, so **nothing below about its behaviour is [S]**, except what the changelog says |
| Codex 0.180.0 | `openai/codex`, `rust-v0.180.0`; paths below `codex-rs/` | The program |
| OpenCode 2.6.7 | `anomalyco/opencode`, `v2.6.7` | The program and its documentation; `docs/` below is `services/site/src/docs/content/`, so these pages do belong to the version |

Reading the source does not show that the published executable was built from it, nor what the server of a provider changes for an account.

## Claude Code 2.1.358

Pages below `code.claude.com/docs/en/`.

| # | Question | Fact | Source |
|---|---|---|---|
| 1 | Start of a call | An `assistant` message with a `tool_use` block. One message for each block. It comes before the command runs; the result comes later in a `user` message. The same form for MCP tools, `Bash`, `Agent`, `Skill` and `Workflow`: **[D]** for the general form, inference for each tool | [D] `agent-sdk/agent-loop`:45, :68 |
| 1 | Join | `tool_use.id` with `tool_result.tool_use_id`; `parent_tool_use_id` is `null` in the main conversation and names the starting call for a call of a subagent. By default the `tool_use` and `tool_result` blocks of subagents are in the stream | [D] `headless`:268-275 |
| 1 | Start time | **None that can prove an order.** An `assistant` message may have `timestamp`, the end of its generation, and the page says not to order messages by it. The documented `user` type has none. The order of the lines is what remains | [D] `agent-sdk/typescript`:1821, :1833-1852 |
| 1 | Long calls | A `tool_progress` message every 30 s in the main conversation. An MCP call that runs past two minutes moves to the background, so its answer may come apart from the call (inference); `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS=0` turns that off | [D] `agent-sdk/typescript`:5972; `mcp`:507-516 |
| 1 | Refused by permission | A `system` message `permission_denied` with `tool_use_id`, "best-effort"; the final `result` has `permission_denials`, "the authoritative record" | [D] `headless`:403; `agent-sdk/typescript`:2386 |
| 2 | Record of the session | `<config directory>/projects/<project>/<session id>.jsonl`: messages, tool uses and results. Subagents have files of their own below `<session id>/subagents/`. **The format is internal and changes between versions** | [D] `sessions`:297-299; `claude-directory`:318-320 |
| 2 | Command that reads it | None found. `/export` writes text for a person and works inside a session; `claude -p --resume` starts a session. The documented access is the path of the file | [D] `sessions`:278-291 |
| 2 | As independent count | A candidate, by reading the file. That a call stopped before the server is in it is inference: the `tool_use` block belongs to the message of the model. It is not needed for a kind of call whose start a trial shows. `--no-session-persistence` removes it | [N] until a trial |
| 3 | Token counts | `result.usage` and `result.modelUsage`, in the success and in the error form. In an `assistant` message `output_tokens` is only a placeholder, so **a session without a `result` has no usable output count** | [D] `agent-sdk/typescript`:1926-2005; `agent-sdk/cost-tracking`:325-329 |
| 3 | Reasoning | Thinking blocks in `assistant` messages; `system` messages `thinking_tokens` with estimates; the final number is `usage.output_tokens_details.thinking_tokens`, which reads 0 when the provider reports none. So 0 does not prove that there was no reasoning | [D] `agent-sdk/typescript`:5645-5649, :6139-6152 |
| 4 | Automatic memory | On by default. Off with `autoMemoryEnabled: false` or `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`. Place: `projects/<project>/memory/` | [D] `settings-reference`:2544-2554; `env-vars`:255; `memory`:540 |
| 4 | History and saved sessions | `history.jsonl` and the files of row 2. `CLAUDE_CODE_SKIP_PROMPT_HISTORY=1` writes neither; `--no-session-persistence` writes no session file, but "some session files" stay. If `-p` writes `history.jsonl` by default: [N] | [D] `claude-directory`:402, :419-426; `env-vars`:447; `cli-reference`:124 |
| 4 | Delete | `claude purge <path> --yes` deletes sessions, memory, `tasks/`, `debug/`, `file-history/`, the matching lines of the history and the entry of the project in `.claude.json`, for one project; `--dry-run` lists them; `--all` does it for every project. It leaves `shell-snapshots/`, `backups/` and all of the temporary directory of the next row. Whether it needs a sign-in: [N] | [D] `claude-directory`:431-490 |
| 4 | **Temporary directory, outside the profile** | On macOS `/private/tmp/claude-<uid>/`, one for all sessions of the user of the computer, also with another HOME (inference). It has the scratchpad of each session, which the model may write and read without asking, and the pasted images. `claude purge` does not touch it. A session has a scratchpad with a claude.ai sign-in, unless `enableArtifact` is `false`. `CLAUDE_CODE_TMPDIR` moves the directory, so each session can have its own | [D] `claude-directory`:376-394, :438; `env-vars`:465; `settings-reference`:5286-5300 |
| 5 | Code Mode, tool `REPL` | A script that calls other tools. Experimental, **off by default**; the page says only in an interactive terminal, but the changelog has corrections for it "in the Agent SDK and `claude -p`". `CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=0` keeps it off | [D] `code-mode`:21, :64, :158; `CHANGELOG.md`:2300, :2303 |
| 5 | Tools that start an agent | `Agent`; `Workflow` (off: `disableWorkflows: true` or `CLAUDE_CODE_DISABLE_WORKFLOWS=1`); `Skill`, when the skill runs in a subagent; `SendMessage`, which can resume one. Those that start a prompt later: `CronCreate`, `ScheduleWakeup`, `RemoteTrigger`. `Monitor` runs a shell command | [D] `tools-reference`:27-85; `workflows`:503-507 |
| 5 | Turn one off | A deny rule with the bare name, or `--disallowedTools "Agent"`, takes the tool out of what the model sees. `ToolSearch` only loads tools | [D] `cli-reference`:99; `tools-reference`:81 |
| 6 | Model ids | `claude-fable-5-2`, `claude-opus-5-6`, `claude-sonnet-5-6`, `claude-haiku-5-5`. `opus`, `sonnet`, `haiku`, `fable` are aliases that change with time. What the account may use: [N] | [D] [models overview](https://platform.claude.com/docs/en/about-claude/models/overview):33; `model-config`:76 |
| 6 | Model in the stream | `system`/`init` has `model`; every `assistant` message has `message.model`; `result.modelUsage` has one entry for each model | [D] `agent-sdk/typescript`:1802, :1960-1964, :2197-2217 |
| 6 | Another model may answer | When a safety classifier flags a request, the turn runs again on another model, with a `system` message `model_refusal_fallback`. `switchModelsOnFlag: false` stops that; with `-p` the flagged request then ends the turn as an error or a refusal, and the driver has to score such a session | [D] `agent-sdk/typescript`:1775; `model-config`:657, :706, :716; `settings-reference`:810 |
| 7 | Effort | `--effort`; `CLAUDE_CODE_EFFORT_LEVEL` wins over it. Default `medium` for the four ids above. The `init` message that a program reads does not show it | [D] `model-config`:764-781; `cli-reference`:100; `agent-sdk/typescript`:2243 |
| 7 | Turn limit | `--max-turns`; no limit by default | [D] `cli-reference`:118 |
| 7 | Time limit | None for a session was found. `Bash` 2 minutes, at most 10; start of an MCP server 30 s; an MCP call about 28 hours, or 30 minutes without a sign of life on stdio; 10 minutes for the headers of an API answer; 10 retries; 10 minutes for background work after the last turn | [D] `env-vars`:192, :194, :196, :366, :376, :408, :552-553 |

## Codex 0.180.0

Pages below `learn.chatgpt.com/docs/`. `jsonl.rs` is `exec/src/event_processor_with_jsonl_output.rs`; `reference` is `config-file/config-reference`.

| # | Question | Fact | Source |
|---|---|---|---|
| 1 | Start of an MCP call | `item.started` with `item.type` `mcp_tool_call`, `server`, `tool`, `arguments`, `status` `in_progress` | [S] `exec/src/exec_events.rs`:129-131, :324-338; [D] only that the item type exists, `non-interactive-mode`:84 |
| 1 | Start of a shell command | `item.started` with `item.type` `command_execution` and `command` | [D] `non-interactive-mode`:91; [S] `exec/src/exec_events.rs`:123-125 |
| 1 | Start of the script tool | `item.started` with `item.type` `tool_call` and `tool` `exec`, before the calls inside it. **It never has the script or its output.** The MCP and shell calls inside it are items of their own | [S] `exec/src/exec_events.rs`:132-135; `jsonl.rs`:390-404, :449-459 |
| 1 | Other calls | A call without a form of its own is shown when it ends. If it never ended, it is an `item.started` at the end of the turn, so **its place is not its start** | [S] `jsonl.rs`:736-744 |
| 1 | Join | `item.id` (`item_N`) in the start and the end | [S] `jsonl.rs`:136-138, :485-515 |
| 1 | Start time | **No event has a time.** Only the order of the lines | [S] `exec/src/exec_events.rs` (no such field) |
| 1 | Call stopped before the server | In three cases it is still an `mcp_tool_call`, with `status` `failed` and an error: a failed preparation, a policy error or a refused approval | [S] `core/src/mcp_tool_call.rs`:236-287, :357-369 |
| 1 | **Call stopped earlier** | A call whose arguments are not valid JSON, or that a `PreToolUse` hook blocks, has **no `mcp_tool_call`**. A direct one is only a `tool_call` as in the row "Other calls": the name in `tool`, no arguments, no status, no error. That name is the namespace and the tool joined without a separator, with `_` for `-`; for the plugin it should be `mcp__agent_braidanalyze_work` (inference). Inside `exec` nothing shows it. **So the driver must count a `tool_call` with that name as an attempt**, and compare with the `function_call` items of the record | [S] `core/src/mcp_tool_call.rs`:192-201; `core/src/tools/registry.rs`:950-972; `jsonl.rs`:392-416, :462-472; `protocol/src/tool_name.rs`:54-62; `codex-mcp/src/tools.rs`:215-225 |
| 1 | Start of another agent | `collab_tool_call` with `spawn_agent`, start and end written together. **The calls of that agent are not in the stream:** events of another thread are left out | [S] `jsonl.rs`:537-570; `exec/src/lib.rs`:2278-2286 |
| 1 | Lost events | The stream may drop events. Then an item of the type `error` says "event stream lagged; dropped N events". A second comment says that item events may be dropped under load and are taken from the saved record at the end | [S] `exec/src/lib.rs`:1851-1855, :2240-2242, :2325-2326 |
| 2 | Record of the session | `CODEX_HOME/sessions/YYYY/MM/DD/rollout-<time>-<thread id>.jsonl` | [S] `rollout/src/recorder.rs`:1869-1876 |
| 2 | What it holds | Every call that the model asked for, as an item of the answer (`function_call`, `custom_tool_call` with the script of `exec`, `local_shell_call`), also when it was stopped before the server; and the end of each item. **It does not hold the start of an item**, so a call made inside `exec` that never ended is only in the text of the script | [S] `rollout/src/policy.rs`:94-114, :220-221, :244, :282-309; `exec/src/lib.rs`:1921 |
| 2 | Command that reads it | None found in the help. `codex exec resume` starts a session. The file is apart from the sign-in, which is `auth.json` | Help of 0.180.0; [D] `config-file/config-advanced`:91-98 |
| 2 | As independent count | A candidate, by reading the file. For a direct call it should be complete (inference). For calls inside `exec` it is not. **`--ephemeral` removes it** | [D] `non-interactive-mode`:33; [N] until a trial |
| 3 | Token counts | `turn.completed.usage`: `input_tokens`, `cached_input_tokens`, `cache_write_input_tokens`, `output_tokens`, `reasoning_output_tokens`, for the turn. **`turn.failed` has no counts, and an interrupted turn has no event of its end.** The record keeps counts too | [S] `exec/src/exec_events.rs`:50-74; `jsonl.rs`:777-802; `rollout/src/policy.rs`:57; [D] `non-interactive-mode`:93 |
| 3 | Reasoning | An item `reasoning`, only if a summary has text. The summary is `none` by default for all listed models, so normally only `reasoning_output_tokens` shows it. `model_reasoning_summary` changes that | [S] `jsonl.rs`:172-181; `models-manager/models.json`; [D] `reference`:1354 |
| 4 | Automatic memory | **Off by default.** `features.memories`; `memories.use_memories`, `memories.generate_memories`. Place: `CODEX_HOME/memories_v2/`, or `memories/` if it exists | [D] `customization/memories`, "Local memory storage" and "Configure local memories"; [S] `features/src/lib.rs`:1743-1748 |
| 4 | History | `CODEX_HOME/history.jsonl`; off with `[history] persistence = "none"`. In the source `exec` has no call that writes it | [D] `config-file/config-advanced`:1043-1050; [S] `message-history/src/lib.rs`:50, :102-114 |
| 4 | Saved sessions | `--ephemeral` saves none. `codex delete <id> --force` deletes one, with the id from `thread.started`. No command that lists them was found. There is also a SQLite state database, in `CODEX_HOME` by default; what of a session stays there after `delete`: [N] | [D] `non-interactive-mode`:33; `developer-commands`:185-200; `reference`:346 |
| 5 | **Script tool `exec` (Code Mode)** | The catalogue gives each model a mode, and that mode wins over the features `code_mode` and `code_mode_only`, which are off by default. **All listed models have `code_mode_only`, except `gpt-5.5`.** In that mode MCP tools and the shell are not offered directly; only a script in `exec` reaches them | [S] `core/src/tools/mod.rs`:82-104; `core/src/tools/spec_plan.rs`:1152-1175; `models-manager/models.json` |
| 5 | `gpt-5.5` | Retired on 2026-10-14 for a ChatGPT sign-in; it stays with an API key | [D] `models`:513-517, :554-556 |
| 5 | Setting that turns `exec` off | None found for a model with that mode | [S] `core/src/tools/mod.rs`:82-92 |
| 5 | **Setting that lists a server directly** | `features.code_mode.direct_only_tool_namespaces`: "Tool namespaces code mode can use only through direct tool calls." In the source such a tool is offered directly and leaves `exec`. The name of the plugin's server should be `mcp__agent_braid`: the prefix `mcp__` and the name with `_` for `-` (inference). `code_mode_only_strict_3p_tools` must stay off, as by default | [D] `reference`:546-549; [S] `core/src/tools/spec_plan.rs`:299-306, :401-443, :815-836; `codex-mcp/src/tools.rs`:307-313; `codex-mcp/src/mcp/mod.rs`:663-678 |
| 5 | The same for one server | `mcp_servers.<id>.omit_tools_from`. The settings of a server that comes from a plugin do not have this key, and refuse unknown ones | [D] `reference`:778-780; [S] `config/src/types.rs`:1318-1353 |
| 5 | Shell | With only the plugin's namespace in the list, it stays inside `exec`. **The same setting also accepts `functions`, the namespace of every tool that has none, and the shell tool, `exec_command`, has none.** So by the source `direct_only_tool_namespaces = ["mcp__agent_braid", "functions"]` should offer the shell directly too, with the other tools without a namespace. A test at the tag shows this for `update_plan`; for `exec_command` it is inference. `exec` itself is still offered | [S] `protocol/src/tool_name.rs`:7, :39-44; `core/src/tools/spec_plan.rs`:792-836; `core/src/tools/handlers/unified_exec/exec_command.rs`:164-165; `core/src/tools/spec_plan_tests.rs`:3087-3104 |
| 5 | Other agents | On by default. `agents.enabled = false` or `--no-subagents` turns them off, also for a model of the catalogue, unless `features.multi_agent_v2` is turned on | [D] `reference`:825-827; [S] `core/src/config/mod.rs`:1905-1941; `utils/cli/src/conversation_flag.rs`:26 |
| 6 | Model ids | Listed in the catalogue: `gpt-6.3-astra`, `gpt-6.2-sol`, `gpt-6.2-astra`, `gpt-6-astra`, `gpt-6.1-sol`, `gpt-6.1-terra`, `gpt-6-sol`, `gpt-6-luna`, `gpt-5.6-sol`, `gpt-5.6-terra`, `gpt-5.6-luna`, `gpt-5.5`. The page says that `gpt-5.6-sol` and `gpt-5.6-terra` are switched to others since 2026-12-23. What the account may use: [N] | [S] `models-manager/models.json`; [D] `models`:499-507 |
| 6 | Model in the stream | **Not named.** Only a change is shown, as an item `error` "model rerouted: A -> B". The record names the model and the effort of each turn | [S] `exec/src/exec_events.rs`; `jsonl.rs`:699-711; `protocol/src/protocol.rs`:3819-3854 |
| 7 | Effort | `model_reasoning_effort`, `--effort`. Default in the catalogue: `medium` for `gpt-6-sol`, `gpt-6-luna`, `gpt-5.6-terra`, `gpt-5.6-luna` and `gpt-5.5`; `low` for the others in the list. `ultra` delegates to other agents | [D] `reference`:1342, `models`, "Know when to use Max or Ultra"; [S] `models-manager/models.json` |
| 7 | Turn and time limit | None for a session was found in the help or the reference. An MCP call: **60 s in the reference, 300 s in the source.** Start of a server: 30 s. `features.goals`, on by default, may continue a session by itself when a goal is set | [D] `reference`:748-751, :990; [S] `codex-mcp/src/rmcp_client.rs`:127-128 |

## OpenCode 2.6.7

`run.ts` is `packages/cli/src/run/noninteractive.ts`. The commands below need `--standalone`, or they may use or start the shared service.

| # | Question | Fact | Source |
|---|---|---|---|
| 1 | Start of a call | **No event, for any tool.** The start is only kept in memory; `tool_use` is written when the call succeeds or fails. A call that is still open at the end is left out. This holds for MCP tools, `shell`, `execute` and `subagent` | [S] `run.ts`:560-576, :589-626, :639-640 |
| 1 | Fields | Each line has `type`, `timestamp`, `sessionID`. `part.id` is the id of the call, `part.tool` its name, `part.state.status` `completed` or `error` | [S] `run.ts`:396-398, :465-474 |
| 1 | Start time | `part.state.time.start`, in milliseconds: when the model began to write the request. If the event was missed and the line comes from the saved record, it is when the call ran. So the order of finished calls can be read, and the driver must not mix the two meanings | [S] `run.ts`:453, :563-566, :608 |
| 1 | Calls inside `execute` | The metadata of the `execute` call has `toolCalls` with `tool`, `status` and `input` | [S] `packages/core/src/codemode/tool.ts`:57-72 |
| 1 | Calls of another agent | Not in the stream: events of another session are left out | [S] `run.ts`:181 |
| 2 | Record of the session | The database `opencode.db` in the data directory. A call is saved from the start of its request, with the states `streaming`, `running`, `completed` and `error` and the times `created`, `ran` and `completed` | [D] `docs/troubleshooting.mdx`:302-308; [S] `packages/core/src/session/message-updater.ts`:319-362, :384-400; `packages/schema/src/session-message.ts`:137-187 |
| 2 | Command that reads it | `opencode session export <id>` prints `{info, messages}` as JSON. **It leaves out every message of the model without `time.completed`**, so a step that never ended (the server was killed, for example) is missing with all its calls, also those that were only started. The stream leaves the same calls out. The id is `sessionID` of the stream | [D] `docs/cli/commands.mdx`:141-145; [S] `packages/core/src/session/transfer.ts`:70, :228-229, and the test "exports only settled projected messages", `packages/core/test/session-create.test.ts`:1412-1448 |
| 2 | Command that reads it without that filter | `opencode api GET '/api/session/<id>/message?order=asc' --standalone`. It gives 50 messages at a time, at most 200 with `limit`; the next page is in `cursor.next`, and `order` may not be sent with a cursor. The operation id in the source is `session.message.list`, not the name `session.messages` of the endpoint. No agent has to open the database | [S] `packages/protocol/src/groups/message.ts`:23-42, :102-117; `packages/server/src/handlers/message.ts`:12, :36-68; `packages/cli/src/commands/handlers/api.ts`:70-79; help of 2.6.7 |
| 2 | **A session that was cut may continue by itself** | The background service resumes at its start every session whose turn was not closed, which asks the model again. A private server (`--standalone`) does not. So no command may run without `--standalone` in the profile | [S] `packages/server/src/process.ts`:201-202, :368-378; `packages/core/src/session/execution/restart.ts`:87-115; `packages/cli/src/server-process.ts`:70, :153-162; `packages/cli/src/services/standalone.ts`:17-19 |
| 2 | As independent count | The candidate is the unfiltered list, not the export: by the states of the row "Record of the session" it should have calls that only started and calls that the host refused (inference). The export is enough only for steps that ended. A `step_start` without a `step_finish` in the stream is a sign of a step that did not end well; a step that failed may give the same sign. A session of another agent needs a list of its own | [S] `run.ts`:524-538, :663; [N] until a trial |
| 3 | Token counts | `step_finish.part.tokens`: `input`, `output`, `reasoning`, `cache.read`, `cache.write`, for each step. **A step that failed may have no counts** | [S] `run.ts`:534-538, :663-669; `message-updater.ts`:288-304 |
| 3 | Reasoning | Lines `reasoning` only with `--thinking`. Without it only `tokens.reasoning` shows it | [S] `run.ts`:420 |
| 4 | Automatic memory | The feature `home_memory` (notes, and a daily session that reads earlier ones) and the search over sessions, `sqlite_fts`, are **off in a release** and on only by `experimental` or `OPENCODE_FLAGS` | [S] `packages/schema/src/config/flag.ts`:32-41; `packages/core/src/flag/resolve.ts`:18-66; `packages/core/src/plugin/home-memory.ts`:74-90 |
| 4 | Saved sessions | No setting that turns them off was found; `--archived` still saves. `opencode session delete <id>` deletes a session and its children. **`opencode session list --format json` shows only the top-level sessions of the current project**, at most 100 without `--max-count`. `opencode api session.list` has no project filter by itself, so it may show all (inference) | [D] `docs/cli/commands.mdx`:77, :126-139, :516; [S] `packages/cli/src/commands/handlers/session/list.ts`:15-31 |
| 4 | Places | `opencode` below `XDG_DATA_HOME`, `XDG_CACHE_HOME`, `XDG_CONFIG_HOME` and `XDG_STATE_HOME`, **and below the temporary directory of the system**. `opencode debug paths` shows them. File snapshots are on by default: `"snapshots": false`. Large outputs stay 7 days in the data directory | [S] `packages/util/src/global-roots.ts`; `packages/core/src/tool-output.ts`:16; [D] `docs/cli/index.mdx`:72-89, `docs/snapshots.mdx`:89-112 |
| 5 | **Turn `execute` off** | Documented: deny the action `execute` with the resource `*`: `{"permissions":[{"action":"execute","resource":"*","effect":"deny"}]}`. The tools that it reached are then offered directly; "Deny those tools too if the agent should not have them" | [D] `docs/tools.mdx`:240-243, `docs/permissions.mdx`:127; [S] `packages/core/src/tool.ts`:620-645 |
| 5 | What appears then | Among others the tools of `opencode.session`, which can write to or start other sessions. They need their own deny. The full list: [N] | [S] `packages/core/src/tool/plugin/cross-session.ts`:86-149 |
| 5 | **Can a script call an MCP tool** | Yes by default. **Not one of a server with `codemode: false`**, which the Agent Braid plugin sets: it is offered directly and is not in the inventory of the script, which gets "Unknown tool" | [D] `docs/mcp-servers.mdx`:120, :424; [S] `packages/core/src/tool.ts`:634-662, `packages/codemode/src/codemode/tool-runtime.ts`:585-586; here `integrations/agent-braid/plugin/opencode/index.js`:44 |
| 5 | Another agent | The tool `subagent`; deny the action `subagent` with `*`. The page says a depth of one, the schema "Defaults to 2" | [D] `docs/tools.mdx`:210-226; [S] `packages/schema/src/config/experimental.ts`:68-70 |
| 6 | Model ids | `provider/model#variant`; the example of the page is `openai/gpt-6.1-sol#high`. `opencode models` lists those of the profile. Which ones a ChatGPT sign-in gives: [N]. Without a usable `model` it takes "the newest available supported model" | [D] `docs/models.mdx`:52-53, :83-91 |
| 6 | Model in the stream | **Not named.** Only the text form prints it. `session export` has it in each message of the model | [S] `run.ts`:528-532; `session-message.ts`:230 |
| 7 | Effort | The variant. `model` in the configuration does not keep one, so it goes in `--model` or in an agent. The default without a variant: [N] | [D] `docs/models.mdx`:57, :83-91 |
| 7 | Turn limit | `steps` of an agent; no limit by default. On the last step the tools are taken away | [D] `docs/agents.mdx`:288-296; [S] `packages/core/src/session/runner/llm.ts`:347 |
| 7 | Time limit | None for a session was found. `shell` two minutes; MCP: start 30 s, list 30 s, call 12 hours. **A request to the model waits at most 2 s for a server that is starting**, and not at all for one with cached tools; then it goes out without the tools of that server. Without `--auto` a question for permission is refused by itself | [D] `docs/tools.mdx`:116-117, `docs/mcp-servers.mdx`:306-338; [S] `run.ts`:102-118 |

## What a route trial must still show

1. The real form of each stream: a start and an end for `analyze-work` and for a shell command, and the fields that join them.
2. **Codex:** with `direct_only_tool_namespaces`, `analyze-work` is offered directly, and its exact namespace. With `functions` in the list, a shell command is a `command_execution` of its own and not a call
   inside `exec`. How often the model still starts `exec` first.
3. **OpenCode:** with `execute` denied, `execute` is absent, and which tools are offered instead. `analyze-work` is already offered in the first request of a new profile.
4. The independent count: the file of Claude Code (if a kind needs it), the rollout file of Codex and the unfiltered list of OpenCode have the same calls as the stream. A call that the
   host refuses must be one of them; a normal trial may not have one. For OpenCode also a session that is cut while a call runs: the list has the call, although the stream and the export do not. For Codex also
   a call with arguments that are not valid JSON.
5. The ids that the account accepts, the model that the record of each host names, and the default effort of OpenCode. No re-route and no change of model.
6. What each host leaves in its profile after a session, and that the deletion command removes it: also the state database of Codex and the temporary directories of Claude Code and OpenCode.
7. That the settings hold after the sign-in, because an account can bring its own catalogue and features.

Parts of 2, 3, 5 and 7 may be seen after the sign-in without a session, with `codex debug models`, `codex debug prompt-input` and `opencode models`. None of the three was run, so if they show the list of tools is not known.

## Facts that contradict a rule, or that a rule does not foresee

"T001" is [the decision record](t001-owner-decisions.md); "routes" is [the route record](../../../docs/development/plans/beta-measurement-routes-20261228.md).

1. **T001, section 4, check 5, and section 8, "the defaults of the host", for Codex.** With the defaults and a ChatGPT sign-in, `analyze-work` can only be called inside `exec`. By the rule
   "Calls inside another tool" no session then has a valid first attempt, so Codex would miss without regard to the tool. T001 foresees this only for OpenCode. The setting of row 5 is a difference
   from the defaults, and it must be decided before the first freeze record. An API key with `gpt-5.5` avoids `exec`, but T001 allows the API only if the subscription does not
   serve, and then there is no AXM-07 cell.
2. **The same rule, for the shell of Codex.** If the setting names only the plugin's namespace, a shell command still goes through `exec`. A session that reads a file before `analyze-work` then has no valid
   first attempt, even if the command is on the list of programs that only read, because the stream does not have the script. On the other two hosts such a command is allowed. By the source, `functions` in the
   same list avoids this for a model that calls the shell directly. `exec` is still offered, so a model that starts it first still has no valid first attempt. T005 has to decide on both namespaces.
3. **T001, section 8, for `execute`.** It has a documented setting, so by that rule it is off. "Whether a script can reach it in 2.6.7 is not known" is answered for the plugin
   as installed: by the source it cannot. Turning it off offers other tools directly, which the closed list must have or deny.
4. **T001, section 4, check 5, for a hidden call.** OpenCode hides all four kinds, so it needs the count for each. `session export` cannot be that count: for a step that never ended it and the stream leave out the same calls, so they would agree. In Codex a call that never ended inside `exec` has no complete
   count, only the text of the script. A Codex stream that says that events were dropped is not foreseen: it should count as a difference.
5. **T001, section 2, void sessions.** The rule reads token counts. A failed or interrupted turn of Codex, a failed step of OpenCode and a session of Claude Code without `result` may have
   none in the stream. The driver must treat an absent count as "not known", never as zero.
6. **T001, section 8, "Nothing passes from one session to the next".** The temporary directories of Claude Code and OpenCode are not in the isolated HOME, so the first freeze record has to name them too. In Codex and Claude Code the option that saves no session also removes the only count of the host. So the
   driver keeps the record outside first and then deletes the session. For OpenCode `session list` cannot prove that no session is left, because it shows one project: the driver has
   to delete by id, and `opencode api session.list` is the candidate for the check.
7. **T001, section 8, and routes, row 3 of "In the session".** Codex and OpenCode do not name the model in the stream, as foreseen. But the record of each host does, so "pinned, not observed" may
   be too weak: the source of the observation can be the record.
8. **Routes, "first event" for Claude Code.** `system`/`init` is the first event only if no hook of the type `SessionStart` or `Setup` runs and no plugin is synchronized at the start ([D] `headless`:315-318).
   The driver should look for the `init` event, not for the first line.
9. **Documentation against source.** Codex: 60 s or 300 s for an MCP call. OpenCode: depth one or two for agents. The first freeze record should set the value, not trust a default.

## Pages read

SHA-256 of the Markdown form on 2026-12-29.

| Page | SHA-256 |
|---|---|
| Claude Code, `headless` | `e36e38bc9748e55ad0131226c14cfd7533f3a7b163d4c294479e12605c00c12e` |
| Claude Code, `cli-reference` | `24ce5ce301fa2fa60aff9244d6ace7e6641375289a2c2a9a164441bf8d47e6c7` |
| Claude Code, `agent-sdk/agent-loop` | `a1e9f27f363543e326c4027d92a84ea2ad8b23a7e60e276826ad26ccd8048a6d` |
| Claude Code, `agent-sdk/typescript` | `4a304c9ea7f46709cd60b684e7ba72f62acce30c02f584f56f38f9dbe6e3bce2` |
| Claude Code, `agent-sdk/cost-tracking` | `0afb3ca19e393328c2b08e5c1d9ff967ac156ac05b1e61aefeb4c793caf9b8a2` |
| Claude Code, `sessions` | `18ebb4fcaa0c6577e5534f99b8ae4a73668970b1d7d505656c30322d0a5c87a4` |
| Claude Code, `claude-directory` | `6f36498782131a3c41cba5b32ba1111f63a29d07f3dac47bb962bf6451a17a9b` |
| Claude Code, `settings-reference` | `004163a3213075be9f8140c1526a6145fde6de78d563873ad78846dee8637cbf` |
| Claude Code, `env-vars` | `0c1b0b0c43fa267d9df51f4c1f6ca9d2564f1aff063d41355f746f14fc0753b6` |
| Claude Code, `memory` | `3447c3cbd3c8f3f806ded6bc92bd8ea57ce4daecba19084ad80f2418d2a57afa` |
| Claude Code, `tools-reference` | `88c5261f651512b7ae8398b4188f3a9a13164a9bf90dea9341fc406bce8c564a` |
| Claude Code, `workflows` | `3fb0d1273491b36fe009c7c92abcb7b0e374a655fac741ca342f30af4a4fb58d` |
| Claude Code, `code-mode` | `68e697884be60602c040d0d30e7ff9778c0fa937a794412cdc020ade54329401` |
| Claude Code, `model-config` | `06cfd22aca201e4fc700dc32caab7b03f6bac8ccbc5e7a000e3eb8fed3c0edff` |
| Claude Code, `mcp` | `95dbeca5a2f3b37af532be13275ad69159753462ec8816812b57a38de85507c4` |
| Claude, models overview | `1eb4d520c2aee253ca3a435bf01e12d55302697659980238385c2e110e6e439b` |
| Codex, `non-interactive-mode` | `abd065b7e93ac739c6f84d51ff0744a760ea5aadcf50c06d459a3800e20d1877` |
| Codex, `config-file/config-reference` | `6e8b5d16eb14126367ddc6d05fafe2f0fb847db126cdadc01a98919b19791856` |
| Codex, `config-file/config-advanced` | `7f4abf67bc5b773edf243df9e9db57788e29b81db54834e51e341989b0fb9c09` |
| Codex, `developer-commands` | `e9af7c7d98fadd72c90f659020d5fdbe71ce71090a0977ed674b67cba29d1128` |
| Codex, `customization/memories` | `73820ba98ba892c1ea1085a9436f842eed36637594ed14921c73dcf5e3adce8e` |
| Codex, `models` | `56d3b7ae1dac1e8545cc143a48ccb1422c38939953afd160f6adec44e0e81aab` |
