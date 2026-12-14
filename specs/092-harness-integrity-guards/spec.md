# SPEC-092: Harness integrity guards and upstream deltas

**Milestone:** HAR.4 — Harness evaluation platform.

**Status:** draft. The T001 owner review is recorded (2026-12-13,
[record](evidence/t001-owner-review.md)): OD-1 to OD-5 took the recommended options,
and code for T002 to T012 is authorized within this spec. Nothing here activates,
qualifies, promotes or wires a native hook; every component this spec adds stays
`blocked` for native use under `harness_components.derive_admission`.

## Purpose and scope

Agent Braid's harness adapted Harness² (google-research/harness2) at commit
`1cfe254e8d25b15f37048c3730134686abe60335` ([audit](../../research/harness2-source-audit.md)).
On 2026-12-13 three source audits were run:

- harness2 `1cfe254` → `6868817518876de8fd170c6a8354daca273b6191` (18 commits, fixes
  and hardening, no new method);
- affaan-m/ECC `4adeee6732a12d1540f49a4d50a38ce8c97f9a53` (MIT; Node.js, Rust);
- Gn0m0-dei/the-forgerdr `252bc964184966f59d4f94dfc753d0580287d55a` (MIT; bash).

The audits are summarized in [research.md](research.md). This specification adopts the
selected mechanisms as offline, deterministic, standard-library Python. It is
engineering, not a research protocol. No code is copied; where logic is ported from an
MIT source, the notice is kept in `docs/development/THIRD_PARTY.md`.

In scope (selected by the tech-lead filter in research.md):

- U1–U4: four harness2 deltas (proposer failure as its own outcome, bounded retry
  feedback, provenance refresh, per-attempt isolation environment);
- G1–G4: guard policies over hook events (integrity guard, hidden-Unicode detection,
  fact-forcing pre-mutation gate, stop-turn output-form check);
- G5–G6: context mechanisms (deterministic skill admission, context-threshold
  checkpoints);
- G7–G8: static lints (agent-config security lint with hook fingerprint drift, skill
  gate lint).

Exclusions, each stated as a prohibition under the REQ ID named in brackets:

- Activating, qualifying or wiring any guard as a native host hook, or changing the
  plugin's shipped hooks (REQ-014).
- Changing a SPEC-065 component-hash input or an MDRV-04 pinned file, the 9 files
  listed in REQ-014 (REQ-014). G5 and G6 therefore live in a new module, not in
  `harness_context.py`.
- Network access, new dependencies, model calls, LLM-generated summaries, background
  observers or automatic promotion (REQ-015).
- Copying code from files under licenses other than MIT, in particular ECC
  `skills/osint-investigation` (CC BY-SA 4.0) (REQ-015).
- Recording a matched secret, prompt text or file content in any record (REQ-016).

## Authorities

`CONSTITUTION.md`, `GOVERNANCE.md`, ADR 0027 (offline harness foundations), ADR 0035
(native Claude containment), ADR 0036 (assurance profiles), ADR 0044 (portability tiers
and skill surface), ADR 0045 (hybrid evaluation substrate), SPEC-048, SPEC-049,
SPEC-050, SPEC-065, SPEC-067, SPEC-080, SPEC-083. Hashes are kept in `assurance.json`.

## Requirements and acceptance scenarios

**REQ-001 Owner review.** The owner MUST review the spec, plan and tasks before any
code is written for T002 to T012.

- **SC-001:** Given this spec, plan and tasks, when the owner reviews them, then the
  open decisions OD-1 to OD-5 are decided or deferred in a dated record and the spec
  is approved, amended or rejected.

**REQ-002 Proposer failure is not keep-base (U1).** When a `harness_search` search
ends with 0 scored nodes in any round and at least 1 slot whose last `_obtain`
outcome was `failed` (proposer exception at the transport limit), its decision MUST
be `inconclusive` with reasons `["no-scored-candidate"]`, the reason
`harness_refinement.run_round` already gives for the same condition, and MUST NOT be
`keep-base`. The result `counts` MUST carry `proposerFailed`, the number of slots
whose last outcome was `failed`; those slots stay counted in `unfilled` too
(`proposerFailed` ≤ `unfilled`). `harness_refinement.run_round` is unchanged.

- **SC-002:** Given three depth-1, width-3 searches whose proposers (a) raise in every
  slot, (b) raise in 1 slot and return in-surface proposals scored below the margin in
  2 slots, and (c) return `{}` (rejected) in every slot, when each search decides,
  then (a) is `inconclusive` / `["no-scored-candidate"]` with `proposerFailed` 3,
  (b) is `keep-base` / `["no-candidate-beats-base"]` with `proposerFailed` 1, and (c)
  is `keep-base` / `["no-valid-candidate"]` with `proposerFailed` 0.

**REQ-003 Bounded retry feedback (U2).** On a retry after a rejected or failed
attempt, `SearchContext.retry_feedback` MUST hold the previous attempt's reason code
(the fixed code `_validate_proposal`, `_candidate_hash` or the duplicate check
already records, or `proposer-failed`) and the per-path SHA-256 of the previous
proposal's paths inside the slot's editable surface; it is `None` on a first attempt.
Proposal text, off-surface paths and their hashes MUST NOT reach `SearchContext`.
`RESULT_FORMAT` MUST move to `braid-harness-search-result/v0.2`.

- **SC-003:** Given a rejected proposal with 1 in-surface path, 1 off-surface path and
  free text, and a proposer exception, when the next attempt's context is built,
  then `retry_feedback` holds the reason code and exactly the in-surface path hash
  (or no hash after the exception), no off-surface path or text appears in the
  context, and results carry the v0.2 format.

**REQ-004 Provenance refresh (U3).** `source-identity.json` of SPEC-048 MUST gain a
`reviewedThrough` record for `6868817` (the adapted-from commit `1cfe254` stays) with
one disposition per upstream fix listed in research.md, from `adopted`,
`already-covered`, `not-applicable` and `deferred`. The headers of
`harness_search.py` and `harness_refinement.py` MUST cite the reviewed range;
`harness_manifest.py` MUST NOT be edited (REQ-014).

- **SC-004:** Given the refreshed provenance, when the Spec Kit validator and the
  refinement tests (`UPSTREAM_REVISION` pin) run, then each of the 11 fixes in the
  research table has one disposition and the checks pass.

**REQ-005 Per-attempt isolation environment (U4).** A new function
`harness_host_codex.attempt_env(attempt_dir, codex_home)` MUST return the 4 pairs
`HOME`, `TMPDIR`, `NPM_CONFIG_PREFIX` and `PYTHONUSERBASE`, each a distinct lexical
subpath of the absolute `attempt_dir`, plus `CODEX_HOME` set to the caller's
`codex_home` so the existing login stays reachable; `ENV_ALLOWED` MUST admit the two
new names. A caller-held `AttemptEnvRegistry` MUST refuse (`attempt-env-shared`) a
second attempt whose four values equal or contain another registered attempt's. The
check is lexical; the caller resolves `attempt_dir` and MUST refuse a symlink in it
(`attempt-dir-symlink`).

- **SC-005:** Given two attempt directories, one nested in the other, one shared
  value and one symlinked directory, when environments are built and registered,
  then the first two get distinct values inside their own directory, and the nested,
  shared and symlinked cases refuse with their codes.

**REQ-006 Integrity guard policy (G1).** `harness_integrity.integrity_guard(event)` MUST
return `deny` for a modeled `PreToolUse` event that writes a protected path from the
contract's list, by an edit tool or by a Bash write target the contract names
(redirect, `tee`, `sed -i`), or that runs a command on the contract's deny list
(including `--force-with-lease` and `+refspec` pushes), with 1 fixed reason code and
1 actionable alternative per denial; paths are normalized (separators, `.`, `..`)
and a path escaping the workspace is denied as `path-escape`. Every other modeled
event MUST get `allow`. Bash write targets not in the contract's forms are not
detected (limit).

- **SC-006:** Given a labelled synthetic event set covering every protected pattern,
  every deny-list form, a `..` escape and ordinary edits and commands, when the guard
  runs, then each labelled event gets its expected decision and reason, and removing
  any one rule makes a test fail.

**REQ-007 Hidden-Unicode detection (G2).** `harness_integrity.hidden_unicode(text)`
MUST report, for a text of at most 1 MiB in UTF-8, every code point of the
contract's `zero-width`, `bidi-control` (U+202A–U+202E, U+2066–U+2069) and `tag`
classes with its class and code-point index, and the contract's `advisory` code
points (joiners and directional marks used by RTL scripts and emoji) as `advisory`
findings that do not make the text unclean. With `return_text=True` it returns the
scrubbed text: the input without the reported non-advisory code points. It MUST NOT
write a file.

- **SC-007:** Given texts with each class, Hebrew and Persian text with marks and
  joiners, an emoji ZWJ sequence and an empty text, when checked, then each hidden
  code point is reported at its index, the RTL and emoji texts are clean with
  advisory findings only, and the scrubbed text equals the input minus the reported
  code points.

**REQ-008 Fact-forcing pre-mutation gate (G3).** `harness_integrity.FactGate` MUST deny
(`facts-required`) the first mutation of each normalized target in a session until
the event carries the required facts of the target's class from the contract, and
MUST allow it afterwards. After 4,096 distinct targets every later mutation MUST be
denied with `target-budget-exceeded` until a new `FactGate` is created. A trial
registered by hash before it runs MUST measure decision accuracy on a labelled
synthetic event corpus.

- **SC-008:** Given a synthetic session with targets of each class, a repeated
  target and 4,097 targets, when the gate runs, then the first unsupported mutation
  per target is denied, a supported one is allowed, the 4,097th target and later
  mutations are denied with `target-budget-exceeded`, and the trial record reports
  accuracy with counts and limits.

**REQ-009 Stop-turn output-form check (G4).** `harness_integrity.stop_check(turn,
state)` MUST return `deny` with `chat-question`, `missing-report` or
`missing-evidence` for a final turn that ends on a question outside a code fence, or
lacks a report or evidence reference the turn input requires; it MUST deny at most
1 time per `turn_id` (the caller-held `state` records it) and MUST return `allow`
when `stop_hook_active` is true.

- **SC-009:** Given final turns with a trailing question outside code, a question
  inside a code fence, a missing required report, a missing required evidence
  reference, a complete turn, a second call for a denied `turn_id` and
  `stop_hook_active` true, when checked, then the first, third and fourth are denied
  with their reasons and the others are allowed.

**REQ-010 Deterministic skill admission (G5).** A new module
`harness_skill_admission` MUST admit at most 1 skill per request, and only when its
exact `fractions.Fraction` BM25 score clears the fixed floor, the minimum term match
and the fixed margin over the runner-up (0 when there is one skill); otherwise it
MUST abstain with a fixed reason. The constants are pinned with a synthetic corpus
whose SHA-256 is recorded; SC-010 is a regression pin, not a validation of accuracy.

- **SC-010:** Given the pinned corpus, when admission runs, then the recorded
  admitted and abstained counts are reproduced byte-identically, a near-tie
  abstains with `near-tie`, and a single matching skill is judged against a runner-up
  of 0.

**REQ-011 Context-threshold checkpoints (G6).** `harness_skill_admission` MUST also
provide `context_checkpoint`, which emits at most 1 checkpoint record
(`braid-harness-checkpoint/v0.1`) when observed context usage first reaches 90 % and
at most 1 when it first reaches 96 % in a session, and converts a checkpoint into an
`ExperienceStore` proposal of kind `inconclusive` that `ExperienceStore.add` stores as
`quarantined`; it MUST NOT produce an active entry.

- **SC-011:** Given usage sequences crossing, oscillating around and staying below
  the thresholds, when evaluated, then each threshold fires once, never below it,
  and the stored entry's state is `quarantined`.

**REQ-012 Agent-config security lint and hook drift (G7).** A new module
`harness_config_lint` MUST report broad permission allowlists, bypass-permission
settings, injection phrases and secret-like tokens in at most 256 caller-given files
of at most 1 MiB each (checked with `lstat` before reading at most 1 MiB + 1 bytes),
MUST refuse a symlink in any component (`symlink`) and a call over 256 files
(`too-many-files`), and MUST use only patterns without nested quantifiers. Its
`hook_fingerprint` over sorted (event, matcher, SHA-256 of command) triples MUST be
folded by the caller into the `toolSetSha256` identity, so that
`harness_lifecycle.check_drift` reports a changed hook as `stale-tool` with no change
to `harness_promotion.IDENTITY`.

- **SC-012:** Given synthetic trees with each finding class, a clean tree, a
  symlinked file, 257 files and a 1 MiB + 1 byte file, when linted, then each finding
  is reported by rule and line, the clean tree has none, the bound cases refuse, and
  a changed hook command changes the fingerprint and the folded `toolSetSha256`.

**REQ-013 Skill gate lint (G8).** A test MUST fail for any line of
`integrations/agent-braid/plugin/**/SKILL.md` or
`integrations/agent-braid/skills/*/SKILL.md` that instructs a write outside the
machine (push, pull request, comment, issue, publish, upload) without naming a gate
that asks the user first; a line that forbids or negates the action (never, do not,
no, not) is not an instruction. The shipped skills MUST pass with no exception list.

- **SC-013:** Given the shipped skills, a planted skill with an ungated publish line
  and a planted skill with "never upload", when the lint runs, then the shipped
  skills and the negated line pass and the ungated line fails.

**REQ-014 No activation.** Every record and result MUST carry
`executionAuthorization: false`. Each guard registered as a C6 hook entry goes
through the contract's adapter to the `{decision, note}` result `harness_hooks`
accepts, and `derive_admission` MUST keep C6 `blocked`. The change MUST NOT modify a
plugin hook, a host setting, the SPEC-065 component-hash inputs
(`harness_containment_macos.py`, `harness_lab.py`, `harness_host_claude.py`,
`harness_transport_claude.py`, `harness_quota.py`) or the MDRV-04 pinned files of
`harness_hosts_native.UNHASHED` (`harness_manifest.py`, `harness_context.py`,
`harness_observation.py`, `system_one.py`).

- **SC-014:** Given the full change, when the boundary test runs, then the 9 file
  hashes equal their values at the base commit and in `UNHASHED`, the plugin hook
  files are unchanged, C6 admission is `blocked`, and no record claims authorization.

**REQ-015 Offline and licensed.** The code MUST import only the Python standard
library and MUST NOT open a network connection or call a model. Ported logic MUST
keep its MIT notice, and a CC BY-SA source MUST NOT be used.

- **SC-015:** Given the change, when the import and license checks run, then only
  the standard library is imported and THIRD_PARTY.md names each MIT source with its
  commit.

**REQ-016 No secret retention.** Findings MUST record rule, path and line (G7) or
class and index (G2); a `secret-like` finding MUST record only its length, and other
findings MAY add a SHA-256 of the match. No finding MUST contain matched text. The
G2 scrubbed text, returned only on request, is the caller's own input and is outside
this rule.

- **SC-016:** Given inputs containing synthetic secret-like tokens, when findings are
  serialized, then neither the token bytes nor their SHA-256 appear in any output.

**REQ-017 Portfolio validation.** Each of the 8 guards and lints MUST have a
mutation control, an integration test MUST run U1–G8 together offline, and a
capability report MUST state what is implemented, what is not qualified or
activated, and the remaining gaps.

- **SC-017:** Given the merged candidate, when the integration test and mutation
  controls run, then each removed guard is detected and the report lists gaps
  explicitly.

## Non-functional requirements

Constraints: standard library only, offline, EUR 0 (REQ-015); bounds of 1 MiB (UTF-8
bytes) per text or configuration file, 256 files per lint call and 4,096 targets per
gate session (REQ-007, REQ-008, REQ-012). The bounds are provisional and listed in the
contract; under OD-3 (decided 2026-12-13) they hold until a reviewed change replaces
them. Observability: every result is one canonical JSON-serializable record with a
fixed `format` and reason code; no clock, host or model value is read.

## Security and privacy

The obligations are no secret retention (see REQ-016) and no host setting change
(see REQ-014). The lint of REQ-012 reads only the paths its caller gives and refuses
a symlink in any path component with `symlink`.

## Terminology

- Guard: a pure policy function over one input the contract defines. Allowed values
  of its decision: `allow`, `deny`.
- Finding: a lint or detector result. G7 fields: rule, path, line and, except for
  `secret-like`, an optional match SHA-256; `secret-like` records the match length.
  G2 fields: class, code point and code-point index.
- Hidden class: the class a G2 finding reports. Allowed values: `zero-width`,
  `bidi-control`, `tag`, `advisory`.
- Checkpoint: a `braid-harness-checkpoint/v0.1` record emitted at a context
  threshold. Allowed threshold values: `0.90`, `0.96`.
- Admission outcome: the result of G5. Allowed values: `admitted`, `abstained`.
- Component: a guard registered as a C6 hook entry through the contract's adapter;
  the new modules themselves are libraries, not inventory components.

Shared terms (candidate, admission, quarantine, promotion) follow `TERMINOLOGY.md`.


## Scientific boundaries and compatibility

Hypothesis H1 (G3 only): on the labelled synthetic event corpus the fact-forcing gate
denies every unsupported first mutation and allows every supported one. This is a
decision-accuracy check, not evidence that the gate improves agent outcomes; ECC's
reported quality gain is not relied on. A negative result is valid.

Compatibility: additive modules and fields. U1 changes a `harness_search` decision
for an all-failed round from `keep-base` to `inconclusive`; U2 changes the search
policy identity. Both are recorded as behaviour changes with a version bump of the
affected record format.

## Risks and assumptions

- Risk: REQ-002 changes how an earlier `keep-base` outcome of an all-failed round
  reads; earlier records stay as recorded and are not re-derived.
- Risk: REQ-012 pattern lints have false positives and false negatives; findings are
  advisory and an empty report is not evidence of safety.
- Risk: REQ-010 lexical admission abstains on paraphrased requests; abstention is the
  intended failure mode.
- Risk: REQ-006 path patterns can miss a protected file under an unusual name (edge
  case), and Bash writes outside the contract's forms are not detected; the lists
  are module constants confirmed under OD-5.
- Assumption: REQ-006 to REQ-009 define their own input shapes in the contract;
  `harness_hooks` models event names and bounds payloads (2,048 bytes, 8 keys), not
  host event shapes, and host behaviour is not observed.
- Assumption: REQ-005 keeps the existing Codex login reachable through `CODEX_HOME`;
  a host whose login lives under `HOME` only is not covered.

## Exit criteria

Verification is complete when T001 to T012 are closed with evidence, or a task is
left open with an explicit reason; when `python3 -m unittest
tests.test_harness_integrity tests.test_harness_skill_admission
tests.test_harness_config_lint tests.test_skill_gate_lint tests.test_harness_search
tests.test_harness_host_codex tests.test_harness_spec092_portfolio` and the `quick`
profile pass on the candidate;
and when the capability report is published. Nothing is activated.

## Open questions

Open questions: OD-1, OD-2, OD-3, OD-4 (decided 2026-12-13; answers quoted in
`evidence/t001-owner-review.md`) and OD-5 (decided the same day; addendum in that record).

- **OD-1 (owner):** approve the selected set U1–U4, G1–G8 and the deferred and
  skipped lists in research.md? Decided: approved as written.
- **OD-2 (owner):** accept the U1 behaviour change (all-failed round becomes
  `inconclusive`)? Decided: accepted.
- **OD-3 (owner):** accept the provisional bounds and the guard deny list in the
  contract? Decided: accepted as provisional.
- **OD-4 (owner):** propose the guards later for native qualification under
  SPEC-065, or keep them laboratory-only? Decided: laboratory-only for now.
- **OD-5 (owner):** after the adversarial and counterfactual review
  (`review/refinement-20261213.md`, S92-001 to S92-022), confirm the revised
  requirements and the protected-path, deny, hidden-class and fact lists now written
  in the contract, which OD-3 approved before they were enumerated? Decided:
  confirmed.

## Evidence and unresolved findings

Planned and obtained evidence are kept separately in `assurance.json` and
`evidence/`. Passing offline checks is not qualification, activation or utility.
