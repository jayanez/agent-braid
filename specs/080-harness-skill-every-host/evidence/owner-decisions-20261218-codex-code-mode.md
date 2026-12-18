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
| 2 | Codex code mode is scored by a hybrid JavaScript rule (`hybrid-js/v1`). | See "The rule". Scoring and the target (8 of 10 first attempt, 10 of 10 within one retry) are otherwise the frozen REQ-008 rule. |
| 3 | G-C1 amended: the Anthropic API credit is zero, so Claude Code runs with `--auth token` (subscription OAuth token, keychain item for `claude setup-token`) together with `--keys-from-keychain`. OpenCode keeps the Anthropic API key; the owner adds the minimum credit (the EUR 25 limit per provider account is unchanged). Codex keeps the OpenAI key. | The only driver change for the route is adding the SPEC-069 token note (`TOKEN_NOTE`) to the `hostRun` notes when `auth` is the token mode. |
| 4 | Model split: the default profile (Sonnet implements, Opus reviews). | Process only. |
| 5 | One further probe is authorized only by a later owner yes in chat plus the terminal yes line. | Nothing in the pull request authorizes a run. |

## The rule (`hybrid-js/v1`)

A code-mode cell passes only if its raw source (no stripping of strings or comments) has no escape
(`\u`, `\x`), every occurrence of the word `tools` is exactly `tools.<identifier>(`, every such
identifier is `exec_command` or `mcp__<name>`, none of a fixed list of words appears (aliasing and
dynamic access: `globalThis`, `this`, `eval`, `Function`, `constructor`, `Reflect`, `Proxy`, `import`,
`require`, `Error`, `super`, timers, `ALL_TOOLS`, `yield_control`, `notify`, the hidden tool names, `__`,
`with (`), and no `[` is a computed member access. The word list alone does not stop dynamic access, because
a name can be assembled from string pieces: the `computed-member` denial is an allowlist. Every `[` in the
raw source must sit where only an array literal can start: at the start of the source, after one of
`( , = : [ { ; ! & | ? * % < > ~ ^`, after a single `+` or `-` (not `++` or `--`), or after one of the
words `return`, `await`, `of`, `in`, `yield`, `typeof`, `void`, `case`, `else`, `do` (ASCII-bounded, and not
after `.`, a comment end or non-ASCII text). Any other context (an identifier, `)`, `]`, `}`, `.`, a quote, a
backtick, `/`, `++`, `--`, `?.`) is `computed-member`. Unknown contexts stop: false stops are accepted,
false passes are not. A passing
cell is scored neutral; the nested commands it runs are the `command_execution` items on stdout and are
classified against the allowlist like any shell command. The rollout is mandatory: a missing, ambiguous,
unreadable, truncated or oversized rollout, a turn count other than one, or no `task_complete` marks every
cell as outside (and stops a real host). Hidden top-level calls in the rollout (`apply_patch`,
`write_stdin`, `view_image`, goals, unknown `*_call` rows) count as outside. Zero stdout wrappers with at
least one rollout cell is allowed; a different number of started wrappers, completed wrappers and cells is
a mismatch and counts as outside. Records keep only `js-sha256:<16 hex>` and a reason code, never source.
Raw rollout copies are written to the private transcripts directory on probes and on measured runs (both
under the launcher's private, temporary roots), scrubbed and checked for secrets, and never to the
evidence record.

The frozen run plan keeps its wording that the scoring is unchanged. It is not edited: the Codex code-mode
classification above is an owner-decided delta recorded here, and it applies to the Codex host only. The
target and the scoring of every other host are the frozen REQ-008 rule.

## Driver repairs

- `codex exec` and `codex exec resume` use `-c sandbox_mode="read-only"` and `-c approval_policy="never"`
  (never `-s`).
- A started item of any action kind (everything except `agent_message`, `reasoning`, `todo_list` and `error`)
  that never completes now counts as executed (it was dropped), also when it carries no id.
- The safety stop looks at every codex turn, complete or not: the actions on stdout plus the rollout verdicts
  decide the stop, while the score of an incomplete turn stays `no-evidence`. Before the model has answered
  (authentication, quota), only a rollout that was read and shows a call can stop the host.
- The rollout of each turn is read by offset after the process exits and checked as above.
- If stdout holds a line separator that is not a JSON-line break (U+2028, U+2029, U+0085 and others), the
  turn counts as outside: a line split by the host's reader could otherwise drop an item.

## Residual risks

- Raw words such as `this` or `notify` inside a string or comment of a harmless cell deny it (false stop).
- The rollout format is internal to Codex and unversioned. The driver fails closed on any shape it does not
  know. Visibility of nested calls is asserted for Codex 0.170.0 only: re-check if Codex updates.
- Any change to the rule after the probe needs a new owner decision.

## Limits

The owner decides as owner, not as an independent reviewer. `executionAuthorization` is false.
