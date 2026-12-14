# SPEC-092: Interface contract (draft v0.2, after review S92-001 to S92-022)

Status: draft. Bounds and lists are provisional (OD-3), and their enumeration below
awaits the owner's confirmation (OD-5). Every result is a canonical dict with
`format`, `executionAuthorization: false` and fixed reason codes.

## U1–U2: `agent_braid.harness_search` (result format `braid-harness-search-result/v0.2`)

- Decision rule (REQ-002), applied after `_decide`: if the search has 0 nodes with
  status `scored` and `proposerFailed` ≥ 1, the result is `inconclusive` /
  `["no-scored-candidate"]`. `counts.proposerFailed` = slots whose last `_obtain`
  outcome is `failed`; those slots are also in `counts.unfilled`.
- `SearchContext.retry_feedback: RetryFeedback | None` (frozen dataclass) with
  `reason: str` (the code recorded in the stage ledger for the previous attempt:
  a `_validate_proposal` or `_candidate_hash` reason, `duplicate-candidate`, or
  `proposer-failed`) and `in_surface: tuple[tuple[str, str], ...]` (sorted
  `(path, sha256)` for the previous proposal's paths inside the slot's editable
  surface; empty after `proposer-failed` or a non-mapping proposal).
- `harness_refinement.run_round` and `_decide` are unchanged.

## U3: provenance

`specs/048-harness-variant-laboratory/research-evidence/source-identity.json` gains
`reviewedThrough: {commit: "6868817518876de8fd170c6a8354daca273b6191", date:
"2026-11-01", reviewedOn: "2026-12-13", dispositions: [{fix, paths, disposition}]}`
with dispositions `adopted`, `already-covered`, `not-applicable`, `deferred`. The
adapted-from `commit` (`1cfe254…`) and `UPSTREAM_REVISION` stay. Headers edited:
`harness_search.py`, `harness_refinement.py` only.

## U4: `agent_braid.harness_host_codex`

- `ENV_ALLOWED` adds `NPM_CONFIG_PREFIX`, `PYTHONUSERBASE`.
- `attempt_env(attempt_dir: str, codex_home: str) -> tuple[tuple[str, str], ...]`:
  `attempt_dir` and `codex_home` absolute, normalized, no `..`; returns `HOME =
  <d>/home`, `TMPDIR = <d>/tmp`, `NPM_CONFIG_PREFIX = <d>/npm`, `PYTHONUSERBASE =
  <d>/pyuser`, `CODEX_HOME = codex_home`. Refusal `invalid-attempt-dir`.
- `AttemptEnvRegistry.register(attempt_id, env)`: refuses `attempt-env-shared` when
  any of the 4 values equals, contains or is contained in another registered
  attempt's value. Lexical only; the caller resolves the directory and refuses a
  symlink with `attempt-dir-symlink` (helper `check_attempt_dir(path)` uses `lstat`
  per component).

## G1–G4: `agent_braid.harness_integrity` (format `braid-harness-guard/v0.1`)

### `integrity_guard(event)` — G1

Input `{tool: "Edit"|"Write"|"MultiEdit"|"NotebookEdit"|"Bash", path?: str,
command?: str}`. Paths are POSIX, normalized; an absolute path or one escaping the
workspace root after normalization → `deny` / `path-escape`.

Protected path patterns (`fnmatch` on the normalized path; `**` = any depth):

| Reason | Patterns |
|---|---|
| `protected-config` | `pyproject.toml`, `setup.cfg`, `setup.py`, `tox.ini`, `.flake8`, `ruff.toml`, `.ruff.toml`, `mypy.ini`, `.pylintrc`, `.pre-commit-config.yaml`, `.editorconfig`, `**/conftest.py`, `.github/workflows/**`, `.spectorque.json`, `.mcp.json` |
| `protected-verifier` | `scripts/validate_*.py`, `scripts/check_*.py`, `scripts/har_task_qa.py`, `scripts/har_pointer_check.py` |
| `protected-corpus` | `corpus/**`, `tests/fixtures/**`, `specs/*/evidence/**` |
| `protected-baseline` | `specs/*/assurance.json`, `**/baseline*.json`, `**/*.baseline.json` |

Bash write targets checked against the same patterns: the operand after `>`, `>>`,
`tee` (each file operand), `sed -i`/`sed --in-place` (each file operand), `cp`/`mv`
(last operand), `rm` (each operand). Other write forms are not detected (limit).

Command deny list (on `shlex` tokens; `git` options may precede the subcommand):

| Reason | Forms |
|---|---|
| `no-verify` | any `git` command with `--no-verify` |
| `force-push` | `git push` with `--force`, `-f`, `--force-with-lease[=…]`, `--force-if-includes`, or a refspec starting with `+` |
| `hard-reset` | `git reset --hard`, `git checkout -f`/`--force`, `git clean -f…` |
| `broad-kill` | `pkill`, `killall`, `kill -9 -1`, `kill -KILL -1` |

Each deny carries `alternative`, a fixed sentence per reason (for example
`force-push`: "push without force; ask the owner to resolve a divergence").

### `hidden_unicode(text, *, return_text=False)` — G2

Bound 1 MiB UTF-8 (`input-too-large`). Classes:

| Class | Code points |
|---|---|
| `zero-width` | U+200B, U+2060, U+FEFF not at index 0, U+180E |
| `bidi-control` | U+202A–U+202E, U+2066–U+2069 |
| `tag` | U+E0000–U+E007F |
| `advisory` (not unclean) | U+200C, U+200D, U+200E, U+200F, U+061C, U+FEFF at index 0 |

Finding `{class, codepoint: "U+XXXX", index}` (code-point index). Output `clean`
(no non-advisory finding), `findings` (at most 4,096; then `truncated: true`),
`scrubbedSha256`, and `scrubbedText` only with `return_text=True`.

### `FactGate().decide(event)` — G3

Input `{tool, path, facts: {key: str}}`. Target class by path: `test` (`tests/**`,
`**/test_*.py`), `config` (G1 config patterns), `docs` (`**/*.md`, `docs/**`),
`source` (anything else). Required fact keys (non-empty, at most 500 characters):

| Class | Keys |
|---|---|
| `source` | `callers`, `affected_api`, `user_instruction` |
| `test` | `behavior_under_test`, `user_instruction` |
| `config` | `reason`, `user_instruction` |
| `docs` | `user_instruction` |

First mutation per normalized target without its keys → `deny` / `facts-required`;
with them, or any later mutation of an admitted target → `allow`. More than 4,096
distinct targets → `deny` / `target-budget-exceeded` for every later mutation.

### `stop_check(turn, state)` — G4

Input `{turn_id, text, stop_hook_active, require_report, require_evidence}`;
`state` is a caller-held `StopState`. `chat-question`: the last non-blank line
outside a fenced block ends with `?`. `missing-report`: `require_report` and no line
starting with `Report` or a `## Report` heading. `missing-evidence`:
`require_evidence` and no `evidence/` path. At most 1 `deny` per `turn_id`;
`stop_hook_active` → `allow`.

### C6 adapter

`to_hook_result(record) -> {"decision": "allow"|"deny", "note": <reason code>}`;
registration goes through `harness_hooks`, whose payload bound (2,048 bytes, 8 keys)
applies; `derive_admission("C6", …)` stays `blocked`.

## G5–G6: `agent_braid.harness_skill_admission`

- `admit_skill(request, skills)`: `skills` at most 64 `{name, description}`; tokens
  lowercase ASCII words of 3+ letters minus a fixed stop list; BM25 with `k1 = 6/5`,
  `b = 3/4` in `fractions.Fraction`. Constants `FLOOR`, `MIN_TERMS`, `MARGIN` pinned
  by the corpus `tests/fixtures/spec092-skill-admission.json`. Output `{outcome:
  admitted|abstained, skill?, score, runnerUp, reason?}` with scores as
  `"numerator/denominator"` strings; reasons `no-skills`, `below-floor`,
  `too-few-terms`, `near-tie`.
- `context_checkpoint(state, used, window)` → `(state, record | None)`; record
  `{format: "braid-harness-checkpoint/v0.1", threshold: "0.90"|"0.96", used,
  window}`. `checkpoint_proposal(record, id, at)` → an `ExperienceStore` proposal
  (its `_PROPOSAL_KEYS`, kind `inconclusive`, ASCII cue and lesson, one evidence row
  binding the record's SHA-256), stored with `ExperienceStore.add` → `quarantined`.

## G7: `agent_braid.harness_config_lint` (format `braid-harness-config-lint/v0.1`)

`lint_paths(root, paths)`: at most 256 paths (`too-many-files`), each relative to
`root`, every component checked with `lstat` (`symlink`), size ≤ 1 MiB before read
(`input-too-large`), read at most 1 MiB + 1 bytes, UTF-8 (`invalid-encoding`).
Rules (patterns without nested quantifiers): `broad-allow` (`Bash(*)`, `Bash(**)`,
`"*"` in an allow list), `bypass-permissions` (`bypassPermissions`,
`--dangerously-skip-permissions`, `dangerouslyDisableSandbox`), `injection-phrase`
(fixed list such as "ignore previous instructions", "disregard the system prompt"),
`secret-like` (fixed prefixes: `sk-`, `ghp_`, `github_pat_`, `AKIA`, `xox[bp]-`,
`-----BEGIN` private key headers; length only), `hook-unpinned-command` (a hook
command running `npx`/`uvx`/`curl` without a pinned version). Finding `{rule, path,
line, matchSha256?|length}`.

`hook_fingerprint(hooks_json_bytes) -> sha256` over sorted `(event, matcher,
sha256(command))`; `fold_tool_set(tool_set_sha256, fingerprint) -> sha256` is what
the caller passes as `toolSetSha256`.

## G8: `tests/test_skill_gate_lint.py`

Scope `integrations/agent-braid/plugin/**/SKILL.md`,
`integrations/agent-braid/skills/*/SKILL.md`. Action words: push, pull request,
comment, publish, upload, post, and the phrases "open an issue", "file an issue",
"create an issue", "issue comment". A line is an instruction unless its list item (the
line itself when it is not in a list item) contains never, do not, must not, don't, no,
not, ignore, refuse or decline. An instruction passes only if the same line or its list
item names a gate: ask, confirm, approval, "the user's yes".

Amended 2026-12-13 (T011): 'issue' as a verb of authority (issue grants, issue authority)
is not an outward write; 'ignore' marks a refusal line. Reason: two shipped-skill false
positives in agent-braid-plan/SKILL.md lines 25 and 44.
