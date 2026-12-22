# ADR 0049: Additive read-only forms of the harness CLI for a skill-driven surface

- **Status:** Accepted — founder decision 2026-12-19 (chat answer: "Accept ADR 0049 (Recomendado)"); implementation in SPEC-080 T017.
  ([record](../../specs/080-harness-skill-every-host/evidence/owner-decisions-20261219c-p6-cycle2.md)); this ADR authorizes no code,
  run or release.
- **Date:** 2026-12-19
- **Deciders:** Juan Antonio Yáñez García (founder)
- **Constitutional articles:** 0, 5, 13, 14, 15, 20
- **Specification:** [SPEC-080](../../specs/080-harness-skill-every-host/spec.md) (REQ-011, task T017)

## Context

ADR 0044 made the harness reachable through one read-only skill over the eight read commands of the CLI. The T010 measured run
missed the OD-3 target ([verdict](../../specs/080-harness-skill-every-host/evidence/t010-verdict-20261219.md)). Reading the cycle 1
record against the code shows three gaps in the read surface itself, which pushed models to explore with `ls`, `find` and `cat`:

- `harness status` requires a journal manifest `--sha256` and an `--attempt-id`, and no read command exposes either, so a prompt
  that names only a run directory cannot be answered through the harness.
- `harness evidence` takes a spec directory that contains `tasks.md`, while a prompt named `./evidence`.
- `harness registry-status` needs a path, and the held-out fixture had no registry to point at.

These are defects of the read surface for an agent that has only the launcher. They are not defects of the read-only boundary.

## Decision

Add three read-only, additive forms to the harness CLI, with no change to the existing forms or to what any command may do:

1. **`harness status <run-dir>`.** It finds `manifest.json` and `journal/` in the run directory, computes the manifest SHA-256
   itself, and reads the attempt id when exactly one exists. With zero or several attempts it refuses (`refused:
   attempt-ambiguous` lists the ids). An optional `--attempt-id` selects one. Its output carries `manifestTrust:
   "self-computed"`. The four-argument form is unchanged and keeps its supplied hash.
2. **`harness evidence <dir>`.** It accepts a spec directory or that spec's `evidence/` subdirectory. The directory resolves to its
   parent only when it is named `evidence`, lacks `tasks.md` and the parent has it; the output reports `resolvedSpecDir`. Anything
   else keeps the existing stable refusal.
3. **`harness registry-status` with no argument.** It looks only in the current directory for the default registry file name or
   names the profile code already uses. If none exists the output is `status: none-found` with the paths searched. It never walks
   up the tree and never looks in a home directory.

`executionAuthorization` is `false` on every output of every form. No form reads outside the directory it is given (or the current
directory), writes, launches, grants, promotes or changes consent.

## Alternatives considered

- **Skill text only.** Telling the model to use the existing forms cannot work for `status`, whose required hash and attempt id are
  not observable by any read command. Rejected for that form; the skill rewrite (T018) is still needed for the other behavior.
- **Relax the scorer for `ls` and `cat`.** Rejected: the scorer defines conformance to the skill's command contract, and widening
  it after a miss would tune the measurement to the result (REQ-011 forbids it).
- **A new MCP tool for these views.** Rejected by ADR 0043 and ADR 0044 decision 3.
- **Require the caller to pass a supplied hash.** Safer for provenance but it is the gap itself: no read command yields the hash.

## Consequences

- **Positive:** a prompt that names a run directory, an `evidence/` directory or no path can be answered by one launcher call,
  and each form refuses with a stable code instead of inviting a search.
- **Negative:** a self-computed manifest hash is weaker trust than a supplied one. It shows only that the manifest read is
  internally consistent with what was hashed now, not that it is the manifest a run recorded. Output says so with
  `manifestTrust: "self-computed"`, and a supplied `--sha256` stays available and stronger.
- **Compatibility:** additive. Existing invocations and outputs are unchanged; rollback is reverting the change in T017.
- **Security:** read-only by construction and bounded to the directory given or the current directory. The CLI's own limits
  remain the guard; a host model can still run any command by hand, as ADR 0044 records.
- **Research:** engineering only. Whether these forms and the revised skill reach the OD-3 target is the hypothesis REQ-011
  tests; a miss is a negative result.

## Validation

SPEC-080 T017 tests, with a mutation control per form: the happy path of each form, an ambiguous attempt, a missing manifest,
`evidence` through the subdirectory and a subdirectory without `tasks.md`, `none-found`, and a parent registry that is not read;
`tests/test_harness_cli_telemetry.py` and `tests/test_harness_skill.py` re-checked. The decision is revisited if a later cycle
shows that the self-computed trust misleads a reader.

## References

- [ADR 0044](0044-harness-portability-tiers-skill-surface.md), [ADR 0043](0043-harness-mcp-readonly-surface.md)
- [SPEC-080](../../specs/080-harness-skill-every-host/spec.md) REQ-011, SPEC-049 (harness read views)
- [Owner decisions 2026-12-19](../../specs/080-harness-skill-every-host/evidence/owner-decisions-20261219c-p6-cycle2.md)
