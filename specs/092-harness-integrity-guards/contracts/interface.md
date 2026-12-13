# SPEC-092: Interface contract (draft)

Status: draft for the T001 review. Bounds are provisional (OD-3).

## `agent_braid.harness_guards` (format `braid-harness-guard/v0.1`)

Every function returns a canonical dict with `format`, `executionAuthorization: false`
and either `decision` (`allow` | `deny`) with `reason`, or `findings`.

- `integrity_guard(event) -> dict` — G1. Input: a modeled `PreToolUse` event
  (`tool`, and `path` or `command`). Deny reasons: `protected-config`,
  `protected-verifier`, `protected-corpus`, `protected-baseline`, `no-verify`,
  `force-push`, `hard-reset`, `broad-kill`. Each deny carries `alternative`, a fixed
  sentence. Protected path patterns and the command deny list are module constants
  listed in the module docstring.
- `hidden_unicode(text) -> dict` — G2. Classes: `zero-width`, `bidi-control`, `tag`.
  Finding: `{class, codepoint, offset}`. Returns `scrubbedSha256` and `scrubbedText`
  only when the caller passes `return_text=True`. Bound: 1 MiB of text.
- `FactGate` — G3. `FactGate().decide(event) -> dict`; state per session in the
  object; target classes `source`, `test`, `config`, `docs`; required fact keys per
  class are module constants. Deny reason `facts-required`. Bound: 4,096 targets.
- `stop_check(turn) -> dict` — G4. Input: `{text, stopHookActive, requireReport,
  requireEvidence}`. Reasons: `chat-question`, `missing-report`, `missing-evidence`;
  never blocks when `stopHookActive`.

## `agent_braid.harness_context` additions

- `admit_skill(request, skills) -> dict` — G5. `skills`: list of `{name,
  description}`. Output `{outcome: admitted|abstained, skill?, score, runnerUp,
  reason?}`. Constants `FLOOR`, `MIN_TERMS`, `MARGIN`; reasons `below-floor`,
  `too-few-terms`, `near-tie`, `no-skills`.
- `context_checkpoint(session_state, used, window) -> (state, entry|None)` — G6.
  Thresholds `0.90`, `0.96`; `entry` is an experience entry with trust state
  `quarantined`.

## `agent_braid.harness_config_lint` (format `braid-harness-config-lint/v0.1`)

- `lint_paths(paths) -> dict` — G7. Rules: `broad-allow`, `bypass-permissions`,
  `injection-phrase`, `secret-like`, `hook-unpinned-command`. Finding `{rule, path,
  line, matchSha256}`. Refusals: `input-unreadable`, `symlink`, `input-too-large`
  (1 MiB per file, 256 files).
- `hook_fingerprint(hooks_json_bytes) -> str` — SHA-256 over canonical
  `(event, matcher, sha256(command))` triples.

## Records

No new persisted record format except the G3 trial registration and result under
`specs/092-harness-integrity-guards/evidence/`.
