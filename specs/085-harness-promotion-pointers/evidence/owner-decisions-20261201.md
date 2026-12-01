# SPEC-085 owner decisions, 2026-12-01

- Owner: jayanez
- Date: 2026-12-01
- How: guided questions with options in the HAR orchestrator session. The selected
  labels are quoted verbatim below.

These answer the two readings the SPEC-085 T005 track left for owner confirmation in
[pointer-journal.md](../contracts/pointer-journal.md) and
[t005-gates.json](t005-gates.json).

## 1. Corpus hash

- Question: is the corpus hash the gate compares the SHA-256 of the SPEC-082 corpus
  manifest file bytes?
- Selected: "Sí, SHA-256 del manifiesto (Recomendado)"
- Effect: the T005 rule stands unchanged. The gate hashes the manifest file bytes
  itself and compares them with the registration's `corpusManifestSha256`; a caller
  never supplies the hash. No code change. If SPEC-082 T016 later defines another
  manifest hash, SPEC-085 aligns then.

## 2. Registration hash named by a SPEC-083 report

- Question: which registration hash may a SPEC-083 report (and its acknowledgement)
  name: the whole registration's hash, its `sealSha256`, or either?
- Selected: "Exigir uno solo (Recomendado)"
- Effect: a report names only the `sealSha256` of its registration, the hash the owner
  signs at SPEC-083 T009. The SPEC-083 regression protocol carries a dated amendment
  saying so. The SPEC-085 gate refuses a whole-registration hash with
  `registration-not-seal` and any other value with `invalid-verdict`; a negative
  control in `tests/test_harness_pointers.py` covers both. SPEC-083 T005, which
  produces reports, follows the amended contract.
