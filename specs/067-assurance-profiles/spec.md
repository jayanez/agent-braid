# SPEC-067: Braid Harness assurance profiles

**Track:** HAR (parallel to the native chain; no dependency on SPEC-065)

**Status:** engineering specification approved by the owner on 2026-11-22
(`assurance.json`: stage `validated`, `human_review` approved; review record
[owner-review-2b48a5d6.json](reviews/owner-review-2b48a5d6.json)). T001 to T011
are done (process-logic evidence in `evidence/t002.json` to `evidence/t009.json`
and `evidence/t011.json`; unit tests; T010 is ADR 0036); T012 and T013 are open
as accepted limits of that approval. ADR 0036 is accepted (2026-11-02). No
standing authorization is issued, no profile is adopted and no review-quality or
utility claim is made; the approval grants no tool, merge, release or approval
and `executionAuthorization` stays false. The founder decided Q1 to Q6 on
2026-11-02 (see Clarifications and the
[founder record](evidence/founder-decisions-20261102.json), T001); the decisions
authorize no standing authorization, merge or release.

**Status line 2026-12-29:** T012 and T013 are done since 2026-12-13, each with its own evidence
([t012.json](evidence/t012.json), [t013.json](evidence/t013.json), #1953). The five places that call them open are the text
of the approval of 2026-11-22, and each has a short note now. That approval is bound to commit `2b48a5d6` and does not cover the code of T012 and T013.
No requirement, limit or evidence changes.

## Purpose and scope

The robustness practices of agentic development in this repository are not
recorded as checkable artifacts: three pre-PR reviews (code review, quality,
simplification), clean-clone `quick`/`pr` validation, green CI, serial
squash-merge by an orchestrator, a standing auto-merge authorization with
conditions, releases only with owner approval, and no AI attribution live in
owner memory, session briefs and the user's global instructions. Only `quick`,
`pr` and `sensitive` validation are documented in
[VALIDATION_PROFILES.md](../../docs/development/VALIDATION_PROFILES.md). This
specification turns these practices into **operator-owned, configurable
assurance profiles** across the agentic software lifecycle, with explicit
human-in-the-loop (HITL) modes. It is engineering, not a research protocol,
except for the evaluation hypothesis H1, which may fail.

A profile assigns each lifecycle **checkpoint** an HITL mode (and, for the
pre-PR review checkpoint, a review depth), compiles to an **advisory** artifact
that generates track briefs and a "Pre-PR review" block for the PR body, and
requires each gate to emit a **receipt**. The profile never executes, merges,
releases or approves anything.

"Review depth" is unrelated to the "assurance level" of
[TERMINOLOGY.md](../../TERMINOLOGY.md) and
[ASSURANCE_LEVELS.md](../../docs/architecture/ASSURANCE_LEVELS.md) (compatibility
classes under Article 13); this specification does not use or modify them.

Exclusions:

- Any executing enforcement: the compiled profile is advisory
  (`executionAuthorization: false`). Hook or guard enforcement belongs to
  [SPEC-058](../058-claude-orchestration-guard/spec.md) and is not extended here.
- Changing `scripts/validate_change.py`, CI, branch protection, merge settings,
  release tooling or the PR template. Integration points are proposals in
  [plan.md](plan.md#proposed-shared-file-changes).
- Native execution of any host, the SPEC-049 evaluation run itself, and any
  automatic promotion (SPEC-050 T009 stays disabled by default).
- Code, ADRs, tracking files, `docs/STATUS.md`, `ROADMAP.md` and
  `SPEC_MILESTONE_INDEX.md` in this specification change.

## Authorities

Constitution clause zero and Articles 0, 4, 5, 12, 13, 14, 15, 19, 20 and 24;
[GOVERNANCE.md](../../GOVERNANCE.md);
[claim discipline](../../docs/theory/CLAIM_DISCIPLINE.md);
[validation profiles](../../docs/development/VALIDATION_PROFILES.md).
Precedents (followed or reused; each states below which):
[SPEC-058](../058-claude-orchestration-guard/spec.md) REQ-006 (scope precedence
conversation over repository over user, floors, refusal and recording of
lowering; draft, implemented for settings by `ownership.resolve_settings`
under [SPEC-057](../057-claude-orchestration-advisory/spec.md));
[SPEC-049](../049-harness-evaluation-learning/spec.md) (REQ-006 human promotion
and the begin/commit/rollback journal pattern of `harness_promotion`; REQ-007
disabled automatic promotion);
[SPEC-050](../050-braid-harness-adaptation/tasks.md) T002, T006, T009, T011;
`scripts/validate_change.py` (`classify()` and the `quick`/`pr`/`sensitive`
profiles, ADR 0011 risk-based validation gates); `agent_braid/harness_quota.py`
(plan-usage readings, a cost proxy).

## Vocabulary

- **Checkpoint**: a lifecycle point where a gate runs (closed catalog, REQ-001).
- **Review depth** `R0`..`R4`: how many reviews the `pre-pr-review` gate
  requires (REQ-005). Other checkpoints carry a mode only in v0.1 (Q6).
- **HITL mode** (ordered): `autonomous` < `notify` < `standing-authorization` <
  `approve-each` < `human-only` (REQ-002). "Raise" means moving up this order.
- **Floor**: a depth or mode a lower-precedence source cannot reduce (REQ-003).
- **Receipt**: the record a gate emits (REQ-007).

## Requirements and acceptance scenarios

Each requirement has one acceptance scenario; procedures are in
[validation-plan.md](validation-plan.md) and the trace is in
[assurance.json](assurance.json). Normative shapes are in
[contracts/assurance-profile.md](contracts/assurance-profile.md).

**REQ-001 Closed checkpoint catalog.** The profile schema defines a closed,
versioned catalog of checkpoints, each with an HITL mode; `pre-pr-review` also
has a review depth: `intake-spec`; `clarification` (founder decisions);
`plan-tasks`; `track-dispatch` (ownership declaration, isolation, model/effort);
`implementation` (TDD, focused tests); `pre-commit` (`quick`); `pre-pr-review`;
`pr-open`; `ci`; `merge`; `release`; `post-merge` (tracking sync, issue close,
memory, archiving); `grant`; `harness-self-change` (lesson/profile promotion);
`auto-promotion`; `native-effect`. An unknown or missing checkpoint, a depth on
any other checkpoint, or a depth or mode outside its allowed set is refused with
a fixed reason and no partial view.
- **SC-001** Given a profile covering every checkpoint, when compiled, then the
  view lists each checkpoint with mode, depth (for `pre-pr-review`) and source;
  and given an unknown or missing checkpoint, a depth on another checkpoint, an
  unknown depth, or a mode not allowed for that checkpoint, when compiled, then
  it is refused with a fixed reason.

**REQ-002 HITL modes with recorded standing authorization.** Five modes with
fixed meaning: `autonomous` (agent proceeds, receipt only); `notify` (agent
proceeds and the operator is told); `standing-authorization` (agent acts under a
recorded human authorization); `approve-each` (a fresh human approval per
action); `human-only` (the agent prepares, a human acts). A standing
authorization record carries scope (checkpoint, repository, branch pattern),
conditions, expiry, issuer, and the **verbatim owner statement**. Only `merge` admits it (conditions: green CI, receipts present, no open review threads); the maximum horizon is 30 days with expiry per authorization; only the founder may issue, with the verbatim statement stored in a hashed JSON record (Q2, Q3, Q4, decided in the [founder record](evidence/founder-decisions-20261102.json)). An authorization that is missing, expired,
revoked, out of scope, issued by a non-permitted issuer, for a checkpoint that
does not admit the mode, without a verbatim statement, or whose conditions fail
resolves to `approve-each`, never to `autonomous`.
- **SC-002** Given a valid standing authorization, when a gate in scope runs
  within its conditions, then the receipt cites it; and given an authorization
  that is missing, expired, revoked, out of scope, from a non-permitted issuer,
  for a non-admitting checkpoint, without a verbatim statement, or with a
  failing condition, then the gate resolves to `approve-each` and the receipt
  records the fallback reason.

**REQ-003 Non-lowerable authority floors and precedence.** The checkpoints
`release`, `clarification`, `grant`, `native-effect` and `auto-promotion` are
`human-only` and no scope or source may lower them. The no-attribution rule (no
AI attribution in commits, PRs, work items or other published content) is a
profile invariant applying to every publishing checkpoint (`pr-open`, `merge`,
`release`, `post-merge`) that no source can disable. Scope precedence
(conversation over repository over user, the profile as lowest source) applies to
raising only: the conversation scope may only raise a depth or mode, lowering
anything requires an operator profile file, and a conversation request to lower
is refused with a recorded reason ([founder record](evidence/founder-decisions-20261102b.json), S1).
The refusal-and-recording of an attempted lowering follows the precedent of SPEC-058
REQ-006 / `ownership.resolve_settings`; the fixed per-checkpoint floors and the
two-dimensional (mode, depth) resolution are this specification's own. Scope
values are read from an operator-owned assurance settings source named by the
profile; the SPEC-057 settings schema is not extended.
- **SC-003** Given a lower-scope setting that would reduce a floor or disable the
  no-attribution invariant, when resolved, then the floor holds, the lowering is
  refused and recorded with its source; and given a profile that lists a floor
  checkpoint as anything other than `human-only`, then it is refused at compile
  time.

**REQ-004 Raise-only risk escalation.** A deterministic classifier over a diff
summary (changed paths, size, shared files) maps it to a risk class using
operator-owned rules. The default rules reuse the `sensitive` path
classification of `scripts/validate_change.py` (`classify()`, ADR 0011); sensitive paths raise `pre-pr-review` to `R3`, as does a diff over 400 changed lines or one touching a shared file (`docs/STATUS.md`, `ROADMAP.md`, `docs/development/SPEC_MILESTONE_INDEX.md`, `agent_braid/cli.py`, `agent_braid/ownership.py`, `docs/development/github-tracking.json`) (Q5, decided in the [founder record](evidence/founder-decisions-20261102.json)). It also reports whether the change is documentation-only. It can only
**raise** a checkpoint's depth or mode, never lower either. Equal input yields
equal output, with no network, clock or model call.
- **SC-004** Given a diff touching a sensitive path, when classified, then the
  pre-PR depth is raised to at least the rule's depth and the reason is
  recorded; given a diff matching no rule, then the configured depth is
  unchanged; given any rule whose result is below the configured depth or mode,
  then the configured value stands; given a documentation-only diff, then that
  class is reported; and the same diff yields byte-identical output twice.

**REQ-005 Pre-PR review ladder.** `R0` none; `R1` code review; `R2` R1 plus
quality review and simplification review; `R3` R2 plus adversarial/security
review; `R4` R3 plus an independent multi-agent review (at least two reviewer
agents distinct from the author and from each other, one receipt each). For
documentation-only changes the `R1` and `R2` reviews are accuracy, claim
discipline and concision; `R3` and `R4` are as for code. A gate is satisfied only
by receipts for every required review at its own depth or higher, bound to the
head commit.
- **SC-005** Given depth `R2`, when the gate evaluates receipts, then it passes
  only with receipts for code review, quality and simplification; and given a
  missing review, a receipt of lower depth than required, or a receipt bound to
  another head commit, then it fails with a fixed reason naming the unsatisfied
  review.

**REQ-006 Compiled advisory profile and generated artifacts.** The compiler
produces an immutable profile artifact with `executionAuthorization: false`,
its input hashes and a digest. From it, deterministic generators produce (a) a
track-brief section stating ownership, isolation, model/effort, required
reviews, depth and modes, and (b) a "Pre-PR review" block for the PR body
(listing required reviews with applied and rejected findings placeholders,
destined for the existing Evidence section; the PR template itself is
unchanged). The artifact grants nothing: no tool, merge, release or approval.
- **SC-006** Given the same profile and diff, when compiled and generated twice,
  then artifacts are byte-identical and `executionAuthorization` is false; and
  given an input that sets it true, or an artifact whose digest does not match
  its inputs, then compile or verification refuses.

**REQ-007 Checkable gate receipts.** Each gate emits a receipt: checkpoint,
depth and mode actually applied, source of each, base and head commit, reviews
run with findings applied and rejected (with reasons), commands with exit codes,
approvals or standing-authorization reference, risk class and the profile
digest. A receipt is canonical JSON with a content digest. The verifier checks
structure, digest, commit binding, profile binding and consistency with the
effective depth and mode. The digest detects inconsistent edits only: an author
who recomputes it is not detected, so receipts are stored in an operator-owned
location written by the orchestrator, not by the reviewed agent. A receipt is a
record of what was reported, not proof that a review was sound or happened as
described (claim discipline).
- **SC-007** Given a receipt for a commit, when verified, then it passes; and
  given an edit that does not recompute the digest, a wrong commit, a profile
  digest mismatch, a depth below the effective depth, or a command without an
  exit code, then verification refuses with a fixed reason.

**REQ-008 Operator-owned configuration; no self-modification.** Profiles,
standing authorizations, classifier rules and floors are read only from
operator-controlled locations, never from a model, tool call or file a guarded
agent can write. A model or agent cannot raise, lower or clear its own depth or
mode; an attempt is refused and recorded. Changing a profile is a human act
recorded in an assurance-profile journal that follows the begin/commit/rollback
pattern of SPEC-049 `harness_promotion` (versioned, reversible); that module
itself is not used or changed, because its decisions require an evaluation
candidate that an assurance profile does not have.
- **SC-008** Given a change request originating from an agent-writable path or an
  agent identity, when resolved, then it is refused and recorded and the
  effective profile is unchanged; and given a human change, then a new version
  is journaled and the previous remains restorable.

**REQ-009 Measurable evaluation without a utility claim.** Whether higher depths
reduce rework or regressions at acceptable cost is registered as a SPEC-049
hypothesis (H1, below) with outcome definitions fixed before observation, on both
axes (correctness and optimization), including full chain cost. No claim of
utility is made by this specification or by compiling a profile.
- **SC-009** Given the registration record, when inspected, then outcome
  definitions, comparison arms and stop rules are fixed before any data is
  observed, and a null or negative result is a valid outcome; and given a claim
  of benefit without that record, then it is refused by review.

**REQ-010 Compatibility and non-regression.** Existing `quick`, `pr` and
`sensitive` profiles, SPEC-057/058 settings, `harness_promotion`, SPEC-050
policies and the PR template keep their behavior. Introducing a profile changes
no default until the operator adopts it. With no profile the baseline is the
validation profiles documented today; the undocumented practices above remain
prose until Q1 defines default profiles.
- **SC-010** Given no assurance profile, when `validate_change` and the
  existing tests run, then results equal the pre-change results.

## Clarifications

Decided by the founder on 2026-11-02 and recorded verbatim (as the option label
chosen) in the [founder record](evidence/founder-decisions-20261102.json)
(T001). The decisions authorize no implementation, standing authorization,
merge or release; the REQ-003 floors stay human-only.

- **Q1 Default depth and mode per checkpoint, and the no-profile baseline.**
  Decided ("R2 código / R1 docs"): `pre-pr-review` is `R2` for code and `R1`
  for docs-only; `pre-commit` = `quick`; `ci` and `merge` require green. Ship
  profiles `lite`, `standard` and `strict` with `standard` as the default. The
  currently undocumented practice becomes the documented baseline.
- **Q2 Which checkpoints admit `standing-authorization`.** Decided ("Solo
  merge, 30 días"): `merge` only, with conditions green CI, receipts present and
  no open review threads. Never the REQ-003 floors: release, founder decisions,
  grants, native execution and auto-promotion are always human-only.
- **Q3 Expiry.** Decided (same answer): maximum horizon 30 days; expiry is per
  authorization.
- **Q4 Who may issue.** Decided ("Propuesta conservadora"): the founder only; the
  verbatim statement is stored in a hashed JSON record.
- **Q5 Risk classifier rules.** Decided (same answer): `validate_change`
  sensitive paths raise `pre-pr-review` to `R3`; a diff over 400 changed lines
  or touching a shared file (`docs/STATUS.md`, `ROADMAP.md`,
  `docs/development/SPEC_MILESTONE_INDEX.md`, `agent_braid/cli.py`,
  `agent_braid/ownership.py`, `docs/development/github-tracking.json`) raises to
  `R3`. Raise-only.
- **Q6 Depth beyond the review ladder.** Decided (same answer): in v0.1 depth
  applies only to `pre-pr-review`; other checkpoint families are deferred.

Further decisions of 2026-11-02, recorded in the additive
[founder record](evidence/founder-decisions-20261102b.json) (the first record is
unchanged):

- **S1 Conversation scope.** Decided ("Solo subir"): the conversation scope may
  only raise depth or mode; lowering anything requires an operator profile file,
  and a conversation lowering request is refused with a recorded reason.
- **P1 Presets.** Decided ("Aprobar propuesta"): the presets `lite`, `standard`
  and `strict` as implemented in `agent_braid/harness_assurance.py` (PRs #944
  and #948) are approved as proposed.
- **O1 to O3 H1 inputs.** Decided, see the H1 bullet below.

## Scientific boundaries and compatibility

- **H1 (evaluation hypothesis, may fail):** higher pre-PR depths reduce
  post-merge rework and regressions relative to lower depths at a total chain
  cost the operator accepts. Measured on both axes (correctness: rework and
  regression rate; optimization: cost and cycle time) through SPEC-049; arms,
  outcome definitions and stop rules are fixed before observation. A null,
  negative or inconclusive result is valid; no requirement needs H1 to be true.
  Inputs decided by the founder on 2026-11-02 (founder record 20261102b): **O1**
  comparisons only with at least 20 clusters per depth arm, and an improvement
  counts if R2 or higher reduces the rework or regression rate by at least 25
  percent relative to R1, otherwise the result is descriptive only; **O2** a
  higher depth is worth it only if it meets O1 and the cost per accepted change
  rises by at most 30 percent; **O3** the orchestrator proposes labels from
  linked fix and revert PRs and the founder confirms each one with each item
  explained, and depth is observational only (realized depth from receipts,
  never assigned).
- Receipts and a compiled profile describe recorded process, not review quality
  or code correctness (Articles 4, 13, 14). Review agents can be wrong and are
  correlated; a higher depth is more review, not a guarantee.
- Risk classification is a heuristic over paths and size; it can miss risk, and
  it can only raise, so a miss leaves the configured depth, never lowers it.
- Compatibility: additive and advisory. No existing format changes; any schema
  change becomes a new version, never an in-place edit.

## Evidence and unresolved questions

Obtained evidence: unit-level records only (`evidence/t002.json` to `evidence/t009.json`, `evidence/t011.json`) and the Codex review triage (`evidence/review/`); no
review-quality, utility or adoption evidence for any scenario. Planned evidence per scenario is in
[assurance.json](assurance.json). Q1 to Q6, S1, P1 and O1 to O3 are decided (T001); the integration
points in the plan are proposals for the owners of shared files. Human review approved on 2026-11-22
with the limits listed in [Exit criteria](#exit-criteria) and [Open questions](#open-questions).

## Non-functional requirements

No latency, memory or cost threshold is stated in this specification, its plan or its contract; the only numeric thresholds are those below; the code limits are not copied here (owner decision in [owner-decisions-20261126.md](evidence/owner-decisions-20261126.md)). The constraints the sources state, each cited to the REQ that covers it:

- Determinism: the risk classifier gives equal output for equal input with no network, clock or model call (REQ-004); the compiled artifact, track brief and PR block are byte-identical for the same profile and diff (REQ-006). No gate logic uses the network, a clock or a model (plan.md, Technical context and scope).
- Receipts are canonical JSON with a content digest, stored in an operator-owned location written by the orchestrator (REQ-007).
- Profiles, authorizations, rules and floors are read only from operator-controlled locations (REQ-008).
- Thresholds that change behavior: a diff over 400 changed lines raises `pre-pr-review` to `R3` (REQ-004); a standing authorization has a maximum horizon of 30 days (REQ-002).
- Compatibility: with no profile, `validate_change` and existing tests give pre-change results (REQ-010).
- Runtime: Python 3.12+ standard library only (plan.md, Technical context and scope; no REQ covers it).

## Security and privacy

- AI attribution is never added to commits, PRs, work items or other published content, and no source can disable that rule (REQ-003).
- Floor checkpoints stay `human-only`; no scope or source lowers them, and a conversation lowering request is refused and recorded (REQ-003).
- A standing authorization stores the verbatim owner statement in a hashed JSON record; only the founder issues it (REQ-002).
- Configuration is never read from a model, tool call or agent-writable file, and an agent cannot change its own depth or mode (REQ-008).
- The receipt digest detects inconsistent edits only; an author who recomputes it is not detected, which is why the store is operator-owned (REQ-007).
- Track-brief free-text fields are not yet restricted to an identifier charset (T012, open; accepted limit A in the owner review). Note of 2026-12-29: restricted since 2026-12-13 (T012 done).
- No credential or personal-data obligation beyond the above is stated in the sources.

## Terminology

Shared terms follow the root [TERMINOLOGY.md](../../TERMINOLOGY.md). "Review depth" is unrelated to "assurance level" (see Purpose and scope). Terms are defined in [Vocabulary](#vocabulary); the enumerations are:

- Review depth: `R0`, `R1`, `R2`, `R3`, `R4` (REQ-005); a depth applies only to `pre-pr-review` (REQ-001).
- HITL mode, ordered: `autonomous`, `notify`, `standing-authorization`, `approve-each`, `human-only` (REQ-002).
- Checkpoints: the closed catalog of REQ-001.
- Floor checkpoints: `release`, `clarification`, `grant`, `native-effect`, `auto-promotion` (REQ-003).
- Compiled artifact: `executionAuthorization` is `false` (REQ-006).
- Profile presets: `lite`, `standard`, `strict` (Clarifications, Q1 and P1).
- Assurance `stage`: `draft` or `validated`; `human_review`: `pending`, `changes-requested` or `approved` ([SPEC_KIT.md](../../docs/development/SPEC_KIT.md)).

## Risks and assumptions

- Risk: a receipt is read as proof that a review was sound or happened (REQ-007; accepted limit C).
- Risk: review agents are fallible and correlated, so a higher depth is more review, not a guarantee (REQ-005; Scientific boundaries).
- Risk: path and size classification misses semantic risk; it can only raise (REQ-004).
- Risk: track-brief free text carries sensitive or `@` text (REQ-006, T012). Note of 2026-12-29: `@` is refused since 2026-12-13; a character set cannot recognise a short secret.
- Risk: a profile journal over its byte cap becomes unreadable (REQ-008, T013). Note of 2026-12-29: refused at save since 2026-12-13 (T013 done).
- Risk: profiles that derive the same reasons can share a classification (REQ-004; accepted limit D).
- Risk: H1 has no data, so no utility claim is supportable (REQ-009).
- Assumption: single-operator repository; without a profile the baseline is the documented `quick`, `pr` and `sensitive` profiles (`assurance.json` assumptions; REQ-010).
- Assumption: the SPEC-058 REQ-006 and `ownership.resolve_settings` precedent holds for scope precedence (REQ-003).

## Exit criteria

Verification of this specification is complete when:

- Each scenario SC-001 to SC-010 is traced to a test or review in [validation-plan.md](validation-plan.md) and [assurance.json](assurance.json); the obtained process-logic evidence is `evidence/t002.json` to `evidence/t009.json` and `evidence/t011.json` (all exist).
- The Codex review triage `evidence/review/codex-t011-20261116.json` and `evidence/review/codex-t011-20261121.json` exist; the owner review record [owner-review-2b48a5d6.json](reviews/owner-review-2b48a5d6.json) approves the specification with limits A to E.
- Open: T012 and T013 stay open with their own tests and evidence as planned in tasks.md; no evidence for them exists yet. Note of 2026-12-29: both are done, with evidence.
- `evidence/t009.json` is a registration of H1 only; no observation exists (REQ-009).

Passing tests do not show review quality or that higher depths help (tasks.md).

## Open questions

Open decisions are limited to what the sources record: T012 and T013 (accepted limits A and B in the owner review) and the proposed shared-file changes in [plan.md](plan.md#proposed-shared-file-changes), which belong to the owners of those files. No other unresolved question is recorded; Q1 to Q6, S1, P1 and O1 to O3 are decided (see [Clarifications](#clarifications) and [Evidence and unresolved questions](#evidence-and-unresolved-questions)). Note of 2026-12-29: T012 and T013 are done and no longer open.
