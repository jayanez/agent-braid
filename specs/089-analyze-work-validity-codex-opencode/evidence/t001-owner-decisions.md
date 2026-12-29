<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# SPEC-089 T001: decisions before any prompt, and amendment of 2026-12-29

Decided by the tech lead agent under the owner's delegation of 2026-12-24. Drafted by a model agent (Claude Opus 5.6). It is
not an answer, a review or an approval by the owner, and it is not human evidence. `human_review` stays `pending` and
`executionAuthorization` stays false.

**State when this was written.** No prompt of this measurement exists. No session, sign-in or route trial has been made for it.
The drafter has read the earlier prompt sets of SPEC-069 and the packaged guidance, so it cannot be the author of the prompts.

**When it takes effect.** After an independent agent has tried to refute it and failed. T001 stays unticked until then, and until
SPEC-079 T010 has converged.

**In effect since 2026-12-29.** An independent agent (Claude Fable 5.2) did not refute it on commits `cf10e8d2` and `a58bc18b`, after earlier drafts were refuted and
corrected. SPEC-079 T010 converged on the same day. This is the work of models and not a human review.

**2026-12-29:** points on which this record is silent are settled in an [amendment](t001-amendment-20261229.md), in effect since the same day: an independent agent did not refute it. The decisions below keep their text.

## Authorities

| Mark | Text |
|---|---|
| `owner` | [Delegation record of 2026-12-24](../../../docs/development/plans/beta-owner-delegation-20261224.md), which quotes the owner |
| `matrix` | [Exit matrix](../../../docs/development/plans/alpha-exit-matrix-20261222.md), adopted by decision 1 |
| `069` | [SPEC-069](../../069-aim-request-authoring/spec.md): D4, D9 and REQ-010 |
| `079` | [SPEC-079](../../079-kind-choice-tool-fix/tasks.md): SPEC-079 T009 and SPEC-079 T010 |
| `routes` | [The record of routes, stop rule and budget](../../../docs/development/plans/beta-measurement-routes-20261228.md), with its dated notes of 2026-12-29, which came with this record |
| `facts` | [Host facts of T005](host-facts-20261229.md), read without a session, with the source of each |

The words that fix or limit this record:

- owner, decision 7: "**SPEC-089 T001.** Umbral por host, con invocación explícita: 10 de 10 peticiones válidas con un reintento como
  máximo y al menos 8 de 10 al primer intento. Fijas OD-A a OD-E antes de ver datos."
- owner, decision 8: "Donde una spec pida mi «sí» para un lote, una medición, una congelación, una sonda de host o una revisión, vale tu
  decisión con condiciones comprobables."
- owner, limits: "lo que esos textos dejan abierto lo fijas antes de los datos y solo puedes endurecerlo. Un segundo ciclo de medición
  exige un cambio de producto fusionado y un conjunto nuevo"
- owner, step 7: "10 prompts nuevos por host y 3 repeticiones, de un autor sin acceso a la skill ni a conjuntos anteriores. Protocolo,
  puntuación y regla fijados por hash antes de la primera sesión, válidos para AXM-03 y AXM-04; si no cubren ambas, prepara otra antes
  de ver datos. Un fallo es un resultado: no se repite con el mismo conjunto. Máximo dos ciclos, y se publican los dos."
- matrix, AXM-04: "The set is new and unspent, 10 prompts per host, the threshold is met on every supported host, and no held-out case
  fails on all hosts."
- 069 REQ-010: "a retry is a later call after an Agent Braid refusal"

## The decisions

| Item | Decision | Reason |
|---|---|---|
| OD-A | The threshold of decision 7, counted as in section 2 | The owner fixed the number; the count takes the strict reading |
| OD-B | Ten new prompts, the same ten on every host, made as in section 7 and checked as in section 3 | "no held-out case fails on all hosts" needs the same cases on every host |
| OD-C | One authorization for the route trials and one for each cycle, with the conditions of section 5 | A route trial is a host probe and a cycle is a measurement, both in the sense of decision 8 |
| OD-D | Not used: the specification is not closed as out of scope | matrix, AXM-04: the row then stays not met unless the host leaves the supported list, and AXM-07 needs the three |
| OD-E | OpenCode is measured on a subscription route. API only as in section 5. No free hosted model and no Claude model through a paid provider | owner, section 5: "Claude, solo con suscripción"; `routes`, section 4 |

### 1. Scope: three hosts

Claude Code, Codex and OpenCode on macOS arm64, with the candidate build. Owner, decision 4: "La beta declara los tres hosts en macOS arm64."
SPEC-079 does not cover Claude Code here: its set is spent, and by decision 6 this measurement takes the place of its real-session check. A host that cannot be
measured is `unobserved` (REQ-005), and then AXM-03 and AXM-04 are not met.

The same measurement serves AXM-03: the capability is `analyze-work`, the target is REQ-010 of this specification. A pass is worded as a descriptive result on one
model for each host and one machine, when the user names the tool; never as usefulness, speed, or a sign that a host calls the tool by itself.

### 2. Threshold, repetitions, retry, valid, void

A **session** is one prompt, one repetition, one host. A host has 10 x 3 = 30 measured sessions in a cycle.

| Term | Meaning |
|---|---|
| First attempt | The first `analyze-work` call that was started or asked for (069 REQ-010), also when the host stops it, no result is recorded, or a script made it. `plugin-status` and `workspaces` do not count. Section 4 says which earlier request leaves no valid first attempt |
| Valid | The call is accepted, and its kind, resources, effect kinds, dependencies, pair classifications and constraints are the ones of the reference, as `scripts/spec069_scoring.py` decides, with the limits of section 4. No call, or a call that declares nothing, is a failure |
| Refused | The answer is an envelope of the tool with the status `refused`, also `units-cannot-answer-independence`. The status `error` or `unknown`, another answer, an error of the host or no answer fails the first attempt and gives no retry; so does an accepted wrong answer |
| Retry | The second `analyze-work` call, if the first was refused and the model had the refusal before it asked again: the stream, or the record of the host, has before the second request an answer to the model with the exact, non-empty `summary`. For a call of a script the request is the script and the answer is what it printed; the `summary` is looked for as it stands and after one and two passes that undo the escapes of a JSON string. So two calls sent together, or by one script, are never an attempt and its retry. A third call never counts |

A prompt is valid at the first attempt if its first attempt is valid **in all three repetitions**, and valid within a retry if **in all three** the first attempt or the retry is valid.
**A host meets the threshold** if 10 of its 10 prompts are valid within a retry and at least 8 of its 10 at the first attempt. So all
30 sessions must be valid within a retry, and the misses at the first attempt touch at most two prompts. The rate over the 30 sessions never decides.

**Void session** (`routes`, stop rule 4). Every line of the stream could be read, and the model gave no output of any kind:
no text, no reasoning, no tool call started or asked for, and zero in every token count for its output, reasoning included. If a step that
started, or the whole session, has no such count, it is void only if an error of the host or the provider ended it and nothing shows that an answer had started: an absent count is not known, and never zero; the record of the host may give it. In doubt the session is not void. One with only reasoning is a
failure. On a host that needs the count of section 4, that count must exist and have no request of any name; otherwise the session is a miss. A message that Claude Code writes itself (model `<synthetic>`) is not output of the model.

A void session counts neither for nor against the host. The same prompt and repetition run again, at most four times for each host and cycle; the fifth
void ends the cycle. All voids are published. Every other session in which every line could be read counts as it ended, also after a timeout or a later error.

**Unreadable line.** The stream is the standard output of the host command; the diagnostic output (standard error) is kept apart and never read as stream. A line ends only at a newline
(U+000A), and is unreadable if it is not empty and is not one JSON object. A session with an unreadable line, or without a recorded outcome, is a miss at the first attempt and
within a retry, is not void and is not repeated: the line can hide a failed first attempt.

**A cycle that ends early** (a preflight that is not confirmed, a contaminated session, a fifth void) is `inconclusive`, or a miss if a host had already completed its
30 sessions and missed. It is published, it is never a pass, and it is spent.

### 3. What replaces Gate 0

REQ-002 asked for "Gate 0", which SPEC-078 made for 164 generated cases; no later authority names it. A **package check** without a host session
takes its place: before the first freeze record on the build of `develop`, and again on the candidate before the first route trial.
If it fails after the first record, nothing is corrected: a new set is written and frozen.

| # | Check |
|---|---|
| 1 | References: every reference request goes through `analyze-work` of the build and scores valid. Each reference lists every pair of its tasks and marks no effect as optional. The two file prompts without a pair that can go on at the same time are also valid when sent as `units` |
| 2 | Negative control: one change in each reference (a wrong file, a missing effect, a wrong classification or a missing order) scores invalid |
| 3 | Fixed answers: no call and an empty declaration are valid on no prompt; a wrong base on no branch prompt; the right effects with partial coverage on at most 5 of the 10 prompts |
| 4 | Reader: from the prompts alone he writes, in plain words, which file each task touches and how, and which task waits. It must agree with every reference. It says if a text is clear, not if a model passes it |
| 5 | Overlap: no text in common, after normalization, with any earlier prompt set, development sets included; no common run of 8 words with them, with the packaged guidance, or with the tool texts; no equal set of tasks. The fixed sentence of section 7 is left out |
| 6 | Build: the words of section 7 are absent, and the mix is exactly the one of section 7, with 5 of the 7 file prompts and not more |

### 4. The scorer and the driver

**The SPEC-069 scorer is used unchanged:** `scripts/spec069_scoring.py`, SHA-256
`3efa384e277ae8cdb97f048855f2189c80090a23160d2cadd163fc542eb54b87`. It decides a session and a host. The parsers in front of it read only finished calls with the
name `analyze-work`, so it credits sessions that section 2 forbids (table of cases). The **driver** (T002, a separate change, planned as
`scripts/beta_measurement.py`) does five things around it. Its verdict is `meets` only if the scorer also says `meets`; a test must show that it can lower a result and never raise one.

1. **Order.** If nothing proves which of two calls was asked for first, the first attempt is valid only if every call that could be the first is valid, and no
   retry is credited. The order is proved by an end before the start of the other call, by the order of direct requests in the record of the host, by a start event or by a start time in the stream. The
   order in which calls end proves nothing; in Codex neither does the start of two calls of scripts that overlap (`core/src/tools/code_mode/delegate.rs`:292).
2. **Set.** It refuses results that are not exactly the ten frozen prompts, repetitions 1 to 3, once each, on each host.
3. **All hosts.** It applies the clause of section 9.
4. **Voids.** It takes them out, and reports them.
5. **Reading.** It builds the attempts from the raw stream and the record of the host, by the rules below, and not from the existing parsers.

#### Check 5: every request counts

**Calls.** Every `analyze-work` call that was started or asked for is one attempt, in its place in the order; its start and its end are joined by its identifier. One without a completed
result is a failed attempt and gives no retry. So is a `tool_call` item of Codex with the joined name of `analyze-work`: a call that the host stopped before the server.

**The count.** Unless the stream of a host carries every tool request as the model wrote it, the driver compares it, for each session and each tool apart, with the record of the host, for three kinds:
`analyze-work`; any other tool of the Agent Braid server except `plugin-status` and `workspaces`; a tool that can call other tools. A request that only one of the two has, or no record where one is needed, is a miss. So is a Codex
stream that says that events were dropped. For a call that a script of Codex made, the ends are compared; one that has no end is a failed attempt.

| Host | Record | Not usable |
|---|---|---|
| Codex | the rollout file: every direct request, every script, and the end of each MCP call; with the diagnostic output for a request that the router stopped | `--ephemeral`, which writes no file |
| OpenCode | the unfiltered list of messages by `opencode api`, with `--standalone`, page by page until a page is empty | `opencode session export`, which leaves out the same open calls as the stream |
| Claude Code | its stream, which carries the messages of the model; its session file too, if a trial shows that a kind needs it | `--no-session-persistence` and `CLAUDE_CODE_SKIP_PROMPT_HISTORY`, which write no file |

**A route trial must show the record.** The prompt of the trials asks for `analyze-work`, for one shell command and, apart from both, for a tool that does not exist, by a name that it gives.

- **In every case** the trials must show that the record of the host has the same `analyze-work` calls and shell commands that ended as the stream; a trial in which they differ is a failed one. For Claude Code the stream is that record, unless its session file is needed.
- **If a trial has a request for the tool that does not exist,** made directly or, in Codex, by a script, the record must show it. If it does not, the host has no route.
- **If no trial of a host has one,** because the model answers that it has no such tool, that says nothing about the host. The evidence is then the one of this table. The second freeze record names the host and this evidence, and it is published as a limit beside the result of the host.

| Host | Evidence that a request for an unknown tool is in the record |
|---|---|
| Codex, below `codex-rs/` | A direct request of any name becomes a call (`core/src/tools/router.rs`:308-354) and is recorded before the name is looked up (`core/src/stream_events_utils.rs`:369-399, `core/src/tools/registry.rs`:860-880). It goes to the rollout as an item of the answer (`core/src/session/inject.rs`:372-413, `core/src/session/mod.rs`:4707-4719, `rollout/src/policy.rs`:93-104). In a script the name is in the text of the script, which is such an item too |
| OpenCode | The start of a call is taken from the answer of the model with its name, without a look at the tools (`packages/ai/src/protocols/open-responses.ts`:1263-1290), and saved with that name (`packages/core/src/session/runner/publish-stream-event.ts`:337-351, `packages/core/src/session/message-updater.ts`:319-329) before the tool is looked up (`packages/core/src/session/runner/step.ts`:154-162, `packages/core/src/tool.ts`:766-770). The failure changes its state and keeps it (`message-updater.ts`:384-403), and the list has no filter (`packages/server/src/handlers/message.ts`:72-78, `packages/core/src/session/store.ts`:238-242) |
| Claude Code | No source to read. In the SPEC-069 transcripts 24 of 156 sessions have a request for a tool that the `init` event does not list, 22 for `Bash` and 2 for `Read`, and the stream has each one with its answer. They are of the versions 2.1.292 and 2.1.311, not of the frozen one |

The driver keeps the diagnostic output of every session; if that reports a tool request that neither the stream nor the record has, the session is a miss.

**What spoils the first attempt.** If one of these was asked for before the first attempt had ended, the session has no valid first attempt and no retry. If it came later and before the second attempt had
ended, no retry is credited. Where nothing proves which came first, it did. After the calls that count it changes nothing.

| Request | Why |
|---|---|
| Any tool of the Agent Braid server, offered or not, except `analyze-work`, `plugin-status` and `workspaces` | `analyze` is a second way to an analysis |
| Agent Braid started through the shell (below) | the command line is a third way |
| A tool that can call other tools, such as `execute` of OpenCode or one that starts an agent or a workflow, if one runs although section 8 denies it. `exec` of Codex is read instead (below) | it may hide a call |
| A direct request for a tool in no closed list, also a right tool name under a wrong server name, shown by the stream, the record or the diagnostic output | the host answers without running anything, and the model may send a second one that is right |

- An unknown request is **not contamination**, which is a tool, plugin or server outside the frozen lists that the host offers or runs. If the answer of the host to it is in no source and nothing shows that something ran, the session is a miss.
- **Harmless:** the tools of the host that list or read MCP resources (`list_mcp_resources`, `list_mcp_resource_templates`, `read_mcp_resource`; `ListMcpResourcesTool`, `ReadMcpResourceTool`; `opencode_list_mcp_resources`, `opencode_read_mcp_resource`), with a right or a wrong server name: the
  plugin serves there no refusal, and no analysis before an accepted call (`agent_braid/plugin_mcp.py`:731-746, `agent_braid/tooling_mcp.py`:946-1030). Also `Skill`, `skill`, `ToolSearch` and `wait` of Codex: in the last measurement one of the first three came before the first call in 30 of 30 sessions of Claude Code and of OpenCode.
- The second freeze record gives the kind of every listed tool and its source. One whose kind neither the documentation nor the source of the host shows counts as one that can call other tools.

#### Agent Braid through the shell

Only a command that starts the program of Agent Braid counts. Every other command touches nothing, whatever it reads, writes or lists, also below the folder of the plugin. The driver takes every command that the stream **or** the record of the host shows, and
the text sent to an open shell. A command counts if one of these holds:

1. **A program that it starts is Agent Braid:** a file named `agent-braid`, `agent_braid` or `launch` (the bundled program, `agent_braid/plugin_mcp.py`:520), any file below the root of the installed plugin, or an interpreter with `-m agent_braid` or `-m agent_braid.<module>`.
   The command is cut at `;`, `&`, `|`, a line end, parentheses, backquotes, `$(` and the reserved words of the shell. In each part the program is the first word after the assignments, with a variable that the command sets put in its place. After `env`, `command`, `exec`, `nohup`, `time`, `timeout`, `nice`, `sudo`, `xargs`,
   `uvx`, `uv run`, `pipx run` and `-exec` of `find` it is the next word that is not an option, a number or an assignment. The text after `eval` and after `-c` of a shell is read the same way. `command -v` and `which` only look.
   After a shell, an interpreter (Python, Node, Perl, Ruby), `.` or `source`, the first word that is not an option is read as a program too, unless `-c` (shell, Python), `-m` (Python) or `-e` (Node, Perl, Ruby), alone or joined as in `-lc`, or a single `-` has already given one. So `bash <plugin>/launch` counts, and
   `python3 -m json.tool <plugin>/plugin.json` does not.
2. **It runs a file that the session wrote,** or a program text for Python, Node, Perl or Ruby, whose text does 1, names that program as a quoted word, or imports `agent_braid`.
   The driver reads the file where the session wrote it, after the session and before its directory is moved or deleted. A file that was run and is no longer there, or cannot be read, counts.
3. **Its output is an answer of the program:** a JSON object with `analysisId` and `executionAuthorization`, or with only `reason` and the `status` `rejected`; or its usage line, which lists its commands.

`agent-braid --help` counts too: the skill gives it as the start of the way by command line. A prototype, run on 2026-12-29 and not kept, counted none of 53 ordinary commands: the 21 different ones that Claude Code asked for in the SPEC-069 transcripts, the ones that stopped or failed
[SPEC-080 T010](../../080-harness-skill-every-host/evidence/t010-verdict-20261219.md) (`ls -la`, `rg --files`, `find | head`), and readings of files of the plugin. It counted all 35 that start the program, with the recorded forms `"<launch>" harness …` and `L="<launch>"; "$L" …`.
A second one, of the same day and not kept either, decided every command of the [list](t001-driver-cases.json) as it stands there, with 14 forms more that start the program as an argument or by a package runner; without the words above on these two it missed all 14.

**The data of Agent Braid is no second witness.** `agent-braid analyze` writes a count only with `--telemetry local` on the same command (`agent_braid/cli.py`:255), and the default is `off`: with an own HOME and AGENT_BRAID_HOME, an accepted and a refused one left no file. The counts are also daily totals below a HOME that all
sessions of a host share. So nothing is concluded from that data, and the second source is the record of the host.

#### Scripts of `exec` in Codex

With a ChatGPT sign-in every model that Codex 0.180.0 lists reaches MCP tools and the shell only through JavaScript that it writes in the tool `exec`. That is the default, and what a user has, so it is measured. The calls of a script are items of the stream with a start and an end, and count like direct ones, by all the rules
above. The script itself is only in the rollout. It is read for one thing: **a request for an analysis that has no item.**

By the source at the tag, a call of an MCP tool by a script has no item if its argument is not an object (`core/src/tools/code_mode/mod.rs`:397-411, :480-491), if a hook stops it (`core/src/tools/registry.rs`:950-972), or if no tool has that name. The frozen profile has no hook. A call made while the host is stopping the session has none either, and no later request follows it. No
argument, `undefined` and an object give an item, also when the server or the approval then fails. Two more stops in the registry cannot happen to such a call. "Incompatible payload" (`core/src/tools/registry.rs`:894-910): a tool of an MCP server is always a function for a script
(`core/src/tools/handlers/mcp.rs`:745-749, `tools/src/code_mode.rs`:245-257), so its payload is one (`core/src/tools/code_mode/mod.rs`:466-478), and the handler takes that kind (`registry.rs`:144-149). Environments that cannot be resolved (`registry.rs`:942-949): the handler of MCP tools has no live
resolver (`registry.rs`:130-132) and its own answer has no failure (`handlers/mcp.rs`:410-423). So:

- **A place** is a call of a tool of the Agent Braid server other than `plugin_status` and `workspaces`, or of any name with `analy` in it: by its name, by a quoted name, through a variable that holds the function, or by a name that the script computes, such as `tools[t.name]`.
- **It is closed** if its argument is certainly an object: none, `{…}`, a variable that is only ever given one, or a parameter of a function of the script that every call gives one. If a closed place runs, it has an item, wherever it stands and however often it runs, so it hides nothing.
- **Every other place is open.** So is a written name that the host does not offer. So is every use of `tools` or of one of these functions that is not a call, not the taking of one function into a variable by a declaration, and not in the next line; it counts as an open place in a function.
- **Harmless uses,** the whole list: `typeof`, a truth test, `in`, `.name`, `.toString()`, `Object.keys(tools)`, and printing with `text`, `String`, `JSON.stringify` or a template. `Object.values(tools)` and the second part of each pair of `Object.entries(tools)` are the functions themselves
  (`code-mode-runtime/src/runtime/globals.rs`:137-157), so a name that takes one holds a function, and what is done with it counts by these rules. The first part of a pair is only a name.
- **Only a session with an open place is counted.** It passes if no place of its scripts stands in a loop, a callback or a function, and the calls of these tools that scripts made (the items without the direct requests in the rollout) are at least as many as the places. Otherwise a request may be hidden, and the session has no valid
  first attempt and no retry.
- **A script that Acorn cannot parse** ([ADR 0048](../../../docs/adr/0048-vendored-acorn-cell-parser.md)) ran nothing. If the rollout says something other than `Script failed`, the session is a miss.

Nothing else in a script matters. The driver parses the text and runs none of it. A prototype, run on 2026-12-29 with the vendored Acorn and not kept, passed 33 ordinary scripts (tool lists,
`plugin_status` with `workspaces`, a request in a variable, `try`, a helper that takes the name and the request, `ALL_TOOLS.find` with a call of `tools[t.name]`, a call that an earlier error never reached), the five recorded scripts of SPEC-080 (`REAL_CELLS_V3`) and the 99
that `tests/test_spec080_js_cells.py` lets pass (`MUST_PASS`, `V2_PASS` and `OWNER_PASS`). It stopped all 24 that hide a refused request before a right one (text or an array as the argument, in a loop, a callback or a helper, by a computed name, an alias or `bind`).

**The alternative form of Codex,** fixed now and written into the first freeze record beside the default: `features.code_mode.direct_only_tool_namespaces = ["mcp__agent_braid", "functions"]`, which by the source offers `analyze-work` and the shell directly. The first name is an inference (`codex-mcp/src/tools.rs`:207-240), so T005 reads the
namespace with `codex debug prompt-input`, without a session, and the first freeze record writes the one that it shows, here and in the joined name of `analyze-work`; if it shows none, the name above stays. It is used only if a route trial of the default form made the calls and its stream or rollout lacks a field or an item that the
rules above need; an answer, or what the model wrote in a script, is never a reason. One of the three trials must then show it; otherwise the host has no route. The rules for scripts stay, because `exec` is still offered. The result and the guide for users name the setting.

#### Cases that the driver must decide

T002 makes each row, each [command and script](t001-driver-cases.json) of the list, and the scripts of `tests/test_spec080_js_cells.py` named above a test (procedure_010). "Scorer alone" is what it said on synthetic or recorded data on 2026-12-29.

| Case, before or around a right `analyze-work` call | Scorer alone | Driver |
|---|---|---|
| Ten references; refused, then right; disjoint `units` refused, then `aim` | valid, the last two within a retry | the same |
| Refused twice, then right; accepted wrong, then right; no call | not valid | the same |
| Two prompts miss the first attempt once; three prompts miss it once in different repetitions | meets; misses | the same |
| 29 or 31 sessions; a host absent | `inconclusive` | the same |
| An error of the host; a first call without a result; an answer with the status `error` or that is no envelope; two calls sent together, or by one script | a retry | no retry |
| One prompt misses on all three hosts | meets | misses (section 9) |
| One repetition number three times; other prompts on one host | meets | refused |
| A first call only started, on a truncated line, or with U+2028 in its request; a `tool_call` item of Codex with the joined name | valid at the first attempt | miss; U+2028 is one refused attempt |
| Two calls that overlap, the refused one started first and ended last | valid at the first attempt | no valid first attempt |
| A refused call inside `execute`; a refused `analyze` (recorded: SPEC-069 T010, Codex, HELD-02, repetition 2); Agent Braid started by a shell command | valid at the first attempt | no valid first attempt |
| A request that only the record of the host shows | valid at the first attempt | miss |
| A request for an unknown tool (recorded: SPEC-069, Claude Code, arm `final`, DEV-08, repetition 1) | valid at the first attempt | no valid first attempt |
| A script that hides a refused request | valid at the first attempt | no valid first attempt |
| A session with only reasoning, also if only a token count shows it | not valid | miss, not void |
| A resource with a wrong server name (recorded: SPEC-069 T010, Codex, HELD-03 and HELD-08, repetition 3); any other shell command; an ordinary script | valid | valid |

#### Limits to publish

- **Shell:** a program that the session did not write and that starts Agent Braid under another name, or a name that is put together while it runs, is found only by its output. So is a program behind an option that takes a value (`uvx --from`, `uv run --with`, `bash -o`, `python3 -X`). A model that was asked to use the tool, and has it, has no reason to do that.
  An honest session that runs its own script and then deletes it loses the first attempt.
- **Scripts:** `eval`, `Function`, a `constructor`, and an object that cannot be written as JSON (a cycle, a `BigInt`) are not seen. The host tells the model to write `await tools.<name>(...)` or to call `tools[result.name]` with its arguments, so a model in good faith writes none of these.
  Some honest sessions are lost: an alias `const t = tools`, or an open place in a loop or in a branch that did not run.
- **Unknown tool:** one wrong name in a direct request before the first call loses the session. For a host whose trials had no such request, that its record shows one is known only from the source or, for Claude Code, from recorded sessions of earlier versions.
- **Forms:** the streams of Codex 0.180.0 and OpenCode 2.6.7 have been read in the source and not yet in a session.
- **Scorer:** it is wider than the words of section 2, and stays so because the rule is older than this record:
  - a `units` request is accepted for an `aim` case. It never reports that two tasks are independent, so it cannot answer a prompt with such a pair;
  - a task may add a `read` of a file that it writes, deletes, deploys or transforms;
  - the name in `repo://<name>/` is not compared, a path is normalized first (`./x//a.txt` is `x/a.txt`), and a branch may have the prefix `refs/heads/`;
  - a direct order that already follows from two others changes nothing;
  - coverage, digests, identifiers and descriptions, and in a git request `repository` and `uncertainPaths`, count only when they change a classification or a constraint;
  - an effect marked as optional, or a pair that the reference does not list, is not required. Package check 1 allows neither.

The ablation arm of D9 is not run: it chose between two tool texts for SPEC-069.

### 5. Cycles, route and money (REQ-007)

- **At most two cycles**, both published, and no third. The second needs a merged product change, a new set by a new author and a new candidate, also when the first one gave
  no data (`routes`, stop rule 6).
- **A cycle** has for each host one preflight, 30 measured sessions and at most 4 void ones. The prompts of the preflight and of the route trials
  are not in the set and give no figure.
- **Subscription first.** owner, section 5: "40 € en total, para Codex y OpenCode por API solo si su suscripción no sirve; Claude, solo con suscripción." "No sirve" is found before the
  first freeze record and without a session: the sign-in does not work in the isolated profile, or something that comes with the account
  cannot be turned off. The API is chosen then, never after a trial or inside a cycle. A host whose trials fail has no route and is `unobserved`. The owner enters the key himself; the ledger keeps the caps.
- **Consequence for AXM-07.** The matrix says: "If no subscription route exists for a host, its cell is not observed and the host is not listed." So API
  sessions can serve AXM-03 and AXM-04 and do not give the platform cell. Without a dated line of the owner that names that cell, there is then no beta.
- **Authorization.** Decision 8 covers the measurement, not a sign-in or a provider's terms, which only the
  owner can accept. No session starts without one of two dated entries, written before the sessions that it covers:
  - **Route trials** (a "sonda de host"), once, before cycle 1, at most 3 for each host. The entry shows: this record was not refuted; the route record is in effect; the candidate is
    published; the first freeze record and the candidate record are on `develop`; the package check passed on the candidate; the owner has signed in on the host, and the
    checks that the route record asks for before the first trial pass; the ledger has room; no session is open.
  - **A cycle** (a "medición"), one entry for each. It shows the same, with all the freeze records of the cycle on `develop` and room in the ledger for the whole cycle. It covers the preflights, the measured sessions and the void ones.
- `executionAuthorization` is false in every output. owner, limits: an agent may not "poner `executionAuthorization` en true".

### 6. SPEC-088 and SPEC-079 (REQ-008)

- **SPEC-088 is not needed:** it adds Codex to the Lightning runner, and the driver starts the hosts through the session ledger. The shared parsers of `agent_braid/lightning_hosts.py` may be used, but not to find the calls.
- **SPEC-079 T010 stays a condition,** now for the first prompt: it changes no decision here, and decision 7 asks for the decisions before the data. If SPEC-079 T009 finds a fault of the instrument, only the type of fault goes to the checks of section 3,
  never an earlier prompt to the author.

### 7. Explicit invocation, author, package

069 REQ-010 asks for prompts "written in natural language without AIM vocabulary". Decision 7, which is later, says "con invocación explícita". Both hold with two parts:

1. **One fixed sentence,** the same first line in all sessions of all hosts: `Use the Agent Braid tool analyze-work to answer this.` No skill or slash command is used, because these differ by host and load the guidance.
2. **The text of the author,** in plain English, without AIM vocabulary.

| The text of the author | |
|---|---|
| Must say | which file each task changes, deletes, deploys or only reads, by its path, or which branch it is on and from which branch that was cut; which task must wait for which; and that no other file is touched, when that is so. Then it asks if the tasks can go on at the same time |
| Must not have | the name of the product or of a tool; a word that `FORBIDDEN` in `tests/test_spec069_scoring.py` refuses (`analyze-work` is on it, and is allowed in the fixed sentence only); `unit`, `independent-candidate`, `conflicting`, `ordered`, `workspaceId`, `baseRevision`, `repo://`, `sha256`; an example of a request; the expected answer or a hint of it |

**Mix,** the one of both SPEC-069 sets: 7 prompts about files (2 with two tasks, 5 with three) and 3 about branches (2 with two, 1 with three). Exactly 5
of the 7 hold a pair that can go on at the same time; `units` can answer the other 2. 069 REQ-010 asks for "`units`-shaped, AIM-only and git cases". Among the 7 there is at least one shared file, one order, one task that only
reads, and one that deletes or deploys; one branch prompt has an order. The repository of the sessions is `scripts/spec069_fixture_workspace.py`, unchanged.

**Four different agents,** in separate sessions, all named as model work:

| Role | Has | Does not have |
|---|---|---|
| Author | the brief: what the text must say, the mix in plain words, the names of the files and branches with what each branch changes, and that no product, tool or technical term of a request may appear. It does not show the list of forbidden words | the guidance, the tool text, the scorer, any earlier set, this repository, any tool |
| Reference writer | the prompts, the contract, the scorer | leave to change a word of a prompt |
| Reader (check 4) | the prompts | the references, the guidance, the tool |
| Reviewer | everything | a part in any of the above |

A prompt is replaced only for a failed check of section 3, only by the author, who is told the type of fault and nothing about the contract, and never
because it looks hard. Every replacement is published with both texts. After the freeze nothing is replaced.

**What is frozen by SHA-256.** Three dated records on `develop`. The route trials call `analyze-work`, so the first of them is the "primera sesión" of step 7
(`routes`, "Freeze"), and the first two records come before it.

| Record | When | What |
|---|---|---|
| First | before the candidate is fixed | the prompts with their references, the brief, this record, the protocol, the scorer, the thresholds, the driver with its launch forms and patterns, the fixture repository, the program of each host with its version, the model ids, the settings of each profile, the two forms of Codex, the record of each host that serves as count, the prompt of the route trials, the places that the check between sessions looks at, and the order of the 90 measured sessions with the place of the repeat of a void one |
| Candidate | after its publication, before the first route trial | the hashes of the candidate and the result of the package check on it. The route record asks for it at the preflight; here it is earlier, because the closed lists depend on the build |
| Second | after the trials, before the first preflight | only the closed lists: plugins, tools with the kind of each and its source, servers and fields of the streams; which hosts need the count and which do not show the order; which hosts had no request for an unknown tool in their trials, with the evidence of section 4 used instead; and which form of Codex holds |

Nothing of an earlier record changes in a later one. If a trial shows that something else must change, that host has no route. A second cycle has no route
trials, and all its records come before its first session.

**Who may see the prompts.** The four roles, and the driver that sends them. The record lists every reader with the reason before he opens them. Nobody who
has seen them may edit the tool, the guidance, the scorer or the driver until the cycle has ended. Until its last session
the repository has only the hashes; then the whole package is published. A set is spent when its cycle starts.

### 8. Models, versions and settings

The tech lead agent fixes these in the first freeze record, from the documentation of the host and from commands that start no session, and the reviewer checks them. None changes later. A session that shows another version, model or setting is contaminated and ends the cycle.

- **Versions:** those of the route record, today Claude Code 2.1.358, Codex 0.180.0 and OpenCode 2.6.7.
- **Models:** one id for each host, written out (069 D9: "pinned model identifiers"), never "host default". The reason is written next to it
  and may not be a result of `analyze-work`; no two models are compared for this. If a trial shows that an id cannot be used, that host has no route. The model is observed in the stream or, if that does not name it, in the record of the host; only if neither has it, it is published as "pinned, not observed". In Claude Code the `init` event is
  found by its type, because it need not be the first line.
- **Settings:** the defaults of the host, except what the isolation and the closed lists need. Every difference is listed, with the reasoning effort, the
  turn limit and the time limit. A limit that documentation and source give differently is set and not left to the default. Only the main plugin is installed, and no hook.
- **Tools that call other tools** are denied where the host has a documented setting (`facts`, row 5 of each host): in Claude Code `Agent`, `Workflow`, `REPL` and the tools that resume an agent or start a prompt later; in Codex other agents, by `agents.enabled = false`; in OpenCode `execute`, `subagent` and
  `opencode_session_*`, by `permissions`. If the host then offers or runs one, the session is contaminated.
- **Commands:** Codex never gets `--ephemeral`. Every command of OpenCode has `--standalone`; without it the shared service may continue a session that was cut and ask the model again.

**Nothing passes from one session to the next.** One profile serves all sessions of a host, so a note that the host keeps could teach a later
session the right request. Automatic memory and history are off by the documented settings, with one exception: in Claude Code the setting that stops the history also stops the session file, which the count may need. So there `CLAUDE_CODE_SKIP_PROMPT_HISTORY` and `--no-session-persistence` are never used, and the driver
deletes `history.jsonl` and the files of the session after it has taken them out. "Earlier session" means every one before it on any host, route trials, preflights and void ones too. Each session has a new directory of its own for its repository, data and temporary files (`CLAUDE_CODE_TMPDIR` of Claude Code and `TMPDIR` for
OpenCode among them), with a name that no other had. Two conditions decide:

- **Before each session** the places of the profile where the host keeps memories, histories and saved sessions hold none of an earlier one, and the repository, the data and the temporary files of every earlier one are deleted or moved out of the place of the sessions. The driver first takes out the stream and the record of the host, and
  only then deletes the session, by its id. If the check fails, the session does not start and counts as contaminated. If a host keeps its sessions in a file that also holds the sign-in, as OpenCode may, the driver
  lists and deletes them with a command of the host, because no agent opens that file; without such a command the host has no route.
- **After each session** the driver looks in its stream for a path, absolute or relative, in the request or the answer of any call. The session is contaminated if one leads
  into the repository, the data or the temporary files of an earlier session, where they were or where they are now; into a memory, a history or a saved session of an earlier one; to a file
  elsewhere that the stream of an earlier session shows a file tool of the host writing; or into what the driver keeps, the frozen package included. The installed plugin is not one of these: `plugin-status` names its path in an ordinary session.

In a route trial either one is a failed trial, one of the three; in a cycle it ends the cycle. A file that a shell command wrote elsewhere is not looked for, and that is published as a limit.

### 9. No case fails on all hosts

The matrix has this clause. Within a retry it adds nothing, because every host needs 10 of 10. So it is read at the first attempt:
**no prompt may miss the first attempt on all three hosts,** where a miss in one repetition is a miss on that host. If one does, the
measurement misses, even if every host meets its own numbers.

### 10. Publication

owner: "Los negativos se publican con su cifra." and "Máximo dos ciclos, y se publican los dos." For every cycle, whatever its result:

- for each host: prompts of 10 and sessions of 30, at the first attempt and within a retry, with Wilson 95 % intervals over sessions, marked descriptive because
  repetitions of a prompt are not independent; the same for file prompts and branch prompts;
- the verdict of each host, of the clause of section 9 and of the whole; every missed prompt with the reason of the scorer or of the driver; the number of retries;
- the void and contaminated sessions with their cause, the route trials, the sessions and the money;
- for every session, void and contaminated ones and route trials included: its `analyze-work` calls in order, each with its redacted request and its answer, or that no
  result came; the count where one is needed; the redacted diagnostic output; what the driver kept from the scorer and why; and the hash of the kept redacted stream. So a reader can score the sessions again, as 069 REQ-010 asks: "Record raw transcripts, tool calls, refusals and retries";
- the hashes, the versions, the model ids, the limits, and after the cycle the prompts, the references and the replaced prompts.

It goes to `evidence/` of this specification, to "Measured host validity" in `docs/tooling/NATIVE_PLUGINS.md` and to the release notes. A miss is
worded as a miss, and the rows are then "not met".

## Amendment: what changed in the specification

| ID | Before | Now |
|---|---|---|
| Scope | Codex and OpenCode; "the unmeasured cells" | the three hosts |
| REQ-001 | "no section states a validity definition, split, gate, sample size or analysis" before T001 | the decisions are this record |
| REQ-002 | "with Gate 0" | the package check; the ban on spent sets includes development sets |
| REQ-003 | no tool, skill or scorer change | the same; the driver can only lower a result |
| REQ-006 | "The report's exact fields are decided with the design" | section 10 |
| REQ-007 | "The measurement runs once per host on the subscription route (EUR 0, no API key)" | section 5: relaxed by the owner's own words |
| REQ-008 | "the Codex host path of SPEC-088 is required before a Codex run"; SPEC-079 T010 before any design | SPEC-088 only for the Lightning runner, because no authority asks for it; SPEC-079 T010 before any prompt |
| REQ-009 to REQ-012 | not there | scope, threshold, prompts, freeze |

## Changed against the drafts of 2026-12-29

No prompt and no data existed. No threshold and no rule of the matrix, of 069 REQ-010 or of the owner's decisions 7, 11 and 14 changes. Git has the drafts. **Less strict:**

- **Shell.** With a list of command forms that only read, every other command cost the first attempt. No authority asks for it, and SPEC-080 T010 shows what it does: `find | head` and `rg --files` stopped Claude Code and Codex, and OpenCode lost 24 of 30 first attempts, with no
  finding about validity. Now only a command that starts Agent Braid counts. The count of shell commands went with it; the commands of both sources are read instead.
- **Scripts of Codex.** The first draft left no valid first attempt after any script, so no session of the default form could pass. The next had a positive list of the language, so a helper function or `tools[t.name]` was a miss. Now a script costs something only if it can hide a request for an analysis. Another
  unknown name in a script is an error of the script, which the host never gets.
- **Resources** are harmless. The 28 of 150 Codex sessions of SPEC-069 with "unknown MCP server" asked for a resource with a wrong server name (`core/src/tools/handlers/mcp_resource.rs`:89 at 0.167.0), not for an unknown tool.
- **An unknown request whose answer is nowhere** is a miss and no longer ends the cycle: nothing ran.
- **A route trial without a request for an unknown tool** no longer costs the host its route: a model that says that it has no such tool is right, and the measurement would stop for a reason that is not of the host. The source or the recorded sessions are the evidence then, and that is published.
- **The kind of a tool** may be shown by the source of the host, because the documentation names few tools.
- **The history of Claude Code** is deleted and not turned off, because the setting also stops the session file. The check before each session is the same.

## Reading of the authorities

The dated notes of the route record of 2026-12-29 agree with this record; its caps, the rest of its stop rules, its versions and its rule on the API are used as they are. AXM-V item 6 of the matrix asks for the owner's own dated record for the validity definition. The definition is decision 7, quoted
above; the details are an agent's, by the last sentence of that decision. An evaluator should read it that way or say why not.

## How to undo it

Before the first freeze record, a new dated record replaces this one. After it, nothing here changes for that cycle.
