# SPDX-License-Identifier: AGPL-3.0-only
"""A malformed ``aim`` request is told where it is wrong and what is accepted, and nothing it sent is repeated."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import threading
import unittest

from agent_braid import analysis
from agent_braid.analysis import InvalidAnalysis
from agent_braid.tooling_mcp import ToolingConfig, ToolingService

SECRET = "zq-secret-value-7731"


def record(name: str, **changes) -> dict:
    value = {"aimVersion": "0.2.0-draft", "instanceId": name, "attemptId": name + "-1", "dependencies": [],
             "definition": {"id": "d", "digest": "sha256:" + "0" * 64}, "inputDigest": "sha256:" + "0" * 64,
             "readVersions": {}, "evidence": [{"method": "declared"}],
             "effects": {"declared": [{"kind": "write", "resource": "repo://app/" + name}], "inferred": [],
                         "observed": [], "coverage": {"status": "complete", "domain": "d", "method": "m"}}}
    value.update(changes)
    return value


def envelope(**changes) -> dict:
    value = {"analysisInputVersion": "0.1.0-alpha", "source": {"kind": "test", "description": "a test"},
             "operations": [record("one"), record("two")]}
    value.update(changes)
    return {key: item for key, item in value.items() if item is not ...}


class AimRequestErrorTests(unittest.TestCase):
    def refusal(self, request) -> InvalidAnalysis:
        with self.assertRaises(InvalidAnalysis) as caught:
            analysis.analyze(request)
        self.assertNotIn(SECRET, str(caught.exception))
        return caught.exception

    def test_the_valid_forms_are_still_accepted(self):
        for request in (envelope(), [record("one"), record("two")], record("one")):
            self.assertFalse(analysis.analyze(request)["executionAuthorization"])

    def test_a_missing_or_wrong_envelope_version_is_named(self):
        missing = self.refusal(envelope(analysisInputVersion=...))
        self.assertEqual(missing.pointer, "")
        self.assertIn("missing analysisInputVersion", missing.expected)
        for value in ("0.2.0", SECRET, 1, None):
            wrong = self.refusal(envelope(analysisInputVersion=value))
            self.assertEqual((wrong.pointer, wrong.expected), ("/analysisInputVersion", "the constant 0.1.0-alpha"))
            self.assertIn("unsupported analysis input version at /analysisInputVersion", str(wrong))
        self.assertEqual(self.refusal(record("one", aimVersion=SECRET)).pointer, "/aimVersion")

    def test_a_string_is_told_apart_from_json_sent_as_a_string(self):
        plain = self.refusal(SECRET)
        self.assertEqual(plain.pointer, "")
        self.assertIn("not a string", plain.expected)
        for text in (json.dumps(envelope()), json.dumps([record("one")]), " " + json.dumps(record(SECRET))):
            held = self.refusal(text)
            self.assertEqual(held.pointer, "")
            self.assertIn("string that holds JSON", str(held))
            self.assertIn("the JSON value itself", held.expected)
        self.assertNotIn("holds JSON", str(self.refusal("[" * 5000)))  # not parsed without bound

    def test_any_other_value_names_the_three_forms(self):
        for request in ({}, [], 7, None, True, {SECRET: 1}):
            error = self.refusal(request)
            self.assertIn("expected AIM record or nonempty AIM array at /", str(error))
            for form in ("aimVersion 0.2.0-draft", "nonempty array", "analysisInputVersion 0.1.0-alpha"):
                self.assertIn(form, error.expected)

    def test_up_to_five_structural_errors_are_named_together(self):
        bad = [record("r0", aimVersion="9"), record("r1", inputDigest=SECRET), record("r2"),
               record("r3", dependencies=SECRET), record("r4", readVersions=[]), record("r5", evidence=[]),
               record("r6", aimVersion=SECRET)]
        error = self.refusal(bad)
        self.assertEqual(error.pointer, "/0/aimVersion")  # the first in the order of the checks, as before
        self.assertEqual([item.pointer for item in error.errors],
                         ["/0/aimVersion", "/1/inputDigest", "/3/dependencies", "/4/readVersions", "/5/evidence"])
        text = str(error)
        self.assertTrue(text.startswith("unsupported AIM version at /0/aimVersion; expected the constant 0.2.0-draft"))
        for item in error.errors[1:]:
            self.assertIn(f"; also: {item.args[0]}", text)
        self.assertNotIn("/6/", text)
        self.assertEqual(len(error.errors), analysis.MAX_STRUCTURAL_ERRORS)
        # Items that are no objects are named first, all of them, before any record is read.
        self.assertEqual([item.pointer for item in self.refusal([7, record("one", aimVersion="9"), SECRET]).errors],
                         ["/0", "/2"])
        self.assertEqual(len(self.refusal([7] * 9).errors), 5)

    def test_several_errors_of_one_record_and_of_an_envelope(self):
        one = self.refusal([record("r0", aimVersion="9", instanceId="", inputDigest="x", evidence=[])])
        self.assertEqual([item.pointer for item in one.errors],
                         ["/0/aimVersion", "/0/instanceId", "/0/inputDigest", "/0/evidence"])
        both = self.refusal(envelope(analysisInputVersion="0", source=SECRET, operations=[record("one"), SECRET]))
        self.assertEqual([item.pointer for item in both.errors], ["/analysisInputVersion", "/source", "/operations/1"])
        single = self.refusal([record("one", attemptId="")])
        self.assertEqual(str(single), "invalid attemptId at /0/attemptId; expected a non-blank string")
        self.assertEqual(single.errors, (single,))

    def test_a_semantic_refusal_is_alone_and_keeps_its_code(self):
        error = self.refusal([record("one"), record("one")])
        self.assertEqual((error.code, error.pointer), ("duplicate-instance-id", None))


class AimRequestThroughTheToolTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        (root / "source").mkdir()
        (root / "results").mkdir()
        self.service = ToolingService(ToolingConfig(root / "source", root / "results"))

    def summary(self, request, kind="aim") -> str:
        result = self.service.invoke("analyze-work", {"kind": kind, "request": request}, threading.Event())
        self.assertEqual(result["status"], "refused", result["summary"])
        self.assertIsNone(result["result"])
        self.assertNotIn(SECRET, json.dumps(result))
        return result["summary"]

    def test_a_request_of_another_kind_sent_as_aim_names_the_right_kind(self):
        units = {"unitsRequestVersion": "0.1.0-alpha", "units": [{"id": SECRET, "effects": []}]}
        git = {"gitAnalysisRequestVersion": "0.1.0-alpha", "repository": SECRET, "baseRevision": "main", "operations": []}
        for request, kind in ((units, "units"), (git, "git")):
            summary = self.summary(request)
            self.assertIn(f"the request has the form of kind {kind} at /", summary)
            self.assertIn(f"expected kind {kind} for this request", summary)
            self.assertNotIn("expected AIM record or nonempty AIM array", summary)

    def test_each_malformed_request_names_its_pointer_and_the_accepted_form(self):
        cases = ((envelope(analysisInputVersion=...), "at /; expected an object with exactly the properties "
                  "analysisInputVersion, operations, source (missing analysisInputVersion)"),
                 (envelope(analysisInputVersion="7"), "at /analysisInputVersion; expected the constant 0.1.0-alpha"),
                 (SECRET, "at /; expected an AIM record"),
                 (json.dumps(envelope()), "at /; expected the JSON value itself"),
                 ([record("a", aimVersion="1"), record("b", attemptId="")],
                  "at /0/aimVersion; expected the constant 0.2.0-draft; also: invalid attemptId at /1/attemptId"))
        for request, part in cases:
            with self.subTest(part=part):
                self.assertIn(part, self.summary(request))


if __name__ == "__main__":
    unittest.main()
