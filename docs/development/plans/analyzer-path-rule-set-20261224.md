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
| Differ only by `"`, `'` or a backtick at the ends of a segment, alone or with `,`, `;` or `)` after the closing mark | `"src/a.py"` and `src/a.py`; `"src/a.py",` and `src/a.py` | `unknown` |
| Match only when a character that normalization turns into `/`, `:` or dots is read that way, or when a segment that folds to nothing is dropped | `src/a.py` with U+FF0F, the full-width solidus, for its `/`, and `src/a.py`; `src/.../a.py` and `src/a.py` | `unknown` |
| A glob, a `..` segment, a `%` escape, a backslash, or a `#` in a path with no scheme | `src/*.py` and `src/a.py`; `a.md#intro` and `a.md` | `unknown` |
| Two path schemes, two repository scopes, absolute against relative | `repo://app/a.py` and `a.py` | `unknown` |
| A resource of a scheme that is not a path scheme, with white space, a quotation mark or an invisible character before the scheme, against a resource of that scheme | `"s3://bucket/key"` and `s3://bucket/key` | `unknown` |
| Two `file:` resources with no `//` that are one path, or one inside the other, under both readings (a file URI, a plain name with a colon) | `file:src` and `file:src/a.py`; `file:docs/` and `file:docs` | `conflicting` |
| `file:` with no `//`, against any other path resource | `file:a.py` and `a.py`; `file:a.py` and `file:b.py`; `file:./a` and `file:a` | `unknown` |
| Distinct paths | `src/a.py` and `src/b.py` | no effect on the pair |

Spellings of one file that are **not** joined, and so can still be answered `independent-candidate`: any decoration of a
path that the rule does not name, and whatever only the file system knows (symbolic and hard links, mount points, short
names). Not read as decoration: a note after the path and a space (`a.py (lines 1-3)`); punctuation after it with no
closing quotation mark before it (`a.py,`, `a.py;`, `a.py)`); brackets or typographic quotation marks around it
(`(a.py)`, `<a.py>`); a revision or version mark (`a.py@v2`, `a.py;1`); a variable or a home-directory mark
(`$HOME/a.py`, `~/a.py`); a quotation mark or a backtick that is not at the end of a segment; any other mark before a
scheme that is not a path scheme (`(s3://b/k)`, `see s3://b/k`). The corpus lists them under `knownUnsound` (KU-07).

- `sharedResources` lists every spelling that overlaps for certain. Undecided pairs are not listed.
- Two reads never make a pair `conflicting` or `unknown`.
- A key of `readVersions` is a read of that resource against the write-like effects of the other operation.
- An operation with no declared, inferred or observed effect makes its pairs `unknown`. Only code can lift that:
  `analyze(value, observed=True)` says the records are observations. Nothing in a request does, its `source.kind`
  included. The Git adapter is the only caller that passes it (section 8).
- Git paths (`git://`) are literal: `[id]`, `*`, `%` and `#` are part of the file name. Containment, letter case and Unicode
  normalization apply to them as to any other path.

Unchanged: the dependency, coverage and external-effect rules, their sentences and their order of precedence; the report
shape; the request formats.

Every reason sentence of a report is a constant of `agent_braid/analysis_reasons.py`, and the System One shadow observer
maps each one, so an episode that carries them is stored (section 8).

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
- These are the figures of the first measurement and stay as written. The count after the integration with `develop` is
  in section 8.3: one more pair changes.

## 5. False-safe corpus

| | |
|---|---|
| Corpus | `examples/analysis/false-safe-corpus.json` (`false-safe-v1`) |
| SHA-256 | `d04f3416b4fe451d702f1847ccbdca1ac3f34f3e2ddec3bc78d4cf2638e71d28` |
| Command | `python3 scripts/run_false_safe_corpus.py` |
| Cases | 96: 74 `aim`, 18 `git`, 4 `units`. 57 expect `unknown`, 23 `conflicting`, 14 `independent-candidate`, 2 `ordered` |
| Contents | The 15 scenarios of the two M1 benchmarks and 81 new pairs: overlapping, doubtful and control |

A case is false-safe when the answer is `independent-candidate` and the expected class is not. The command runs every
case, prints the corpus hash, the commit, the counts and the failing ids, and exits 1 on a false-safe answer, 2 on any other
mismatch and 0 otherwise.

Measured on 2026-12-24 after the corrections of section 9, on the 96 cases:

| Analyzer | `falseSafeCount` | Mismatches | Exit |
|---|---|---|---|
| This change | 0 | 0 | 0 |
| The analyzer of `develop` at `9df91129` (`exact-resource-footprints-v1`; its analyzer files are those of `1cd9aa98`), with this corpus and command copied in | 67 | 69 | 1 |
| This change with the comparison replaced by string equality | 63 | 65 | 1 |
| This change before the corrections of section 9 (`53d3e5f1`), with this corpus and command copied in | 5 | 7 | 1 |

The string-equality mutant keeps the read-version and no-effect rules of this change and the adapter rule for a moved
base, which is why it fails four cases fewer than the analyzer of `develop`.

Earlier measurements of 2026-12-24 stay as dated and are not comparable with the row above them, because the corpus grew:

- on 77 cases (59 `aim`, 14 `git`, 4 `units`; SHA-256
  `5326870547a81809ede6da2319f8c0daa2292402015fa1fcc1ac4584b81ba28b`): 0 and 0 for the change, 49 and 51 for the
  analyzer of `develop`, 46 and 48 for the mutant;
- on 88 cases (67 `aim`, 17 `git`, 4 `units`; SHA-256
  `3bfad9145260a045df99b8b38785777a58b57d5053822e554964ac25f923d371`), after the integration with `develop`: 0 and 0
  for the change, 59 and 61 for the analyzer of `develop` at `1cd9aa98`, 56 and 58 for the mutant. The eleven cases
  added for it are FS-AIM-045 to FS-AIM-052 and FS-GIT-006, FS-GIT-007 and FS-GIT-104.

The eight cases added for section 9 are FS-AIM-053 to FS-AIM-059 and FS-GIT-008.

Five more mutants of `analysis.py` were run against the corpus of 77 cases on 2026-12-24, each in a copy of the source,
and each made the command exit 1: the doubts of a read version dropped, an ambiguous resource ignored on the second
operation, the prefix walk done in one direction only, the no-effect rule removed, and the no-effect exemption read from
`source.kind`.

Mutants of the corrected change, run against the 96 cases on 2026-12-24, are in section 9.4.

Four mutants of the integration were run against the 88 cases on 2026-12-24, each as a patch of the loaded modules:

| Mutant | `falseSafeCount` | Mismatches | Ids |
|---|---|---|---|
| The index folds each segment on its own (the index before the integration) | 6 | 6 | FS-AIM-045 to FS-AIM-048, FS-GIT-006, FS-GIT-007 |
| Quotation marks are not folded | 2 | 2 | FS-AIM-049, FS-AIM-050 |
| `file:` with no `//` is an ordinary `file` resource | 1 | 2 | FS-AIM-051 false-safe; FS-AIM-052 `conflicting` |
| The Git adapter does not pass `observed=True` | 0 | 1 | FS-GIT-104, a false serialization |

Zero on 96 cases says nothing about inputs outside them. The corpus lists what it does not cover under `knownUnsound`:
symbolic and hard links, undeclared semantic dependencies, an AIM record that claims complete coverage and omits a file,
doubtful spellings answered `unknown` and not `conflicting`, the MCP tool layer above the analyzer functions, Git cases
beyond commit sources and one case of a moved base (KU-06), every decoration of a path that the rule does not name
(KU-07), and file names that hold `#` or `?`. Freezing the corpus by path and hash in the alpha exit matrix addendum (AXM-05)
is a separate step and is not done by this note.

The plugin build job (`.github/workflows/plugin-build.yml`) runs the command with `--installed` on the runtime and the
package of its first build, before the upload. That step has not run yet: it runs first on the pull request.

## 6. Limits of this change

- `scripts/run_software_benchmark.py` still stops at its first mismatch. Its nine scenarios are in the new corpus, whose
  command counts instead of stopping.
- The units route of the MCP tool still refuses disjoint-looking units with its own string comparison
  (`tooling_mcp._units_disjoint`). `analysis.footprint_overlaps` is public so that layer can use the same rule.
  Section 10 records the later change that does so.
- `ARCHITECTURE.md` (line 11, "Exact-resource effects") and `docs/STATUS.md` (line 424, "Exact-resource conflicts")
  still describe the analyzer by its old rule. They are authority and status files with one writer each and are left to
  that writer. Section 9.5 lists the other texts that do.
- The System One stage manifest and advisor still name the analyzer `exact-resource-footprints-v1`. Those files are pinned
  by SPEC-065 and are not edited.
- The SPEC-079 freeze check runs in the pinned build since `develop` commit `372ec820` of 2026-12-24, which this branch
  holds by merge. `tests.test_spec079_boundaries`, `tests.test_spec090_boundaries` and `tests.test_spec091_boundaries`
  pass on this change (run on 2026-12-24).
- A resource written as `word:rest` (`tool:search`) is a plain path whose first segment folds to `word`. Two of them
  with a write are `unknown`, never `independent-candidate`. `file:rest` with no `//` is `unknown` against every other
  path resource as well (section 8), so a producer that names files `file:a` and `file:b` gets `unknown` for the pair;
  two of them that both readings join conflict (section 9).
- The sentence of a plain path that shows a scheme behind a mark, against a resource of that scheme, is the one of two
  path schemes ("mixes path schemes that cannot be compared"), although that scheme is not a path scheme. The wording
  is narrower than the rule, for the same reason as the next item.
- The sentence of a pair joined by white space or quotation marks is the one of letter case ("differs only in ways that
  some file systems ignore"). No file system ignores a quotation mark: the wording is narrower than the rule, and a new
  sentence would need a new entry in the closed table of the shadow observer.
- The moved-base behaviour of the Git adapter is covered by unit tests and by one corpus case (FS-GIT-008); its
  worktree behaviour by unit tests only (KU-06).
- The index of a footprint grows with the length of its resources (about 1.2 MB to compare two resources of 10,000 segments
  each, measured). The analyzer sets no limit on the length of a resource; the MCP tool bounds the whole request.

## 7. Undo

Revert the commits of this change. `analysis.RULE_SET` returns to `exact-resource-footprints-v1`; the report schema
accepts both names, so reports written in between stay valid. The regenerated files of section 3 return with the revert.

## 8. Integration with `develop` of 2026-12-24

`develop` at `1cd9aa98` holds the Git track (#2052) and SPEC-094 (#2053). Both tracks had changed the fold of
`agent_braid/footprint_overlap.py`. A second merge took `9df91129` (#2073, the plugin MCP), which touches no file of
this track; the figures below were measured before it and the tests were run again after it. This section is the record of the merge and of what was decided in it. Decided by
the model agent of the track under the owner's delegation of 2026-12-24; each item is reversible and says how.

### 8.1 One fold

The merged fold keeps both sets of rules: from `develop`, the folded path (a normalized segment is split on `/`, each
piece is cut at `:`, a piece that reads as `..` makes the path the root of its scope, a piece that folds to nothing is
dropped); from this track, white space at both ends, control and format characters, and `file:` with no `//`.
`analysis.py` indexes resources by that folded path, the form `compare` uses. Before, it folded each segment on its own,
and a segment that normalization splits could make `analyze()` answer `independent-candidate` where `compare()` says
`unknown`.

Measured on 2026-12-24 with seed 20261224 (scripts kept outside the repository; the lasting checks are
`tests/test_footprint_overlap.py` and `tests/test_analysis_paths.py`):

| Check | Pairs | Result |
|---|---|---|
| Merged `overlap` against the module of each parent (`2dba0eaa` and `1cd9aa98`), random resources of every scheme with near copies | 377,294 | 0 pairs that a parent calls `conflict` or `unknown` and the merge calls `disjoint`; 0 asymmetric answers |
| `analysis.footprint_overlaps` against `compare`, same generator, one written resource a side | 188,517 | 0 disagreements of decision or cause; every tenth pair also through `analyze()` |

The merge is not more permissive than either parent anywhere in that sample. It is more conservative on some pairs:
of the 377,294, it answers `unknown` where the module of this track said `disjoint` on 14,136 and where the module of
`develop` said `disjoint` on 20,880, and `unknown` where a parent said `conflict` on 5,280 and 337 (all with `file:`
and no `//`). It answers `conflict` where this track said `unknown` or `disjoint` on 271: `develop` cuts a query or a
fragment before it reads the scope.

Those counts did not say that on part of the 5,280 and 337 pairs both parents had answered `conflict` (`file:src`
against `file:src/a.py`), so the merge was weaker there than either parent: two writes went from `conflicting` to
`unknown`. The independent review found it. Section 9 corrects it and measures again.

### 8.2 Decisions

| Decision | Why | Undo |
|---|---|---|
| `file:` with no `//` is `unknown` (cause `scheme`) against every other path resource; only the identical string conflicts. Corrected in section 9: two such resources that both readings join conflict | `develop` read `file:a.py` as a plain name with a colon and this track as a file URI. Each reading joined pairs the other called disjoint (`file:a.py` and `file:b.py`; `file:a.py` and `a.py`), and the URI reading compared a relative `file:src/a.py` with an absolute `file:///x/src/a.py` as two paths. No reading is safe alone | In `footprint_overlap._parse`, drop `"scheme"` from the `file:` branch; the URI reading of this track returns |
| `"`, `'` and a backtick at the ends of a segment are folded away, so the quoted path is `unknown` against the plain one | A writer that quotes a path leaves the marks; folding is exact about which pairs it joins and costs one strip | Empty `footprint_overlap._QUOTES` and take the marks out of `_TRAILING` |
| Other decorations are not read (KU-07) | Each is a legal part of a name and none can be stripped without joining distinct files | None needed |
| The Git adapter passes `observed=True`: a source with an empty diff that descends from the base is a fact, and its pairs can be `independent-candidate` | The adapter observed the whole of it; before, every such source was `unknown` | Remove the keyword in `git_adapter.analyze_git_with_provenance` |
| Behind a moved base, a source with no change of its own gives `NO_EFFECTS` and is never `independent-candidate` | The empty diff is against an older commit and says nothing of the base tip; the safe answer costs a serialization | Remove the three lines after the `BASE_DRIFT` check in `git_adapter._record` |
| An unavailable merge of the pair leaves the class of an empty source to the paths, as for any source; an unavailable merge with the base tip keeps it `unknown` | The first merge is extra evidence, the second is part of the observation | Not a change: the rule of the Git track, now tested for an empty source |
| Every reason sentence is a constant of `analysis_reasons`; `evidence_disagreements` names a report whose rule set and method disagree | The shadow observer skips a whole episode for one sentence it does not hold; the schema cannot tie the two fields. `evidence_disagreements` is a helper that only tests call: nothing refuses such a report at run time. The agreement holds by construction (`EVIDENCE_METHODS[RULE_SET]`) and by tests | Revert the commit; no report changes a byte |
| The report schema is not changed to tie `evidence.method` to `ruleSet` | Its bytes are an input hash of 25 `specs/*/assurance.json` files (an earlier text of this row said ten; counted again on 2026-12-24) | Add the `if`/`then` to the schema and refresh those records |
| `run_false_safe_corpus.py --installed` and a step of the plugin build job that uses it | The corpus must run on the package that is uploaded, not on the checkout | Remove the step and the option |

### 8.3 Stored pairs whose class changes

Measured again on 2026-12-24 with the method of section 4 and a new extraction of the inputs, on the tracked `.json` and
`.jsonl` files without the corpus: 548 distinct arrays, envelopes and single records that every analyzer accepts, with
the same 2,658 pairs, 662 that every analyzer refuses, and none accepted by one and refused by another. The count of
inputs is not comparable with the 961 of section 4, which were extracted another way; the pairs are the same.

| Against | Pairs whose class changes |
|---|---|
| The analyzer of `develop` (`exact-resource-footprints-v1`) | 2: the SPEC-069 alias probe of section 3, and the pair below |
| This track before the integration (`2dba0eaa`) | 1 |

The new one is `specs/023-recorded-trace-adapters/fixtures/direct-aim.json`: its two operations write `file:a` and
`file:b`, and the pair goes from `independent-candidate` to `unknown`. The fixture is not edited.
`tests/test_trace_adapter.py` now expects `unknown` with the scheme sentence in its two assertions on that pair. The
other files that hold `file:a` and `file:b` (`fixtures/generic.json`, `spikes/corpus.json` and a viewer fixture) give
the same classes as before: `spikes/results.json` regenerates byte for byte.

### 8.4 Derived files regenerated in the integration

| File | Why |
|---|---|
| `specs/057-claude-orchestration-advisory/evidence/t014-t016.json` | A dated sentence for the re-run of its two commands (101 and 48 tests, exit 0). No input hash changed: the pinned analyzer digest of `tests/test_ownership_preflight.py` is the same |
| `specs/057-claude-orchestration-advisory/evidence/t025-t040.json` | A dated sentence for the re-run of its three commands (20, 43 and 39 tests, exit 0). No input hash changed |
| `specs/057-claude-orchestration-advisory/assurance.json` | The SHA-256 of those two records, two places each |

Checked and not regenerated, because they did not change: the two SPEC-069 inventories (`--check` reports both
current), the SPEC-060 envelopes, the viewer artifact and `specs/023-recorded-trace-adapters/spikes/results.json` (their
tests compare them with a fresh run).

## 9. Corrections after the independent review of 2026-12-24

An independent model agent reviewed the integration at `53d3e5f1` and asked for changes. This section is the record of
them. Decided by the model agent of the track under the owner's delegation of 2026-12-24; each item is reversible and
says how. The review of these corrections belongs to the pull request and is not claimed here.

### 9.1 What changed

| Change | Why | Undo |
|---|---|---|
| Two `file:` resources with no `//` conflict when the text after `file:` has no per-resource cause of its own and the whole strings, split on `/` with empty and `.` segments dropped, are equal or one starts the other | That is a conflict under the file URI reading and under the plain-name reading, and both parent modules answered `conflict`; section 8 had made it `unknown`. `file:./a` against `file:a`, `FILE:a` against `file:a`, `file:/a` against `file:a` and `file:` against `file:a` stay `unknown`: one reading joins them and the other does not | Remove the `_literal` branch of `footprint_overlap.compare` and the `literal` entries of `analysis._index` |
| `,`, `;` and `)` after a closing `"`, `'` or backtick are folded away with the mark | `"src/a.py",` (an item of a JSON list, a quotation in a sentence) against `src/a.py`, both written with complete coverage, was `independent-candidate`, although KU-07 said the marks were covered. The new fold is a function of the old one, so it joins every pair the old fold joined | Make `footprint_overlap._closed` return its argument |
| A plain path that shows a scheme outside the path schemes behind white space, a quotation mark or a control or format character is `unknown` (cause `scheme`) against every resource of that scheme | `"s3://b/k"`, ` s3://b/k` and U+200B before `s3://b/k` were disjoint from `s3://b/k` in both parents, so the protections named in KU-04 did not reach resources with such a scheme | Make `footprint_overlap._veiled` return `None` |
| The two example outputs of `README.md` carry the ids the commands print, and `tests/test_readme_examples.py` compares both blocks with the commands | The ids were older than the evidence-method change and no test compared them | Revert the commit |
| A git case of the corpus can name a `movedBase` commit; FS-GIT-008 is a source with no change behind a moved base, expected `unknown` | The rule of section 8.2 was covered by unit tests only: a build that lost it passed the corpus | Remove the case and the `movedBase` lines of `scripts/run_false_safe_corpus.py` |
| The Git adapter text says that a commit source equal to the base is an observed fact without `allow_moved_base` and `SOURCE_MERGED`, so `unknown`, with it; a clean worktree on the base is a fact in both modes | The same empty source gets two answers by option. Checked by running both; the answer with the option is the more conservative one, so the code is not changed | Remove the paragraph |

No pair is answered less safely than at `53d3e5f1`: the first row turns `unknown` into `conflict`, the other two turn
`disjoint` into `unknown`.

### 9.2 Differential, measured on 2026-12-24

Seed 20261225, 385,293 evaluated pairs: random resources of every scheme, `s3://` and `tool://` among them, with near
copies that add or drop a mark, a `/segment` or closing punctuation. Scripts kept outside the repository; the lasting
checks are `tests/test_footprint_overlap.py` and `tests/test_analysis_paths.py`, whose pools hold the new spellings.

| Against | `disjoint` here where it says `conflict` or `unknown` | `unknown` here where it says `conflict` | `unknown` here where it says `disjoint` | `conflict` here where it says `unknown` | `conflict` here where it says `disjoint` |
|---|---|---|---|---|---|
| The module of `develop` at `9df91129` | 0 | 233 | 42,896 | 0 | 0 |
| The module of this track before the integration (`2dba0eaa`) | 0 | 5,286 | 26,623 | 149 | 2 |
| This change before the corrections (`53d3e5f1`) | 0 | 0 | 4,624 | 454 | 0 |

- Pairs that both parents call `conflict` and this change does not: 0. The `unknown` where one parent says `conflict`
  (233 and 5,286) are pairs the other parent does not call a conflict.
- Asymmetric answers of `overlap` or `compare`: 0.
- `analysis.footprint_overlaps` and `analyze()` against a pair-by-pair scan with `compare`, seed 4243: 60,000 inputs of
  two operations with one to four effects each and read versions on some, 285,808 resource pairs, 0 disagreements of
  shared list, written flag, causes or class.

### 9.3 Stored pairs

Measured again with the method of section 8.3: 548 inputs that every analyzer accepts, 2,658 pairs. No pair changes
class or shared list against `53d3e5f1`. Against `develop` the same 2 pairs change, and against `2dba0eaa` the same 1.
So no derived file is regenerated for these corrections.

### 9.4 Mutants on the 96 cases

Each in a copy of the source with one edit, run with the command of the corpus on 2026-12-24:

| Mutant | `falseSafeCount` | Mismatches | Exit | Ids |
|---|---|---|---|---|
| Two `file:` resources never conflict in the index (the rule before 9.1) | 0 | 2 | 2 | FS-AIM-053, FS-AIM-054 `unknown` |
| `file:` with no `//` is an ordinary `file` resource | 1 | 2 | 1 | FS-AIM-051 false-safe; FS-AIM-052 `conflicting` |
| Closing punctuation after a mark is not folded | 2 | 2 | 1 | FS-AIM-055, FS-AIM-056 |
| Quotation marks are not folded | 5 | 5 | 1 | FS-AIM-049, FS-AIM-050, FS-AIM-055 to FS-AIM-057 |
| A mark before a scheme is not read by the index | 3 | 3 | 1 | FS-AIM-057 to FS-AIM-059 |
| The index stores unfolded paths | 27 | 27 | 1 | letter case, normalization, white space and quotation cases of both routes |
| The prefix walk goes in one direction | 11 | 14 | 1 | containment cases; FS-AIM-053 and two units cases among the other mismatches |
| No `NO_EFFECTS` behind a moved base | 1 | 1 | 1 | FS-GIT-008 |
| The Git adapter does not pass `observed=True` | 0 | 1 | 2 | FS-GIT-104, a false serialization |

### 9.5 Texts that still describe the analyzer by its old rule

None is edited by this change. Line numbers are those of this commit.

| Text | Why it is left |
|---|---|
| `ARCHITECTURE.md` line 11, "Exact-resource effects, dependencies and conservative unknowns" | Authority file with one writer |
| `docs/STATUS.md` line 424, "Exact-resource conflicts, dependency order and conservative `unknown` results" | Status file with one writer |
| `agent_braid/ownership.py` line 821, "The analyzer compares resources by exact string" | Its SHA-256 is an input of six SPEC-057 evidence records; an edit needs those refreshed |
| `agent_braid/trace_adapter.py` line 229, `observationContract: exact-resource-footprints-v1` | Written into every projected record; changing it changes the digests of stored projections |
| `agent_braid/harness_orchestration.py` line 17, "exact-resource footprints" | Pinned by SPEC-065 |
| `agent_braid/mcp_advice.py` line 97, the `analyzerId` constant, with `agent_braid/system_one_advisors.py` and the stage manifest | System One contract; pinned by SPEC-065 where section 6 says so |
| `docs/strategy/ECOSYSTEM.md` line 99, "resources are exact strings" | Strategy text of another writer |
| `examples/analysis/file-edits.json` line 5, the description "complete exact-resource footprints" | Its SHA-256 is quoted in records under nine `specs/` directories (SPEC-003, 040, 042, 043, 044, both 046, 066 and 069), and its bytes make the `analysisId` printed in `README.md` |
| `docs/tooling/M45_ALIGNMENT.md` line 35, "advisory exact-resource analysis" | Historical alignment record |
| `scripts/capture_feature_evidence.py` line 125, "Synthetic exact-resource corpus only" | A limit sentence written into captured evidence |

### 9.6 Not done here

- `evidence_disagreements` is still not called at run time (section 8.2).
- `SOURCE_MERGED` still applies to a commit source equal to an unmoved base when the option is on; only the text changed.
- The reason sentences are not reworded (section 6).
- The corpus has one moved-base case. A base that changed the files of a source and a textual conflict with the base tip
  stay with the unit tests of the Git track.

## 10. The units kind through the MCP service (2026-12-24)

A later change, on top of section 9. `tooling_mcp._units_disjoint` now decides with `analysis.footprint_overlaps`:
units are refused and sent to `aim` only when the rule decides every pair disjoint. A path inside another is a conflict
and a pair the rule leaves undecided stays `unknown`, both with status `ok`.

The corpus gains a route, `units-tool`, which runs the units kind through `tooling_mcp.ToolingService` in two empty
temporary roots, and six cases, FS-UNITS-101 to FS-UNITS-106. The refusal of disjoint units counts as `unknown`. KU-05
now says that only the units kind of the service is run.

| | |
|---|---|
| SHA-256 | `9d56257f72fe35d89ac79f8c51036e10dadb5d0ebb99a150ea5e5de4d86269a7` |
| Cases | 102: 74 `aim`, 18 `git`, 4 `units`, 6 `units-tool`. 60 expect `unknown`, 26 `conflicting`, 14 `independent-candidate`, 2 `ordered` |

The hash and the counts of section 5 are those of the 96 cases and stay as dated. Measured on 2026-12-24 on the 102
cases:

| Analyzer | `falseSafeCount` | Mismatches | Exit |
|---|---|---|---|
| This change | 0 | 0 | 0 |
| This change with `_units_disjoint` replaced by the string comparison it had | 0 | 2 (FS-UNITS-101, FS-UNITS-103) | 2 |

The mutant gives no false-safe answer because the units kind never answers `independent-candidate`: its wrong answer
is a refusal where a conflict is due. The other rows of section 5 were not measured again on the 102 cases.
`--installed` now needs `research.lab` beside `agent_braid`, as the plugin package has it; the build job has not run
with this change.

## 11. Corrections to the service layer after the independent review (2026-12-25)

An independent model agent reviewed section 10's change and asked for changes. Decided by the model agent of the track
under the owner's delegation of 2026-12-24; each item is reversible and says how. The review of these corrections
belongs to the pull request and is not claimed here. Section 10 keeps its figures as dated.

### 11.1 What changed

| Change | Why | Undo |
|---|---|---|
| An `ok` units result always carries `constructedRequest` as a reference to its evidence artifact. When the reply as delivered (the envelope as text and again as structured content) would pass 256 KiB less a 4 KiB margin, the whole result is that reference | Measured over stdio before: 510 KB for 32 units, because the limit was applied to the result counted once | Restore the inline branch of `tooling_mcp.ToolingService._envelope` |
| Units are redirected to `aim` only when at least two of them are free of the effect kinds of `analysis.EXTERNAL_OR_TRANSFORMING` | With fewer, every pair is `unknown` under `aim` with complete coverage too. The review asked for no redirect when any unit has such a kind; that would also keep from `aim` two plain units beside a third, a pair `aim` can decide, so the rule is narrower than asked | Remove the `decidable` lines of `tooling_mcp._units_disjoint` |
| Evidence is given up only for what is stored: until the call would fit with no other call running. Space that running calls reserve answers `admission-busy` on the portable server; on the plugin router the call waits its turn | A fourth simultaneous call emptied the inventory, and a result answered a moment before could be gone | Restore `_make_room` and the `_room` and `_clear` of `plugin_mcp.PluginRouter` from `2b64ed7c` |
| The newest artifact of a service and the artifact of a call that has not returned are never given up | A result delivered as a reference exists only as evidence | Drop the two terms from `ToolingService._evictable` |
| Older `status` and `verify` evidence of a run is given up; the newest of each per run stays | Asking for the status of one run 128 times can fill the inventory of the connection (read in the code, not reproduced with a runtime). No plan, grant or run refers to an artifact id, and the call can be repeated | Empty `tooling_mcp._RUN_INSPECTION` |
| A refused frame is answered with `-32600` and its cause, through a handler the SDK calls; an oversize frame that starts as a response does gets no reply | `-32601 Method not found` read as "this server has no such method". The SDK stays the only writer of the output | Remove `answer_refused_frames` and its two calls |
| The corpus runner knows `answered`: in such a case the units tool must answer with a report, and its redirect is an error | Without it the redirect counted as `unknown`, so the cases below could not tell the two answers apart | Remove the key from the three cases and the two lines of `_run_units_tool` |

No pair is answered less safely: the units kind still never answers `independent-candidate`, and the second row turns
a refusal into `unknown`.

### 11.2 Corpus

Three cases are added, FS-UNITS-107 to FS-UNITS-109, all `units-tool` with `answered`: a write against a delete on
disjoint paths, two calls of one resource, and a file under a directory that the other unit spells in another letter
case. KU-05 names the new range.

| | |
|---|---|
| SHA-256 | `37ccb36596579d2f4cc0fdc48e25f93bf26aa3e7e9f096d7de4a80c7bf77bfa0` |
| Cases | 105: 74 `aim`, 18 `git`, 4 `units`, 9 `units-tool`. 63 expect `unknown`, 26 `conflicting`, 14 `independent-candidate`, 2 `ordered` |

Measured on 2026-12-25 on the 105 cases:

| Analyzer | `falseSafeCount` | Mismatches | Exit |
|---|---|---|---|
| This change, from the checkout (Python 3.13) | 0 | 0 | 0 |
| This change, `--installed` on the runtime of a plugin built locally from commit `f25be6c3` with Python 3.12 (macOS arm64, `treeSha256` `edf49fa382cb62f09253a668a6e435ae146bba564bc315c424d36cd3ab5428d1`) | 0 | 0 | 0 |
| `_units_disjoint` replaced by the string comparison it had before section 10 | 0 | 4 (FS-UNITS-101, FS-UNITS-103, FS-UNITS-107, FS-UNITS-109) | 2 |
| `_units_disjoint` as section 10 left it, the path rule with no regard to effect kinds | 0 | 2 (FS-UNITS-107, FS-UNITS-108) | 2 |

The two mutant rows are tests of `tests/test_false_safe_corpus.py`. The other rows of section 5 were not measured again
on the 105 cases. The `--installed` run needs `research.lab` beside `agent_braid`, and the built package has it. The
build was made once, on one platform; the two-build comparison and the Linux build are the plugin build job's and have
not run with this change.

### 11.3 Limits

- The 256 KiB limit as delivered holds for `ok` units results. The redirect still carries `constructedRequest` inline
  (about 86 KB as delivered for 32 units of short names), and the `aim` and `git` kinds keep the limit on the result
  counted once, so their reply can be about twice 256 KiB.
- On the portable server a fourth simultaneous call is admitted only while nothing is stored, because four calls
  reserve the whole inventory. Before section 10 it was refused with `inventory-full`; now the code is `admission-busy`.
- A result delivered as a reference is safe until the next result of its workspace exists; after that it goes when
  the inventory fills, oldest first.
- A request frame whose id is a lone surrogate still gets no reply (closed in section 18).
- None of this was observed in a host session.

## 12. Slots of a full inventory, and the number of Git commands (2026-12-25)

Decided by the model agent of the track under the owner's delegation of 2026-12-24. The review of this change belongs
to the pull request and is not claimed here. Sections 10 and 11 keep their text as dated.

### 12.1 A full inventory serves calls side by side

The independent review of section 11 found that a connection that had stored about 127 results served one call at a
time from then on: evidence was given up until one call fitted alone, so the inventory stayed at 127 or 128 of 128 and
a second simultaneous call had no place. Now one more artifact goes for each call that is really running, in
`tooling_mcp.ToolingService._admit` and in the `_room` and `_clear` of `plugin_mcp.PluginRouter`. Evidence of runs,
the newest result of a workspace and the artifact of a call that has not returned still never go, and when too few
artifacts can go, none goes for the running calls. This replaces, for the number of artifacts only, the row of section
11.1 that says evidence is given up only for what is stored; the bytes that running calls reserve are still not made
by evicting, so calls still take turns once more than 8 MiB is stored on the plugin, or 16 MiB on the portable
server. Undo: restore those three functions from `729bc86a`.

### 12.2 Git commands of one analysis

The adapter ran two commands for each added or edited file of a commit, and one for each of a worktree, in each of two
observations. Now the number of commands of an observation depends on the bytes of contents and of changed paths, and
not on the number of files (module text of `agent_braid/git_adapter.py`). Classifications, fingerprints, digests and refusals are those of
the previous implementation, which `tests/test_git_adapter_batch.py` keeps as the reference of a differential test,
with these exceptions:

- on macOS a commit with a decomposed Unicode name (one Linux writes as given) was refused, because Git composed the
  name on the command line and did not find it; it is now read like any other;
- the total output budget also counts what the shorter commands print about each file, up to about 100 bytes more for
  a file and an observation, and fewer commands count against the command budget;
- the list of changed files of a commit now carries modes and object ids, about 95 bytes more for each file, under the
  same 8 MB limit: by arithmetic, not by a run, a commit source with more than about 60,000 changed files is refused;
- a caller that passes its own environment without literal pathspecs (replay, the prototype) no longer has a file name
  read as a pattern;
- without a budget (the command line), the text about an object Git cannot read names its id, and not its path.

Measured on 2026-12-25 on macOS arm64 with Git 2.54, two sources with N edited files each, moved base and textual
merge on. Seconds, Git processes and the one-minute load average during the run. The machine was shared and its load
differed between runs, so the times are not a controlled comparison; the process counts do not depend on it.

| Source | N | Before | After |
|---|---|---|---|
| commit | 25 | 4.1 s, 232 processes, load 11 | 0.7 s, 40 processes, load 12 |
| commit | 100 | 13.7 s, 832, load 11 | 0.8 s, 40, load 12 |
| commit | 400 | 82.9 s, 3,232, load 16 to 26 | 0.8 s, 40, load 11 |
| commit | 2,000 | 588.8 s, 16,032, load 53 to 117 | 0.9 s, 40, load 11 |
| worktree | 25 | 2.7 s, 151, load 11 | 1.0 s, 55, load 12 |
| worktree | 100 | 7.4 s, 451, load 10 | 1.0 s, 55, load 12 |
| worktree | 400 | 58.9 s, 1,651, load 26 to 53 | 1.3 s, 55, load 11 |
| worktree | 2,000 | 190.4 s, 8,051, load 117 to 29 | 2.5 s, 55, load 11 |
| commit, `analyze-work` over stdio | 400 | 63.8 s, load 65 to 32 | 1.2 s, load 67 |
| worktree, `analyze-work` over stdio | 400 | 37.0 s, load 23 to 20 | 1.7 s, load 67 |
| commit, `analyze-work` over stdio | 2,000 | not measured | 1.0 s, load 65 |

Undo: restore `_mode` and `_snapshot` from `729bc86a`.

The analysis identifier was the same before and after in every row that has both, except over stdio, where only the
status and the size of the reply were compared. Not observed in a host session.

## 13. What a working tree hides, an empty working tree and two path rules (2026-12-26)

Two independent model agents tried to refute the pilot gate on the build of `develop` commit `fc699c4f` and reproduced
five defects over the MCP server. This section is the correction. Decided by the model agent of the track under the
owner's delegation of 2026-12-24; each item is reversible and says how. The review of this change belongs to the pull
request and is not claimed here. Sections 1 to 12 keep their text and figures as dated.

### 13.1 What changed

| | Before, on `fc699c4f` | Now | Undo |
|---|---|---|---|
| A. A working tree with an edit under `git update-index --assume-unchanged` or `--skip-worktree`, an ignored file, or a file hidden by `info/exclude` or by the ignore file of the user, against a source that changes that path | `independent-candidate`, coverage complete | `unknown`, first reason `HIDDEN_INDEX_MARK` or `HIDDEN_UNTRACKED` with the remedy, and the resource of the other source in `sharedResources`. Two working trees that mark one path: the same | Remove `_unobserved`, `_unobserved_pairs` and the `unobserved` argument of `_snapshot` and `_amend` in `agent_braid/git_adapter.py` |
| A. `core.trustctime` false or `core.checkStat` minimal in the repository | an edit that kept size and modification time was not a change | compared all the same (`_STRICT_STAT`); a difference only makes Git read the file | Remove `_STRICT_STAT` from the two `git diff` commands |
| B. The main checkout as a worktree source with an untracked repository or worktree below it (`.claude/worktrees/<name>`) | `refused`, `The bounded operation was refused` | answered; the nested path is one that Git does not read, as an ignored one | Restore the two `untracked_paths` lines of `_snapshot` |
| B. Any refusal of the adapter whose text is made of its own constants | the same sentence with no reason | the text of the refusal, for example `changed file exceeds 8 MB` | Remove `InvalidGitAnalysis.fixed` and its line in `tooling_mcp._safe_error` |
| C. A working tree with nothing written, asked with the options of the tool surface | `independent-candidate`, "Complete path-aware footprints are disjoint" | `unknown`, `WORKTREE_UNCHANGED` | Remove the `elif` of `_record` that appends it |
| D. A registered worktree that was deleted | "path is outside the configured source root or operator allowlist" | "The registered worktree no longer exists", with `plugin setup --prune-stale` and `plugin doctor` | Remove `_registered_and_gone` and `ToolingConfig.stale_worktree_roots` |
| E. `repo:src/cart.py` against `src/cart.py` | `independent-candidate` | `unknown`, cause `scheme`: the name of a path scheme with a colon and no `//` is read as `file:` already was | Restore `_parse` and `_literal` of `agent_braid/footprint_overlap.py` |
| E. `Lib/a.txt` against `lib/b.txt` | `independent-candidate` | `unknown`, cause `case-or-unicode`: two paths that part at one folded name in two spellings (rule 8) | Remove `_respelled` from `compare`, and `spelled` and `plain` from `analysis._index` |

No pair is answered less safely. Two things are answered where there was a refusal with no reason: the checkout of
row B, and the reason of a refusal whose text is the adapter's own.

### 13.2 The rule for what Git hides, and what was rejected

A hidden path is not a change of the source: the record, its digests, the provenance and the schemas are as before.
The adapter lists the hidden paths of each working tree and asks, for each pair, whether a changed path of the other
source meets one of them under the rule of `footprint_overlap`. So an ignored build directory in every working tree
changes no answer (FS-WT-102, FS-WT-103), and a sparse checkout, whose skip-worktree entries have no file, is not
`unknown`.

- **Every working tree with a hidden file is `unknown`** (coverage partial): rejected. Almost every real repository
  has ignored files, so the answer would always be `unknown`.
- **Read each marked file and compare it with its blob**, to answer `conflicting`: rejected for now. It needs the
  blob of each marked entry and the line-ending rules of the repository; `unknown` with the remedy gives the exact
  answer after one command of the user.
- **Ask Git only about the paths that other sources change** (pathspecs): rejected. A literal pathspec does not find
  `lib/a.txt` for `Lib/a.txt`, nor a file where the other source writes below it. The whole list is compared with the
  rule that every other comparison uses.
- **A new reason code**: rejected. The episode contract of System One closes the set of codes. The two `HIDDEN`
  sentences take `external-effect` and `WORKTREE_UNCHANGED` takes `no-effects`; `partial-coverage` was not used,
  because the DP-1 rule can answer `likely-independent` for it.
- **The hidden paths in the provenance**: rejected. Its schema is an input hash of the assurance records. The path is
  in `sharedResources` of the pair.
- **Ignored files of two working trees against each other**: not compared. Each tree has its own build output.

For C the choice was between `unknown` and a second reason line beside `independent-candidate`. It is `unknown`: the
tool is asked before or during the work, an empty working tree says nothing of what will be written there, a caller
acts on the class and not on a second line, and a branch with no commit of its own was already `unknown`. Replay and
the runtime, which call without the options on records of finished work, keep the observed fact, and so does
FS-GIT-104, a commit source asked without the options: its expectation is not changed.

### 13.3 What stays hidden

Said in `UNOBSERVED_LIMIT` of every report with a worktree source, in KU-09 of the corpus and in the release notes:

- a hidden file on a path that no other source of the request changes;
- a change of the executable bit alone where the repository sets `core.fileMode` to false;
- uncommitted changes inside a submodule (as before; a pair with a source that changes the submodule entry is
  `unknown` already, because that change is not a supported one);
- an edit that keeps the size of a file and sets its modification time back, when its change time falls in the same
  second as the one the index holds: Git 2.54 on macOS compares whole seconds;
- a working tree whose index listing passes 8 MB, about 240,000 files: answered `Git observation failed
  (output-limit)`, where before it was answered.

### 13.4 Corpus

Seventeen cases are added and none is removed or relaxed. A new route, `git-worktree`, makes linked working trees in
the temporary repository and asks with the two options of the tool surface. KU-06 is rewritten to say what the new
cases cover, and KU-09 is added.

| Cases | |
|---|---|
| FS-WT-001, 002, 006 | an edit under assume-unchanged, under skip-worktree, and two working trees that mark one path: `unknown` |
| FS-WT-003, 004, 005 | an ignored file, a file in an ignored directory, a file hidden by `info/exclude`: `unknown` |
| FS-WT-007, FS-WT-101 | a nested repository where a branch writes: `unknown`; with the branch elsewhere: `independent-candidate` |
| FS-WT-008 | a working tree with no change: `unknown` |
| FS-WT-009 | the same file edited in the open: `conflicting` |
| FS-WT-102, 103 | hidden paths that nobody else writes, and ignored files in two working trees: `independent-candidate` |
| FS-AIM-060, FS-GIT-009, FS-AIM-107 | `Lib/a.txt` against `lib/b.txt`: `unknown`; against `Lib/b.txt`: `independent-candidate` |
| FS-AIM-061, 062 | `repo:src/cart.py` against `src/cart.py` and against `repo://shop/src/cart.py`: `unknown` |

| | |
|---|---|
| SHA-256 | `99ca79fcda58209b0f73b064761edfd69774fb40692c7c2f56b7a929c8fb9b45` |
| Cases | 122: 78 `aim`, 19 `git`, 12 `git-worktree`, 4 `units`, 9 `units-tool`. 75 expect `unknown`, 27 `conflicting`, 18 `independent-candidate`, 2 `ordered` |

Measured on 2026-12-26 on the 122 cases, from the checkout with Python 3.13 and Git 2.54 on macOS arm64:

| Analyzer | `falseSafeCount` | Mismatches | Exit |
|---|---|---|---|
| This change | 0 | 0 | 0 |
| `_unobserved` replaced by one that finds nothing | 6 (FS-WT-001 to FS-WT-006) | 6 | 1 |

The second row is a test of `tests/test_false_safe_corpus.py`. The `--installed` run on a built plugin was not made
with this change: the plugin build job runs it. The administrator guide of the pilot gives the number of cases that
were observed on the pilot build, 105; `tests/test_pilot_docs.py` compares that number with the corpus and fails until
that guide, which another change is rewriting, gives the number observed on the next build.

### 13.5 Pinned expectations that changed

Five rows of `tests/test_footprint_overlap.py` expected `disjoint` and are now `unknown` by rule 8: `"src"/a.py`
against `src/b.py/c`, `"src/a.py",` against `src/b.py`, `a：s/c` against `a/d`, `a／b` against `a/c` and
`x／a:s／b` against `x/c`. The first two are a quoted and a plain spelling of one directory. The last two are the
price of reading a full-width solidus in the direction that joins more paths, which a property test of that module
requires. One row of `tests/test_git_adapter_batch.py` expected the refusal of a nested repository, and its bound on
the number of commands is 45 where it was 40.

### 13.6 Cost

Two more Git commands for each observation of a working tree, and each source is observed twice. Measured on
2026-12-26 on macOS arm64 with Git 2.54: one working tree with one edited file against one branch, moved base and
textual merge on, the best of three runs, on a shared machine with a load average of 6 to 8.

| Repository of the working tree | Before | After |
|---|---|---|
| 20,000 tracked files | 1.27 s, 45 commands, 2 KB of output | 1.41 s, 49 commands, 1.3 MB |
| the same, with 30,000 ignored files in 50 directories of one ignored directory and 20,000 ignored files beside the sources | 1.35 s, 45, 2 KB | 1.79 s, 49, 2.5 MB |
| the same 20,000 files as a sparse checkout of one directory in 200 | 0.80 s, 45, 2 KB | 0.93 s, 49, 1.3 MB |

The index listing is 33 bytes for each file here, in each of the two observations. The times are not a controlled
comparison; the command counts and the bytes do not depend on the load. Not observed in a host session.

## 14. Second pass on what a working tree hides, sources that share history, and the `aim` refusals (2026-12-26)

Two independent model agents reviewed the change of section 13 and both asked for changes. This section is the
answer, by another model agent of the track under the owner's delegation of 2026-12-24; each item is reversible and
says how. The review of this change belongs to the pull request and is not claimed here. Section 13 keeps its text
and figures as dated; where this section says otherwise, this section holds.

### 14.1 What changed

| | After section 13 | Now | Undo |
|---|---|---|---|
| An index entry marked skip-worktree whose file was deleted or renamed, outside a sparse checkout | `independent-candidate`: the mark counted only with its file there | `unknown`, `HIDDEN_INDEX_MARK`. Outside a sparse checkout (`core.sparseCheckout` not true) every marked entry counts | The `disk` argument of `_Marks` in `agent_braid/git_adapter.py` |
| A change that only the index holds: staged and then undone on disk, or a staged new file that was deleted (also on `fc699c4f`) | `independent-candidate` | `unknown`, `HIDDEN_STAGED`: one `git diff --cached` against the start commit, less the paths the files already show as changed | `staged` in `_hidden` |
| `B` made on `A`, restoring what `A` changed and adding a file (also on `fc699c4f`) | `independent-candidate` | `ordered`, `SOURCE_ANCESTRY`, constraint `serialize-or-isolate` | `_related` and its argument of `_amend` |
| Two sources with a commit in common that the base does not hold, neither holding the whole of the other | by their paths from the base | never `independent-candidate`: `unknown`, `SHARED_HISTORY` | the same |
| An ignored name that appears or goes between the two observations of a working tree | the call failed: `Git source changed during observation` | answered. What a tree hides is listed once, after the two observations of its changes agree | `_record` |
| The index listing of a large repository or of a sparse checkout of one | refused past 8 MB of listing (`output-limit`) | read as a stream; only marked entries are kept. 150,000 entries of 64 bytes in a sparse checkout: answered | `_git_stream` in `agent_braid/git_adapter.py`; `git_process.py`, whose bytes earlier evidence binds, is not changed |
| A branch that adds a file inside a directory that the working tree ignores as a whole (`.claude/`, `node_modules/`) | `unknown`, with a remedy that read as "remove the directory" | the path is looked for on disk, with no link followed: `unknown` only when something is there | `_Disk` and its use in `_hidden_pairs` |
| A nested repository or worktree where the other source writes | the sentence of an ignored file, "remove it, move it or commit it" | `HIDDEN_NESTED`: ask about that working tree as a source of its own, or move it | the constant |
| A hidden name that is not UTF-8 | the call failed | kept as bytes and compared: it is never reported | `_name` |
| `completenessBasis: declared-not-observed` on an `independent-candidate` Git pair | present | absent: the adapter observed the effects. An AIM pair of declared records keeps it | `not observed` in `analysis._interaction` |
| A malformed `aim` request | `expected AIM record or nonempty AIM array at /` for every shape | the place and the accepted form of each case, and up to five structural errors in one refusal (14.5) | `_Structural` and `_records` in `agent_braid/analysis.py` |
| A stdio frame with a readable id and a lone surrogate, as an escape or as bytes | no reply | the error `Invalid Request` for its id, cause `frame-malformed` | the two blocks of `agent_braid/tooling_mcp.py` |

`-c core.untrackedCache=false` is gone from the commands: `git ls-files` does not use that cache in either mode of
`status.showUntrackedFiles`, and the test that held the option passes without it, in both modes.

### 14.2 Sources that share history: why `ordered`, and what else was considered

Every source is compared from the base. A commit that two sources share and the base does not hold is therefore
counted in both, and a later change that undoes it leaves no path. The adapter now lists, with one `git rev-list
--parents` for the request, the commits each source reaches and the base does not.

- **`ordered` when one source holds the whole of the other** (the tip of a commit source is the other's tip or one of
  its own commits; for a working tree the tip is its `HEAD`). The report has that class for a pair with a fixed order,
  the reason table already had the sentence, and the episode contract already said that a pair ordered by
  `source-ancestry` has no declared dependency. `unknown` would be true and less useful: a stacked branch is the
  ordinary case, and its order is known. It also replaces `conflicting`: both sources show the paths of the shared
  commits, which is no conflict between them.
- **`unknown` for any other pair with such a commit in common**: two branches on one unmerged commit, and a commit
  made on the `HEAD` of a working tree, which does not hold the uncommitted files. No order follows, and the paths
  from the base do not show what each did after the shared commit.
- **Equal commits** are `ordered` by the same rule: each holds the whole of the other.
- **A source whose tip the base reaches** is related to nothing: the base as a source, a working tree on the base, a
  source behind a moved base. So FS-GIT-104 and the ordinary request, worktrees on the base against branches from
  it, are answered as before, and the command is not run when fewer than two sources have a tip other than the base.
- **The constraint** is `serialize-or-isolate`. `preserve-dependency-order` would name a dependency that nobody
  declared, and the vocabulary is closed.
- **Rejected: one `git merge-base --is-ancestor` for each pair.** 32 sources are 496 pairs and the budget is 512
  commands. The one listing costs 82 bytes for each commit of a line of history that the base does not hold.
- **Rejected: compare each pair from its own merge base.** It is the exact answer and it is another adapter: the
  record, the digests and replay are bound to one base.

### 14.3 The two doubts of the first pass

**Rule 8 is wider than its hazard.** Kept as it is. The hazard is one directory entry in two spellings that some
file system joins (`Lib/` and `lib/`). The rule also answers `unknown` where the two spellings differ by a quotation
mark, by closing punctuation or by a full-width separator, which no file system joins: the five pinned rows of
13.5. A narrower rule needs a second fold, of what file systems join and nothing else, kept equal in three places
(`footprint_overlap.compare`, the index of `analysis` and `git_adapter._Paths`), and it would move answers toward
`independent-candidate` for strings that rule 7 already calls doubtful. The price of the wide rule is `unknown` for
paths that a writer left decorated; the second review drew 372,000 pairs from the 6,627 tracked paths of this
repository and found none whose answer the rule changes. One fold, one meaning of "the same name".

**The edit of the SPEC-066 episode contract.** The governance allows it, and the edit stays. The frozen record of
SPEC-066 is `assurance.json`: its authority and evidence snapshots are `historical`, bound to commit `c9625960` and
verified from Git history (`docs/development/SPEC_KIT.md`, "Later additions do not rewrite a closed decision; they
remain outside its historical claim"); this change does not touch it and runs no `snapshot`. The contract file is
not in that binding. It was amended in place twice after the approval of 2026-11-10, by pull requests #2051 and
#2074, and says so itself ("The set was widened in place on purpose"). The edit adds rows to a table of sentences
that are compared and never stored, adds no code and changes no schema; a test holds the table equal to
`analysis_reasons.REASON_CODES`, so a new sentence cannot exist without its row. A design with no new sentence was
considered and rejected: the only existing sentence with a fitting code, "External, transforming, destructive, or
unknown effects require adapter semantics", names no remedy, and the remedy is what makes the answer useful. The
owner sees the edit in the pull request, as for the two before it.

### 14.4 What stays hidden

Said in `UNOBSERVED_LIMIT` of every report with a worktree source, in KU-06 and KU-09 of the corpus, in
`docs/tooling/NATIVE_PLUGINS.md` and in the known limits of the release notes:

- a hidden file on a path that no other source of the request changes, and ignored files of two working trees
  against each other;
- in a sparse checkout, a file deleted behind its skip-worktree mark: there a mark with no file is the normal state;
- a path that meets a wholly ignored directory only in another letter case or normalization is `unknown` without a
  look on disk;
- which of two working trees hides the path: the sentence does not say, and `sharedResources` names the path;
- a change of the executable bit alone where `core.fileMode` is false, uncommitted changes inside a submodule, and
  the same-second edit of 13.3;
- a working tree with more than 8 MB of ignored names outside any ignored directory, about 200,000 files, is
  refused (`output-limit`), and so is a request whose sources hold more than about 97,000 commits that the base
  does not. Neither was run. The limit of 240,000 tracked files of 13.3 is gone.

### 14.5 The `aim` refusals

| Request sent as `aim` | Refusal |
|---|---|
| an envelope without `analysisInputVersion` | `invalid analysis input envelope at /; expected an object with exactly the properties analysisInputVersion, operations, source (missing analysisInputVersion)` |
| an envelope with another version | `unsupported analysis input version at /analysisInputVersion; expected the constant 0.1.0-alpha` |
| a `units` or a `git` request | `the request has the form of kind units at /; expected kind units for this request, or for kind aim ...` (the tool surface; the kind is known by a member only that kind has) |
| text | `the AIM request is a string at /; expected ..., and not a string` |
| text that holds a JSON object or array | `the AIM request is a string that holds JSON at /; expected the JSON value itself, an object or an array, and not a string that holds it` |
| anything else | the sentence as before, with the three accepted forms spelled out |

An object is read as an envelope when it has one of the three envelope members and no `aimVersion`. One refusal
names up to five structural errors (`analysis.MAX_STRUCTURAL_ERRORS`): the first as it was, each other after
`; also:`, one for each field of a record at most, across the records of the request, in the order of the checks.
Items that are no objects are named first, before any record is read. A semantic refusal (a duplicate identifier, a
cycle) is alone, as before. `InvalidAnalysis.errors` holds them. Nothing of the request is repeated: a string is
parsed only to tell the two string cases apart, and unknown keys are the tokens they were.

### 14.6 Corpus

Seventeen cases are added and none is removed or relaxed: 139 cases. The `git` route gains `shared`, `onTopOfLeft`
and `sameAsLeft`; the `git-worktree` route gains `stage`, `remove`, `rename`, `head`, `onTopOfLeft` and `movedBase`.
KU-06 and KU-09 are rewritten.

| Cases | |
|---|---|
| FS-GIT-010, 011, 012 | a commit on top of the other (also behind a moved base), and two sources at one commit: `ordered` |
| FS-GIT-013 | two branches on one commit that the base does not hold, one of which undoes it: `unknown` |
| FS-GIT-014, 015, FS-GIT-105 | a base that moved on a file of a source, and on a file inside a path of a source: `unknown`; a base that moved elsewhere: `independent-candidate` |
| FS-WT-010, 011 | a skip-worktree file that was deleted, and one that was renamed: `unknown` |
| FS-WT-012, 013, 014, FS-WT-105 | a staged edit undone on disk, a staged new file deleted, two working trees that stage one path: `unknown`; staged on another path: `independent-candidate` |
| FS-WT-015 | an edit behind a mark, behind a moved base: `unknown` |
| FS-WT-016, 017 | a working tree checked out on a commit source: `ordered`; a commit on the `HEAD` of a working tree: `unknown` |
| FS-WT-104 | a branch that adds a file inside a wholly ignored directory where nothing is at that path: `independent-candidate` |

| | |
|---|---|
| SHA-256 | `e1bed82e1f650a7da7d3576149663553011df3c707c6f579ba0d86892ba2d443` |
| Cases | 139: 78 `aim`, 26 `git`, 22 `git-worktree`, 4 `units`, 9 `units-tool`. 85 expect `unknown`, 27 `conflicting`, 21 `independent-candidate`, 6 `ordered` |

Measured on 2026-12-26 on the 139 cases, from the checkout with Python 3.13 and Git 2.54 on macOS arm64:

| Analyzer | `falseSafeCount` | Mismatches | Exit |
|---|---|---|---|
| This change | 0 | 0 | 0 |
| `_hidden` replaced by one that finds nothing | 12 (FS-WT-001 to 007, FS-WT-010 to 014) | 12 | 1 |
| `_related` replaced by one that finds nothing | 4 (FS-GIT-010, 011, 013, FS-WT-017) | 6 | 1 |

The last two rows are tests of `tests/test_false_safe_corpus.py`. The `--installed` run on a built plugin was not
made. The administrator guide of the pilot still gives 105, the number observed on the pilot build, and
`tests/test_pilot_docs.py` fails on that one comparison until the guide, which another change writes, gives the
number observed on the next build.

### 14.7 Cost

Four more Git commands for each working-tree source, once, where section 13 had two in each of two observations;
one more for a request in which two sources have a tip other than the base. Measured on 2026-12-26 on macOS arm64
with Git 2.54 and Python 3.13: one working tree with one edited file against one branch, moved base and textual
merge on, the best of three runs in one process, each version in three processes, with a load average between 2.3
and 4.7 and no other test running. The command counts and the bytes do not depend on the load.

| Repository of the working tree | `fc699c4f` | After section 13 (`e23d75c8`) | Now |
|---|---|---|---|
| 20,000 tracked files | 1.02 to 1.06 s, 45 commands, 2 kB kept | 1.12 to 1.14 s, 49, 798 kB | 1.08 to 1.12 s, 49, 2 kB |
| the same, with 30,000 ignored files below one ignored directory and 20,000 ignored files beside the sources | 0.88 to 0.89 s, 45, 2 kB | 1.21 to 1.23 s, 49, 1,473 kB | 1.14 to 1.18 s, 49, 340 kB |
| the same 20,000 files as a sparse checkout of two directories in 201 | 0.80 to 0.83 s, 45, 2 kB | 0.92 to 0.94 s, 49, 798 kB | 0.88 to 0.89 s, 49, 2 kB |
| 150,000 tracked files with paths of 64 bytes, as a sparse checkout of one directory | 0.88 to 0.90 s, 45, 2 kB | refused in 0.3 s (`output-limit`) | 1.11 to 1.16 s, 49, 2 kB |

Read with care: the second row costs about 0.28 s more than on `fc699c4f`, a third more, and the table of 13.6 gave
too low a figure for the same case (the second review measured about twice the time of `fc699c4f` for one call).
Most of what is left is not Git: the four commands take about 0.06 s there when run by hand, and the rest is the
20,000 ignored names that lie outside any ignored directory, which are folded one by one in Python for the
comparison. A build directory or `node_modules/` is one name and costs nothing of that. The last row costs about 0.25 s more than
on `fc699c4f`: 150,000 lines are read and the directories that are not there are looked for once each. Not measured:
several calls at once, several working trees in one request, and a host session.

## 15. Corrections after the review of section 14 (2026-12-26)

A model agent reviewed the change of section 14 and asked for changes: two important findings and nine minor
ones. This section is the answer, by another model agent of the track under the owner's delegation of 2026-12-24;
each item is reversible and says how. The review of this change belongs to the pull request and is not claimed
here. Section 14 keeps its text and figures as dated; where this section says otherwise, this section holds.

### 15.1 What changed

| | After section 14 | Now | Undo |
|---|---|---|---|
| A working tree with a merge that is not committed, whose files back out what the merged source changed | `independent-candidate` against the merged source: its next commit has that source as a parent, and the change is lost when both are taken | `unknown`, `WORKTREE_MIDWAY`, for every pair of that working tree | `midway` in `_hidden` and its line in `_hidden_pairs`, `agent_braid/git_adapter.py` |
| A working tree whose rebase stopped with no conflict (`rebase -x`, `edit`, `break`), against a branch that edits a path of a commit not yet replayed | `independent-candidate` | the same sentence. Also a patch series, a cherry-pick, a revert and a bisect that were started and not finished | the same |
| A mark or an ignore rule taken away between the last diff and the listing of what the tree hides | `independent-candidate`: neither diff saw the edit, and the listing no longer showed the mark | the listing is taken between the two observations, so the second one sees the file as a change and the call is refused (`Git source changed during observation`), as for any source that changed | the order of the three calls in `_record` |
| An ignored file of one working tree on a path that only the index of another holds (force-added, then deleted on disk) | `independent-candidate` | `unknown`, `HIDDEN_UNTRACKED`; a nested repository on such a path gives `HIDDEN_NESTED`. The two sentences now end "changes or holds in its index only" | the condition `cause in _IN_THE_INDEX` in `_hidden_pairs` |
| A path below a wholly ignored directory, where the file system tells `out.o` from `Out.o` | read from the code only: the exact look finds nothing, so `independent-candidate` | the directory where the path stops is listed once and its names are folded as `footprint_overlap` folds them: a name in another letter case or normalization form holds the path, on every file system | `spellings` of `_Disk.holds` |
| `core.sparseCheckout` true in the shared configuration with no sparse checkout, and a file deleted behind a hand-set skip-worktree mark | `independent-candidate` | `unknown`, `HIDDEN_INDEX_MARK`: the exemption of an absent entry also needs the pattern file of the working tree (`info/sparse-checkout` in its Git directory) | that condition in `_hidden` |
| The other source adds files below a directory that the working tree ignores as a whole, and the working tree has ignored files outside any ignored directory | one index of all the ignored names was built for each such path: 36.6 s for 200 paths and 20,000 names, no answer for 2,000 paths | the names are indexed once for each source; a lookup that leaves the directory out costs the directory and not the index (`_Paths.meets(path, without)`): 1.81 s and 1.84 s (15.4) | the last line of the inner `meets` of `_hidden_pairs` |
| The streamed `git ls-files -v` | inherited the standard input of the server; a Git that could not start was an invalid request; its processor time and memory were not added to the budget | no input (`DEVNULL`), `GitProcessStartFailure` under a budget, and the usage is sampled, as in `run_git` | `_git_stream` |
| An `ordered` pair of two Git sources | carried "Complete path-aware footprints are disjoint." | does not. The texts say that the pair does not name the earlier source and how the caller finds it | the filter in `_amend` |

### 15.2 Choices, and what was rejected

- **One rule for every command that stopped, and `unknown`.** The review proposed to read `MERGE_HEAD` and to count
  the pending parents among the commits of the working tree, with `ordered` when the other source is one of them.
  Rejected for the coarser rule: a working tree that holds the file or the directory of an unfinished command in its
  Git directory (`MERGE_HEAD`, `CHERRY_PICK_HEAD`, `REVERT_HEAD`, `REBASE_HEAD`, `BISECT_LOG`, `rebase-merge`,
  `rebase-apply`, `sequencer`) is `unknown` against every source. It closes the pending merge and the stopped
  rebase with one look and no parsing of a file of the repository, it needs no object that may not exist, and it is
  true of an octopus merge too. `ordered` would say that an order is fixed, and a merge that is not committed can
  still be given up; the sentence "One source commit is an ancestor of the other." would not be true of it. The
  price is `unknown` for a working tree mid-merge against a branch it has nothing to do with, for as long as the
  command is open; the sentence names the remedy. A conflict already gave `unknown` (partial coverage).
- **The code of the new sentence is `history-incomplete`.** The set of codes is closed. What is missing is the
  history that the next commit of the working tree will have; the code is outside the two that the DP-1 rule
  accepts. The sentence is added to the table of the SPEC-066 episode contract, as the six of section 14 were, for
  the reasons of 14.3; no `snapshot` was run and `assurance.json` is not touched.
- **The listing between the observations, not inside both.** One listing, so the churn of ignored files still cannot
  fail a call. A mark removed before it is a change that the second observation sees; one removed after it was
  listed. No extra command.
- **A counted index, not a cache for each directory.** The review proposed one index for each set of directories
  left out. A branch that adds a file below each of 2,000 ignored `__pycache__/` directories would build 2,000 of
  them. `_Paths` now counts how many paths stand behind each key, and a lookup subtracts the few paths left out. A
  test holds `meets(path, without)` equal to the index of the rest, and another counts the indexes built for 2 and
  for 60 paths of the other source.
- **The spelling look only where the path stops, and not for the entries of a sparse checkout.** Git writes those
  by their exact names; a look by spelling there would count `Lib/x` as checked out beside a `lib/`.
- **The direction of an `ordered` pair is not added to the report.** The interaction has no field for it and the
  provenance schema is bound by replay. The texts name `git merge-base --is-ancestor` on the two `resolvedSource`
  commits. The sentence of `SOURCE_ANCESTRY` is stored by earlier episodes and is kept; `analysis_reasons` now says
  that it also stands for equal commits and for a working tree checked out on the commit source.
- **The sparse exemption does not match the pattern file.** Only its presence is asked. Matching the patterns would
  be a second implementation of Git's own rules.

### 15.3 What stays hidden

Said in `UNOBSERVED_LIMIT`, in KU-06 and KU-09 of the corpus, in `docs/tooling/NATIVE_PLUGINS.md`, in
`docs/pilot/EXAMPLES.md` and in the known limits of the release notes; the list of 14.4 holds, with these changes:

- a working tree is known to be midway only by what the command leaves in its Git directory. A history changed by
  other means (`git read-tree`, `git update-ref`, a file of the command removed by hand) is not told apart;
- in a real sparse checkout, a file deleted behind a skip-worktree mark is still not observed;
- a directory with more than 100,000 entries is not compared name by name: it counts as holding the path, so the
  answer is `unknown` there;
- an `ordered` pair does not name the earlier source;
- the look by spelling was run on macOS with an `os.lstat` that tells the spellings apart, as a case-sensitive file
  system does; no case-sensitive volume was used.

### 15.4 Corpus and cost

Four cases are added and none is removed or relaxed: 143 cases. The `git-worktree` route gains `mergeLeft` and
`stoppedRebase`, and `stage` now adds an ignored file too. KU-06 and KU-09 are rewritten.

| Cases | |
|---|---|
| FS-WT-018 | a merge of the left source that is not committed, with its change backed out in index and files: `unknown` |
| FS-WT-019, FS-WT-106 | an ignored file of one working tree on a path that only the index of the other holds: `unknown`; the same two trees with the index-only change elsewhere: `independent-candidate` |
| FS-WT-020 | a rebase that stopped after its first commit, against a branch that adds the file of the commit not yet replayed: `unknown` |

| | |
|---|---|
| SHA-256 | `8eb387c65dd6e269483f2cb0656824ef4762b109701c11b8c4a14f9df89222a2` |
| Cases | 143: 78 `aim`, 26 `git`, 26 `git-worktree`, 4 `units`, 9 `units-tool`. 88 expect `unknown`, 27 `conflicting`, 22 `independent-candidate`, 6 `ordered` |

With `_hidden` replaced by one that finds nothing, FS-WT-018, 019 and 020 are false-safe with the twelve of 14.6:
`falseSafeCount` 15, exit 1 (a test of `tests/test_false_safe_corpus.py`). This change: 0 and 0, exit 0.

Cost, measured on 2026-12-26 on macOS arm64 with Git 2.54 and Python 3.13, through `ToolingService.invoke`
(`analyze-work`, kind `git`, so with a moved base and the textual merge): a repository of 20,000 tracked files, and
a linked working tree with 30,000 ignored files below `node_modules/`, 20,000 ignored `*.o` beside the sources, an
ignored `dist/` with one file, and one edited file. Best of three calls in one process, three processes for the
first row, load average between 3.3 and 3.5.

| Other source | `fc699c4f` | After section 14 (`72ae1d23`) | Now |
|---|---|---|---|
| a branch that edits one file elsewhere | 1.44 to 1.46 s, 50 commands | 1.71 to 1.72 s, 54 | 1.74 to 1.75 s, 55 |
| a branch that adds 200 files below `dist/gen/` | 1.46 s | 36.64 s (one call) | 1.81 s |
| a branch that adds 2,000 files below `dist/gen/` | 1.49 s | not answered in 600 s (the review) | 1.84 s |
| the first row, four calls at once in one process | 1.79 s | 2.44 s | 2.43 s |

So one working-tree source of that shape costs about 0.3 s more than on `fc699c4f`, and four calls at once about
0.65 s more: the Git commands are five (one more than in section 14, the Git directory of the working tree), and
the rest is Python that folds the 20,000 ignored names outside any ignored directory, once for each source,
holding the interpreter while it does. That part grows with those names, about 9 microseconds each, and no longer
with the paths of the other source: each of them costs a lookup and one `lstat`. It is under no Git budget; the
limit of 8 MB of ignored names (about 200,000) bounds it at about 2 s. A directory where a path stops is listed
once for each source, at most 100,000 names. Not measured: several working trees in one request, and a host
session.

## 16. Third pass: the minor findings of the review of section 15 (2026-12-26)

The review of section 15 found no false `independent-candidate` on the tool surface and left seven minor findings.
Six are closed here and one is kept with its reason, by a model agent of the track. The owner allowed on 2026-12-26
that another model than the one first named does this work and its reviews. The review of this change belongs to the
pull request and is not claimed here. Where this section says otherwise than an earlier one, this section holds.

| | After section 15 | Now | Undo |
|---|---|---|---|
| A grafts file or a replace ref, on the path without the two options (replay, runtime, command line) | a graft that cuts `B` from `A` gave `independent-candidate`; the tool surface answered `unknown` | never `independent-candidate`, on both: `HISTORY_INCOMPLETE`, and `unknown` unless a conflict or a declared dependency gives another class | the `_history_rewritten` branch of `_related` |
| A shallow clone in which a source reaches, past the base, a commit whose parents are missing | by their paths from the base, also on the tool surface when the base is still an ancestor (a merge) | the same, for the pairs of that source that the visible history does not already relate. Found while closing the item above | `cut` in `_related` |
| More than about 100,000 commits past the base | refused (`output-limit`) | read as a stream. The listing has the parents after their children (`--topo-order`), so only the parents still to come are kept and no number of commits is refused; the time limit of a command holds | `_Reach` |
| A working tree that changes during the call, at the tool | `Git observation failed; no relationship was determined` | `Git source changed during observation; ask again when nothing writes to it; no relationship was determined`. Any other refusal made of constants is shown the same way | the order of the branches in `ToolingService._safe_error` |
| The remedy of `HIDDEN_STAGED` for a working tree whose `HEAD` is past the base | `commit it, or take it back with git restore --staged`: the second does nothing there | `commit the files as they are, or take a staged change back with git restore --staged` | the constant and its two copies |
| Ignored files are listed once | said in the module text | said in `UNOBSERVED_LIMIT` too | the constant |
| The time limit of a listing read as a stream | no test | a test with a program that never ends, with and without a budget | the test |

Kept: `_git_stream` repeats the process control of `git_process.run_git`. Earlier evidence binds the bytes of
`git_process.py`, so the two are not joined here.

Cost: two more Git commands for a request in which two sources are past the base (two commits: 37 before, 39 now; two
working trees: 65 and 67), none for a working tree on the base against one branch, and a third where one of the
sources reaches a commit with no parent. A history of 120,000 commits past the base was answered in 2.1 s.

## 17. Corrections of the security review of alpha.9 to `17a69311` (2026-12-27)

The review found nothing critical or high and approved the commit. These findings were corrected all the same before
the pilot, because each correction is small. Three more passes showed that some of the first corrections could be
avoided, and found the rows of the submodule and the monitor; the table shows the state after all of them. Since three
of the passes found the same kind of defect in `analyze` and `prepare`, these two now read the user's repository under the
environment of `analyze-work`, except for the fetch of the scratch repository, and `EveryProgramTests` sets the settings
listed in `PROGRAM_SETTINGS` at once.

| | On `17a69311` | Now | Undo |
|---|---|---|---|
| A hook that the repository's configuration defines (`hook.<name>.command`, or `hook.command` without a name) and a working-tree source | Git started it when it wrote the index | the source is refused, as with a `clean` filter; its commits are analysed | the second setting of the loop in `_snapshot` |
| A missing object of a partial clone, in `analyze` and `prepare` | Git started the program of `remote.<name>.uploadpack` | not asked for (`GIT_NO_LAZY_FETCH`), as in `analyze-work` | `_build_evidence` of `git_replay.py` |
| The same in `analyze-work` with a Git older than 2.45 | as above; simulated without the variable | the only transport allowed has a name with a line break, which matched no helper and no alias that we tried (`GIT_ALLOW_PROTOCOL`) | `FIXED` in `git_analysis_env.py` |
| Many paths in hundreds of nested directories | about 2.3 MB of memory for each path 480 deep | refused with its reason when the estimate of one index passes 500 MB; counted from the folded names, since one name can fold to thousands of directories; a test holds the estimate above the real use in seven shapes | `INDEX_SIZE`, `_Paths.size` |
| A branch that moves a checked-out submodule, in `analyze` and `prepare` | Git started the external diff that the submodule's configuration names | the patch step uses the fixed options of every analysis command | `_patches` of `git_replay.py` |
| The same branch, and `core.fsmonitor` of the repository, in `analyze` and `prepare` | Git started the monitor | the analysis and the diffs of both run under `analysis_environment()` | `source_env` in `git_replay.py` and `git_runtime.py` |
| `analyze` and `prepare` on a root that became a pointer to another repository | answered with commit ids of that repository | the check of `analyze-work` runs first | `_confirm_source` of `tooling_mcp.py` |

Not corrected: the laboratory command for parallel integration, which the MCP server does not use, keeps its own
environment; with a Git older than 2.45, `analyze` and `prepare` can still start that program, because a replay needs
the `file` protocol; `git diff` can write the index of the analysed working tree again with new dates (corrected in
section 18). The administrator guide says both. A Git older than 2.31 does not know the variables that turn off the monitor and the hooks
(run as a simulation): the pilot guides ask for 2.31 or later, and nothing refuses an older one. One more Git command for each observation of a working tree.

After alpha.10 the code corrects three of these ([why each boundary](../../../agent_braid/git_analysis_env.py), "The version of
Git"). Each was run with the installed Git 2.54.0 behind a script that gives an older version, and then with real old versions;
what that run showed is below the table.

| | On `4649b603` | Now | Undo |
|---|---|---|---|
| A Git older than 2.31 | used; the monitor and a hook of the repository could start | refused with one fixed reason before the first command in a repository, in every analysis, replay and private run, in registration and discovery; a hook check answers `{}` and records `git-unavailable` | `git_refusal` in `git_analysis_env.py`; `_require_git` in `git_adapter.py`, `git_runtime.py` and `plugin_registry.py` |
| `analyze` and `prepare` with a Git older than 2.45.1 and a partial clone | Git could start the program of the promisor remote | refused before the fetch when the repository has any of the three settings that make a promisor remote, or when the path is not itself a repository; every other repository is replayed, and `analyze-work` is unchanged | `fetch_from` in `git_replay.py` and `git_runtime.py` |
| The laboratory command for parallel integration | its own environment, without `GIT_NO_LAZY_FETCH` | its analysis and its diffs run under `closed_environment()`, no command of it asks for a missing object, and the command line asks both questions first. The command accepts a repository of another user, so the second question reads the settings of such a repository too. A script that calls `run_prototype` itself does not ask the second one | `closed_environment` in `git_adapter.py` and `git_replay.py`; `_refuse_unsafe_git` in `cli.py` |

Real old versions (run 52406057642 of `old-git.yml`, on `8a86fee1`; the six records were read). The jobs built Git 2.30.2, 2.31.0,
2.39.0, 2.43.0 and 2.45.0, and the sixth used the 2.39.5 of Debian 12, all on Linux x86_64. In every version no planted program
started through Agent Braid, in any of the 16 tries of each job. The controls show that plain Git commands do start them: in all
six versions `git status` started the monitor and the hook, `git diff` the monitor, and `git cat-file` the program of the promisor
remote. A plain `git fetch` started that last program with the five built versions and not with the one of Debian; the rule goes by
the number and refuses the partial clone there too. 2.30.2 was refused in every way but one that
this run cannot tell: the hook check answered `{}`, as it does with every version. From 2.31.0 on, commits and working trees were
answered in the repositories of the user itself, and `analyze`, `prepare` and the integration command refused the partial clone. So findings 3 and 26 of the security
review are corrected for what these jobs tried.

A review found one more shape after that run. `git config` looks for a repository in the directories above, and the fetch does not:
for a directory `x` of a repository, with a partial clone `x.git` beside it, the question read the outer repository and the fetch
opened `x.git` and started its program. The question now names the Git directory that the fetch opens, so `x` is refused. This was run
only with the script in front of Git 2.54.0. The trial has a row for it (`beside`), and one for what the hook check records; both
wait for the next run of the six jobs.

The boundary is 2.45.1 and not 2.45: 2.45.0 knows the variable, but its `git pack-objects` still asks for the objects that it sends
(read in its source). `git version` is asked once for each analysis, tool call or hook check; the textual merge asked it before.

The ownership commands (`check-ownership` and `audit-isolation`) are not covered. They keep their own environment and do not ask for
the version: with the installed Git 2.54.0, the diff of a working tree that they run started the file system monitor and a hook that
the repository names. This was so before, and it is an open finding for the track that may change `ownership_cli.py`.

## 18. Corrections after the pilot gate refused `2c6bdc8d` (2026-12-27)

The independent review of the pilot build found a false `independent-candidate` and a written step of the task that was
not done; a line-by-line audit of the written acceptance and a new search found more. All of them are closed here, by a
model agent of the track. The review of this change belongs to its pull request and is not claimed here. Where this section says
otherwise than an earlier one, this section holds.

| | On `2c6bdc8d` | Now | Undo |
|---|---|---|---|
| A submodule that `ignore = all` hides, in a committed `.gitmodules`, in `submodule.<name>.ignore` or in `diff.ignoreSubmodules`; the two sources are commits, or the base moved | the change of the submodule was not seen: `independent-candidate` | every diff of an analysis has `--ignore-submodules=dirty` | `DIFF_OPTIONS` of `git_analysis_env.py` |
| A working tree in which only the date of a file changed | `git diff` wrote the index again, and held its lock meanwhile: a `git add` of the user could fail | every command reads a private copy of the index that keeps its date. New objects go beside the copy: Git writes some when it expands a sparse index. An index above 512 MB is refused, and the copy ends when the call is cancelled or late | `_private_index` |
| Two sources start at different commits of the base. The later one carries what the base changed between the two, and the base puts it back or goes on from it | `independent-candidate`: a conflict that only their own merge shows, when that merge is not available (more than 64 in one request, or a timeout); one that only the third merge shows, when the two are merged first and then the base; or a file of the earlier source that is lost there with every merge clean | `unknown` (`BASE_BETWEEN`), with the merge of the pair, without it and when nobody asked for it: the base changed and put back a path that the earlier source changes too; it removed, after the later start, a directory that the earlier source adds to; or the two starts are not in line. Without the merge also: between the two the base deleted a path, and the earlier source adds a file. When one source starts at the tip of the base, or both at one commit, the paths are enough and the answer is as before | `_base_in_doubt` |
| The base removed a directory since one source started, that source adds a file to it, and the other source adds a file like one that was there | `independent-candidate`: each merge of two is clean, and only the third stops | `unknown` (`DIRECTORY_REMOVED`) for every pair of a source that adds to a removed directory | the end of the drift check in `_record` |
| A file marked `assume-unchanged` or `skip-worktree` that was deleted or moved on disk | only its own path was hidden | every pair of the source is `unknown` (`HIDDEN_INDEX_MARK`), because a move can rename a directory; what a sparse checkout left out does not count | `gone` in `_hidden` |
| A tag, or another ref, with the name of a branch | Git takes the tag and its warning was dropped | refused; the answer asks for a full name such as `refs/heads/<name>` | `_resolve` |
| A directory that Git cannot open | listed as empty, and the warning was dropped | hidden paths (`HIDDEN_UNREADABLE`). Any other message makes the pairs of the source `unknown` (`WORKTREE_UNREAD`), except those that hide nothing: advice, line endings, a bad line in an attributes file, and an ignore or attributes file that Git does not read | `_unread` |
| A commit of the working tree that its index and its files put back | not seen | hidden paths (`HIDDEN_COMMITTED`). When the commits delete a path that the files hold, as it was or edited, every pair of the source is `unknown`: the commits can have renamed a directory that the other source adds to. The same for a path that only the index deletes (`HIDDEN_STAGED`) | `committed`, `undone` and `displaced` in `_hidden` |
| Work in the directory of one submodule, in a nested repository or in a directory that Git cannot open, on one path in two working trees | not compared | `unknown` (`HIDDEN_SUBMODULE`, `HIDDEN_NESTED`, `HIDDEN_UNREADABLE`). Two working trees that both have a submodule checked out are never `independent-candidate`, also when both are clean | `_BELOW` |
| An empty directory, a named pipe or a name in another letter case where the other source adds a file | not seen | looked for on the disk (`HIDDEN_ON_DISK`); `core.ignoreCase` does not count where the file system tells letter cases apart | the end of `_hidden_pairs` |
| A cherry-pick or a revert that stopped, in a repository with the `reftable` format | not recognised | recognised | `midway` in `_hidden` |
| A listing that is read once, when the thread that reads it is more than a second late | could be cut without a failure (seen only with an artificial delay) | read to its end | `_listing` |
| The command that finds the user's ignore file | did not stop when the call was cancelled | under the budget of the call | `user_excludes_file` |
| A refusal for missing effects | named the field | also names the form `{kind, resource}` | `EFFECTS_FORM` |
| A request whose own id is a lone surrogate | no reply | the error `Invalid Request` with the id `null`: no UTF-8 text can carry that id back | `_null_id_reply` |
| `run_software_benchmark.py` | stopped at the first mismatch | counts them all, and fails at the end | the script |

The corpus gains fourteen cases and loses none: 157 (78 `aim`, 32 `git`, 34 `git-worktree`, 4 `units`, 9 `units-tool`), 100 expect
`unknown`, 28 `conflicting`, 23 `independent-candidate` and 6 `ordered`. Count here: 0 false `independent-candidate`. On `2c6bdc8d` eleven of the
new cases are false. With `--service` the script sends every case through `analyze-work` of the MCP service: 0 false too,
and four pairs that the merge as text decides are `conflicting` there (`expectedByService`). SHA-256 of the file:
`b73f85ca9ae0ca671716bed59b7768796946c1b16ab05c21091dd65e9a250db4`.

Decided on this date, by the tech lead agent under the owner's delegation of 2026-12-24:

- the paths of a resource with another scheme, such as `tool://`, are compared by containment and by folding too, and not
  only as equal strings: it is stricter, and an operation on a part of a tool resource touches the whole;
- no common ancestor is refused at the source, `/operations/<n>/source/...`, and not at `/baseRevision`: the source is what
  the caller has to change.

Still not observed: uncommitted work inside a submodule when the other source neither changes it nor holds files in it; a
change that Git takes away on commit (line endings, the text inside `$Id$`); a revision that is no ref but that Git still
resolves (`no-such-branch-1-g<id>`, a remote name alone): compare the commit in the provenance with the one you meant.

## 19. The low findings 6, 7, 8 and 36 of the security review of alpha.10 (2026-12-29)

After alpha.10, by a model agent. The review of this change belongs to its pull request and is not claimed here. The rules for
paths do not change.

| | On `3adc60d1` | Now | Undo |
|---|---|---|---|
| 6 and 36: another process puts the `.git` of a repository that is not registered in place after the check of the place, and takes it away again | the answer could hold names and ids of that repository | the place is checked again when the answer is there, and nothing of it is given when an entry on the way to `.git` may have been exchanged, also when it is back: a rename gives the entry and its directory a new change time. `analyze-work`, `analyze` and `prepare` answer `unknown` or refuse, also instead of an error of Git; a hook check answers `{}` and sends nothing. When every entry is still the one it was and only the times speak of an exchange, the three tools do the work once more, with the same check, before they say that | `Held` in `git_place.py`; `_from_held_checkouts` in `tooling_mcp.py` |
| 7: a big file of very short lines | Git compared its lines with almost 30 times its size as memory (816 MB for 30 MB), and merged it with about 100 times (2.7 GB for 30 MB) | the sizes are asked first, because macOS has no limit on the memory of a process that would do it. A changed file above 8 MB, before or after the change, makes the call `unknown` with that reason. A merge as text of a file above 8 MB that both sides changed is `unavailable` (`file-too-large`), never clean. So is one where a side deletes a file and a new file above 8 MB has the last name of another new or changed file of the other side: when a side renames a directory, Git can bring the two together | `_require_small` in `git_adapter.py`; `_obstacle` in `git_textual_merge.py` |
| 8: thousands of names that differ only in letter case, or very deep names | every spelling was compared with every other, and a cancelled call went on to the end | the spellings are counted, with the same answer; the cancellation and the time are looked at for each path while the tables of paths are made (`_index`, `_Paths`), in the walk over the paths that meet (`_facing`), in the questions to `_Paths`, and in `_below`. The short loops between them do not look (names that are the same, names in doubt, spellings, the lists in `_record`): in a review, with 20,000 to 30,000 names, the longest time between two looks was 0.04 s. The merge as text has a loop of its own, for the files with one last name (row 7). It handles each last name once and looks for each file: with 20,000 new files named `index.js` on each side a merge takes 0.4 s (29.9 s in the review, before this correction), and a call that was cancelled at seven different moments of it ended within 0.02 s. No new limit on the number of entries was added: one output of Git (8 MB), one request (1 MB), the tables (an estimate of 500 MB) and the 300 seconds of a call have a limit from before, and 8,000 names against 8,000 that differ only in letter case now take 0.14 s in the comparison (7.5 s on `3adc60d1`, same computer and names) | `_decided` and `check` in `analysis.py`; `_checked` and `_Paths.meets` in `git_adapter.py`; `_namesakes` in `git_textual_merge.py` |

What is not closed:

- The second check sees an exchange of `.git`, of the checkout and of a directory above it. It does not see one inside the Git directory
  (of `refs`, or a `commondir` that comes and goes), one of a directory above the checkout that is undone and followed by a
  new entry in that directory, a mount, or a Git directory that was put in place as a whole before the call and stays.
  A path in `GIT_DIR` would not help: Git opens it by its name each time as well.
  So 6 and 36 are closed for an exchange of `.git` and of the checkout, and not for these. Measured by hand with `analyze-work`, on
  macOS with Git 2.54, against a process that exchanges in a loop and then makes a new file:

  | What is exchanged | Answers with data of the other repository |
  |---|---|
  | `.git` | 0 of 100, and 0 of 250 in the review |
  | the checkout, while a new file in it still excused the change | 6 of 160 (0 of 280 with shorter exchanges), and 24 of 60 in the review |
  | the checkout, now | 0 of 200 |
  | the directory that holds the checkout | 1 of 60: open |

  The rate depends on the timing of the other process, so a low one is no protection. In a directory above the checkout new entries are
  common (a home or a temporary directory), and to count them would refuse many ordinary calls. The table is from before the three tools
  repeated their work. After it, `analyze-work` on a small repository gave no such data in 100 calls with exchanges of `.git` and in 100 with
  exchanges of the checkout, each followed by a new file; 72 of the 200 calls did the work twice. The open row was not measured again: a second
  time gives that exchange a second chance.
- Two ordinary writes during one call look like an exchange when they are in `.git` and at the top of the checkout, at the top of the
  checkout and in the directory that holds it, or in the entry of a worktree (`.git/worktrees/<name>`) and in the list of worktrees. An
  editor that saves a file at the top by a rename while something runs `git status` is enough, because that makes and removes
  `.git/index.lock`. `analyze-work`, `analyze` and `prepare` then do the work once more, unless half of the 300 seconds is over, and ask to
  ask again when it happens a second time. A hook check has two seconds and does not repeat: it says nothing. A commit alone, or a
  new file alone, does not look like an exchange. The directories that `analyze-work` and a hook check make for themselves do not count, also when the checkout is
  directly in the temporary directory; the ones of `analyze` and `prepare` still do there, and so do those of another process.

  Calls without an answer, of 30 in each cell. A call of `analyze-work` took about 1.3 s, and about 2.5 s when it did the work twice; a hook
  check took 0.7 s. On `3adc60d1` there is no such check, so there it is 0.

  | Writes during the calls | Before the repeat | Now |
  |---|---|---|
  | none | 0 | 0 |
  | checkout directly in the temporary directory, a new file at its top every 3 s | 15 | 0 |
  | the same, every 10 s | 4 | 0 |
  | a save at the top by a rename and `git status`, every 2 s | 19 | 11 |
  | the same, every 10 s | 4 | 0 |
  | the same in a linked worktree, every 2 s | 0 | 0 |
  | a new file at the top every 3 s, and a file beside the checkout replaced every second | 12 | 2 |
  | a new file at the top and a new directory beside the checkout, every 2 s | 18 | 14 |
  | the same in a linked worktree | 20 | 12 |
  | hook check H2, checkout directly in the temporary directory, a new file at its top every second | 11 | 0 |
  | hook check H2, a save at the top by a rename and `git status`, every second | 9 | 11 |
  | the same, every 5 s | 1 | 3 |

  The last two rows did not change: the difference is chance. There were 18 and 3 such pairs of writes now.
  In the review, with another layout, a linked worktree gave 14 refused calls of 30 for a save and `git status` every 2 s.
- `execute`, `recover`, `status` and `verify`, registration and the command line do not have the second check.
- A file that a side renamed can be up to twice as large as the version whose size was asked, because Git takes half of the content as enough.
- At the limit of 8 MB Git still needs up to 0.25 GB for a diff and 0.9 GB for a merge, and a hook check makes up to four merges at once.
- A file that was above 8 MB and is now below it was answered before when its diff was small; now it is `unknown`.
- A list of very deep names still takes its time, up to the 300 seconds of a call; now it can be cancelled.

Cost for an ordinary repository, `analyze-work` on a clone of this repository with four commit sources that leave the base 20 to 80
commits back, seven calls in each round. The results were the same, byte for byte.

| | `3adc60d1`, median of each round | Now |
|---|---|---|
| Three rounds, on a busy computer (load 9 to 17) | 2.75, 2.81, 2.57 s | 2.96, 2.84, 2.85 s |
| Two rounds in the review, before its corrections | 1.99, 1.89 s | 2.30, 2.27 s |

The second row is the better measure: 15 to 20 percent more. The false-safe corpus gives the same output as on `3adc60d1`, by the functions and
by the service: 157 cases, all with their expected class, and no false independence.
