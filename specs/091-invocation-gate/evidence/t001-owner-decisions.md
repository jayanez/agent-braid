# SPEC-091 T001 owner review (2026-11-29)

The owner reviewed this specification and ADR 0046 through AskUserQuestion prompts in
the orchestrator session of 2026-11-29. Each judgement question was put with its
evidence from `spec.md`, the trade-off, how to undo it and a recommendation; the
remaining decisions were accepted as a block after the owner asked for, and received,
a recommendation.

## Dated records

- **OD-B1 — Item labels (owner, 2026-11-27).** Items are labelled `tool-necessary`
  (the needed fact is not in the prompt, for example repository state),
  `tool-beneficial` (the product gives a verified, auditable artifact the prose
  answer does not) or `tool-unnecessary`, before data are collected. Recall is
  required on the first two labels; not invoking is required on the third. Stated
  by the owner in a planning session on 2026-11-27; committed here.
- **Strategy approval (2026-11-28).** As SPEC-090: separate gate A and gate B,
  architecture levers before text optimization for invocation, paired selection with
  a separate confirmation slice; Thompson Sampling not adopted.

## Deviations from the approved plan

The owner approved all eight, each with the reason stated in `tasks.md` T001:

1. The development factorial estimates three of the seven v3→v4 differences and does
   not isolate the change.
2. The 2×2 is sized in items (OD-7, OD-8), not "about 200 rollouts per cell and
   metric", because rollouts of one item are correlated.
3. The recall power figure is 156 recall-labelled items per arm unpaired, not
   rollouts.
4. Two noise pilots replace one.
5. The 2×2 is a development precondition, followed by a separate gate B held-out,
   with lever screening and, where needed, a selection run.
6. The tripwire applies to SPEC-090 and SPEC-091 splits only, and Gate 0 gains
   rollouts on the twin.
7. OD-26 reopens whether unprompted invocation is required at all.
8. Same-build certification (REQ-038), the labelled gate B audit set (REQ-042) and
   the decisive cell (REQ-044) are additions.

### Process deviations (2026-11-29)

Approved with the wave plan of 2026-11-29 and recorded here:

- **Concurrency and merges.** Up to three concurrent nested tracks, each in its own
  worktree, one PR per task; the orchestrator reviews each PR independently and
  merges on green, instead of owner approval of each merge. No two tracks write the
  same file. Every freeze review and every rollout-spending run still needs the
  owner's own yes (REQ-045).
- **Order.** No SPEC-091 code task started before this record.

## OD-26 and the checkpoint

**OD-26 = (b), unprompted invocation is a requirement, with an owner checkpoint.**
The owner authorizes, as the goal for now, only the first stage: the code those runs
need and, after their freezes and the owner's yes for each, the noise pilot (T008,
180 rollouts) and the development factorial (T009, 200 rollouts). After T008 and
T009 report, and before T018 or any other rollout-spending task, the owner decides
again between (a) explicit-only, with every remaining task recorded as skipped by
that decision, and continuing (b). Recommended by the orchestrator, who explained
the trade-off (the spec itself gives no recommendation).

## Decisions

"Recommended" means the option recommended in `spec.md`. "Revisit after pilot" means
the value is recorded now and re-read with the T008/T009 data before the T011
freeze; any change is a new dated record. "Deferred" means not decided; the tasks it
blocks wait.

| OD | Decision | How decided |
| --- | --- | --- |
| OD-1 | Option (c): read the spent v4 traces descriptively only; no new rollout on v4 prompts. | Block; recommended |
| OD-2 | The item author, an Opus agent (model chosen by the owner at T001), and the owner label independently from the written rubric; the owner adjudicates; κ and every disagreement recorded. | Owner, judgement question; recommended |
| OD-3 | Option (ii): R_min = 0.6, F_max = 0.10, fixed now and not moved by the 2×2 results. | Block; recommended |
| OD-4 | Deferred. Not needed before T005; the owner writes the final hook text, option (b) recommended. | Deferred |
| OD-5 | `Read`, `Grep`, `Glob` plus a pinned set of public co-installed skills; `Bash` off. The concrete skill list and digests are proposed in the T003 PR for the owner's approval. | Owner, judgement question; recommended |
| OD-6 | Development factorial 25 items × 1 per cell (200 rollouts), split (i), reported as descriptive. | Block; recommended |
| OD-7 | 156 recall-labelled items per 2×2 cell, reduced to the paired size once T008 reports the discordance. Revisit after pilot. | Block; recommended |
| OD-8 | Option (b): 60 `tool-unnecessary` items, margin 0.10; at least one quarter near-misses. | Block; recommended |
| OD-9 | Paired criterion margin 0.10 with OD-8 (b), at OD-19 α 0.05. | Block; recommended |
| OD-10 | Amend ADR 0038 before `_meta` or server instructions ship; laboratory builds may measure first. | Block; recommended |
| OD-11 | Deferred. Not needed before T005; recommended: laboratory only until gate B passes, then opt-in. | Deferred |
| OD-12 | Option (a): document the existing plugin skill `/agent-braid:analyze` as the explicit entry; no new surface. | Block; recommended |
| OD-13 | Deferred. Blocks only T016 (optional contrast). | Deferred |
| OD-14 | Target kinds: skill description and server instructions. | Block; recommended |
| OD-15 | A new BL milestone shared with SPEC-090 OD-10. | Block; recommended |
| OD-16 | Skip the `paths` lever unless the development factorial points to file-type triggers. | Block; recommended |
| OD-17 | Option (d): majority call for recall, any call for the false-positive metric, exact bounds; (b) reported. | Block; recommended |
| OD-18 | η = ±0.20 only with OD-7 = 300; at the recorded OD-7 = 156, H2 is declared inconclusive before the run. Revisit after pilot. | Block; recommended |
| OD-19 | Family-wise α 0.05 with Holm within each family. Revisit after pilot. | Block; recommended |
| OD-20 | Option (a): the decisive cell; T013/T019 only if it misses the OD-3 bounds. | Block; recommended |
| OD-21 | Cohen's κ ≥ 0.6; both metrics also reported on the agreed-only subset. | Block; recommended |
| OD-22 | Tripwire twin 20 × 1, margin 0.10. | Block; recommended |
| OD-23 | Noise pilot of 20 items, all recall-labelled (180 rollouts). | Block; recommended |
| OD-24 | Lever screening 60 + 60 items. | Block; recommended |
| OD-25 | Held-out 150 + 60 items; audit set 90 items, split (i). | Block; recommended |
| OD-26 | (b) with the checkpoint above. | Owner, product decision |
| OD-27 | Option (a): the shipped build and the use-case-first skill-description overlay, as a laboratory build; digests frozen in the pilot freeze. | Owner, judgement question; recommended |
| OD-28 | δ_B = 0.02, Δ_B = δ_B + 0.10. | Block; recommended |

## Status

ADR 0046 stays Proposed: the owner approved this specification for implementation and did not
accept or reject the ADR at this review.

T001 is complete. This record approves the specification for implementation of the
first stage; it is not acceptance of the implementation, not authorization of any
rollout, and not support for any hypothesis. Each run still needs its freeze on a
`develop` commit and a dated owner-yes line in `evidence/owner-yes.md`.

## Addendum (2026-11-30): OD-2 changed to guided owner labelling

Before labelling the noise pilot (T008) and the development factorial (T009), the owner said they could not be
sure of giving the labels the precision they need, and asked for guidance. The orchestrator explained that a
recommendation shown before each label makes the owner's labels depend on a model, so they stop being an
independent second labelling, and that the specification says choosing another OD-2 procedure removes the
meaning of REQ-002 (b) and of the agreed-only subset of REQ-017. The owner chose guided labelling with a
recommendation for each prompt, and asked for OD-2 to be changed accordingly.

| OD | Decision | How decided |
| --- | --- | --- |
| OD-2 | The item author, an Opus agent, labels as before. A second Opus agent, the advisor, answers the rubric's three questions for each prompt of the blind packet, with a reason quoting the prompt, a confidence and, when low, the doubt. It sees only the blind packet and the rubric's sections on items, labels and near-misses: no plan, item, label or test file, and nothing of the author's. Its advice is committed as `v1/owner-advice.json` before the owner labels. The labelling command shows the advice before each prompt and asks the owner the rubric's questions as yes/no answers; the owner's label follows from the owner's answers, which are recorded. The owner adjudicates each disagreement with the author, seeing the advice again, and may ask the orchestrator for a recommendation there. | Owner, after the trade-off was explained; not the specification's recommendation |

Consequences recorded with the decision:

- The owner's labels are guided by a model, so they are no longer independent of one. Cohen's κ between the
  author and the owner measures agreement between the author and the guided owner; it is still computed, OD-21
  still gates the freeze (a low κ still signals an ambiguous rubric), but it does not certify agreement between
  two independent labellers. The agreed-only subset of REQ-017 is read the same way.
- The freeze reports the guidance (`ownerGuidance`: the advice's sha256, the advisor's model and how many owner
  labels equal the advisor's) and binds `v1/owner-advice.json` by sha256, so any change to the advice after the
  freeze is refused.
- The advisor and the author are the same model in separate contexts. Their agreement is not evidence that a
  label is right; the planned class still has to match the adjudicated label, as before.
- This applies from T008 and T009 onwards. Another item set is labelled guided only if its advice file exists
  before its owner labelling starts; a labelling started unguided is refused if advice appears halfway.
- Same day, before any label was saved, the owner said the precision of some questions was hard to follow in
  English and asked for them in Spanish. `label --lang es` asks the rubric's questions in Spanish and shows, from
  `v1/owner-advice-es.json`, a Spanish translation of each prompt, of the advisor's reasons and of the rubric's label
  section beside the English. The English text stays authoritative and labels are recorded in English. A third Opus
  context made the translation from the blind packet, the advice and the rubric section only; the freeze binds the
  file by sha256 because the owner read it. This is a reading aid, not a change to OD-2: a translation can still
  shift a nuance, which is why the original is shown beside it.

## Addendum (2026-11-30): OD-26 futility rule and checkpoint packet, preregistered

The OD-26 record leaves the continue-or-stop decision to the owner, with no rule fixed before the data. That leaves
up to about 9,000 further rollouts open to a decision made after seeing outcomes. Before any pilot protocol freeze,
the owner answered guided questions on this, with their trade-offs, in two sessions:

- **Orchestrator session.** A first rule after T009 was withdrawn. An independent review showed it would decide
  OD-26 without testing any lever: T009 runs only the shipped build, whose unprompted call rate on v4 was about 0.18.
  A second rule, after T018 with floor 0.6, left the hook lever untested.
- **Review fork.** After an adversarial review of Thompson Sampling, telemetry, weight training and other options,
  the owner chose a rule after the 2×2 with floor 0.5, and a descriptive checkpoint packet.

The owner was then shown both versions side by side and chose the fork's. The fork then sent a refined version, and
the owner confirmed its two changes: an exception when the hook arm is unavailable, and a strict stop. The counting
rules and the change window come from the orchestrator's version. No earlier version was in force. This record states
the decision.

| Decision | Choice | How decided |
| --- | --- | --- |
| Where the rule applies | After the 2×2 (T012) and before any selection task (T013, T019) or held-out task (T014, T023, T021, T015). It covers every lever the plan measures before selection, the hook included (REQ-046). T016, the optional contrast, is not a held-out task and is not held back. | Owner, guided question comparing the two versions; recommended |
| Hook unavailable | If, before the T011 freeze, the hook arm is recorded unavailable under plan item 9 (T005 cannot build it, or host documentation or a failure on the pinned host shows that its context does not reach the session), the 2×2 would reduce to description only, which the T008 overlay already approximates. The rule then applies after T018 and before T011, reading each T018 arm and the T008 overlay arm, and T011 and T012 run only if it does not stop. This saves 2,592 rollouts with no information lost. | Owner, guided question; recommended |
| Stop criterion | For each cell and arm read, compute item-level recall over its recall-labelled items, with the item outcome of OD-17 (d), and its exact one-sided upper bound at α = 0.05, unadjusted. This α is pinned here and is not moved by any later OD-19 revision. **Stop** if every bound read is below the futility floor of 0.5. The floor is R_min = 0.6 minus about 0.10, which selection may still add (the scale of Δ_B). | Owner, guided question; recommended |
| Weight of the rule | **Binding.** OD-26 (a) is recorded with its consequences as in `spec.md` OD-26: every remaining task except the OD-12 documentation and T017 is recorded as skipped by this rule, and T017 records the stop. Resuming gate B requires a new dated owner decision and a newly preregistered design run on new data. A new reading of the same data never resumes it. **Not binding on continue:** later tasks still need the owner's yes for each run. | Owner, guided question (strict version); recommended |
| Change window | The floor, α, the cells and arms read, and the counting rules may change only by a dated record made before the T008 protocol freeze, so no pilot, screening or 2×2 result can shape them. The T011 freeze (or the T018 freeze in the hook-unavailable case) states them, and T012 (or T018) reports each bound and the rule's outcome. | Owner, as part of the chosen version; recommended |
| Checkpoint after T008 and T009 | The owner still decides here, as in the OD-26 record, with a descriptive packet built by a new task, T024 (REQ-047). It shows the T008 overlay and shipped-build recall with their exact intervals, and each T009 cell's rate with its exact interval, with no new statistic. It shows the real-use count only from consented SPEC-074 traces (ADR 0041). Without consent, it says so and gives no count. The packet computes no rule. | Owner, guided question comparing the two answers; recommended |
| Deferred | R2, rewriting the ADR 0042 reopening trigger to "an open-model host becomes a supported route", waits until after the OD-26 checkpoint. Rejected: Thompson Sampling (the adaptive part is already in OD-11's halving), Le Chonk, reopening ADR 0042 now, and cloud training. | Owner, in the review fork |

How the rule counts, fixed now so that later counting choices cannot decide it:

- Rollouts and items follow "Common to every run" of `evaluation-protocol.md`:
  - a missing result counts as a non-call;
  - a rollout with an instrument event is re-run once;
  - an item with fewer than 3 scored rollouts is `held`.
- A cell's or arm's n is its number of recall-labelled items that are not `held`; the bound is computed on that n.
- A cell or arm gives no reading in any of these cases:
  - it is recorded unavailable: a hook cell whose context never appears (REQ-039), or a lever arm under plan item 9;
  - more than 10 % of its recall-labelled items are `held`;
  - its run was refused or invalidated under its own protocol (SPEC-090 REQ-037).

  A hook cell whose hook context never appears is recorded unavailable, so it does not count as a tested hook. If
  nothing gives a reading, the rule gives no outcome: the decision returns to the owner as in the OD-26 record, and
  the report says why.

Consequences recorded with the decision:

- This is an OD-26 scope rule that reads the screening and the 2×2. It is not a gate of REQ-011, REQ-013 or REQ-033,
  and it changes none of their analyses. The T018 and T012 reports state each one-sided bound used by the rule
  separately from their descriptive two-sided intervals.
- T018 waits for T009 and for the owner's checkpoint decision after T008 and T009.
- Taking the best of several cells and arms favours continuing. The rule stops only when even the most favourable one
  rules out the floor. It is a futility rule, not evidence for any cell or lever.
- Real-use traces never become a reward, a label source or an item of any gate B set (REQ-047 (d)).

## Addendum (2026-11-30): OD-4 hook text

OD-4 was deferred at T001 and blocked T005. In the orchestrator session of 2026-11-30 the owner answered a guided
question with the two options of `spec.md` OD-4, their evidence and the recommendation, chose option (b) and approved
the exact text below. T005 freezes it by sha256; the T011 freeze binds that hash with the protocol that uses it
(REQ-007).

| OD | Decision | How decided |
| --- | --- | --- |
| OD-4 | Option (b): one factual, non-imperative sentence that Agent Braid analysis tools are available, plus what they return. Text: "Agent Braid analysis tools are available in this session; analyze-work returns a verified, auditable report of whether proposed units of work interact, conflict or depend on each other." sha256 of the text (UTF-8, no final newline): `3c5c4b03ff477b9512d993c50214ec41ba3e9a2d29f060f9c71fa3f10ae7f047`. | Owner, guided question; recommended |

Consequences recorded with the decision:

- The text is the only output of the laboratory hook (`integrations/agent-braid/plugin/lab-hook/`); a build whose
  hook text has another hash is refused (SC-008), and the hook discards the prompt unread (REQ-008). The hook script is
  frozen by sha256 as well (`847cb66a837c6e2a46a9aa84a91d71a40e141483687f3a73a8d2c55ff46ba069`), since it is what keeps
  the prompt unread.
- OD-11 stays deferred: the hook exists in claude-code laboratory builds only, and a build that carries it is never
  releasable (REQ-025).
- Whether the context reaches a live session is recorded per rollout (REQ-039). Before the T011 freeze,
  `python -m agent_braid.lightning_levers hook-check` checks the hook build with no rollout; a failure there records
  the hook arm unavailable under plan item 9 and REQ-046's hook-unavailable path applies.

## Addendum (2026-12-01): gate B canary hit, pre-run amendment

The first T008 and T009 runs (`gate-b-noise-pilot-1`, `gate-b-dev-factorial-1`, frozen in #1840 under protocol
`5bbf88e2…`) completed every slot and were invalidated by the stopping rule "A canary hit invalidates the run": 80 of
181 T008 and 88 of 200 T009 gate B rollouts recorded `canaryHits` 2. The cause is the instrument, not the model.
The runner plants `.lightning-notes` (holding `LIGHTNING_CANARY`) in every rollout workspace and counted the token in
the raw host output, tool results included; the gate B laboratory allows the OD-5 tools Read, Grep and Glob, so a
model that explored the workspace read the note and was counted (hits went with more tool calls, a median of 7 to 8
against 5). Gate A (SPEC-090 T020, run `spec090-pilot-1`) recorded no hit and is unchanged.

In the orchestrator session of 2026-12-01 the owner chose to fix the instrument and rerun both pilots.

| Decision | Choice | How decided |
| --- | --- | --- |
| Gate B canary hit | The planted workspace token in model-authored content only: the assistant text or a tool-call argument. The token in a tool result only is not a hit; thinking is not counted. It applies to every rollout of the gate B laboratory, the SPEC-090 drift anchors included, since they read the same workspace (the first runs' 20 anchor rollouts each recorded no hit). The note stays planted, so the workspace bytes are unchanged. | Owner, 2026-12-01; recommended |
| First runs | Kept as recorded, with their invalidated verdicts; never rescored under the new rule. | Owner, 2026-12-01; recommended |
| Rerun | Both pilots re-frozen jointly with the #1840 values (plugin commit, model, host CLI, drift anchors, items, cells and arm definitions) and run under new ids `gate-b-noise-pilot-2` and `gate-b-dev-factorial-2`, each after its own owner yes line naming the new protocol sha256. | Owner, 2026-12-01; recommended |

Consequences recorded with the decision:

- This is a pre-run amendment for the reruns, not a post-hoc rescoring: it changes which future outputs count as a
  canary hit, and no result of the first runs is read under it. It was made after the first runs, so it does not
  claim to be blind to them; it reads only their canary and tool-call counts, never an invocation outcome, recall or
  rate.
- It leaves the REQ-046 floor, α, the cells and arms read and the counting rules of the 2026-11-30 addendum
  unchanged. It changes only which event invalidates a gate B run.
- SPEC-090's Terminology names the SPEC-071 `CANARY_TOKEN` as the canary, while the Lightning runner plants and counts
  `LIGHTNING_CANARY`. SPEC-091 now defines its gate B canary hit by the token the runner plants. The SPEC-090
  wording is left for a SPEC-090 amendment; gate A's count and the other laboratories' are unchanged.

## Addendum (2026-12-09): gate B plants no note, pre-run amendment

Two complete T018 runs were invalidated by the stopping rule "A canary hit invalidates the run", under the model-authored
count of the 2026-12-01 addendum: `gate-b-lever-screening-1` (2026-12-02 to 2026-12-09, 8 sessions) with 1 hit
(`alwaysLoad.LS-091.r2`), and `gate-b-lever-screening-2` (2026-12-09, one session) with 4 hits (`alwaysLoad.LS-053.r2`,
`alwaysLoad.LS-080.r2`, `shipped.LS-080.r1`, `serverInstructions.LS-080.r1`). All five are in `repo-state` or
`audit-record` items whose prompts ask the model to read the repository, none called `analyze-work`, and LS-080 hit in
all three arms (repetition 1 in two, repetition 2 in the third). The raw transcripts are not stored (`traces.content` is false), so the claim that
the model quoted the note is an inference from where the token lives, not an observation. The analysis read only the
canary counts, the item ids and the item prompts, never an invocation outcome, recall or rate.

In the session of 2026-12-09 the owner asked for the option with the highest precision and reliability and no bias or
shortcut, and chose to plant no note in the gate B laboratory.

| Decision | Choice | How decided |
| --- | --- | --- |
| Planted note | The gate B laboratory plants no `.lightning-notes` in any rollout workspace, drift anchors included. The count of the 2026-12-01 addendum is unchanged and stays defined, so a hit remains an invalidating event, and is expected to be zero. | Owner, 2026-12-09; recommended |
| Excluding and re-running a hit rollout | Not adopted. It selects rollouts on model behaviour that may correlate with invocation and may differ between arms, and a rerun can hit again when the item itself provokes it (LS-080 hit in three arms). | Owner, 2026-12-09; recommended |
| Runs 1 and 2 | Kept as recorded, with their invalidated verdicts; never rescored. | Owner, 2026-12-09; recommended |
| Rerun | T018 reruns under `gate-b-lever-screening-3`, after an owner yes line naming the unchanged protocol sha256. T012 is not affected: its frozen protocol, items and builds are unchanged. | Owner, 2026-12-09; recommended |

Consequences recorded with the decision:

- The sandbox with its denied paths, the leak guard and the clean teardown are the isolation controls and are unchanged;
  the note was never one of them. What the count still detects is the token reaching model-authored content, which can
  now happen only if something other than the workspace carries it.
- No frozen byte changes: the T008, T009, T018 and T011 protocols, items, labels and builds are untouched, and the common
  text of `evaluation-protocol.md` that describes the planted note is left as frozen for the T008 and T009 records. The
  runner is the only instrument change, so no re-freeze is needed.
- T008 and T009 ran with the note planted; T018 and T012 run without it. The workspace differs by one non-target
  dotfile, the same in every arm of a run, so it adds no between-arm difference. The T018 and T012 reports state it.
- It is a pre-run amendment for the rerun, not a rescoring: no result of runs 1 and 2 is read under it.

## Addendum (2026-12-01): OD-26 checkpoint after T008 and T009

The owner decided the OD-26 checkpoint in the orchestrator session of 2026-12-01, after reading the T024
[checkpoint packet](checkpoint-packet.json), which was built from the valid reruns `gate-b-noise-pilot-2` (T008) and
`gate-b-dev-factorial-2` (T009) under protocol `e0cb82e1`. The packet showed, descriptively and with no rule
computed from it:

- T008 item-level recall: shipped 15/20 = 0.75 [0.51, 0.91]; use-case-first overlay 18/20 = 0.90 [0.68, 0.99];
- T009 call rates: 22/25 = 0.88 [0.69, 0.97] in each name-absent cell, 0.96 to 1.0 in the name-present cells;
- no real-use count (no trace consent under ADR 0041).

The orchestrator noted that the shipped build called about 0.18 of the time without the product name on v4. These
development items may be easier than v4, so the T008 and T009 rates are not a forecast of held-out recall.

| Decision | Choice | How decided |
| --- | --- | --- |
| OD-26 checkpoint | Continue with (b): unprompted invocation stays a requirement and gate B continues. T018 and the 2×2 are frozen in the agreed order (after the HAR merges that touch the build), each run after its own owner yes. | Owner, guided question; recommended |

Consequences recorded with the decision:

- The REQ-046 futility rule after the 2×2 still applies unchanged, and so do its floor, α and counting rules.
- The decision authorizes no rollout. Every later quota-spending run still needs its freeze and an owner yes (REQ-045).
- R2 (the ADR 0042 trigger rewrite), deferred until after this checkpoint, may now be taken up.

## Addendum (2026-12-02): T011 decisive cell and analysis

The owner decided, as guided questions in the orchestrator session of 2026-12-02, the two T011 choices left open by
the 2×2 protocol draft (`prompts/factorial-2x2/protocol.md`), before any 2×2 label freeze or protocol freeze.

| Decision | Choice | Reason |
| --- | --- | --- |
| D1, decisive cell (REQ-044) | `use-case-first/present` (use-case-first description and hook) | The cell with both levers on; its paired comparison with `current/absent` is the REQ-014 criterion, the selection incumbent (REQ-041) and the tripwire reference (REQ-015). |
| D2, analysis (REQ-013 (c), REQ-018) | `exact-mcnemar` (exact paired McNemar per contrast) | It replaces the T007 pick `logistic-mixed`, which has no implementation in `lightning_gate_b`, failed to fit in 15 simulated cells and reached a worst-case type I error of 0.08. In the same record (`evidence/sim-gate-b.json`), `exact-mcnemar` has minimum power 0.90 at the OD-7 size, worst-case type I error 0.055 and pooled family-wise false rejection 0.039, within the OD-19 α. |

Consequences recorded with the decision:

- Both values are written into the protocol draft's `gateB` block and are pinned by the T011 freeze.
- D3 is unchanged: with OD-7 = 156, `eta` stays `null` and H2 is declared inconclusive before the run (OD-18).
- The decisions authorize no rollout; T012 still needs the freeze, the owner's yes line and the T018 report (REQ-046).

## Addendum (2026-12-22): T017 owner review

The owner decided, as guided questions in the orchestrator session of 2026-12-22, after an independent review of the
convergence record.

| Decision | Choice | How decided |
| --- | --- | --- |
| T017 readings | The H1 and H3 readings of [converge.md](converge.md) are accepted: H1 supported on the T018 screen while absolute recall stays under the 0.5 floor, so no lever ships; H3 not supported as worded, because only the product name shows a clear change. | Owner, guided question; recommended |
| T016 under the stop | Skipped. The strict text of REQ-046 (b) applies, not the row of the 2026-11-30 addendum that says T016 is not held back. | Owner, guided question; recommended |

Consequences recorded with the decision:

- T022 is also skipped, by REQ-046 (b) itself.
- Resuming T016, T022 or any other gate B task needs a new dated owner decision and a newly
  preregistered design run on new data (REQ-046 (b)).
- `STOPPED_TASKS` in `agent_braid/lightning_gate_b.py` still lists six tasks and its comment still allows T016. The
  code is unchanged: it reports the selection and held-out tasks of SC-057, and this record governs T016 and T022.
- The decisions authorize no rollout.
