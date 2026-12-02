# ADR 0042: Local weight training for Braid Lightning (deferred)

- **Status:** Proposed — and deferred; deferral confirmed by the founder on 2026-11-08 ([founder decisions](../development/FOUNDER_DECISIONS_20261108.md), decision 3); reopened only by founder go/no-go after the trigger in Reopen criteria (amended 2026-12-02)
- **Date:** 2026-11-08
- **Deciders:** Juan Antonio Yáñez García (founder)
- **Constitutional articles:** 0, 13, 19, 23
- **Specification:** [SPEC-076](../../specs/076-lightning-local-grpo/spec.md) (milestone Deferred)

## Context

Agent Lightning v1.0 reports SWE-bench Verified 41.8% to 56.4% for a 9B open
model with GRPO, rollout-level advantage and rollout-level loss normalization.
Its reported setup used a self-hosted model that returns token IDs, CUDA GPUs, verl and
vLLM. ADR 0039 excludes weight training from BL.0–BL.5.

## Decision (proposed)

If the founder reopens it: weight training runs only on an open model whose
license permits it, on the hardware tier chosen under Reopen criteria, behind a token-ID proxy reachable only from the training host, through an optional
`lightning-gpu` extra installed in an isolated environment, with a single-host runner
and no Kubernetes. Trained weights never become a System One backend and confer
no execution authority. Hosted-model outputs are used for training only after a
recorded usage-terms review (SPEC-075).

## Reopen criteria

Amended on 2026-12-02 by founder decision (R2, taken up after the SPEC-091 OD-26
checkpoint, where the [owner decisions](../../specs/091-invocation-gate/evidence/t001-owner-decisions.md)
had deferred it). The founder's choices are recorded here.

**Trigger.** This ADR is reopened only when an open-model host becomes a supported
route, and then only by founder go/no-go. An open-model host is a *supported route*
when it is listed in the [SPEC-087](../../specs/087-host-registry/spec.md) host
registry **and** an accepted ADR or specification makes it a native integration
route that drives an open-weight model. A lab entry, a demo or a single working run
does not count.

**Conditions before the go/no-go**, once the trigger holds:

1. SPEC-075 delivered.
2. The SPEC-091 gate B result recorded, whatever it is (goal met, null or stalled).
3. A measured invocation baseline of the chosen open model in the gate B lab, with
   the same deterministic scorer.
4. Preregistered comparison arms with the same rollout budget (untrained, GEPA/APO,
   SFT/RFT, GRPO), with negatives, distractor tools and a regression suite.
5. A chosen hardware tier, replacing the earlier "local CUDA GPU" clause: a Mac MLX
   pilot or a single rented GPU, with an owner-approved euro spend cap.
6. A base model and license chosen; this ADR accepted.

## Consequences

Until reopened, no GPU dependency, proxy or training code exists in the repository.
