# SPDX-License-Identifier: AGPL-3.0-only
"""Git sources: a file against a directory, and names that differ only by case, are never independent."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from jsonschema import Draft202012Validator

from agent_braid import analysis, analysis_reasons
from agent_braid.git_adapter import analyze_git_with_provenance
from scripts import run_false_safe_corpus as corpus_runner

ROOT = Path(__file__).resolve().parents[1]
INDEPENDENT = "independent-candidate"


class GitFalseSafeTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        home = Path(self.directory.name) / "home"
        home.mkdir()
        self.env = corpus_runner._git_env(home)
        self.repo = Path(self.directory.name) / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "core.precomposeunicode", "false")
        self.git("config", "core.quotepath", "false")
        self.base = self.commit(None, "base", {"README.md": "base\n"})

    def git(self, *args: str) -> str:
        return corpus_runner._git(self.repo, self.env, *args)

    def commit(self, parent, name, write) -> str:
        return corpus_runner._commit(self.repo, self.env, parent, name, write=write)

    def request(self, left: str, right: str) -> dict:
        return {
            "gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(self.repo), "baseRevision": self.base,
            "operations": [
                {"instanceId": name, "attemptId": name + "-1", "source": source,
                 "dependencies": [], "uncertainPaths": []}
                for name, source in (("left", left), ("right", right))
            ],
        }

    def interaction(self, left: dict, right: dict) -> tuple[dict, dict]:
        request = self.request({"kind": "commit", "revision": self.commit(self.base, "left", left)},
                               {"kind": "commit", "revision": self.commit(self.base, "right", right)})
        report, _ = analyze_git_with_provenance(request, env=self.env)
        interaction, = report["interactions"]
        return interaction, report

    def test_a_file_and_a_path_inside_a_directory_of_the_same_name_conflict(self):
        for left, right in (({"docs": "a file\n"}, {"docs/guide.md": "inside\n"}),
                            ({"pkg/mod/deep/x.py": "inside\n", "other.txt": "x\n"}, {"pkg/mod": "a file\n"})):
            with self.subTest(left=sorted(left), right=sorted(right)):
                interaction, report = self.interaction(left, right)
                self.assertEqual(interaction["classification"], "conflicting")
                self.assertEqual(interaction["reasons"], [analysis_reasons.OVERLAPPING_WRITE])
                self.assertEqual(interaction["constraints"], ["serialize-or-isolate"])
                self.assertEqual(len(interaction["sharedResources"]), 2)
                self.assertTrue(all(item.startswith("git://") for item in interaction["sharedResources"]))
                self.assertEqual(report["analyzer"]["ruleSet"], analysis_reasons.RULE_SET_PATHS)
                # The analyzer exempts Git observations from its no-effect rule by this source kind.
                self.assertEqual(report["sourceKind"], analysis.GIT_SOURCE_KIND)
                self.assertFalse(report["executionAuthorization"])

    def test_git_itself_refuses_to_merge_the_file_and_directory_pair(self):
        left = self.commit(self.base, "left", {"docs": "a file\n"})
        right = self.commit(self.base, "right", {"docs/guide.md": "inside\n"})
        merge = subprocess.run(["git", "-C", str(self.repo), "merge-tree", "--write-tree", left, right],
                               capture_output=True, env=self.env)
        self.assertEqual(merge.returncode, 1, merge.stderr)

    def test_names_that_differ_only_by_case_or_normalization_are_unknown(self):
        for left, right in (({"Foo.txt": "left\n"}, {"foo.txt": "right\n"}),
                            ({"Docs/guide.md": "left\n"}, {"docs": "right\n"}),
                            ({"caf\u00e9.md": "left\n"}, {"cafe\u0301.md": "right\n"})):
            with self.subTest(left=sorted(left), right=sorted(right)):
                interaction, _ = self.interaction(left, right)
                self.assertEqual(interaction["classification"], "unknown")
                self.assertEqual(interaction["reasons"], [analysis_reasons.PATH_COLLISION])
                self.assertEqual(interaction["constraints"], ["serialize-unless-stronger-evidence"])
                self.assertEqual(interaction["evidence"]["assuranceClass"], 0)

    def test_git_names_are_literal_so_distinct_files_stay_candidates(self):
        for left, right in (({"pages/[id].tsx": "left\n"}, {"pages/i.tsx": "right\n"}),
                            ({"notes#1.md": "left\n"}, {"notes.md": "right\n"}),
                            ({"100%.md": "left\n"}, {"a*.md": "right\n"}),
                            ({"docs/a.md": "left\n"}, {"docs2/a.md": "right\n"})):
            with self.subTest(left=sorted(left), right=sorted(right)):
                interaction, _ = self.interaction(left, right)
                self.assertEqual(interaction["classification"], INDEPENDENT)
                self.assertEqual(interaction["reasons"], [analysis_reasons.PATHS_DISJOINT])
                self.assertEqual(interaction["sharedResources"], [])

    def test_a_literal_directory_name_still_contains_its_files(self):
        interaction, _ = self.interaction({"pages/[id]": "a file\n"}, {"pages/[id]/index.tsx": "inside\n"})
        self.assertEqual(interaction["classification"], "conflicting")

    def test_one_overlap_among_many_changed_files_is_found(self):
        left = {f"src/pkg{index // 20}/module{index}.py": "left\n" for index in range(120)}
        right = {f"lib/pkg{index // 20}/module{index}.py": "right\n" for index in range(120)}
        right["src/pkg3"] = "a file\n"
        interaction, report = self.interaction(left, right)
        self.assertEqual(interaction["classification"], "conflicting")
        self.assertEqual(len(interaction["sharedResources"]), 21)
        schema = json.loads((ROOT / "schemas/0.1.0-alpha/analysis-report.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator(schema).validate(report)

    def test_worktree_sources_with_a_file_against_a_directory_conflict(self):
        self.git("update-ref", "refs/heads/main", self.base)
        self.git("reset", "-q", "--hard", self.base)
        worktrees = {}
        for name in ("left", "right"):
            worktrees[name] = Path(self.directory.name) / name
            self.git("worktree", "add", "-q", "--detach", str(worktrees[name]), self.base)
        (worktrees["left"] / "docs").write_text("a file\n", encoding="utf-8")
        (worktrees["right"] / "docs").mkdir()
        (worktrees["right"] / "docs" / "guide.md").write_text("inside\n", encoding="utf-8")
        request = self.request({"kind": "worktree", "path": str(worktrees["left"])},
                               {"kind": "worktree", "path": str(worktrees["right"])})
        report, _ = analyze_git_with_provenance(request, env=self.env)
        interaction, = report["interactions"]
        self.assertEqual(interaction["classification"], "conflicting")
        self.assertEqual(len(interaction["sharedResources"]), 2)


if __name__ == "__main__":
    unittest.main()
