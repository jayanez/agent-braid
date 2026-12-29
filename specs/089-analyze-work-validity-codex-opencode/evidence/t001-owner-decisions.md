<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# SPEC-089 T001: decisions before any prompt, and amendment of 2026-12-29

Decided by the tech lead agent under the owner's delegation of 2026-12-24. Drafted by a model agent (Claude Opus 5.6). It is
not an answer, a review or an approval by the owner, and it is not human evidence. `human_review` stays `pending` and
`executionAuthorization` stays false.

**State when this was written.** No prompt of this measurement exists. No session, sign-in or route trial has been made for it.
The drafter has read the earlier prompt sets of SPEC-069 and the packaged guidance, so it cannot be the author of the prompts.
The record was changed on the same day, still before any prompt, to agree with the [host facts](host-facts-20261229.md) of T005. The last section but two lists
each change, and says which ones make an earlier draft less strict.

**When it takes effect.** After an independent agent has tried to refute it and failed. T001 stays unticked until then, and until
SPEC-079 T010 has converged.

## Authorities

| Mark | Text |
|---|---|
| `owner` | [Delegation record of 2026-12-24](../../../docs/development/plans/beta-owner-delegation-20261224.md), which quotes the owner |
| `matrix` | [Exit matrix](../../../docs/development/plans/alpha-exit-matrix-20261222.md), adopted by decision 1 |
| `069` | [SPEC-069](../../069-aim-request-authoring/spec.md): D4, D9 and REQ-010 |
| `079` | [SPEC-079](../../079-kind-choice-tool-fix/tasks.md): SPEC-079 T009 and SPEC-079 T010 |
| `routes` | [The record of routes, stop rule and budget](../../../docs/development/plans/beta-measurement-routes-20261228.md), on `develop` at `3adc60d1`, with the dated notes of 2026-12-29 below its stop rules, which came with this record |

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

## The decisions

| Item | Decision | Reason |
|---|---|---|
| OD-A | The threshold of decision 7, counted as in section 2 | The owner fixed the number; the count takes the strict reading |
| OD-B | Ten new prompts, the same ten on every host, made as in section 7 and checked as in section 3 | "no held-out case fails on all hosts" needs the same cases on every host |
| OD-C | One authorization for the route trials and one for each cycle, under decision 8, with the conditions of section 5 | A route trial is a host probe and a cycle is a measurement, both in the sense of decision 8 |
| OD-D | Not used: the specification is not closed as out of scope | matrix, AXM-04: the row then stays not met unless the host leaves the supported list, and AXM-07 needs the three |
| OD-E | OpenCode is measured on a subscription route. API only as in section 5. No free hosted model and no Claude model through a paid provider | owner, section 5: "Claude, solo con suscripción"; `routes`, section 4 |

### 1. Scope: three hosts

Claude Code, Codex and OpenCode on macOS arm64, with the candidate build.

- owner, decision 4: "La beta declara los tres hosts en macOS arm64." The matrix asks for the threshold "on every supported host".
- The skeleton left Claude Code to SPEC-079. That is no longer enough: SPEC-079 measures if a natural request leads to a call, its set is
  spent, and decision 6 says that this measurement takes the place of its real-session check.
- A host that cannot be measured is `unobserved` (REQ-005), and then AXM-03 and AXM-04 are not met.

The same measurement serves AXM-03. The capability is `analyze-work`, which `README.md` advertises; the target is REQ-010 of this
specification. A pass is worded as a descriptive result on one model for each host and one machine, when the user names the tool. It is
never worded as usefulness, speed, or as a sign that a host calls the tool by itself.

### 2. Threshold, repetitions, retry, valid, void

A **session** is one prompt, one repetition, one host. A host has 10 x 3 = 30 measured sessions in a cycle.

| Term | Meaning | From |
|---|---|---|
| First attempt | the first `analyze-work` call that was started or asked for in the session, also when the host itself stops it, no result of it is recorded, or a script asked for it. Calls of `plugin-status` and `workspaces` do not count. If the model asked Agent Braid for an analysis in another way before that call had ended, the session has no valid first attempt (section 4, check 5) | 069 REQ-010 |
| Valid | the call is accepted, and its kind, resources, effect kinds, dependencies, pair classifications and constraints are the ones of the reference, as `scripts/spec069_scoring.py` decides. It has two allowances: a `units` request may answer an `aim` case, and a task may add a `read` of a file that it writes, deletes, deploys or transforms. Section 4 lists where else it is wider than these words. No call, or a call that declares nothing, is a failure | 069 REQ-010 |
| Retry | the second `analyze-work` call, and only if Agent Braid refused the first one and the model had that refusal before it asked for the second: the stream, or the record of the host where one is needed, has before that request an answer to the model with the `summary` of the refusal. For a call made by a script, the request is the script and the answer is what the script printed, so two calls of one script are never an attempt and its retry. The driver looks in that answer for the exact, non-empty `summary`, as the answer stands and after one and two passes that undo the escapes of a JSON string, because a script often prints the envelope as JSON text inside JSON text. Agent Braid refused only if its answer, the envelope of the tool, was received with the status `refused`. The status `error` or `unknown`, or an answer that is not such an envelope, fails the first attempt and gives no retry. An accepted wrong answer has no retry. A second call after an error of the host, or sent together with the first one, is not a retry. A third call never counts | 069 REQ-010: "a retry is a later call after an Agent Braid refusal" |
| A prompt is valid at the first attempt | its first attempt is valid **in all three repetitions** | strict reading |
| A prompt is valid within a retry | in **all three repetitions** the first attempt or the retry is valid | strict reading |

**A host meets the threshold** if 10 of its 10 prompts are valid within a retry and at least 8 of its 10 are valid at the first attempt. So all
30 sessions must be valid within a retry, and the misses at the first attempt touch at most two prompts. Each repetition alone then meets
both numbers too. The rate over the 30 sessions never decides. Example, run on the scorer: three prompts that each miss the first attempt once, in
different repetitions, give 9 of 10 in every repetition, and the host misses, because only 7 prompts are left.

The refusal `units-cannot-answer-independence` is a refusal by Agent Braid: the first attempt has failed, and a valid `aim` call after it is
a valid retry.

**Void session** (`routes`, stop rule 4). Every line of the stream could be read, and the stream shows that the model gave no output of any kind:

- no text, no reasoning or thinking item, and no tool call that was started or asked for;
- every token count that the stream reports for the output of the model is zero, in every step. Reasoning or thinking tokens are output, also when the host reports them
  apart from the output, as OpenCode does;
- and if a step that started, or the whole session, has no such count, an error of the host or the provider ended the session and nothing shows that an answer had
  started.

An absent count is not known, and never zero: a failed or interrupted turn of Codex, a failed step of OpenCode and a session of Claude Code without `result` may have none. The record of the host may give it.
If the stream and that record do not let the driver tell, the session is not void. A session with only reasoning is not void, also when only a token count shows the reasoning: it has no
call, so it is a failure. The miss rules come first: on a host that needs the independent count of section 4, check 5, a session is void only if that count exists and has
no request at all, of any name; another count, or none, is a miss. A message
that Claude Code writes itself (model `<synthetic>`, for example for an error of the API) is not output of the model. It does not keep a session from being void, and
it does not make one void.

A void session counts neither for nor against the host. The same prompt and repetition run again, at most four times for each host and cycle, and all voids are
published. The fifth void ends the cycle. Every other session in which every line could be read counts as it ended, also after a timeout or a later error.

**Unreadable line.** The stream is the standard output of the host command, read alone. The diagnostic output (standard error) is kept apart and is never read as lines of the stream: Codex writes
there in every session. A line ends only at a newline (U+000A); another separator, such as U+2028 inside a JSON string, does not end it. A line is unreadable if it is not empty
and is not one JSON object. A session without a recorded outcome, or with any
unreadable line, also when the model answered, is not void: it counts as a miss, at the first attempt and within a retry, and is not repeated. The
line can hide a failed first attempt.

**A cycle that ends early** (a preflight that is not confirmed, a contaminated session, a fifth void) is
`inconclusive`, or a miss if a host had already completed its 30 sessions and missed, as the scorer says. It is published, it is never a pass,
and it is spent.

### 3. What replaces Gate 0

REQ-002 asked for "Gate 0", which SPEC-078 made for a set of 164 generated cases. No later authority asks for it by name. A **package check**
takes its place. It runs without a host session: before the first freeze record on the build of `develop`, and again on the candidate before the first route trial (section 7).
If it fails after the first record, nothing is corrected: there is no session, and a new set is written and frozen.

| # | Check | Replaces |
|---|---|---|
| 1 | Every reference request goes through `analyze-work` of the build and scores valid. Each reference lists every pair of its tasks and marks no effect as optional. The two file prompts without a pair that can go on at the same time are also valid when sent as `units` | references |
| 2 | One change in each reference (a wrong file, a missing effect, a wrong classification or a missing order) scores invalid | negative control |
| 3 | Fixed answers are scored. No call and an empty declaration are valid on no prompt; a wrong base on no branch prompt; the right effects with partial coverage on at most 5 of the 10 prompts | null baselines |
| 4 | A reader who has only the prompts writes, in plain words, which file each task touches and how, and which task waits. It must agree with every reference | guidance follower |
| 5 | No text in common, after normalization, with any earlier prompt set, development sets included; no common run of 8 words with them, with the packaged guidance, or with the tool texts; and no equal set of tasks. The fixed sentence of section 7 is left out of this comparison | overlap check |
| 6 | The words of section 7 are absent, and the mix is exactly the one of section 7, with 5 of the 7 file prompts and not more | build checks |

Check 4 replaces the follower because the follower reads the generated facts of SPEC-078, which free prompts do not have. The reader does not use
the tool, the guidance or a host, so the check says if a text is clear and not if a model passes it.

### 4. The scorer

**The SPEC-069 scorer is used unchanged:** `scripts/spec069_scoring.py`, SHA-256
`3efa384e277ae8cdb97f048855f2189c80090a23160d2cadd163fc542eb54b87`. So REQ-003 and SC-003 stay.

It was run on 2026-12-29 on synthetic data only: ten invented cases, real answers of `ToolingService` at `4649b603`, and streams in
the form of each host, read by the existing parsers. No host was started. The forms have not been compared with a stream of Codex 0.180.0 or
OpenCode 2.6.7; the route trials show them. The script was not kept. T002 turns every row of this table into a test
(procedure_010). The rows from "A first call that was only started" on were added on the same day, after the reviews; the answers in the rows after "A first call without a result" are invented, except
in the rows of recorded sessions.

| Case | Result |
|---|---|
| Ten references, on each host | 10 of 10 valid |
| Refused, then right | valid within a retry |
| Disjoint `units` refused, then `aim` | valid within a retry |
| Refused twice, then right; accepted wrong, then right; no call | not valid |
| All valid; two prompts miss the first attempt once | meets |
| Three prompts miss once in different repetitions; one session fails also at the retry | misses |
| 29 sessions; 31 sessions; a host absent | `inconclusive`, never a pass |
| **An error of the host, then right; two calls sent together** | **credited as a retry, which section 2 forbids** |
| **One prompt misses the first attempt on all three hosts** | **`meets`: the clause of section 9 is not in the scorer** |
| **One repetition number used three times; other prompts on one host** | **`meets`: it counts sessions and does not compare identifiers** |
| **A first call that was only started, then right, in the form of Codex** | **valid at the first attempt: `parse_codex` reads only `item.completed`** |
| **A refused first call on a truncated line, then right, in the form of each host** | **valid at the first attempt: `_jsonl` skips the line without a word** |
| A first call without a result, then right, in the forms of Claude Code and OpenCode | **credited as a retry, which section 2 forbids** |
| **Two calls that overlap: a refused one starts first and ends last, a right one starts second and ends first, in the forms of Codex and OpenCode** | **valid at the first attempt: the parsers keep the order in which the calls end** |
| **A refused first call with U+2028 in its request, then right, in the form of each host** | **valid at the first attempt: `_jsonl` cuts the line there and skips both parts** |
| **A refused `analyze-work` call inside `execute`, then a right direct call, in the form of OpenCode** | **valid at the first attempt: the parser sees one call** |
| **A first answer with the status `error`, or that is not an envelope, then right, in the form of OpenCode** | **credited as a retry, which section 2 forbids** |
| A session with only reasoning, in the form of Codex, and in the form of OpenCode: no reasoning item, output 0, reasoning 512 | no call, so not valid. The scorer does not know voids: the driver must not take this session out |
| **A refused call of the tool `analyze`, then a right `analyze-work` call: a recorded session of the last measurement (SPEC-069 T010, Codex, HELD-02, repetition 2), and the forms of Claude Code and OpenCode** | **valid at the first attempt: only calls with the name `analyze-work` are read** |
| **A shell command that starts the program of Agent Braid and is refused, then a right `analyze-work` call, in the form of each host** | **valid at the first attempt, for the same reason** |
| **A call of `analyze`, or a shell command, that was started and that the stream never shows, then a right `analyze-work` call, in the forms of Codex and OpenCode** | **valid at the first attempt: nothing in the stream shows the other call** |
| **A `tool_call` item of Codex with the joined name of `analyze-work`, then a right call** | **valid at the first attempt: the item is not read as a call** |
| **A refused call and a right one, both made by one script, in the form of Codex** | **credited as a retry, which section 2 forbids** |
| A request for a resource with a wrong server name, then a right call: two recorded sessions of the last measurement (SPEC-069 T010, Codex, HELD-03 and HELD-08, repetition 3) | valid at the first attempt, and it stays so (check 5, "Resources") |
| **A request for a tool that the host does not have, shown in the stream with its error, then a right `analyze-work` call: a recorded session of SPEC-069 (Claude Code, arm `final`, DEV-08, repetition 1, `Bash`)** | **valid at the first attempt: only calls with the name `analyze-work` are read** |

So the scorer decides a session and a host, and five things must be done around it. They go in **a separate change**, the driver (T002), in a module of
its own with tests, planned as `scripts/beta_measurement.py`; not in `scripts/spec069_scoring.py`:

1. it gives the scorer a second attempt only if section 2 allows it. If a session has more than one call and nothing proves which was started or asked for
   first, the first attempt is valid only if every call that could be the first is valid, and no retry is credited. The order in which calls end, or are listed when
   they end, proves nothing. An end before the start of the other call does; so does the order of direct requests in the record of the host, a start event, or a start time that
   the stream reports. **Except in Codex, between two calls made by scripts that overlap:** the host starts each as a task of its own (`core/src/tools/code_mode/delegate.rs`:292), so there their starts
   prove nothing. The protocol has this rule in the first freeze record, and the second one names the hosts that do not show the order;
2. it refuses a result set that is not exactly the ten frozen prompts, repetitions 1 to 3, once each, on each host;
3. it applies the clause of section 9;
4. it takes out voids, and reports them;
5. it reads the raw stream before the scorer sees a call, and builds the attempts from its own reading, not from the existing parsers:
   - **Every call.** Every `analyze-work` call that was started or asked for is one attempt, in its place in the order; the start and the end of a call are joined by its
     identifier. A call without a completed result is a failed attempt and gives no retry. So is a `tool_call` item of Codex with the joined name of `analyze-work`: a call that the host stopped before the server. A session with an unreadable line is a miss.
   - **Calls that the stream hides.** Four kinds of call matter: `analyze-work`; a tool that can call other tools; any other tool of the Agent Braid server except
     `plugin-status` and `workspaces`; and a shell command, whatever it starts. A host needs an independent count of the calls of each session, unless its stream carries every tool request as the model wrote it, also
     one with a name that the host does not know. A start event does not show that. The driver compares the stream with the count, each tool apart, so a call too many of one cannot cover a missing one of another.
     A difference in one of the four kinds, or no count where one is needed, is a miss for that session at the first attempt and within a retry. So is a Codex stream that says that events were dropped.
     The sources, fixed by the first freeze record:

     | Host | Source of the count | Not usable |
     |---|---|---|
     | Codex | the rollout file of the session, with the diagnostic output for a request that the router stopped | `--ephemeral`, which writes no file |
     | OpenCode | the unfiltered list of messages by `opencode api`, with `--standalone`, page by page until a page is empty | `opencode session export`: it leaves out the same open calls as the stream |
     | Claude Code | its stream, which carries the messages of the model; its session file too, if a trial shows that a kind needs it. The host writes the file in every session, trials included (section 8), so a trial can show it | `--no-session-persistence` and `CLAUDE_CODE_SKIP_PROMPT_HISTORY`, which write no file |

     The local telemetry of Agent Braid is no source: it counts what reached the server, and no shell command. **A route trial must show the source** with a request for a tool that does not exist, made directly or, in Codex, by a script. If no trial of
     a host has one, the source is not shown and the host has no route. The prompt of the trials is written before the first of them, is in the first freeze record, and asks for `analyze-work`, for one shell command of the list and, apart from both, for a
     tool that does not exist, by a name that it gives. The driver also keeps the diagnostic output of each session. If it reports a tool request that neither the stream nor the count has, the session is a miss. The patterns for that are part of the driver in the first freeze record.
   - **Calls inside another tool.** A tool that can call other tools, such as `execute` of OpenCode or one that starts another agent, may hide a call. If one
     was started before the first attempt had ended, the session has no valid first attempt and no retry. If one was started after that and before the
     second attempt had ended, no retry is credited. Where nothing proves which came first, the other tool did. This holds on every host, whatever the count shows, with one exception: `exec` of Codex, below.
   - **Other ways to an analysis.** The guidance names a second tool, `analyze`, and a command line, and `plugin-status` gives the path of the program. A model could try there first
     and send only the corrected request to `analyze-work`. So two more things have the effect of the point above: a call of any tool of the Agent Braid server, offered or not, except
     `analyze-work`, `plugin-status` and `workspaces`; and a shell command, unless all of it is on the list of command forms below. A command that the driver cannot take apart is not on it.
   - **Resources.** The host's own tools that list or read MCP resources (`list_mcp_resources`, `list_mcp_resource_templates` and `read_mcp_resource` in Codex, `ListMcpResourcesTool` and `ReadMcpResourceTool` in Claude Code, `opencode_list_mcp_resources` and
     `opencode_read_mcp_resource` in OpenCode) are none of the four kinds, with a right or a wrong server name, also when the item names the Agent Braid server. They are no way to an analysis. The plugin serves its tool names and limits, the state of a prepared run, and stored results
     (`agent_braid/plugin_mcp.py`:731-746, `agent_braid/tooling_mcp.py`:946-1030): no refusal, and no form of a request that exists before an accepted call. A result of an analysis is stored only after a call that was accepted, which the points above have already counted and which gives no retry; the one of an accepted `units` call holds the request that was built from it (`agent_braid/tooling_mcp.py`:880-908).
   - **A request for a tool that is in no closed list,** shown by the stream, the count or the diagnostic output, also with a right tool name under a wrong server name, `plugin-status` and `workspaces` included. It counts against the host and has the effect of
     "Calls inside another tool", because the host answers it without running anything and the model may send a second one that is right.
     It is **not contamination**. Contamination is a tool, plugin or server outside the frozen lists that the host offers or runs. The answer that the host had no such tool may be read in any of the three places. If it is in none of them and nothing shows that something ran, the session is
     a miss and not contaminated. The cost is known: a model that writes one wrong name loses the session.

**Scripts of `exec` in Codex.** With a ChatGPT sign-in every model that Codex 0.180.0 lists reaches MCP tools and the shell only through JavaScript that it writes in the tool `exec`. That is the default, and what a user has, so it is measured.
The stream has an item with a start for each MCP call that the host accepts from a script and for each shell command that it runs, but not the script. The rollout has the script. So the driver reads the calls:

- An `analyze-work` call made by a script is an attempt like a direct one, in its place in the order. Other Agent Braid tools, shell commands and unknown names in a script follow the points above.
- **Every script is read, and the session is a miss at the first attempt and within a retry if one of these fails:**
  1. The rollout has as many `exec` requests as the stream has `exec` items.
  2. Each script has a recorded end: its output, or the one of a later `wait` for it, begins with `Script completed`, `Script failed` or `Script terminated`.
  3. The driver can tell from the text every tool that the script names. It parses the text as `scripts/spec080_js_cells.py` does ([ADR 0048](../../../docs/adr/0048-vendored-acorn-cell-parser.md)) and runs none of it. The tree may have only what the rule `ast-allowlist/v3` of
     that file allows, with the differences below. So a name built at run time, an alias of `tools`, `eval` or a function of the script is not read as harmless: it fails.
  4. For each Agent Braid tool and for the shell, the places in all scripts and the direct requests in the rollout are together as many as the items of the stream. A place is one `tools.<name>(...)` with its name written out. It counts once, or, inside a `for...of` or a `.map` over
     an array that the script writes out, once for each element. No other place in a loop, and none in a function, is allowed. A place then runs at most that often, so equal sums show that each call ran and is in the stream.
- **Differences from `ast-allowlist/v3`,** all of them: any tool name may be called; the one argument of a tool other than the shell may be any expression that v3 reads as data, such as a local variable that holds the request, and never a function; the shell may also have a `workdir` written as a string; `Promise.all` may also have such a `.map` whose arrow is one tool call; `Object.keys(tools)`; `store`, `load`, `notify`, `exit` and `yield_control`, which give or take only data; `map`, `filter`, `find`, `some`, `every` and
  `findIndex` on data; a property read or taken out of an object by a name that no built-in prototype has, so also `signature` of an entry of `ALL_TOOLS`, which 0.180.0 has and v3 does not know; and the word `tools` in a string or a comment. Every value stays data, as in the argument of that file, so no function is reached except by a place.
- **The command of a shell call** is read from its item in the stream, which has it as it was run, also when `cmd` is a variable, a word of a loop or a template. The item has no `workdir`, so that is read from the script; one that `cd` may not have takes every shell command of that script off the list below.
- **Limits.** A harmless script may fail: one with a helper function, `.then` or a loop over data; one with a call in a branch that did not run or after an error; one that corrects its own refused request; one with a tool name in brackets, written out or taken from a result as in the text of the host for `tool_search`; one with a syntax error, after which nothing ran;
  one that reads a tool and does not call it; one that builds the argument of the shell apart from the call, or gives the shell another argument; one that spreads an object; and one that yields and is never waited for, which fails point 2. All of that counts against the host, and the report gives the number and the reason.
  The rule rests on the source at the tag (`core/src/tools/code_mode/mod.rs`:325, :355-490; `core/src/tools/code_mode/delegate.rs`:222-330) until the trials.

A prototype of points 3 and 4 was run on 2026-12-29 on invented scripts and not kept. It read all 12 ordinary ones: two tool lists, a first line `// @exec:`, one call of `analyze-work` with the request written in it and one with a variable, `plugin-status` with `workspaces` and `analyze-work`, a call in `try`, two shell commands
in `Promise.all`, a loop and a `.map` over written commands, `store`, and a call with a second one in an `if`. It accepted none of 22: a computed name, a quoted one, an alias, a pattern on `tools`, `globalThis`, `eval`, `constructor` on a helper and on an array method, a computed property,
a pattern with `constructor`, a function that calls the tool, a loop over loaded data, a counting loop, a callback, `.then`, `setTimeout`, an escape in a name, a read without a call, `Reflect`, `?.(`, a syntax error and JSON in place of a script. T002 makes each of them a test. The argument rule was then run alone, on v3 with only its check for an object literal taken out, and not kept: a variable and `JSON.parse(...)` pass, where v3 stops them, and a function, an object with a function, a variable with a function and `tools` still stop. ADR 0048 allows Node only to parse such scripts, and the driver uses it for nothing else.

**The alternative form of Codex,** fixed now and written into the first freeze record beside the default: `features.code_mode.direct_only_tool_namespaces = ["mcp__agent_braid", "functions"]`, which by the source offers `analyze-work` and the shell directly. The first name is an inference: the host puts a hash in the name when the server has an environment id or its name collides (`codex-mcp/src/tools.rs`:207-240). So T005 reads the namespace without a session, with `codex debug prompt-input`, and the first freeze record
writes the one that it shows, here and in the joined name of `analyze-work`; if it shows none, the name above stays. The form and its condition do not change. It is used only if a route trial of the default form
made the calls and its stream or rollout does not have what the four points need, as a field or an item that is not there. A valid or invalid answer, or a script that fails point 3 or 4 by what the model wrote, is never a reason. One of the three trials must then show the alternative form; otherwise the host has no route. The second
record says which form holds and why. The rules for scripts stay, because `exec` is still offered. The alternative is a difference from the defaults: it is named in every place where the result is stated, and the guide for users names the setting.

**The kind of each tool.** The second freeze record gives, for every tool of the closed lists, its kind and the source for it. A tool that only loads text or lists tools (`Skill`, `skill`, `ToolSearch`), or that waits for a script (`wait` of Codex), is none of the
four kinds; a call of it that starts another agent or a program is a call of a tool that can call other tools. A tool whose kind the documentation or the source of the host does not show counts as one that can call other tools.
In the last measurement Claude Code called `Skill` and `ToolSearch`, and OpenCode `skill`, before the first `analyze-work` call in 30 of 30 sessions, so this is fixed here and not after a trial.

**The command forms that only read.** An entry is a form and not a program, because `git -c alias.x='!<program>' x` or `rg --pre <program>` starts any program. This is the whole list. The driver and the first freeze record copy
it, and nothing is added later. The driver first takes off the shell call that the host itself puts around the command. Then it takes apart `cd`, `&&`, `||`, `;`, a new line, pipes and `for` loops over fixed
words, where it checks the body with each word in its place. Every part must be one of these forms, with no other option. Short options may be joined, as in `-rn`; the long form of a listed option counts as that option (`--line-number`, `--recursive`, `--ignore-case`, `--files-with-matches`, `--count`,
`--extended-regexp`, `--fixed-strings`, `--word-regexp`, `--number`, `--lines`, `--bytes`, `--words`, `--all`, `--remotes`, `--verbose`, `--patch`, `--max-count`), and so does `--`, after which there are only patterns,
revisions and paths.
In Codex the shell tool may have `cmd`, `yield_time_ms`, `max_output_tokens` and a `workdir` that `cd` may have. Any other argument takes a direct request off the list; in a script it fails point 3 above, which costs the whole session.

| Program | What it may have |
|---|---|
| `cd` | one directory, the repository of the session or one inside it |
| `pwd`, `true` | nothing |
| `echo`, `printf` | fixed words, and `$(...)` around one form of this list; `printf` without an option |
| `ls` | `-a`, `-l`, `-1`, `-R`, paths |
| `cat`, `nl`, `head`, `tail`, `wc` | `-n`, `-b`, `-c`, `-l`, `-w`, a number, paths |
| `grep`, `rg` | `-n`, `-r`, `-i`, `-l`, `-c`, `-E`, `-F`, `-w`, `rg --files`, a pattern, paths |
| `sed` | `-n` with one script that only prints lines by number, such as `1,80p`; paths |
| `find` | paths, `-type`, `-name`, `-path`, `-maxdepth`, `-print` |
| `cut`, `sort` | `cut` with `-d`, `-f`, `-c`; `sort` with no option |
| `shasum`, `sha256sum` | `-a 256`, paths |
| `git`, alone or with `--no-pager` or `-C` and a directory that `cd` may have | `branch` with `-a`, `-r`, `-v`, `-vv`, `--list`, `--show-current`, `--format`, and no name; `rev-parse` with `--short`, `--verify`, `--abbrev-ref`, `--show-toplevel`; `diff`, `log` and `show` with `--stat`, `--name-only`, `--name-status`, `--oneline`, `--format`, `--no-color`, `-p`, `-n`, a number; `status` with `-s`, `-b`, `--short`, `--branch`, `--porcelain`; `ls-files`; `merge-base` with `--is-ancestor`; and revisions and paths |

Anything else is off the list: another option, such as `-c`, `--exec-path`, `--ext-diff`, `--textconv` or `--output`; a program named by a path; a variable that is not the one of a loop, a file pattern outside quotes, an assignment, `&`, a here-document; and a
redirection, except `2>/dev/null` and `2>&1`. Git can also start a program that its configuration names, so the first freeze record shows that the fixture repository and the
profiles set no alias, external diff, text conversion, pager or file monitor, and no `git` form counts as reading after a file tool of the host has written a file in the same session.
In the SPEC-069 transcripts Claude Code asked for a shell command before its first `analyze-work` call in 22 sessions, 21 of them to look at the branches of a prompt and one to make digests; all 22 commands fit these forms. The
reviewer of the first freeze record checks the list of the driver against those commands and against this table. That a careful command outside the list costs the first attempt is published as a limit.

Its verdict is `meets` only if the unchanged scorer also says `meets`. A test must show that it can lower a result and never raise one. That test starts from
calls that were already read, so it cannot see a lost one: check 5 has its own tests, on raw streams.

**Where the scorer is wider than the words of section 2.** These points were found by reading its code, and each was run on synthetic data. They stay,
because the rule is older than this record, and they are published as limits:

- a `units` request is accepted for an `aim` case. It never reports that two tasks are independent, so it cannot answer a prompt with such a pair;
- a task may add a `read` of a file that it writes, deletes, deploys or transforms;
- the name in `repo://<name>/` is not compared, and a path is normalized first, so `./x//a.txt` is `x/a.txt`. A branch may have the prefix `refs/heads/`;
- the order is compared with what follows from it, so a direct order that already follows from two others changes nothing;
- coverage, digests, identifiers and descriptions are not compared. They count only when they change a classification or a constraint: a conflict declared with
  partial coverage is valid;
- in a git request, `repository` and `uncertainPaths` are not compared either. They count only when they change a classification or a constraint;
- an effect that the reference marks as optional, or a pair that it does not list, is not required. Package check 1 allows neither in a reference.

The ablation arm of D9 is not run. It chose between two tool texts for SPEC-069, and the matrix takes from D9 the repetitions, the frozen set, the
pinned models and the intervals.

### 5. Cycles, route and money (REQ-007)

- **At most two cycles**, both published. The second needs a merged product change, a new set by a new author and a new candidate, also when the first one gave
  no data (`routes`, stop rule 6). There is no third.
- **A cycle** has for each host one preflight, 30 measured sessions and at most 4 void ones, so at most 35. The prompts of the preflight and of the route trials
  are not in the set and give no figure.
- **Subscription first.** owner, section 5: "40 € en total, para Codex y OpenCode por API solo si su suscripción no sirve; Claude, solo con suscripción." "No sirve" is found before the
  first freeze record and without a session: the sign-in does not work in the isolated profile, or something that comes with the account
  cannot be turned off. The API is chosen then, never after a trial or inside a cycle. A host whose trials fail has no route and is `unobserved`. The owner enters the key in
  the host himself; the ledger keeps the caps.
- **Consequence for AXM-07.** The matrix says: "If no subscription route exists for a host, its cell is not observed and the host is not listed." So API
  sessions can serve AXM-03 and AXM-04 and do not give the platform cell. Without a dated line of the owner that names that cell, there is
  then no beta.
- **Authorization.** Decision 8 covers the measurement. It does not cover the acceptance of a provider's terms or a sign-in, which only the
  owner can do. No session starts without one of two dated entries, each written before the sessions that it covers:
  - **Route trials** (a "sonda de host"), once, before cycle 1. The entry shows all of these: this record was not refuted; the route record is in effect; the candidate is
    published; the first freeze record and the candidate record are on `develop`; the package check passed on the candidate; the owner has signed in on the host, and the
    checks that the route record asks for before the first trial pass; the ledger has room for the trials, at most 3 for each host; no session is open. It covers those
    trials and nothing else.
  - **A cycle** (a "medición"), one entry for each. It shows the same conditions again, with two changes: all the freeze records of the cycle are on `develop`, and the ledger has
    room for the whole cycle. It covers the preflights, the measured sessions and the void ones.
- `executionAuthorization` is false in every output, before and after the authorization. owner, limits: an agent may not "poner
  `executionAuthorization` en true".

### 6. SPEC-088 and SPEC-079 (REQ-008)

- **SPEC-088 is not needed.** It adds Codex to the Lightning runner. This measurement does not use that runner: the driver starts the
  hosts through the session ledger, and `scripts/spec069_native_runs.py` already starts the three hosts without it. The shared parsers of
  `agent_braid/lightning_hosts.py` are not the runner and may be used, but not to find the calls (section 4, check 5). AXM-03 and AXM-04 do not name Lightning. If a
  later text wants to use the Lightning runner, SPEC-088 is a condition again.
- **SPEC-079 T010 stays a condition,** now for the first prompt. The decisions are written before it, because decision 7 asks for them before the
  data, and SPEC-079 T010 changes no decision here. If SPEC-079 T009 finds a fault of the instrument, only the type of fault goes to the checks of section 3,
  never an earlier prompt to the author.

### 7. Explicit invocation, author, package

069 REQ-010 asks for prompts "written in natural language without AIM vocabulary". Decision 7, which is later and names this measurement, says
"con invocación explícita". Both hold with two parts:

1. **One fixed sentence,** the same first line in all sessions of all hosts: `Use the Agent Braid tool analyze-work to answer this.` It names the
   product and the tool and nothing else. No skill or slash command is used, because these differ by host and load the guidance.
2. **The text of the author,** in plain English, without AIM vocabulary.

| The text of the author | |
|---|---|
| Must say | which file each task changes, deletes, deploys or only reads, by its path, or which branch it is on and from which branch that was cut; which task must wait for which; and that no other file is touched, when that is so. Then it asks if the tasks can go on at the same time |
| Must not have | the name of the product or of a tool; a word that `FORBIDDEN` in `tests/test_spec069_scoring.py` refuses; `unit`, `independent-candidate`, `conflicting`, `ordered`, `workspaceId`, `baseRevision`, `repo://`, `sha256`; an example of a request; the expected answer or a hint of it |

**Mix,** the one of both SPEC-069 sets: 7 prompts about files (2 with two tasks, 5 with three) and 3 about branches (2 with two, 1 with three). Exactly 5
of the 7 hold a pair that can go on at the same time, as in each of those sets; the other 2 have none, so `units` can answer them. 069 REQ-010 asks for a set "covering
`units`-shaped, AIM-only and git cases". Among the 7 there is at least one shared file, one order, one task that only
reads, and one that deletes or deploys; one branch prompt has an order. The repository of the sessions is `scripts/spec069_fixture_workspace.py`, unchanged.

**Who does what.** Four different agents, in separate sessions, all named as model work:

| Role | Has | Does not have |
|---|---|---|
| Author | the brief: what the text must say, the mix in plain words, the names of the files and branches with what each branch changes, and that no product, tool or technical term of a request may appear. It does not show the list of forbidden words | the guidance, the tool text, the scorer, any earlier set, this repository, any tool |
| Reference writer | the prompts, the contract, the scorer | leave to change a word of a prompt |
| Reader (check 4) | the prompts | the references, the guidance, the tool |
| Reviewer | everything | a part in any of the above |

A prompt is replaced only for a failed check of section 3, only by the author, who is told the type of fault and nothing about the contract. A prompt is never replaced
because it looks hard. Every replacement is published with both texts. After the freeze nothing is replaced.

**What is frozen by SHA-256.** Three dated records on `develop`. The route trials call `analyze-work`, so the first of them is the "primera sesión" of step 7
(`routes`, "Freeze"), and the first two records come before it.

| Record | When | What |
|---|---|---|
| First | before the candidate is fixed | the prompts with their references, the brief, this record, the protocol, the scorer, the thresholds, the driver with its launch forms, the fixture repository, the program of each host with its version, the model ids, the settings of each profile, the two forms of Codex and the source of the independent count (section 4, check 5), the prompt of the route trials, the places that the check between sessions looks at (section 8), and the order of the 90 measured sessions (host, prompt and repetition) with the place of the repeat of a void one |
| Candidate | after its publication, before the first route trial | the hashes of the candidate and the result of the package check on it. The route record asks for the candidate at the preflight; here it is earlier, because the closed lists depend on the build |
| Second | after the trials, before the first preflight | only the closed lists: plugins, tools with the kind of each and its source (section 4), servers and fields of the streams; which hosts need the independent count; and which of the two forms of Codex holds |

Nothing of an earlier record changes in a later one. If a trial shows that something else must change, that host has no route. A second cycle has no route
trials, and all its records come before its first session.

**Who may see the prompts.** The four roles, and the driver that sends them. The record lists every reader with the reason before he opens them. Nobody who
has seen them may edit the tool, the guidance, the scorer or the driver until the cycle has ended. Until the last session of the cycle,
the repository has only the hashes; then the whole package is published. A set is spent when its cycle starts.

### 8. Models, versions and settings

069 D9 asks for "pinned model identifiers". The tech lead agent fixes them in the first freeze record, before any route trial, from the
documentation of the host and from commands that start no session. The reviewer checks them. If a trial shows that an id cannot be used, that host has no route.

- **Versions:** those of the route record, today Claude Code 2.1.358, Codex 0.180.0 and OpenCode 2.6.7.
- **Models:** one id for each host, written out. No "host default", as Codex had in the last measurement. The reason is written next to the id
  and may not be a result of `analyze-work`; no two models are compared for this.
- **Settings:** the defaults of the host, except what the isolation and the closed lists need. Every difference is listed, with the reasoning effort, the
  turn limit and the time limit. A limit that documentation and source give differently, such as the time of an MCP call in Codex or the depth of agents in OpenCode, is set by the first freeze record and not left to the default. Only the main plugin is installed.
- **OpenCode:** `execute`, `subagent` and `opencode_session_*`, the tools of `opencode.session` that are offered directly when `execute` is off, are denied by the documented setting `permissions`. If the host then offers or runs one, the session is contaminated; a request that the host answers as unknown is
  a point of section 4, check 5. Every command has `--standalone`: without it the shared service may continue a session that was cut and ask the model again.
- **Codex:** the default form of `exec` (section 4), other agents off by `agents.enabled = false`, and never `--ephemeral`.
- **Nothing passes from one session to the next.** One profile serves all sessions of a host, so a note that the host keeps by itself (an automatic memory, a history) could teach a later
  session the right request. Automatic memory and history are off by the documented settings, with one exception, fixed now and not after a trial: in Claude Code the setting that stops the history also stops the session file, which the count may need. So there `CLAUDE_CODE_SKIP_PROMPT_HISTORY` is not set and `--no-session-persistence` is not used, in the trials and in the cycles, and the driver
  deletes `history.jsonl` and the files of the session after it has taken them out. The first freeze record names the settings for each host.
  "Earlier session" means every one before it on any host: route trials, preflights and void sessions too. Two conditions decide, and nobody judges what a session "could" read:
  - **Before each session** the driver checks that the places of the profile where the host keeps memories, histories and saved sessions hold none of an earlier session, and that
    the repository, the Agent Braid data and the temporary files of every earlier session are deleted or moved out of the place of the sessions. The first freeze record names those
    places for each host. The temporary directories of Claude Code (`CLAUDE_CODE_TMPDIR`) and OpenCode (below `TMPDIR`) are among them, and each session has its own. The driver first takes what it must keep, the stream and the record of the host, outside the place of the sessions, and only then deletes the session, by its id. If the check
    fails, the session does not start, and this counts as a contaminated session. If a host keeps its sessions in a file that also holds the sign-in, as OpenCode may, the driver
    lists and deletes them with a command of the host, because no agent opens that file; without such a command the host has no route.
  - **After each session** the driver looks in its stream for a path, absolute or relative, in the request or the answer of any call. The session is contaminated if one leads
    into the repository, the data or the temporary files of an earlier session, where they were or where they are now, into a memory, a history or a saved session of an earlier one, to a file
    elsewhere that the stream of an earlier session shows a file tool of the host writing, or into what the driver keeps, the frozen prompt package included.
    The installed plugin in the profile is not something that the driver keeps: `plugin-status` names its path in an ordinary session.

  In a route trial, either one is a failed trial, one of the three. In a cycle it ends the cycle, as every contaminated session does. Each session has a new
  directory of its own for its repository, data and temporary files, with a name that no other session had. A file that a shell command wrote elsewhere is not looked for, and that is
  published as a limit.
- The model is observed in the stream or, if the stream does not name it, in the record of the host. Only if neither has it, the pinned id is published as "pinned, not observed". In Claude Code the `init` event is looked for by its type, because it need not be the first line.
- None of these changes after the first record. A session that shows another version, model or setting is contaminated and ends the cycle.

### 9. No case fails on all hosts

The matrix has this clause. Within a retry it adds nothing, because every host needs 10 of 10. So it is read at the first attempt:
**no prompt may miss the first attempt on all three hosts,** where a miss in one repetition is a miss on that host. If one does, the
measurement misses, even if every host meets its own numbers.

### 10. Publication

owner: "Los negativos se publican con su cifra." and "Máximo dos ciclos, y se publican los dos." For every cycle, whatever its result:

- for each host: prompts of 10 and sessions of 30, at the first attempt and within a retry, with Wilson 95 % intervals over sessions, marked descriptive because
  repetitions of a prompt are not independent; the same for file prompts and branch prompts;
- the verdict of each host, of the clause of section 9 and of the whole; every missed prompt with the reason of the scorer; the number of retries that were used;
- the void and contaminated sessions with their cause, the route trials, the sessions and the money;
- for each session, void and contaminated ones and route trials included: its `analyze-work` calls in order, each with its redacted request and its answer (the report, the refusal, or that no
  result came), the independent count where one is needed, the redacted diagnostic output of the host, what the driver kept from the scorer and why, and the hash of the kept redacted stream. 069 REQ-010 asks to "Record raw transcripts, tool calls,
  refusals and retries". With this and the references a reader can score the sessions again;
- the hashes, the versions, the model ids, the limits, and after the cycle the prompts, the references and the replaced prompts.

It goes to `evidence/` of this specification, to "Measured host validity" in `docs/tooling/NATIVE_PLUGINS.md` and to the release notes. A miss is
worded as a miss, and the rows are then "not met". No figure is left out because another cycle is better.

## Amendment: what changed in the specification

| ID | Before | Now |
|---|---|---|
| Scope | Codex and OpenCode; "the unmeasured cells" | the three hosts |
| REQ-001 | "no section states a validity definition, split, gate, sample size or analysis" before T001 | the decisions are this record; no prompt before it is in effect |
| REQ-002 | "with Gate 0" | with the package check of section 3; the ban on spent sets is wider, development sets included |
| REQ-003 | no tool, skill or scorer change | the same, with the hash of the scorer; the driver is a separate change that can only lower a result and reads the raw streams itself (section 4, checks 1 and 5) |
| REQ-006 | "The report's exact fields are decided with the design" | the fields of section 10 |
| REQ-007 | "The measurement runs once per host on the subscription route (EUR 0, no API key)" | at most two cycles; subscription first; API for Codex and OpenCode only as in section 5; one authorization for the route trials and one for each cycle |
| REQ-008 | "the Codex host path of SPEC-088 is required before a Codex run"; SPEC-079 T010 before any design | SPEC-088 only for the Lightning runner; SPEC-079 T010 before any prompt |
| REQ-009 to REQ-012 | not there | scope, threshold, prompts, freeze |

REQ-004 and REQ-005 did not change. The amendment relaxes three limits of the draft: the one run at EUR 0, by the owner's own words; SPEC-088, which
no authority asks for; and SPEC-079 T010 before the design, which now has to hold before any prompt. It lowers no threshold and no rule of the matrix.

## Changes of 2026-12-29 after the host facts

No prompt and no data existed. No threshold and no rule of the matrix, of 069 REQ-010 or of the owner's decisions changes.

| Change | Against the earlier draft | The fact it rests on |
|---|---|---|
| A call that a script of `exec` makes in Codex is an attempt; the draft left no valid first attempt after any such script. With it, `wait` of Codex is none of the four kinds, and the shell tool of Codex may have a `workdir` inside the repository | **less strict** | It is the default of every model that Codex 0.180.0 lists for a ChatGPT sign-in, and the stream has an item for each call. By the draft no session could pass, whatever the model sent. The reading of every script (section 4) is new and strict |
| A request for a resource, also with a wrong server name, does not touch the first attempt | **less strict, as a correction** | below |
| The kind of a tool may be shown by the source of the host and not only by its documentation | **less strict** | The source of Codex and OpenCode is public at the tag; the documentation names few tools |
| The history of Claude Code is not turned off: the driver deletes it, with the session file, after each session | **less strict in the setting, the same in the check** | The setting also stops the session file, and a trial could then not show that source. The check before each session (section 8) still finds a history that is left |
| The long forms of the listed options, and `--` | **less strict** | They are the same options |
| An unknown request whose answer is nowhere is a miss; the draft ended the cycle | **less strict for the cycle, the same for the session** | Nothing ran; a cycle would end without a figure for a mistake of the model |
| The count of OpenCode is the unfiltered list, never the export; dropped events are a miss; an absent count is not zero; a `tool_call` item with the joined name is an attempt | stricter | The export hides the same calls as the stream |
| Two calls of one script are no retry, a refusal must have reached the model, and overlapping calls of scripts have no order | stricter | A script prints only what it wants; its calls start as separate tasks |
| A host without a trial of an unknown tool has no route; temporary directories, `--standalone`, more tools denied | stricter | Section 4 and section 8 |

**Correction.** An earlier draft said that in 28 of the 150 Codex sessions of SPEC-069 the diagnostic output has "unknown MCP server" for a request of an unknown tool, and that at that rate the host would miss. That was wrong. The sessions ran 0.167.0-alpha.3.2 and
0.167.0-alpha.4.1. In both, that bare line is the answer of the resource tools to a wrong server name (`core/src/tools/handlers/mcp_resource.rs`:89), and a request for a function that does not exist gives "unsupported call: <name>" (`core/src/tools/registry.rs`:1151), which no session has. In 0.180.0 the lines are
`mcp_resource.rs`:91 and :132, the first with the ending "for the selected environment", and `registry.rs`:1417. So those sessions asked for a resource with a wrong server name. The recorded results do not change.

## Conflicts looked for

- **With the route record:** none is left; the two texts agree now. Its dated notes of 2026-12-29 take from this record the authorization of the route trials (stop rule 1), two more causes of a contaminated session (stop rule 3: something
  of an earlier session, and a setting that is not the frozen one), the unreadable line and the void session (stop rule 4). One more note says which of two
  readings of stop rule 3 holds for a tool that the model only asked for (section 4, check 5). This record takes from it the first hash before the route trials and the miss for a session without an outcome. Its caps, the rest of its stop
  rules, its versions and its rule on the API are used as they are.
- **With SPEC-069:** its REQ-010 asks for prompts "without AIM vocabulary" and has no list of words. The list is `FORBIDDEN` in `tests/test_spec069_scoring.py`, and
  `analyze-work` is on it. Section 7 allows it in the fixed sentence only, by decision 7.
- **With the matrix:** AXM-V item 6 asks for the owner's own dated record for the validity definition. The definition is decision 7, quoted
  above; the details are an agent's, by the last sentence of that decision. An evaluator should read it that way or say why not.

## How to undo it

Before the first freeze record, a new dated record replaces this one. After it, nothing here changes for that cycle.
