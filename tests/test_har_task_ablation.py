# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 OD-13: the ungraded-hunk measurement, on a small synthetic repository (no model or network)."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import har_corpus_tasks as tasks  # noqa: E402
import har_task_ablation as ablation  # noqa: E402
import har_task_qa as qa  # noqa: E402

GIT_ENV = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
FILLER = "".join(f"# filler {n}\n" for n in range(12))
PARENT = "def add(a, b):\n    return a - b\n\n" + FILLER + "\ndef mul(a, b):\n    return a * b\n"
FIXED = ("def add(a, b):\n    return a + b\n\n" + FILLER + "\ndef mul(a, b):\n    return a * b\n"
         "\n\ndef dead():\n    return 1\n")
TEST = ("import unittest\nfrom pkg import calc\n\n\nclass CalcTests(unittest.TestCase):\n"
        "    def test_add(self):\n        self.assertEqual(calc.add(2, 3), 5)\n\n"
        "    def test_mul(self):\n        self.assertEqual(calc.mul(2, 3), 6)\n")
MANIFEST_TASK = {"taskId": "pr-1", "lineage": "lineage-01", "stratum": "repair", "partition": "discovery"}


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True,
                          env=GIT_ENV).stdout.strip()


def write(repo: Path, rel: str, text: str) -> None:
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(text, encoding="utf-8")


def make_repo(root: Path) -> tuple[Path, dict]:
    repo = root / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    write(repo, "pkg/__init__.py", "")
    write(repo, "pkg/calc.py", PARENT)
    write(repo, "tests/test_calc.py", TEST)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "initial")
    parent = git(repo, "rev-parse", "HEAD")
    write(repo, "pkg/calc.py", FIXED)
    write(repo, "pkg/__init__.py", "from pkg import helper  # noqa\n")  # imported by the package: needed
    write(repo, "pkg/helper.py", "VALUE = 1\n")
    write(repo, "tests/test_calc.py", TEST + "\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "fix(calc): add is wrong (#1)")
    entry = {"pr": 1, "preFixCommit": parent, "fixCommit": git(repo, "rev-parse", "HEAD"),
             "mergeDate": "2026-12-01", "subject": "fix(calc): add is wrong (#1)",
             "testModules": ["tests/test_calc.py"], "failToPass": ["test_calc.CalcTests.test_add"],
             "passToPassCount": 1}
    return repo, entry


class AblationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scratch = tempfile.TemporaryDirectory()
        base = Path(cls.scratch.name)
        cls.repo, entry = make_repo(base)
        cls.corpus = base / "corpus"
        tasks.build_task(entry, MANIFEST_TASK, sys.executable, cls.repo, cls.corpus)
        cls.bundle = qa.load_bundle(cls.corpus / "tasks/pr-1.json", cls.repo, cls.corpus)
        cls.result = ablation.ablate(cls.bundle, sys.executable)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.scratch.cleanup()

    def status_of(self, result: dict) -> dict:
        return result["counts"]

    def test_hunks_are_split_and_a_single_hunk_section_is_dropped_whole(self):
        sections = ablation.split_patch(self.bundle.solution_patch)
        self.assertEqual([s["path"] for s in sections], ["pkg/__init__.py", "pkg/calc.py", "pkg/helper.py"])
        self.assertEqual([len(s["hunks"]) for s in sections], [1, 2, 1])
        self.assertEqual(len(ablation.hunk_index(sections)), 4)
        reduced = ablation.reduced_patch(sections, (2, 0))
        self.assertNotIn(b"pkg/helper.py", reduced)
        self.assertIn(b"pkg/calc.py", reduced)

    def test_a_covered_hunk_is_graded_a_dead_code_hunk_is_ungraded_and_an_import_hunk_is_graded_by_import(self):
        counts = self.status_of(self.result)
        self.assertEqual(self.result["hunks"], 4)
        self.assertEqual(counts["graded"], 1)  # add's fix
        self.assertEqual(counts["ungraded"], 2)  # dead(), and the package import line (helper is never used)
        self.assertEqual(counts["graded-by-import"], 1)  # removing helper.py breaks the package import
        self.assertEqual(self.result["ungradedFraction"], 0.5)
        self.assertEqual([h["file"] for h in self.result["ungradedHunks"]], ["pkg/__init__.py", "pkg/calc.py"])
        self.assertNotIn("dead", str(self.result["ungradedHunks"]))  # headers carry no code

    def test_mutation_control_a_solution_with_only_the_covered_hunk_has_no_ungraded_hunk(self):
        only = b"".join(s["header"] + b"".join(s["hunks"][:1]) for s in ablation.split_patch(self.bundle.solution_patch)
                        if s["path"] == "pkg/calc.py")
        sections = ablation.split_patch(only)
        self.assertEqual(len(ablation.hunk_index(sections)), 1)
        self.assertEqual(ablation.classify({"test_calc.CalcTests.test_add": "assertion",
                                            "test_calc.CalcTests.test_mul": "pass"},
                                           ["test_calc.CalcTests.test_add", "test_calc.CalcTests.test_mul"])[0], "graded")
        self.assertEqual(ablation.classify({"a": "pass"}, ["a"])[0], "ungraded")

    def test_an_unapplicable_reduction_is_recorded_as_inapplicable(self):
        real = qa.apply_patch
        calls = {"n": 0}

        def flaky(patch: bytes, target: Path) -> None:
            calls["n"] += 1
            if calls["n"] == 2:  # call 1 applies tests.patch; call 2 is the first reduced solution
                raise qa.QaError("patch-does-not-apply")
            real(patch, target)

        with mock.patch.object(qa, "apply_patch", flaky):
            result = ablation.ablate(self.bundle, sys.executable)
        self.assertEqual(result["counts"]["inapplicable"], 1)
        self.assertEqual(result["counts"]["graded"] + result["counts"]["ungraded"]
                         + result["counts"]["graded-by-import"], 3)
        self.assertEqual(self.result["counts"]["inapplicable"], 0)  # control: the real run has none

    def test_removing_the_only_hunk_runs_the_initial_tree_and_is_graded_not_inapplicable(self):
        with tempfile.TemporaryDirectory() as scratch:
            repo = Path(scratch) / "repo"
            repo.mkdir()
            git(repo, "init", "-q")
            write(repo, "pkg/__init__.py", "")
            write(repo, "pkg/calc.py", PARENT)
            write(repo, "tests/test_calc.py", TEST)
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "initial")
            parent = git(repo, "rev-parse", "HEAD")
            write(repo, "pkg/calc.py", PARENT.replace("a - b", "a + b"))
            write(repo, "tests/test_calc.py", TEST + "\n")
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "fix(calc): add is wrong (#1)")
            entry = {"pr": 1, "preFixCommit": parent, "fixCommit": git(repo, "rev-parse", "HEAD"),
                     "mergeDate": "2026-12-01", "subject": "fix(calc): add is wrong (#1)",
                     "testModules": ["tests/test_calc.py"], "failToPass": ["test_calc.CalcTests.test_add"],
                     "passToPassCount": 1}
            corpus_dir = Path(scratch) / "corpus"
            tasks.build_task(entry, MANIFEST_TASK, sys.executable, repo, corpus_dir)
            bundle = qa.load_bundle(corpus_dir / "tasks/pr-1.json", repo, corpus_dir)
            result = ablation.ablate(bundle, sys.executable)
            self.assertEqual((result["hunks"], result["counts"]["graded"], result["counts"]["inapplicable"]), (1, 1, 0))

    def test_sampling_is_a_deterministic_stride_and_recorded(self):
        indexes = [(0, n) for n in range(450)]
        picked = ablation.sample(indexes)
        self.assertLessEqual(len(picked), 200)
        self.assertEqual(picked, ablation.sample(indexes))
        self.assertEqual(picked[:2], [(0, 0), (0, 3)])
        result = ablation.ablate(self.bundle, sys.executable, cap=2)
        self.assertTrue(result["sampled"])
        self.assertEqual(result["evaluated"], 2)
        self.assertFalse(self.result["sampled"])  # control: the full run is not a sample


if __name__ == "__main__":
    unittest.main()
