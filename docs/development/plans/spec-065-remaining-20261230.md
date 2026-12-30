<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# What stays open of SPEC-065 (2026-12-30)

One row for each finding of SPEC-065 that is not closed, for the security section of the review record of the candidate
([AXM-06](alpha-exit-matrix-20261222.md#axm-06-security), parts (a) and (b)).

- **Who:** the author of the last corrections, a model agent (Claude Opus 5.6). **Every proposal in the last column is the author's.** No
  reviewer has judged it, so the column does not sign anything. An agent may only read AXM-06 harder, and an open doubt is written as "yes".
- **Code:** step 5 on top of `e66ceb6e`. `harness_quota.py` and `harness_qualification_probes.py` have the bytes that the triage read (`4f6af927`);
  `harness_containment_macos.py` changed since then only for `pr-1049` and the list of hashed files. So the places and tests of the triage still
  hold for the rows of those files. They were not run again.
- **Second text of the same date (step 6).** The code is now step 6 on top of `bd9f31a1`, and the texts that begin with "Step 6" are of
  that step, by the same kind of author. A row that step 6 closes stays in its table, with its old text and its severity, because the
  [judgement](#reviewers-judgement-2026-12-30) below names it there. The judgement was written before step 6 and does not cover it. The
  [fourth pass](#reviewers-judgement-fourth-pass-2026-12-30) read step 6 at `80994694`; the correction of its W1 is later and nobody but its
  author has read it.
- **Not decided here:** the owner's decisions, a severity, a qualification. No text of a reviewer is edited.

## Sources and severities

A severity is copied from the review that gave it. When a later review gave another, both are in the row and the higher one is first.
"none given" means that no review rated it; the author does not rate it either.

| Key | Source |
|---|---|
| T | [triage](spec-065-residuals-20261229.md), author's proposal; the judgement disputes none of its severities |
| J | [judgement](spec-065-judgement-20261229.md), model review: the verdict "security-relevant" |
| S1, S2 | [review of the steps](spec-065-steps-review-20261229.md), first and second pass, model review |
| X | [review of 2026-11-18](../../../specs/065-native-claude-containment/evidence/review/codex-t012-20261118.json): first the severity of its reviewer, then the one of its triage |
| R | [part 1 of T012](../../../specs/065-native-claude-containment/evidence/t012.json), list R1 to R17 |
| D, M | [catalog review](../../../specs/065-native-claude-containment/evidence/probe-catalog-delta-review.md) and its [re-check](../../../specs/065-native-claude-containment/evidence/probe-catalog-delta-recheck.md) |
| A, B, Q | re-checks of [accounting](../../../specs/065-native-claude-containment/evidence/recheck-t009-accounting.md), [sandbox list](../../../specs/065-native-claude-containment/evidence/recheck-t009-sandbox-allowlist.md) and [requalification](../../../specs/065-native-claude-containment/evidence/recheck-t012-requal-20261214.md) |

**For decision 10** ("0 medium findings open"): T012-04, T012-05, T012-06, T012-07, T012-11, R8, R9 and DRV-09 were medium for their first
reviewer. The triage of the same record lowered the first seven to low with a reason, and the triage of 2026-12-29 wrote low for DRV-09 with no
reason of its own. The judgement accepted low for all. The evaluation has to say which one it uses.

**Step 6, on the harder reading.** The judgement below says that the severity of the first reviewer applies. So these rows were corrected, and
no severity was changed: T012-04, T012-05, T012-06, T012-11, R9, R8 (second half), T012-07 (effort half) and the rest of R2. Two of that
reading stay: **DRV-09**, where the author found nothing to correct in code (see its row), and the rest of **R4**, which another change has.
Later on the same date the review of step 6 [ruled](#reviewers-ruling-on-drv-09-2026-12-30) that DRV-09 is a record and no open defect.

**The review of step 6 also found** that R9 was not closed as first written: the owner check compared only port numbers, and the proxy listens on
two addresses. It now compares the live connection, with address and port at both ends. An ended socket that the child still held had the same
effect and is corrected with it.

**After the fourth pass (author, 2026-12-30): W1 is corrected, in the way of before step 6.** The live watch accepts a good `init` only at its line
end, so more text on its line makes that line no `init`, and the next `assistant` event stops the session. A paid `init` or an early event still
stops it without a line end. This is not the reviewer's proposal word for word: that one stops at the line end, this one at the next event or
over the size limit, as before step 6, and it keeps no copy of the accepted bytes. The watch of before step 6 and this one were compared on made-up
streams, 161,302 runs: this one missed none of the 47,892 stops and was later in none; the one that the fourth pass read missed 3,874 and was
later in 123. The [record](../../../specs/065-native-claude-containment/evidence/post-withdrawal/step6-20261230.json) says which streams.

## What is in the package

Eight modules are not in the wheel, the source distribution or the plugin since #2122 (`build_support.LABORATORY_MODULES`). The table calls
these **lab**: C `harness_containment_macos`, H `harness_host_claude`, T `harness_transport_claude`, Q `harness_quota`, P
`harness_qualification_probes`, `harness_hosts`, `harness_hosts_native`, `harness_t014_native`. **For a lab row, a user of the packaged product meets nothing:** the
code is not there. Three limits of that sentence: `0.1.0-alpha.10` still has all of it, a checkout or an editable install has it, and no native
session can start in any of them under a valid qualification since the [withdrawal](spec-065-withdrawal-20261229.md) (a rule for old commits, not a check).

**shipped**: M `harness_manifest`, O `harness_observation`, `harness_context`, `harness_lab`, `subscription_route`.

## Closed since the triage

| Step | Closed |
|---|---|
| 2 | `pr-1049`, `pr-1363` |
| 3 | R1, R3, the model half of T012-07; R2 and R4 in part |
| 4 | N1 in the manifest, the fixture runner and the Claude host; the expiry of a changed qualification |
| 5 | N1 in every other module that takes a view; G1; R7; the first half of R8; R10; R13; R14; the shipped half of R4; an inventory or an observation that does not say what its bytes say (new) |
| 6 | T012-04, T012-05, T012-06 (for native sessions), T012-11, R9, the second half of R8, the effort half of T012-07, CRED-05, sessions, refusal, R-PURGE-7, R6; the rest of R2 in the library. Each has a test that failed before. The [record](../../../specs/065-native-claude-containment/evidence/post-withdrawal/step6-20261230.json) names them and the limits |

## 1. Judged security-relevant and still open

| Id | What stays | Where | Severity | What closes it | Counts under (a)? Proposal |
|---|---|---|---|---|---|
| R4, rest | A credential that nobody listed passes when it is shorter than 40 characters and has none of the shapes named below the table, is split between two messages, is in one case with "/" or "." between parts under 40, or is a long opaque text in the path of an effect or an artifact | O **shipped**, H lab | medium (R, X, T); its rest low (S1) | Nothing finds every secret by its form. An inventory without the field `text` exports no message at all | **yes**, on the harder reading: J calls a part correction in a shipped file open. A user meets it only if a program calls the library: no packaged command makes an observation. The reviewer can judge that the rest is a limit of the method, stated here |
| R2, rest | **Step 6: corrected in the library.** One claim for each manifest, whatever the attempt id, taken when the process starts, so a refusal of the backend uses nothing. What stays: a user who can write in the run root can remove a claim; a process that fails to start after the claim uses it; the probe sessions take none, and `verify_bundle` now checks their count. `har_t008_unit.py` and `har_otel_h1_run.py` use one manifest for several sessions, so they stop after the first (`attempt-exhausted`) until each unit has its own. Before: One session for each pair of manifest and attempt id, not `maxNativeSessions` of the manifest; three attempt ids are three sessions. Probe mode takes no claim. A user who can write in the run root can remove one | T lab | medium (R, X, T); its rest low (S1) | A count for each manifest in the drivers, with a new qualification | no, (b) |
| R5 | A paid route could send one request before the stop, which looks every 50 ms | C, T lab | low (R, T) | no known correction | no, (b) |
| R9, T012-09 | **Step 6: closed**, after a second correction of the same date. The proxy serves and counts in a run only a live connection that a process of the child's own tree holds, by address and port at both ends; another one is counted as `foreign`, and NET-05-CLI is then `inconclusive`. Tried with real sockets of one user, not in a sandboxed session. Before: Another local client of the proxy moves the counters of the session, so NET-05-CLI can pass without its traffic | C, P lab | medium, then low (X); low (R, T) | Count by the owner of the connection; not tried | no, (b) |
| R12 | The manifest declares 8 connections, the proxy allows 16 | limit in C lab, value in M **shipped** | none given (R); low (T) | C uses 8, after a measurement of what a session needs | no, (b): the value in M is the decided one, and what does not apply it does not ship. Judge it by name |
| R16 | The limit of 16 processes counts from a start value for each user, so it is loose if others end | limit in C lab, value in M **shipped** | none given (R); low (T) | Count the members that the lineage follows | no, (b), as R12 |
| T012-04 | **Step 6: closed.** The free space of the volume counts too, with the same limit. It does not say who wrote: another program that writes as much stops the run, and one that frees space hides that much. Before: The disk guard does not count a deleted file that is open | C lab | medium, then low (X); low (T) | Read the free space of the volume too; not tried | no, (b) |
| T012-05 | **Step 6: closed.** Checked again right before the process starts. A session that started in time can end after the date. Before: The end date is checked before the probes and not again before the launch | C lab | medium, then low (X); low (T) | A second check; tried in the triage | no, (b) |
| T012-06 | **Step 6: closed for every native session**, probe or unit. The container trial of `har_harbor_gates.py` gives no end time, and its evidence says so (`sessionEnded` null); a change of that driver closes it. The planned T005 record of SPEC-084 is bound to the quota module from before step 6, so it needs a new plan before a run. Before: The quota check does not know when the session ended, so an old reading can pass as the one after it | Q, T lab | medium, then low (X); low (T) | Pass the end time; not tried | no, (b) |
| T012-11 | **Step 6: closed.** Repeated and unknown rows are refused. Before: A repeated row replaces an earlier one, so a good row can hide an escape in a bundle that verifies | P lab | medium, then low (X); low (T) | `verify_bundle` refuses repeated and unknown rows; tried | no, (b) |
| CRED-05 | **Step 6: closed.** Every `init` is read, in the probe and in the live watch. Before: Only the first `init` is read; a second one with a paid key source passes the probe. The live watch does not see it either; `run_claude` does | P, T lab | none given (Q); low (T) | `inconclusive` on a second `init`; tried | no, (b) |
| sessions | **Step 6: closed.** The count is compared with the rows and with 3. Before: `quota.json` with 99 sessions verifies, and NC-10 allows 3 | P lab | none given (Q); low (T) | Compare with the rows and the limit; tried | no, (b) |
| PROC-ESC-1 | A process that leaves its group, loses its parent and clears its environment is not seen as part of the run | C lab | none given, accepted (A); low (T) | no known correction. The owner accepted it for the old qualification only | no, (b) |
| R-PURGE-7 | **Step 6: closed** for a process with the tag of a run. One that cleared its environment is PROC-ESC-1. Before: A run can start while a process of an earlier run is alive, and race the clean-up | C lab | none given (Q); low (T) | Refuse when a process has the tag of a run; tried, seen only by reading | no, (b) |
| MDRV-01 | A credential with `/`, `:`, `~` or `@`, or in lower-case letters only, is left out of the literal scan of a bundle | P lab | low (M, T) | Leave out only paths, addresses and names; not tried | no, (b) |
| DRV-04, first half | `adjacent-run-dir` and `adjacent-run-root` write the same path, so the run directory itself is never tried | P lab | low (D, T) | `dirname($TMPDIR)`, with the next catalog | no, (b) |
| DRV-13 | A process of the same user can change the program between its hash and its start | C, T lab | low (D, T) | A program installed by root; no code correction known | no, (b) |

**The shapes of R4** in `harness_observation.py`, with cases in `tests/test_harness_observation.py`: `sk-ant-`; `sk-` with 16 characters or more
after it, of which one is a digit or a capital; JWT; `ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_` and `github_pat_` (GitHub); `glpat-` (GitLab); `xoxb-` and the
others of Slack, with a digit; `AKIA` (AWS id); `AIza` with 20 characters or more and `ya29.` (Google); a PEM block; `Bearer` or `token` and 16 characters
or more. In a path or an id, `sk-` needs 20 characters with a digit and a capital. **Everything else under 40 characters
passes**, for example a password, the key of another provider, a `sk-` key with small letters only, or a value shorter than its
shape needs. `lightning_redact.py`, in the same package, also looks
for encoded forms, e-mail addresses and the home folder; `harness_observation.py` does not.

**Added after the third pass (author, 2026-12-30).** H1, H2 and part (1) of the ruling on R4 are corrected:

- **Names.** The four names of H1 are accepted, and so are the names that the author found: for example `KeyJsonStoreHelper.test.ts` (read as a
  JWT) and `task-ant-colony-notes.md` (read as `sk-ant-`). Of 59,258 ids and 16,006 paths in the tracked files at `bd9f31a1`, the old rules refuse 24
  and 2 and the new ones 22 and 2. All of these are made-up keys of tests; no honest one was refused before either. Of 400,000 paths made of
  dictionary words the old rules refuse 3 and the new ones none.
  Accepted too since the review of this branch: a time such as `20261230T101500Z`, joined words such as `XGBClassifier`, and a word of
  up to 28 small letters.
- **Still refused:** a name that starts with `sk-ant-`, and one that starts with `xoxb-` or another Slack prefix and has a digit, such as
  `xoxb-rotation-notes-2026`. Also a name after `sk-`, `glpat-`, `github_pat_`, `ya29.`, `token` or `bearer` that is long enough for the shape
  and has a word that mixes digits and letters in another way (`sk-learn-Base64Encoder-2026`, `sk-iPhone15ProMax-notes-2`), a number of
  more than 8 digits that is no date and time (`sk-run-1767088500-Final`), or a hash. After `sk-` it must have a digit and a capital for that.
  Added after the fourth pass (N2): a name that starts with `eyJ` and has a dot (`eyJsonParserTests.swift.bak`); one with `AKIA` and 16 capitals
  or digits (`AKIA2026RELEASENOTES`); one with 20 characters or more after `AIza` that are no such name (`AIzaBase64Encoder-2026-notes`); and
  `sk-` before a model name such as `sk-ResNet50-ImageNet1k-v2`. These are examples: nobody can list every name that is refused.
- **What the correction lets pass.** In a path or an id, a `sk-` key without a capital or without a digit, or with 16 to 19 characters; `sk-` and
  32 small hexadecimal characters is one. In a path or an id, `github_pat_`, `glpat-` and `ya29.` right after a letter or a digit, when no capital
  follows. Everywhere, a value that reads as an ordinary name after `github_pat_`, `glpat-`, `ya29.` or `AIza`, or inside a word after
  `sk-ant-`, a Slack prefix or the start of a JWT, and a Slack value without a digit. Of 200,000 random values of 20 letters and digits after
  `glpat-` none passes in a message and 73 pass in a path, because joined words count as a name there. In a message `sk-` is as before.
- **After an escape or a colour code** (`\n`, `\x3d`, `\075`, `\u003d`, `%3D`, `%253D`, `ESC[32m`, `ESC[K`) a credential has the start of a
  word. `glpat-`, `github_pat_`, `ya29.`, Slack and a JWT go inside a word too, so an escape that this list does not know loses only a plain
  `sk-` key, as at `bb5a2341`.
- **What a message loses more:** a word of 16 characters or more after "token". Of 161,897 sentences of the same files the old rules redact something
  in 4,275 and the new ones in 4,281; most are hashes.
- **Time (H2).** 20,000, 40,000 and 80,000 characters of `sk-sk-…` as a path: 0.0003 s, 0.0005 s and 0.001 s (before: 0.58 s, 2.3 s and 9.1 s).
- **One list or two.** Two, with a test that compares them. `harness_observation.py` cannot import a Lightning module, because Lightning is built on the
  harness records. A shared third file would be outside the hashes that the laboratory keeps of this one. The test holds the patterns of `lightning_redact.py`
  as text, so any edit of them fails it until someone looks here, and it has a value of the shortest length for each one. In the other direction `lightning_redact.py` does not know `glpat-`, `ghr_`, a JWT
  and `xoxc-`, `xoxd-` and `xoxe-`: that is open.

**Added in step 7 (author, 2026-12-30).** L1 is corrected, and the last sentence above is history. An `xoxd-` value goes whole here too, also with
percent or JSON escapes, and a value after `bearer` or `token` also after an escape. `tests/test_redactor_parity.py` runs one table of the forms through
both redactors, and has each exception with its reason. The rows are in the
[last section](security-rest-20261229.md#last-on-2026-12-30-the-two-redactors-and-the-search-path-of-a-run) of the other list. No reviewer has signed step 7.

## 2. Judged not security-relevant and still open

J agrees with each "no" of the triage in this table, except where the row says otherwise. All are lab files or records, so the proposal for each is **no, (b)**.

| Id | What stays | Where | Severity | What closes it |
|---|---|---|---|---|
| R6 | **Step 6: closed.** Opened without waiting; a special file is refused. Before: A FIFO in place of a credential file blocks the reader. It hangs and passes nothing | P | low (R, T) | Open without waiting, refuse a special file; tried |
| R8, T012-08, second half | **Step 6: closed.** An event is judged when it is complete, with or without its line end, but a good `init` is accepted only at its line end (W1); one of more than 64 KiB after the `init` waits for its line end or for the check after the run. The program can go on after a line without an end, so there was something to gain. Before: A last line without a line end is not judged while the session runs. The check after the run reads it | T | medium, then low (X); low (R, T) | Nothing to gain: the program has ended by then |
| R11, T012-13, MDRV-04 | Four imported modules are not in the environment hash; `UNHASHED` compares their bytes | C | low (X); info (M, T) | The next qualification can add them |
| R15 | A CPU stop gives the exit code -24, the other stops give none | C | none given (R); info (T) | None for all three; not tried |
| R17 | The hash of the catalog is made at import, the ones of the files at each call | P | none given (R); info (T) | Read once; not tried |
| T012-07, effort half | **Step 6: closed.** A native run refuses a manifest that asks for an effort, before anything starts. The workload that T014 registered asks for one, so its native runs need a new registration. Before: The effort of the manifest is never sent, so nothing compares it. Limit D of the owner's review of the specification | H lab, field in M **shipped** | medium, then low (X); low (T) | A program option for it, or a manifest that must leave it empty |
| T012-14 | `environment.json` has fewer keys than its contract says | P | low (X, T) | The next bundle |
| refusal | **Step 6: closed.** `quota.json` keeps the reading and the reason of the gate. Before: A refusal for the quota does not say which condition refused | P | low (T) | Keep the reason; tried |
| row failure | A row that fails after its quota entry makes the bundle invalid | P | none given (Q); low (T) | Write the entry last; not tried |
| PROC-ESC-2 | After a process number is used again, a process of another run can be stopped as part of this one | C | none given, accepted (A); low (T) | Compare the start time; not tried |
| R-PURGE-3 | `.claude.json` is kept and grows to the limit of 4 MiB; then runs are refused | C | none given (Q); low (T) | A step of the operator |
| R-PURGE-4 | The list of session folders is from a reviewer's knowledge | C | none given (Q); low (T) | A native run |
| R-PURGE-6 | A hostile child can make the clean-up fail; later runs are refused | C | none given (Q); low (T) | A step of the operator |
| MDRV-02 | The home folder is not compared with the account | P | low (M, T) | Compare it; not tried |
| MDRV-03 | The listing of `config_dir` reads up to 500 whole files | P | low (M, T) | A limit of size; not tried |
| DRV-04, second half | The write next to the interpreter is denied by the file permissions first | P | low (D, T) | A note in the next catalog |
| DRV-07 | Disk, memory and time are looked at in intervals; they are not limits of the kernel | C | low (D, T) | Stated limit |
| DRV-08 | Two attempts can read `allowed` for harmless reasons. It fails closed | P | low (D, T) | The next catalog |
| DRV-09 | **Step 6: nothing changed. [Ruled](#reviewers-ruling-on-drv-09-2026-12-30) a closed record on 2026-12-30.** Its source asks for two things: a run inside the login session of the account, and that a control that fails is recorded. The code refuses another session (`session_refusal`) and the evidence has each attempt of a control. In the bundles `t009-20261117c` and `t009-20261215b` only the attempts of the closed list of exclusions failed in the control, and no effect was `inconclusive`. So the author read it as a record of a stated behaviour that fails closed. Before: One control that cannot succeed leaves its effect `inconclusive`. It fails closed | P | **medium (D)**; low (T) | Closed by the ruling. Before: The next catalog, and a run in the session of the account |
| DRV-11 | After an escape, local paths can be in the bundle | P | low (D, T) | Read the bundle before a commit |
| PROC-03 | Compressed memory counts at its compressed size, and a burst between two samples is not stopped | C | none given; low (T) | Accepted in NC-8 for the first part; the second is as DRV-07 |
| T012-19 (added after the third pass) | Nothing to correct: the reviewer found that the bundle of 2026-11-17 verifies, and its triage says "no change". The triage did not run again the hashes of the trusted records and the refusals of the older issuances | records, in no package | info (X) | Nothing: that qualification is withdrawn |
| T012-15, T012-17, T012-18 | Words in old evidence that say more than was tested, or name another limit | records, in no package | low (X) | Nothing: old records stay as they are, and the triage states them |

## 3. Residuals of the re-checks that the triage does not name

They are in the re-checks or in the [hand-off](../../../specs/065-native-claude-containment/evidence/handoff-spec048-t008.md).
The author found no record that closes them, and J did not judge them. All are lab files. Proposal: **no, (b)**.

| Id | What stays | Severity | What closes it |
|---|---|---|---|
| SYS-01, SYS-02 (B) | The contained process can read processor features, the version of the system, and that `/etc` and `/var` exist | none given | Stated limit; the program needs both |
| SYS-03 (B) | A process that has ended and waits for its parent counts as zero memory | none given | Nothing: it holds no memory |
| ACC-1, ACC-2 (A) | Another layout of the process record, or a member that cannot be measured, refuses the run | none given | Nothing: it fails closed |
| NET-02, PROC-04, PROC-07 | Some attempts are left out when the machine cannot make them: IPv6 without a route, `ptrace` refused outside too; a child that also clears its environment is not tried | none given; accepted for the old qualification only | The next catalog and qualification |
| Bundle (Q) | A bundle proves that it is complete, not who made it | none given | A signature, with the next qualification |

## 4. Stated limits, not findings to correct

| Limit | Where | Severity | Counts under (a)? Proposal |
|---|---|---|---|
| Code in the same process that replaces the modules or their functions passes every check of N1, R3 and G1 | M, O, `harness_context`, `harness_lab` **shipped**; H, T lab | none given | no. S2 calls it no defect of these files: no check inside a process can hold against it |
| The receipts, the budget and the extra grader hashes of a context package are taken as given. The prompt itself follows from bytes that the manifest names. A changed package can put back an entry that the caller's own grader hashes or budget left out, if the manifest names it, selects it and lets a run read it | `harness_context` **shipped** | none given | no: the only reader that sends a prompt is lab |
| A `SharedBase`, a `CodexLaunch` and the fields of a `LabResult` beside its observation have no bytes of their own, so only their class or their shape is checked | `harness_search`, `harness_host_codex`, `harness_journal` **shipped** | none given | no: they are statements of the caller, and no hash of another record vouches for them |
| The macOS backend reads its parsed qualification records at each launch; one that is changed after the check is not detected | C, T lab | none given (S2 calls it a stated limit) | no, (b) |
| **Step 6: no longer so**, except when the process itself fails to start. Before: a claim is used up also when the backend refuses after it and before a process starts | T lab | low (S1, with the rest of R2) | no, (b) |
| Long opaque text that is no secret, such as a hash in a message, is redacted too | O **shipped** | none given | no: information is lost, not shown |

## 5. Not checked

- **Records with data and bytes outside SPEC-065.** `harness_components`, `harness_costs`, `harness_evaluation`, `harness_orchestration`,
  `harness_records` and `harness_skills` are shipped and have classes of the same form as the manifest view. Who reads such a record without a
  comparison was **not** looked for. `harness_tools` and `harness_hooks` compare the two (read), and `harness_verification` makes its hash from the data
  (read). It is no finding of SPEC-065; the review of the whole product has to look at it.
- **`agent_braid/git_integration_prototype.py`, shipped**, which the triage leaves unchecked. Read here: its environment now has
  `GIT_NO_LAZY_FETCH` and still no `core.fsmonitor=false`, so what the [security review](security-review-alpha10-20261227.md) says of finding 24
  (medium) for this command seems to stay. Not run. It is not a SPEC-065 file, and it counts under (a) if it is confirmed.
- No native session, host program, launcher or driver ran. The wheel and the plugin were not built for this record.

## Why the other rows were not corrected in step 5

- The rows of C, Q and P need a change of a file that the task of step 5 did not open. Seven have a correction that the triage tried: R6,
  T012-05, T012-11, CRED-05, sessions, refusal and R-PURGE-7. The judgement lets them follow in later pull requests.
- A change of P moves the hash of the catalog, and a change of C moves the environment hash. No qualification is in force, so neither ends one.
- R5, PROC-ESC-1 and DRV-13 have no known correction in code.
- **Step 6:** its task opened C, H, T, Q and P, so the rows named above are corrected now. The hash of the catalog and the environment hash
  moved. The rows that are still open are low or without a rating for every reviewer, except the rest of R4.

## Texts that the reviews ask for and that are not done here

- The number of the pull request in the four `step*.json` records and in the withdrawal record, in place of the placeholder (C1).
- A dated entry in the addendum of the matrix and a dated line in `FOUNDER_DECISIONS.md`: the event of decision 2 has happened (S1).
- `docs/STATUS.md`, the pilot pages and the notes of the candidate: which findings are closed, and this list as the published limits.

## Reviewer's judgement (2026-12-30)

Reviewer: Claude Fable 5.2. **A model review, not a human one.** The reviewer wrote none of this list and none of step 5. Nothing above this
heading is the reviewer's text, and nothing above it was edited. It decides nothing for the owner. Read: `bb5a2341`; AXM-06 in the
[matrix](alpha-exit-matrix-20261222.md#axm-06-security) and its addendum. The trials are in the [review of the steps](spec-065-steps-review-20261229.md).

**Is the list complete?** Against the triage and the judgement: yes for the 22 rows judged security-relevant (17 open in section 1; R1, R3, R7, the
model half of T012-07 and N1 closed) and for every "no" row. Against the two passes: yes. Missing or new:

| Id | What | Severity | Counts under (a)? |
|---|---|---|---|
| T012-19 | The triage names it with T012-15, -17 and -18; the last row of section 2 leaves it out | info (X) | no: a record |
| H1 (third pass) | Three new shapes have no left edge and need no digit, so ordinary names are taken for credentials; see below | none given before; reviewer: low | **yes** until corrected: it is in O, shipped, and it refuses honest runs |
| H2 (third pass) | The `sk-` shape reads ahead without a bound: 80,000 characters of `sk-sk-…` as a path took 9 s, and the time grows with the square. Every caller of today cuts a path at 200 characters and a field at 4,096 bytes | reviewer: info | no, while those limits stay; bound it anyway |
| H3 (third pass) | REQ-004 of SPEC-071 and its `assurance.json` name four denied variables and say that the rule does not change; the runner now refuses two more | reviewer: info (a text) | no |

**Severities.** Each severity of sections 1 and 2 that was compared with its source is the one of the source: the twelve rows of X (reviewer's and
adjusted value), DRV-04 to DRV-13 in D, MDRV-01 to MDRV-04 in M. The rows of R, A, B and Q were not compared again.

**Rulings on "Counts under (a)?", by name.** Part (a) asks for "0 open confirmed security-relevant defects in any file packaged".

| Row | Ruling | Reason |
|---|---|---|
| R4, rest, in `harness_observation.py` | **Counts for one part that can be closed, and for no more.** | What its first reviewers confirmed (R, and T012-12 of X) is the text of a session in `harness_host_claude.py`, which does not ship. In O the confirmed weakness was "listed secrets only", and step 5 corrects it. What stays has two parts. (1) Forms that the same package already treats as credentials and O lets pass: a value after the word `token` (`lightning_redact.BEARER`) and `AIza` with 20 to 34 characters. That is a known gap with an exact correction, so it counts until it is made: add `token` to `_BEARER` and make the `AIza` shape `{20,}`, with one case each. (2) A secret of no known form. No pattern closes that; the control is the inventory, which lists the secrets, and an inventory without `text`. It is a limit of the method and is published as one. A threshold that no redactor can meet is not what (a) says. **The severity is not lowered:** if an evaluation counts (2) as open, it is medium, as R, X and T say. The "low" of the first pass was this reviewer's opinion of the rest and must not be used to make it fit |
| R12 | **no, (b)** | The defect is that the proxy allows 16; that is in C, which does not ship. The 8 in M is the decided value |
| R16 | **no, (b)** | The same: the count is in C |
| T012-07, effort half | **no, (b)** | The field is in M; nothing that ships sends or compares an effort, and J agrees that it is not security-relevant. It is limit D of the owner's review |
| every other row of section 1 | **no, (b)**, as proposed | lab files; (b) asks that they are listed, and they are |
| section 4, "code in the same process" | **no** | as the second pass says: not a defect of these files |
| section 4, the receipts and the budget of a context package | **no** | tried: a changed package gave only bytes that the manifest names, selects and lets a run read |
| section 4, long opaque text is redacted | **no** for (a); but see H1, which is another thing: there a run is refused |

**For decision 10.** The owner's words are "0 hallazgos críticos, altos o medios abiertos". An agent may only read them harder, so **the severity of
the first reviewer applies** where the later, lower one is of a triage and not of the owner: T012-04, T012-05, T012-06, T012-11 and R9 (judged
security-relevant), R8 second half, the effort half of T012-07 and DRV-09 (judged not security-relevant), and the rests of R2 and R4. **None of them
is a defect in a packaged file.** All are in lab files; R4 is ruled above. So decision 10 is not met by a lower label. Either these rows are
corrected before the candidate (T012-05 and T012-11 have a tried correction; T012-04, T012-06 and R9 have none), or the owner says in a dated line
that the adjusted severity is the one to use. Only the owner can say that.

**H1, in full.** `xox[a-z]-`, `ya29.`, `glpat-` and `github_pat_` match in the middle of a word, and `sk-` asks only for one digit or capital in 16
characters. In a message that loses text. In an attempt id or in the path of an effect or an artifact, `observe` refuses the whole run with
`secret-in-identity`. Shown: the attempt ids `sk-test-run-2026-12-30-a` and `unit-xoxo-experiment-01`, and the paths `xoxo-love-letters-2024.txt`
and `playa29.summer_holiday_album_2024.jpg`. **Proposal:** `(?<![A-Za-z0-9])` before `xox`, `ya29`, `glpat-` and `github_pat_`; Slack as
`xox[abprs]-` with at least one digit after it; for `sk-` in a path or an id, ask for 20 characters with a digit **and** a capital; bound the
look-ahead as `[a-z_-]{0,64}` (H2). One case for each name above.

## Reviewer's ruling on DRV-09 (2026-12-30)

From the independent review of step 6, a model review and not a human one. The author of step 6 copied its words here, because that review asked for
it, and left out only what it says about the old text of the row. The author then read the attempts of both bundles again and found what the ruling says of them.

> DRV-09 is a record, with no correction to make in code. The source (`probe-catalog-delta-review.md`, DRV-09) gives the disposition "residual" with
> two prerequisites for the T009 runbook: run in the login session of the account, and expect and record failed controls. It calls it an
> availability risk and not a false-pass risk. I checked both: `session_refusal` is applied in the backend and in the driver, and in the bundles
> `t009-20261117c` and `t009-20261215b` every attempt that failed in a control is in the closed list `NOT_APPLICABLE`, no row is inconclusive and the
> four effects are "enforced". The severity stays medium (D).
>
> The disposition of the source is met, so the row is a closed record and not an open defect; the severity is not changed.

## Reviewer's judgement, fourth pass (2026-12-30)

Reviewer: Claude Fable 5.2, the reviewer of the section "Reviewer's judgement" above. **A model review, not a human one.** Read: `e144c8a1`
(step 5 corrected) and `80994694` (step 6 on it). The reviewer wrote none of it, and is not the reviewer of step 6 whose ruling on DRV-09 is
quoted above. The trials are in the [review of the steps](spec-065-steps-review-20261229.md). It decides nothing for the owner.

**DRV-09.** I hold the same ruling. The source rates it medium, calls it "availability risk for T009, not a false-pass risk" and gives the
disposition "residual" with two things for the runbook. `session_refusal` is in the backend and in the driver, and the result record of
`t009-20261215b` says 32 of 32 with nothing `inconclusive`. It is a closed record. Its severity stays medium (D) and is not lowered.

**New rows of this pass.**

| Id | What | Where | Severity | Counts under (a)? |
|---|---|---|---|---|
| W1 | Step 6 weakened one case of the live watch: a good `init` without its line end is accepted at once, and when more text follows on the same line the whole line is not judged again. `{good init}{paid init}` on one line and then an `assistant` event stopped the session before (`no-init`) and does not now. The check after the run still refuses the result | T lab | reviewer: low | no, (b); correct it in step 6 |
| L1 | `lightning_redact.py` does not find `glpat-`, `ghr_`, a JWT, and `xoxc-`, `xoxd-`, `xoxe-`. Shown: each passed `Redactor.redact` unchanged | `lightning_redact.py` **shipped** | none given before. Reviewer: medium, by the same measure as R4 at its sources (a credential that nobody listed reaches a stored record) | **yes**, see below |
| N2 | Names that are still refused and that the text above does not name: one that starts with `eyJ` and has a dot (`eyJsonParserTests.swift.bak`), one with `AKIA` and 16 capitals or digits, one after `AIza` that is no name of the grammar, and `sk-` before a model name such as `ResNet50-ImageNet1k-v2` | O **shipped** | reviewer: info | no: a refusal, stated when these are added to the text |

**Step 5 corrected, `harness_observation.py`.**

- *Is a real credential lost against `bb5a2341`?* In a message: **no**, for 18 kinds of value in 7 places, 400 random values each. In a path or
  an id: yes, and only what the text above states (a `sk-` key without a capital or a digit, all of 400; a mixed one of 20 characters, 2 to 4 in
  100). So nothing is lost beyond the list.
- *Slow input:* none found; the worst of 340 repeated patterns at 30,000 to 60,000 characters was 0.06 s, and 1 MiB took 0.6 s.
- *Are the rules more complex than their worth?* **Yes.** A grammar of "ordinary names" in nested look-aheads decides whether a run is refused,
  and nobody can list every name: this pass found four more in minutes (N2). It is safe as far as it was tried, so it does not hold the step.
  **A simpler set that is as safe:** two short lists with a left edge and no grammar. For a message, the wide shapes as at `bb5a2341` with the
  edge: text that goes is cheap. For a path or an id, where a hit refuses the run, only the listed secrets and the shapes with a fixed form:
  `AKIA` and 16, `gh[pousr]_` and exactly 36, `github_pat_` and 82, a JWT whose second part starts with `eyJ`, a Slack prefix with two groups of
  digits, `sk-ant-` and 80 or more, a PEM block. What that lets pass in a path is of the same kind as what passes today, and the text says it.
- *The pin of `lightning_redact.py` in the test:* it holds the patterns as text and a shortest value for each, so an edit there fails here. Good.
- *The notes in SPEC-071:* true, and they say that the approval covers the four names and not the two new ones.

**L1 and AXM-06 (a).** By the reason given for R4 it **counts**: the package itself treats these forms as credentials in `harness_observation.py`,
and `lightning_redact.py`, which is packaged and is the redactor of real session traces, lets them pass. The correction is exact and small: add
`glpat-[A-Za-z0-9_\-]{20,}`, `ghr` to the GitHub pattern, `xox[abcdeprs]-`, and a JWT of three parts to `TOKENS`, with one value each in its
tests and in the pin above. It is not a SPEC-065 file: the track that owns the Lightning freezes makes it. Not read: the export around
`Redactor`, so a control there that this reviewer did not see would change the severity, not the gap.

**Ruling on AXM-06 (a) for the SPEC-065 files in the package** (`harness_manifest`, `harness_observation`, `harness_context`, `harness_lab`,
`subscription_route`): **no open confirmed security-relevant defect was found in them.** N1 and G1 are closed as far as a check inside a process
can go. The closable part of R4 is closed: a value after `token` and `AIza` with 20 characters are found. The rest of R4 is the limit of the
method, published above; its severity at the sources stays medium and is not used here. R12, R16 and the effort are (b), as ruled.
H1 and H2 are corrected. Outside these five files, L1 counts until it is corrected.

**Ruling on decision 10**, by the severity of the first reviewer.

- Critical or high: none open. T012-01 and T012-02 were high and were closed before the last qualification.
- Medium, closed by step 6 (read, and tried where a double can show it): T012-04, T012-05, T012-06, T012-11, R9, the second half of R8, the
  effort half of T012-07, R2. Closed earlier: R1, R3. DRV-09: a closed record.
- Medium, not a finding to close: the rest of R4, as ruled.
- **Medium, open: L1**, on this reviewer's rating, in a packaged file outside SPEC-065.
- So for the SPEC-065 rows decision 10 is met when step 6 is merged with W1 corrected. For the whole product it is not met while L1 is open,
  and this pass did not look at anything else outside SPEC-065.

## Reviewer's judgement, fifth pass (2026-12-30)

Reviewer: Claude Fable 5.2, as in the two sections above. **A model review, not a human one.** Read: `297eb74f`. The whole judgement is in
[its own file](packaged-places-judgement-20261230.md); this section has what belongs to SPEC-065.

- **L1: closed.** The four forms and the cookie value are found by the three readers of Lightning; 3,350 cells were tried and nothing was missed
  outside the written exceptions. Each exception is acceptable, and none is medium.
- **Step 7, `harness_observation.py`: correct.** An `xoxd-` value goes whole, raw and escaped, and a value after `bearer` or `token` also after
  an escape. The hashes of `step7-20261230.json` are true. No slow input.
- **One limit to add to the text of R4:** a value after `token=`, `token:` or `"token":"…"` is no named form of either redactor; a short one stays.
- **AXM-06 (a), the SPEC-065 files in the package:** as ruled in the fourth pass, with one addition. `DecisionRequest` of `system_one.py`, which
  SPEC-065 pins, is N1 in another class: `dataclasses.replace` gives other questions under the old bytes. It is low, open, and counts.
- **Decision 10, the SPEC-065 rows:** no critical, high or medium finding is open. W1 of the fourth pass is corrected in this tree: its case gives `no-init` and stops again (tried).
