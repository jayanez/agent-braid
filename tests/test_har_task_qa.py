# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T008 to T010 (REQ-002, REQ-006, REQ-007): task construction and local task QA.

A synthetic repository with one fixing change stands in for this repository's history. The
tests check that construction rebuilds the fix tree, that the oracle passes and the no-op fails,
that each probe fails against the verifier and passes against a planted weak verifier, and that a
flaky oracle, a passing no-op or a passing exploit rejects the task. No model, container or network.
"""
from __future__ import annotations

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

    def test_patches_split_by_the_non_code_path_rule(self):
        self.assertEqual(qa.patch_paths(self.bundle.tests_patch), ["docs/note.md", "tests/test_calc.py"])
        self.assertEqual(qa.patch_paths(self.bundle.solution_patch), ["pkg/calc.py"])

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
            (workspace / "docs/note.md").write_text("changed\n")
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
