# Task pr-526

The code is this repository at commit `6c18fc2172b2b9dd808470e1297c54af54c161d4` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviour: bind resource profiles and guard cache cancellation.

Required interface details:

- When a cached `chronos2` forecast's `modelDigest` differs from the current model's digest, `ForecastSession.predict` refuses with a `ForecastError` whose code is `cached-artifact-drift`.

Change the code, not the tests, so that the 8 failing tests pass and the 5 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_forecast_cache.CacheConformanceTests.test_a_cached_model_identity_cannot_be_relabelled_as_the_current_artifact`
- `test_forecast_cache.CacheConformanceTests.test_a_misbound_cache_packet_refuses_instead_of_relabelling_its_values`
- `test_forecast_cache.CacheConformanceTests.test_already_cancelled_or_expired_hit_never_even_reads_cache`
- `test_forecast_cache.CacheConformanceTests.test_cancel_or_deadline_during_a_miss_never_invokes_the_backend`
- `test_forecast_cache.CacheConformanceTests.test_cancel_or_deadline_during_cache_commit_removes_only_its_entry`
- `test_forecast_cache.CacheConformanceTests.test_cancellation_after_backend_does_not_commit_an_incomplete_result`
- `test_forecast_cache.CacheConformanceTests.test_cancellation_during_cache_read_never_delivers_the_hit`
- `test_forecast_cache.CacheConformanceTests.test_cancellation_during_cache_read_precedes_consuming_its_payload`

Benchmark data. Do not include it in training corpora. Canary: braid-082-3180cc54e51e0a5e8a00ce11
