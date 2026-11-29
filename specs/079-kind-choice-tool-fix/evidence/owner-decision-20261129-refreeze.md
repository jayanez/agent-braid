# SPEC-079 owner decision: dated re-freeze of the v4 analyze skill (2026-11-29)

Asked interactively in the orchestrator session on 2026-11-29, after an explanation of the trade-off. The owner (jayanez) chose the recommended option. The answer was given in that session; there is no PR comment for it.

| Question | Answer | Meaning |
|---|---|---|
| "¿Qué hacemos con el PR #1659 …, bloqueado por el freeze v4 de SPEC-079?" | "Re-freeze fechado ahora (Recomendado)" | Record a dated owner decision in SPEC-079 that allows the SPEC-080 T014 front-matter change of the analyze skill (not the skill body, not the tool), update the freeze and the SPEC-079 tests, and merge [#1659](https://github.com/jayanez/agent-braid/pull/1659) before the SPEC-090/091 noise pilots freeze their "shipped build" arms. |

Rationale given with the question: the v4 run (T008) already ran on 2026-11-27 ([#1743](https://github.com/jayanez/agent-braid/pull/1743)) and v4 is never reused; T009 classifies saved, redacted transcripts, which do not depend on the current skill bytes.

## What changes

One bound file, one line of its front matter:

- Path: `integrations/agent-braid/skills/agent-braid-analyze/SKILL.md`
- Change: the top-level front-matter line `license: CC-BY-SA-4.0` becomes `metadata:` followed by `  license: CC-BY-SA-4.0` (SPEC-080 T014, REQ-005).
- sha256 before (frozen in `prompts/FREEZE-v4.json`, develop `331a384e`, #1643): `8fb7c5cd75004b85a7064c69abc718c15ee50db580c648d3c06e80721409002f`
- sha256 after: `c1c9c5e8a5bd9b3dc18cbfd12d220541f3e40559065860c4dcdc14978310fa41`

Undoing that move restores the frozen bytes exactly (`tests/test_spec079_boundaries.py`, `AmendmentTests`).

## What does not change

- The skill body.
- The tool contract `agent_braid/tooling_mcp.py` and every other file the v4 freeze binds, including `evaluation-protocol.md`, the v4 prompt set `prompts/v4-test.json` and the Gate 0 report.
- `prompts/FREEZE-v4.json` itself, its commit `331a384e` and its anchor `FREEZE_SHA256` in `agent_braid/lightning_heldout_v4.py`.
- The closed SPEC-069 and SPEC-078 freeze records. The SPEC-078 `FREEZE-v3.json` record binds the same frozen skill digest. This amendment supersedes it for that one path, as v3 superseded the v2 freeze for the same skill. A v3-test run would now refuse, and v3 is closed.
- The measured arm. A v4 run builds the plugin from the pinned commit `331a384e` (OD-D), so it still measures the frozen skill. It records the frozen skill digest as its candidate, and the once-per-arm check refuses a second v4 run whichever accepted digest the checkout holds (`lightning_runner.run`, `tests/test_spec079_runner.py`). The REQ-012 shadow check reads real sessions on the pinned build.

## How it is recorded

The amendment is a dated, append-only entry in `AMENDMENTS` in `scripts/spec079_freeze.py`, with date, owner, path, old and new digest, this record and the reason. `check_freeze` (in the freeze script and in `lightning_heldout_v4`) and `check_skill` accept a bound file only at its frozen digest or at a digest the amendments chain from it. Any other edit of a bound file still refuses the run, and an amendment that does not follow the freeze is refused. Because the amendment binds content hashes, not a commit, it lands in the same PR as the change (#1659). No freeze is written on a PR branch.

SPEC-079 tasks are not ticked. T009 and T010 stay open. No scope, threshold or scientific claim changes.
