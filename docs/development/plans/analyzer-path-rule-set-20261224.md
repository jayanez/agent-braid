<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Analyzer rule set `path-overlap-footprints-v2`: dated note of 2026-12-24

Written by a model agent (Claude Fable 5.2) that also wrote the change. It is engineering evidence, not an owner statement.
Decision 12 of the owner's instruction of 2026-12-24 ratifies the new analyzer semantics, its rule-set name in the schema
and the derived SPEC-069 inventories, on two conditions: review by an independent model agent, and a dated note saying that
earlier figures stay and are not comparable. This file is that note. The independent review belongs to the pull request and
is not claimed here. `executionAuthorization` stays false; nothing here activates, promotes or releases anything.

## 1. What the analyzer does now

`agent_braid/analysis.py` writes `ruleSet: path-overlap-footprints-v2` and compares resources with
`agent_braid/footprint_overlap.py`.

| Two resources | Example | Pair, when either is written |
|---|---|---|
| Same path, any spelling | `./a.py` and `a.py`; `docs/` and `docs`; `a.md#intro` and `a.md` | `conflicting` |
| One path inside the other | `src` and `src/auth.py` | `conflicting` |
| Differ only by letter case or Unicode normalization | `README.md` and `readme.md` | `unknown` |
| A glob, a `..` segment, a `%` escape or a backslash | `src/*.py` and `src/a.py` | `unknown` |
| Two path schemes, two repository scopes, absolute against relative | `repo://app/a.py` and `a.py` | `unknown` |
| Distinct paths | `src/a.py` and `src/b.py` | no effect on the pair |

- `sharedResources` lists every spelling that overlaps for certain. Undecided pairs are not listed.
- Two reads never make a pair `conflicting` or `unknown`.
- A key of `readVersions` is a read of that resource against the write-like effects of the other operation.
- An operation with no declared, inferred or observed effect makes its pairs `unknown`. Records written by the Git adapter
  are exempt: an empty Git diff is an observation.
- Git paths (`git://`) are literal: `[id]`, `*`, `%` and `#` are part of the file name. Containment, letter case and Unicode
  normalization apply to them as to any other path.

Unchanged: the dependency, coverage and external-effect rules, their sentences and their order of precedence; the report
shape; `evidence.method` (`exact-resource-footprint`, a constant of the schema); the request formats.

New sentences are fixed text from `agent_braid/analysis_reasons.py`. The System One shadow observer maps each one, so an
episode that carries them is stored.

## 2. Earlier figures stay and are not comparable

Reports of rule set `exact-resource-footprints-v1` compared resource strings for equality only. Nothing measured under it
is rewritten, and none of it should be pooled or compared with results under the new rule set:

- **SPEC-069** validity rates in `specs/069-aim-request-authoring/validation-plan.md` and `tasks.md` (development 28/30,
  30/30 and 27/30; held-out 27/30, 27/30 and 24/30), every `native-runs-*.json`, `alpha7-replay.json` and the procedure
  records. The scorer runs the live analyzer, so a request that spells one path in two ways scored invalid then and scores
  valid now.
- **Later measurements whose scorer runs the analyzer**, the Gate 0 checks of SPEC-078 and SPEC-079 among them. Their
  prompt sets, freezes and results are untouched, and their Gate 0 tests pass unchanged on this commit.
- **M1 benchmarks** `software-m1-v2` (9 scenarios) and `git-m1-v2` (6 scenarios): `falseSafeCount` 0 was a statement about
  the old rule on those 15 scenarios. They still give 0 and the same 15 classes (section 4), but the two zeros are answers
  of two different rules.
- **System One shadow episodes** store `analyzer.ruleSet`. Episodes of the two rule sets are two populations.
- Evidence files and transcripts that quote the old name or the old sentences are history and stay as written.

Three sentences of the old rule set are no longer written by the analyzer and stay mapped in
`system_one_shadow.REASON_TABLE`, so stored reports can still be read.

## 3. Derived files regenerated in this change

No measured result is among them. Each was produced by its own generator, and its classifications are unchanged unless
stated.

| File | What changed |
|---|---|
| `specs/069-aim-request-authoring/evidence/divergence-inventory.json` and `divergence-inventory-after-decisions.json` | One observation in each: the alias probe (`README.md` against `./README.md`, both written) is `conflicting`; it was `independent-candidate`. 404 probes, 166 and 74 divergent, as before. |
| `tests/fixtures/spec060/core-analyze-work-envelope.json`, `plugin-analyze-work-envelope.json` | Rule-set name, one sentence, first limit, `analysisId`. |
| `tests/fixtures/view/artifacts/analysis-file-edits.json` | The same four values. |
| `specs/023-recorded-trace-adapters/spikes/results.json` | Seven `reportDigest` values; every outcome is the same. |
| `tests/test_ownership_preflight.py` | The pinned analyzer digest; the three classifications are asserted beside it. |
| `specs/057-claude-orchestration-advisory/evidence/t014-t016.json` and its hash in `assurance.json` | That test is an input of the record: its hash is updated after both commands of the record were re-run (101 and 48 tests, exit 0), with a dated sentence. |

`procedure_002.json` and the other SPEC-069 procedure records are not edited. They are historical evidence bound to the
commit they were captured at.

## 4. How many existing examples change

Measured on 2026-12-24 by running the analyzer of the parent commit and this one on every analyzable AIM input found in the
tracked `.json` and `.jsonl` files of the repository (the new corpus excluded), without duplicates.

| | Count |
|---|---|
| Distinct inputs both analyzers accept | 998 |
| Pairs in them | 2,702 |
| Pairs whose classification changes | 1 |
| Pairs with the same classification and a longer `sharedResources` | 2 |

- The one changed pair is the SPEC-069 alias probe of section 3, `independent-candidate` to `conflicting`.
- The two longer lists are `examples/workloads/ci-deployment-controller.json` (a read version of the resource the other
  operation writes) and `examples/workloads/code-agent-repository.json` (`README.md` and `README.md#text`). Both pairs are
  `ordered` before and after.
- Of the 103 requests alpha.7 accepted in `alpha7-replay.json`, none changes classification; those two are the only reports
  that differ beyond the rule-set name, its sentences and its first limit. `tests/test_spec069_alpha7_replay.py` names them.
- The 15 scenarios of the two M1 benchmarks keep their class.
- Inputs both analyzers refuse (975) are counted in neither row. Git requests stored in the repository cannot be replayed
  without their repositories and are not in the count.

## 5. False-safe corpus

| | |
|---|---|
| Corpus | `examples/analysis/false-safe-corpus.json` (`false-safe-v1`) |
| SHA-256 | `b5b59477389cc879accb878ebc55783fcbeb12b403027a3d6c5b10b487cc1e96` |
| Command | `python3 scripts/run_false_safe_corpus.py` |
| Cases | 59: 41 `aim`, 14 `git`, 4 `units`. 24 expect `unknown`, 20 `conflicting`, 13 `independent-candidate`, 2 `ordered` |
| Contents | The 15 scenarios of the two M1 benchmarks and 44 new pairs: overlapping, doubtful and control |

A case is false-safe when the answer is `independent-candidate` and the expected class is not. The command runs every
case, prints the corpus hash, the commit, the counts and the failing ids, and exits 1 on a false-safe answer, 2 on any other
mismatch and 0 otherwise.

| Analyzer | `falseSafeCount` | Mismatches | Exit |
|---|---|---|---|
| This change | 0 | 0 | 0 |
| The parent commit (`exact-resource-footprints-v1`) | 31 | 33 | 1 |
| This change with the comparison replaced by string equality (the mutant of `tests/test_false_safe_corpus.py`) | 29 | 31 | 1 |

The mutant keeps the read-version and no-effect rules of this change, which is why it fails two cases fewer than the
parent commit.

Zero on 59 cases says nothing about inputs outside them. The corpus lists what it does not cover under `knownUnsound`:
symbolic and hard links, undeclared semantic dependencies, an AIM record that claims complete coverage and omits a file,
case-only differences answered `unknown` and not `conflicting`, the MCP tool layer above the analyzer functions, and Git
cases beyond commit sources on one base. Freezing the corpus by path and hash in the alpha exit matrix addendum (AXM-05)
is a separate step and is not done by this note.

## 6. Limits of this change

- `scripts/run_software_benchmark.py` still stops at its first mismatch. Its nine scenarios are in the new corpus, whose
  command counts instead of stopping.
- The units route of the MCP tool still refuses disjoint-looking units with its own string comparison
  (`tooling_mcp._units_disjoint`). `analysis.footprint_overlaps` is public so that layer can use the same rule.
- `ARCHITECTURE.md` and `docs/STATUS.md` still say "exact-resource". They are authority and status files with one writer
  each and are left to that writer.
- The System One stage manifest and advisor still name the analyzer `exact-resource-footprints-v1`. Those files are pinned
  by SPEC-065 and are not edited.
- SPEC-079 binds `agent_braid/analysis.py` to its v4 freeze in the working tree. Until the freeze check is moved to the
  pinned build, the SPEC-079, SPEC-090 and SPEC-091 boundary tests fail on any edit of that file, this one included.

## 7. Undo

Revert the commits of this change. `analysis.RULE_SET` returns to `exact-resource-footprints-v1`; the report schema
accepts both names, so reports written in between stay valid. The regenerated files of section 3 return with the revert.
