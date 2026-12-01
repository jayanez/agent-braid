# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T006: pure converter and allowlist serializer (procedure_004, 005, 009, 014)."""
from __future__ import annotations

import builtins
from hashlib import sha256
import json
import socket
import time
import unittest
from unittest import mock

from agent_braid import harness_otel as otel

H = lambda c: c * 64  # noqa: E731
SECRET = "prompt: rm -rf /Users/alice/repo on host alice-mbp"


def journal(attempt="a-1", start_at=1_764_000_000, end=("terminal", "completed", 1_764_000_030),
            observation=None):
    start = {"kind": "start", "attemptId": attempt, "at": start_at, "manifestSha256": H("1"),
             "fixtureSha256": SECRET}
    end_record = None
    if end is not None:
        kind, state, at = end
        end_record = {"kind": kind, "attemptId": attempt, "at": at, "state": state}
        if kind == "reconciled":
            end_record["outcome"] = "unknown"
    return otel.JournalAttempt(attempt_id=attempt, start=start,
                               start_sha256=sha256(attempt.encode()).hexdigest(),
                               end=end_record, observation=observation)


def observation(tools=2, missing=(), terminal="completed"):
    events = [{"seq": i, "kind": "tool", "name": SECRET, "path": "/Users/alice"} for i in range(tools)]
    events.append({"seq": tools, "kind": "message", "text": SECRET})
    return {"attemptId": "a-1", "terminal": terminal, "events": events,
            "loss": {"missingSeq": list(missing), "duplicateSeq": [], "malformedEvents": 1,
                     "transportErrors": [], "terminalEvents": 1}}


def evaluation(cells):
    return otel.Evaluation(registration_sha256=H("e"), profile_sha256=H("b"),
                           arms={"A": H("c"), "C": H("d")}, cells=cells)


def trial(attempts, trial_id="trial-01"):
    record = {"trialId": trial_id, "note": SECRET, "attempts": attempts}
    return otel.TrialRecord(record=record, sha256=sha256(trial_id.encode()).hexdigest())


def attempt(n, outcome, sub="not-applicable", started="2026-11-25T10:00:00Z", elapsed=12.5):
    return {"attempt": n, "outcome": outcome, "infraSubclass": sub, "startedAt": started,
            "elapsedSeconds": elapsed, "workspaceId": SECRET}


def convert(**kw):
    kw.setdefault("service_version", "0.1.0a10")
    return otel.convert(**kw)


def spans(data: bytes) -> list[dict]:
    doc = json.loads(data)
    return [s for rs in doc["resourceSpans"] for ss in rs["scopeSpans"] for s in ss["spans"]]


def attrs(span: dict) -> dict:
    out = {}
    for item in span["attributes"]:
        value = item["value"]
        (kind, raw), = value.items()
        out[item["key"]] = ([v["stringValue"] for v in raw["values"]] if kind == "arrayValue"
                            else int(raw) if kind == "intValue" else raw)
    return out


class ConversionTests(unittest.TestCase):
    def test_bound_attempt_carries_candidate_identity_and_is_deterministic(self):
        """procedure_004: one invoke_agent span, version = candidate hash, byte-identical repeat."""
        ev = evaluation([{"attemptId": "a-1", "arm": "C", "outcome": "correct"}])
        args = dict(journal_attempts=[journal(observation=observation())], evaluations=[ev])
        data, report = convert(**args)
        self.assertEqual(data, convert(**args)[0])
        by_op = {attrs(s)["gen_ai.operation.name"]: s for s in spans(data)}
        workflow, agent = by_op["invoke_workflow"], by_op["invoke_agent"]
        a = attrs(agent)
        self.assertEqual(a["gen_ai.agent.version"], "sha256:" + H("d"))
        self.assertEqual(a["gen_ai.agent.id"], "sha256:" + H("b"))
        self.assertEqual(a["gen_ai.agent.name"], "agent-braid-harness")
        self.assertEqual(a["agent_braid.outcome"], "correct")
        self.assertEqual(a["agent_braid.tool.untimed_count"], 2)
        self.assertEqual(a["agent_braid.observation.loss_count"], 1)
        self.assertEqual(a["agent_braid.end_basis"], "observed")
        self.assertEqual(agent["parentSpanId"], workflow["spanId"])
        self.assertEqual(agent["traceId"], workflow["traceId"])
        self.assertEqual(agent["startTimeUnixNano"], "1764000000000000000")
        self.assertEqual(agent["endTimeUnixNano"], "1764000030000000000")
        self.assertEqual(agent["kind"], 1)
        self.assertNotIn("status", agent)
        self.assertEqual(report["boundAttempts"], 1)
        self.assertEqual(report["executionAuthorization"], False)
        self.assertNotIn("execute_tool", data.decode())

    def test_unbound_attempt_is_a_flagged_gap_without_substitute(self):
        data, report = convert(journal_attempts=[journal(end=None)])
        (span,) = spans(data)
        a = attrs(span)
        self.assertNotIn("gen_ai.agent.version", a)
        self.assertNotIn("gen_ai.agent.id", a)
        self.assertEqual(a["agent_braid.conformance_gaps"], ["agent.id", "agent.version", "end_time", "host"])
        self.assertEqual(a["agent_braid.outcome"], "unobserved")
        self.assertEqual(a["agent_braid.end_basis"], "open")
        self.assertEqual(span["startTimeUnixNano"], span["endTimeUnixNano"])
        self.assertEqual((report["unboundAttempts"], report["gaps"]["agent.version"]), (1, 1))

    def test_reconciled_attempt_is_unobserved_not_ok(self):
        data, _ = convert(journal_attempts=[journal(end=("reconciled", "interrupted", 1_764_000_100))])
        a = attrs(spans(data)[0])
        self.assertEqual((a["agent_braid.outcome"], a["agent_braid.terminal"], a["agent_braid.end_basis"]),
                         ("unobserved", "interrupted", "reconciled"))

    def test_ambiguous_binding_refuses(self):
        ev = evaluation([{"attemptId": "a-1", "arm": "A", "outcome": "correct"},
                         {"attemptId": "a-1", "arm": "C", "outcome": "incorrect"}])
        with self.assertRaises(otel.OtelError) as ctx:
            convert(journal_attempts=[journal()], evaluations=[ev])
        self.assertEqual(ctx.exception.reason, "binding_ambiguous")

    def test_not_attempted_cells_are_counted_on_the_workflow(self):
        ev = evaluation([{"attemptId": "a-1", "arm": "A", "outcome": "incorrect"},
                         {"attemptId": None, "arm": "C", "outcome": "not-attempted"}])
        data, _ = convert(journal_attempts=[journal()], evaluations=[ev])
        workflow = next(s for s in spans(data) if attrs(s)["gen_ai.operation.name"] == "invoke_workflow")
        self.assertEqual(attrs(workflow)["agent_braid.not_attempted_count"], 1)
        self.assertEqual(len(spans(data)), 2)

    def test_missing_start_time_yields_no_span(self):
        bad = journal()
        bad.start.pop("at")
        data, report = convert(journal_attempts=[bad])
        self.assertEqual(spans(data), [])
        self.assertEqual(report["gaps"]["start_time"], 1)


class OutcomeTests(unittest.TestCase):
    """procedure_009: fixed class and status per outcome; no score or verdict."""

    def test_trial_outcomes_and_one_error_type_per_infra_subclass(self):
        subs = ("setup", "provider", "quota-stop", "runtime-crash", "verifier-crash", "config-drift")
        records = [trial([attempt(1, "infra-error", s)], f"trial-{i}") for i, s in enumerate(subs)]
        records += [trial([attempt(1, "pass")], "trial-p"), trial([attempt(1, "fail")], "trial-f"),
                    trial([], "trial-n")]
        data, report = convert(trials=records)
        got = sorted((attrs(s)["agent_braid.outcome"], attrs(s).get("error.type"), s.get("status", {}).get("code"))
                     for s in spans(data))
        expected = sorted([("infra-error", "agent_braid.infra." + s.replace("-", "_"), 2) for s in subs]
                          + [("correct", None, None), ("incorrect", None, None)])
        self.assertEqual(got, expected)
        self.assertEqual(report["notAttemptedTrials"], 1)
        text = data.decode()
        for word in ("score", "verdict", "evaluation"):
            self.assertNotIn(word, text)

    def test_evaluation_outcomes_never_set_error(self):
        for outcome in ("correct", "incorrect", "ungraded", "not-completed"):
            ev = evaluation([{"attemptId": "a-1", "arm": "A", "outcome": outcome}])
            data, _ = convert(journal_attempts=[journal()], evaluations=[ev])
            agent = next(s for s in spans(data) if attrs(s)["gen_ai.operation.name"] == "invoke_agent")
            self.assertEqual(attrs(agent)["agent_braid.outcome"], outcome)
            self.assertNotIn("status", agent)

    def test_trial_attempts_get_distinct_ids_and_exact_times(self):
        record = trial([attempt(1, "infra-error", "provider"), attempt(2, "pass", elapsed=0.1)])
        data, _ = convert(trials=[record])
        first, second = sorted(spans(data), key=lambda s: attrs(s)["agent_braid.outcome"])
        self.assertNotEqual(first["spanId"], second["spanId"])
        self.assertEqual(first["traceId"], second["traceId"])
        self.assertEqual(int(first["endTimeUnixNano"]) - int(first["startTimeUnixNano"]), 100_000_000)
        null = trial([attempt(1, "pass", elapsed=None)], "trial-z")
        a = attrs(spans(convert(trials=[null])[0])[0])
        self.assertEqual((a["agent_braid.end_basis"], a["agent_braid.conformance_gaps"]),
                         ("open", ["agent.id", "agent.version", "end_time", "host"]))


class RedactionTests(unittest.TestCase):
    """procedure_005: allowlist for keys and values; every drop counted."""

    def test_seeded_content_never_reaches_output(self):
        ev = evaluation([{"attemptId": "a-1", "arm": "A", "outcome": "correct", "reason": SECRET}])
        data, _ = convert(journal_attempts=[journal(observation=observation())], evaluations=[ev],
                          trials=[trial([attempt(1, "pass")])])
        for needle in ("rm -rf", "alice", "/Users", "prompt"):
            self.assertNotIn(needle, data.decode())

    def test_serializer_drops_and_counts_unknown_keys_and_values(self):
        span = otel.Span(trace_id="0" * 31 + "1", span_id="0" * 15 + "1", parent_id=None,
                         name="invoke_agent agent-braid-harness", start=1, end=2, error=False,
                         attributes={"gen_ai.operation.name": "invoke_agent",
                                     "gen_ai.input.messages": SECRET, "user.name": "alice",
                                     "gen_ai.tool.name": SECRET, "agent_braid.host": "alice-mbp",
                                     "agent_braid.manifest_sha256": "/Users/alice",
                                     "agent_braid.execution_authorization": False})
        data = otel.serialize([span], service_version="0.1.0a10",
                              resource={"host.name": "alice-mbp"})
        text = data.decode()
        self.assertNotIn("alice", text)
        self.assertNotIn("rm -rf", text)
        (out,) = spans(data)
        self.assertEqual(attrs(out)["agent_braid.otel.dropped_count"], 5)
        resource = {a["key"]: a["value"] for a in json.loads(data)["resourceSpans"][0]["resource"]["attributes"]}
        self.assertEqual(resource["agent_braid.otel.dropped_count"], {"intValue": "1"})

    def test_report_counts_drops_and_mutation_controls_notice_a_removed_check(self):
        """SC-005 mutation control: removing either allowlist check makes the redaction check fail."""
        def leaks(data: bytes) -> bool:
            return any(needle in data.decode() for needle in ("rm -rf", "alice", "/Users"))

        def run():
            data, report = convert(journal_attempts=[journal(observation=observation())],
                                   service_version=SECRET)
            return data, report
        data, report = run()
        self.assertFalse(leaks(data))
        self.assertEqual(report["droppedAttributes"], 1)
        with mock.patch.object(otel, "_allowed_resource", lambda key, value: True):
            self.assertTrue(leaks(run()[0]))
        span = otel.Span(trace_id="0" * 31 + "1", span_id="0" * 15 + "1", parent_id=None,
                         name="invoke_agent agent-braid-harness", start=1, end=2, error=False,
                         attributes={"gen_ai.input.messages": SECRET,
                                     "agent_braid.execution_authorization": True})
        clean = otel.serialize([span], service_version="0.1.0a10")
        self.assertFalse(leaks(clean))
        self.assertNotIn("execution_authorization", clean.decode())
        with mock.patch.object(otel, "_allowed", lambda key, value: True):
            self.assertTrue(leaks(otel.serialize([span], service_version="0.1.0a10")))

    def test_every_emitted_key_is_on_the_allowlist(self):
        ev = evaluation([{"attemptId": "a-1", "arm": "A", "outcome": "ungraded"},
                         {"attemptId": None, "arm": "C", "outcome": "not-attempted"}])
        data, report = convert(journal_attempts=[journal(observation=observation())], evaluations=[ev],
                               trials=[trial([attempt(1, "infra-error", "provider"), attempt(2, "pass")])])
        allowed = set(otel._SPAN_KEYS) | {"agent_braid.otel.dropped_count"}
        for span in spans(data):
            self.assertLessEqual(set(attrs(span)), allowed)
        self.assertEqual(report["droppedAttributes"], 0)

    def test_execution_authorization_is_false_on_every_span(self):
        """procedure_014."""
        ev = evaluation([{"attemptId": "a-1", "arm": "A", "outcome": "correct"}])
        data, report = convert(journal_attempts=[journal()], evaluations=[ev],
                               trials=[trial([attempt(1, "pass")])])
        self.assertEqual(len(spans(data)), 3)
        for span in spans(data):
            self.assertIs(attrs(span)["agent_braid.execution_authorization"], False)
        self.assertIs(report["executionAuthorization"], False)


class RefusalTests(unittest.TestCase):
    """Malformed input refuses the whole conversion; an absent value is a gap (contract §9)."""

    def refuses(self, reason="invalid_record", **kw):
        with self.assertRaises(otel.OtelError) as ctx:
            convert(**kw)
        self.assertEqual(ctx.exception.reason, reason)

    def test_malformed_journal_values(self):
        cases = {"state": dict(end=("terminal", SECRET, 1_764_000_030)),
                 "kind": dict(end=("checkpoint", "completed", 1_764_000_030)),
                 "inverted": dict(end=("terminal", "completed", 1_763_999_999)),
                 "at": dict(start_at="1764000000")}
        for name, kw in cases.items():
            with self.subTest(name):
                self.refuses(journal_attempts=[journal(**kw)])
        for name, obs in {"terminal": {"terminal": SECRET}, "events": {"events": "tool"},
                          "loss": {"loss": {"malformedEvents": "3"}},
                          "loss-type": {"loss": []}}.items():
            with self.subTest(name):
                self.refuses(journal_attempts=[journal(end=None, observation=obs)])

    def test_malformed_trial_values(self):
        for name, item in {"subclass": attempt(1, "infra-error"), "number": attempt(4, "pass"),
                           "started": attempt(1, "pass", started="2026-11-25 10:00"),
                           "nan": attempt(1, "pass", elapsed=float("nan")),
                           "negative": attempt(1, "pass", elapsed=-1),
                           "string": attempt(1, "pass", elapsed="3"),
                           "bool": attempt(1, "pass", elapsed=True)}.items():
            with self.subTest(name):
                self.refuses(trials=[trial([item])])

    def test_bad_hashes_arms_and_bound_not_attempted(self):
        bad_arm = otel.Evaluation(H("e"), H("b"), {"A": "x"}, [{"attemptId": "a-1", "arm": "A", "outcome": "correct"}])
        self.refuses(journal_attempts=[journal()], evaluations=[bad_arm])
        self.refuses(journal_attempts=[journal()],
                     evaluations=[evaluation([{"attemptId": "a-1", "arm": "Z", "outcome": "correct"}])])
        self.refuses(journal_attempts=[journal()],
                     evaluations=[evaluation([{"attemptId": "a-1", "arm": "A", "outcome": "not-attempted"}])])
        bad = otel.JournalAttempt("a-1", {"at": 1}, "nothex")
        self.refuses(journal_attempts=[bad])

    def test_duplicates_refuse(self):
        self.refuses("duplicate_id", journal_attempts=[journal(), journal()])
        self.refuses("duplicate_id", trials=[trial([attempt(1, "infra-error", "setup"), attempt(1, "pass")])])
        self.refuses("duplicate_id", trials=[trial([attempt(1, "pass")]), trial([attempt(1, "pass")])])


class ReportTests(unittest.TestCase):
    def test_counts_and_order_independence(self):
        ev = evaluation([{"attemptId": "a-1", "arm": "A", "outcome": "correct"},
                         {"attemptId": "a-9", "arm": "C", "outcome": "incorrect"},
                         {"attemptId": None, "arm": "C", "outcome": "not-attempted"}])
        empty = otel.Evaluation(H("f"), H("b"), {"A": H("c")}, [{"attemptId": None, "arm": "A",
                                                                  "outcome": "not-attempted"}])
        journals = [journal(observation=observation()), journal("a-2", end=None)]
        trials = [trial([attempt(1, "pass")]), trial([], "trial-n")]
        data, report = convert(journal_attempts=journals, evaluations=[ev, empty], trials=trials)
        again, _ = convert(journal_attempts=journals[::-1], evaluations=[empty, ev], trials=trials[::-1])
        self.assertEqual(data, again)
        self.assertEqual(report["spans"], {"invoke_workflow": 1, "invoke_agent": 3, "execute_tool": 0})
        self.assertEqual((report["boundAttempts"], report["unboundAttempts"]), (1, 2))
        self.assertEqual((report["notAttemptedCells"], report["unmatchedCells"],
                          report["workflowsWithoutTimedAttempts"], report["untimedToolEvents"],
                          report["notAttemptedTrials"]), (2, 1, 1, 2, 1))
        workflow = next(s for s in spans(data) if attrs(s)["gen_ai.operation.name"] == "invoke_workflow")
        self.assertEqual(attrs(workflow)["agent_braid.conformance_gaps"], ["agent.version"])
        self.assertEqual(report["gaps"]["agent.version"], 3)

    def test_skipped_attempt_is_still_counted(self):
        bad = journal(observation=observation())
        bad.start.pop("at")
        _, report = convert(journal_attempts=[bad])
        self.assertEqual((report["unboundAttempts"], report["untimedToolEvents"], report["gaps"]["start_time"]),
                         (1, 2, 1))


class PinTests(unittest.TestCase):
    """REQ-002 / procedure_003 inputs: pin and version refusal codes, in contract order."""

    def test_pinned_file_is_accepted_and_others_refused(self):
        data, _ = convert(journal_attempts=[journal()])
        otel.check_file(data)
        doc = json.loads(data)
        res = doc["resourceSpans"][0]["resource"]["attributes"]

        def variant(key, value, schema=None):
            d = json.loads(data)
            r = d["resourceSpans"][0]
            r["resource"]["attributes"] = [a for a in res if a["key"] != key] + (
                [{"key": key, "value": {"stringValue": value}}] if value is not None else [])
            if schema is not None:
                r["schemaUrl"] = schema
            return json.dumps(d).encode()

        cases = {"mapping_version_missing": variant("agent_braid.otel.mapping_version", None),
                 "mapping_version_unknown": variant("agent_braid.otel.mapping_version", "x/v9"),
                 "pin_missing": variant("agent_braid.otel.pin", None),
                 "pin_unknown": variant("agent_braid.otel.pin", "otel-semconv-genai-v9"),
                 "schema_unknown": variant("agent_braid.otel.pin", otel.PIN_ID, "https://example.invalid/s")}
        for reason, raw in cases.items():
            expected = "pin_unknown" if reason == "schema_unknown" else reason
            with self.subTest(reason), self.assertRaises(otel.OtelError) as ctx:
                otel.check_file(raw)
            self.assertEqual(ctx.exception.reason, expected)

    def test_pin_matches_the_committed_source_pins(self):
        from pathlib import Path
        pins = json.loads((Path(__file__).resolve().parents[1] / "specs/086-harness-otel-telemetry"
                           / "source-pins.json").read_text())
        self.assertEqual((otel.PIN_ID, otel.SCHEMA_URL, otel.MAPPING_VERSION),
                         (pins["pin"]["id"], pins["pin"]["schemaUrl"], pins["mappingVersion"]))


class PurityTests(unittest.TestCase):
    """The converter reads no file, network or clock (OD-2; T006)."""

    def test_no_file_network_or_clock_access(self):
        def boom(*a, **k):
            raise AssertionError("impure access")
        ev = evaluation([{"attemptId": "a-1", "arm": "A", "outcome": "correct"}])
        with mock.patch.object(builtins, "open", boom), mock.patch.object(socket, "socket", boom), \
                mock.patch.object(time, "time", boom), mock.patch.object(time, "time_ns", boom):
            convert(journal_attempts=[journal(observation=observation())], evaluations=[ev],
                    trials=[trial([attempt(1, "pass")])])


if __name__ == "__main__":
    unittest.main()
