# Independent Luna review packet, SPEC-050 portfolio and SPEC-092 (2026-12-13)

Re-issue of [luna-packet-20261113.md](luna-packet-20261113.md), which stays as written.
Authorized by owner decision 14 of 2026-12-13 ("D6 tras publicar la skill de 080; reenviar
el paquete a Luna (Recomendado)") and by decision D5 in
[owner-decisions-20261113.md](../owner-decisions-20261113.md), as amended on 2026-11-26
([evidence/owner-decisions-20261126.md](../evidence/owner-decisions-20261126.md)): the
independent model review is required, and the reviewer may be Codex or Claude Code.
The owner runs this review with gpt-6-luna (Luna Latest) in Codex, outside this host, because
no Luna client is installed here. Do not install Codex on the laboratory host: SPEC-048
qualification assumes it is absent.

This packet is a review request. It is not human review, founder approval, native
qualification or activation, and it authorizes no run (`executionAuthorization` false).

## Earlier outcome that this packet follows

The 2026-11-13 packet was run on 2026-11-24 through `codex exec` with the model
`gpt-6-luna` requested; the model served reported itself as `gpt-6`, so the record
([gpt6-d5-20261124.json](../evidence/review/gpt6-d5-20261124.json)) states that it is a
GPT-6 review and not a Luna review (`notLunaReview` true). It found 2 issues at candidate
`e79b33b0` (F-001 medium, F-002 low), both confirmed and fixed. Owner decision 12 of
2026-11-30 accepted that review as meeting the first half of D5; the delta review after
the native evidence is still pending, and this packet is that delta request. If Luna is not
served this time either, record the model that was served, as on 2026-11-24, and do not
present the result as a Luna review.

## How to run it

1. In Codex, open `jayanez/agent-braid` at the commit named below. Read-only access is
   enough, and nothing needs to run natively.
2. Paste the prompt from the "Prompt" section.
3. Save the answer exactly as the model returns it, then hand it to the orchestrator
   session. The orchestrator records it as
   `specs/050-braid-harness-adaptation/evidence/review/luna-20261213.json`, plus the raw
   text, and fixes confirmed findings in separate pull requests.

## Candidate

- Repository `jayanez/agent-braid`, branch `develop`, after pull request #1960 (SPEC-092) is
  merged. The commit is the `develop` merge commit of the pull request that adds this
  packet, or a later one; the orchestrator names it when handing the packet over. If it
  is unknown, review `develop` at that merge.
- Scope: the eight modules and tests of the 2026-11-13 scope, the E3 adapter added since,
  and SPEC-092. Module code is about 5,630 lines on `develop` at `4bc0db6b` (tests and
  contracts not counted) plus about 1,130 net lines that #1960 adds. The full list follows.

Unchanged since 2026-11-13 (no commit touched them): `harness_skills.py`,
`harness_orchestration.py`, `harness_curation.py`, `harness_auto_promotion.py`.

Changed since 2026-11-13 (SPEC-050 scope):

- `agent_braid/harness_tools.py` (T004): the E3 subprocess adapter against doubles
  (#1437, `5f609282`, 2026-11-18, owner decision E1 of 2026-11-16 in
  [owner-decisions-20261116.md](../owner-decisions-20261116.md)) and the F-001 fix
  (#1649, `f37c6c8a`, 2026-11-24): non-contained executors are refused before `run`;
  also touched by the OpenCode inventory change (#1660).
- `agent_braid/harness_components.py`: E3 admission (#1437); OpenCode in the host
  inventory (SPEC-080 T006, #1660, `fd98149e`); registry lookups at the harness sites
  (SPEC-087 T006, #1868, `f1739080`).
- `agent_braid/harness_hooks.py`, `harness_lifecycle.py`, `harness_advisory.py`: OpenCode in the
  host inventory (#1660), gates unchanged.
- `specs/050-braid-harness-adaptation/`: T004 closed offline-only with its native remainder
  carried to SPEC-084 T015 ([t004.json](../evidence/t004.json), #1635); REQ-009 (cost
  ceilings) and REQ-010 (non-widening of authority) added to the spec and validation plan
  (#1670, [owner-decisions-20261126.md](../evidence/owner-decisions-20261126.md)).

New or changed by SPEC-092 (pull request #1960, new HAR.4 spec, not yet on `develop` when
this packet was written; paths are the branch `claude/har-092-integrity-guards`):

- U1, U2 in `agent_braid/harness_search.py` (the Apache-2.0 adaptation of
  google-research/harness2): a search in which every proposer slot failed decides
  `inconclusive` with `no-scored-candidate` instead of `keep-base`; a `proposerFailed`
  count; bounded retry feedback (`SearchContext.retry_feedback`); result format
  `braid-harness-search-result/v0.2`. Small related edit in `agent_braid/harness_refinement.py`.
- U3: provenance review of harness2 through `6868817` in
  `specs/048-harness-variant-laboratory/research-evidence/source-identity.json` and
  `upstream-adaptation.md`.
- U4 in `agent_braid/harness_host_codex.py`: per-attempt `HOME`, `TMPDIR`,
  `NPM_CONFIG_PREFIX` and `PYTHONUSERBASE`, a caller-held registry and a symlink check;
  `CODEX_HOME` kept; `NATIVE_DISPATCH_QUALIFIED` stays false.
- G1 to G4 in `agent_braid/harness_integrity.py`: integrity guard over protected paths,
  Bash write targets and a deny list (`--no-verify`, force-push, hard reset, broad kill);
  hidden-Unicode detection; fact-forcing pre-mutation gate with a registered offline trial
  (72 of 72, labels written by the implementer); stop-turn output-form check with a
  `stop_hook_active` loop guard.
- G5, G6 in `agent_braid/harness_skill_admission.py`: deterministic skill admission (exact
  `Fraction` BM25 with a floor, term match and margin, else abstain); context checkpoints
  stored as quarantined experience entries.
- G7 in `agent_braid/harness_config_lint.py`: agent-config security lint, with the hook
  fingerprint folded into `toolSetSha256` so `check_drift` reports `stale-tool`.
- G8 in `tests/test_skill_gate_lint.py`: outward-facing skill lines must name a gate.
- Contract and report: `specs/092-harness-integrity-guards/contracts/interface.md` and
  `capability-report.md` ("Remaining gaps and limits" lists 12 gaps). Tests:
  `tests/test_harness_integrity.py`, `test_harness_skill_admission.py`,
  `test_harness_config_lint.py`, `test_harness_spec092_portfolio.py` (15),
  `test_harness_search.py`, `test_harness_host_codex.py`, and the fixtures
  `tests/fixtures/spec092-gate-corpus.json` and `spec092-skill-admission.json`.
  Licence notices: `docs/development/THIRD_PARTY.md` (ECC and the-forgerdr, MIT; the
  harness2 range).
- Stated boundary (SPEC-092 REQ-014, owner decision OD-4): every guard stays laboratory-only;
  none is wired to a host; `harness_components.derive_admission("C6", ...)` stays `blocked`;
  the SPEC-065 component-hash inputs and the four MDRV-04 pinned files are untouched.

Native evidence since 2026-11-13 that the delta review may take into account (it is the
reason the review is a delta; it qualifies nothing in this scope):

- SPEC-065: a Claude containment issuance valid from 2026-11-17 to 2026-12-17T22:19:29Z on one
  machine, owner approval with limits on 2026-11-21 ([owner-review-a768e6d3.json](../../065-native-claude-containment/reviews/owner-review-a768e6d3.json));
  a re-qualification before the expiry was decided on 2026-12-13.
- SPEC-048 T008 closed on 2026-11-20 with the Claude profile qualified with limits (Haiku
  and subscription route only, EUR 0).
- SPEC-049 T014: the native cohort used 15 of 15 slots (14 graded, 1 lost and counted
  not-attempted), descriptive only, below the D3 minimum, units not independent
  ([t014.json](../../049-harness-evaluation-learning/evidence/t014.json)). Under D7 the
  harness stays experimental: nothing is promoted or activated.
- SPEC-084 T007 is closed "blocked" by the 2026-12-13 decision (provider terms), so no
  contained-helper evidence for the E3 adapter is scheduled.

Contracts and reports to read: `specs/050-braid-harness-adaptation/contracts/interface.md`,
`contracts/advisory.md`, `capability-report.md`, `evidence/t0*.json`, and for the delta
`specs/092-harness-integrity-guards/contracts/interface.md` and `capability-report.md`.

## Prompt

```text
You are an independent reviewer of the Agent Braid SPEC-050 harness portfolio and the SPEC-092
guard set at the commit given. Read the files listed in
specs/050-braid-harness-adaptation/review/luna-packet-20261213.md (the Candidate section) and
the contracts it names. This is a delta review: an earlier review (GPT-6, 2026-11-24, two
findings fixed) covered the 2026-11-13 scope; give extra weight to code changed since then.
Everything is offline and synthetic; nothing may grant execution authority, reach an "active"
profile, or run a native session.

Review for:
1. Correctness bugs and fail-open paths: any route where executionAuthorization becomes true,
   a profile/run reaches active, a refusal is skipped, a tampered/stale/forged record is
   accepted, or a helper executor runs without a contained executor (E3 adapter in
   harness_tools.py).
2. Filesystem safety in harness_lifecycle.py and harness_host_codex.py (per-attempt
   environment, registry, symlink check): writes or deletes outside the caller root, races
   within the stated threat model, non-atomic updates, incomplete uninstall/purge/recover.
3. Privacy: private payload fields, secrets or prompts leaking into reports, journals,
   receipts, advisory output, guard decisions, lint output or retry feedback.
4. SPEC-092 behaviour: (a) U1, a search where every proposer slot failed must never decide
   keep-base; (b) G1 deny list and protected-path evasions beyond the documented gaps;
   (c) G3 and G4 loop or bypass paths; (d) G5 admission that can be forced or can admit
   without the floor, term match and margin; (e) G6 entries served by ExperienceStore.query;
   (f) G7 hook fingerprint drift that does not reach check_drift as stale-tool.
5. Test adequacy: guards whose removal no test would detect; tests that pass vacuously; the
   G3 trial, whose labels were written by the implementer after the code.
6. Claims: statements in capability-report.md files or evidence/t0*.json that the code or tests
   do not support (overclaims), and gaps the reports omit.
7. License/provenance: harness_search.py Apache-2.0 notice and change list, and the MIT
   notices for ECC and the-forgerdr, versus docs/development/THIRD_PARTY.md.

Do not propose new features or native runs. For each finding give: id, severity
(critical/high/medium/low/info), file:line, a concrete failure scenario (input -> wrong
result), and a minimal fix. Then a verdict: "no actionable findings" or the list. Answer as
JSON: {"commit": "...", "reviewer": "<the model actually served>", "findings": [...], "verdict": "..."}.
```

## What this review is not

It is not human review, founder approval, native qualification or activation. It does not
replace the D6 human usability observation (after the harness skill ships, about 20 to 30
guided minutes; see the HAR owner packet of 2026-12-13, runbook C2), the founder review or
the portfolio approval (OQ-4) that SPEC-050 T012 still needs. A review at one commit by a
model is static and describes that commit only.
