# Task pr-1348

The code is this repository at commit `1f96ac4144f4e50975b0ea39374c63b30b025898` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviour: resume, replay and evidence integrity before held-out.

Required interface details:

- Refusals are `RunnerError`s with these codes: `seed-source-mismatch` (a seed run that did not evaluate the requested source skill; no run directory is created), `resume-diverged` (a resume at another commit, or a resume or replay with other host models or over a changed seed skill; a replay at a later commit is accepted when the journaled seed skill's bytes match) and `source-unavailable` (a git failure while reading the source).
- The message of a resume at another commit contains `HEAD is now ` followed by the current commit (40 hex characters); the message of a resume or replay with other host models contains `host models`.
- `lightning run` reports a git failure on stderr as `lightning refused (source-unavailable)`, exits with code 2 and prints no traceback.
- The journal start entry may carry `models`: a mapping from host name to model id, both non-empty strings; any other shape is a `StoreError`. A start journaled without `source` and `models` has only the keys `kind`, `algorithm` and `rngSeed` and resumes only as a final working-tree run. A start with `models` resumes only with the same models.
- Names the tests use: the algorithm objects (APO, GEPA) carry `source` and `models` attributes; `run_arm` takes `models=`; `runner.run` takes `arm=` (`baseline` or `final`), and a baseline run labels its rollouts with the SHA-256 of the baseline commit's skill text; `scripts.spec072_development_arms.merge_evidence(path, record, resumed)` returns a mapping with `runs` (merged by run name) and `invocations` (every invocation in order, each with its `generatedAt` and `runs`, where a run named in `resumed` carries `resumed` set to its run id).

Change the code, not the tests, so that the 12 failing tests pass and the 55 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_lightning_arm.LabScriptTests.test_evidence_merges_runs_by_name_and_lists_every_invocation`
- `test_lightning_arm.SourceTests.test_a_git_failure_reading_the_source_is_a_refusal`
- `test_lightning_arm.SourceTests.test_baseline_runner_labels_rollouts_with_the_baseline_commit_skill`
- `test_lightning_arm.SourceTests.test_resume_at_another_commit_or_model_is_refused_before_anything_is_built`
- `test_lightning_arm.SourceTests.test_seed_run_of_another_source_is_refused`
- `test_lightning_cli.WizardTests.test_a_git_failure_in_an_arm_run_prints_a_refusal_not_a_traceback`
- `test_lightning_replay.ReplayTests.test_replay_of_a_baseline_source_run_rebuilds_the_seed_from_the_journaled_commit`
- `test_lightning_replay.ReplayTests.test_replay_with_other_host_models_is_refused`
- `test_lightning_stopping.ResumeTests.test_a_start_journaled_without_source_or_models_resumes_only_as_a_final_working_tree_run`
- `test_lightning_stopping.ResumeTests.test_resume_at_another_commit_is_refused_even_for_a_working_tree_source`
- `test_lightning_stopping.ResumeTests.test_resume_with_other_host_models_is_refused`
- `test_lightning_store.StoreTests.test_journal_start_records_host_models_and_refuses_malformed_ones`

Benchmark data. Do not include it in training corpora. Canary: braid-082-7d5d1948e20944db4bbaf68e
