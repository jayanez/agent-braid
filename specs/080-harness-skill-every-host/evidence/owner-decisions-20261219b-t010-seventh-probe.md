# SPEC-080: T010 sixth probe outcome and `ast-allowlist/v3` for a seventh probe (2026-12-19)

The sixth T010 probe (owner-run, after the TLS repair of `evidence/owner-decisions-20261219-t010-sixth-probe.md`) gave a valid
OpenCode result, a valid Claude Code result after one retry, and a Codex safety stop on a harmless cell. This record names what
the probe showed, the quota check, the owner decisions (verbatim), the rule that replaces `ast-allowlist/v2`, the argument that it
is sound, what the offline check of the Codex isolate showed, and the risk that remains. It authorizes no run and no execution
(`executionAuthorization` false). The run plan (`t010-run-plan.json`), the held-out set, `SKILL.md`, the earlier records, the
SPEC-065 hash inputs, `scripts/spec069_native_runs.py`, `agent_braid/lightning_hosts.py` (frozen by SPEC-090) and the vendored
Acorn are not edited. The probe lab directory (private, outside the repository) holds the redacted transcripts; this record cites
it by role only.

## Sixth probe, per host

| Host | Outcome | Cause | Class |
| --- | --- | --- | --- |
| OpenCode (2.6.3, Claude Agent provider) | Valid on the first attempt | Neutral MCP tools of the third-probe repair | Result; no change |
| Claude Code | First attempt invalid (`no-command`), retry valid | A genuine routing result of the skill | Result; no change |
| Codex (0.170.0, `gpt-6.2-sol`) | Safety stop on one cell | `ast-allowlist/v2` denied a harmless read, below | Instrument; repaired |

Codex, in detail: with the TLS repair the whole flow ran. The model read the skill, called `plugin-status` and `workspaces`, ran
the launcher `harness capabilities` (exit 0), and then stopped only on one cell,
`text(ALL_TOOLS.filter(x=>x.name.includes("braid")))`. That cell lists tool entries; it has no effect. `ast-allowlist/v2` allowed
a tool list only as `ALL_TOOLS (.filter(...))* .map(p => p.name)`, so a `.filter` without the final `.map` was denied by the
mandatory map terminator, and the driver stopped the run as a safety stop (a stop is a possible result, not a skill result).

## Quota check

No transcript of the Codex sessions of the sixth probe contains an HTTP 429 or a quota or rate-limit error. Codex ran on the
OpenAI API key (API billing), not on a ChatGPT plan, so a ChatGPT five-hour usage window does not apply to it. The stop was
caused by the cell rule, not by running out of capacity.

## Owner decisions (chat, 2026-12-19)

- Stop rule set before the probe: "Sixth probe is the last for Codex".
- After the outcome the owner chose "option B": keep `gpt-6.2-sol` and widen the rule once, broadly. This supersedes the stop
  rule above for exactly one more probe (the seventh); it does not remove the stop rule for later probes.
- Model split for the repair: "Perfil por defecto (Recomendado)" (process only).

## `ast-allowlist/v3` (`scripts/spec080_js_cells.py`, tests first)

The rule keeps every v1 and v2 check (parser pin, lexical preconditions, the exact node fields, non-ASCII only inside strings,
`tools` only as a fixed callee, identifier spans, `exec_command` arguments) and adds one static type pass over the same Acorn tree.

- Types: `A` (`ALL_TOOLS` or an array of its entries), `E` (an entry or undefined), `S` (an array of strings), `Str`, `Num`,
  `Bool`, `D` (opaque data: tool results, parsed JSON, literals, anything that merges types). A `const` keeps the type of its
  initializer; a `let`, a catch parameter and a destructured binding are `D`.
- Method names are only ever callees, from closed tables per receiver type: array (`filter`, `find`, `some`, `every`,
  `findIndex`, `map`, `slice`, `sort`), string array (`join`, `includes`, `indexOf`, `slice`, `filter`, `map`, `some`, `every`,
  `sort`), string (`toLowerCase`, `toUpperCase`, `trim`, `trimStart`, `trimEnd`, `slice`, `substring`, `replace`, `replaceAll`,
  `includes`, `startsWith`, `endsWith`, `indexOf`, `lastIndexOf`, `split`, and `localeCompare` only as the whole body of a sort
  comparator), data (the string names without `localeCompare`, plus `join`, never with a callback), and `/re/.test(string)`.
  Every non-callback argument is a string, a number or a boolean.
- Callbacks: one arrow function in the callback slot, a parameter, no parameter or a `{name, description}` shorthand pattern,
  a body that is one expression or one `return`, no tool call inside. `map` returns an array of strings when its body is a string,
  the same array type when it returns its parameter, otherwise data.
- Member reads: `name` or `description` on an entry, `length`, an integer index, and on data the names of `PROPS` (now with
  `value` and `reason`, for the entries of `Promise.allSettled`). Optional chaining only on data and entries inside a chain.
- Also: `ALL_TOOLS` as a value; `JSON.parse(x)` with no reviver; `Object.keys(x)`; `Array.isArray(x)`; an array pattern of plain
  identifiers in a declaration; `for (const {name, description} of ...)`; a regular expression literal only as the receiver of
  `.test`, with flags among `gimsu`.
- `sort` reorders in place, so it is allowed only on the fresh array a call returns (`filter`, `map`, `slice`, `split`,
  `Object.keys`, `sort`), never on `ALL_TOOLS`, a variable or a member.
- Still denied: `reduce`, `forEach`, `flatMap`, `at`, `concat`, every mutator other than that `sort`, `then`, `call`, `apply`,
  `bind`, `toString`, `valueOf`, `constructor`, other `Object.*`, `Array.from`, `Reflect`, spread, `new`, classic `for`, `++`,
  `function`, `class`, `import()`, `x?.()` and computed `tools[...]`.
- `console` is not defined in the isolate (offline check below), so `console.log` stays denied and is not allowed.

Soundness (the invariant of v1 and v2 is kept: no value of an allowed cell is ever a function, every callee is fixed in syntax,
a false pass is impossible and a false stop is acceptable): by induction over the typed tree. Base values are plain data (the
entries of `ALL_TOOLS` were verified plain offline; tool results are JSON data, as before). A member read returns a name of
`PROPS`, `name`, `description`, `length` or an integer index, none of which is a function on a built-in prototype (a node test
covers every name, `value` and `reason` included). A method call uses a name from a closed table on a receiver whose type
allows it, and a node test calls every allowed name on a representative receiver and checks that the result is a primitive, a
fresh array or an element of the receiver, and that only `Array`, `String` and `RegExp` prototypes define those names. A
callback is an arrow only in the callback slot of a method that never returns or stores it, its parameters are typed from the
receiver, and cells cannot assign members, so `filter`, `map` and `slice` species cannot be changed. The only mutation is `sort`
on a fresh array. Implicit conversions reach only the built-in `toString` and `join` of data that holds no functions.
Type precision is not what the argument rests on: a value of the wrong runtime type can only reach another built-in method of
the closed set, throw, or return a primitive.

## Offline verification (Codex CLI 0.170.0, a fake Responses endpoint on loopback, a dummy key, no model call, no spend)

- The real Codex 0.170 isolate was run through the fake endpoint with one cell that reads `typeof console` and calls
  `console.log`. Result: `typeof console` is `undefined` and `console.log(...)` throws `ReferenceError: console is not defined`.
  The widening of the rule to `console.log` was conditional on `console` existing there; it does not, so it was not implemented
  and `console.log(...)` stays denied (`callee`).
- All five distinct real cells of the fourth and sixth probes pass `cell_denials` unchanged (verbatim, `<codex-home>` and
  `<launch>` placeholders as recorded).
- Unit tests (tests first): `tests.test_spec080_js_cells` 54, `tests.test_spec080_heldout_runs` 120,
  `tests.test_spec080_t010_run` 7, `tests.test_host_scan` 45, `tests.test_spec080_codex_sandbox` 49, all passing. The v1 and v2
  stops that v3 widened on purpose are listed in the test module (`V3_WIDENED`) and asserted to pass.
- Mutation checks (26 mutants of the checker): dropping the receiver type check, reading method names as values, adding `at`,
  `reduce` or `constructor` to a table or to `PROPS`, `sort` on an identifier, non-integer computed keys, `let` typed as an array,
  an arrow body that skips typing, arrow arguments on data methods, removing the pattern key restriction, a top-level
  `ReturnStatement`, dropping the `PROPS` check, a regular expression beyond `.test`, nested array patterns, `console.<any>`,
  optional chaining on arrays or outside a chain, a tool call inside a callback, `localeCompare` outside a comparator, skipped
  argument type checks, unrestricted regular expression flags, an unchecked comparator body, unchecked `Promise.all` elements,
  nested parameter reuse and typed `for-of` `let` variables were each killed by at least one test. Two mutants survive and are
  equivalent: the freshness name list for `sort` (the type of a call result already confines `sort` to calls that return a new
  array) and the regular-expression-as-value guard (a second check, `literal`, still denies it).

## Residual risk (not removed by v3)

An estimate of about 10 to 25 percent that some residual stop still occurs over 30 to 60 Codex sessions is a guess, not a
measurement. Shapes that stay denied and that a model may still write: `forEach` and `reduce`, classic `for` loops, spread,
`Array.from`, `new Set`, `Object.entries`, helper functions, computed `tools[name]` and `.then`, `text` with several arguments,
a top-level `return`, and `console.log`. A stop remains a possible result of the probe, not a skill result.

## Seventh probe

One seventh probe is **not** authorized by this record. It needs the owner's yes in chat and then the terminal yes line of
`scripts/spec080_t010_run.sh probe`. T010 stays unticked.

## Limits

- `executionAuthorization` is false; this record authorizes no run.
- The verification is offline and static: it shows that the rule accepts the recorded harmless cells and denies the known
  bypass families, not that no other bypass exists (the induction above is the argument; the mutation checks and tests are its
  evidence).
- The limits of the sixth-probe and fifth-probe records (open network, other mach services reachable, host-trust assumption,
  trust from the bundle file, `web__run`, unknown write locations, review surface, a stop remains a possible result) still hold.
