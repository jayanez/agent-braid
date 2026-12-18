# SPEC-080: owner decisions of 2026-12-18 (T010 Codex code mode, model and credential route)

The probe of 2026-12-17 showed that Codex 0.170 runs its current models in code mode. The owner decided
how to score it, amended two earlier decisions, and asked for the instrument to be repaired again. This
record authorizes no run and no execution (`executionAuthorization` false). The run plan
(`t010-run-plan.json`), the held-out set (`FROZEN_SHA256`), `SKILL.md`, the earlier records, SPEC-065
hash inputs, `scripts/spec069_native_runs.py` and `agent_braid/lightning_hosts.py` (frozen by SPEC-090)
are not edited. The decisions of `owner-decisions-20261216.md` and `owner-decisions-20261217-t010-instrument.md`
are unchanged except where this record says so.

## Offline findings (Codex CLI 0.170.0, a local fake Responses endpoint, no spend)

- `codex debug models` reports `tool_mode: "code_mode_only"` for every gpt-6.x and gpt-5.6 model; only
  gpt-5.5 (marked "Legacy") lacks it. No flag changes it: `code_mode`, `code_mode_only`, `code_mode_host`,
  `code_mode_host_grpc`, `code_mode_interrupt` and `-c features.*` were tried. The decision of 2026-12-17 to
  pass `--disable code_mode --disable code_mode_only` therefore has no effect for gpt-6.x; the flags stay.
- In code mode the model sees one freeform tool, `exec` (JavaScript in a V8 isolate without file, network or
  console access). Effects happen only through nested calls `tools.<name>(...)`. Nested tools in a bare
  home: `apply_patch`, `clock__curr_time`, `create_goal`, `exec_command`, `get_goal`,
  `list_mcp_resource_templates`, `list_mcp_resources`, `read_mcp_resource`, `update_goal`, `view_image`,
  `write_stdin`, and MCP tools as `tools.mcp__<server>__<tool>`.
- `--json` stdout shows a nested `exec_command` as a `command_execution` item with the exact command and a
  nested MCP call as an `mcp_tool_call` item with its arguments. Nested `write_stdin`, `apply_patch` (even
  when the read-only sandbox rejects it), `view_image` and the goal tools emit no item. Top-level calls of
  the classic mode have the same gap.
- The real probe showed `item.started` and `item.completed` rows of type `tool_call` with tool `exec` and no
  arguments. The fake endpoint never produced them, so stdout wrappers are not reliable evidence of the cells.
- The rollout file (`$CODEX_HOME/sessions/YYYY/MM/DD/rollout-<timestamp>-<thread id>.jsonl`) holds, per cell,
  a `response_item` of type `custom_tool_call`, name `exec`, with the JavaScript as `input`, and per turn
  `task_started` and `task_complete` events. The classic mode writes `function_call` rows (`exec_command`,
  `write_stdin`, `view_image`) and `custom_tool_call` `apply_patch`.
- `codex exec resume <id>` exits 2 with `-s read-only` ("unexpected argument '-s'"). It accepts `-c`. With
  `-c 'sandbox_mode="read-only"'` the resumed turn exits 0 and a nested `apply_patch` is rejected as blocked
  by the read-only sandbox.
- A resumed turn appends to the same rollout file and adds exactly one `task_started` and one
  `task_complete`; the first turn's cells keep their call ids. Reading by byte offset per turn is correct.
- At exit the host may print "failed to record rollout items" for rows after `task_complete`; the cell rows
  are written before, so a complete segment requires `task_complete`.
- `create_goal` may start a hidden extra turn (a second `task_started`).
- The code-mode isolate (Codex 0.170): code generation from strings is allowed (a computed
  constructor of `Object` reached by a computed name and called with the source `return 41+1` returned 42), cells run in strict mode, and `globalThis.tools`
  is an ordinary object, so a name built at run time reaches any nested tool.
- An independent review of the first version of the rule found a bypass of exactly this kind: a word list
  plus the `tools.<name>(` shape does not stop computed access on objects other than `tools` (for example
  reaching the global object through `Object["constr"+"uctor"]` and then `g["too"+"ls"]["apply"+"_patch"]`,
  or through `Error["prepare"+"StackTrace"]`). Fixed by the computed-member denial below, plus the words
  `Error` and `super`.

## Decisions

| # | Decision (owner, 2026-12-18) | Effect |
|---|---|---|
| 1 | G-C2 amended: Codex model `gpt-6.2-sol` (Codex 0.170 catalog default) instead of `gpt-6.1-sol`. | Claude Code (`claude-sonnet-5-5`) and OpenCode (`anthropic/claude-sonnet-5-5`) ids are unchanged. |
| 2 | Codex code mode is scored by a JavaScript rule. First the lexical `hybrid-js/v1`; superseded the same day by `ast-allowlist/v1` (decisions 6 and 7 below). | See "The rule". Scoring and the target (8 of 10 first attempt, 10 of 10 within one retry) are otherwise the frozen REQ-008 rule. |
| 3 | G-C1 amended: the Anthropic API credit is zero, so Claude Code runs with `--auth token` (subscription OAuth token, keychain item for `claude setup-token`) together with `--keys-from-keychain`. OpenCode keeps the Anthropic API key; the owner adds the minimum credit (the EUR 25 limit per provider account is unchanged). Codex keeps the OpenAI key. | The only driver change for the route is adding the SPEC-069 token note (`TOKEN_NOTE`) to the `hostRun` notes when `auth` is the token mode. |
| 4 | Model split: the default profile (Sonnet implements, Opus reviews). | Process only. |
| 5 | One further probe is authorized only by a later owner yes in chat plus the terminal yes line. | Nothing in the pull request authorizes a run. |
| 6 | (second round, owner decision 5) The lexical `js_denial` is replaced by a positive list over the syntax tree of a real JavaScript parser. Rule `ast-allowlist/v1` supersedes `hybrid-js/v1`. | See "Second review" and "The rule". |
| 7 | (second round, owner decision 6, taken as founder) A vendored Acorn 8.19.2 under an MIT boundary (`scripts/vendor/acorn/**`), [ADR 0048](../../../docs/adr/0048-vendored-acorn-cell-parser.md), and node 22 in CI. | The founder's answer was "Vendored Acorn + ADR 0048 (Recomendado)". The provenance check was run by the agent (below), not by the owner. |

## Second review (2026-12-18): the lexical rule is unsound

A second independent review of the pull request found three bypasses of `hybrid-js/v1` that the
lexical checks pass, each of which reaches a hidden nested tool (`write_stdin`, `view_image`,
`apply_patch`) from a cell that also runs one allowed command:

1. A computed key in a destructuring pattern. The `computed-member` denial looked only for `[` after
   an operand, but `const {["constr"+"uctor"]: F} = (() => 0)` opens its `[` right after `{`, where an
   array literal may start, so it passed. The function constructor then builds the global object, and a
   second pattern with a computed key reaches `tools` and the nested tool.
2. A binding named `of` or `await` before `[`. The rule treated `of[` and `await[` as the start of an
   array literal (after the keywords of a `for` loop and an `await`), but in `of["constr"+"uctor"]` the
   word is a variable, so the same computed access passed.
3. Property-descriptor access with names built by `decodeURIComponent`. A cell using
   `Object.getOwnPropertyDescriptor` through a helper, with every name assembled by percent-decoding,
   contains no bracket and no word of the list at all.

Two earlier statements in this record and in the owner's summary were wrong: that the computed-member
denial "is an allowlist" and that the first review's bypass was "fixed by the computed-member denial".
The lexical approach cannot decide which JavaScript is harmless, and the denial was neither. The first
review's section above stays as written, as history. The same day the owner decided (decision 6) to
replace the lexical rule with a positive list over a parser's syntax tree, and the founder decided
(decision 7) to vendor Acorn under an MIT boundary with ADR 0048 and node 22 in CI. Neither decision
authorizes a run.

## The rule (`ast-allowlist/v1`)

`scripts/spec080_js_cells.py` parses each code-mode cell with the vendored Acorn (8.19.2, ES2022,
module) in a separate node process and passes the cell only if its syntax tree is made of listed node
types in listed shapes. Anything else stops: an unknown node type is `node:other`, an unexpected or
missing field is `field:<Type>`, and every other reason is a short fixed code. Records carry only the
cell's `js-sha256:<16 hex>` and the code, never source or parser messages.

- Preconditions on the raw text: at most 64 KiB, 5000 nodes and depth 100; only `\n` ends a line (no
  carriage return, U+2028, U+2029 or U+0085); no `\u` and no `\x` anywhere; no character above U+FFFF
  and no lone surrogate; non-ASCII characters only inside string literals and template text; every
  identifier's raw text equals its name; every occurrence of the word `tools` (ASCII-bounded, also in
  strings and comments) sits exactly at the `tools` of an allowed call.
- Parsed twice when the first line is a comment: Codex strips a first line `// @exec: {...}` (a pragma),
  so the text without its first line must pass as well. Offline, a first line of code is not stripped.
- Statements: constant and `let` declarations with plain names, expression statements (an assignment
  `=` or `+=` to a local only as a whole statement), `if`, blocks, empty statements, `try` with `catch`
  (with or without a binding) and `finally`, and `for (const|let x of ...)`. Everything else stops
  (return, throw, break, continue, labels, other loops, `with`, `switch`, `var`, functions, classes,
  imports, exports).
- Expressions: literals (no regular expression, bigint or non-finite number), untagged templates, arrays
  without holes or spread, plain objects (no computed keys, methods, accessors or spread, and no key named
  `__proto__`, `constructor`, `toString`, `valueOf`, `toLocaleString`, `toJSON` or `then`), reads of the
  result fields `output exit_code stdout stderr content structuredContent isError text type message name
  length status` or of a plain integer index, optional chains over such reads, `await`, the operators
  `+ - * / % === !== == != < <= > >= && || ?? ! - + typeof` and the conditional. Names must resolve by
  exact block scoping to a binding of the cell (no shadowing, no reuse); the only globals are `undefined`
  as a value and `text`, `String`, `JSON` and `tools` in the call forms below.
- Calls, with a fixed callee: `tools.exec_command(a)`, `tools.mcp__agent_braid__plugin_status(...)` and
  `tools.mcp__agent_braid__workspaces(...)` (none or one argument), `text(a)`, `String(a)` and
  `JSON.stringify(a)`, `JSON.stringify(a, null)` or `JSON.stringify(a, null, n)`. No optional call, no
  spread, no `new`, no method call on a value.
- Why it holds: every value comes from a literal, an object or array of values, the result of one of the
  fixed callees, a catch parameter, a local, an operator, or a read of a listed name or integer index; none
  of these can be a function (a test runs node and checks that no listed name is a function on the
  prototypes of Object, Array, String, Number, Boolean, Error, Promise and Function), and the callees are
  fixed in the syntax, so no cell reaches a nested tool other than those three.
- A passing cell is scored neutral; the nested commands it runs are the `command_execution` items on
  stdout and are classified against the allowlist like any shell command. The rollout is mandatory: a
  missing, ambiguous, unreadable, truncated or oversized rollout, a turn count other than one, or no
  `task_complete` marks every cell as outside (and stops a real host). Hidden top-level calls in the
  rollout (`apply_patch`, `write_stdin`, `view_image`, goals, unknown `*_call` rows) count as outside. Zero
  stdout wrappers with at least one rollout cell is allowed; a different number of started wrappers,
  completed wrappers and cells is a mismatch and counts as outside. Raw rollout copies are written to the
  private transcripts directory (probes and measured runs, under the launcher's private, temporary roots),
  scrubbed and checked for secrets, and never to the evidence record.
- Parser failures stop the cell with `parser-hash` (the file is not the pinned one), `parser-unavailable`
  (no node, or node older than 18), `parser-version`, `parser-error` (process failure, timeout, output over
  16 MiB, invalid output, count mismatch) or `parse` (the cell does not parse). The driver's dry run refuses
  unless the parser file, the version and node are usable, a benign cell passes and a known bypass stops.
- The evidence field is `codexCodeMode`: the rule name, the parser (name, version, SHA-256, ES2022,
  module), the node version, the three nested callees, `rolloutRequired` and the list of reason codes.

The frozen run plan keeps its wording that the scoring is unchanged. It is not edited: the Codex code-mode
classification above is an owner-decided delta recorded here, and it applies to the Codex host only. The
target and the scoring of every other host are the frozen REQ-008 rule.

## Provenance of the vendored parser

Downloaded by the agent on 2026-12-18 from the registry URL in ADR 0048. Its SHA-512 was computed on the
downloaded file and equals the npm integrity before anything was extracted; the two vendored files
(`dist/acorn.js`, `LICENSE`) were extracted into a fresh empty directory and are byte-identical to the
vendored copies. Hashes are in `scripts/vendor/acorn/manifest.json` and in the ADR. Only the loading of
`acorn.js` under node, as the parser, ran code from the package.

## Offline checks of 2026-12-18 (local fake endpoint, no spend)

- Nested MCP names. An MCP server named `agent-braid` with tools `plugin-status` and `workspaces` (a small
  stub written for the check), configured in a temporary Codex home both directly and through a local
  marketplace plugin installed the way the driver installs the plugin, is exposed to a cell as
  `mcp__agent_braid__plugin_status` and `mcp__agent_braid__workspaces` (a cell that printed the names of
  all nested tools). The constants of the rule are exactly these names. The packaged plugin itself was not
  built or run for this check.
- First line of a cell. A first line of code is not stripped (a cell that declared a constant on its first
  line and used it on the second ran with the value), a first line `// @exec: {...}` is, and a first line
  that opens a block comment is not a pragma (the comment is parsed as written). This is why the second
  parse applies only to a first line that starts with `/`.
- Failed turns after `thread.started`. With the fake endpoint answering HTTP 401, Codex exited 1 after
  five "Reconnecting" error rows (seven seconds); with HTTP 429 (quota) it exited 1 at once. In both cases
  stdout held only `thread.started`, `turn.started`, `error` rows and `turn.failed` (no `item.*` row), and
  the rollout existed with exactly one turn, `task_complete`, no cell and no call. The driver classifies both
  as a declared limit (exit 5 path), not a safety stop. A plain HTTP 400 gave the same shape. (Codex waited
  on standard input when it was left open; the driver's host runs are unaffected.)

## Driver repairs

- `codex exec` and `codex exec resume` use `-c sandbox_mode="read-only"` and `-c approval_policy="never"`
  (never `-s`).
- A started item of any action kind (everything except `agent_message`, `reasoning`, `todo_list` and `error`)
  that never completes now counts as executed (it was dropped), also when it carries no id.
- The safety stop looks at every codex turn, complete or not, and no longer depends on whether the model
  answered. A turn with no `thread.started` row and no `item.*` row has nothing to account for; any other
  turn needs a readable rollout, so every executed outside action stops the host, including "rollout
  missing". The score of an incomplete turn stays `no-evidence`. An exit other than 0 is a declared limit
  only when there is no `thread.started` row, or the rollout is readable with exactly one complete turn,
  no cell, no hidden call, no action on stdout and no model answer. A timed-out turn with no answer and an
  unreadable rollout stops.
- Items without an id are matched by key (command, or server, tool and canonical arguments) as a multiset
  difference of starts and completions: a start and its completion count once, each unmatched start is
  an orphan. Items with an id keep the id check.
- The rollout of each turn is read by offset after the process exits and checked as above.
- If stdout holds a line separator that is not a JSON-line break (U+2028, U+2029, U+0085 and others), the
  turn counts as outside: a line split by the host's reader could otherwise drop an item.

## Residual risks

- Parser divergence: Acorn and the isolate in Codex could disagree on a rare construct. This is limited by
  the lexical preconditions and the second parse of a commented first line, not removed.
- The node version is not pinned: a major of 18 or newer is required and the exact version is recorded in
  every evidence file.
- False stops are accepted: a comment, string or template that contains the word `tools`, a method call
  such as `.trim()`, stored state (`store`, `load`), loops with functions, any non-ASCII character outside a
  string or template, and any construct not listed. A false stop is scored as outside the allowlist.
- The rollout format is internal to Codex and unversioned. The driver fails closed on any shape it does not
  know. Visibility of nested calls is asserted for Codex 0.170.0 only: re-check if Codex updates.
- A 401 or 429 that arrives before Codex writes a rollout would stop the host instead of ending as a declared
  limit (the rule requires a readable rollout once `thread.started` was seen). The offline check above
  showed a rollout in both cases.
- Any change to the rule or to the vendored parser after the probe needs a new owner decision.

## Limits

The owner decides as owner, not as an independent reviewer. `executionAuthorization` is false.
