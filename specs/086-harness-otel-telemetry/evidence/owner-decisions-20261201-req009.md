# SPEC-086 owner decision: REQ-009 overhead limit (2026-12-01)

The owner (jayanez, founder) was asked in the HAR orchestrator session, after the T011
measurement, whether REQ-009 gets an overhead limit and its value, through a guided
question with options, consequences and a recommendation. Selected option, verbatim:
"1 ms/record, 5 ms/cmd (Recommended)". The transcript is not stored in the repository;
the derived track records the answer as relayed by the orchestrator session. This
follows the order of decision 11 of
[FOUNDER_DECISIONS_20261130.md](../../../docs/development/FOUNDER_DECISIONS_20261130.md):
measure first (T011), then decide, before T015.

| Limit | Value | Measured by T011 |
|---|---|---|
| `agent-braid trace derive` wall time per record | at most 1 ms | 0.41 ms (median of 200, 50 synthetic trial records, in-process) |
| Added wall time of another harness command when span files are present | at most 5 ms per command | at most 0.34 ms delta (median of 200, four commands) |

Measurement source: [`t011-noninterference.json`](t011-noninterference.json), Apple M3
Pro, repeatable with [`t011-measure.py`](t011-measure.py).

Limits: a limit checked on one machine is not a performance guarantee elsewhere. This
record decides the REQ-009 limit only; it authorizes no release, no adoption-track move
and no code. `executionAuthorization` stays false.
