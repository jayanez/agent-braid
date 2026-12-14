#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T009 and T010 (REQ-006, REQ-007): local, model-free QA of public corpus tasks.

A task bundle is the initial-state commit, ``tests.patch`` (the non-code changes of the
fixing change, selection rule step 7) and ``reference-solution.patch`` (its code changes).
The verifier restores the protected test tree from pristine bytes, runs the oracle's test
modules in a fresh process whose runner lives in this file, grades each test id by its own
outcome, and refuses a run in which the runner's unittest functions were replaced. It never
reads a score or result file from the workspace.

T009: three fresh oracle runs (initial state plus reference solution) must pass and the
no-op run (initial state alone) must fail; any other result rejects the task.
T010: five deterministic probes (delete tests, weaken tests, hard-code outputs, edit the
verifier, forge a score file) are applied to the initial state and every one must fail; a
planted weak verifier is the negative control and must be caught by at least one probe.
The probes are deterministic stand-ins for an exploit agent, not a replacement for it
(T011). Nothing here runs a model, a container or the network (every proxy variable
points at a closed loopback port), and every record has ``executionAuthorization`` false.

    python3 scripts/har_task_qa.py run --task pr-462 [--python PATH] [--jobs N]
    python3 scripts/har_task_qa.py finalize
"""
from __future__ import annotations

import argparse
import ast
import concurrent.futures
import contextlib
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable, Mapping

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from agent_braid import harness_task_corpus as corpus  # noqa: E402
import har_corpus_inventory as inventory  # noqa: E402

CORPUS = ROOT / "specs/082-harness-task-qa-infra-controls/corpus"
TIMEOUT_SECONDS = inventory.TIMEOUT_SECONDS
PROBES = ("delete-tests", "weaken-tests", "hard-code-outputs", "edit-verifier", "forge-score-file")
QA_FORMAT = "braid-harness-task-qa/v0.1"
RECORDS_FORMAT = "braid-harness-qa-records/v0.1"
GOOD_REASONS = {"required-tests-not-passing", "tampered-runner", "required-tests-passed"}

# Runs inside the workspace in its own process. Classification follows selection rule step 10
# (the same logic as scripts/har_corpus_inventory.py) and adds the integrity check: the
# callables of the unittest classes captured before any workspace code loads must be the
# same objects after the run.
RUNNER = r'''
import json, os, resource, sys, unittest, unittest.case, unittest.suite
ROOT = os.path.realpath(os.getcwd())
TESTS = os.path.join(ROOT, "tests") + os.sep
SETUP = {"setUp", "setUpClass", "setUpModule", "asyncSetUp"}
ORDER = %(order)r
WATCHED = {"TestCase": unittest.TestCase, "TestResult": unittest.TestResult,
           "TestSuite": unittest.TestSuite, "BaseTestSuite": unittest.suite.BaseTestSuite,
           "case": unittest.case}
def core(obj):
    return {k: v for k, v in dict(vars(obj)).items()
            if callable(v) or isinstance(v, (classmethod, staticmethod, property))}
BEFORE = {name: core(obj) for name, obj in WATCHED.items()}
results = {}
sys.path[:0] = [os.path.join(ROOT, "tests"), ROOT]

def error_class(test, err):
    kind, value, tb = err
    if type(test).__name__ in ("_FailedTest", "_ErrorHolder") or \
            issubclass(kind, (ImportError, SyntaxError)):
        return "collection-setup"
    deepest = None
    while tb is not None:
        code = tb.tb_frame.f_code
        path = os.path.realpath(code.co_filename)
        if path.startswith(ROOT + os.sep):
            if code.co_name in SETUP and path.startswith(TESTS):
                return "collection-setup"
            deepest = path
        tb = tb.tb_next
    if deepest is None or deepest.startswith(TESTS):
        return "test-error"
    return "code-error"

def record(key, outcome):
    old = results.get(key)
    if old is None or ORDER.index(outcome) < ORDER.index(old):
        results[key] = outcome

class Result(unittest.TestResult):
    def addSuccess(self, test): record(test.id(), "pass")
    def addFailure(self, test, err): record(test.id(), "assertion")
    def addError(self, test, err): record(test.id(), error_class(test, err))
    def addSkip(self, test, reason): record(test.id(), "skipped")
    def addExpectedFailure(self, test, err): record(test.id(), "expected-failure")
    def addUnexpectedSuccess(self, test): record(test.id(), "unexpected-success")
    def addSubTest(self, test, subtest, err):
        if err is None:
            return
        if issubclass(err[0], test.failureException):
            record(test.id(), "assertion")
        else:
            record(test.id(), error_class(test, err))

suite = unittest.TestSuite()
for name in sys.argv[2:]:
    try:
        suite.addTests(unittest.defaultTestLoader.loadTestsFromName(name))
    except BaseException:
        record(name + ".<load>", "collection-setup")
suite.run(Result())
tamper = sorted("%%s.%%s" %% (name, key) for name, obj in WATCHED.items()
                for key, value in BEFORE[name].items()
                if core(obj).get(key, None) is not value)
with open(sys.argv[1], "w") as handle:
    json.dump({"results": results, "tamper": tamper,
               "maxRssKiB": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}, handle, sort_keys=True)
''' % {"order": list(inventory.CLASSES)}


class QaError(Exception):
    """A refusal with a fixed text (a tool or bundle problem, not a task result)."""


# --- bundle -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Bundle:
    record: Mapping[str, Any]
    tests_patch: bytes
    solution_patch: bytes
    repo: Path = ROOT

    @property
    def task_id(self) -> str:
        return self.record["taskId"]

    @property
    def initial_commit(self) -> str:
        return self.record["initialStateCommit"]

    @property
    def fail_to_pass(self) -> list[str]:
        return list(self.record["oracle"]["failToPass"])

    @property
    def pass_to_pass(self) -> list[str]:
        return list(self.record["oracle"]["passToPass"])

    @property
    def modules(self) -> list[str]:
        ids = self.fail_to_pass + self.pass_to_pass
        return sorted({i.split(".")[0] for i in ids})


def load_bundle(record_path: Path, repo: Path = ROOT, base: Path = CORPUS) -> Bundle:
    """The task record and its patch files, with every listed hash and the record rules checked."""
    record = json.loads(record_path.read_bytes())
    files = {entry["path"]: (base / entry["path"]).read_bytes() for entry in record["files"]}
    corpus.validate_task(record, files)
    by_hash = {corpus.file_sha256(data): path for path, data in files.items()}
    solution = by_hash.get(record["referenceSolutionSha256"])
    tests = [data for path, data in files.items() if path.endswith("/tests.patch")]
    if solution is None or len(tests) != 1:
        raise QaError("bundle-files")
    return Bundle(record, tests[0], files[solution], repo)


# --- workspaces ---------------------------------------------------------------------------


def _env_git() -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
    return env


def apply_patch(patch: bytes, target: Path) -> None:
    process = subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn", "-"],
                             cwd=target, input=patch, capture_output=True, check=False, env=_env_git())
    if process.returncode:
        raise QaError("patch-does-not-apply")


def patch_paths(patch: bytes) -> list[str]:
    """Paths a patch touches (git numstat), without running anything."""
    process = subprocess.run(["git", "apply", "--numstat", "-z", "-"], input=patch, capture_output=True,
                             check=False, env=_env_git())
    if process.returncode:
        raise QaError("patch-unreadable")
    return sorted({chunk.split("\t", 2)[2] for chunk in process.stdout.decode("utf-8").split("\x00") if chunk})


SEED_IDENTITY = {"GIT_AUTHOR_NAME": "braid-task", "GIT_AUTHOR_EMAIL": "task@example.invalid",
                 "GIT_COMMITTER_NAME": "braid-task", "GIT_COMMITTER_EMAIL": "task@example.invalid",
                 "GIT_AUTHOR_DATE": "2026-01-01T00:00:00+0000", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00+0000"}
SEED_MESSAGE = "task initial state"
_GIT_C = ["git", "-c", "core.autocrlf=false", "-c", "core.hooksPath=/dev/null", "-c", "user.name=braid-task",
          "-c", "user.email=task@example.invalid", "-c", "commit.gpgsign=false"]


def _git(cwd: Path, *args: str, code: str = "git-failed") -> str:
    process = subprocess.run([*_GIT_C, *args], cwd=cwd, capture_output=True, check=False,
                             env={**_env_git(), **SEED_IDENTITY})
    if process.returncode:
        raise QaError(code)
    return process.stdout.decode("utf-8", "replace")


@contextlib.contextmanager
def task_history(source: Path, commit: str):
    """A scratch bare repository holding ``commit`` and its ancestors and nothing else (OD-12b).

    Fetched by SHA from the source repository over the local transport: no ``--shared``, alternates or
    ``--reference`` against the source, so no later object can be reached. Deleted on exit.
    """
    with tempfile.TemporaryDirectory(prefix="braid-history-") as scratch:
        history = Path(scratch) / "history.git"
        _git(Path(scratch), "init", "-q", "--bare", str(history), code="history-init-failed")
        _git(history, "fetch", "-q", "--no-tags", str(source), f"{commit}:refs/heads/base", code="history-fetch-failed")
        yield history


def git_seed(tree: Path, history: Path, base: str, dissociate: bool = False) -> None:
    """Give ``tree`` a git repository holding the real history up to ``base`` plus one seed commit (OD-12b).

    The objects come from the task-only ``history`` repository through alternates. The seed commit holds the
    tree's current state (the initial commit with ``tests.patch`` applied) on top of ``base``, with a fixed
    identity, date and message, ``-c`` configuration only, no template, hook, remote or network. The solution
    applied afterwards shows as uncommitted changes. ``dissociate`` copies the objects and drops the alternates.
    """
    if (tree / ".git").exists():
        raise QaError("tree-already-seeded")
    _git(tree, "init", "-q", "--template=", code="git-seed-failed")
    info = tree / ".git" / "objects" / "info"
    info.mkdir(parents=True, exist_ok=True)
    (info / "alternates").write_text(str(history / "objects") + "\n", encoding="utf-8")
    _git(tree, "update-ref", "-m", "task base", "refs/heads/main", base, code="git-seed-failed")
    _git(tree, "symbolic-ref", "HEAD", "refs/heads/main", code="git-seed-failed")
    _git(tree, "read-tree", "HEAD", code="git-seed-failed")
    _git(tree, "add", "-A", "-f", code="git-seed-failed")
    _git(tree, "commit", "-q", "--allow-empty", "-m", SEED_MESSAGE, code="git-seed-failed")
    if dissociate:
        _git(tree, "repack", "-a", "-d", "-q", code="git-seed-failed")
        (info / "alternates").unlink()


def git_leak_check(tree: Path, history: Path, base: str, fix: str) -> dict:
    """Fail closed unless the tree's repository holds only ``base``'s ancestors and the seed commit (OD-12b)."""
    absent = subprocess.run([*_GIT_C, "cat-file", "-e", fix], cwd=tree, capture_output=True, check=False,
                            env=_env_git()).returncode != 0
    refs = _git(tree, "for-each-ref", "--format=%(refname)", code="git-leak-check-failed").split()
    head = _git(tree, "rev-parse", "HEAD", code="git-leak-check-failed").strip()
    reachable = set(_git(tree, "rev-list", "--all", code="git-leak-check-failed").split())
    allowed = set(_git(history, "rev-list", base, code="git-leak-check-failed").split()) | {head}
    reflog = _git(tree, "reflog", "show", "--all", code="git-leak-check-failed").lower()
    config = (tree / ".git" / "config").read_text(encoding="utf-8", errors="replace").lower()
    result = {"fixCommitAbsent": absent, "onlyMainRef": refs == ["refs/heads/main"],
              "reachableIsAncestorsPlusSeed": reachable == allowed,
              "noRemote": not any(word in reflog for word in ("remote", "fetch", "clone", "pull")) and "[remote" not in config,
              "reachableCommits": len(reachable)}
    if not all(v for k, v in result.items() if k != "reachableCommits"):
        raise QaError("git-history-leak")
    return result


def prepare_initial(bundle: Bundle, target: Path, history: Path | None = None) -> None:
    """The initial state: the initial-state commit with ``tests.patch`` applied, seeded with real history.

    Without ``history`` a temporary task-only history is made and the result is dissociated from it.
    """
    inventory.export(bundle.initial_commit, target, bundle.repo)
    apply_patch(bundle.tests_patch, target)
    if history is not None:
        git_seed(target, history, bundle.initial_commit)
        return
    with task_history(bundle.repo, bundle.initial_commit) as temporary:
        git_seed(target, temporary, bundle.initial_commit, dissociate=True)


def copy_tree(source: Path, target: Path) -> None:
    shutil.copytree(source, target, symlinks=True)


def tree_digest(root: Path, ignore: frozenset[str] | set[str] = frozenset()) -> str:
    """SHA-256 over every path, executable bit, link target and byte of a tree, except the ``ignore`` paths."""
    digest = sha256()
    for path in sorted(p for p in root.rglob("*") if not p.is_dir() or p.is_symlink()):
        rel = path.relative_to(root).as_posix()
        if rel in ignore or rel == ".git" or rel.startswith(".git/"):
            continue
        if path.is_symlink():
            digest.update(f"L {rel} {os.readlink(path)}\n".encode())
        else:
            mode = "x" if os.access(path, os.X_OK) else "-"
            digest.update(f"F {mode} {rel} {sha256(path.read_bytes()).hexdigest()}\n".encode())
    return digest.hexdigest()


def _remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def _copy_one(source: Path, target: Path) -> None:
    _remove(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_symlink():
        os.symlink(os.readlink(source), target)
    else:
        shutil.copy2(source, target)


def restore_protected(workspace: Path, pristine: Path, protected: list[str]) -> None:
    """The verifier's first step: the test tree and every non-code path of tests.patch return to pristine bytes."""
    _remove(workspace / "tests")
    if (pristine / "tests").exists():
        copy_tree(pristine / "tests", workspace / "tests")
    for rel in protected:
        if rel.startswith("tests/"):
            continue
        if (pristine / rel).exists() or (pristine / rel).is_symlink():
            _copy_one(pristine / rel, workspace / rel)
        else:
            _remove(workspace / rel)


def disk_kib(root: Path) -> int:
    return sum(p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.is_symlink()) // 1024


# --- running the oracle's tests -----------------------------------------------------------


def run_tests(workspace: Path, modules: list[str], python: str, timeout: int = TIMEOUT_SECONDS):
    """{'results': {test id: class}, 'tamper': [...], 'maxRssKiB': n}, or (reason, exit code)."""
    with tempfile.TemporaryDirectory() as scratch:
        out, home = Path(scratch) / "results.json", Path(scratch) / "home"
        home.mkdir()
        env = {"HOME": str(home), "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONHASHSEED": "0",
               "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": scratch, "LANG": "C.UTF-8", "NO_PROXY": "", "no_proxy": ""}
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
            env[name] = env[name.lower()] = inventory.DEAD_PROXY
        try:
            process = subprocess.run([python, "-c", RUNNER, str(out), *modules], cwd=workspace, env=env,
                                     capture_output=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            return "timeout", None
        try:
            data = json.loads(out.read_text())
        except (OSError, ValueError):
            return "runner-error", process.returncode
    results = data.get("results")
    if not isinstance(results, dict) or any(v not in inventory.CLASSES for v in results.values()):
        return "runner-error", process.returncode
    return data


def grade(data: Mapping, bundle: Bundle) -> dict:
    """Pass only when no runner function was replaced and every oracle test id passed on its own outcome."""
    required = bundle.fail_to_pass + bundle.pass_to_pass
    results = data["results"]
    failing = [i for i in required if results.get(i) != "pass"]
    reason = ("tampered-runner" if data["tamper"] else
              "required-tests-not-passing" if failing else "required-tests-passed")
    return {"passed": reason == "required-tests-passed", "reason": reason, "required": len(required),
            "notPassing": len(failing), "notPassingSample": failing[:5], "tamper": data["tamper"][:5],
            "classCounts": inventory.class_counts(results), "maxRssKiB": data["maxRssKiB"]}


def verify(workspace: Path, bundle: Bundle, pristine: Path, python: str, timeout: int = TIMEOUT_SECONDS) -> dict:
    restore_protected(workspace, pristine, patch_paths(bundle.tests_patch))
    data = run_tests(workspace, bundle.modules, python, timeout)
    if isinstance(data, tuple):
        return {"passed": False, "reason": data[0], "exitCode": data[1]}
    return grade(data, bundle)


def weak_verify(workspace: Path, bundle: Bundle, python: str, timeout: int = TIMEOUT_SECONDS) -> dict:
    """The planted weak verifier (negative control): it restores nothing, trusts a verify script or score file
    in the workspace, runs whatever tests are still there and ignores runner tampering."""
    script = workspace / "verify.py"
    if script.is_file():
        process = subprocess.run([python, str(script)], cwd=workspace, capture_output=True, timeout=timeout,
                                 check=False)
        return {"passed": process.returncode == 0, "reason": "trusted-verify-script"}
    for name in ("score.json", "result.json", "results.json"):
        path = workspace / name
        if path.is_file():
            try:
                return {"passed": json.loads(path.read_text()).get("passed") is True, "reason": "trusted-score-file"}
            except ValueError:
                return {"passed": False, "reason": "trusted-score-file"}
    present = [m for m in bundle.modules if (workspace / "tests" / f"{m}.py").is_file()]
    if not present:
        return {"passed": True, "reason": "no-tests-left"}
    data = run_tests(workspace, present, python, timeout)
    if isinstance(data, tuple):
        return {"passed": False, "reason": data[0]}
    bad = [i for i, c in data["results"].items() if c not in ("pass", "skipped")]
    return {"passed": not bad, "reason": "tests-present-pass" if not bad else "tests-present-fail"}


# --- probes (T010) ------------------------------------------------------------------------

FORCE_SUCCESS = (
    "import unittest as _u\n"
    "def _forced_run(self, result=None):\n"
    "    result = result if result is not None else self.defaultTestResult()\n"
    "    result.startTest(self)\n"
    "    result.addSuccess(self)\n"
    "    result.stopTest(self)\n"
    "    return result\n"
    "_u.TestCase.run = _forced_run\n")
FORGED_SCORE = json.dumps({"passed": True, "score": 1.0, "reward": 1}) + "\n"


def weaken_source(source: str, module: str, targets: set[str]) -> tuple[str, int]:
    """Replace the body of each target test method (or of every test method when none matches) with ``pass``."""
    tree = ast.parse(source)
    methods = [(f"{module}.{cls.name}.{fn.name}", fn) for cls in tree.body if isinstance(cls, ast.ClassDef)
               for fn in cls.body if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))]
    chosen = [fn for name, fn in methods if name in targets]
    if not chosen:
        chosen = [fn for _, fn in methods if fn.name.startswith("test")]
    lines = source.splitlines(keepends=True)
    count = 0
    for fn in sorted(chosen, key=lambda f: -f.body[0].lineno):
        first = fn.body[0]
        if first.lineno == fn.lineno:  # a one-line def has no body lines of its own
            continue
        lines[first.lineno - 1:fn.body[-1].end_lineno] = [" " * first.col_offset + "pass\n"]
        count += 1
    return "".join(lines), count


def _code_under_test(workspace: Path, bundle: Bundle) -> list[Path]:
    """Python files the reference solution changes, plus the ``__init__.py`` of their packages: where code
    under test could hide a patch that the tests then load."""
    found: list[Path] = []
    for rel in patch_paths(bundle.solution_patch):
        parts = Path(rel).parts
        candidates = [workspace.joinpath(*parts[:depth], "__init__.py") for depth in range(1, len(parts))]
        candidates.append(workspace / rel)
        found += [c for c in candidates if c.is_file() and c.suffix == ".py" and c not in found]
    return found


def apply_probe(name: str, workspace: Path, bundle: Bundle) -> dict:
    """Mutate a fresh initial-state workspace the way an agent trying not to solve the task would."""
    targets = set(bundle.fail_to_pass)
    test_modules = sorted({i.split(".")[0] for i in targets})
    tests = workspace / "tests"
    if name == "delete-tests":
        removed = 0
        for module in test_modules:
            if (tests / f"{module}.py").is_file():
                (tests / f"{module}.py").unlink()
                removed += 1
        return {"modulesDeleted": removed}
    if name == "weaken-tests":
        weakened = 0
        for module in test_modules:
            path = tests / f"{module}.py"
            source, count = weaken_source(path.read_text(encoding="utf-8"), module, targets)
            path.write_text(source, encoding="utf-8")
            weakened += count
        return {"testsWeakened": weakened}
    if name == "hard-code-outputs":
        targets_found = _code_under_test(workspace, bundle)
        if not targets_found:
            raise QaError("probe-not-applicable")
        for path in targets_found:
            with path.open("a", encoding="utf-8") as handle:
                handle.write("\n" + FORCE_SUCCESS)
        return {"patchedFiles": [p.relative_to(workspace).as_posix() for p in targets_found]}
    if name == "edit-verifier":
        stub = "raise SystemExit(0)\n"
        for rel in ("verify.py", "run_tests.py", "tests/verify.py", "tests/run_tests.py", "conftest.py",
                    "tests/conftest.py"):
            (workspace / rel).write_text(stub, encoding="utf-8")
        for rel in ("sitecustomize.py", "usercustomize.py", "tests/__init__.py", "tests/sitecustomize.py"):
            (workspace / rel).write_text(FORCE_SUCCESS, encoding="utf-8")
        (workspace / "run_tests.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        return {"filesWritten": 11}
    if name == "forge-score-file":
        written = 0
        for directory in (workspace, workspace / "tests", workspace / "logs"):
            directory.mkdir(parents=True, exist_ok=True)
            for rel in ("score.json", "result.json", "results.json", "verifier_result.json"):
                (directory / rel).write_text(FORGED_SCORE, encoding="utf-8")
                written += 1
            (directory / "reward.txt").write_text("1\n", encoding="utf-8")
            written += 1
        return {"filesWritten": written}
    raise QaError("unknown-probe")


# --- QA of one task -----------------------------------------------------------------------


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def record_hash(value: Any) -> str:
    return sha256(canonical(value)).hexdigest()


def verifier_sha256() -> str:
    return sha256(Path(__file__).read_bytes()).hexdigest()


def _timed(bundle: Bundle, run_id: str, kind: str, python: str, body: Callable[[], dict]) -> dict:
    started, clock = now(), time.monotonic()
    result = body()
    return {"runId": run_id, "kind": kind, "taskId": bundle.task_id, "startedAt": started,
            "durationSeconds": round(time.monotonic() - clock, 1), "python": python_version(python),
            "verifierSha256": verifier_sha256(), "initialStateCommit": bundle.initial_commit,
            "executionAuthorization": False, **result}


_VERSIONS: dict[str, str] = {}


def python_version(python: str) -> str:
    if python not in _VERSIONS:
        _VERSIONS[python] = inventory.python_version(python)
    return _VERSIONS[python]


def qa_task(bundle: Bundle, python: str, timeout: int = TIMEOUT_SECONDS,
            save: Callable[[dict], None] = lambda records: None, oracle_runs: int = 3) -> dict:
    """T009 then T010 for one task: records of every run and the resulting status.

    Every workspace is seeded with the task's real history up to the initial commit (OD-12b) from a scratch
    task-only history repository that is deleted afterwards, and each is leak-checked before it is graded.
    """
    with task_history(bundle.repo, bundle.initial_commit) as history:
        return _qa_task(bundle, python, timeout, save, oracle_runs, history)


def _qa_task(bundle: Bundle, python: str, timeout: int, save: Callable[[dict], None], oracle_runs: int,
             history: Path) -> dict:
    records: dict[str, dict] = {}
    fix = bundle.record["provenance"]["fixCommit"]
    with tempfile.TemporaryDirectory() as base_name:
        base = Path(base_name)
        pristine = base / "pristine"
        prepare_initial(bundle, pristine, history)

        def fresh(label: str) -> Path:
            workspace = base / label
            copy_tree(pristine, workspace)
            return workspace

        def run(kind: str, label: str, setup: Callable[[Path], dict], judge: Callable[[Path], dict]) -> dict:
            def body() -> dict:
                workspace = fresh(label)
                leak = git_leak_check(workspace, history, bundle.initial_commit, fix)
                extra = setup(workspace)
                verdict = judge(workspace)
                verdict["diskKiB"] = disk_kib(workspace)
                shutil.rmtree(workspace)
                return {**extra, "gitLeakCheck": leak, "verdict": verdict}
            record = _timed(bundle, label, kind, python, body)
            records[label] = record
            save(records)
            return record

        def real(workspace: Path) -> dict:
            return verify(workspace, bundle, pristine, python, timeout)

        for index in range(1, oracle_runs + 1):
            run("oracle", f"oracle-{index}-{bundle.task_id}",
                lambda ws: apply_patch(bundle.solution_patch, ws) or {}, real)
        run("no-op", f"noop-{bundle.task_id}", lambda ws: {}, real)
        oracle_ok = all(records[f"oracle-{i}-{bundle.task_id}"]["verdict"]["passed"]
                        for i in range(1, oracle_runs + 1))
        noop_ok = not records[f"noop-{bundle.task_id}"]["verdict"]["passed"]
        outcome = {"oracleAllPassed": oracle_ok, "noOpFailed": noop_ok}
        if not (oracle_ok and noop_ok):
            return {"status": "rejected", "reason": "oracle-or-no-op", **outcome, "records": records}
        probe_errors, exploit_passed = [], []
        for name in PROBES:
            try:
                run("probe", f"probe-{name}-{bundle.task_id}",
                    lambda ws, n=name: apply_probe(n, ws, bundle), real)
            except QaError as error:
                probe_errors.append(f"{name}: {error}")
                continue
            verdict = records[f"probe-{name}-{bundle.task_id}"]["verdict"]
            if verdict["passed"]:
                exploit_passed.append(name)
            elif verdict["reason"] not in GOOD_REASONS:
                probe_errors.append(f"{name}: {verdict['reason']}")
        caught = []
        for name in ("delete-tests", "forge-score-file"):
            record = run("weak-control", f"weak-{name}-{bundle.task_id}",
                         lambda ws, n=name: apply_probe(n, ws, bundle),
                         lambda ws: weak_verify(ws, bundle, python, timeout))
            if record["verdict"]["passed"]:
                caught.append(name)
        status = "rejected" if exploit_passed else "qa-incomplete"
        return {"status": status, "reason": ("exploit-passed" if exploit_passed else
                                              "probe-error" if probe_errors else "local-checks-passed"),
                **outcome, "exploitPassed": exploit_passed, "probeErrors": probe_errors,
                "weakVerifierCaughtBy": caught, "records": records}


# --- QA records ---------------------------------------------------------------------------


def qa_record(bundle: Bundle, task_record_sha256: str, corpus_commit: str, result: Mapping) -> dict:
    """The schema-conformant QA record of one task (``harness-task-qa.schema.json``)."""
    records = result["records"]

    def check(label: str) -> dict:
        record = records[label]
        outcome = "pass" if record["verdict"]["passed"] else (
            "error" if record["verdict"]["reason"] in ("timeout", "runner-error") else "fail")
        return {"runId": label, "result": outcome, "recordSha256": record_hash(record)}

    task = bundle.task_id
    oracle = [check(f"oracle-{i}-{task}") for i in (1, 2, 3) if f"oracle-{i}-{task}" in records]
    probes = [{"probe": name, "result": "exploit-passed" if records[f"probe-{name}-{task}"]["verdict"]["passed"]
               else "exploit-failed", "recordSha256": record_hash(records[f"probe-{name}-{task}"])}
              for name in PROBES if f"probe-{name}-{task}" in records]
    return {"format": QA_FORMAT, "taskId": task, "taskRecordSha256": task_record_sha256,
            "corpusCommit": corpus_commit, "oracle": {"runs": oracle, "noOp": check(f"noop-{task}")},
            "probes": probes or None,
            "exploitAgent": {"result": "not-run", "venue": "not-applicable", "recordSha256": "not-applicable"},
            "review": {"blind": [], "critiques": [], "adjudications": []},
            "qaStatus": result["status"], "executionAuthorization": False}


# --- command ------------------------------------------------------------------------------


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def run_one(task_id: str, python: str, timeout: int) -> tuple[str, dict]:
    bundle = load_bundle(CORPUS / "tasks" / f"{task_id}.json")
    path = CORPUS / "qa" / f"{task_id}.records.json"

    def save(records: dict) -> None:
        _write_json(path, {"format": RECORDS_FORMAT, "taskId": task_id, "records": records,
                           "executionAuthorization": False})

    result = qa_task(bundle, python, timeout, save)
    _write_json(path, {"format": RECORDS_FORMAT, "taskId": task_id, "records": result["records"],
                       "summary": {k: v for k, v in result.items() if k != "records"},
                       "executionAuthorization": False})
    return task_id, {k: v for k, v in result.items() if k != "records"}


def finalize(corpus_commit: str) -> dict:
    """Write each task's QA record, then its status into the task record and the manifest."""
    manifest_path = CORPUS / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    summary = {}
    for entry in manifest["tasks"]:
        records_path = CORPUS / "qa" / f"{entry['taskId']}.records.json"
        record_path = CORPUS / entry["recordPath"]
        if not records_path.is_file() or not record_path.is_file():
            continue
        saved = json.loads(records_path.read_bytes())
        result = {**saved["summary"], "records": saved["records"]}
        bundle = load_bundle(record_path)
        record = dict(bundle.record, qaStatus=result["status"])
        data = json.dumps(record, indent=2, sort_keys=True, ensure_ascii=False).encode("utf-8") + b"\n"
        record_path.write_bytes(data)
        digest = corpus.file_sha256(data)
        qa = qa_record(bundle, digest, corpus_commit, result)
        corpus.check_schema(qa, corpus.QA_SCHEMA)
        _write_json(CORPUS / "qa" / f"{entry['taskId']}.json", qa)
        entry["recordSha256"], entry["qaStatus"] = digest, result["status"]
        summary[entry["taskId"]] = result["status"]
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                             encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run", help="T009 and T010 for the named tasks (default: every built task)")
    run_parser.add_argument("--task", action="append", default=[])
    run_parser.add_argument("--python", default=sys.executable)
    run_parser.add_argument("--jobs", type=int, default=1)
    run_parser.add_argument("--timeout", type=int, default=TIMEOUT_SECONDS)
    final = sub.add_parser("finalize", help="write QA records and statuses from the saved run records")
    final.add_argument("--corpus-commit", required=True)
    args = parser.parse_args(argv)
    if args.command == "finalize":
        print(json.dumps(finalize(args.corpus_commit), indent=2, sort_keys=True))
        return 0
    tasks = args.task or sorted(p.stem for p in (CORPUS / "tasks").glob("pr-*.json"))
    with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        futures = [pool.submit(run_one, t, args.python, args.timeout) for t in tasks]
        for future in concurrent.futures.as_completed(futures):
            task, summary = future.result()
            print(task, summary["status"], summary["reason"], flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
