# SPDX-License-Identifier: AGPL-3.0-only
"""The false-safe corpus counts zero on the analyzer and above zero on a mutant with the old rule."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from agent_braid import analysis, analysis_reasons
from scripts import run_false_safe_corpus as corpus_runner

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "examples/analysis/false-safe-corpus.json"
CLASSES = {"independent-candidate", "ordered", "conflicting", "unknown"}


def exact_strings_only(left: dict, right: dict, _check=None) -> tuple[list[str], bool, list[str]]:
    """The comparison of rule set exact-resource-footprints-v1: resources are shared only when equal."""
    shared = sorted(set(left) & set(right))
    return shared, any((left[resource] | right[resource]) & analysis.WRITE_LIKE for resource in shared), []


def main(*arguments: str) -> tuple[int, dict]:
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        status = corpus_runner.main(list(arguments))
    return status, json.loads(output.getvalue())


def main_on(*routes: str) -> tuple[int, dict]:
    """The cases of some routes only: a mutant of the Git adapter does not change the others."""
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    corpus["cases"] = [case for case in corpus["cases"] if case["route"] in routes]
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "corpus.json"
        path.write_text(json.dumps(corpus), encoding="utf-8")
        return main(str(path))


class CorpusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
        cls.status, cls.output = main()

    def test_the_corpus_is_well_formed_and_names_the_rule_set(self):
        cases = self.corpus["cases"]
        self.assertEqual(self.corpus["ruleSet"], analysis_reasons.RULE_SET_PATHS)
        self.assertEqual(len({case["id"] for case in cases}), len(cases))
        for case in cases:
            self.assertIn(case["route"], corpus_runner.ROUTES, case["id"])
            self.assertIn(case["expected"], CLASSES, case["id"])
            self.assertTrue(case["family"], case["id"])
        self.assertTrue(all(item["id"] and item["description"] for item in self.corpus["knownUnsound"]))

    def test_it_holds_the_fifteen_scenarios_of_the_two_benchmarks_with_their_expected_class(self):
        expected = {case["id"]: case["expected"] for case in self.corpus["cases"]}
        for name in ("software-benchmark.json", "git-benchmark.json"):
            for scenario in json.loads((ROOT / "examples/analysis" / name).read_text(encoding="utf-8"))["scenarios"]:
                self.assertEqual(expected.get(scenario["id"]), scenario["expected"], scenario["id"])

    def test_every_route_has_cases_that_must_not_be_independent_and_controls_that_must(self):
        for route in ("aim", "git"):
            classes = {case["expected"] for case in self.corpus["cases"] if case["route"] == route}
            self.assertEqual(classes, CLASSES, route)
        self.assertTrue(any(case["route"] == "units" for case in self.corpus["cases"]))
        # The units kind through the MCP service never answers independent: a conflict, a pair its
        # path rule leaves undecided, and the disjoint control it refuses.
        tool = {(case["family"], case["expected"]) for case in self.corpus["cases"] if case["route"] == "units-tool"}
        self.assertEqual({expected for _, expected in tool}, {"conflicting", "unknown"})
        self.assertLessEqual({"directory-contains-file", "path-left-undecided", "control-disjoint",
                              "effect-never-independent"}, {family for family, _ in tool})
        # A case with `answered` must get a report: there the refusal would send the caller to aim for nothing.
        answered = {case["id"] for case in self.corpus["cases"] if case.get("answered")}
        self.assertEqual(answered, {"FS-UNITS-107", "FS-UNITS-108", "FS-UNITS-109"})

    def test_the_units_tool_with_the_old_string_comparison_misses_its_conflicts(self):
        """The mutant redirects a directory and a file inside it as if they were disjoint."""
        from agent_braid import tooling_mcp

        def exact_strings(records):
            users = {}
            for index, record in enumerate(records):
                for effect in record["effects"]["declared"]:
                    users.setdefault(effect["resource"], set()).add(index)
            return len(records) > 1 and not any(len(indexes) > 1 for indexes in users.values())

        with mock.patch.object(tooling_mcp, "_units_disjoint", exact_strings):
            status, output = main()
        self.assertEqual(status, 2)  # wrong answers, none of them independent
        self.assertEqual(output["falseSafeCount"], 0)
        # 107 and 109 must be answered with a report, and the mutant refuses them as disjoint.
        self.assertEqual(output["mismatchIds"], ["FS-UNITS-101", "FS-UNITS-103", "FS-UNITS-107", "FS-UNITS-109"])

    def test_the_units_tool_that_ignores_effect_kinds_refuses_what_aim_could_not_decide(self):
        """The mutant is the path rule alone, as it was before effect kinds counted."""
        from agent_braid import tooling_mcp

        def paths_only(records):
            footprints = [{effect["resource"]: {effect["kind"]} for effect in record["effects"]["declared"]}
                          for record in records]
            return len(records) > 1 and not any(
                written or undecided for _, written, undecided in (
                    analysis.footprint_overlaps(left, right)
                    for index, left in enumerate(footprints) for right in footprints[index + 1:]))

        with mock.patch.object(tooling_mcp, "_units_disjoint", paths_only):
            status, output = main()
        self.assertEqual((status, output["falseSafeCount"]), (2, 0))
        self.assertEqual(output["mismatchIds"], ["FS-UNITS-107", "FS-UNITS-108"])
        self.assertEqual([item["error"] for item in output["results"] if item["id"] == "FS-UNITS-107"], ["ValueError"])

    def test_the_analyzer_gives_no_false_independent_and_every_expected_class(self):
        self.assertEqual(self.output["falseSafeCount"], 0, self.output["falseSafeIds"])
        self.assertEqual(self.output["mismatchIds"], [])
        self.assertEqual(self.output["falseSerializationCount"], 0)
        self.assertEqual(self.output["classificationAgreement"], len(self.corpus["cases"]))
        self.assertEqual(self.status, 0)

    def test_the_working_tree_cases_hold_what_git_hides_and_their_controls(self):
        cases = [case for case in self.corpus["cases"] if case["route"] == "git-worktree"]
        self.assertEqual({case["expected"] for case in cases},
                         {"unknown", "conflicting", "independent-candidate", "ordered"})
        families = {case["family"] for case in cases}
        self.assertLessEqual({"index-mark", "ignored-file", "nested-repository", "working-tree-with-no-change",
                              "control-nested-repository", "control-hidden-paths-nobody-else-writes",
                              "index-mark-on-a-file-that-is-gone", "staged-only", "control-whole-ignored-directory",
                              "control-staged-on-another-path", "working-tree-on-top-of-a-commit-source",
                              "control-ignored-files-in-two-working-trees", "merge-that-is-not-committed",
                              "rebase-that-stopped", "ignored-file-on-a-path-that-only-an-index-holds",
                              "control-ignored-file-and-an-index-only-change-elsewhere",
                              "control-submodule-that-is-not-checked-out"}, families)
        results = {item["id"]: item for item in self.output["results"]}
        first = {"index-mark": analysis_reasons.HIDDEN_INDEX_MARK, "ignored-file": analysis_reasons.HIDDEN_UNTRACKED,
                 "nested-repository": analysis_reasons.HIDDEN_NESTED,
                 "index-mark-on-a-file-that-is-gone": analysis_reasons.HIDDEN_INDEX_MARK,
                 "staged-only": analysis_reasons.HIDDEN_STAGED,
                 "working-tree-on-top-of-a-commit-source": analysis_reasons.SOURCE_ANCESTRY,
                 "commit-source-on-top-of-the-head-of-a-working-tree": analysis_reasons.SHARED_HISTORY,
                 "working-tree-with-no-change": analysis_reasons.WORKTREE_UNCHANGED,
                 "merge-that-is-not-committed": analysis_reasons.WORKTREE_MIDWAY,
                 "rebase-that-stopped": analysis_reasons.WORKTREE_MIDWAY,
                 "ignored-file-on-a-path-that-only-an-index-holds": analysis_reasons.HIDDEN_UNTRACKED,
                 "submodule-in-two-working-trees": analysis_reasons.HIDDEN_SUBMODULE,
                 "nested-repositories-on-one-path": analysis_reasons.HIDDEN_NESTED,
                 "commit-that-the-files-put-back": analysis_reasons.HIDDEN_COMMITTED,
                 "empty-directory-where-a-file-is-added": analysis_reasons.HIDDEN_ON_DISK}
        for case in cases:
            if case["family"] in first:
                self.assertEqual(results[case["id"]]["reasons"][0], first[case["family"]], case["id"])

    def test_a_working_tree_read_without_what_git_hides_fails_the_run(self):
        """The mutant is the adapter as it was: it asks Git for changes and untracked files only."""
        from agent_braid import git_adapter
        with mock.patch.object(git_adapter, "_hidden", lambda *arguments: {}):
            status, output = main_on("git-worktree")
        self.assertEqual(status, 1)
        # FS-WT-015 stays right: it is behind a moved base, where a working tree is never independent.
        self.assertEqual(output["falseSafeIds"], ["FS-WT-001", "FS-WT-002", "FS-WT-003", "FS-WT-004", "FS-WT-005",
                                                  "FS-WT-006", "FS-WT-007", "FS-WT-010", "FS-WT-011", "FS-WT-012",
                                                  "FS-WT-013", "FS-WT-014", "FS-WT-018", "FS-WT-019", "FS-WT-020",
                                                  "FS-WT-021", "FS-WT-022", "FS-WT-023", "FS-WT-024", "FS-WT-027"])

    def test_the_service_gives_every_case_its_class(self):
        """Every case through `analyze-work` of the MCP service, and not through the functions below it."""
        status, output = main("--service")
        self.assertEqual((status, output["falseSafeIds"], output["mismatchIds"], output["answeredBy"]), (0, [], [], "service"))
        self.assertEqual(output["caseCount"], len(self.corpus["cases"]))
        for case in self.corpus["cases"]:
            if "expectedByService" in case:  # only the merge as text decides more, and never towards independence
                self.assertEqual((case["expected"], case["expectedByService"]), ("unknown", "conflicting"), case["id"])

    def test_diffs_that_obey_the_setting_of_a_submodule_fail_the_run(self):
        """The mutant is the adapter as it was: a `.gitmodules` with `ignore = all` hides the move of a submodule."""
        from agent_braid import git_analysis_env
        with mock.patch.object(git_analysis_env, "DIFF_OPTIONS", git_analysis_env.DIFF_OPTIONS[:-1]):
            status, output = main_on("git")
        self.assertEqual(status, 1)
        self.assertEqual(output["falseSafeIds"], ["FS-GIT-016", "FS-GIT-017", "FS-GIT-018", "FS-GIT-019"])

    def test_sources_read_without_their_shared_history_fail_the_run(self):
        """The mutant is the adapter as it was: each source is compared from the base, and no source with another."""
        from agent_braid import git_adapter
        with mock.patch.object(git_adapter, "_related", lambda *arguments: {}):
            status, output = main_on("git", "git-worktree")
        self.assertEqual(status, 1)
        # FS-GIT-012 is not among them: two sources at one commit have the same paths, and that is a conflict.
        self.assertEqual(output["falseSafeIds"], ["FS-GIT-010", "FS-GIT-011", "FS-GIT-013", "FS-WT-017"])
        self.assertEqual(output["mismatchIds"], ["FS-GIT-010", "FS-GIT-011", "FS-GIT-012", "FS-GIT-013", "FS-WT-016",
                                                 "FS-WT-017"])

    def test_a_git_case_can_put_its_sources_behind_a_moved_base(self):
        moved = [case for case in self.corpus["cases"] if "movedBase" in case]
        self.assertTrue(moved)
        for case in moved:
            self.assertIn(case["route"], ("git", "git-worktree"), case["id"])
        # An empty source behind a moved base is not a fact about the base tip: never independent.
        empty = [case["id"] for case in moved if not any(case["left"].get(key) for key in ("write", "delete", "binary"))]
        self.assertTrue(empty)
        results = {item["id"]: item for item in self.output["results"]}
        for identifier in empty:
            self.assertEqual(results[identifier]["actual"], "unknown", identifier)
            self.assertEqual(results[identifier]["reasons"][0], analysis_reasons.NO_EFFECTS, identifier)

    def test_without_the_moved_base_the_same_sources_are_an_independent_candidate(self):
        changed = json.loads(CORPUS.read_text(encoding="utf-8"))
        # The cases whose only doubt is the base: not the ones with a hidden path, with a source on the other or on the
        # later base, or with a submodule, which is always in doubt.
        changed["cases"] = [{key: value for key, value in case.items() if key != "movedBase"}
                            for case in changed["cases"] if "movedBase" in case and case["route"] == "git"
                            and not case["right"].get("onTopOfLeft") and not case["right"].get("onMovedBase")
                            and "baseLinks" not in case]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "corpus.json"
            path.write_text(json.dumps(changed), encoding="utf-8")
            _, output = main(str(path))
        self.assertEqual({item["actual"] for item in output["results"]}, {"independent-candidate"})

    def test_the_output_names_the_corpus_bytes_the_rule_set_and_the_counts(self):
        self.assertEqual(self.output["corpusSha256"], hashlib.sha256(CORPUS.read_bytes()).hexdigest())
        self.assertEqual(self.output["ruleSet"], analysis.RULE_SET)
        self.assertEqual(self.output["caseCount"], len(self.corpus["cases"]))
        self.assertEqual(sum(self.output["caseCountByRoute"].values()), self.output["caseCount"])
        self.assertEqual([item["id"] for item in self.output["results"]],
                         [case["id"] for case in self.corpus["cases"]])
        self.assertIn("commit", self.output)

    def test_a_mutant_analyzer_with_the_old_rule_fails_the_run(self):
        with mock.patch.object(analysis, "footprint_overlaps", exact_strings_only):
            status, output = main()
        self.assertEqual(status, 1)
        self.assertGreater(output["falseSafeCount"], 0)
        false_safe = set(output["falseSafeIds"])
        # Every route that can answer independent shows the old rule's wrong answer.
        self.assertIn("FS-AIM-001", false_safe)
        self.assertIn("FS-AIM-011", false_safe)
        self.assertIn("FS-GIT-001", false_safe)
        self.assertIn("FS-GIT-003", false_safe)
        self.assertEqual(output["caseCount"], len(self.corpus["cases"]))

    def test_a_mutant_that_always_answers_independent_fails_the_run(self):
        original = analysis._interaction

        def always_independent(left, right, ancestors, *rest):
            interaction = original(left, right, ancestors, *rest)
            return {**interaction, "classification": "independent-candidate"}

        with mock.patch.object(analysis, "_interaction", always_independent):
            status, output = main()
        self.assertEqual(status, 1)
        # Behind a moved base the Git adapter sets the class after the analyzer, so its cases stay right.
        # So does the units tool when it refuses disjoint units: it never asks the analyzer.
        # And so do the working-tree cases that are unknown: there too the adapter has the last word.
        # It has it as well for two sources that share commits which the base does not hold.
        wrong = {case["id"] for case in self.corpus["cases"]
                 if case["expected"] != "independent-candidate" and "movedBase" not in case
                 and (case["route"], case["family"]) != ("units-tool", "control-disjoint")
                 and (case["route"], case["expected"]) != ("git-worktree", "unknown")
                 and not any(key in case or key in case["right"] for key in ("shared", "onTopOfLeft", "sameAsLeft"))}
        self.assertEqual(set(output["falseSafeIds"]), wrong)

    def test_a_wrong_answer_that_is_not_independent_is_counted_apart(self):
        changed = json.loads(CORPUS.read_text(encoding="utf-8"))
        changed["cases"] = [dict(case, expected="independent-candidate") if case["id"] == "FS-AIM-001" else case
                            for case in changed["cases"] if case["route"] == "aim"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "corpus.json"
            path.write_text(json.dumps(changed), encoding="utf-8")
            status, output = main(str(path))
        self.assertEqual(status, 2)
        self.assertEqual((output["falseSafeCount"], output["mismatchIds"]), (0, ["FS-AIM-001"]))
        self.assertEqual(output["falseSerializationCount"], 1)

    def test_a_case_that_cannot_run_is_a_mismatch_and_the_run_goes_on(self):
        changed = json.loads(CORPUS.read_text(encoding="utf-8"))
        changed["cases"] = [case for case in changed["cases"] if case["route"] == "aim"]
        changed["cases"][0] = dict(changed["cases"][0], left={"effects": [["no-such-kind", "a"]], "coverage": "complete"})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "corpus.json"
            path.write_text(json.dumps(changed), encoding="utf-8")
            status, output = main(str(path))
        self.assertEqual(status, 2)
        self.assertEqual(output["mismatchIds"], [changed["cases"][0]["id"]])
        self.assertEqual(output["results"][0]["actual"], "error")
        self.assertEqual(output["caseCount"], len(changed["cases"]))

    def test_an_inherited_git_environment_does_not_reach_the_git_cases(self):
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.dict("os.environ", {"GIT_DIR": directory, "GIT_WORK_TREE": directory,
                                               "GIT_INDEX_FILE": str(Path(directory) / "index")}):
            status, output = main()
        self.assertEqual((status, output["mismatchIds"]), (0, []))
        self.assertEqual(output["commit"], self.output["commit"])


class InstalledPackageTests(unittest.TestCase):
    """``--installed``: the corpus runs on a package that is not the checkout's (the plugin build job)."""

    SCRIPT = ROOT / "scripts/run_false_safe_corpus.py"

    def run_script(self, site: Path | None, *arguments: str) -> tuple[int, str]:
        # -I keeps the working directory and the script's directory off the import path, as the job does.
        code = ("import runpy, sys\n"
                f"sys.path[:0] = {[str(site)] if site else []!r}\n"
                f"sys.argv = [{str(self.SCRIPT)!r}, *{list(arguments)!r}]\n"
                f"runpy.run_path({str(self.SCRIPT)!r}, run_name='__main__')\n")
        result = subprocess.run([sys.executable, "-I", "-B", "-c", code], capture_output=True, text=True, cwd=ROOT)
        return result.returncode, result.stdout

    def copy(self, directory: str) -> Path:
        site = Path(directory) / "site"
        # The service of the units-tool cases imports research.lab, which the plugin package ships too.
        for package in ("agent_braid", "research/lab"):
            shutil.copytree(ROOT / package, site / package, ignore=shutil.ignore_patterns("__pycache__"))
        return site

    def test_the_package_on_the_import_path_is_the_one_that_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            site = self.copy(directory)
            status, text = self.run_script(site, "--installed")
            output = json.loads(text)
            self.assertEqual((status, output["analyzerSource"], output["falseSafeCount"]), (0, "installed", 0))
            self.assertEqual(output["caseCount"], len(json.loads(CORPUS.read_text(encoding="utf-8"))["cases"]))
            # The copy with the folded comparison taken out: the same script and corpus now fail.
            module = site / "agent_braid/analysis.py"
            source = module.read_text(encoding="utf-8")
            line = "_place(root, tuple(_fold_path(segments)), "
            self.assertEqual(source.count(line), 1)
            # ... and with the rule for one name in two spellings, which joins the same pairs by another way.
            second = "if \"case-or-unicode\" not in causes and _respelled(root, facing):"
            self.assertEqual(source.count(second), 1)
            module.write_text(source.replace(line, "_place(root, tuple(segments), ").replace(second, "if False:"),
                              encoding="utf-8")
            status, text = self.run_script(site, "--installed")
            output = json.loads(text)
            self.assertEqual((status, output["analyzerSource"]), (1, "installed"))
            self.assertIn("FS-AIM-011", output["falseSafeIds"])
            self.assertIn("FS-AIM-045", output["falseSafeIds"])

    def test_the_package_of_the_checkout_is_refused(self):
        status, text = self.run_script(ROOT, "--installed")
        self.assertEqual((status, text), (64, ""))

    def test_without_the_option_the_checkout_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            status, text = self.run_script(None)
        output = json.loads(text)
        self.assertEqual((status, output["analyzerSource"], output["falseSafeCount"]), (0, "checkout", 0))


if __name__ == "__main__":
    unittest.main()
