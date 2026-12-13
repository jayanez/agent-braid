# Task pr-1488

The code is this repository at commit `e965af67f8b2213b9253c83dab2edc9f0b2007c8` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviours:

- C67-012 to C67-019 from the T011 Codex re-review
- check_profile_binding applies the raise-only check, so compilation and verification refuse a below-floor profile (invalid-risk-rule)
- At the effective depth a receipt's depthSource must equal the compiled one (new reason depth-source-mismatch)
- docs-only is refused only by the canonical sensitive-path reason
- build_authorization refuses a non-UTF-8-encodable owner statement
- verify_artifact maps RecursionError to invalid-artifact
- The human-only floor test also stubs _check_mode

Change the code, not the tests, so that the 6 failing tests pass and the 181 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_harness_assurance.VerifyArtifactTests.test_deeply_nested_artifact_is_a_fixed_refusal`
- `test_harness_assurance_receipts.C67ReReviewFindingTests.test_builder_refuses_a_lone_surrogate_owner_statement`
- `test_harness_assurance_receipts.C67ReReviewFindingTests.test_depth_source_at_the_effective_depth_is_bound`
- `test_harness_assurance_risk.C67ReReviewFindingTests.test_below_floor_profile_is_refused_by_compilation_and_verification`
- `test_harness_assurance_risk.C67ReReviewFindingTests.test_operator_rule_named_sensitive_path_keeps_a_docs_only_diff_valid`
- `test_harness_assurance_risk.C67ReReviewFindingTests.test_wildcard_prefix_before_double_star_matches`

Benchmark data. Do not include it in training corpora. Canary: braid-082-8bcb27fee956e2af96cecab9
