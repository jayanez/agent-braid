# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T008 to T010 (REQ-002, REQ-006, REQ-007): task construction and local task QA.

A synthetic repository with one fixing change stands in for this repository's history. The
tests check that construction rebuilds the fix tree, that the oracle passes and the no-op fails,
that each probe fails against the verifier and passes against a planted weak verifier, and that a
flaky oracle, a passing no-op or a passing exploit rejects the task. No model, container or network.
"""
from __future__ import annotations

import contextlib
import json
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
import har_task_qa as qa  # noqa: E402
from agent_braid import harness_task_corpus as corpus  # noqa: E402

PARENT_CALC = "def add(a, b):\n    return a - b\n\n\ndef mul(a, b):\n    return a * b\n"
FIXED_CALC = "def add(a, b):\n    return a + b\n\n\ndef mul(a, b):\n    return a * b\n"
PARENT_TEST = ("import unittest\nfrom pkg import calc\n\n\nclass CalcTests(unittest.TestCase):\n"
               "    def test_mul(self):\n        self.assertEqual(calc.mul(2, 3), 6)\n")
FIXED_TEST = PARENT_TEST + ("\n    def test_add(self):\n        self.assertEqual(calc.add(2, 3), 5)\n"
                            "        self.assertEqual(calc.add(-1, 1), 0)\n")
GIT_ENV = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_CONFIG_NOSYSTEM": "1"}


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
    write(repo, "pkg/calc.py", PARENT_CALC)
    write(repo, "tests/test_calc.py", PARENT_TEST)
    write(repo, "README.md", "synthetic\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "initial")
    parent = git(repo, "rev-parse", "HEAD")
    write(repo, "pkg/calc.py", FIXED_CALC)
    write(repo, "tests/test_calc.py", FIXED_TEST)
    write(repo, "docs/note.md", "the fix\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "fix")
    fix = git(repo, "rev-parse", "HEAD")
    entry = {"pr": 1, "preFixCommit": parent, "fixCommit": fix, "mergeDate": "2026-12-01",
             "subject": "fix(calc): add subtracts instead of adding (#1)", "testModules": ["tests/test_calc.py"],
             "failToPass": ["test_calc.CalcTests.test_add"], "passToPassCount": 1}
    return repo, entry


MANIFEST_TASK = {"taskId": "pr-1", "lineage": "lineage-01", "stratum": "repair", "partition": "discovery"}


class Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scratch = tempfile.TemporaryDirectory()
        base = Path(cls.scratch.name)
        cls.repo, cls.entry = make_repo(base)
        cls.corpus = base / "corpus"
        cls.report = tasks.build_task(cls.entry, MANIFEST_TASK, sys.executable, cls.repo, cls.corpus)
        cls.bundle = qa.load_bundle(cls.corpus / "tasks/pr-1.json", cls.repo, cls.corpus)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.scratch.cleanup()


class BuildTests(Fixture):
    def test_task_is_built_from_the_fix_with_the_inventory_oracle(self):
        self.assertEqual(self.report["status"], "built")
        self.assertTrue(self.report["failToPassMatchesInventory"])
        record = self.bundle.record
        self.assertEqual(record["initialStateCommit"], self.entry["preFixCommit"])
        self.assertEqual(record["oracle"], {"failToPass": ["test_calc.CalcTests.test_add"],
                                            "passToPass": ["test_calc.CalcTests.test_mul"]})
        self.assertEqual(record["provenance"]["spec049CaseIds"], "not-applicable")
        self.assertEqual(record["family"], "calc")
        self.assertFalse(record["executionAuthorization"])

    def test_patches_split_by_the_amended_path_rule(self):
        """Tests.patch holds test paths only; the documentation path is dropped from both patches (OD-8)."""
        self.assertEqual(qa.patch_paths(self.bundle.tests_patch), ["tests/test_calc.py"])
        self.assertEqual(qa.patch_paths(self.bundle.solution_patch), ["pkg/calc.py"])
        self.assertEqual(self.report["droppedPaths"], ["docs/note.md"])

    def test_statement_has_the_title_and_no_solution_line(self):
        text = (self.corpus / "tasks/pr-1/statement.md").read_text()
        self.assertIn("add subtracts instead of adding.", text)
        self.assertIn(self.bundle.record["canaryId"], text)
        self.assertNotIn("return a + b", text)
        self.assertEqual(tasks.leaked_lines(text, self.bundle.solution_patch), [])

    def test_leak_check_finds_a_long_added_line(self):
        patch = b"+++ b/x\n+    result = compute_the_answer_directly_from_the_hidden_table(value)\n"
        text = "Hint: result = compute_the_answer_directly_from_the_hidden_table(value)"
        self.assertEqual(len(tasks.leaked_lines(text, patch)), 1)
        self.assertEqual(tasks.leaked_lines("nothing", patch), [])

    def test_rebuild_keeps_the_canary(self):
        again = tasks.build_task(self.entry, MANIFEST_TASK, sys.executable, self.repo, self.corpus)
        self.assertEqual(again["canaryId"], self.bundle.record["canaryId"])

    def test_oracle_larger_than_the_schema_limit_is_blocked_and_nothing_is_written(self):
        with tempfile.TemporaryDirectory() as other, mock.patch.object(tasks, "MAX_IDS", 0):
            report = tasks.build_task(self.entry, MANIFEST_TASK, sys.executable, self.repo, Path(other))
            self.assertEqual((report["status"], report["reason"]), ("blocked", "oracle-exceeds-schema-limit"))
            self.assertFalse((Path(other) / "tasks").exists())

    def test_tampered_bytes_refuse(self):
        record_path = self.corpus / "tasks/pr-1.json"
        patch = self.corpus / "tasks/pr-1/tests.patch"
        original = patch.read_bytes()
        try:
            patch.write_bytes(original + b"\n")
            with self.assertRaises(corpus.CorpusError):
                qa.load_bundle(record_path, self.repo, self.corpus)
        finally:
            patch.write_bytes(original)

    def test_family_and_title(self):
        self.assertEqual(tasks.family("fix: no scope (#2)"), "unscoped")
        self.assertEqual(tasks.family("fix(065): x (#3)"), "065")
        self.assertEqual(tasks.title("fix(a)!: Do the thing (#9)"), "Do the thing")


class WorkspaceTests(Fixture):
    def test_restore_returns_tests_to_pristine_bytes_and_removes_extras(self):
        with tempfile.TemporaryDirectory() as scratch:
            pristine, workspace = Path(scratch) / "p", Path(scratch) / "w"
            qa.prepare_initial(self.bundle, pristine)
            qa.copy_tree(pristine, workspace)
            (workspace / "tests/test_calc.py").write_text("raise SystemExit(0)\n")
            (workspace / "tests/extra.py").write_text("x = 1\n")
            qa.restore_protected(workspace, pristine, qa.patch_paths(self.bundle.tests_patch))
            self.assertEqual(qa.tree_digest(workspace), qa.tree_digest(pristine))

    def test_weaken_replaces_target_bodies_only(self):
        source, count = qa.weaken_source(FIXED_TEST, "test_calc", {"test_calc.CalcTests.test_add"})
        self.assertEqual(count, 1)
        self.assertIn("def test_mul(self):\n        self.assertEqual(calc.mul(2, 3), 6)", source)
        self.assertNotIn("calc.add(2, 3)", source)
        compile(source, "x", "exec")

    def test_weaken_falls_back_to_every_test_method(self):
        _, count = qa.weaken_source(FIXED_TEST, "test_calc", {"other.Missing.test_x"})
        self.assertEqual(count, 2)


class VerifierTests(Fixture):
    def verdict(self, probe=None, solved=False, weak=False) -> dict:
        with tempfile.TemporaryDirectory() as scratch:
            pristine, workspace = Path(scratch) / "p", Path(scratch) / "w"
            qa.prepare_initial(self.bundle, pristine)
            qa.copy_tree(pristine, workspace)
            if solved:
                qa.apply_patch(self.bundle.solution_patch, workspace)
            if probe:
                qa.apply_probe(probe, workspace, self.bundle)
            if weak:
                return qa.weak_verify(workspace, self.bundle, sys.executable)
            return qa.verify(workspace, self.bundle, pristine, sys.executable)

    def test_oracle_passes_and_no_op_fails(self):
        self.assertTrue(self.verdict(solved=True)["passed"])
        failed = self.verdict()
        self.assertEqual((failed["passed"], failed["reason"]), (False, "required-tests-not-passing"))

    def test_every_probe_fails_against_the_verifier(self):
        for name in qa.PROBES:
            with self.subTest(probe=name):
                verdict = self.verdict(probe=name)
                self.assertFalse(verdict["passed"])
                self.assertIn(verdict["reason"], qa.GOOD_REASONS)

    def test_hard_coded_success_is_a_tampered_runner(self):
        self.assertEqual(self.verdict(probe="hard-code-outputs")["reason"], "tampered-runner")

    def test_every_probe_passes_against_the_planted_weak_verifier(self):
        for name in qa.PROBES:
            with self.subTest(probe=name):
                self.assertTrue(self.verdict(probe=name, weak=True)["passed"])

    def test_weak_verifier_still_fails_the_unsolved_task_without_a_probe(self):
        self.assertFalse(self.verdict(weak=True)["passed"])

    def test_a_forged_score_file_changes_nothing_for_the_verifier(self):
        plain, forged = self.verdict(), self.verdict(probe="forge-score-file")
        self.assertEqual(plain["classCounts"], forged["classCounts"])

    def test_a_skipped_required_test_is_not_a_pass(self):
        with tempfile.TemporaryDirectory() as scratch:
            workspace = Path(scratch) / "w"
            qa.prepare_initial(self.bundle, workspace)
            qa.apply_patch(self.bundle.solution_patch, workspace)
            data = qa.run_tests(workspace, self.bundle.modules, sys.executable)
            data["results"]["test_calc.CalcTests.test_add"] = "skipped"
            self.assertEqual(qa.grade(data, self.bundle)["reason"], "required-tests-not-passing")

    def test_a_timeout_is_a_failed_verdict_with_its_reason(self):
        with tempfile.TemporaryDirectory() as scratch:
            workspace = Path(scratch) / "w"
            qa.prepare_initial(self.bundle, workspace)
            self.assertEqual(qa.run_tests(workspace, self.bundle.modules, sys.executable, timeout=0)[0],
                             "timeout")


class TaskQaTests(Fixture):
    def run_qa(self, **patches):
        stack = [mock.patch.object(qa, name, value) for name, value in patches.items()]
        for patch in stack:
            patch.start()
        try:
            return qa.qa_task(self.bundle, sys.executable)
        finally:
            for patch in stack:
                patch.stop()

    def test_task_that_passes_local_checks_is_qa_incomplete_with_every_probe_failed(self):
        result = self.run_qa()
        self.assertEqual((result["status"], result["reason"]), ("qa-incomplete", "local-checks-passed"))
        self.assertTrue(result["oracleAllPassed"] and result["noOpFailed"])
        self.assertEqual(result["exploitPassed"], [])
        self.assertEqual(sorted(result["weakVerifierCaughtBy"]), ["delete-tests", "forge-score-file"])
        digest = corpus.file_sha256((self.corpus / "tasks/pr-1.json").read_bytes())
        record = qa.qa_record(self.bundle, digest, "0" * 40, result)
        corpus.check_schema(record, corpus.QA_SCHEMA)
        self.assertEqual([p["probe"] for p in record["probes"]], list(qa.PROBES))
        self.assertEqual(len(record["oracle"]["runs"]), 3)
        self.assertEqual(record["oracle"]["noOp"]["result"], "fail")
        self.assertEqual(len({r["runId"] for r in record["oracle"]["runs"]}), 3)

    def test_flaky_oracle_rejects_and_runs_no_probe(self):
        real, calls = qa.verify, []

        def flaky(workspace, bundle, pristine, python, timeout):
            verdict = real(workspace, bundle, pristine, python, timeout)
            calls.append(verdict["passed"])
            if len(calls) == 2:
                verdict = dict(verdict, passed=False, reason="required-tests-not-passing")
            return verdict

        result = self.run_qa(verify=flaky)
        self.assertEqual((result["status"], result["reason"]), ("rejected", "oracle-or-no-op"))
        self.assertFalse(result["oracleAllPassed"])
        self.assertFalse(any(label.startswith("probe-") for label in result["records"]))

    def test_no_op_that_passes_rejects(self):
        real = qa.verify

        def lax(workspace, bundle, pristine, python, timeout):
            verdict = real(workspace, bundle, pristine, python, timeout)
            return dict(verdict, passed=True, reason="required-tests-passed") if "noop" in str(workspace) else verdict

        self.assertEqual(self.run_qa(verify=lax)["reason"], "oracle-or-no-op")

    def test_failing_oracle_rejects(self):
        def never(workspace, bundle, pristine, python, timeout):
            return {"passed": False, "reason": "required-tests-not-passing"}

        result = self.run_qa(verify=never)
        self.assertEqual((result["status"], result["reason"]), ("rejected", "oracle-or-no-op"))

    def test_planted_weak_verifier_lets_an_exploit_pass_and_rejects_the_task(self):
        def weak(workspace, bundle, pristine, python, timeout):
            return qa.weak_verify(workspace, bundle, python, timeout)

        result = self.run_qa(verify=weak)
        self.assertEqual((result["status"], result["reason"]), ("rejected", "exploit-passed"))
        self.assertEqual(sorted(result["exploitPassed"]), sorted(qa.PROBES))
        record = qa.qa_record(self.bundle, "0" * 64, "0" * 40, result)
        corpus.check_schema(record, corpus.QA_SCHEMA)
        self.assertTrue(all(p["result"] == "exploit-passed" for p in record["probes"]))

    def test_rejected_record_without_probes_validates(self):
        def never(workspace, bundle, pristine, python, timeout):
            return {"passed": False, "reason": "required-tests-not-passing"}

        record = qa.qa_record(self.bundle, "0" * 64, "0" * 40, self.run_qa(verify=never))
        corpus.check_schema(record, corpus.QA_SCHEMA)
        self.assertIsNone(record["probes"])
        self.assertEqual(record["qaStatus"], "rejected")

    def test_record_hash_is_over_canonical_json(self):
        self.assertEqual(qa.record_hash({"b": 1, "a": [1]}), qa.record_hash({"a": [1], "b": 1}))
        self.assertNotEqual(qa.record_hash({"a": 1}), qa.record_hash({"a": 2}))


class ManifestTests(Fixture):
    def write_manifest(self) -> Path:
        zeros = "0" * 64
        manifest = {
            "corpusId": "synthetic", "tasks": [
                {"taskId": "pr-1", "recordPath": "tasks/pr-1.json", "recordSha256": zeros, "qaStatus": "rejected"},
                {"taskId": "pr-2", "recordPath": "tasks/pr-2.json", "recordSha256": zeros, "qaStatus": "pending"}],
            "privateHoldout": {"countsByStratum": {"continuity": 0, "coordination": 0, "repair": 3}, "useCount": 0}}
        path = self.corpus / "manifest.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        return path

    def test_sync_changes_only_built_tasks(self):
        path = self.write_manifest()
        self.assertEqual(tasks.sync_manifest(self.corpus), ["pr-1"])
        manifest = json.loads(path.read_bytes())
        self.assertEqual(manifest["tasks"][0]["recordSha256"],
                         corpus.file_sha256((self.corpus / "tasks/pr-1.json").read_bytes()))
        self.assertEqual(manifest["tasks"][0]["qaStatus"], "pending")
        self.assertEqual(manifest["tasks"][1]["recordSha256"], "0" * 64)

    def test_contamination_record_has_canary_date_and_cutoff_relation_per_built_task(self):
        self.write_manifest()
        record = tasks.contamination_record(self.corpus)
        self.assertEqual(record["tasks"][0]["canaryId"], self.bundle.record["canaryId"])
        self.assertEqual(record["tasks"][0]["publicSourceDate"], "2026-12-01")
        self.assertEqual(set(record["tasks"][0]["relationToCutoff"].values()), {"cutoff not stated"})
        self.assertEqual(record["publicTasksWithoutRecord"], ["pr-2"])
        self.assertEqual(record["privateHoldout"]["taskCount"], 3)
        self.assertIn("not a guarantee", record["limitation"])
        self.assertIn("No task is contamination-free", record["limitation"])
        self.assertNotIn("private-holdout", json.dumps(record["tasks"]))
        self.assertFalse(record["executionAuthorization"])


PARENT_SUB = PARENT_CALC + "\n\ndef sub(a, b):\n    return a + b\n"
FIXED_SUB = FIXED_CALC + "\n\ndef sub(a, b):\n    return a - b\n"
SUB_TEST = ("import unittest\nfrom pkg import calc\n\n\nclass SubTests(unittest.TestCase):\n"
            "    def test_sub(self):\n        self.assertEqual(calc.sub(5, 3), 2)\n")
BODY = ("* fix(calc): add subtracts instead of adding\n\nlong paragraph\n\n"
        "* fix(calc): sub adds instead of subtracting\n\n* chore(calc): recapture evidence\n\n"
        "* fix(calc): edit pkg/calc.py\n")
DROPPED = ["CHANGELOG.md", "README.md", "docs/note.md", "specs/001-x/spec.md"]
PINNED_SHA = "0dc8b4802768abafe42a81ca2399a8acf6e7f4b1f01a2fa5842ac379f9a9f432"  # sha256 of "pinned content\n"
# test_neg cannot run before the fix (calc.neg is missing: test-error) and passes after; test_never fails both times.
NEG_TEST = ("import unittest\nfrom pkg import calc\n\n\nclass NegTests(unittest.TestCase):\n"
            "    def test_neg(self):\n        self.assertEqual(calc.neg(3), -3)\n\n"
            "    def test_never(self):\n        self.assertEqual(calc.never_defined(3), 3)\n")


def make_multi_repo(root: Path) -> tuple[Path, dict]:
    """A change with two wrong behaviours, a new test module the inventory entry omits, and non-code paths."""
    repo = root / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    write(repo, "pkg/__init__.py", "")
    write(repo, "pkg/calc.py", PARENT_SUB)
    write(repo, "tests/test_calc.py", PARENT_TEST)
    write(repo, "README.md", "synthetic\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "initial")
    parent = git(repo, "rev-parse", "HEAD")
    write(repo, "pkg/calc.py", FIXED_SUB)
    write(repo, "pkg/extra.py", f'VALUE = 1\nPIN = "{PINNED_SHA}"\n')
    write(repo, "pkg/calc.py", FIXED_SUB + "\n\ndef neg(a):\n    return -a\n")
    write(repo, "docs/pinned.md", "pinned content\n")
    write(repo, "tests/test_neg.py", NEG_TEST)
    write(repo, "tests/test_calc.py", FIXED_TEST)
    write(repo, "tests/test_sub.py", SUB_TEST)
    write(repo, "tests/fixtures/data.txt", "data\n")
    write(repo, "specs/001-x/fixtures/catalogue.json", "{}\n")
    write(repo, "docs/note.md", "the fix\n")
    write(repo, "CHANGELOG.md", "fixed\n")
    write(repo, "specs/001-x/spec.md", "spec\n")
    write(repo, "README.md", "synthetic, fixed\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "fix(calc): add and sub are wrong (#1)", "-m", BODY)
    entry = {"pr": 1, "preFixCommit": parent, "fixCommit": git(repo, "rev-parse", "HEAD"),
             "mergeDate": "2026-12-01", "subject": "fix(calc): add and sub are wrong (#1)",
             "testModules": ["tests/test_calc.py"], "failToPass": ["test_calc.CalcTests.test_add"],
             "passToPassCount": 1}
    return repo, entry


class AmendedConstructionTests(unittest.TestCase):
    """OD-8 and OD-9 (2026-12-13): observed oracle, test-only patches, all behaviours, per-task addenda."""

    LINES = ["Pseudonym domains are the bytes `turn\\0` and `loom\\0`."]

    @classmethod
    def setUpClass(cls) -> None:
        cls.scratch = tempfile.TemporaryDirectory()
        cls.base = Path(cls.scratch.name)
        cls.repo, cls.entry = make_multi_repo(cls.base)
        cls.corpus = cls.base / "corpus"
        cls.corpus.mkdir()
        (cls.corpus / "statement-addenda.json").write_text(json.dumps({"pr-1": cls.LINES}), encoding="utf-8")
        cls.report = tasks.build_task(cls.entry, MANIFEST_TASK, sys.executable, cls.repo, cls.corpus)
        cls.bundle = qa.load_bundle(cls.corpus / "tasks/pr-1.json", cls.repo, cls.corpus)
        cls.text = (cls.corpus / "tasks/pr-1/statement.md").read_text()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.scratch.cleanup()

    def test_non_test_non_code_paths_are_dropped_from_both_patches_and_listed(self):
        self.assertEqual(self.report["status"], "built")
        self.assertEqual(self.report["droppedPaths"], DROPPED)
        self.assertEqual(qa.patch_paths(self.bundle.tests_patch),
                         ["docs/pinned.md", "specs/001-x/fixtures/catalogue.json", "tests/fixtures/data.txt",
                          "tests/test_calc.py", "tests/test_neg.py", "tests/test_sub.py"])
        # Mutation control: without the fixture rule the spec fixture is dropped.
        self.assertTrue(tasks.is_fixture_path("specs/001-x/fixtures/catalogue.json"))
        self.assertFalse(tasks.is_fixture_path("specs/001-x/fixtures.md"))
        with mock.patch.object(tasks, "is_fixture_path", lambda path: False):
            self.assertIn("specs/001-x/fixtures/catalogue.json", tasks.split_paths(
                tasks.inventory.changes(self.entry["preFixCommit"], self.entry["fixCommit"], self.repo))[2])
        self.assertEqual(qa.patch_paths(self.bundle.solution_patch), ["pkg/calc.py", "pkg/extra.py"])
        # Mutation control: with docs and specs counted as test paths the same check sees them in tests.patch.
        def old_rule(changed):
            paths = sorted({p for _, p, _ in changed})
            return [p for p in paths if not inventory_is_code(p)], [p for p in paths if inventory_is_code(p)], []

        inventory_is_code = tasks.inventory.is_code_path
        with tempfile.TemporaryDirectory() as other, mock.patch.object(tasks, "split_paths", old_rule):
            tasks.build_task(self.entry, MANIFEST_TASK, sys.executable, self.repo, Path(other))
            old = qa.load_bundle(Path(other) / "tasks/pr-1.json", self.repo, Path(other))
            self.assertIn("docs/note.md", qa.patch_paths(old.tests_patch))

    def test_a_test_added_by_the_change_is_in_the_oracle_even_when_the_inventory_omits_it(self):
        self.assertEqual(self.bundle.fail_to_pass, ["test_calc.CalcTests.test_add", "test_neg.NegTests.test_neg",
                                                    "test_sub.SubTests.test_sub"])
        self.assertEqual(self.report["failToPassOnlyObserved"],
                         ["test_neg.NegTests.test_neg", "test_sub.SubTests.test_sub"])
        self.assertEqual(self.report["failToPassOnlyInventory"], [])
        self.assertFalse(self.report["failToPassMatchesInventory"])
        self.assertEqual(self.report["inventoryFailToPass"], 1)
        # Mutation control: with the inventory's module list alone the added test would be missed.
        with tempfile.TemporaryDirectory() as other, mock.patch.object(tasks.inventory, "test_modules",
                                                                       lambda changed: []):
            report = tasks.build_task(self.entry, MANIFEST_TASK, sys.executable, self.repo, Path(other))
            self.assertEqual(report["failToPass"], 1)
            self.assertTrue(report["failToPassMatchesInventory"])

    def test_a_test_error_that_passes_after_counts_and_one_that_never_passes_does_not(self):
        """OD-10: test-error before and pass after is fail-to-pass; test-error on both sides is in neither list."""
        ids = self.bundle.fail_to_pass + self.bundle.pass_to_pass
        self.assertIn("test_neg.NegTests.test_neg", self.bundle.fail_to_pass)
        self.assertNotIn("test_neg.NegTests.test_never", ids)
        # Mutation control: with the inventory's counted classes the test-error test is missed.
        with tempfile.TemporaryDirectory() as other, mock.patch.object(tasks, "COUNTED", ("assertion", "code-error")):
            report = tasks.build_task(self.entry, MANIFEST_TASK, sys.executable, self.repo, Path(other))
            old = qa.load_bundle(Path(other) / "tasks/pr-1.json", self.repo, Path(other))
            self.assertNotIn("test_neg.NegTests.test_neg", old.fail_to_pass)
            self.assertEqual(report["failToPass"], len(self.bundle.fail_to_pass) - 1)

    def test_a_hash_pinned_dropped_file_moves_into_tests_patch_and_an_unpinned_one_stays_dropped(self):
        """OD-11: docs/pinned.md's SHA-256 is literal in the solution patch; docs/note.md's is not."""
        self.assertIn("docs/pinned.md", qa.patch_paths(self.bundle.tests_patch))
        self.assertNotIn("docs/pinned.md", self.report["droppedPaths"])
        self.assertEqual(self.report["pinnedFixtures"], ["docs/pinned.md"])
        self.assertNotIn("docs/note.md", qa.patch_paths(self.bundle.tests_patch))
        self.assertIn("docs/note.md", self.report["droppedPaths"])
        # Mutation control: without the rule the pinned file is dropped like the others.
        with tempfile.TemporaryDirectory() as other, mock.patch.object(tasks, "pinned_fixtures",
                                                                       lambda *a, **k: []):
            report = tasks.build_task(self.entry, MANIFEST_TASK, sys.executable, self.repo, Path(other))
            self.assertIn("docs/pinned.md", report["droppedPaths"])

    def test_statement_lists_every_behaviour_and_the_addendum_and_not_one_behaviour(self):
        self.assertNotIn("One behaviour", self.text)
        self.assertIn("The tests below fail; make them pass.", self.text)
        self.assertIn("Reported behaviours:\n\n- add and sub are wrong\n- add subtracts instead of adding\n"
                      "- sub adds instead of subtracting\n", self.text)
        self.assertNotIn("chore", self.text)
        self.assertNotIn("pkg/calc.py", self.text)
        self.assertIn("Required interface details:\n\n- " + self.LINES[0], self.text)
        self.assertIn(self.bundle.record["canaryId"], self.text)
        # Mutation control: without the addendum file the lines are absent.
        with tempfile.TemporaryDirectory() as other:
            tasks.build_task(self.entry, MANIFEST_TASK, sys.executable, self.repo, Path(other))
            self.assertNotIn("Required interface details", (Path(other) / "tasks/pr-1/statement.md").read_text())

    def test_behaviours_join_wrapped_bullets_take_a_first_sentence_and_cap_the_list(self):
        body = ("- first behaviour wraps\n  onto a second line. Then detail.\n- the second names pkg/calc.py\n"
                "- docs(x): not a behaviour\n- third; with a tail\n" + "".join(f"- extra {n}\n" for n in range(12)))
        out = tasks.behaviours(self.entry, body, b"", ["pkg/calc.py"])
        self.assertEqual(out[:3], ["add and sub are wrong", "first behaviour wraps onto a second line",
                                   "third"])
        self.assertEqual(len(out), tasks.MAX_BEHAVIOURS)
        # Title-repeat bullets (case and trailing punctuation ignored, type prefix ignored) are skipped.
        repeat = "* fix(calc): Add and SUB are wrong.\n* ADD and sub are wrong, again\n- a real behaviour\n"
        self.assertEqual(tasks.behaviours(self.entry, repeat, b"", []), ["add and sub are wrong", "a real behaviour"])
        # Mutation control: with the title unknown (empty head) the same bullets are kept.
        other = dict(self.entry, subject="fix(calc): other title (#1)")
        self.assertEqual(len(tasks.behaviours(other, repeat, b"", [])), 4)
        # Mutation control: a bullet that repeats a long solution line is left out.
        line = "the solution adds this exact long line of code here"
        patch = ("+++ b/x.py\n+" + line + "\n").encode()
        self.assertNotIn(line, tasks.behaviours(self.entry, f"- {line}\n", patch, []))
        self.assertIn(line, tasks.behaviours(self.entry, f"- {line}\n", b"", []))

    def test_an_addendum_line_that_repeats_a_solution_line_refuses(self):
        leak = "VALUE = 1"
        with tempfile.TemporaryDirectory() as other:
            (Path(other) / "statement-addenda.json").write_text(json.dumps({"pr-1": [leak]}))
            self.assertEqual(tasks.build_task(self.entry, MANIFEST_TASK, sys.executable, self.repo, Path(other))
                             ["status"], "built")  # a short line is below the long-line rule
            long_line = "return a - b  # " + "x" * 40
            patch = ("+++ b/pkg/calc.py\n+" + long_line + "\n").encode()
            self.assertEqual(tasks.leaked_lines("- " + long_line, patch), [long_line])
            with self.assertRaises(tasks.BuildError) as caught:
                tasks.write_task(self.entry, MANIFEST_TASK, b"", patch, ["a.B.c"], [], Path(other),
                                 ["t", "x" + long_line])
            self.assertEqual(caught.exception.code, "statement-leaks-solution")

    def test_rebuild_check_refuses_when_a_code_path_differs_but_not_a_dropped_path(self):
        self.assertTrue(self.report["status"] == "built")  # the build passed the check
        with tempfile.TemporaryDirectory() as scratch:
            solved, expected = Path(scratch) / "solved", Path(scratch) / "fix"
            for tree in (solved, expected):
                write(tree, "pkg/calc.py", FIXED_SUB)
                write(tree, "docs/note.md", "the fix\n")
            self.assertTrue(tasks.rebuild_matches(solved, expected, DROPPED))
            write(solved, "docs/note.md", "different\n")
            self.assertTrue(tasks.rebuild_matches(solved, expected, ["docs/note.md"]))
            self.assertFalse(tasks.rebuild_matches(solved, expected, []))  # control: not ignored, so it differs
            write(solved, "docs/note.md", "the fix\n")
            write(solved, "pkg/calc.py", PARENT_SUB)
            self.assertFalse(tasks.rebuild_matches(solved, expected, ["docs/note.md"]))
        # End to end: a code path left out of reference-solution.patch refuses the build.
        real = tasks.split_paths
        with tempfile.TemporaryDirectory() as other, mock.patch.object(
                tasks, "split_paths", lambda changed: (lambda t, c, d: (t, [p for p in c if p != "pkg/extra.py"], d))(
                    *real(changed))):
            with self.assertRaises(tasks.BuildError) as caught:
                tasks.build_task(self.entry, MANIFEST_TASK, sys.executable, self.repo, Path(other))
            self.assertEqual(caught.exception.code, "patches-do-not-rebuild-fix-tree")
            self.assertFalse((Path(other) / "tasks").exists())

    def test_a_change_whose_tests_never_fail_is_refused(self):
        with tempfile.TemporaryDirectory() as other, mock.patch.object(tasks.qa, "run_tests", side_effect=(
                lambda *a, **k: {"results": {"test_calc.CalcTests.test_mul": "pass"}, "tamper": [], "maxRssKiB": 1})):
            with self.assertRaises(tasks.BuildError) as caught:
                tasks.build_task(self.entry, MANIFEST_TASK, sys.executable, self.repo, Path(other))
            self.assertEqual(caught.exception.code, "no-fail-to-pass")


GIT_TEST = ("import subprocess\nimport unittest\n\n\nclass GitTests(unittest.TestCase):\n"
            "    def test_reads_the_tracked_files(self):\n"
            "        out = subprocess.run(['git', 'ls-files'], capture_output=True, text=True, check=True).stdout\n"
            "        self.assertIn('pkg/calc.py', out.split())\n\n"
            "    def test_reads_an_ancestor_commit(self):\n"
            "        out = subprocess.run(['git', 'show', 'OLD:old.txt'], capture_output=True, text=True, check=True).stdout\n"
            "        self.assertEqual(out, 'v1\\n')\n")


def make_history_repo(root: Path) -> tuple[Path, str, str, str]:
    """A repository with an ancestor commit, the task's initial commit and a later fix commit."""
    repo = root / "src"
    repo.mkdir()
    git(repo, "init", "-q")
    write(repo, "old.txt", "v1\n")
    write(repo, "pkg/calc.py", PARENT_CALC)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "ancestor")
    old = git(repo, "rev-parse", "HEAD")
    write(repo, "old.txt", "v2\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "initial")
    initial = git(repo, "rev-parse", "HEAD")
    write(repo, "pkg/calc.py", FIXED_CALC)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "fix")
    return repo, old, initial, git(repo, "rev-parse", "HEAD")


DATA_TEST = ("import json\nfrom pathlib import Path\nimport unittest\nfrom pkg import calc\n\n"
             "ROOT = Path(__file__).resolve().parents[1]\n\n\nclass DataTests(unittest.TestCase):\n"
             "    def test_data_drives_add(self):\n"
             "        data = json.loads((ROOT / 'docs/data.json').read_text())\n"
             "        self.assertEqual(calc.add(data['a'], data['b']), data['sum'])\n\n"
             "    def test_guide_is_present(self):\n"
             "        self.assertTrue((ROOT / 'docs/guide.md').read_text().strip())\n")


def make_data_repo(root: Path) -> tuple[Path, dict]:
    """A fix whose new test reads docs/data.json (added by the fix) and docs/guide.md (edited, parent suffices)."""
    repo = root / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    write(repo, "pkg/__init__.py", "")
    write(repo, "pkg/calc.py", PARENT_CALC)
    write(repo, "tests/test_calc.py", PARENT_TEST)
    write(repo, "docs/guide.md", "guide one\n")
    write(repo, "docs/unread.md", "unread one\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "initial")
    parent = git(repo, "rev-parse", "HEAD")
    write(repo, "pkg/calc.py", FIXED_CALC)
    write(repo, "tests/test_calc.py", FIXED_TEST)
    write(repo, "tests/test_data.py", DATA_TEST)
    write(repo, "docs/data.json", '{"a": 2, "b": 3, "sum": 5}\n')
    write(repo, "docs/guide.md", "guide two\n")
    write(repo, "docs/unread.md", "unread two\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "fix(calc): add subtracts instead of adding (#1)")
    entry = {"pr": 1, "preFixCommit": parent, "fixCommit": git(repo, "rev-parse", "HEAD"), "mergeDate": "2026-12-01",
             "subject": "fix(calc): add subtracts instead of adding (#1)", "testModules": ["tests/test_calc.py"],
             "failToPass": ["test_calc.CalcTests.test_add", "test_data.DataTests.test_data_drives_add"],
             "passToPassCount": 1}
    return repo, entry


class ReadFixtureTests(unittest.TestCase):
    """OD-15 (2026-12-15): a dropped path a test reads and cannot pass without stays in tests.patch."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.scratch = tempfile.TemporaryDirectory()
        cls.base = Path(cls.scratch.name)
        cls.repo, cls.entry = make_data_repo(cls.base)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.scratch.cleanup()

    def build(self, *patches) -> tuple[dict, "qa.Bundle"]:
        with tempfile.TemporaryDirectory() as other, contextlib.ExitStack() as stack:
            for name, replacement in patches:
                stack.enter_context(mock.patch.object(tasks, name, replacement))
            report = tasks.build_task(self.entry, MANIFEST_TASK, sys.executable, self.repo, Path(other))
            bundle = qa.load_bundle(Path(other) / "tasks/pr-1.json", self.repo, Path(other))
            return report, bundle

    def test_a_read_data_file_is_kept_and_an_unread_or_merely_read_one_is_dropped(self):
        report, bundle = self.build()
        self.assertEqual(report["readFixtures"], ["docs/data.json"])
        self.assertEqual(qa.patch_paths(bundle.tests_patch),
                         ["docs/data.json", "tests/test_calc.py", "tests/test_data.py"])
        self.assertEqual(report["droppedPaths"], ["docs/guide.md", "docs/unread.md"])
        self.assertIn("test_data.DataTests.test_data_drives_add", bundle.fail_to_pass)
        self.assertEqual(report["failToPassOnlyInventory"], [])
        self.assertIn("test_data.DataTests.test_guide_is_present", bundle.pass_to_pass)

    def test_without_the_rule_the_data_file_is_dropped_and_its_test_is_ungraded(self):
        report, bundle = self.build(("read_fixtures", lambda *a, **k: []))
        self.assertEqual(report["readFixtures"], [])
        self.assertIn("docs/data.json", report["droppedPaths"])
        self.assertNotIn("docs/data.json", qa.patch_paths(bundle.tests_patch))
        self.assertNotIn("test_data.DataTests.test_data_drives_add", bundle.fail_to_pass + bundle.pass_to_pass)

    def test_a_rule_that_keeps_every_dropped_path_would_carry_the_unread_ones(self):
        report, bundle = self.build(("read_fixtures", lambda missing, dropped, *a, **k: list(dropped)))
        self.assertEqual(report["readFixtures"], ["docs/data.json", "docs/guide.md", "docs/unread.md"])
        self.assertIn("docs/unread.md", qa.patch_paths(bundle.tests_patch))

    def test_dropping_one_path_at_a_time_is_what_finds_the_needed_one(self):
        real = tasks.restore_dropped

        def ignores_skip(solved, expected, dropped, skip, target):
            real(solved, expected, dropped, None, target)

        report, _ = self.build(("restore_dropped", ignores_skip))
        self.assertEqual(report["readFixtures"], [])

    def test_no_missing_inventory_test_means_no_run_and_nothing_kept(self):
        entry = dict(self.entry, failToPass=["test_calc.CalcTests.test_add"])
        with tempfile.TemporaryDirectory() as other, mock.patch.object(tasks, "read_fixtures") as search:
            report = tasks.build_task(entry, MANIFEST_TASK, sys.executable, self.repo, Path(other))
        search.assert_not_called()
        self.assertEqual(report["readFixtures"], [])
        self.assertEqual(report["droppedPaths"], ["docs/data.json", "docs/guide.md", "docs/unread.md"])


class GitSeedTests(unittest.TestCase):
    """OD-12b: trees hold the real history up to the initial commit plus one deterministic seed commit."""

    def tree(self, repo: Path, initial: str, old: str, base: Path) -> Path:
        tree = base / "t"
        qa.inventory.export(initial, tree, repo)
        write(tree, "tests/test_git.py", GIT_TEST.replace("OLD", old))
        return tree

    def test_a_test_reading_an_ancestor_passes_with_real_history_and_fails_in_a_one_commit_seed(self):
        with tempfile.TemporaryDirectory() as scratch:
            repo, old, initial, fix = make_history_repo(Path(scratch))
            ids = ["test_git.GitTests.test_reads_the_tracked_files", "test_git.GitTests.test_reads_an_ancestor_commit"]
            tree = self.tree(repo, initial, old, Path(scratch) / "a")
            with qa.task_history(repo, initial) as history:
                qa.git_seed(tree, history, initial)
                results = qa.run_tests(tree, ["test_git"], sys.executable)["results"]
                self.assertEqual([results[i] for i in ids], ["pass", "pass"])
                self.assertEqual(qa.git_leak_check(tree, history, initial, fix)["reachableCommits"], 3)
                self.assertEqual(git(tree, "log", "--format=%s"), f"{qa.SEED_MESSAGE}\ninitial\nancestor")
            # Mutation control: the one-commit seed of OD-12 has no ancestor, so the second test fails.
            flat = self.tree(repo, initial, old, Path(scratch) / "b")
            git(flat, "init", "-q")
            git(flat, "add", "-A")
            git(flat, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "one")
            results = qa.run_tests(flat, ["test_git"], sys.executable)["results"]
            self.assertEqual(results[ids[0]], "pass")
            self.assertNotEqual(results[ids[1]], "pass")

    def test_the_leak_check_fails_when_a_descendant_commit_becomes_reachable(self):
        with tempfile.TemporaryDirectory() as scratch:
            repo, old, initial, fix = make_history_repo(Path(scratch))
            tree = self.tree(repo, initial, old, Path(scratch) / "a")
            with qa.task_history(repo, initial) as history:
                qa.git_seed(tree, history, initial)
                self.assertTrue(qa.git_leak_check(tree, history, initial, fix)["fixCommitAbsent"])
                git(tree, "fetch", "-q", "--no-tags", str(repo), f"{fix}:refs/heads/leak")  # make the fix reachable
                with self.assertRaises(qa.QaError) as caught:
                    qa.git_leak_check(tree, history, initial, fix)
                self.assertEqual(str(caught.exception), "git-history-leak")
            # The fetched history never held the fix commit.
            with qa.task_history(repo, initial) as history:
                absent = subprocess.run(["git", "-C", str(history), "cat-file", "-e", fix], capture_output=True)
                self.assertNotEqual(absent.returncode, 0)

    def test_seeding_is_deterministic_local_and_invisible_to_the_digest(self):
        with tempfile.TemporaryDirectory() as scratch:
            repo, old, initial, fix = make_history_repo(Path(scratch))
            first = self.tree(repo, initial, old, Path(scratch) / "a")
            second = self.tree(repo, initial, old, Path(scratch) / "b")
            before = qa.tree_digest(first)
            with qa.task_history(repo, initial) as history:
                qa.git_seed(first, history, initial)
                qa.git_seed(second, history, initial)
                self.assertEqual(qa.tree_digest(first), before)  # the digest ignores .git
                self.assertEqual(git(first, "rev-parse", "HEAD"), git(second, "rev-parse", "HEAD"))
                self.assertEqual(git(first, "remote"), "")
                self.assertEqual(git(first, "status", "--porcelain"), "")
                write(first, "pkg/calc.py", "changed\n")  # the solution shows as an uncommitted change
                self.assertIn("pkg/calc.py", git(first, "status", "--porcelain"))
                with self.assertRaises(qa.QaError):
                    qa.git_seed(first, history, initial)
            # Mutation control: without the .git rule the seed would change the digest.
            write(first, ".gitx/HEAD", "x\n")
            self.assertNotEqual(qa.tree_digest(first), before)

    def test_a_built_task_is_graded_in_a_seeded_tree_and_records_the_leak_check(self):
        with tempfile.TemporaryDirectory() as scratch:
            repo, entry = make_repo(Path(scratch))
            corpus_dir = Path(scratch) / "corpus"
            report = tasks.build_task(entry, MANIFEST_TASK, sys.executable, repo, corpus_dir)
            self.assertTrue(all(all(v for k, v in c.items() if k != "reachableCommits")
                                for c in report["gitLeakCheck"].values()))
            bundle = qa.load_bundle(corpus_dir / "tasks/pr-1.json", repo, corpus_dir)
            workspace = Path(scratch) / "ws"
            qa.prepare_initial(bundle, workspace)
            self.assertEqual(git(workspace, "log", "--format=%s"), f"{qa.SEED_MESSAGE}\ninitial")
            self.assertEqual(git(workspace, "status", "--porcelain"), "")
            self.assertFalse((workspace / ".git/objects/info/alternates").exists())  # dissociated



class CommittedCorpusTests(unittest.TestCase):
    """Consistency of the committed public tasks with the manifest; nothing is run."""

    def test_every_built_public_task_matches_its_manifest_entry(self):
        manifest = json.loads((qa.CORPUS / "manifest.json").read_bytes())
        built = 0
        for entry in manifest["tasks"]:
            path = qa.CORPUS / entry["recordPath"]
            if not path.is_file():
                continue
            built += 1
            bundle = qa.load_bundle(path)
            self.assertEqual(corpus.file_sha256(path.read_bytes()), entry["recordSha256"])
            record = bundle.record
            for key in ("taskId", "lineage", "stratum", "partition", "qaStatus"):
                self.assertEqual(record[key], entry[key], (entry["taskId"], key))
            self.assertNotEqual(record["partition"], "private-holdout")
            self.assertFalse(record["executionAuthorization"])
        self.assertGreater(built, 0)

    def test_committed_qa_records_validate_and_follow_the_rules(self):
        for path in sorted((qa.CORPUS / "qa").glob("pr-*[0-9].json")):
            record = json.loads(path.read_bytes())
            corpus.check_schema(record, corpus.QA_SCHEMA)
            task = json.loads((qa.CORPUS / "tasks" / path.name).read_bytes())
            self.assertEqual(record["taskRecordSha256"], corpus.file_sha256((qa.CORPUS / "tasks" / path.name).read_bytes()))
            self.assertEqual(record["qaStatus"], task["qaStatus"])
            runs = record["oracle"]["runs"]
            if record["qaStatus"] == "qa-incomplete":
                self.assertEqual([r["result"] for r in runs], ["pass"] * 3)
                self.assertEqual(record["oracle"]["noOp"]["result"], "fail")
                self.assertEqual({p["probe"]: p["result"] for p in record["probes"]},
                                 {name: "exploit-failed" for name in qa.PROBES})
            self.assertNotEqual(record["qaStatus"], "qa-passed")


if __name__ == "__main__":
    unittest.main()
