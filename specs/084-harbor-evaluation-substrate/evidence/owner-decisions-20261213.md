# SPEC-084: owner decisions of 2026-12-13

The owner answered these points interactively in the orchestrator session. This record
authorizes no gate run, no container, no credential use and no quota use
(`executionAuthorization` false). Earlier decisions
(`owner-decisions-20261202c.md`, `owner-decisions-20261202d.md` and the rest) are unchanged
except where this record amends them as stated.

| Point | Answer (verbatim label) | Effect on this spec |
|---|---|---|
| T004/T007 | "Opción (c): outcome «blocked» por enmienda (Recomendado)" | OD-6 is amended with a third outcome "blocked". T007 is closed "blocked". T004 and P2 to P5 are not run. |
| Precision item: IDs and heading | "084: IDs EX-1..EX-6 y renombrar «Owner decisions open»" | The Exclusions bullets carry stable IDs EX-1.. and the heading is "Owner decisions". |

## How the answers were applied

- `spec.md` OD-6 carries a dated amendment: "blocked" is a gate blocked by the provider
  terms. It is not a failure and not missing or inconclusive evidence. It closes T007, so
  the substrate is not recorded as infeasible, Harbor runs no job and the later phases do
  not start. It is reversible: it reopens when the terms or the credential route change,
  through a new terms check and a new owner decision. The allowed values, `plan.md` and
  `validation-plan.md` (procedure_007) say the same.
- Because the amended text makes "blocked" a closing outcome, T007 is ticked, with
  `evidence/t007-feasibility.json` (outcome blocked; T004 not run; P2 to P5 not run).
  T004 stays unticked: it reopens with the terms.
- ADR 0045 is not edited (its file is hashed by the assurance files of other specs, as
  `owner-decisions-20261202d.md` states). Reading recorded here: ADR 0045 point 4 (a failed
  gate, or missing or inconclusive evidence, records the substrate as infeasible) does not
  apply to a gate blocked by the provider terms. SPEC-084 OD-6, as amended, gives that case
  its own outcome. This reading, like the one of 2026-12-02d, lives in the SPEC-084 owner
  records only.
- Exclusions: the bullets are labelled EX-1 to EX-7 in order. The owner's label names
  EX-1..EX-6, but the spec has seven exclusion bullets; the seventh (native Pi sessions out
  of scope) is EX-7. The IDs are new, are not defined in `assurance.json` (its format has
  no exclusion entries) and are not checked by the reference check. The heading "Owner
  decisions open" became "Owner decisions"; `.spectorque.json` lists the headings "Open
  questions" and "Open decisions" and the markers OD-, OQ- and NEEDS OWNER DECISION, so the
  OD lines stay recognized by their marker.

Limits: the owner decides as owner, not as an independent reviewer. The amendment changes
no ADR and authorizes no run. A later owner decision may still choose option (b) of
`owner-decisions-20261202c.md`.
