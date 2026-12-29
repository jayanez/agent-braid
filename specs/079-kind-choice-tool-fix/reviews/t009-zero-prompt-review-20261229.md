<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# SPEC-079 T009: review of the 79 prompts at 0/3 (2026-12-29)

**Work of a model agent (Claude Opus 5.6).** It is not a human review, not an owner review and not independent
validation. Owner decision 6 of 2026-12-24
([record](../../../docs/development/plans/beta-owner-delegation-20261224.md)) allows a model to classify. The labels and
the consequences were committed before the prompts were read ([rule](t009-rule-20261229.md)).

One line per prompt: [t009-zero-prompts.json](t009-zero-prompts.json).

## Result

| Class | 0/3 prompts | `model` | `instrument` |
| --- | --- | --- | --- |
| disjoint-parallel | 17 | 17 | 0 |
| overlap-write | 15 | 15 | 0 |
| dependency-order | 15 | 13 | 2 (V4T-036, V4T-043) |
| read-only-shared | 10 | 10 | 0 |
| kind-choice-probe | 20 | 20 | 0 |
| analyze-tempting | 2 | 2 | 0 |
| **Total** | **79** | **77** | **2** |

**The run is invalidated**, as the protocol says for any `instrument` finding.

## The fault

V4T-036 and V4T-043 state the order with "Job A must be completed first." The sentence does not say before which
jobs. The next one, "It relies on the new content Job A writes into ...", means Job B but follows a sentence about Job A.
The case expects B after A, and C independent of both. A reader who takes the sentence as written orders C after A
too, and the scorer would reject that request. The other 13 dependency prompts say "It must not start until Job A has
finished" or "It has to wait for Job A" and do not have the fault.

The other reading, recorded so that the owner can choose it: the sentence stands inside the description of Job B, only
B uses the output of A, and most readers would order only B. On that reading both prompts are `model` and the gate is
missed. The agent chose `instrument` because the rule asks whether the text says which dependencies are meant.

## What the fault does not explain

The fault did not cause the published misses of these two prompts: in their 6 rollouts `analyze-work` was not called.
It does not turn the result into a better one either. With the preregistered analysis applied to the published counts:

| Case | Passing | Wilson 95 % | OD-1 |
| --- | --- | --- | --- |
| This review | 17/100 | 0.109 to 0.255 | `invalidated` |
| Both prompts labelled `model` | 17/100 | 0.109 to 0.255 | `misses` |
| Both prompts counted as passing | 19/100 | 0.125 to 0.278 | `misses` |
| Both prompts left out | 17/98 | 0.111 to 0.260 | `misses` |

These rows are a check of this review. They are not published figures and not a new score of v4.

## How it was done

- Each prompt was read against its expected request and pair verdicts.
- A script read the units, writes, reads and waits of the 79 prompts from the text alone and compared them, and the
  verdicts they give, with the expectation: no difference. It took "Job A must be completed first" as a wait of Job B, so
  it cannot see the fault above. That fault comes from reading. The script is not committed, so this check cannot be
  repeated from the record. The nearest committed check is `check()` in `scripts/spec079_build_v4.py`, run by
  `tests.test_spec079_set`: it builds each prompt and expectation again from the facts of the case and compares them;
  it does not read the text on its own.
- The published failure reasons were read: for 236 of the 237 rollouts, `analyze-work` was not called; in one rollout of
  V4T-008 the first request was `units` and was refused.

## Limits

- **The redacted transcripts are not in the repository**, and they were not looked for elsewhere. `model` means that no
  fault was found in the prompt. Why the host did not call the tool was not seen.
- None of the 100 prompts names Agent Braid, a tool or a skill. By the rule this is not a fault. Hypothesis, not
  a finding: the run may mostly have measured whether the host calls the tool without being asked. The cause is not
  isolated: seven things changed between v3 and v4, and the missing product name is one of them
  ([diagnosis](../evidence/t008-diagnosis-and-strategy-review.md)).
- Only the 0/3 prompts were classified. One reviewer, so there is no agreement figure.

## For the design of the SPEC-089 set

1. Every wait names both jobs ("Job B starts after Job A has finished"); no "first" without saying before what.
2. No pronoun whose nearest subject is another job.
3. Before the freeze, a reader without the expected answers writes down the units, effects and waits of each prompt,
   and a difference blocks the freeze. Gate 0 cannot find this fault, because it builds its requests from the facts and
   not from the text.
4. Decide before the freeze whether the prompts ask for the tool explicitly. v4 has no prompts that do, so it cannot
   show what that changes.
