<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Judgement of the packaged places (2026-12-30)

Reviewer: Claude Fable 5.2. **A model review, not a human one.** The reviewer wrote none of the code and none of the rows, and gave L1 its
severity in an [earlier pass](spec-065-remaining-20261230.md). Read: the commit "packaged places", `297eb74f`, on `1fbd18fa`. It decides
nothing for the owner. The cells "Independent reviewer" of the rows of 2026-12-30 in the [list](security-rest-20261229.md) are filled by this
review; a cell that says "not checked here" signs nothing. The track that looks at who can change the destinations of the package is left out.

## The answer that decides

**Among the rows that this review read, no finding of critical, high or medium severity is open in a file that the package ships**, by the
severity of its first reviewer. By name:

| Finding | First severity | State after this commit |
|---|---|---|
| L1, `lightning_redact.py` | medium (this reviewer) | **closed** |
| `Secrets` of `lightning_hosts.py` with those patterns | medium (its author, by the measure of L1) | **closed** |
| The rest of R4 in `harness_observation.py` | medium at its sources | no finding to close: the limit of the method, published; the closable parts are closed, also the cookie value of step 7 |
| Finding 24 of the review of alpha.10, asked of `git_integration_prototype.py` | medium, for two other tools | **not confirmed** for this file; corrected where it was found |

**Open, low, and counting under AXM-06 (a)**, which has no floor: `harness_evaluation.py` (a text of a subclass that says "equal"),
`RefinementDecision` of `harness_refinement.py` (the same reader), and `DecisionRequest` of `system_one.py` (other questions under the old bytes).
The list calls the last two a limit; they are defects of the kind of N1. Decision 10 lets a published low stay; (a) does not, so they are
corrected, or the owner decides. Two are held by records that name their bytes.

Not read here: the rows of the list above the sections of 2026-12-30, and every cell that says "not checked here".

## 1. L1 and step 7

- **The table.** `tests/test_redactor_parity.py` passes. Tried beyond it: 50 values (the 29 of the table and 21 of real length) in 67 places,
  3,350 cells, through the four readers. Every miss was one of the written exceptions, or a value after a digit, which is the exception "inside
  a word" in another place: say "after a letter or a digit" there.
- **One place that is in neither the table nor the exceptions:** a value after `token=`, `token:`, `"token":"…"` or `access_token=`. The three
  readers of Lightning leave it whole, with any value; `harness_observation.redact` takes it only when it is long. Neither redactor names this
  form, so it is no gap between them and no L1: it is the rest of R4, a secret of no known form. **Low, a limit to state.** Proposal: one
  sentence in the limits, or `=`, `:` and a quote in what may stand between the word and the value, with a digit asked for in the scan.
- **The written exceptions, each: acceptable, none medium.** (1) Hyphens, dots or underscores percent-encoded: no encoder writes it. (2) Inside
  a word, the readers of Lightning miss a JWT, `sk-ant-`, `ya29.` and `AIza`: a value is glued to a letter or digit before it only by a program
  that joins texts without a separator. (3) `sk-`, `bearer` and `token` inside a word, in all four: the same. (4) A digit asked after `token`
  in the scan: a real value has one. (5) Letters of one case alone in `harness_observation`: a real value of 20 random characters is that less
  than once in 10 million. (6) A JWT of two parts and `sk-ant-` with 7 characters: no credential has that form. Not in the table and acceptable
  too: the last short line of a private key that has no end line.
- **Slow input:** none in the new patterns: 60 repeated parts at 240,000 characters took at most 0.06 s for one pattern, and 1 MiB of three
  of them at most 0.8 s for a reader. **One slow input stays in `Redactor.redact`, and it is older than this commit:** the pattern for an
  e-mail address reads a long run of letters, digits and `._%+-` again from each place. `xoxd-%2` repeated to 10,000, 20,000 and 40,000
  characters took 0.2 s, 0.8 s and 3.0 s, so 1 MiB would take about half an hour. The list states it, with the limit of 12,000 characters of a
  stored answer. Low, and no credential passes by it. **Proposal:** `(?<![A-Za-z0-9._%+\-])` before the pattern, so that each run is read once.
- **`step7-20261230.json`:** both hashes are the file before and after this commit, and the SPEC-092 record has the new one.
- **The left edge on `gh?_`: keep it as it is.** I agree with the tech lead. A hit refuses a run and shows nothing, and an edge would lose a
  token that follows a letter or a digit. The cost is real: by the author's count 84 of 300 texts of 1 MiB of URL base64 are refused. Look at
  it again when a real run is refused for it; an edge would lower those hits about thirty times.

## 2. The rows of 2026-12-30

Each cell has its verdict. What changes a row:

- **Signed as "not security-relevant":** the search path rows (the forecast modules, `git_adapter` for the two ownership commands, `lightning_hosts`
  outside a run). The reason is the one of row 61, which its reviewer accepted: an entry of `PATH` that is no absolute path is the caller's own,
  and the command line removes it. The forecast modules stay in the package for `OPERATIONS.md`; that changes nothing in this verdict.
- **Not confirmed, signed:** `git_integration_prototype.py`.
- **Severity signed, verdict changed:** the three lows of the answer above.
- **Not signed:** 9 rows that say "nothing found" by reading alone.

## 3. The line in `lightning_runner.py`

**The decision may stand, with the corrected reason.** Checked: the two freezes of SPEC-090 name the SHA-256 `1278993d…` and `a6db018d…` for the
file. Its bytes in the source of alpha.10 (`10c36e9f`), in `develop` (`3325367c`) and before this commit are other ones, so `run` of both
scripts refused with `stop-check-code-changed` before the line, and refuses after it. Both checks have ended; their records name the bytes that
ran, and those are not the present ones in any case. No file of the repository holds the hash that the runner had before this commit. So no
frozen or historical measurement changes its meaning. Two notes: the line changes `PATH` of the whole process, which is what the command line
does too; and a run that found its host through a relative entry no longer finds it, which is the purpose.

## 4. The joined files

`plugin_registry.py` has both sides: the check of a link on the way (D5) and the search path of `_git`. `COMPATIBILITY.md` has the row of D5 and
the three new rows, and a test now compares its list of left-out modules with the builder. `tests/test_git_repository_programs.py` has no
class or test twice. `security-rest-20261229.md` has every section once and in the order of its dates. No conflict mark is left in any of
the four. Nothing lost was found.

## What was run, and what was not checked

- Run: 862 tests of 29 modules that this commit touches (1 skipped), and `scripts.validate_spec_kit`.
- Not checked: any real host, session or container; Linux; the whole suite, `validate_change.py` and CI; a built wheel or plugin; the export
  pipeline around `Redactor` beyond its tests; the 9 rows named above; the records of other specifications that hold the earlier hashes of the
  edited modules, beyond the validator's pass; GitHub.
