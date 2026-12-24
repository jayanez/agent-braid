# SPDX-License-Identifier: AGPL-3.0-only
"""Report and provenance schemas: both rule-set names and the optional textual merge fields."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator

from agent_braid import analysis, analysis_reasons

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas/0.1.0-alpha"
COMMIT = "0123456789abcdef0123456789abcdef01234567"


def validator(name: str) -> Draft202012Validator:
    schema = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def provenance() -> dict:
    operation = {"resolvedSource": COMMIT, "snapshot": "sha256:" + "0" * 64, "changes": [], "uncertainPaths": []}
    return {"gitAnalysisProvenanceVersion": "0.1.0-alpha", "reportInputDigest": "sha256:" + "1" * 64,
            "repositoryId": "sha256:" + "2" * 64, "baseCommit": COMMIT,
            "operations": [dict(operation, instanceId="left"), dict(operation, instanceId="right")],
            "observationContract": "git-observation", "executionAuthorization": False}


class ReportSchemaTests(unittest.TestCase):
    def setUp(self):
        self.validator = validator("analysis-report.schema.json")
        self.report = analysis.analyze(json.loads((ROOT / "examples/analysis/file-edits.json").read_text()))

    def test_a_report_of_the_current_analyzer_is_still_valid(self):
        self.validator.validate(self.report)
        self.assertEqual(self.report["analyzer"]["ruleSet"], analysis_reasons.RULE_SET_EXACT)

    def test_both_rule_set_names_are_accepted_and_no_other(self):
        schema = self.validator.schema
        evidence = schema["properties"]["interactions"]["items"]["properties"]["evidence"]
        for place in (schema["properties"]["analyzer"], evidence):
            self.assertEqual(tuple(place["properties"]["ruleSet"]["enum"]), analysis_reasons.RULE_SETS)
        report = deepcopy(self.report)
        report["analyzer"]["ruleSet"] = analysis_reasons.RULE_SET_PATHS
        for item in report["interactions"]:
            item["evidence"]["ruleSet"] = analysis_reasons.RULE_SET_PATHS
        self.validator.validate(report)
        report["analyzer"]["ruleSet"] = "another-rule-set-v3"
        self.assertTrue(list(self.validator.iter_errors(report)))

    def test_each_rule_set_has_its_evidence_method_and_no_other_is_accepted(self):
        method = self.validator.schema["properties"]["interactions"]["items"]["properties"]["evidence"][
            "properties"]["method"]
        self.assertEqual(tuple(method["enum"]), tuple(analysis_reasons.EVIDENCE_METHODS.values()))
        self.assertEqual(tuple(analysis_reasons.EVIDENCE_METHODS), analysis_reasons.RULE_SETS)
        self.assertEqual(self.report["interactions"][0]["evidence"]["method"],
                         analysis_reasons.EVIDENCE_METHODS[analysis_reasons.RULE_SET_EXACT])
        report = deepcopy(self.report)
        for item in report["interactions"]:
            item["evidence"]["method"] = analysis_reasons.EVIDENCE_METHODS[analysis_reasons.RULE_SET_PATHS]
        self.validator.validate(report)
        report["interactions"][0]["evidence"]["method"] = "another-method"
        self.assertTrue(list(self.validator.iter_errors(report)))

    def test_an_interaction_may_carry_a_textual_merge_result(self):
        for status in analysis_reasons.TEXTUAL_MERGE_STATUSES:
            report = deepcopy(self.report)
            report["interactions"][0]["textualMerge"] = {"status": status}
            self.validator.validate(report)
        report["interactions"][0]["textualMerge"] = {"status": "unavailable", "reason": "git-too-old"}
        self.validator.validate(report)
        for bad in ({}, {"status": "merged"}, {"status": "clean", "paths": ["a.txt"]},
                    {"status": "unavailable", "reason": "CONFLICT (content): a.txt"}, "clean"):
            report["interactions"][0]["textualMerge"] = bad
            self.assertTrue(list(self.validator.iter_errors(report)), bad)


class ProvenanceSchemaTests(unittest.TestCase):
    def setUp(self):
        self.validator = validator("git-analysis-provenance.schema.json")

    def test_provenance_without_the_new_fields_is_still_valid(self):
        self.validator.validate(provenance())

    def test_merge_base_and_textual_merge_results_are_optional_members(self):
        value = provenance()
        value["operations"][0]["mergeBase"] = COMMIT
        value["operations"][0]["baseTextualMerge"] = {"status": "conflict"}
        value["operations"][1]["baseTextualMerge"] = {"status": "unavailable", "reason": "timeout"}
        value["textualMerge"] = [{"left": "left", "right": "right", "status": status}
                                 for status in analysis_reasons.TEXTUAL_MERGE_STATUSES]
        value["textualMerge"].append({"left": "left", "right": "right", "status": "unavailable", "reason": "budget"})
        self.validator.validate(value)

    def test_malformed_new_fields_are_refused(self):
        def changed(change):
            value = provenance()
            change(value)
            return value
        cases = (
            lambda v: v["operations"][0].update(mergeBase="main"),
            lambda v: v["operations"][0].update(mergeBase=[COMMIT, COMMIT]),
            lambda v: v["operations"][0].update(baseTextualMerge={"status": "ok"}),
            lambda v: v["operations"][0].update(baseTextualMerge={}),
            lambda v: v["operations"][0].update(baseTextualMerge={"reason": "timeout"}),
            lambda v: v.update(textualMerge=[{"left": "left", "right": "right", "status": "clean", "paths": ["a"]}]),
            lambda v: v.update(textualMerge=[{"left": "left", "right": "right", "status": "clean", "extra": 1}]),
            lambda v: v["operations"][0].update(baseTextualMerge={"status": "clean", "output": "text"}),
            lambda v: v.update(textualMerge={"left": "left", "right": "right", "status": "clean"}),
            lambda v: v.update(textualMerge=[{"left": "left", "status": "clean"}]),
            lambda v: v.update(textualMerge=[{"left": "left", "right": "right", "status": "maybe"}]),
            lambda v: v.update(textualMerge=[{"left": "left", "right": "right", "status": "unavailable",
                                              "reason": "fatal: bad object"}]),
            lambda v: v.update(mergeBase=COMMIT),
            lambda v: v.update(executionAuthorization=True),
        )
        for index, change in enumerate(cases):
            self.assertTrue(list(self.validator.iter_errors(changed(change))), index)


if __name__ == "__main__":
    unittest.main()
