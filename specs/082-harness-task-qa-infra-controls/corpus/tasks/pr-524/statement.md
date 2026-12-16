# Task pr-524

The code is this repository at commit `329650aa8ec92a6ba4b40a71e18123b1d8613e64` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviours:

- preserve T007 cancellation as not planned
- distinguish owner-cancelled tasks from completed criteria

Required interface details:

- A task cancellation decision is a JSON object with `version` `agent-braid-task-cancellation-v1`, a `taskId`, and `stateReason` `not_planned` with `criterionCompleted` false; a decision that is absent, altered, escapes its directory, has another scope or authority, or marks the criterion completed is refused.
- A cancelled task's tracking item is closed with `state_reason` `not_planned` (never `completed`), and its body says the task was cancelled and that its criterion is `not completed`; the original unchecked criterion is preserved.
- Plan operations use the actions `set_state` (fields `key`, `from`, `to`, `state_reason`) and `update_state_basis`; applying `set_state` sends the body `{"state": "closed", "state_reason": "not_planned"}`. An item already closed as `completed` is repaired to `not_planned` once and is idempotent afterwards.

Change the code, not the tests, so that the 12 failing tests pass and the 30 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_github_tracking.TrackingTests.test_committed_spec_inventory_is_complete`
- `test_tracking_cancellations.CancellationTests.test_absent_altered_or_escaping_decision_refuses`
- `test_tracking_cancellations.CancellationTests.test_adopted_disposition_closes_without_checking_original_criterion`
- `test_tracking_cancellations.CancellationTests.test_already_closed_completed_reason_is_repaired_then_idempotent`
- `test_tracking_cancellations.CancellationTests.test_changed_or_checked_criterion_and_completed_override_refuse`
- `test_tracking_cancellations.CancellationTests.test_decision_scope_authority_and_noncompletion_are_required`
- `test_tracking_cancellations.CancellationTests.test_milestone_scope_does_not_close_unrelated_items`
- `test_tracking_cancellations.CancellationTests.test_planned_and_applied_reason_is_not_planned`
- `test_tracking_cancellations.CancellationTests.test_registered_fc2_cancellation_is_distinct_from_seven_completions`
- `test_tracking_cancellations.CancellationTests.test_reviewed_reason_drift_refuses_before_remote_writes`
- `test_tracking_cancellations.CancellationTests.test_state_basis_update_preserves_task_and_additional_sections`
- `test_tracking_cancellations.CancellationTests.test_symlinked_directory_and_malformed_binding_refuse`

Benchmark data. Do not include it in training corpora. Canary: braid-082-0b169f32d1a67af44bb6d902
