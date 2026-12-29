<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Review of the four SPEC-065 steps (2026-12-29)

Reviewer: Claude Fable 5.2. **This is a model review, not a human one.** The reviewer wrote none of the four steps and tried to refute each.
It decides nothing for the owner and puts nothing in effect. Read: `develop` at `3325367c`, and the four steps on top of it: `89725c83`
(1, the [withdrawal record](spec-065-withdrawal-20261229.md)), `5c5b0e0a` (2), `582a9bc3` (3), `43ad4823` (4). Trials ran on a copy, with doubles only.

## Verdicts

| Step | Verdict | Why |
|---|---|---|
| 1, withdrawal record | **merge after corrections C1 and C2**, in the order of C3 | not refuted in substance; two texts would be wrong at the merge |
| 2, `pr-1049`, `pr-1363` | **merge**, right after step 1, with its number in place of the placeholder | correct, alone, complete; both new tests fail without their fix |
| 3, R1 to R4, model check | **merge after F3**; F2 and F4 are texts and one shape | the plan check has a way around it, shown below |
| 4, N1 | **merge after F1** | a view that is not what its bytes say can still be made and changed |

## Step 1

Checked and right: the quote of decision 2 is exact. The owner's text has one condition of time only, and "the rest of T4, T5 and T10" binds the
candidate (delegation, section 6); the plan says of itself that its order is not the owner's. #2121, #2122, #2123 and #2124 are merged at the times
given, `develop` is at `3325367c`, no pull request is open, and each line of the table is in the file that it names. No pinned file changed between
the issuance and this record except the launcher fix of 2026-12-22. The three hashes of point 1 are those of the issuance and of
`scripts/har_t008_unit.py`. The three drivers do what the table says (read, not run), and step 2 does move the environment hash. Nowhere does the
text read as an owner decision. The SPEC-065 review record is not touched. **No reason was found for the owner to wait.**

- **C1.** `[PENDING: number, known when it is opened]` is in the record and in the three `step*.json`. A record that cannot be undone must not
  merge with a placeholder: put the number in a new commit of each pull request before its merge.
- **C2.** `docs/STATUS.md` says "withdrawn since 2026-12-29". The effect is the merge, which can fall on a later day. Write "withdrawn by the
  [record](spec-065-withdrawal-20261229.md) of 2026-12-29, in effect from its merge", or the true date in the same commit as C1.
- **C3, order.** Decision 2 says "justo antes de abrir los PR … y no antes". So the pull request of step 2 is opened only after the merge of
  step 1, in the same hour, and nothing else merges between them.
- **Consequences that the record does not name** (texts; none changes the verdict): the matrix addendum still says "State on 2026-12-24: the
  event has not happened" and lists O3 and O4 as open; `docs/development/FOUNDER_DECISIONS.md` (row of 2026-12-24) and the heading "Decision 2
  is not in effect yet" of the delegation still read in the present. Add one dated entry to the addendum and one dated line to the index, as
  agent text. `scripts/spec080_cycle2.py` refuses until 2027-01-14 a results commit of SPEC-080 that differs from its authorization commit in
  the twelve paths; no batch is authorized today. SPEC-080 C8 ends with the issuance. The pilot pages that call the two findings open are
  true for alpha.10 and change at step 5 of the judgement.

## Step 2

Not refuted. `tests/spec065_records.py` and the three records: every `sha256Before` and `sha256After` equals the file at the commit before and
after (computed here); only files were added under `evidence/`; each record says `qualification: none` and `executionAuthorization: false`.
The only script caller of `model_matches` shows a null model before and after. The limits record of SPEC-092 is updated, as decision 2 asks.

## Step 3

- **F3, R3 is not closed.** `ClaudeRequest` tests `permission_mode in PERMISSION_MODES` and `t in ALLOWED_TOOLS` with `==`, and the transport
  builds the plan again with the same test. A `str` subclass whose `__eq__` and `__hash__` answer as `"Read"` and whose text is `"Agent"` passed
  `run_claude`, and the launcher received `--tools Agent --allowedTools Agent` as plain text, which the real `launch` also takes. A subclass for
  the mode reached the double as `bypassPermissions`; the real `launch` refuses it, because it asks `type(a) is str`.
  **Proposal:** in `ClaudeRequest.__post_init__` require `type(self.permission_mode) is str` and `all(type(t) is str for t in tools)` before the
  two membership tests; one test for each field, through `run_claude`, that ends in `permission-refused` with no launch.
- **F2, R2 is reduced, and two limits are not written.** Three transports with one manifest (`maxNativeSessions` 1) and three attempt ids ran
  three sessions: the library holds one session for each pair, and the number of units is still only the driver's. And a claim is used up when
  the backend refuses before any process starts (`workspace-unsafe`, then `attempt-exhausted`). **Proposal:** both sentences in the limits of
  `step3-20261229.json` and in limit 13 of the SPEC-092 record. The claim itself held: exclusive create, no link, owner and mode, crash, full disk.
- **F4, R4.** The stated limits are true. One known shape passes by one character: a Google key (`AIza` and 35 characters, 39 in all).
  **Proposal:** add `AIza[0-9A-Za-z_-]{35}` to `_SHAPES`. No slow input was found (four texts of 1 MB, under 0.2 s each).
- R1 and the model check: not refuted, by reading and by their tests.

## Step 4

- **F1, N1 is closed for `dataclasses.replace` only.** Shown on the copy: (a) `object.__setattr__(view, "data", …)` changes a view after it is
  made; (b) `object.__new__`, or a subclass that overrides `__post_init__` and `sha256`, makes one with no check, and `run_fixture`, which is
  packaged, ran it to `completed` under the old hash with a limit that the honest view refused (`invalid-limits`); (c) the constructor accepts an
  `int` or `str` subclass that gives the same JSON text and compares as it likes, with which a session was launched as `opus` under a manifest that names `haiku`.
  **Proposal:** in `__post_init__` take `data` from `canonical_bytes` (parse, then freeze) after the comparison, so that every value has an exact
  built-in type; add `require_view(manifest)` to `harness_manifest.py`, which asks `type(manifest) is HarnessManifest` and repeats the comparison,
  and call it in `run_fixture` and `run_claude` in place of `isinstance`; tests for (a), (b) and (c). What is left after that is code that replaces
  the functions themselves: say so in the limits.
- **No packaged user breaks.** Only `parse_manifest` builds a view outside the tests. The modules that read one passed (below).

## Records, and what is left

- Records: hashes true, history only added to, no qualification or authorization implied, and the SPEC-065 approval is touched only by the
  dated note. `subscription_route.py` is a new input of the environment hash, and no record chain covers a later change of it.
- **Medium findings after the four steps:** R1 closed; R3 open until F3; R2 and R4 reduced, with their rest as stated limits. This reviewer
  rates both rests low. That is a model judgement, and the evaluation of AXM-06 has to confirm it.
- **Packaged files.** `build_support.py` leaves out eight modules; of the twelve files `harness_lab`, `harness_manifest`, `harness_context`,
  `harness_observation` and `system_one` stay. N1 is the only "yes" whose defect is there. Two rows name a packaged place too, and step 5 should
  list them: R4 (`harness_observation._redact` replaces listed secrets only; no packaged code gives it session text) and R12, R16 and T012-07
  (the values are declared in `harness_manifest.py` and applied in modules that do not ship).

## What was run, and what was not checked

- Run, in a private environment: 105 tests of 3 document modules at step 1; 509 tests of 10 modules at step 2; 1,299 tests of 30 modules at
  step 4 (3 skipped), with `test_harness_admission` by discovery because it does not load by name; `scripts.validate_spec_kit` at step 4.
  Removing the fixes of step 2, of N1 and of the claim made their tests fail. The permission system denied nothing.
- Not checked: any native session, host program, launcher or driver run; the sandbox profile was read, not tried, so "the child cannot write
  to `.claims`" is from the text; the laboratory machine; the whole suite, `validate_change.py` and CI; a built wheel or plugin; Linux; the
  rows of the judgement that these steps do not touch; `agent_braid/git_integration_prototype.py`, which the triage leaves unchecked; the
  tests of R1, R3 and R4 were not mutated. GitHub was read only for the four merges and the list of open pull requests.
