# SPEC-092 capability report

Date: 2026-12-13. Scope: the offline libraries and lints of SPEC-092 (U1, U2, U4, G1 to
G8). Everything below is **implemented** as library code with tests. Nothing is
**qualified** (none) and nothing is **activated** (none): no guard is wired to a host,
no plugin hook or host setting changed, C6 admission stays `blocked`, and every record
carries `executionAuthorization: false`. Evidence files are in `evidence/`.

## Status per requirement

| REQ | What | Implemented | Qualified | Activated | Tests | Mutation controls |
|---|---|---|---|---|---|---|
| REQ-001 | Owner review, OD-1 to OD-5 | yes (`evidence/t001-owner-review.md`) | none | none | n/a | n/a |
| REQ-002 | U1 all-failed search is `inconclusive` / `no-scored-candidate` with `proposerFailed` | yes | none | none | `tests.test_harness_search` 65 (10 new in T002) | 3 of 3 killed (t002) |
| REQ-003 | U2 `SearchContext.retry_feedback`, result format v0.2 | yes | none | none | same module | (counted in the 3 above) |
| REQ-004 | U3 provenance refresh `1cfe254..6868817` | yes (`reviewedThrough`, 11 dispositions) | none | none | search and refinement 95 | 1 of 1 (one-off check, t003) |
| REQ-005 | U4 per-attempt environment and registry in the Codex adapter | yes | none (`NATIVE_DISPATCH_QUALIFIED` false) | none | `tests.test_harness_host_codex` 71 (7 new) | 4 of 4 killed (t004) |
| REQ-006 | G1 integrity guard | yes | none | none | `tests.test_harness_integrity` 52 | 61 of 61 killed (t005) |
| REQ-007 | G2 hidden-Unicode detection | yes | none | none | same module | counted in t005 |
| REQ-008 | G3 fact-forcing gate and registered offline trial | yes | none | none | same module; trial 72 of 72 | 25 of 25 killed (t006) |
| REQ-009 | G4 stop-turn check with loop guard | yes | none | none | same module | 20 of 20 killed (t008) |
| REQ-010 | G5 deterministic skill admission | yes | none | none | `tests.test_harness_skill_admission` 27; pinned corpus 24 cases (12 admitted, 12 abstained) | 11 of 12 killed, 1 equivalent (t009) |
| REQ-011 | G6 context-threshold checkpoints (quarantined) | yes | none | none | same module | counted in t009 |
| REQ-012 | G7 agent-config lint and hook fingerprint into `toolSetSha256` | yes | none | none | `tests.test_harness_config_lint` 25 | 17 of 17 killed (t010) |
| REQ-013 | G8 skill gate lint | yes | none | none | `tests.test_skill_gate_lint` 11 | 6 of 6 killed (t011) |
| REQ-014 | No activation | yes | none | none | portfolio boundary checks (below) | in-process controls (below) |
| REQ-015 | Offline and licensed | yes | none | none | portfolio import and licence checks | n/a |
| REQ-016 | No secret retention | yes | none | none | secret checks in guards, lint, portfolio | covered in t005 and t010 |
| REQ-017 | Portfolio validation | yes (this task, `evidence/t012.json`) | none | none | `tests.test_harness_spec092_portfolio` 15 | each removed guard detected (below) |

## Portfolio validation (T012)

- One offline chain runs U1, U2, U4, G1 to G4 through a real C6 hook set
  (`harness_hooks.run_events` with `to_hook_result`), G5 and G6 (including a quarantined
  experience entry that `ExperienceStore.query` does not serve), G7 with
  `fold_tool_set` reaching `check_drift` as `stale-tool`, and G8. It is deterministic.
- In-process controls remove G1, G2, G3, G4, G5, G6, G7 (lint and fold), G8, U2 and U4 one
  at a time (11 controls, G7 twice: lint and fold); each makes the chain observations
  differ from the expected ones (11 of 11 detected). The U1 rule is covered by the T002 control only.
- Boundary: the 4 `UNHASHED` files equal their pinned hashes; the 5 other protected
  files and the plugin hook files equal their bytes at `5d20247d` (checked at test time
  only when git and that commit are available, otherwise skipped with a reason);
  `derive_admission("C6", ...)` is `blocked`; every record has `executionAuthorization`
  false.
- Imports: the new and changed modules import only the standard library
  (`sys.stdlib_module_names`) and the package itself; the new modules import no network,
  process or model module. `docs/development/THIRD_PARTY.md` names ECC and the-forgerdr
  with their commits and the harness2 range.
- Secret check: a synthetic token (and its SHA-256) is placed in a proposer error, a
  proposal, a Bash command, a fact, a stop turn, a skill request and a lint input; it
  appears in no serialized output.

**Dated note 2026-12-29, protected files after the withdrawal.** The SPEC-065 qualification of 2026-12-15 is
[withdrawn](../../docs/development/plans/spec-065-withdrawal-20261229.md), so the files that it fixed by bytes may now be
corrected. The sentence above about the 5 other protected files is of 2026-12-13. Two of them no longer equal their bytes at
`5d20247d`. SPEC-065 T012 changed both before, by the owner's decisions of 2026-12-13 and 2026-12-15; these corrections change
them again:

| File | Finding | What changed | SHA-256 now |
|---|---|---|---|
| `agent_braid/harness_containment_macos.py` | pr-1049 | the exit codes of the compile check stay in the evidence when a later run cannot start or runs out of time | `012254a851e9802053ecac0be72f11c522d835579747296cc736ecd851298a53` |
| `agent_braid/harness_host_claude.py` | pr-1363 | a model value that is not text never matches | `fdff92cea8733e38d3b9cf628892d340b9bb8b707d6bb364cca560db505041cb` |

Each change has a record with the old and the new hash in
[`evidence/post-withdrawal/`](../065-native-claude-containment/evidence/post-withdrawal/) of SPEC-065. The boundary test
reads the newest record of each file, and a change without a record still fails. No qualification covers the new bytes.
Nothing is activated.

**Second dated note 2026-12-29.** The next step of the same plan changes both files again and
`agent_braid/harness_transport_claude.py`, which had its bytes of `5d20247d` until now. These hashes replace those of the table
above:

| File | Finding | What changed | SHA-256 now |
|---|---|---|---|
| `agent_braid/harness_containment_macos.py` | none | the environment hash also covers `agent_braid/subscription_route.py` | `4bf8ab68a4072dc2e54eda104e35faeb74b30337f3b846cde909d882adf30370` |
| `agent_braid/harness_host_claude.py` | R1, R2, R3, R4, T012-07 (the model half) | the result names a resource stop; the attempt is bound; the plan carries its request, and only exact types pass its checks; credential shapes are redacted; the model must be the one of the manifest; two constants come from `subscription_route.py` | `5577c34d4efe745c90e091e53d6027f3fece9cf7033e36a85343de1b7b9f461f` |
| `agent_braid/harness_transport_claude.py` | R2, R3 | one session for each manifest and attempt id, with a claim on disk; only a plan of `build_plan` launches | `7fa45c577a106f1dbb7281ca22b069ba1858ad0a90f4752527f4fd749828c229` |

**Third dated note 2026-12-29.** N1 is corrected: a manifest view is made from its bytes only, and `run_claude` and
`run_fixture` make it again and refuse one that does not say what its bytes say. `agent_braid/harness_manifest.py` is one of
the four files of `harness_hosts_native.UNHASHED`, and `agent_braid/harness_lab.py` had its bytes of `5d20247d` until now. These
hashes replace those above:

| File | Finding | What changed | SHA-256 now |
|---|---|---|---|
| `agent_braid/harness_manifest.py` | N1 | a view is made from its bytes only; `require_view` checks one before a run | `c7287e8ca5645be1249529d254f9285e114542b0c096b9eb69f151c28f8b0b00` |
| `agent_braid/harness_lab.py` | N1 | `run_fixture` checks the view, makes its limits again, reads its inputs once and parses the qualification of the backend again from its bytes | `96952926d8b94a6e08dba283667e8106f692e135d52d1a0e417219bb6f49a6dc` |
| `agent_braid/harness_host_claude.py` | N1 | `run_claude` checks the view and parses the host qualification again from its bytes | `a7f130050e5176e1c17fd773203ba1fe646061d447c8c914d657b19366b6fba3` |

`UNHASHED` is not edited: it names the bytes of the withdrawn
qualification, so `guard_unhashed` now refuses the current files, and the native drivers that call it stop there. The
tests read the four hashes from the newest record.

**Dated note 2026-12-30.** Step 5 of the same plan. Every module that takes a manifest view now makes it again from its bytes at
its public entry, and `run_claude` makes the prompt again from bytes that the manifest names (G1 of the second pass of the
[review](../../docs/development/plans/spec-065-steps-review-20261229.md)). `agent_braid/harness_context.py` and
`agent_braid/harness_observation.py` are two more of the four files of `UNHASHED`. `agent_braid/subscription_route.py` has two more
names of paid routes (R10); the environment hash covers it since step 3. These hashes replace those above:

| File | Finding | What changed | SHA-256 now |
|---|---|---|---|
| `agent_braid/harness_context.py` | N1, G1 of the review | `assemble_context` checks the view; `render_verified` makes the text of a package again from verified bytes | `a9a9d22221a5455b4a47e45107dae99dc079b09bcbf320b93276163e25a9b021` |
| `agent_braid/harness_host_claude.py` | G1 of the review, R4 | `run_claude` sends only that text; the rules of redaction moved to `harness_observation.py`. R14: the text at the top | `dac2eb2338c896ee5c06f5f9c732fc16fbc49354e946b36f4ad889adea040a08` |
| `agent_braid/harness_transport_claude.py` | N1, R7, R8 (the first line), R13 | `verify_containment` checks the view; a stop for a wrong route keeps what the backend measured; a first line over the size limit is refused also when it comes whole; a comment | `f57118d47a27c95e1101bb19aaffe6152cffb38778e2ffb61fd08d6d89c452da` |
| `agent_braid/harness_observation.py` | R4, H1 and H2 of the review | `observe` redacts credential shapes that nobody listed, and ordinary names are not taken for one; an inventory and an observation are made again from their bytes | `a900c6d44b95bf2241464b121c4e0f5f2b6ca26468720a5680cd63b9789ae45f` |
| `agent_braid/subscription_route.py` | R10 | `ENV_DENY` has the Foundry switch and the Bedrock bearer token | `ed03b9608bf3d1d46a8d47b03736e4c3b6ea692d1e92a3b560eb4d30455d55f0` |

**Second dated note 2026-12-30.** Step 6: the rows of that list that were medium for their first reviewer, and some low ones in the
same functions. `agent_braid/harness_quota.py`, one of the five files of the table above, changes for the first time. These hashes
replace those above; the last file is not one of the five:

| File | Finding | What changed | SHA-256 now |
|---|---|---|---|
| `agent_braid/harness_containment_macos.py` | T012-04, T012-05, R9, R2, R-PURGE-7 | the disk guard compares the free space too; the end date is checked again before the start; the proxy serves only the child's own connections; `launch` has the hook `on_start`; a process of an earlier run refuses the next one | `37d9b43c9b35ed66108465892b7537701f30aec325f2cabcc063061f5ec619d7` |
| `agent_braid/harness_host_claude.py` | T012-07 (the effort half) | a native run refuses a manifest that asks for an effort | `cd32be2176eb97a025eaaf21f3edf98ececc44b5106a7af7920d2b7e9c7128dc` |
| `agent_braid/harness_transport_claude.py` | R2, R8, CRED-05 | one session for each manifest; the claim is taken when the process starts; an event can stop the session before its line end, and a good `init` counts only at its line end (W1 of the review); a later `init` with a paid source stops the session | `4c43bc0ce836ba26d7533bedd7c75b10a8cae2a145f3af622a5f00eeb39f62b6` |
| `agent_braid/harness_quota.py` | T012-06 | a reading after a session must not be older than its end | `708ccf9b26713e3419b4ae2ba9e2b7bac7cba60c8ab9108bd1f6f1b73bb90ee7` |
| `agent_braid/harness_qualification_probes.py` | T012-06, T012-11, R9, CRED-05, sessions, refusal, R6 | the verifier of a bundle and the session probes; the [record](../065-native-claude-containment/evidence/post-withdrawal/step6-20261230.json) names each change | `228f251a34badaceeb6e960b1c0b4513b1b749a34cbd8efcd6380a6ac50de8e8` |

**Third dated note 2026-12-30.** Step 7: `agent_braid/harness_observation.py` changes once more. It is not one of the five files of the
first table. This hash replaces the one above:

| File | Finding | What changed | SHA-256 now |
|---|---|---|---|
| `agent_braid/harness_observation.py` | R4, rest | the value of a Slack cookie goes whole, also with escapes; a value after `bearer` or `token` is found after an escape too. One table of a test holds what this redactor and the one of `lightning_redact.py` find; the [record](../065-native-claude-containment/evidence/post-withdrawal/step7-20261230.json) has the limits | `682cad913136e3cb32ec01cdfb4b678b9282b092e2f6792a16e8389019f12578` |

**Fourth dated note 2026-12-30.** Step 8: `agent_braid/harness_context.py` changes once more, and `agent_braid/system_one.py`, one of the four
files of `UNHASHED`, for the first time. `UNHASHED` is not edited. These hashes replace those above:

| File | Finding | What changed | SHA-256 now |
|---|---|---|---|
| `agent_braid/harness_context.py` | a text that says that it is equal | `disclose` asks an exact text for the entry, and `build_feedback` for the kind of a record | `c390e8345b91427484f06a9144c6ecd023a241f5bf57c0abb49a954f986d0611` |
| `agent_braid/system_one.py` | `DecisionRequest` beside its bytes; the same texts in its readers | a request is made from its bytes and its readers ask the exact class; a response is read as its JSON says; the [record](../065-native-claude-containment/evidence/post-withdrawal/step8-20261230.json) has the limits | `a8b2e6155f0cf66e9055cf8321e164a12259f04fe24659035c62be375013fd03` |

What stays open of SPEC-065 is in one [list](../../docs/development/plans/spec-065-remaining-20261230.md).

## Remaining gaps and limits

1. G1 does not detect `bash -c`, `python -c` or `dd` writes, other write forms outside
   the contract (heredoc, `install`, `git apply`), shell variables or absolute Bash write
   targets. `git commit -n` is not treated as no-verify (the contract lists only
   `--no-verify`). Quoted operator characters in a command word over-deny.
2. G3 trial labels were written by the implementer after the code, so the 72 of 72
   result is a decision-accuracy check against the contract tables, not independent
   accuracy and not evidence that the gate improves outcomes. Fact truth is not
   verified, only presence, type and length.
3. G4 judges form, not truth; the question test is the literal last non-blank line ending
   in `?`; state is bounded at 4,096 turn ids and allows beyond it.
4. G5 uses a log-free rational IDF and constants pinned on a synthetic corpus; the pinned
   run is a regression pin only, admission accuracy is not measured, and lexical BM25
   abstains on paraphrase.
5. G6 entries are inert for query: their applicability is a placeholder, so
   `ExperienceStore.query` excludes them and a human decision is still needed to activate.
6. G7 is a pattern lint with expected false positives and negatives; a clean result is
   not a security guarantee. The allow-list star rule is line oriented.
7. G8 per-item negation can hide a mixed item (a negation word anywhere in a list item
   exempts every action line in it), and only the listed action words are detected.
8. U2 in-surface hashes use the manifest-wide surface, not a per-scope surface.
9. U4 is lexical: a link created after `check_attempt_dir` is not seen, and no native
   Codex run was made.
10. Hook payloads are flat (str, int, bool values), so a hook handler must unflatten
    structured G3 facts itself; the portfolio chain does this in its handler.
11. Nothing is native, qualified or activated. The C6 hook is a double run through
    `harness_hooks`; no host runs a guard. OD-4 stays laboratory-only: SPEC-092 does not
    change what a laboratory result may be used for.
12. Mutation controls in the task evidence edit one rule at a time and were reverted;
    they are not a mutation-testing tool run. `quick` and the full suite were not run by
    this task.
13. **Added 2026-12-29: limits of the protected SPEC-065 files.** `pr-1049` and `pr-1363` are corrected. Open, with their
    places and reasons in the [triage](../../docs/development/plans/spec-065-residuals-20261229.md) and its
    [judgement](../../docs/development/plans/spec-065-judgement-20261229.md):
    - judged security-relevant, medium: R1, R2, R3, R4;
    - judged security-relevant, low: R5, R7, R9, R12, R16, T012-04, T012-05, T012-06, T012-07 (the model half), T012-11,
      CRED-05, "sessions", PROC-ESC-1, R-PURGE-7, MDRV-01, DRV-04 (first half), DRV-13 and N1. R5, PROC-ESC-1 and DRV-13
      have no known correction in code;
    - the other rows of those tables, judged not security-relevant.

    Later on the same date: R1, R2, R3 and the model half of T012-07 are corrected, and R4 in part. What is left of them:
    - R4: a secret of another shape, shorter than 40 characters, or split between two messages still passes when the
      inventory does not list it. So does a run of 40 or more in one case that "/" or "." divides into parts under 40
      characters, such as groups of 32 hexadecimal characters: it is kept because it can be a path or a dotted name. A
      long opaque text that is no secret is redacted too;
    - R2: the probe sessions of the T009 runner take no claim, because they have no manifest and no attempt id; the runner
      counts them (NC-10). A claim does not hold against someone who can write in the run root as the same user.
      The library holds one session for each pair of manifest and attempt id, and not `maxNativeSessions` of the manifest:
      three attempt ids with one manifest are three sessions, and only the driver counts the units. A claim is used up
      also when the backend refuses after it and before any process starts, so that try needs another attempt id;
    - R3: a caller in the same process that changes the modules themselves is not stopped by any check here;
    - T012-07: the effort of the manifest is not compared, because the request has none.
    N1 is corrected on the same date, in `harness_manifest.py`, `harness_lab.py` and `harness_host_claude.py`. A caller in
    the same process that changes the modules themselves is not stopped by any check there either. `run_fixture` and
    `run_claude` parse a qualification again from its bytes too. A backend that reads its own qualification records later,
    as the macOS one does at each launch, reads the parsed views: one that is changed after the check is not detected.

    On 2026-12-30: R7, R10, R13, R14, the first half of R8 and the G1 of the review are corrected, and N1 also in the other
    modules that take a manifest view. The rules of R4 hold now in `harness_observation.py` too, which is in the package; the
    limits of R4 above stay (more shapes are known since then: the
    [record](../065-native-claude-containment/evidence/post-withdrawal/step5-20261230.json) names each one), and
    a long opaque secret in the path of an effect or of an artifact passes too when nobody lists it. In a path or an id a
    `sk-` key without a capital or without a digit passes too, because an ordinary run id refused the run there (H1); the
    record names the other values that pass, and names that are still refused. The list has four more of those names (N2),
    and nobody can list every one. Each finding that is open is a row of the
    [list](../../docs/development/plans/spec-065-remaining-20261230.md).

    Later on 2026-12-30: T012-04, T012-05, T012-06, T012-11, R9, the second half of R8, the effort half of T012-07, CRED-05,
    "sessions", "refusal", R-PURGE-7 and R6 are corrected, and R2 now holds one session for each manifest. The text of
    2026-12-29 above about three attempt ids and about a claim that a refusal of the backend uses up is history. The
    [record](../065-native-claude-containment/evidence/post-withdrawal/step6-20261230.json) has the limits of each correction.

    These modules are laboratory code. Eight of them are not in the plugin or the Python package since #2122;
    `harness_lab.py`, `harness_manifest.py`, `harness_context.py`, `harness_observation.py` and `system_one.py` are.
