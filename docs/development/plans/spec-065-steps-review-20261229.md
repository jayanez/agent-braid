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

## 2026-12-30: second pass, the corrections of F1 to F4

Same reviewer (Claude Fable 5.2, a model review and not a human one), same rules. Read: `88040545` (step 3 with its corrections, on step 2) and
`01752c20` (step 4 with its corrections, on the first). The reviewer wrote none of it. Trials ran on copies, with doubles only.

| Step | Verdict | Why |
|---|---|---|
| 3 corrected | **merge** | F3 could not be passed again in any tried way; F2 and F4 are done; it passes and is complete without step 4, with one note |
| 4 corrected | **merge** | every case of F1 is refused; no packaged user breaks; the limits that stay are stated |

C1 of the first pass still holds for both: the three records have the placeholder of the pull request.

**Tried and refused, at both commits unless said.** Through `run_claude` and through `NativeClaudeTransport.run`: a tool and a mode of a `str`
subclass (F3); a request changed with `object.__setattr__` (tools, a tuple subclass, mode, model, an `int` subclass for the turns); a subclass of
the request without checks; `HostLimits` changed or of a subclass; a subclass of the compatibility window. At step 4 also: the three forged
views of F1 in `run_fixture` and in `run_claude` (changed after, made without the constructor, subclass that compares as equal); a view from a
`bytes` subclass whose `decode` gives another text; the old constructor with three values and `replace(view, data=…)`; `FixtureLimits` changed
or of a subclass; a host or backend qualification whose expiry was changed, also with an `int` that compares as it likes, or of a subclass.
An instance of `HostLimits` or `FixtureLimits` made without its constructor runs, with the default values of the class: no defect.

- **F2:** both sentences are in `step3-20261229.json` and in limit 13 of the SPEC-092 record, and they are true.
- **F4:** a key of 39 characters is redacted alone, inside a longer run and inside a path; 38 characters stay, as the limits say. Not slow.
- **Hashes:** every `sha256Before`, `sha256After` and `environmentInputsAdded` of the two records equals the file at the commit before and
  after, and each hash in the three dated notes of the SPEC-092 record is the file of its step. Only files were added under `evidence/`.
- **Note on step 3 alone.** With the expiry of both qualification records changed by `object.__setattr__`, a run started 400 seconds after
  the true end and ended `completed`. This is older than these steps and is no row of the triage; step 4 closes it (the same trial is refused
  there). So no candidate is fixed between the two.
- **G1, new, low, not packaged.** `run_claude` asks `isinstance(context, ContextPackage)`. A subclass with its own `render` sent another
  prompt, and the observation named the manifest. The same holds for a package that was changed after it was assembled.
  **Proposal:** ask `type(context) is ContextPackage`, and state in the limits that the package is trusted as it is given, or keep the verified
  bytes and render from them at the run. It does not hold step 4: it is none of F1 to F4, and the file does not ship. List it with the lows.

**AXM-06 (a), the packaged files.** This is a model judgement; the evaluation of the row has to confirm it.

- `harness_manifest.py` and `harness_lab.py`: **acceptable.** No public call makes a view that differs from its bytes, and the three ways
  around the constructor are refused where a run starts. What stays is code that replaces the functions themselves. That is no defect of
  these files: no check inside a process can hold against it, and the limits say so.
- `harness_journal.py`, `harness_refinement.py` and `harness_search.py`, and also `harness_context.assemble_context`, `harness_admission.py` and
  `harness_host_codex.py`: they ask `isinstance` only. Shown: `harness_refinement._surface` read its limits from a view that was changed after
  it was made, under the old hash. It needs `object.__setattr__`, `object.__new__` or a subclass, never a public call, and the limit is stated,
  so it does not hold step 4. But (a) has no floor and an agent may only read it harder: **call `require_view` at the public entry of each of
  these modules, in one pull request before the candidate.** None of them is a pinned file, so it needs no record after the withdrawal. If
  that is not done, the evaluation must rule on it by name and not pass over it.

**Run:** 1,088 tests of 18 modules at step 3 corrected (4 skipped); 1,848 tests of the 41 modules that name the manifest, the lab, the host
module or the route values at step 4 corrected (4 skipped). **Not checked:** any native session, host program, launcher or driver; the real
backend, which reads its own qualification records at each launch (a stated limit, read and not tried); the whole suite, `validate_change.py`,
`validate_spec_kit` on these two commits and CI; a built wheel or plugin; Linux; the new tests were not mutated; GitHub was not read.

## 2026-12-30: third pass, step 5

Same reviewer (Claude Fable 5.2, a model review and not a human one), same rules. Read: `bb5a2341`, which no one had reviewed. The judgement of each
row of the [list](spec-065-remaining-20261230.md) is in the reviewer's section of that file.

**Verdict: merge after H1.** H1, H2 and the two shapes of R4 are one small change of `harness_observation.py`; H3 and T012-19 are texts.

- **Refused, as it should be:** a context package with changed text, changed verified bytes, both, the kind `feedback`, a repeated entry, or of a
  subclass; an inventory changed to list no secret, or of a subclass; an observation with a changed terminal state, also inside `purge_expired`; a
  complete first line over the size limit, in one piece and in pieces. A mapping that answers twice, and an entry that compares as equal with a
  negative size, gave only bytes that the manifest names: the prompt follows from the verified bytes.
- **H1, a defect.** Honest names are taken for credentials, and in an attempt id or a path the run is refused. Reproduction and proposal in the list.
- **H2.** `_secret_spans(…, path=True)` with 20,000, 40,000 and 80,000 characters of `sk-sk-…`: 0.6 s, 2.3 s and 9.1 s. In a message the same text is
  one long run and goes whole, at once. No other pattern was slow (13 texts, to 80,000 characters).
- **Redacted without need, in messages:** a path or address of 40 characters with capitals, a hash or a commit id, a long name in one case with
  `_`, `bearer` before a word of 16 letters, everything after `-----BEGIN`. The list states the loss; it shows nothing.
- **Still passes:** a password, 32 hexadecimal characters, a `sk-` key in small letters, a value after `token`, `Basic` and an address with a
  password, and the keys of other providers under 40 characters. The list says so, except for `token` and the short `AIza`, which are ruled there.
- **The Lightning runner** refuses the two new variables through the shared list; the text of SPEC-071 does not say so yet (H3).
- **Hashes:** the five files of `step5-20261230.json` equal the commits before and after. The other changed modules are not pinned files.

**Run:** 2,924 tests of the 82 modules that name a changed module (10 skipped). **Not checked:** any native session, host program, launcher or
driver; the whole suite, `validate_change.py`, `validate_spec_kit` and CI; a built wheel or plugin; Linux; the new tests were not mutated; the rows
of R, A, B and Q against their sources; `git_integration_prototype.py` and the six record modules, which another track has; GitHub.

## 2026-12-30: fourth pass, step 5 corrected and step 6

Same reviewer (Claude Fable 5.2, a model review and not a human one), same rules. Read: `e144c8a1` and `80994694`. The rulings are in the
reviewer's fourth section of the [list](spec-065-remaining-20261230.md).

| Step | Verdict | Why |
|---|---|---|
| 5 corrected | **merge** | H1, H2, H3, T012-19 and the closable part of R4 are done; nothing is lost in a message; the rules are more complex than their worth, which is a proposal and not a defect |
| 6 | **merge after W1** | every row that it names is corrected as it says; one case of the live watch is weaker than before |

- **W1, reproduction.** Feed `_InitWatch` a good `init` without a line end, then a paid `init` on the same line, a line end and an `assistant`
  event. Before step 6: `no-init`, stopped. At step 6: no violation, not stopped. **Proposal:** keep the bytes of the event that was accepted
  without its line end; when the line end comes and the line is more than those bytes and blanks, reject with `no-init`. One test with this case.
- **Tried at step 6, and held:** three attempt ids with one manifest give one session and one claim; a backend that refuses before the start
  uses no claim; a manifest that asks for an effort starts nothing; a later paid `init` stops the session, with or without its line end, up to
  64 KiB; 65,000 pieces of one byte after the `init` took 0.3 s. Read and not tried: the free space, the second date check, the earlier run, the
  owner of a connection (its tests use real sockets of one user and pass here), the session end in the quota gate, the rows of a bundle, the FIFO.
- **The SPEC-084 test:** it now says that the planned T005 record names the quota module from before step 6. The record is not edited, and a
  run needs a go that names the hash of today's configuration, so nothing can run on the old plan. Not weakened.
- **Hashes:** `step5-20261230.json` and `step6-20261230.json` equal the commits before and after for every pinned file, and the last hashes of
  the SPEC-092 record are the bytes of step 6. `harness_hosts.py` and `harness_hosts_native.py` changed and are not pinned files.

**Run:** 1,430 tests of 27 modules at step 6 (4 skipped). **Not checked:** any native session, host program, launcher or driver; the offsets
of the socket record against a sandboxed child; the whole suite, `validate_change.py`, `validate_spec_kit` and CI; a built wheel or plugin;
Linux; the new tests were not mutated; the export around `lightning_redact.Redactor`; anything outside SPEC-065 except L1; GitHub.
