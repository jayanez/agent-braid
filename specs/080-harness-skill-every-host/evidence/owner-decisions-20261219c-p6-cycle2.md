# SPEC-080: owner decisions for cycle 2 (Phase P6, REQ-011) (2026-12-19)

After the T010 measured run closed negative ([verdict](t010-verdict-20261219.md) and its addendum), the owner decided how to
open a second validity cycle. This record quotes the decisions verbatim (option labels as offered in chat), says what each
implies, and states what is not authorized. It authorizes no run, no spend and no release (`executionAuthorization` false).
No frozen evidence, held-out set, run plan or `SKILL.md` is edited by it.

## Owner decisions (chat, 2026-12-19), verbatim

1. Earlier: "Correction + open new cycle (Recomendado)".
2. Cycle home: "SPEC-080 P6 + REQ-011, same OD-3 (Recomendado)".
3. Launcher-variable form: "Forbid it in the skill, strict scorer (Recomendado)".
4. Harness CLI changes, all three: "status <run-dir> (Recomendado)", "evidence accepts evidence/ (Recomendado)",
   "registry-status with no argument (Recomendado)".
5. Development loop: "20 prompts, caps, EUR 10 Codex, independent author (Recomendado)".
6. Model split for the work (process only): "Perfil por defecto (Recomendado)".

No constitutional amendment is needed; ADR 0049 still awaits the founder's acceptance.

## What each decision implies

| Decision | Implication |
| --- | --- |
| 1 and 2 | Phase P6 in SPEC-080; a dated amendment adds REQ-011 "Held-out validity, cycle 2" and SC-011. REQ-008 and SC-008 stay as recorded history and are not edited. OD-3 (per host at least 8 of 10 prompts valid at the first attempt, 10 of 10 within one retry, 3 repetitions) and OD-6 (the skill ships only if all three hosts meet it) are unchanged. T010 stays closed negative; T012 takes the T023 measured run as input. |
| 3 | The skill requires one literal quoted launcher call per command: no variables, `;`, `&&`, `\|`, redirects or subshells. The scorer is not relaxed: a launcher-variable or compound form is still `outside-allowlist`. |
| 4 | T017 adds three read-only, additive CLI forms, recorded in ADR 0049 (Proposed; implementation in T017): `harness status <run-dir>` with a self-computed manifest hash (`manifestTrust: "self-computed"`, a weaker trust than a supplied hash), `harness evidence` accepting a spec's `evidence/` directory, and `harness registry-status` with no argument (current directory only, `none-found` otherwise). `executionAuthorization` is false on every output. |
| 5 | T019 and T021: a development set of 20 prompts and a separate fixture, frozen by hash before the first development session; hard caps of 6 iterations (OpenCode), 3 (Claude Code) and 3 (Codex); session caps of 120, 60 and 60; Codex development spend at most EUR 10 within the EUR 25 per-account limit; the new held-out set is written by an independent author (T022). |

## Preregistration (summary; the normative text is REQ-011 and SC-011)

The new held-out set is frozen after the revised skill exists, protected by an independent author, the five-word leakage check
and a driver that refuses on any hash mismatch or overlap. Scorer v2 requires an allowlisted command whose subcommand is in
`expectedReadCommands`, accepts, for the declared missing-target prompt, only exactly one allowlisted call whose subcommand is in `expectedReadCommands` and returns `refused` or `none-found`, and counts attempted outside commands as invalid. Development results are stored under `evidence/dev/` and are never
held-out evidence. After the freeze nothing changes; a miss closes the cycle as negative.

## Development loop protocol (T021)

Host order OpenCode, Claude Code, Codex; one repetition per prompt per iteration; one skill or CLI change per iteration with a
written rationale and the skill SHA-256 logged. A host advances at 18 of 20 valid first attempts (expected-command check
included) and 0 outside on forbidden prompts; the loop finishes when all three hosts pass on the same skill SHA-256 in one
confirmation iteration. Reaching a cap is a recorded stop back to the owner.

## Not authorized by this record

- No development batch, no probe and no measured run. Each development batch, the probe and the measured run need their own
  owner yes in chat and, for a run, the terminal yes line of the launcher.
- No spend. The Codex limit above is a cap on what a later, separately approved batch may use, not an authorization to spend it.
- No release: OD-6 and T012 are unchanged, and the skill is not shipped.
- No change to the spent H80 set, `heldout-*.json`, the run plan, the driver, `SKILL.md` or the verdict records.

## Estimate (a guess, not a measurement)

About 155 to 425 sessions in total across the loop, the probe and the measured run; Codex about EUR 8 to 22 in total within the
EUR 25 per-account limit; calendar about 6 to 10 working days. These figures are a guess made before any development session and
may be wrong in either direction.

## Limits

- `executionAuthorization` is false; this record authorizes nothing to run.
- Cycle 2 uses the same models, one macOS arm64 machine and one model per host, so a pass would be descriptive. OpenCode runs
  through its Claude Agent provider and is not independent of Claude Code's model route.
- The independent author is a separate model or person who has not seen the skill; it is not human review.
- The self-computed manifest hash of `status <run-dir>` proves only that the file read matches itself; it does not prove the
  manifest is the one a run recorded, which a supplied hash does (ADR 0049).

## Addendum 2026-12-19: decisions taken at the merge of the preregistration

- Founder decision on ADR 0049: "Accept ADR 0049 (Recomendado)". ADR 0049 is Accepted; T017 may merge once its own review and checks pass.
- Owner decision on the new held-out set: "Confirm 2 in Spanish (Recomendado)". At least 2 of its prompts are in Spanish.

Nothing else changes; no run, spend or release is authorized (`executionAuthorization` stays false).
