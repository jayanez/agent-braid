# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T005 (REQ-003 / SC-003): the read-only history inventory under the frozen rule.

A synthetic Git repository holds one pull request per rule branch. Every one is listed
with the reason the rule gives, candidates carry their fail-to-pass tests, and the
repository's refs and objects are unchanged by the run. The committed inventory is
checked against this repository's history without running any test.
"""
from __future__ import annotations

from collections import Counter
import contextlib
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import har_corpus_inventory as inv  # noqa: E402

GOOD = "def double(x):\n    return x * 2\n"
BUGGY = "def double(x):\n    return x + 2\n"
CODE_ERROR = "def double(x):\n    raise ValueError('bug')\n"
SLOW_GOOD = "import time\n\n\ndef double(x):\n    time.sleep(3)\n    return x * 2\n"
TEST_SIX = "    def test_six(self):\n        self.assertEqual(double(3), 6)\n"
TEST_TEN = "    def test_ten(self):\n        self.assertEqual(double(5), 10)\n"
INVENTORY = inv.CORPUS / "inventory.json"


def module_source(body: str, header: str = "") -> str:
    return (f"{header}import unittest\nfrom pkg.mod import double\n\n\nclass T(unittest.TestCase):\n"
            f"    def test_callable(self):\n        self.assertTrue(callable(double))\n\n{body}")


class Repo:
    def __init__(self, path: Path):
        self.path = path
        path.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        self.git("config", "commit.gpgsign", "false")

    def git(self, *args: str) -> str:
        env = {**os.environ, "GIT_AUTHOR_DATE": "2026-11-01T10:00:00Z",
               "GIT_COMMITTER_DATE": "2026-11-01T10:00:00Z"}
        return subprocess.run(["git", "-C", str(self.path), *args], check=True, capture_output=True,
                              text=True, env=env).stdout

    def commit(self, subject: str, files: dict[str, str | None], executable=()) -> str:
        for name, text in files.items():
            target = self.path / name
            if text is None:
                target.unlink()
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
            target.chmod(0o755 if name in executable else 0o644)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", subject)
        return self.git("rev-parse", "HEAD").strip()


class PureRuleTests(unittest.TestCase):
    def test_fix_subjects(self):
        for subject in ("fix: a (#1)", "fix(082): a (#1)", "fix!: a (#1)", "fix(a,b)!: a (#1)"):
            self.assertTrue(inv.FIX_SUBJECT.match(subject), subject)
        for subject in ("feat: a (#1)", "fixup: a (#1)", "Fix: a (#1)", "docs(fix): a (#1)", "chore: fix (#1)"):
            self.assertFalse(inv.FIX_SUBJECT.match(subject), subject)

    def test_pull_request_numbers(self):
        self.assertEqual(inv.pull_request("fix: a (#123)"), 123)
        self.assertEqual(inv.pull_request("Merge pull request #203 from owner/branch"), 203)
        for subject in ("fix: a (#123) tail", "fix: a #123", "Merge branch 'x'", "Merge pull request #12"):
            self.assertIsNone(inv.pull_request(subject), subject)

    def test_network_imports(self):
        for line in ("import requests", "from httpx import Client", "import urllib.request",
                     "from urllib.request import urlopen", "from urllib import parse, request",
                     "    import requests"):
            self.assertTrue(inv.NETWORK_IMPORT.search(line), line)
        for line in ("import socket", "import http.client", "from urllib.parse import quote",
                     "# import requests is not used", "requests_total = 1", "import urllib.parse"):
            self.assertFalse(inv.NETWORK_IMPORT.search(line), line)

    def test_path_classes(self):
        self.assertTrue(inv.is_code_path("agent_braid/x.py"))
        self.assertTrue(inv.is_code_path("schemas/a.json"))
        for path in ("tests/test_x.py", "docs/a.txt", "specs/082-x/a.json", "README.md", "skills/x/SKILL.md"):
            self.assertFalse(inv.is_code_path(path), path)
        self.assertEqual(inv.test_modules([("M", "tests/test_a.py", "100644"), ("D", "tests/test_b.py", "000000"),
                                           ("A", "tests/helper.py", "100644"),
                                           ("A", "tests/sub/test_c.py", "100644")]), ["tests/test_a.py"])
        self.assertEqual(inv.module_name("tests/test_a.py"), "test_a")

    def test_spec_features(self):
        self.assertEqual(inv.spec_features("fix(082,083): a (#1)", ["specs/049-x/a.md", "tests/t.py"]),
                         ["049", "082", "083"])
        self.assertEqual(inv.spec_features("fix: SPEC-065 T009 (#1)", []), ["065"])
        self.assertEqual(inv.spec_features("fix(viewer): a (#1)", []), [])

    def test_skip_guards(self):
        source = b"""import unittest, sys

class A(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "darwin", "macOS")
    def test_mac(self): pass
    @skipIf(False, "never")
    def test_guarded_by_name(self): pass
    def test_runtime(self):
        if True:
            self.skipTest("host")
    def test_plain(self): pass

@unittest.skip("all")
class B(unittest.TestCase):
    def test_b(self): pass

class C(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise unittest.SkipTest("no host")
    def test_c(self): pass
"""
        self.assertEqual(inv.skip_guarded(source, "m"),
                         {"m.A.test_mac", "m.A.test_guarded_by_name", "m.A.test_runtime", "m.B.", "m.C."})
        self.assertEqual(inv.skip_guarded(b"import unittest\nraise unittest.SkipTest('x')\n", "m"), {"m."})
        self.assertEqual(inv.skip_guarded(b"def setUpModule():\n    raise SkipTest('x')\n", "m"), {"m."})
        self.assertEqual(inv.skip_guarded(b"def broken(:\n", "m"), set())
        results = {"m.A.test_mac": "pass", "m.A.test_plain": "assertion", "m.B.test_b": "skipped",
                   "m.Bx.test": "pass"}
        self.assertEqual(inv.unguarded(results, {"m.A.test_mac", "m.B."}),
                         {"m.A.test_plain": "assertion", "m.Bx.test": "pass"})

    def test_qualification(self):
        self.assertEqual(inv.qualify({"a": "assertion", "b": "pass"}, {"a": "pass", "b": "pass"}),
                         ("candidate", ["a"], 1))
        self.assertEqual(inv.qualify({"a": "code-error"}, {"a": "pass"}), ("candidate", ["a"], 0))
        for pre_class in ("test-error", "collection-setup", "skipped", "pass", "expected-failure"):
            self.assertEqual(inv.qualify({"a": pre_class}, {"a": "pass"})[0], "no-counted-failure", pre_class)
        self.assertEqual(inv.qualify({"a": "assertion"}, {"a": "skipped"})[0], "not-passing-at-fix")
        self.assertEqual(inv.qualify({"a": "assertion"}, {})[0], "not-passing-at-fix")
        self.assertEqual(inv.qualify({}, {"a": "pass"}), ("no-tests", [], 0))

    def test_rule_is_pinned(self):
        self.assertEqual(sha256(inv.RULE.read_bytes()).hexdigest(), inv.RULE_SHA256)
        with tempfile.TemporaryDirectory() as scratch:
            changed = Path(scratch) / "rule.md"
            changed.write_bytes(inv.RULE.read_bytes() + b"\n")
            with self.assertRaisesRegex(inv.InventoryError, "selection rule"):
                inv.check_rule(changed)

    def test_rule_is_checked_before_anything_else(self):
        with self.assertRaisesRegex(inv.InventoryError, "selection rule"):
            inv.inventory("HEAD", "/nonexistent/python", repo=Path("/nonexistent"), pinned="0" * 64)

    def test_unusable_interpreter_refuses_before_history(self):
        with self.assertRaisesRegex(inv.InventoryError, "interpreter"):
            inv.inventory("HEAD", "/nonexistent/python", repo=Path("/nonexistent"))
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            self.assertEqual(inv.main(["--cutoff", "HEAD", "--python", "/nonexistent/python"]), 2)
        self.assertIn("Inventory refused: interpreter cannot run", stderr.getvalue())


class HistoryInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        repo = cls.repo = Repo(Path(scratch.name) / "repo")
        repo.commit("chore: initial commit", {"pkg/__init__.py": "", "pkg/mod.py": BUGGY,
                                               "tests/test_mod.py": module_source(""),
                                               "tests/obsolete.txt": "old fixture\n"})
        cls.expected = {}

        def pr(number, subject, files, reason, **kwargs):
            commit = repo.commit(f"{subject} (#{number})", files, **kwargs)
            cls.expected[number] = (reason, commit)

        pr(1, "feat: add a feature", {"pkg/mod.py": BUGGY + "\n"}, "not-fix-type")
        pr(2, "fix: code only", {"pkg/mod.py": BUGGY + "\n\n"}, "no-test-change")
        pr(3, "fix: docs and tests", {"docs/a.md": "x", "tests/test_mod.py": module_source("") + "\n"},
           "no-code-change")
        pr(4, "fix: helper only", {"pkg/mod.py": BUGGY + "#\n", "tests/helper.py": "X = 1\n"}, "no-test-module")
        pr(5, "fix: network", {"pkg/mod.py": BUGGY + "##\n",
                                "tests/test_mod.py": module_source(TEST_SIX, "import requests\n")}, "network-test")
        # Assertion failure before the fix, pass after it.
        pr(6, "fix(082): double multiplies", {"pkg/mod.py": GOOD, "tests/test_mod.py": module_source(TEST_SIX)},
           "candidate")
        # The test imports a name the fix adds: a collection error of the test itself.
        pr(7, "fix: add triple", {"pkg/mod.py": GOOD + "def triple(x):\n    return 3 * x\n",
                                  "tests/test_triple.py": "import unittest\nfrom pkg.mod import triple\n\n\n"
                                  "class T(unittest.TestCase):\n    def test_t(self):\n"
                                  "        self.assertEqual(triple(2), 6)\n"}, "no-counted-failure")
        # Error raised from code under test before the fix.
        repo.commit("chore: break double", {"pkg/mod.py": CODE_ERROR, "tests/test_mod.py": module_source("")})
        pr(8, "fix: double raises", {"pkg/mod.py": GOOD, "tests/test_mod.py": module_source(TEST_TEN)}, "candidate")
        pr(9, "fix: wrong fix", {"pkg/mod.py": GOOD + "\n", "tests/test_mod.py": module_source(
            "    def test_bad(self):\n        self.assertEqual(double(1), 3)\n")}, "not-passing-at-fix")
        pr(10, "fix: skipped", {"pkg/mod.py": GOOD + "\n\n", "tests/test_mod.py": module_source(
            "    @unittest.skip('native host')\n    def test_s(self):\n        self.assertEqual(double(1), 3)\n")},
           "no-counted-failure")
        pr(11, "fix: test bug", {"pkg/mod.py": GOOD + "\n\n\n", "tests/test_mod.py": module_source(
            "    def test_e(self):\n        raise RuntimeError('test')\n")}, "no-counted-failure")
        pr(12, "fix: setup", {"pkg/mod.py": BUGGY, "tests/test_setup.py":
                              "import unittest\nfrom pkg.mod import double\n\n\nclass T(unittest.TestCase):\n"
                              "    def setUp(self):\n        double(None)\n\n    def test_s(self):\n        pass\n"},
           "no-counted-failure")
        # A guard that does not apply on this host still removes the test (rule step 11).
        pr(13, "fix: host-guarded", {"pkg/mod.py": GOOD, "tests/test_mod.py": module_source(
            "    @unittest.skipIf(False, 'native host only')\n" + TEST_SIX)}, "no-counted-failure")
        # A module that fails to load for a non-import error does not hide the other module.
        repo.commit("chore: break again", {"pkg/mod.py": BUGGY})
        pr(14, "fix: two modules", {"pkg/mod.py": GOOD + "NEW = 1\n",
                                    "tests/test_mod.py": module_source(TEST_SIX),
                                    "tests/test_new.py": "import pkg.mod\nVALUE = pkg.mod.NEW\n"}, "candidate")
        # A runner that dies writes no result.
        pr(15, "fix: dying runner", {"pkg/mod.py": GOOD + "\n#\n",
                                     "tests/test_exit.py": "import os\nos._exit(3)\n"}, "runner-error")
        # Documentation changes are applied before the fix, so a document-only failure does not count.
        pr(16, "fix: docs and code", {"pkg/mod.py": GOOD + "\n##\n", "docs/rule.md": "rule two\n",
                                      "tests/test_doc.py": "import unittest\nfrom pathlib import Path\n\n\n"
                                      "class T(unittest.TestCase):\n    def test_doc(self):\n"
                                      "        self.assertEqual(Path('docs/rule.md').read_text(), 'rule two\\n')\n"},
           "no-counted-failure")
        # A deleted fixture is deleted before the fix too.
        pr(17, "fix: drop fixture", {"pkg/mod.py": GOOD + "\n###\n", "tests/obsolete.txt": None,
                                     "tests/test_gone.py": "import unittest\nfrom pathlib import Path\n\n\n"
                                     "class T(unittest.TestCase):\n    def test_gone(self):\n"
                                     "        self.assertFalse(Path('tests/obsolete.txt').exists())\n"},
           "no-counted-failure")
        # An executable fixture keeps its mode before the fix.
        pr(18, "fix: tool fixture", {"pkg/mod.py": GOOD + "\n####\n", "tests/fixtures/tool.sh": "#!/bin/sh\n",
                                     "tests/test_tool.py": "import os, unittest\n\n\nclass T(unittest.TestCase):\n"
                                     "    def test_tool(self):\n"
                                     "        self.assertTrue(os.access('tests/fixtures/tool.sh', os.X_OK))\n"},
           "no-counted-failure", executable=("tests/fixtures/tool.sh",))
        # A merge commit with GitHub's default subject is listed, not counted as a plain commit.
        repo.git("checkout", "-q", "-b", "topic")
        repo.commit("fix: on a branch", {"pkg/mod.py": GOOD + "\n#####\n"})
        repo.git("checkout", "-q", "main")
        repo.git("merge", "-q", "--no-ff", "topic", "-m", "Merge pull request #19 from owner/topic")
        cls.expected[19] = ("merge-commit", repo.git("rev-parse", "HEAD").strip())
        # The fix makes the code slow: the pre-fix run finishes, the fix run can time out.
        repo.commit("chore: break once more", {"pkg/mod.py": BUGGY})
        pr(20, "fix: slow fix",
           {"pkg/mod.py": SLOW_GOOD, "tests/test_mod.py": module_source(TEST_SIX, "# slow\n")}, "candidate")
        cls.head = repo.git("rev-parse", "HEAD").strip()
        cls.refs_before = repo.git("for-each-ref")
        cls.objects_before = repo.git("count-objects", "-v")
        cls.status_before = repo.git("status", "--porcelain")
        cls.result = inv.inventory(cls.head, sys.executable, repo=repo.path, timeout=120)

    def entries(self):
        return {e["pr"]: e for e in self.result["entries"]}

    def test_every_pull_request_is_listed_with_its_reason(self):
        got = {n: (e["reason"] if e["status"] == "excluded" else "candidate") for n, e in self.entries().items()}
        self.assertEqual(got, {n: reason for n, (reason, _) in self.expected.items()})
        self.assertEqual(self.result["nonPullRequestCommits"], 4)  # initial and three chores

    def test_candidates_carry_their_oracle(self):
        entries = self.entries()
        self.assertEqual(entries[6]["failToPass"], ["test_mod.T.test_six"])
        self.assertEqual(entries[6]["preFixClasses"], {"assertion": 1, "pass": 1})
        self.assertEqual(entries[6]["fixClasses"], {"pass": 2})
        self.assertEqual(entries[6]["passToPassCount"], 1)
        self.assertEqual(entries[6]["specFeatures"], ["082"])
        self.assertEqual(entries[8]["failToPass"], ["test_mod.T.test_ten"])
        self.assertEqual(entries[8]["preFixClasses"], {"code-error": 1, "pass": 1})
        self.assertEqual(entries[14]["failToPass"], ["test_mod.T.test_six"])
        self.assertEqual(entries[14]["preFixClasses"], {"assertion": 1, "collection-setup": 1, "pass": 1})
        for number, (_, commit) in self.expected.items():
            self.assertEqual(entries[number]["fixCommit"], commit)
            self.assertEqual(entries[number]["mergeDate"], "2026-11-01")
        self.assertEqual(entries[6]["preFixCommit"], self.repo.git("rev-parse", self.expected[6][1] + "^").strip())

    def test_classes_of_excluded_runs(self):
        entries = self.entries()
        self.assertEqual(entries[7]["preFixClasses"], {"collection-setup": 1})
        self.assertEqual(entries[10]["preFixClasses"], {"pass": 1, "skipped": 1})
        self.assertEqual(entries[10]["skipGuarded"], 1)
        self.assertEqual(entries[11]["preFixClasses"], {"pass": 1, "test-error": 1})
        self.assertEqual(entries[12]["preFixClasses"], {"collection-setup": 1})
        self.assertEqual(entries[13]["preFixClasses"], {"assertion": 1, "pass": 1})  # guarded, so not counted
        self.assertEqual(entries[13]["skipGuarded"], 1)
        self.assertEqual(entries[15]["runnerExitCode"], 3)
        for number in (16, 17, 18):
            self.assertEqual(entries[number]["preFixClasses"], {"pass": 1}, number)

    def test_fix_run_timeout_keeps_the_pre_fix_classes(self):
        _, commit = self.expected[20]
        entry = next(c for c in inv.history(self.head, self.repo.path) if c["commit"] == commit)
        result = inv.inspect_pull_request(entry, 20, sys.executable, self.repo.path, timeout=2)
        self.assertEqual((result["status"], result["reason"]), ("excluded", "timeout"))
        self.assertEqual(result["preFixClasses"], {"assertion": 1, "pass": 1})
        self.assertNotIn("fixClasses", result)

    def test_summary(self):
        reasons = [reason for reason, _ in self.expected.values()]
        self.assertEqual(self.result["candidates"], reasons.count("candidate"))
        self.assertEqual(self.result["excluded"], dict(Counter(r for r in reasons if r != "candidate")))
        self.assertEqual(self.result["yield"], {"candidates": reasons.count("candidate"), "inspected": len(reasons)})
        self.assertEqual(self.result["selectionRuleSha256"], inv.RULE_SHA256)
        self.assertEqual(self.result["cutoffCommit"], self.head)
        self.assertIs(self.result["executionAuthorization"], False)

    def test_repository_is_unchanged(self):
        self.assertEqual(self.repo.git("for-each-ref"), self.refs_before)
        self.assertEqual(self.repo.git("count-objects", "-v"), self.objects_before)
        self.assertEqual(self.repo.git("status", "--porcelain"), self.status_before)

    def test_replay_is_identical(self):
        again = inv.inventory(self.head, sys.executable, repo=self.repo.path, timeout=120)
        self.assertEqual(again, self.result)


class CommittedInventoryTests(unittest.TestCase):
    """procedure_003 replay without test runs: the committed inventory lists exactly the
    pull requests of the cutoff's history, under the pinned rule, with the static reasons."""

    @classmethod
    def setUpClass(cls):
        cls.inventory = json.loads(INVENTORY.read_text())

    def test_rule_and_format(self):
        self.assertEqual(self.inventory["selectionRuleSha256"], inv.RULE_SHA256)
        self.assertEqual(self.inventory["format"], inv.FORMAT)
        self.assertIs(self.inventory["executionAuthorization"], False)

    def test_every_pull_request_listed_once_with_its_static_reason(self):
        commits = inv.history(self.inventory["cutoffCommit"])
        listed = [(c, n) for c, n in ((c, inv.pull_request(c["subject"])) for c in commits) if n is not None]
        entries = self.inventory["entries"]
        self.assertEqual([e["pr"] for e in entries], [n for _, n in listed])
        self.assertEqual([e["fixCommit"] for e in entries], [c["commit"] for c, _ in listed])
        self.assertEqual(self.inventory["nonPullRequestCommits"], len(commits) - len(listed))
        for (commit, number), entry in zip(listed, entries):
            if len(commit["parents"]) != 1:
                static = "merge-commit"
            else:
                changed = inv.changes(commit["parents"][0], commit["commit"])
                static = inv.static_reason(commit["subject"], changed, inv.test_modules(changed),
                                           lambda p, c=commit["commit"]: inv.git("show", f"{c}:{p}"))
            with self.subTest(pr=number):
                if static is not None:
                    self.assertEqual((entry["status"], entry["reason"]), ("excluded", static))
                else:
                    self.assertTrue("preFixClasses" in entry or "runnerExitCode" in entry
                                    or entry.get("reason") == "timeout")

    def test_counts_agree(self):
        entries = self.inventory["entries"]
        candidates = [e for e in entries if e["status"] == "candidate"]
        self.assertEqual(self.inventory["candidates"], len(candidates))
        self.assertEqual(self.inventory["inspected"], len(entries))
        self.assertEqual(self.inventory["excluded"],
                         dict(Counter(e["reason"] for e in entries if e["status"] == "excluded")))
        for entry in candidates:
            modules = set(map(inv.module_name, entry["testModules"]))
            self.assertTrue(entry["failToPass"])
            self.assertTrue(all(t.split(".")[0] in modules for t in entry["failToPass"]))


if __name__ == "__main__":
    unittest.main()
