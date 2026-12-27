# SPDX-License-Identifier: AGPL-3.0-only
"""A Git source with no change: an observed fact only where the adapter observed all of it."""

from __future__ import annotations

import ast
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from agent_braid import analysis_reasons as reasons
from agent_braid import git_adapter
from agent_braid.git_adapter import analyze_git_with_provenance
from agent_braid.system_one_shadow import REASON_TABLE

ROOT = Path(__file__).resolve().parents[1]
INDEPENDENT = "independent-candidate"


class EmptySourceTests(unittest.TestCase):
    """main@1 holds x.txt and y.txt. ``empty`` is a commit with the tree of the commit below it."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Agent Braid Test")
        self.git("config", "user.email", "test@example.invalid")
        for name in ("x.txt", "y.txt"):
            (self.repo / name).write_text(f"base {name}\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "base")
        self.first = self.git("rev-parse", "HEAD").strip()

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-C", str(cwd or self.repo), *args], text=True,
                              capture_output=True, check=True).stdout

    def commit(self, branch, path=None, content="", start=None):
        """One commit on ``branch``; with no path, a commit that changes nothing."""
        self.git("checkout", "-q", *((branch,) if start is None else ("-b", branch, start)))
        if path is None:
            self.git("commit", "-q", "--allow-empty", "-m", f"{branch} empty")
        else:
            (self.repo / path).write_text(content)
            self.git("add", path)
            self.git("commit", "-q", "-m", f"{branch} {path}")
        commit = self.git("rev-parse", "HEAD").strip()
        self.git("checkout", "-q", "main")
        return commit

    def pair(self, left, right, *, uncertain=(), **options):
        def source(value):
            return value if isinstance(value, dict) else {"kind": "commit", "revision": value}
        request = {
            "gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(self.repo), "baseRevision": "main",
            "operations": [
                {"instanceId": "left", "attemptId": "left-1", "source": source(left),
                 "dependencies": [], "uncertainPaths": list(uncertain)},
                {"instanceId": "right", "attemptId": "right-1", "source": source(right),
                 "dependencies": [], "uncertainPaths": []},
            ],
        }
        report, provenance = analyze_git_with_provenance(request, **options)
        interaction, = report["interactions"]
        self.assertFalse(report["executionAuthorization"])
        for sentence in interaction["reasons"]:
            self.assertIn(sentence, REASON_TABLE)
        self.assertEqual(report["summary"]["classifications"][interaction["classification"]], 1)
        return interaction, provenance

    # -- observed in full: the base is an ancestor of the source -------------------

    def test_a_source_with_no_change_on_the_base_is_an_observed_fact(self):
        self.commit("left", start=self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        for options in ({}, {"allow_moved_base": True}, {"allow_moved_base": True, "textual_merge": True}):
            with self.subTest(options=options):
                interaction, provenance = self.pair("left", "right", **options)
                self.assertEqual(provenance["operations"][0]["changes"], [])
                self.assertEqual(interaction["classification"], INDEPENDENT)
                self.assertNotIn(reasons.NO_EFFECTS, interaction["reasons"])
                self.assertIn(reasons.PATHS_DISJOINT, interaction["reasons"])

    def test_two_sources_with_no_change_are_observed_facts(self):
        self.commit("left", start=self.first)
        self.commit("right", start=self.first)
        interaction, _ = self.pair("left", "right")
        self.assertEqual(interaction["classification"], INDEPENDENT)

    def test_a_clean_worktree_on_the_base_is_an_observed_fact(self):
        self.commit("right", "y.txt", "right\n", self.first)
        tree = self.root / "tree"
        self.git("worktree", "add", "-q", "-b", "left", str(tree), self.first)
        interaction, _ = self.pair({"kind": "worktree", "path": str(tree)}, "right")
        self.assertEqual(interaction["classification"], INDEPENDENT)

    # -- not observed in full: never an independent candidate -----------------------

    def test_an_uncertain_path_keeps_an_empty_source_unknown(self):
        self.commit("left", start=self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        interaction, _ = self.pair("left", "right", uncertain=["generated/out.txt"])
        self.assertEqual(interaction["classification"], "unknown")

    def test_an_empty_source_behind_a_moved_base_is_unknown(self):
        self.commit("left", start=self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        self.commit("main", "x.txt", "main moved\n")
        for options in ({"allow_moved_base": True}, {"allow_moved_base": True, "textual_merge": True}):
            with self.subTest(options=options):
                interaction, provenance = self.pair("left", "right", **options)
                operation = provenance["operations"][0]
                self.assertEqual((operation["changes"], operation["mergeBase"]), ([], self.first))
                self.assertEqual(operation["baseTextualMerge"], {"status": "clean"})
                self.assertEqual(interaction["classification"], "unknown")
                self.assertEqual(interaction["reasons"][0], reasons.NO_EFFECTS)
                self.assertEqual(interaction["constraints"], ["serialize-unless-stronger-evidence"])
                self.assertEqual(interaction["evidence"]["assuranceClass"], 0)
                self.assertNotIn("completenessBasis", interaction)

    def test_a_clean_worktree_behind_a_moved_base_is_unknown(self):
        self.commit("right", "y.txt", "right\n", self.first)
        tree = self.root / "tree"
        self.git("worktree", "add", "-q", "-b", "left", str(tree), self.first)
        self.commit("main", "x.txt", "main moved\n")
        interaction, provenance = self.pair({"kind": "worktree", "path": str(tree)}, "right", allow_moved_base=True)
        self.assertEqual(provenance["operations"][0]["changes"], [])
        self.assertEqual(interaction["classification"], "unknown")
        self.assertIn(reasons.NO_EFFECTS, interaction["reasons"])
        self.assertIn(reasons.TEXTUAL_UNAVAILABLE, interaction["reasons"])

    def test_an_empty_source_whose_history_is_not_settled_is_unknown(self):
        self.commit("left", start=self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        (self.repo / ".git" / "info").mkdir(exist_ok=True)
        (self.repo / ".git" / "info" / "grafts").write_text(f"{self.first}\n")
        interaction, _ = self.pair("left", "right", allow_moved_base=True)
        self.assertEqual(interaction["classification"], "unknown")
        self.assertIn(reasons.HISTORY_INCOMPLETE, interaction["reasons"])

    def test_a_source_equal_to_the_base_stays_unknown_under_the_moved_base_option(self):
        self.commit("right", "y.txt", "right\n", self.first)
        interaction, _ = self.pair("main", "right", allow_moved_base=True)
        self.assertEqual(interaction["classification"], "unknown")
        self.assertIn(reasons.SOURCE_MERGED, interaction["reasons"])

    def test_an_unavailable_pair_merge_does_not_change_an_observed_empty_source(self):
        # On the base itself the paths are enough when Git cannot merge; a merge that stopped at a limit is a doubt.
        self.commit("left", start=self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        for reason, expected in (("git-too-old", INDEPENDENT), ("merge-limit", "unknown")):
            with self.subTest(reason), patch.object(git_adapter.TextualMerge, "merge",
                                                    return_value={"status": "unavailable", "reason": reason}):
                interaction, _ = self.pair("left", "right", textual_merge=True)
            self.assertEqual(interaction["classification"], expected)
            self.assertIn(reasons.TEXTUAL_UNAVAILABLE, interaction["reasons"])


class ObservedKeywordTests(unittest.TestCase):
    def test_the_adapter_says_that_its_records_are_observations(self):
        with patch.object(git_adapter, "analyze", wraps=git_adapter.analyze) as analyze, \
                tempfile.TemporaryDirectory() as directory:
            repo = Path(directory).resolve()
            def git(*args):
                subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
            git("init", "-q", "-b", "main")
            git("config", "user.name", "Agent Braid Test")
            git("config", "user.email", "test@example.invalid")
            git("commit", "-q", "--allow-empty", "-m", "base")
            analyze_git_with_provenance({
                "gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(repo), "baseRevision": "main",
                "operations": [{"instanceId": name, "attemptId": name + "-1", "dependencies": [], "uncertainPaths": [],
                                "source": {"kind": "commit", "revision": "main"}} for name in ("left", "right")]})
        (_, keywords), = [(call.args, call.kwargs) for call in analyze.call_args_list]
        self.assertEqual(keywords, {"observed": True})

    def test_no_other_module_passes_the_observed_keyword_to_the_analyzer(self):
        # Every call with a keyword named ``observed`` in the package and the scripts, by file.
        names = {"analyze", "_interaction"}
        found = {}
        for path in sorted([*(ROOT / "agent_braid").rglob("*.py"), *(ROOT / "scripts").rglob("*.py")]):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                name = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
                passed = any(keyword.arg == "observed" or keyword.arg is None for keyword in node.keywords)
                if name in names and (passed or (name == "_interaction" and len(node.args) > 4)):
                    found.setdefault(path.relative_to(ROOT).as_posix(), []).append(name)
        self.assertEqual(found, {"agent_braid/analysis.py": ["_interaction"], "agent_braid/git_adapter.py": ["analyze"]})


if __name__ == "__main__":
    unittest.main()
