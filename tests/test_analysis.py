# SPDX-License-Identifier: AGPL-3.0-only

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from jsonschema import Draft202012Validator

from agent_braid.analysis import InvalidAnalysis, analyze
from scripts.run_software_benchmark import run


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/analysis/file-edits.json"
CONFLICT_EXAMPLE = ROOT / "examples/analysis/file-edits-conflict.json"


class AnalyzerTests(unittest.TestCase):
    def input(self):
        return json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def test_complete_disjoint_footprints_are_candidates_not_authorization(self):
        report = analyze(self.input())
        self.assertEqual(report["interactions"][0]["classification"], "independent-candidate")
        self.assertFalse(report["executionAuthorization"])
        self.assertIn("requires-execution-contract-before-parallelism",
                      report["interactions"][0]["constraints"])

    def test_shipped_conflict_example_serializes_a_shared_write(self):
        report = analyze(json.loads(CONFLICT_EXAMPLE.read_text(encoding="utf-8")))
        self.assertEqual(report["interactions"][0]["classification"], "conflicting")
        self.assertIn("serialize-or-isolate", report["interactions"][0]["constraints"])
        self.assertFalse(report["executionAuthorization"])

    def test_overlap_dependency_partial_and_external_are_conservative(self):
        value = self.input()
        operations = value["operations"]
        operations[1]["effects"]["declared"][0]["resource"] = \
            operations[0]["effects"]["declared"][0]["resource"]
        self.assertEqual(analyze(value)["interactions"][0]["classification"], "conflicting")
        value = self.input()
        value["operations"][1]["dependencies"] = ["edit-readme"]
        self.assertEqual(analyze(value)["interactions"][0]["classification"], "ordered")
        value = self.input()
        value["operations"][0]["effects"]["coverage"]["status"] = "partial"
        self.assertEqual(analyze(value)["interactions"][0]["classification"], "unknown")
        value = self.input()
        value["operations"][0]["effects"]["declared"][0]["kind"] = "emit"
        self.assertEqual(analyze(value)["interactions"][0]["classification"], "unknown")

    def test_deterministic_and_input_order_independent(self):
        first = analyze(self.input())
        reversed_input = self.input()
        reversed_input["operations"].reverse()
        self.assertEqual(first, analyze(reversed_input))

    def test_read_versions_remain_constraints(self):
        value = self.input()
        value["operations"][0]["readVersions"] = {"repo://agent-braid/README.md": 2}
        interaction = analyze(value)["interactions"][0]
        self.assertIn("validate-read-versions-at-use", interaction["constraints"])

    def test_invalid_and_cyclic_batches_are_rejected(self):
        value = self.input()
        value["operations"][0]["effects"]["coverage"]["status"] = "guaranteed"
        with self.assertRaises(InvalidAnalysis):
            analyze(value)
        value = self.input()
        value["operations"][0]["dependencies"] = ["edit-roadmap"]
        value["operations"][1]["dependencies"] = ["edit-readme"]
        with self.assertRaisesRegex(InvalidAnalysis, "cyclic"):
            analyze(value)

    def test_report_schema(self):
        schema = json.loads((ROOT / "schemas/0.1.0-alpha/analysis-report.schema.json").read_text())
        Draft202012Validator(schema).validate(analyze(self.input()))

    def test_cli_json_text_and_rejection(self):
        for extra in ([], ["--format", "text"]):
            result = subprocess.run(
                [sys.executable, "-m", "agent_braid", "analyze", str(EXAMPLE), *extra],
                cwd=ROOT, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("execution", result.stdout.lower())
        invalid = subprocess.run(
            [sys.executable, "-m", "agent_braid", "analyze", "README.md"],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(invalid.returncode, 2)

    def test_verify_command_preserves_bounded_checker(self):
        valid = ROOT / "examples/contracts/0.2.0-draft/exhaustive.json"
        result = subprocess.run(
            [sys.executable, "-m", "agent_braid", "verify", str(valid)],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "verified")

    def test_software_benchmark_has_no_false_safe_classification(self):
        result = run()
        self.assertEqual(result["falseSafeCount"], 0)
        self.assertEqual(result["falseSerializationCount"], 0)
        self.assertEqual(result["classificationCoverage"], 1.0)
        self.assertEqual(result["analysisCost"], {"unit": "pair evaluations", "value": 9})
        self.assertEqual(result["benchmarkVersion"], "software-m1-v2")
        self.assertEqual(result["conditionBoundScenarioCount"], 1)
        conditioned = next(item for item in result["results"] if item["id"] == "SW-005")
        self.assertEqual(conditioned["actual"], "independent-candidate")
        self.assertEqual(conditioned["requiredConstraint"], "validate-read-versions-at-use")
        self.assertEqual(conditioned["conditionEnforcement"], "required-at-use")
        self.assertEqual(len(result["baselineComparisons"]), 5)
        self.assertEqual(result["classificationAgreement"], result["scenarioCount"])

    def test_software_benchmark_counts_every_mismatch_and_fails(self):
        from unittest.mock import patch
        from scripts import run_software_benchmark

        def always_independent(records):
            interaction = analyze(records)["interactions"][0]
            return {"interactions": [{**interaction, "classification": "independent-candidate"}]}
        with patch.object(run_software_benchmark, "analyze", always_independent), patch("builtins.print"):
            result = run()
            self.assertEqual(run_software_benchmark.main(), 1)
        wrong = [item["id"] for item in result["results"] if item["expected"] != "independent-candidate"]
        self.assertEqual(result["falseSafeCount"], len(wrong))
        self.assertEqual([text.partition(":")[0] for text in result["mismatches"]], wrong)
        self.assertEqual(result["classificationAgreement"], result["scenarioCount"] - len(wrong))

    def test_a_text_that_only_says_that_it_is_equal_is_refused(self):
        class SaysEqual(str):
            __hash__ = str.__hash__

            def __eq__(self, other):
                return True

        for path, word, reason in ((("aimVersion",), "9", "unsupported AIM version"),
                                   (("instanceId",), "other", "invalid instanceId"),
                                   (("effects", "coverage", "status"), "other", "invalid coverage status"),
                                   (("effects", "declared", 0, "kind"), "other", "unsupported effect kind"),
                                   (("effects", "declared", 0, "resource"), "a", "invalid effect resource")):
            value = self.input()
            place = value["operations"][0]
            for name in path[:-1]:
                place = place[name]
            # the hash of the word that is there, so that a set finds it too
            place[path[-1]] = type("Says", (SaysEqual,), {"__hash__": lambda _, word=place[path[-1]]: hash(word)})(word)
            with self.subTest(path), self.assertRaisesRegex(InvalidAnalysis, reason):
                analyze(value)

    def test_a_name_that_only_says_that_it_is_equal_is_refused(self):
        says = type("Says", (str,), {"__hash__": lambda _: hash("aimVersion"), "__eq__": lambda *_: True, "__ne__": lambda *_: False})
        value = self.input()
        record = value["operations"][0]
        value["operations"][0] = {says("other") if name == "aimVersion" else name: child for name, child in record.items()}
        with self.assertRaisesRegex(InvalidAnalysis, "fields do not match"):
            analyze(value)

    def test_a_refusal_for_missing_effects_names_the_form_of_one(self):
        from agent_braid import units
        form = "{kind, resource}"
        for unit in ({"id": "a"}, {"id": "a", "effects": []}, {"id": "a", "effects": "x"}):
            with self.subTest(unit), self.assertRaises(InvalidAnalysis) as caught:
                units.analyze({"unitsRequestVersion": units.UNITS_REQUEST_VERSION, "units": [unit]}, "0" * 32)
            self.assertIn(form, caught.exception.expected)
            self.assertEqual(caught.exception.pointer, "/units/0/effects" if "effects" in unit else "/units/0")
        record = json.loads((ROOT / "examples/analysis/file-edits.json").read_text(encoding="utf-8"))
        record = (record["operations"] if isinstance(record, dict) else record)[0]
        for effects in (None, {}, {**record["effects"], "declared": None}):
            changed = {key: value for key, value in record.items() if key != "effects"}
            if effects is not None:
                changed["effects"] = effects
            with self.subTest(effects=effects), self.assertRaises(InvalidAnalysis) as caught:
                analyze([changed])
            self.assertIn(form, " ".join(error.expected for error in caught.exception.errors))


if __name__ == "__main__":
    unittest.main()
