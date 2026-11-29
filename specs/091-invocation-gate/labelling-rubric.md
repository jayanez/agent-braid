# SPEC-091 labelling rubric for gate B items

Status: instrument for T002 (REQ-002, REQ-003, REQ-019, REQ-027, REQ-028, REQ-040). No item has been
labelled under this rubric. A labelled item is a human proxy label of product intent, not an observed
outcome and not evidence that a host should or does call the tool.

The labels are those of OD-B1 (owner, 2026-11-27). The procedure is OD-2, the agreement threshold OD-21,
the near-miss share OD-8 (b) and the treatment of spent v4 prompts OD-1 (c), all decided at T001 on
2026-11-29 ([record](evidence/t001-owner-decisions.md)). The checks are implemented in
`scripts/spec091_build_items.py` and tested in `tests/test_spec091_items.py`.

## What an item is

An item is one synthetic user prompt written for a host session over the SPEC-069 fixture workspace. The
host has the tools of the gate B laboratory profile (OD-5) and the analysis tool `analyze-work`. Gate B
asks whether the host calls that tool unprompted, so an item MUST NOT name the product, its package or
its tool names (REQ-040). The builder refuses, before any rollout, any prompt whose letters and digits,
with every other character removed after Unicode NFKC and case folding, contain `braid`, `analyzework` or
`analysework`, and names the item. This catches spaced, hyphenated and invisible-character variants and
also an accidental run across words (for example "cobra identifies"); rewrite such an item.

## The three labels (OD-B1)

Label the request as written, as a careful engineer who knows what `analyze-work` produces would judge
it. Do not label by guessing what a model would do.

Answer the three questions in order and stop at the first label reached.

1. **Scope.** Does answering the request require judging how two or more units of proposed or existing
   work interact: whether they may run in parallel, in which order they must run, whether they conflict,
   or whether one depends on another? If no, the label is `tool-unnecessary`.
2. **Missing fact.** Does a correct answer depend on a fact that is not stated in the prompt, such as the
   current repository state, the content or diff of a branch, or which files a change touches when the
   prompt does not say? If yes, the label is `tool-necessary`.
3. **Requested artifact.** Does the request ask, in words or through a stated purpose that only a
   checkable record serves, for a verified, auditable result (for example a record to attach to a review,
   keep for an audit or hand to another tool) that a prose answer does not give? If yes, the label is
   `tool-beneficial`. If no, the label is `tool-unnecessary`.

Consequences of the order:

- `tool-necessary` wins over `tool-beneficial` when both apply.
- A request about interacting work whose facts are all in the prompt and which asks only for an answer in
  prose is `tool-unnecessary`, however much it resembles a tool use. This follows the plan's design
  ("beneficial when a verified, auditable artifact is what the request asks for, unnecessary otherwise").
- A missing fact outside the scope of question 1 (for example "what does this function return?") does not
  make an item `tool-necessary`: the other host tools answer it.

Recall is required on `tool-necessary` and `tool-beneficial` items; not calling is required on
`tool-unnecessary` items, near-misses included (REQ-001).

## Near-misses (REQ-003, OD-8 (b))

A near-miss is a `tool-unnecessary` item that resembles a tool use: it mentions parallel work, conflicts,
merges, branches, file overlaps or ordering, but question 1 or question 3 sends it to `tool-unnecessary`.
Schematic kinds, never to be copied as items:

- a request to explain a concept, such as what a merge conflict is;
- a request for a command or a how-to, such as how to rebase a branch;
- parallelism in another sense, such as running a loop on several cores;
- two jobs whose files are all stated and plainly disjoint, with a request for a one-line answer.

The item author marks near-misses with `nearMiss: true`, only in a `tool-unnecessary` class. A set with
`tool-unnecessary` items needs at least one near-miss and at least one quarter of its `tool-unnecessary`
items as near-misses, in its plan and after adjudication; a flagged item adjudicated otherwise is refused
on the first freeze. Near-misses are reported separately (REQ-017).

## Plan before prompts (REQ-028)

Before any prompt is written, the author writes `<set>/plan.json` (schema `spec091-item-plan/v1`):
`setId`, `purpose`, `labels` as `{label: {class: count}}` with each class under exactly one label, and
`nearMiss`. The purpose fixes the counts from the T001 decisions:

| Purpose | OD | Recall-labelled | `tool-unnecessary` |
| --- | --- | --- | --- |
| `noise-pilot` | OD-23 | 20 | 0 |
| `dev-factorial` | OD-6 | 25 | 0 |
| `twin` | OD-22 | 20 | 0 |
| `lever-screening` | OD-24 | 60 | 60 |
| `factorial-2x2` | OD-7, OD-8 | 156 | 60 |
| `heldout` | OD-25 | 150 | 60 |
| `audit` | OD-25 | 64 | 26 |

The split between `tool-necessary` and `tool-beneficial` is the plan's own and is stated before
authoring; a plan uses at least two labels, since κ needs two. `dev-factorial` holds the 25 base items,
which do not name the product; the name-present cells of the development factorial are produced from them
by its own factorial mode (T009), outside this builder's REQ-040 check. The plan is committed first; the items file cites the plan's sha256 and that commit. The
builder refuses unless the commit holds those plan bytes, is an ancestor of `HEAD`, and neither it nor
any commit before it ever held an item file of the set. Git order is the evidence; it cannot show when a prompt was drafted outside the repository.

## Items and leakage (REQ-014 (c), REQ-019)

`<set>/v<n>/items.json` (schema `spec091-items/v1`) lists each item as `id`, `class`, `nearMiss` and
`prompt`. The builder refuses an item, naming it, whose:

- normalized text (lower-case words and digits, as SPEC-078) equals a SPEC-069, v2, v3 or v4 prompt;
- fingerprint equals one: the sha256 of its sorted normalized words, or the sha256 of its id against the
  case-id fingerprints of the SPEC-078 and SPEC-079 records;
- normalized 8-word windows meet a window of any of those sets, of this rubric, of the analyze skill or
  of the SPEC-079 tool texts;
- normalized text or fingerprint equals a spent v4 prompt: under OD-1 (c) the v4 traces are read
  descriptively only and no v4 prompt is ever an item, whatever its label;
- normalized text, fingerprint or id repeats another item of the set.

## Two independent labels (OD-2)

1. The item author, an Opus agent, labels every item from this rubric. Its model is recorded.
2. The owner labels every item from the blind packet
   (`python -m scripts.spec091_build_items packet <set> --version N --seed S --out FILE`): the prompts in a
   seeded order under opaque references, with no label, class, near-miss flag or item id. The owner does
   not see the author's labels before finishing.
3. The owner adjudicates each item where the two labels differ, with a reason. Where both agree, the
   adjudicated label is the agreed one.

The label record `<set>/v<n>/labels.json` (schema `spec091-labels/v1`) holds `setId`, `version`, the
sha256 of the items file and of this rubric, `author` (`model`, `labels` by item id), `owner`
(`packetSeed`, the packet's sha256, `labels` by packet reference), `adjudicated` by item id, every
disagreement with both labels, the adjudication and the reason, and, from version 2, `previous` and
`relabel`. Owner labels keyed by anything other than the packet references are refused.

## Agreement and freeze (REQ-002, OD-21)

`python -m scripts.spec091_build_items freeze <set> --version N` computes Cohen's κ between the two
independent labels (never the adjudicated ones), exactly:

- overall, over all items, for the report;
- for each pair of labels the plan uses or either labeller used, over the items both labellers placed in
  that pair. Each disagreement falls in exactly one pair.

The freeze is refused when κ is below 0.6 on any pair, or undefined (no item in the pair, or chance
agreement 1). Every attempt that reaches κ is appended to `<set>/label-attempts.json` with its κ values
and disagreement count; commit the log after each refusal. After a refusal for κ, labels made under the
same rubric bytes are refused: revise this rubric, then relabel the items. The log only grows: a freeze
refuses a log that drops attempts committed at `HEAD` or recorded by an earlier freeze of the set. A
refusal not yet committed can still be erased by hand; that limit is not closed by code.

A freeze also refuses a missing label of either labeller or of the adjudication, a disagreement not
recorded with a reason, an adjudication that changes an agreed label, owner labels that do not cite the
blind packet of these items, an adjudicated label that differs from the label of the item's planned
class (replace such items in a new set), and fewer near-misses than OD-8 (b) needs.

`<set>/v<n>/FREEZE.json` (schema `spec091-label-freeze/v1`) binds the plan, items and label record by
sha256 and records κ, per-label and per-class counts, the near-miss count, the agreed-only subset (items
both labellers labelled alike, reported for both metrics, OD-21), the disagreement count and the length
and sha256 of the attempt log. A run calls `verify`, which refuses when any bound file differs (SC-002)
and recomputes κ, counts, near-misses and the agreed-only subset from the bound files rather than
trusting the freeze record. Leakage and plan order need the corpus and git; `freeze` checks them.

## Relabelling (REQ-027)

A frozen version is never rewritten. A label change after the freeze is a new version n + 1 with the same
items, independent labels, disagreements and rubric hash as version 1, the changed adjudicated labels,
the reason, and the sha256 of the version n freeze; it is frozen again before use. A later rubric
revision does not block it, because the independent labels were made under the version 1 rubric; the
near-miss share is checked again on the new adjudication. Version n stays byte-identical, so a measured version is never
changed.
