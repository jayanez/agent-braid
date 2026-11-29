# SPEC-090 T001 owner review (2026-11-29)

The owner reviewed this specification and ADR 0046 through AskUserQuestion prompts in
the orchestrator session of 2026-11-29. Each judgement question was put with its
evidence from `spec.md`, the trade-off, how to undo it and a recommendation; the
remaining decisions were accepted as a block after the owner asked for, and received,
a recommendation.

## Strategy approval

- **2026-11-28:** the owner approved the evaluation strategy of
  `specs/079-kind-choice-tool-fix/evidence/t008-diagnosis-and-strategy-review.md`:
  separate gate A (authoring) and gate B (invocation), architecture levers before
  text optimization for invocation, paired selection on the same prompts with a
  separate confirmation slice. Thompson Sampling evaluated and not adopted.

## Deviations from the approved plan

The owner approved all nine, each with the reason stated in `tasks.md` T001:

1. The development factorial estimates three of the seven v3→v4 differences and does
   not isolate the change; the plan's section 5 said it "explains" it.
2. Two noise pilots, one per gate, replace the single pilot, because within-prompt
   correlation differs by endpoint (0.41 to 0.81).
3. Five-case minibatches are called underpowered rather than admitting no test,
   because a one-sided exact sign test reaches 1/32.
4. Audit precision is stated as bias-removal RMSE plus an exact interval, not a ±
   figure.
5. The tripwire applies to SPEC-090 and SPEC-091 splits only, not every future
   Gate 0.
6. Gate 0 gains rollouts on the twin (T022).
7. `instrument` prompts are not substituted in the verdict; they count as 0/3 and
   reserve results are report-only, because substitution after seeing outcomes
   reshapes the split.
8. Simulations run first over the 0.41 to 0.81 correlation range and are re-run with
   the pilot's parameters (T019), because the pilot is itself a real run that needs
   the simulation record.
9. The replacement test moved to a separate confirmation slice on majority pass with
   Holm, so no elimination result enters the test and selection certifies the gate A
   estimand.

### Process deviations (2026-11-29)

Approved with the wave plan of 2026-11-29 and recorded here:

- **Concurrency and merges.** `tasks.md` says one PR per task with owner approval of
  each merge, and that "parallelizable" does not authorize concurrent agents. The
  owner authorized up to three concurrent nested tracks, each in its own worktree,
  one PR per task; the orchestrator reviews each PR independently and merges on
  green. No two tracks write the same file. Every freeze review and every
  rollout-spending run still needs the owner's own yes (REQ-045).
- **Start before T001.** The zero-quota tasks that depend on no OD (T002 to T009,
  T014) were authorized to start before this record was signed. No rollout was
  spent.

## Decisions

"Recommended" means the option recommended in `spec.md`. "Revisit after pilot" means
the value is recorded now for implementation and sizing, and is re-read with the
T020/T019 data before the T016 freeze; any change is a new dated record.

| OD | Decision | How decided |
| --- | --- | --- |
| OD-1 | α = 0.05, one-sided, for each gate component (87/100 passes at n = 100). | Owner, judgement question; recommended |
| OD-2 | Option (a): τ = 0.04, inside [U(0), U(1)) = [0.0295, 0.0466) at α 0.05, n = 100, so one 0/3 prompt fails the gate. T005 confirms. | Owner, judgement question; recommended |
| OD-3 | δ = 0.02, Δ = δ + 0.10, ε = δ. Revisit after pilot. | Block; recommended |
| OD-4 | 80 % power; one five-hour quota window as the cap; the choice among (i) smaller pool, (ii) larger Δ, (iii) no selection is made when the sizes are known. Revisit after pilot. | Block; recommended |
| OD-5 | Audit set of 128 items. | Block; recommended |
| OD-6 | Keep `parallel` = 1 for gates; revisit for development runs after A/A anchors. | Block; recommended |
| OD-7 | At most 10 candidates per selection; at most 3 challengers admitted to confirmation. | Block; recommended |
| OD-8 | Reserve of 5 prompts, replacement cap 3. | Block; recommended |
| OD-9 | Tripwire twin 20 × 1, margin 0.10. | Block; recommended |
| OD-10 | A new BL milestone for Lightning evaluation, shared with SPEC-091 OD-15; tracking moves after it exists. | Block; recommended |
| OD-11 | Prior choice synchronized successive halving with confirmation test (a); final choice from T006's simulation. Revisit after T006. | Block; recommended |
| OD-12 | Fixed sample. | Block; recommended |
| OD-13 | Split of 100 prompts; class plan written in T016. | Block; recommended |
| OD-14 | Noise pilot of 20 prompts × 3 repetitions × 3 runs (180 rollouts). | Block; recommended |
| OD-15 | Clustering tolerance 0.01; fallback (b), design-effect-adjusted exact bound; (a) only with at least 10 classes. Revisit after T004/T005. | Block; recommended |
| OD-16 | Family-wise α 0.05 with Holm for selection. | Block; recommended |
| OD-17 | Option (a) now: the build shipped at freeze time; (b) when SPEC-091 proposes a build. | Block; recommended |
| OD-18 | Option (a): an outcome-blind validity review (reviewer: the owner, chosen at T001) of every split and reserve prompt before the T016 freeze. | Owner, judgement question; recommended |
| OD-19 | The exact paired A/A bound excludes zero at the OD-1 α; action: hold and re-baseline. Revisit after pilot. | Block; recommended |
| OD-20 | A/A anchors of 10 development prompts × 1 × 2 runs per session. | Block; recommended |
| OD-21 | Option (a): the shipped build and one variant, the canonical `SKILL.md` with its first example removed. The variant is a laboratory build; the frozen canonical file is not edited. | Owner, judgement question; recommended |

No OD is deferred.

## Status

ADR 0046 stays Proposed: the owner approved this specification for implementation and did not
accept or reject the ADR at this review.

T001 is complete. This record approves the specification for implementation; it is
not acceptance of the implementation, not authorization of any rollout, and not
support for any hypothesis. Each run (T020, T022, T017) still needs its freeze on a
`develop` commit and a dated owner-yes line in `evidence/owner-yes.md`.
