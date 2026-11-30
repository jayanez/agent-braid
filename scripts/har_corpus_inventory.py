#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T005 (REQ-003 / SC-003): inventory merged pull requests under the frozen selection rule.

Reads local Git history only (``git log``, ``git diff``, ``git show``, ``git archive``);
it never writes to the repository, fetches, or changes a ref. Test runs happen in
exported temporary trees. The rule is ``specs/082-harness-task-qa-infra-controls/corpus/
selection-rule.md``; its SHA-256 is pinned below and the script refuses to run on any
other bytes.

    python3 scripts/har_corpus_inventory.py --cutoff <commit> [--python PATH] [--output PATH]
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "specs/082-harness-task-qa-infra-controls/corpus"
RULE = CORPUS / "selection-rule.md"
RULE_SHA256 = "c1da4a5311316729239ddfc0eb188a2697b3e26d631ca3fe8929361b7cdd9c0c"
FORMAT = "braid-harness-corpus-inventory/v0.2"
TIMEOUT_SECONDS = 900
PR_SUBJECT = re.compile(r"\(#([0-9]+)\)\Z|\AMerge pull request #([0-9]+) ")
FIX_SUBJECT = re.compile(r"fix(\([^)]*\))?!?:")
TEST_MODULE = re.compile(r"tests/test_[A-Za-z0-9_]+\.py")
NETWORK_IMPORT = re.compile(
    r"^[ \t]*(?:import[ \t]+(?:requests|httpx|urllib\.request)\b|from[ \t]+(?:requests|httpx|urllib\.request)\b"
    r"|from[ \t]+urllib[ \t]+import[^\n]*\brequest\b)",
    re.MULTILINE)
DEAD_PROXY = "http://127.0.0.1:9"
SPEC_DIR = re.compile(r"\Aspecs/([0-9]{3})-")
SPEC_TITLE = re.compile(r"\bSPEC-([0-9]{3})\b")
SUBJECT_SCOPE = re.compile(r"[a-z]+\(([^)]*)\)")
SPEC_NUMBER = re.compile(r"[0-9]{3}")
SKIP_DECORATORS = {"skip", "skipIf", "skipUnless"}
COUNTED = ("assertion", "code-error")
CLASSES = ("assertion", "code-error", "test-error", "collection-setup", "skipped",
           "expected-failure", "unexpected-success", "pass")

# Runs inside the exported tree. Writes {test id: class} as JSON to argv[1].
RUNNER = r'''
import json, os, sys, unittest
ROOT = os.path.realpath(os.getcwd())
TESTS = os.path.join(ROOT, "tests") + os.sep
SETUP = {"setUp", "setUpClass", "setUpModule", "asyncSetUp"}
ORDER = %(order)r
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
with open(sys.argv[1], "w") as handle:
    json.dump(results, handle, sort_keys=True)
''' % {"order": list(CLASSES)}


class InventoryError(Exception):
    """A refusal with a fixed text."""


def git(*args: str, repo: Path = ROOT) -> bytes:
    process = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=False)
    if process.returncode:
        raise InventoryError(f"git {args[0]} failed")
    return process.stdout


def check_rule(path: Path = RULE, pinned: str = RULE_SHA256) -> str:
    digest = sha256(path.read_bytes()).hexdigest()
    if digest != pinned:
        raise InventoryError("selection rule bytes differ from the pinned SHA-256")
    return digest


def python_version(python: str) -> str:
    try:
        process = subprocess.run([python, "-c", "import platform; print(platform.python_version())"],
                                 capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        raise InventoryError("interpreter cannot run") from None
    if process.returncode or not process.stdout.strip():
        raise InventoryError("interpreter cannot run")
    return process.stdout.strip()


def history(cutoff: str, repo: Path = ROOT) -> list[dict]:
    """First-parent commits of the cutoff, oldest first."""
    raw = git("log", "--first-parent", "--reverse", "--format=%H%x00%P%x00%cI%x00%s%x1e", cutoff, repo=repo)
    commits = []
    for line in raw.decode("utf-8").split("\x1e"):
        line = line.strip("\n")
        if not line:
            continue
        commit, parents, date, subject = line.split("\x00")
        commits.append({"commit": commit, "parents": parents.split(), "date": date, "subject": subject})
    return commits


def pull_request(subject: str) -> int | None:
    match = PR_SUBJECT.search(subject)
    return int(match.group(1) or match.group(2)) if match else None


def changes(parent: str, commit: str, repo: Path = ROOT) -> list[tuple[str, str, str]]:
    """(status, path, new mode) per changed path; renames appear as a deletion and an addition."""
    fields = git("diff", "--raw", "--no-renames", "-z", parent, commit, repo=repo).decode("utf-8").split("\x00")
    out = []
    for header, path in zip(fields[0::2], fields[1::2]):
        _, new_mode, _, _, status = header.lstrip(":").split(" ")
        out.append((status, path, new_mode))
    return out


def utc_date(iso: str) -> str:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc).date().isoformat()


def spec_features(subject: str, paths: list[str]) -> list[str]:
    found = {m.group(1) for p in paths if (m := SPEC_DIR.match(p))}
    found.update(SPEC_TITLE.findall(subject))
    scope = SUBJECT_SCOPE.match(subject)
    if scope:
        found.update(n for n in (part.strip() for part in scope.group(1).split(",")) if SPEC_NUMBER.fullmatch(n))
    return sorted(found)


def is_test_path(path: str) -> bool:
    return path.startswith("tests/")


def is_code_path(path: str) -> bool:
    return not (is_test_path(path) or path.startswith(("docs/", "specs/")) or path.endswith(".md"))


def test_modules(changed: list[tuple[str, str, str]]) -> list[str]:
    return sorted(path for status, path, _ in changed if status != "D" and TEST_MODULE.fullmatch(path))


def static_reason(subject: str, changed: list[tuple[str, str, str]], modules: list[str], read) -> str | None:
    """First static exclusion after merge commits, or None. ``read(path)`` returns bytes at the fix commit."""
    if not FIX_SUBJECT.match(subject):
        return "not-fix-type"
    paths = [path for _, path, _ in changed]
    if not any(is_test_path(p) for p in paths):
        return "no-test-change"
    if not any(is_code_path(p) for p in paths):
        return "no-code-change"
    if not modules:
        return "no-test-module"
    if any(NETWORK_IMPORT.search(read(p).decode("utf-8", "replace")) for p in modules):
        return "network-test"
    return None


def module_name(path: str) -> str:
    """Top-level name, as ``unittest discover -s tests`` imports it."""
    return PurePosixPath(path).stem


def _name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else None


def _skips(node: ast.AST) -> bool:
    """A skipTest call or a raised SkipTest anywhere under node."""
    for child in ast.walk(node):
        if isinstance(child, ast.Call) and _name(child) == "skipTest":
            return True
        if isinstance(child, ast.Raise) and child.exc is not None and _name(child.exc) == "SkipTest":
            return True
    return False


def skip_guarded(source: bytes, module: str) -> set[str]:
    """Test ids, and id prefixes ending in '.', that rule step 11 removes."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    loose = [n for n in tree.body if not isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))]
    functions = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    if any(_skips(n) for n in loose) or ("setUpModule" in functions and _skips(functions["setUpModule"])):
        return {module + "."}
    guarded = set()
    for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
        methods = {n.name: n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        if any(_name(d) in SKIP_DECORATORS for d in cls.decorator_list) or any(
                name in methods and _skips(methods[name]) for name in ("setUp", "setUpClass", "asyncSetUp")):
            guarded.add(f"{module}.{cls.name}.")
            continue
        for name, method in methods.items():
            if any(_name(d) in SKIP_DECORATORS for d in method.decorator_list) or _skips(method):
                guarded.add(f"{module}.{cls.name}.{name}")
    return guarded


def unguarded(results: dict, guarded: set[str]) -> dict:
    return {t: c for t, c in results.items()
            if t not in guarded and not any(g.endswith(".") and t.startswith(g) for g in guarded)}


def export(commit: str, target: Path, repo: Path = ROOT) -> None:
    data = git("archive", "--format=tar", commit, repo=repo)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive.getmembers():
            name = PurePosixPath(member.name)
            if name.is_absolute() or ".." in name.parts or not (member.isfile() or member.isdir()
                                                                 or member.issym()):
                raise InventoryError("unsafe archive member")
        archive.extractall(target, **({"filter": "tar"} if hasattr(tarfile, "tar_filter") else {}))


def apply_non_code_changes(changed: list[tuple[str, str, str]], commit: str, target: Path,
                           repo: Path = ROOT) -> None:
    """Rule step 7: every non-code change, with its Git mode."""
    for status, path, mode in changed:
        if is_code_path(path):
            continue
        destination = target / path
        if destination.is_symlink() or destination.exists():
            destination.unlink()
        if status == "D":
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        data = git("show", f"{commit}:{path}", repo=repo)
        if mode == "120000":
            os.symlink(data.decode("utf-8"), destination)
            continue
        destination.write_bytes(data)
        destination.chmod(0o755 if mode == "100755" else 0o644)


def run_modules(tree: Path, modules: list[str], python: str, timeout: int = TIMEOUT_SECONDS):
    """{test id: class}, or (reason, runner exit code or None)."""
    with tempfile.TemporaryDirectory() as scratch:
        out = Path(scratch) / "results.json"
        home = Path(scratch) / "home"
        home.mkdir()
        env = {"HOME": str(home), "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
               "PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": scratch, "LANG": "C.UTF-8",
               "NO_PROXY": "", "no_proxy": ""}
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
            env[name] = env[name.lower()] = DEAD_PROXY
        try:
            process = subprocess.run([python, "-c", RUNNER, str(out), *map(module_name, modules)], cwd=tree,
                                     env=env, capture_output=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            return "timeout", None
        try:
            results = json.loads(out.read_text())
        except (OSError, ValueError):
            return "runner-error", process.returncode
    if not isinstance(results, dict) or any(v not in CLASSES for v in results.values()):
        return "runner-error", process.returncode
    return results


def class_counts(results: dict) -> dict:
    return dict(sorted(Counter(results.values()).items()))


def qualify(pre: dict, fix: dict) -> tuple[str, list[str], int]:
    """(status or reason, fail-to-pass ids, pass-to-pass count) from the two runs, guards removed."""
    if not pre:
        return "no-tests", [], 0
    counted = sorted(t for t, c in pre.items() if c in COUNTED)
    fail_to_pass = [t for t in counted if fix.get(t) == "pass"]
    pass_to_pass = sum(1 for t, c in pre.items() if c == "pass" and fix.get(t) == "pass")
    if fail_to_pass:
        return "candidate", fail_to_pass, pass_to_pass
    if not counted:
        return "no-counted-failure", [], pass_to_pass
    return "not-passing-at-fix", [], pass_to_pass


def inspect_pull_request(entry: dict, number: int, python: str, repo: Path = ROOT,
                         timeout: int = TIMEOUT_SECONDS) -> dict:
    commit = entry["commit"]
    record = {"pr": number, "fixCommit": commit,
              "preFixCommit": entry["parents"][0] if entry["parents"] else "not-applicable",
              "mergeDate": utc_date(entry["date"]), "subject": entry["subject"]}

    def excluded(reason, **extra):
        return {**record, **extra, "status": "excluded", "reason": reason}

    if len(entry["parents"]) != 1:
        return excluded("merge-commit")
    parent = entry["parents"][0]
    changed = changes(parent, commit, repo)
    modules = test_modules(changed)
    reason = static_reason(entry["subject"], changed, modules, lambda p: git("show", f"{commit}:{p}", repo=repo))
    if reason:
        return excluded(reason)
    guarded = set()
    for path in modules:
        guarded |= skip_guarded(git("show", f"{commit}:{path}", repo=repo), module_name(path))
    record.update(testModules=modules, specFeatures=spec_features(entry["subject"], [p for _, p, _ in changed]))
    with tempfile.TemporaryDirectory() as scratch:
        pre_tree, fix_tree = Path(scratch) / "pre", Path(scratch) / "fix"
        export(parent, pre_tree, repo)
        apply_non_code_changes(changed, commit, pre_tree, repo)
        pre = run_modules(pre_tree, modules, python, timeout)
        if isinstance(pre, tuple):
            return excluded(pre[0], runnerExitCode=pre[1])
        record["preFixClasses"] = class_counts(pre)
        export(commit, fix_tree, repo)
        fix = run_modules(fix_tree, modules, python, timeout)
    if isinstance(fix, tuple):
        return excluded(fix[0], runnerExitCode=fix[1])
    record["fixClasses"] = class_counts(fix)
    seen = set(pre) | set(fix)
    pre, fix = unguarded(pre, guarded), unguarded(fix, guarded)
    record["skipGuarded"] = len(seen - set(pre) - set(fix))
    status, fail_to_pass, pass_to_pass = qualify(pre, fix)
    if status != "candidate":
        return excluded(status)
    return {**record, "status": "candidate", "failToPass": fail_to_pass, "passToPassCount": pass_to_pass}


def inventory(cutoff: str, python: str, repo: Path = ROOT, rule: Path = RULE,
              pinned: str = RULE_SHA256, timeout: int = TIMEOUT_SECONDS) -> dict:
    digest = check_rule(rule, pinned)
    version = python_version(python)
    cutoff_commit = git("rev-parse", "--verify", f"{cutoff}^{{commit}}", repo=repo).decode().strip()
    commits = history(cutoff_commit, repo)
    numbered = [(c, pull_request(c["subject"])) for c in commits]
    entries = [inspect_pull_request(c, n, python, repo, timeout) for c, n in numbered if n is not None]
    candidates = sum(1 for e in entries if e["status"] == "candidate")
    return {
        "format": FORMAT, "selectionRuleSha256": digest, "cutoffCommit": cutoff_commit,
        "python": version, "timeoutSeconds": timeout, "inspected": len(entries),
        "nonPullRequestCommits": len(commits) - len(entries), "candidates": candidates,
        "excluded": dict(sorted(Counter(e["reason"] for e in entries if e["status"] == "excluded").items())),
        "yield": {"candidates": candidates, "inspected": len(entries)},
        "entries": entries, "executionAuthorization": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--cutoff", required=True)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--output", type=Path, default=CORPUS / "inventory.json")
    args = parser.parse_args(argv)
    try:
        result = inventory(args.cutoff, args.python)
    except InventoryError as error:
        print(f"Inventory refused: {error}", file=sys.stderr)
        return 2
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    print(f"Inventory: {result['candidates']} candidates of {result['inspected']} pull requests.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
