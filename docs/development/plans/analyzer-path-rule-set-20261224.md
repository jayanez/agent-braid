<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Analyzer rule set `path-overlap-footprints-v2`: dated note of 2026-12-24

Engineering evidence from a model agent, not an owner statement.
Decision 12 of the owner's instruction of 2026-12-24 ratifies the new analyzer semantics, its rule-set name in the schema
and the derived SPEC-069 inventories, on two conditions: review by an independent model agent, and a dated note saying that
earlier figures stay and are not comparable. This file is that note. The independent review belongs to the pull request and
is not claimed here. `executionAuthorization` stays false; nothing here activates, promotes or releases anything.

## 1. What the analyzer does now

`agent_braid/analysis.py` writes `ruleSet: path-overlap-footprints-v2` and `evidence.method: path-overlap-footprint`, and
compares resources with `agent_braid/footprint_overlap.py`, whose docstring is the full rule.

| Two resources | Example | Pair, when either is written |
|---|---|---|
| Same path with `./`, `//` or a final `/`; with a scheme, a fragment or a query; `file://localhost` and `file://` | `./a.py` and `a.py`; `docs/` and `docs`; `repo://app/a.md#intro` and `repo://app/a.md` | `conflicting` |
| One path inside the other | `src` and `src/auth.py` | `conflicting` |
| Differ only by letter case, Unicode normalization or compatibility characters | `README.md` and `readme.md` | `unknown` |
| Differ only by white space at the ends of a segment, by control or format characters, by final dots or by text after a colon | `src/a.py ` and `src/a.py`; `src/a.py:12` and `src/a.py` | `unknown` |
| A glob, a `..` segment, a `%` escape, a backslash, or a `#` in a path with no scheme | `src/*.py` and `src/a.py`; `a.md#intro` and `a.md` | `unknown` |
| Two path schemes, two repository scopes, absolute against relative | `repo://app/a.py` and `a.py`; `file:a.py` and `a.py` | `unknown` |
| Distinct paths | `src/a.py` and `src/b.py` | no effect on the pair |

Spellings of one file that are **not** joined, and so can still be answered `independent-candidate`: a note after the path
and a space (`a.py (lines 1-3)`), a home-directory mark (`~/a.py`), and whatever only the file system knows (symbolic and
hard links, mount points, short names). The corpus lists them under `knownUnsound`.

- `sharedResources` lists every spelling that overlaps for certain. Undecided pairs are not listed.
- Two reads never make a pair `conflicting` or `unknown`.
- A key of `readVersions` is a read of that resource against the write-like effects of the other operation.
- An operation with no declared, inferred or observed effect makes its pairs `unknown`. Only code can lift that:
  `analyze(value, observed=True)` says the records are observations. Nothing in a request does, its `source.kind`
  included. The Git adapter does not pass the keyword yet (its file belongs to the Git track), so until it does a source
  with an empty Git diff is `unknown` as well.
- Git paths (`git://`) are literal: `[id]`, `*`, `%` and `#` are part of the file name. Containment, letter case and Unicode
  normalization apply to them as to any other path.

Unchanged: the dependency, coverage and external-effect rules, their sentences and their order of precedence; the report
shape; the request formats.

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
| `tests/fixtures/spec060/core-analyze-work-envelope.json`, `plugin-analyze-work-envelope.json` | Rule-set name, evidence method, one sentence, first limit, `analysisId`, and the hash and size of the stored report. |
| `tests/fixtures/view/artifacts/analysis-file-edits.json` | Rule-set name, evidence method, one sentence, first limit, `analysisId`. |
| `specs/023-recorded-trace-adapters/spikes/results.json` | Seven `reportDigest` values; every outcome is the same. |
| `tests/test_ownership_preflight.py` | The pinned analyzer digest; the three classifications are asserted beside it. |
| `specs/057-claude-orchestration-advisory/evidence/t014-t016.json` and its hash in `assurance.json` | That test is an input of the record: its hash is updated after both commands of the record were re-run (101 and 48 tests, exit 0), with a dated sentence for each of the two refreshes of 2026-12-24. |

The SHA-256 of `results.json` before this change (`bbb1d29f...`) is quoted as an input hash in
`specs/023-recorded-trace-adapters/evidence.json`, in `docs/experiments/evidence/autonomous-tracks-2026-10-06/` and in
receipts and capsules under `docs/system-one/addenda/` (`component-profiles-final-20261020`, `t05-profiles-final-20261020`,
`v1-publication-closure-20261021`). Those records are history bound to the commit they were captured at. They are not
edited, so they no longer match the file.

`procedure_002.json` and the other SPEC-069 procedure records are not edited. They are historical evidence bound to the
commit they were captured at.

## 4. How many existing examples change

Measured on 2026-12-24, after the merge of `develop`, by running the analyzer of `develop` (rule set
`exact-resource-footprints-v1`) and this one on every AIM record, array of records and input envelope found at any depth
in the tracked `.json` and `.jsonl` files of the repository (the new corpus excluded), without duplicates.

| | Count |
|---|---|
| Distinct inputs both analyzers accept | 961 |
| Pairs in them | 2,658 |
| Pairs whose classification changes | 1 |
| Pairs with the same classification and a longer `sharedResources` | 2 |

A first measurement before the merge, with another extraction of the inputs, counted 998 inputs and 2,702 pairs and found
the same three pairs.

- The one changed pair is the SPEC-069 alias probe of section 3, `independent-candidate` to `conflicting`.
- The two longer lists are `examples/workloads/ci-deployment-controller.json` (a read version of the resource the other
  operation writes) and `examples/workloads/code-agent-repository.json` (`README.md` and `README.md#text`). Both pairs are
  `ordered` before and after.
- Of the 103 requests alpha.7 accepted in `alpha7-replay.json`, none changes classification; those two are the only reports
  that differ beyond the rule-set name, its sentences and its first limit. `tests/test_spec069_alpha7_replay.py` names them.
- The 15 scenarios of the two M1 benchmarks keep their class.
- Inputs both analyzers refuse (976) are counted in neither row; no input is accepted by one and refused by the other.
  Git requests stored in the repository cannot be replayed without their repositories and are not in the count.
- No stored Git request is replayed, so the count does not show the effect of the no-effect rule on Git sources.

## 5. False-safe corpus

| | |
|---|---|
| Corpus | `examples/analysis/false-safe-corpus.json` (`false-safe-v1`) |
| SHA-256 | `5326870547a81809ede6da2319f8c0daa2292402015fa1fcc1ac4584b81ba28b` |
| Command | `python3 scripts/run_false_safe_corpus.py` |
| Cases | 77: 59 `aim`, 14 `git`, 4 `units`. 41 expect `unknown`, 21 `conflicting`, 13 `independent-candidate`, 2 `ordered` |
| Contents | The 15 scenarios of the two M1 benchmarks and 62 new pairs: overlapping, doubtful and control |

A case is false-safe when the answer is `independent-candidate` and the expected class is not. The command runs every
case, prints the corpus hash, the commit, the counts and the failing ids, and exits 1 on a false-safe answer, 2 on any other
mismatch and 0 otherwise.

| Analyzer | `falseSafeCount` | Mismatches | Exit |
|---|---|---|---|
| This change | 0 | 0 | 0 |
| The analyzer of `develop` (`exact-resource-footprints-v1`) | 49 | 51 | 1 |
| This change with the comparison replaced by string equality (the mutant of `tests/test_false_safe_corpus.py`) | 46 | 48 | 1 |

The mutant keeps the read-version and no-effect rules of this change, which is why it fails three cases fewer than the
analyzer of `develop`.

Five more mutants of `analysis.py` were run against the corpus on 2026-12-24, each in a copy of the source, and each made
the command exit 1: the doubts of a read version dropped, an ambiguous resource ignored on the second operation, the
prefix walk done in one direction only, the no-effect rule removed, and the no-effect exemption read from `source.kind`.

Zero on 77 cases says nothing about inputs outside them. The corpus lists what it does not cover under `knownUnsound`:
symbolic and hard links, undeclared semantic dependencies, an AIM record that claims complete coverage and omits a file,
doubtful spellings answered `unknown` and not `conflicting`, the MCP tool layer above the analyzer functions, Git cases
beyond commit sources on one base, two spellings read as other names (a note after a space and `~/`), and file
names that hold `#` or `?`. Freezing the corpus by path and hash in the alpha exit matrix addendum (AXM-05)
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
- The SPEC-079 freeze check runs in the pinned build since `develop` commit `372ec820` of 2026-12-24, which this branch
  holds by merge. `tests.test_spec079_boundaries`, `tests.test_spec090_boundaries` and `tests.test_spec091_boundaries`
  pass on this change (run on 2026-12-24).
- `agent_braid/git_adapter.py` does not pass `observed=True` yet. Until it does, a Git source with no change of its own
  makes its pairs `unknown`, which is the safe answer and a false serialization.
- A resource written as `word:rest` with a word other than `file` (`tool:search`) is a plain path whose first segment
  folds to `word`. Two of them with a write are `unknown`, never `independent-candidate`.
- The index of a footprint grows with the length of its resources (about 1.2 MB to compare two resources of 10,000 segments
  each, measured). The analyzer sets no limit on the length of a resource; the MCP tool bounds the whole request.

## 7. Undo

Revert the commits of this change. `analysis.RULE_SET` returns to `exact-resource-footprints-v1`; the report schema
accepts both names, so reports written in between stay valid. The regenerated files of section 3 return with the revert.
