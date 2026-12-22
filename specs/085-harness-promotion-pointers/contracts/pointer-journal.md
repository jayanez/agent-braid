# Pointer journal format: `braid-harness-pointers/v0.1`

Status: draft contract for SPEC-085 T003 (REQ-002, REQ-004; OD-1 (a), OD-6 (a)).
No code implements it yet (T004). It is a record format, not an authority: a record
grants no launch, grant, admission or activation, and `executionAuthorization` is
`false` on every record (REQ-011). Records prove binding, not authenticity; the actor
is self-asserted and protection comes from the owner-merged pull request (OD-2 (a)).

## File

One journal per SPEC-049 T013 registry scope (OD-6). The file is the canonical JSON
encoding used by the T013 registry (`agent_braid.system_one.canonical`: UTF-8, sorted
keys, no insignificant whitespace), at most `agent_braid.system_one.MAX_BYTES` (1048576) bytes. A load accepts only
the exact bytes a save would write; any other encoding is refused `non-canonical`,
unparseable bytes `invalid-json`. The file path is chosen by the owner script (T009);
this format does not fix it.

```json
{"format": "braid-harness-pointers/v0.1", "records": [ ... ], "scope": "<scope id>"}
```

| Key | Type | Rule |
|---|---|---|
| `format` | string | exactly `braid-harness-pointers/v0.1` |
| `scope` | string | the T013 registry scope id (`[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}`) |
| `records` | list | 0 to 256 records, in sequence order |

No other key is allowed. An empty journal is valid: every label is empty.

## Repository layout (T009)

The owner script keeps one journal per scope at `harness-pointers/<scope>.json` (a `:` in the
scope is written `+`) and, for each record, a move inputs file at
`harness-pointers/moves/<scope>/<seq>.json` (canonical JSON,
`braid-harness-pointer-move-inputs/v0.1`: the SPEC-049 T003 registration, the SPEC-083
registration and report with the acknowledgement the script built from the typed count, and the
same-scope T013 registry). The record's `evidence` cites the inputs file and the SPEC-082 corpus
manifest (`specs/082-harness-task-qa-infra-controls/corpus/manifest.json`) by SHA-256. The
required CI check (`scripts/har_pointer_check.py`) re-applies the move to the base journal
through every gate and requires the result to equal the head journal byte for byte. Only the new
record's inputs file may be added under `harness-pointers/`. The save's `.lock` file is ignored by
Git. This layout is a convention of the script and the check, not a change to the format above.

## Labels

The label set is closed: `experimental`, `candidate`, `adopted`. A label is empty
(`null`) or names one 64-character lowercase hex candidate hash. A record never
changes a candidate; it only makes a label name another hash (REQ-002).

## Record

| Key | Type | Rule |
|---|---|---|
| `seq` | integer | equals the record's index in `records` |
| `previousSha256` | string or null | `null` for `seq` 0; otherwise the record hash of record `seq - 1` |
| `kind` | string | `move` or `rollback` |
| `label` | string | one of the three labels |
| `fromSha256` | string or null | the label's hash before this record, as replayed |
| `toSha256` | string | 64-hex; differs from `fromSha256` |
| `registrationSha256` | string | 64-hex hash of the verified SPEC-049 T003 registration whose arm-C candidate is `toSha256` |
| `actor` | object | exactly `{"kind": "human", "id": <id>}` |
| `reason` | string | 1 to 512 characters, no control character (U+0000 to U+001F, U+007F) |
| `evidence` | list | 0 to 16 objects `{"path": <path>, "sha256": <64-hex>}`, sorted by `path`, paths unique |
| `gate` | object or null | the evidence gate binding of a move; see below |
| `at` | integer | caller-supplied tick, `0 <= at < 2^40`, not lower than the previous record's |
| `executionAuthorization` | boolean | exactly `false` |

No other key is allowed. An evidence `path` is a repository-relative POSIX path of 1
to 256 characters, without a leading `/`, a `..` or `.` segment, an empty segment, a
backslash or a control character.

The record hash is the SHA-256 of the record's canonical JSON bytes. The journal tip
is the hash of its last record, or `null` when it is empty.

### Kinds

- `move` sets `label` to `toSha256`. `fromSha256` must equal the label's replayed
  state.
- `rollback` sets `label` to a hash it named before (REQ-007): `toSha256` must equal
  the `toSha256` of an earlier record for the same `label` and differ from its current
  value. Its `gate` is `null`; under OD-4 (a) it needs no fresh verdict. The
  revocation check runs when the record is made (T006) against the T013 registry of
  the same scope; it is not repeated on replay.

### Gate binding

The gate binds the hashes a gate was checked against when the record was made, so a
reviewer and the required CI check (T009) can re-evaluate them against the base.

| Label of a `move` | `gate` |
|---|---|
| `experimental` | `null` |
| `candidate` | `{"verdictSha256", "summarySha256", "baselineSha256", "corpusSha256", "hardRegressions"}` |
| `adopted` | the `candidate` keys plus `"decisionSha256"` and `"requiredStrata"` |

- `verdictSha256`, `summarySha256`: the SPEC-083 regression verdict and its graded
  regression summary that the owner acknowledged (REQ-005).
- `baselineSha256`: the replayed `adopted` hash before the move, or, when `adopted` is
  empty, the SPEC-049 registered baseline arm-A candidate hash (OD-5 (a)).
- `corpusSha256`: the SPEC-082 corpus hash, read from the corpus record in the
  repository, never from the caller.
- `hardRegressions`: the count the owner typed from the controlling terminal, an
  integer `0 <= n < 2^40`, which must equal the finalized summary's count (REQ-005).
- `decisionSha256`: the approved SPEC-049 T013 decision of the same scope (REQ-006).
- `requiredStrata`: 1 to 16 stratum ids, sorted and unique, that the decision's
  regression map must cover (REQ-006 as amended 2026-11-30).

The internal fields of the verdict and summary records belong to the SPEC-083 verdict
contract (SPEC-083 T003). This format binds them only by hash; T005 checks them.

## Replay

State is derived only by replaying the records in order (REQ-004). Replay refuses,
with the first failing reason code below, and serves no state when:

1. the top-level object has a missing, extra or ill-typed key, a wrong `format` or
   scope, or too many records (`invalid-journal`);
2. a record or a nested object has a missing, extra or ill-typed key or an invalid
   value (label, hash, actor, reason, evidence, tick, `executionAuthorization`)
   (`invalid-record`), or a `gate` binding wrong for its label and kind
   (`invalid-gate`);
3. `seq` differs from the index or `previousSha256` differs from the previous
   record's hash (`broken-chain`): this detects an edited, deleted, inserted or
   reordered record before the tip;
4. `fromSha256` differs from the label's replayed state, `toSha256` equals it, or a
   `rollback` names a hash the label never held (`broken-chain`);
5. `at` is lower than the previous record's (`time-regression`).

Replay checks shape and chain only. It does not re-read registrations, verdicts or
T013 decisions; the gates run when a record is made (T004 to T006) and again in the
required CI check against the pull request base (T009). Limit: load alone cannot
detect a dropped or edited tip record. The extend-only save refuses it locally
(`concurrent-update`), and under OD-2 the pull request diff and the required CI check
show it.

## Save

A save replaces the file atomically under an exclusive lock on `<file>.lock`, written
through a temporary file in the same directory (SPEC-049 T013 pattern). It refuses
`concurrent-update` unless the stored journal has the same scope and its records are
an exact prefix of the new journal's records. The `.lock` file stays beside the
journal; the lock and the temporary file are on a move's effect list (SC-009).

## Reason codes

Every refusal carries exactly one fixed code and never echoes input text. Load and
replay use only `invalid-json`, `non-canonical`, `invalid-journal`, `invalid-record`,
`invalid-gate`, `broken-chain` and `time-regression`, checked in replay order. The
field-specific codes (`unknown-label` to `revoked-evidence`) apply when a record is
made, checked in table order; the same condition found on replay is `invalid-record`
or `broken-chain`.

| Code | When |
|---|---|
| `invalid-json` | bytes do not parse as JSON |
| `non-canonical` | bytes are not the canonical encoding of the parsed journal |
| `invalid-journal` | wrong top-level shape, format, scope or record count |
| `invalid-record` | a record has a missing, extra or ill-typed key |
| `broken-chain` | sequence, previous-record hash, from-hash or rollback history mismatch |
| `time-regression` | a tick lower than the previous record's |
| `journal-full` | a record would exceed 256 records |
| `journal-unavailable` | the file cannot be read or written, or is not a regular, non-linked file |
| `concurrent-update` | the stored journal is not a prefix of the one being saved |
| `scope-mismatch` | a journal, registry or decision of another scope |
| `unknown-label` | a label outside the closed set |
| `invalid-hash` | a hash that is not 64 lowercase hex characters |
| `unregistered-candidate` | no verified SPEC-049 T003 registration names the hash as its arm-C candidate |
| `actor-not-owner` | an actor that is missing, malformed or not `human` |
| `automatic-promotion-disabled` | an `automatic-policy` actor (`AUTOMATIC_PROMOTION` is false) |
| `invalid-reason` | a reason outside 1 to 512 characters or with a control character |
| `invalid-evidence` | an evidence list that is too long, unsorted, duplicated or malformed |
| `no-change` | a move or rollback to the label's current hash |
| `not-a-prior-target` | a rollback to a hash the label never held |
| `revoked-evidence` | a rollback target, or an `adopted` decision, whose cited evidence is revoked in the T013 registry |
| `invalid-gate` | a gate binding that is missing, extra or malformed for its label and kind |

Gate codes (T005), checked after the codes above, in this order. A move to `adopted`
checks `not-at-candidate` first, then the `candidate` codes, then the rest.

| Code | When |
|---|---|
| `not-at-candidate` | `adopted` is moved to a hash `candidate` does not currently name |
| `verdict-missing` | no SPEC-083 verdict is given |
| `invalid-verdict` | the registration, report or summary is malformed, its seal or hashes do not match, or the report is not bound to that registration |
| `no-regression-verdict` | the report is a capability report |
| `registration-not-seal` | the report names the hash of the whole SPEC-083 registration instead of its `sealSha256` |
| `verdict-not-noninferior` | the result is not `noninferior` or `promotionEligible` is not true |
| `verdict-stale` | the registration's candidate is not the target, or its baseline is not the replayed `adopted` hash (the SPEC-049 arm-A candidate when `adopted` is empty) |
| `corpus-unavailable` | the SPEC-082 corpus manifest file cannot be read as a regular, non-linked file |
| `corpus-stale` | the registration's `corpusManifestSha256` differs from the SHA-256 of that manifest file |
| `acknowledgement-missing` | no owner acknowledgement, or a malformed one |
| `stale-acknowledgement` | the acknowledgement's verdict, summary or registration hash differs from the report's |
| `count-mismatch` | the typed `hardStandingAfterConfirmation` differs from the summary's |
| `decision-missing` | the cited SPEC-049 T013 decision is not in the same-scope registry |
| `decision-not-approved` | that decision is not `approved`, or a T013 rollback withdrew it |
| `decision-mismatch` | its profile candidate or scope differs from the target or the journal scope |
| `stratum-not-covered` | a required stratum is missing from its regression map or not `noninferior` |

`scope-mismatch`, `invalid-gate` and `revoked-evidence` keep their meaning above. The
corpus hash is the SHA-256 of the manifest file bytes, read by the module from the
repository path; a caller never supplies it (confirmed by the owner on 2026-12-01,
[owner-decisions-20261201.md](../evidence/owner-decisions-20261201.md); if SPEC-082
T016 later defines another manifest hash, this rule aligns then). The report's
`registrationSha256` must be the registration's verified `sealSha256`, the hash the
owner signs at SPEC-083 T009; any other value, including the hash of the whole
registration, refuses (confirmed by the owner on 2026-12-01, same record). `requiredStrata` are named by the owner in the
record's gate and reviewed in the move's pull request; no specification fixes them.
A move to `adopted` checks its own fresh verdict; it need not be the one bound on the
`candidate` record. Replay checks the gate's shape only; the T009 required CI check re-evaluates its
hashes against the pull request base. Changing a code's meaning needs a new
format version.

## Example

A journal of scope `task-local:demo` with one `experimental` move (hashes shortened
here; real records carry 64 hex characters):

```json
{"format":"braid-harness-pointers/v0.1","records":[{"actor":{"id":"owner","kind":"human"},"at":10,"evidence":[{"path":"specs/085-harness-promotion-pointers/evidence/example.json","sha256":"aa…"}],"executionAuthorization":false,"fromSha256":null,"gate":null,"kind":"move","label":"experimental","previousSha256":null,"reason":"Try the shorter planning prompt.","registrationSha256":"bb…","seq":0,"toSha256":"cc…"}],"scope":"task-local:demo"}
```
