# SPDX-License-Identifier: AGPL-3.0-only
"""Reasons and evidence of a report: one source for the sentences, one rule set, one method."""

from __future__ import annotations

import ast
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from jsonschema import Draft202012Validator

from agent_braid import analysis, analysis_reasons, git_adapter, system_one_shadow, units
from tests.test_analysis_paths import record
from tests.test_footprint_overlap import CASES

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas/0.1.0-alpha"
# Modules that put a reason into an analysis report.
WRITERS = ("agent_braid/analysis.py", "agent_braid/git_adapter.py", "agent_braid/units.py")


def schema(name: str) -> dict:
    return json.loads((SCHEMAS / name).read_text(encoding="utf-8"))


def aim_reports():
    """Reports that between them carry every sentence the analyzer writes."""
    for left, right, _, _ in CASES:
        for kinds in (("write", "write"), ("read", "read"), ("emit", "write")):
            for coverage in ("complete", "partial"):
                yield analysis.analyze([record("left", [(kinds[0], left)], coverage=coverage),
                                        record("right", [(kinds[1], right)])])
    yield analysis.analyze([record("left", []), record("right", [("write", "a")])])
    yield analysis.analyze([record("left", [("write", "a")], read_versions={"c": 1}), record("right", [("write", "b")])])
    yield analysis.analyze([record("left", [("write", "a")]), record("right", [("write", "b")], dependencies=["left"])])
    yield units.analyze({"unitsRequestVersion": units.UNITS_REQUEST_VERSION, "units": [
        {"id": "left", "effects": [{"kind": "write", "resource": "src"}]},
        {"id": "right", "effects": [{"kind": "write", "resource": "src/a.py"}]}]}, "0" * 32)["report"]


class GitReports(unittest.TestCase):
    """Git reports of every option, over sources that draw each Git sentence a test repository can."""

    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.repo = Path(cls.temporary.name).resolve() / "repo"
        cls.repo.mkdir()
        git = cls.git
        git("init", "-q", "-b", "main")
        git("config", "user.name", "Agent Braid Test")
        git("config", "user.email", "test@example.invalid")
        for name in ("x.txt", "y.txt", "z.txt"):
            (cls.repo / name).write_text(f"base {name}\n")
        git("add", ".")
        git("commit", "-q", "-m", "base")
        first = git("rev-parse", "HEAD").strip()
        for branch, path in (("left", "x.txt"), ("right", "y.txt"), ("same", "x.txt"), ("drift", "z.txt")):
            git("checkout", "-q", "-b", branch, first)
            (cls.repo / path).write_text(f"{branch}\n")
            git("commit", "-q", "-am", branch)
        git("checkout", "-q", "-b", "empty", first)
        git("commit", "-q", "--allow-empty", "-m", "empty")
        git("checkout", "-q", "-b", "merged", first)
        (cls.repo / "y.txt").write_text("merged\n")
        git("commit", "-q", "-am", "merged")
        git("checkout", "-q", "main")
        git("merge", "-q", "--no-ff", "-m", "merge", "merged")
        (cls.repo / "z.txt").write_text("main moved\n")
        git("commit", "-q", "-am", "main moved")
        cls.first = first
        cls.reports = []
        pairs = (("left", "right"), ("left", "same"), ("left", "drift"), ("left", "empty"), ("left", "merged"),
                 ("left", "main"), ("empty", "empty~0"))
        for left, right in pairs:
            for options in ({"allow_moved_base": True}, {"allow_moved_base": True, "textual_merge": True}):
                cls.reports.append(cls.run_git(left, right, "main", **options))
        for options in ({}, {"textual_merge": True}):
            cls.reports.append(cls.run_git("left", "right", first, **options))
            cls.reports.append(cls.run_git("left", "empty", first, **options))

    @classmethod
    def git(cls, *args):
        return subprocess.run(["git", "-C", str(cls.repo), *args], text=True, capture_output=True, check=True).stdout

    @classmethod
    def run_git(cls, left, right, base, **options):
        request = {"gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(cls.repo), "baseRevision": base,
                   "operations": [{"instanceId": name, "attemptId": name + "-1", "dependencies": [],
                                   "uncertainPaths": [], "source": {"kind": "commit", "revision": revision}}
                                  for name, revision in (("left", left), ("right", right))]}
        return git_adapter.analyze_git_with_provenance(request, **options)

    def test_git_reports_and_their_provenance_agree(self):
        report_schema = Draft202012Validator(schema("analysis-report.schema.json"))
        provenance_schema = Draft202012Validator(schema("git-analysis-provenance.schema.json"))
        seen = set()
        for report, provenance in self.reports:
            report_schema.validate(report)
            provenance_schema.validate(provenance)
            self.assertEqual(analysis_reasons.evidence_disagreements(report), [])
            self.assertEqual(report["analyzer"]["ruleSet"], analysis.RULE_SET)
            # The provenance names no rule set and no method; the digest binds it to this report.
            self.assertEqual(provenance["reportInputDigest"], report["inputDigest"])
            self.assertNotIn("ruleSet", json.dumps(provenance))
            self.assertEqual(report["analysisId"], analysis._digest({**report, "analysisId": None}))
            for interaction in report["interactions"]:
                seen.update(interaction["reasons"])
                self.assertTrue(set(interaction["reasons"]) <= set(analysis_reasons.REASON_CODES))
            episode = system_one_shadow.build_episode(report, "analyze-work", "git")
            system_one_shadow.validate_episode(episode)
            self.assertNotEqual(episode["systemOne"].get("reason"), "unmapped-reason")
            self.assertEqual(episode["pairsRecorded"], len(report["interactions"]))
            self.assertEqual(episode["analyzer"]["ruleSet"], report["analyzer"]["ruleSet"])
        self.assertTrue({analysis_reasons.BASE_DRIFT, analysis_reasons.SOURCE_MERGED, analysis_reasons.NO_EFFECTS,
                         analysis_reasons.TEXTUAL_CLEAN, analysis_reasons.TEXTUAL_CONFLICT,
                         analysis_reasons.OVERLAPPING_WRITE, analysis_reasons.PATHS_DISJOINT} <= seen, seen)


class ReasonSourceTests(unittest.TestCase):
    def test_no_module_that_writes_a_report_holds_a_reason_sentence_of_its_own(self):
        # A string of a writer module that reads as a sentence about a pair is in the shared table.
        table = set(analysis_reasons.REASON_CODES)
        for name in WRITERS:
            tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in table:
                    self.fail(f"{name} line {node.lineno} holds a reason sentence as a literal")

    def test_every_reason_a_report_carries_is_a_shared_sentence_with_a_shadow_code(self):
        seen = set()
        for report in aim_reports():
            for interaction in report["interactions"]:
                seen.update(interaction["reasons"])
            episode = system_one_shadow.build_episode(report, "analyze-work", "aim")
            system_one_shadow.validate_episode(episode)
            self.assertNotEqual(episode["systemOne"].get("reason"), "unmapped-reason")
            self.assertEqual(episode["pairsRecorded"], len(report["interactions"]))
        self.assertTrue(seen <= set(analysis_reasons.REASON_CODES), seen - set(analysis_reasons.REASON_CODES))
        retired = {analysis_reasons.EXACT_SHARED_WRITE, analysis_reasons.EXACT_DISJOINT,
                   analysis_reasons.EXACT_NO_WRITE_CONFLICT}
        git_only = {sentence for sentence, code in analysis_reasons.REASON_CODES.items()
                    if code in {"base-drift", "base-textual-conflict", "textual-conflict", "textual-clean",
                                "textual-unavailable", "source-merged", "merge-base-ambiguous",
                                "history-incomplete", "source-ancestry"}}
        # Sentences of the Git adapter about a working-tree source, under codes that the analyzer has too.
        git_only |= {analysis_reasons.HIDDEN_INDEX_MARK, analysis_reasons.HIDDEN_STAGED, analysis_reasons.HIDDEN_UNTRACKED,
                     analysis_reasons.HIDDEN_NESTED, analysis_reasons.WORKTREE_UNCHANGED,
                     analysis_reasons.WORKTREE_MIDWAY, analysis_reasons.WORKTREE_UNREAD, analysis_reasons.HIDDEN_COMMITTED,
                     analysis_reasons.HIDDEN_SUBMODULE, analysis_reasons.HIDDEN_UNREADABLE,
                     analysis_reasons.HIDDEN_ON_DISK}
        self.assertEqual(seen, set(analysis_reasons.REASON_CODES) - retired - git_only)

    def test_the_shadow_table_is_the_shared_table(self):
        self.assertEqual(system_one_shadow.REASON_TABLE, analysis_reasons.REASON_CODES)
        self.assertEqual(set(analysis_reasons.REASON_CODES.values()), set(system_one_shadow.REASON_CODES))


class EvidenceAgreementTests(unittest.TestCase):
    def test_rule_set_and_method_agree_in_every_report_of_the_analyzer(self):
        method = analysis_reasons.EVIDENCE_METHODS[analysis.RULE_SET]
        for report in aim_reports():
            self.assertEqual(analysis_reasons.evidence_disagreements(report), [])
            self.assertEqual(report["analyzer"]["ruleSet"], analysis.RULE_SET)
            for interaction in report["interactions"]:
                self.assertEqual((interaction["evidence"]["ruleSet"], interaction["evidence"]["method"]),
                                 (analysis.RULE_SET, method))

    def test_a_report_that_mixes_them_is_named(self):
        report = analysis.analyze([record("a", [("write", "x")]), record("b", [("write", "y")]),
                                   record("c", [("write", "z")])])
        self.assertEqual(analysis_reasons.evidence_disagreements(report), [])
        mixed = deepcopy(report)
        mixed["interactions"][1]["evidence"]["method"] = analysis_reasons.EVIDENCE_METHODS[
            analysis_reasons.RULE_SET_EXACT]
        self.assertEqual(analysis_reasons.evidence_disagreements(mixed), ["method:1"])
        mixed = deepcopy(report)
        mixed["interactions"][2]["evidence"]["ruleSet"] = analysis_reasons.RULE_SET_EXACT
        self.assertEqual(analysis_reasons.evidence_disagreements(mixed), ["rule-set:2", "method:2"])
        mixed = deepcopy(report)
        mixed["analyzer"]["ruleSet"] = "another-rule-set-v3"
        self.assertEqual(analysis_reasons.evidence_disagreements(mixed),
                         ["analyzer-rule-set", "rule-set:0", "rule-set:1", "rule-set:2"])
        # The schema accepts each of these values on its own; only the function ties them.
        old = deepcopy(report)
        old["analyzer"]["ruleSet"] = analysis_reasons.RULE_SET_EXACT
        for interaction in old["interactions"]:
            interaction["evidence"].update(ruleSet=analysis_reasons.RULE_SET_EXACT,
                                           method=analysis_reasons.EVIDENCE_METHODS[analysis_reasons.RULE_SET_EXACT])
        self.assertEqual(analysis_reasons.evidence_disagreements(old), [])

    def test_the_schema_lists_the_same_rule_sets_and_methods(self):
        report = schema("analysis-report.schema.json")
        evidence = report["properties"]["interactions"]["items"]["properties"]["evidence"]["properties"]
        self.assertEqual(tuple(report["properties"]["analyzer"]["properties"]["ruleSet"]["enum"]),
                         analysis_reasons.RULE_SETS)
        self.assertEqual(tuple(evidence["ruleSet"]["enum"]), analysis_reasons.RULE_SETS)
        self.assertEqual(tuple(evidence["method"]["enum"]),
                         tuple(analysis_reasons.EVIDENCE_METHODS[name] for name in analysis_reasons.RULE_SETS))

    def test_stored_reports_agree(self):
        # Every analysis report kept as an example or a fixture.
        checked = 0
        for path in sorted([*(ROOT / "examples").rglob("*.json"), *(ROOT / "tests/fixtures").rglob("*.json")]):
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            stack = [value]
            while stack:
                item = stack.pop()
                if isinstance(item, dict):
                    if (isinstance(item.get("analyzer"), dict) and "ruleSet" in item["analyzer"]
                            and isinstance(item.get("interactions"), list)
                            and all(isinstance(pair, dict) and "evidence" in pair for pair in item["interactions"])):
                        checked += 1
                        self.assertEqual(analysis_reasons.evidence_disagreements(item), [], path.name)
                    stack.extend(item.values())
                elif isinstance(item, list):
                    stack.extend(item)
        self.assertGreater(checked, 0)


if __name__ == "__main__":
    unittest.main()
