# SPEC-092: Harness integrity guards and upstream deltas

**Milestone:** HAR.4 — Harness evaluation platform.

**Status:** draft. The T001 owner review is recorded (2026-12-13,
[record](evidence/t001-owner-review.md)): OD-1 to OD-4 took the recommended options,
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
- Changing a SPEC-065 environment-hash input: `harness_containment_macos.py`,
  `harness_guidance_double.py`, `harness_quota.py`, `harness_transport_claude.py`
  (REQ-014).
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
  open decisions OD-1 to OD-4 are decided or deferred in a dated record and the spec
  is approved, amended or rejected.

**REQ-002 Proposer failure is not keep-base (U1).** In `harness_search`, a round in
which 0 nodes were scored and at least 1 slot failed at the transport limit MUST
decide `inconclusive` with reason `proposer-unavailable` and MUST NOT decide
`keep-base`. The round report MUST carry a `proposerFailed` count beside `unfilled`.

- **SC-002:** Given a search where every slot raises, one where some slots raise and
  one where proposals are empty, when each decides, then the first is `inconclusive`
  / `proposer-unavailable`, the second scores the filled slots and counts the
  failures, and the third is the only one of the three that decides `keep-base` /
  `no-valid-candidate`.

**REQ-003 Bounded retry feedback (U2).** A retry MUST receive in `SearchContext`
exactly 2 items about the previous attempt: its rejection reason from a fixed
vocabulary and the SHA-256 hashes of its validated in-surface changes. Raw proposer
text and off-surface paths MUST NOT reach the retry. The search policy identity MUST
change with this field.

- **SC-003:** Given a rejected attempt with in-surface and off-surface edits and free
  text, when the retry context is built, then it holds only the fixed reason and the
  in-surface hashes, and the policy hash differs from the previous version.

**REQ-004 Provenance refresh (U3).** The upstream source identity MUST record that
`6868817` was reviewed and MUST give each of the 18 upstream commits in
`1cfe254..6868817` one disposition: adopted, already covered or not applicable. The
adapted-module headers MUST cite the reviewed range.

- **SC-004:** Given the refreshed provenance, when the Spec Kit and provenance checks
  run, then every fix of `1cfe254..6868817` has a disposition and the checks pass.

**REQ-005 Per-attempt isolation environment (U4).** The Codex host adapter MUST bind
the 4 variables `TMPDIR`, `HOME`, `NPM_CONFIG_PREFIX` and `PYTHONUSERBASE` inside
the attempt directory, and MUST refuse an attempt whose environment shares any of
them with another attempt.

- **SC-005:** Given two attempts, when their environments are built, then the four
  variables point inside each attempt's own directory, are distinct, and an injected
  shared value refuses.

**REQ-006 Integrity guard policy (G1).** A pure function MUST return `deny` for a
modeled `PreToolUse` event that edits a protected path (lint, format and test
configuration, verifiers, evaluation corpora, regression baselines) or runs a
command on the fixed deny list (`--no-verify`, force push, `reset --hard`, broad
process kills), with 1 fixed reason code and 1 actionable alternative per denial, and
MUST return `allow` for every other modeled event.

- **SC-006:** Given a labelled synthetic event set, when the guard runs, then every
  protected-path edit and deny-list command is denied with its reason, every ordinary
  event is allowed, and removing any one rule makes a test fail.

**REQ-007 Hidden-Unicode detection (G2).** A pure function MUST report every
zero-width, bidi control and tag character in a text of at most 1 MiB, with its code
point class and offset, and MUST return a scrubbed candidate text and its SHA-256. It
MUST NOT write any file.

- **SC-007:** Given texts with each class, ordinary non-ASCII text and an empty text,
  when checked, then each hidden character is reported, ordinary text is clean, and
  the scrubbed text differs only at the reported offsets.

**REQ-008 Fact-forcing pre-mutation gate (G3).** A pure policy MUST deny the first
mutation of each target in a session (at most 4,096 targets) until the event carries
the required stated facts for the target's class, and MUST allow it afterwards. Its
value is not assumed: a trial registered by hash before it runs MUST measure its
decision accuracy on a labelled synthetic event corpus.

- **SC-008:** Given a session of synthetic events, when the gate runs, then the first
  mutation per target without facts is denied, a later one with facts is allowed,
  and the trial record reports accuracy with counts and limits.

**REQ-009 Stop-turn output-form check (G4).** A pure function MUST block a final turn
that ends on an unanswered chat question outside a code fence, or that lacks a
required report or evidence reference, at most 1 time per turn, and MUST NOT block
when `stop_hook_active` is true.

- **SC-009:** Given final turns with a trailing question outside code, a question
  inside a code fence, a complete report and `stop_hook_active` true, when checked,
  then only the first blocks, and the loop guard holds.

**REQ-010 Deterministic skill admission (G5).** `harness_context` MUST admit at most
1 skill per request, and only when its lexical score clears a fixed floor, a minimum
term match and a fixed margin over the runner-up; otherwise it MUST abstain. The
constants MUST be calibrated on a pinned synthetic corpus whose SHA-256 is recorded.

- **SC-010:** Given the pinned corpus, when admission runs, then the recorded
  precision and abstention counts are reproduced byte-identically, and a near-tie
  abstains.

**REQ-011 Context-threshold checkpoints (G6).** A pure function MUST emit at most 1
checkpoint when observed context usage first reaches 90 % and at most 1 when it first
reaches 96 % in a session, and MUST store each checkpoint as a quarantined
experience entry, never an active one.

- **SC-011:** Given usage sequences crossing, oscillating around and staying below
  the thresholds, when evaluated, then each threshold fires once, never below it, and
  the stored entry is quarantined.

**REQ-012 Agent-config security lint and hook drift (G7).** A read-only lint MUST
report broad permission allowlists, injection phrases and secret-like tokens in at
most 256 caller-given agent configuration files (CLAUDE.md, AGENTS.md, settings, MCP
and hook files) of at most 1 MiB each. A hook fingerprint over (event, matcher,
command hash) MUST let `harness_lifecycle.check_drift` report a changed hook wiring
as drift.

- **SC-012:** Given synthetic configuration trees with each finding class and a clean
  tree, when linted, then each finding is reported by rule id and location, the clean
  tree has none, and a changed hook command changes the fingerprint and is reported
  as drift.

**REQ-013 Skill gate lint (G8).** A test MUST fail for any plugin `SKILL.md` line
that instructs a write outside the machine (push, pull request, comment, issue,
publish, upload) without naming a gate that asks the user first.

- **SC-013:** Given the shipped skills and a planted skill with an ungated publish
  line, when the lint runs, then the shipped skills pass or each failure is reported,
  and the planted skill fails.

**REQ-014 No activation.** Every record and result MUST carry
`executionAuthorization: false`; every new component MUST stay `blocked`; the change
MUST NOT modify a plugin hook, a host setting or any of the 4 SPEC-065
environment-hash inputs.

- **SC-014:** Given the full change, when the boundary test runs, then the SPEC-065
  input hashes are unchanged, the plugin hook files are unchanged, admission is
  `blocked` for every new component, and no record claims authorization.

**REQ-015 Offline and licensed.** The code MUST import only the Python standard
library and MUST NOT open a network connection or call a model. Ported logic MUST
keep its MIT notice, and a CC BY-SA source MUST NOT be used.

- **SC-015:** Given the change, when the import and license checks run, then only
  the standard library is imported and THIRD_PARTY.md names each MIT source with its
  commit.

**REQ-016 No secret retention.** Guard and lint findings MUST record only rule id,
path, offset and a SHA-256 of the match, and MUST NOT contain the matched secret or
any matched text.

- **SC-016:** Given inputs containing synthetic secret-like tokens, when findings are
  serialized, then the token bytes appear in no output.

**REQ-017 Portfolio validation.** Each of the 8 guards and lints MUST have a
mutation control, an integration test MUST run U1–G8 together offline, and a
capability report MUST state what is implemented, what is not qualified or
activated, and the remaining gaps.

- **SC-017:** Given the merged candidate, when the integration test and mutation
  controls run, then each removed guard is detected and the report lists gaps
  explicitly.

## Non-functional requirements

Constraints: standard library only, offline, EUR 0 (REQ-015); bounds of 1 MiB of text
or configuration per input, 256 files per lint call and 4,096 targets per gate
session (REQ-007, REQ-008, REQ-012). The bounds are provisional and listed in the
contract; under OD-3 (decided 2026-12-13) they hold until a reviewed change replaces
them. Observability: every result is one canonical JSON-serializable record with a
fixed `format` and reason code; no clock, host or model value is read.

## Security and privacy

The obligations are no secret retention (see REQ-016) and no host setting change
(see REQ-014). The lint of REQ-012 reads only the paths its caller gives and refuses
a symlink with `symlink`.

## Terminology

- Guard: a pure policy function over one modeled hook event. Allowed values:
  `allow`, `deny`.
- Finding: a lint or detector result with the fields rule id, path, offset and match
  hash.
- Hidden class: the code point class a G2 finding reports. Allowed values:
  `zero-width`, `bidi-control`, `tag`.
- Checkpoint: a quarantined experience entry emitted at a context threshold. Allowed
  values: `0.90`, `0.96`.
- Admission outcome: the result of G5. Allowed values: `admitted`, `abstained`.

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
  case); the protected list is a module constant reviewed under OD-3.
- Assumption: REQ-006 to REQ-009 use the Claude hook event shapes already modeled in
  `harness_hooks`; host behaviour is not observed.

## Exit criteria

Verification is complete when T001 to T012 are closed with evidence, or a task is
left open with an explicit reason; when `python3 -m unittest
tests.test_harness_guards tests.test_harness_config_lint tests.test_skill_gate_lint
tests.test_harness_spec092_portfolio` and the `quick` profile pass on the candidate;
and when the capability report is published. Nothing is activated.

## Open questions

Open questions: OD-1, OD-2, OD-3, OD-4 (all decided 2026-12-13; answers quoted in
`evidence/t001-owner-review.md`).

- **OD-1 (owner):** approve the selected set U1–U4, G1–G8 and the deferred and
  skipped lists in research.md? Decided: approved as written.
- **OD-2 (owner):** accept the U1 behaviour change (all-failed round becomes
  `inconclusive`)? Decided: accepted.
- **OD-3 (owner):** accept the provisional bounds and the guard deny list in the
  contract? Decided: accepted as provisional.
- **OD-4 (owner):** propose the guards later for native qualification under
  SPEC-065, or keep them laboratory-only? Decided: laboratory-only for now.

## Evidence and unresolved findings

Planned and obtained evidence are kept separately in `assurance.json` and
`evidence/`. Passing offline checks is not qualification, activation or utility.
