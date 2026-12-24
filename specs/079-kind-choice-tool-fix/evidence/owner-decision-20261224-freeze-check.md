# SPEC-079: where the v4 freeze is checked (2026-12-24)

This record has two parts that must not be read as one. The owner ratified a change of rule. How the rule is applied was decided by an agent.

## What the owner decided

The owner (jayanez, founder) gave an instruction on 2026-12-24 as a prompt file in a Claude Code session. Its decision 12 reads, in the original Spanish:

> 12. **Huellas congeladas.** Ratifico, con revisión de un Fable independiente y nota fechada: comprobar la congelación de SPEC-079 contra sus huellas registradas, con las enmiendas necesarias en SPEC-079, SPEC-090, SPEC-091 y `assurance.json`; la nueva semántica del analizador, su nombre de reglas en el esquema y los inventarios derivados de SPEC-069. Las cifras antiguas se conservan y se dice que no son comparables. No ratifico cambiar `FREEZE-v4.json`, los conjuntos de prompts ni un resultado ya medido.

Line breaks aside, nothing inside the quote was changed. The full instruction is transcribed in `docs/development/plans/beta-owner-delegation-20261224.md`, which a separate pull request adds; that pull request merges before this one. This record applies the first clause only (checking the SPEC-079 freeze against its recorded digests, with the amendments that needs). The analyzer semantics, the schema rule name and the SPEC-069 inventories of the same decision are other tracks and are not touched here.

## What the agent decided

Decided by the tech lead agent under the owner's delegation of 2026-12-24. The design and the code are the work of an agent (Claude Fable 5.2). They are not the owner's design, and the owner has not read them. The text below is the agent's reading of "contra sus huellas registradas".

**The rule.** `prompts/FREEZE-v4.json` binds 14 files by sha256.

- Nine are what a run reads from the checkout: `evaluation-protocol.md`, `prompts/v4-test.json`, `scripts/spec079_build_v4.py`, `scripts/spec078_build_set.py`, `scripts/spec078_gate0.py`, `evidence/gate0-v4-report.json`, `scripts/spec069_scoring.py`, `scripts/spec069_fixture_workspace.py` and `agent_braid/lightning_heldout_v2.py`. They are compared with the working tree, as before.
- Five are product files: `agent_braid/tooling_mcp.py`, `agent_braid/analysis.py`, `agent_braid/units.py`, `agent_braid/analyze_work_schema.py` and the analyze skill `integrations/agent-braid/skills/agent-braid-analyze/SKILL.md`. A v4 run never reads them from the checkout. It measures the plugin built from the pinned commit `331a384e` (OD-D). They are now compared with the recorded digests inside that built plugin, before any host starts, and the working tree copies are not compared.

**Why.** Before this change, any product fix on `develop` in one of the five files broke the freeze check, although the fix cannot change what a v4 run measures. The pilot and the beta need such fixes. The recorded digests are those of the pinned commit, so the place where they can be true is the build of that commit.

**Evidence.**

- The five recorded digests equal the bytes Git holds at `331a384e` (`tests/test_spec079_boundaries.py`, `test_the_recorded_digests_are_the_bytes_of_the_pinned_commit`).
- A build with a changed module, a changed bundled or packaged skill, a missing runtime or a missing provenance entry is refused (`BuiltPluginTests`; `tests/test_spec079_runner.py`, the two `test_a_real_run_...` tests).
- A changed protocol, split, builder, Gate 0 or scorer file still refuses (`test_negative_control_an_edited_protocol_split_or_scorer_file_breaks_the_freeze`, `test_negative_control_an_edited_bound_file_refuses_the_run`).
- An edit of all five product files in the working tree leaves the check holding and the record unrewritten (`test_a_product_edit_in_the_working_tree_leaves_the_freeze_holding`).

**How to undo it.** Revert the commits of this pull request. The record, the prompt sets and the results were not changed, so nothing else needs restoring. After a revert, the working-tree check refuses again as soon as one of the five files differs from its recorded or amended digest.

## What did not change

- `prompts/FREEZE-v4.json` (sha256 `11193a6a97bce33eb0a66f64534983eb6b80e42d08c688fa4b256a3c528f36bd`), its commit and its anchor `FREEZE_SHA256` in `agent_braid/lightning_heldout_v4.py`.
- The v4 prompt set, every earlier prompt set and the closed SPEC-069 and SPEC-078 freeze records.
- Every measured result. No run was made and no quota was spent for this change. v4 is not reused.
- The dated amendment of 2026-11-29 in `AMENDMENTS` ([record](owner-decision-20261129-refreeze.md)). Its two skill digests are still the ones the scored-once rule and the SPEC-090 `arms.json` accept. It no longer gates the working tree.
- `tests/test_spec091_levers.py` and `tests/test_lightning_runner.py`.
- SPEC-079 tasks. T009 and T010 stay open. No threshold changes.

## What was amended

Code: `scripts/spec079_freeze.py` (`PRODUCT`, `built_problems`, `check_built`; `check_freeze` and `boundary_problems` leave product files out), `agent_braid/lightning_heldout_v4.py` (`check_built`), `agent_braid/lightning_runner.py` (a pinned run calls `check_built` on its build and no longer applies `check_skill` to the checkout), `scripts/spec090_pilot.py` (`check_arms`).

Requirement texts, each as a dated addition that leaves the original sentence in place:

| File | Text |
|---|---|
| `specs/079-kind-choice-tool-fix/spec.md` | New item "Where the freeze is checked (2026-12-24)" and a forward pointer on the 2026-11-29 item; dated additions under REQ-008 / SC-011 and REQ-011 / SC-014 |
| `specs/079-kind-choice-tool-fix/assurance.json` | REQ-008 text and its SC-011 `then`; REQ-011 text |
| `specs/090-lightning-evaluation-v2/spec.md` | Dated note on the T001 arms decision |
| `specs/091-invocation-gate/spec.md` | Dated addition under REQ-023 |
| `specs/091-invocation-gate/plan.md` | Dated note on the "Read only" line of the technical context |
| `specs/091-invocation-gate/assurance.json` | REQ-023 text; five evidence entries of `tests/test_spec091_boundaries.py` (new sha256 and a re-run note) |

Tests: `tests/test_spec079_boundaries.py`, `tests/test_spec079_runner.py`, `tests/test_spec090_boundaries.py`, `tests/test_spec090_pilot.py`, `tests/test_spec090_stop_check_2.py`, `tests/test_spec091_boundaries.py`, and the fixture `tests/fixtures/spec079/analyze-skill-20261129.txt` (the analyze skill as the 2026-11-29 amendment left it, sha256 `c1c9c5e8a5bd9b3dc18cbfd12d220541f3e40559065860c4dcdc14978310fa41`, so those tests no longer depend on the canonical file).

REQ-011 narrows in one respect, and that is a change of a measurement rule: the analyze skill is also bound by the closed SPEC-078 `FREEZE-v3.json`, and the working-tree boundary check no longer compares it. That record keeps its digest. A v3-test run already refused since 2026-11-29, and v3 is closed.

## Known limits

1. **The layout was read, not built.** The check looks for `runtime/<platform>/lib/python3.12/site-packages/agent_braid/<module>.py`, for the bundled skill at `agent_braid/tooling_assets/skills/agent-braid-analyze/SKILL.md` in the same place, for `skills/<packagedName>/SKILL.md`, and for `skillNaming.skills[]` in `provenance.json` with `canonicalName`, `packagedName`, `canonicalSha256` and `packagedSha256`. These were verified by reading `scripts/build_native_plugin.py` and `build_support.py` at the pinned commit. No plugin was built from the pinned commit for this change, because the build needs Python 3.12 and downloads runtimes. A test reads those two files from Git at the pinned commit and asserts the strings the constants depend on (`test_the_layout_constants_are_the_ones_the_pinned_builder_writes`). Every other test uses trees that the test helper builds from the same constants. The first real v4-style build is therefore the first end-to-end proof. If the layout were wrong, the failure would be a refusal, not a silent pass.
2. **Bytecode is not compared.** The check hashes the `.py` sources. The build also precompiles them (`prepare_bytecode`, checked-hash `.pyc` files). A `.pyc` whose header carries the right source hash and whose code differs would be loaded and not seen by this check.
3. **The packaged skill is tied to the build's own provenance.** The build rewrites the skill a host loads (SPEC-054), so its bytes never equal the record. The check requires the provenance to name the recorded digest as the canonical one, and the packaged file to be the one that provenance names. A rewrite of the packaged skill together with its `packagedSha256` is not seen. The bundled canonical copy in each runtime is compared with the record directly. The test suite asserts this limit instead of hiding it.
4. **What is inside the trust boundary.** The check guards against measuring a build that is not the pinned one by mistake: a wrong commit, a stale cache, a changed builder output. It does not defend against someone who can write to the build directory between the build and the run.
5. **Three tests need the pinned commit in the clone.** `test_the_recorded_digests_are_the_bytes_of_the_pinned_commit`, `test_the_layout_constants_are_the_ones_the_pinned_builder_writes` and `test_a_real_run_accepts_the_bytes_of_the_pinned_commit_and_refuses_one_changed_file` skip when `331a384e` is absent. The commit is an ancestor of `develop`, and every checkout step in `.github/workflows/validate.yml` uses `fetch-depth: 0`, so they run in CI as configured on this date. `test_the_pinned_commit_is_here_when_the_clone_is_complete` fails in a complete clone that lacks the commit. In a shallow clone the three tests skip and only the synthetic refusals run.
6. **SPEC-090 `arms.json` after the skill moves on.** While the canonical skill is the one `arms.json` names, the arms are rederived from it and compared. Once the skill has changed, `check_arms` accepts `arms.json` only as the bytes `prompts/pilot/FREEZE.json` records, and still requires its canonical digest to be one the v4 freeze accepts. The pilot `FREEZE.json` has no sha256 anchor in code, so an edit of both files together that keeps an accepted canonical digest passes `check_arms`. A real pilot run is still refused unless those files equal `origin/develop` (`scripts/spec090_pilot_run.py`). On this date the files hold sha256 `747c2ed39dc65376daa99f9ce3cc6a91575a78dd3002228f833733583f4b742f` (`FREEZE.json`) and `4f9fb18fd52d8e61df36c283f5b2759077ccd9108906fab30436edf3170cf01a` (`arms.json`).

## Review

Decision 12 ratifies the change "con revisión de un Fable independiente". The instruction also requires that a change of a measurement rule passes first through an independent agent that tries to refute it.

- An independent agent (Claude Fable 5.2) that did not write the change reviewed it on 2026-12-24. It did not refute the rule. It read the builder at the pinned commit and found the layout to match. It returned two blocking findings (the work was not committed; this record was missing), two important ones (limits 1 to 3 were not stated and no test read the pinned builder; the SPEC-091 plan still contradicted the REQ-023 amendment) and three minor ones (limits 5 and 6; the forward pointer in the 2026-11-29 item). All seven are addressed in this pull request.
- This record does not claim a second review. The merge rule of the instruction applies: the corrected diff is reviewed again by an independent agent, and the pull request merges only without blocking findings. That outcome is recorded on the pull request.

`executionAuthorization` stays false. This record authorizes no run, activates nothing and marks no human evidence as obtained.
