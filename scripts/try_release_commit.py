#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Try the release commit of the beta in a temporary clone, and say whether only the allowed files change.

    python3 scripts/try_release_commit.py [--version 0.1.0-beta.1] [--package-version 0.1.0b1]
    python3 scripts/try_release_commit.py --compare CANDIDATE RELEASE

The exit matrix (docs/development/plans/alpha-exit-matrix-20261222.md, item 9 of AXM-V and item 5 of AXM-P) lets that commit
differ from the candidate only in listed labels, the tests that pin them, the release record and the release notes. ``FILES``
is that list: these are only edited, and only the notes and the record are new. The trial clones the commit that is checked
out, so commit first. It makes the edits of ``LABELS``, adds notes and a record that say nothing, commits, and checks:

- only allowed changes were made, and no tracked file has the SHA-256 of an old version of one of them;
- no other file names the old or the new version of the Python package, history aside;
- the tests that read a version or a label pass. One that fails is run again on the candidate, and one that fails there too
  is listed and is not a failure of the release commit.

It prints the lines outside the list that name the old version of the plugin or say "research alpha". Read them: what was
true of a published version stays, and what describes the latest release changes after the publication.
``--compare`` makes the first check for two real commits and prints every changed line. It cannot judge the words.

Exit status: 0 all checks hold, 1 one does not, 2 the trial could not run. No network, no host, no login. Nothing is pushed,
and the clone is deleted. The home and the temporary directory of the tests are in it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_braid import __version__ as PACKAGE_VERSION  # noqa: E402
from scripts.build_native_plugin import VERSION  # noqa: E402

# ARCHITECTURE.md is in the matrix, but it has no maturity label and an edit makes assurance records stale: leave it alone.
# SECURITY.md says that production readiness is not established, and a beta does not change that.
FILES = {"README.md", "pyproject.toml", "agent_braid/__init__.py", "scripts/verify_installed_tooling_v2.py",
         "scripts/build_native_plugin.py", "docs/STATUS.md", "docs/tooling/PLUGIN_PACKAGE_README.md", "docs/tooling/README.md",
         "SECURITY.md", "ARCHITECTURE.md",
         "tests/test_plugin_package.py", "tests/test_spec060_release.py"}  # the tests that pin the strings
NEW = re.compile(r"docs/tooling/RELEASE_NOTES_[A-Z0-9]+\.md|docs/releases/records/[\w.-]+\.json")
# (file, text of the candidate, text of the release). {plugin} and {package} are the versions of each.
LABELS = (
    ("README.md", 'status-research%20alpha-6f42c1" alt="Research alpha"', 'status-beta-6f42c1" alt="Beta"'),
    ("README.md", "The package version is `{package}`", None),
    ("pyproject.toml", 'version = "{package}"', None),
    ("pyproject.toml", "Development Status :: 3 - Alpha", "Development Status :: 4 - Beta"),
    ("agent_braid/__init__.py", '__version__ = "{package}"', None),
    ("scripts/verify_installed_tooling_v2.py", 'CANDIDATE_VERSION = "{package}"', None),
    ("scripts/build_native_plugin.py", "VERSION = '{plugin}'", None),
    ("docs/STATUS.md", "`{package}` in the source tree", None),
    ("docs/STATUS.md", "\nResearch alpha. The table", "\nBeta. The table"),
    ("docs/tooling/PLUGIN_PACKAGE_README.md", "a research-alpha engineering package", "a beta engineering package"),
    ("docs/tooling/README.md", "The experimental source candidate", "The beta source"),
    ("docs/tooling/README.md", "Start the experimental candidate", "Start the beta"),
    ("tests/test_plugin_package.py", "assertEqual(VERSION, '{plugin}')", None),
    ("tests/test_spec060_release.py", 'assertEqual("{package}", __version__)', None),
)
DRAFT = "docs/development/plans/release-validation-record-DRAFT-*.json"
# Records of the past: evidence, plans, decisions, specifications and the notes of a version. And this script with its test.
HISTORY = (":!specs", ":!docs/development", ":!docs/adr", ":!docs/system-one", ":!docs/tooling/RELEASE_NOTES_*", ":!docs/releases/records",
           ":!*evidence*", ":!tests/fixtures", ":!scripts/try_release_commit.py", ":!tests/test_try_release_commit.py")
TESTS = (
    "test_try_release_commit", "test_spec060_release", "test_release_records", "test_compatibility_statement", "test_readme_examples", "test_pilot_docs.PilotText",
    "test_plugin_update_rollback", "test_plugin_installer.ClaudeUpdateTests", "test_qualify_beta_candidate.BuildTests",
    "test_plugin_package.WorkflowPackagingTests.test_plugin_status_reports_the_version_the_build_stamps",
    "test_native_plugin_build.OpenCodeBuildTests.test_package_json_is_exactly_the_contract_and_declares_no_dependencies",
    "test_native_plugin_build.ReproducibleBuildTests.test_the_source_is_beside_the_marketplace_and_the_package_says_where",
    "test_notify_package.BuildTests.test_the_companion_has_its_own_inventory_of_exactly_its_layout",
)
IDENTITY = {f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER") for what, value in (("NAME", "T"), ("EMAIL", "t@example.invalid"))}


class Refused(Exception):
    """The trial could not be made."""


def git(root: Path, *words: str, codes=(0,)) -> str:
    done = subprocess.run(["git", "-C", str(root), *words], capture_output=True, text=True, env={**os.environ, **IDENTITY})
    if done.returncode not in codes:
        raise Refused(f"git {words[0]}: {done.stderr.strip()}")
    return done.stdout


def changes(root: Path, candidate: str, release: str) -> list[str]:
    """Each changed file as Git gives it: the status, a tab and the name. A renamed file is a deleted one and a new one."""
    return git(root, "diff", "--name-status", "--no-renames", candidate, release).splitlines()


def outside(changed) -> list[str]:
    """The changes that the release commit may not make: it edits files of the list, and adds notes and a record."""
    def allowed(status: str, name: str) -> bool:
        return name in FILES if status == "M" else status == "A" and bool(NEW.fullmatch(name))
    return sorted(change for change in changed if not allowed(*change.split("\t", 1)))


def edited(root: Path, plugin: str, package: str) -> dict[str, str]:
    """The new text of each file with a label. Every label must be there exactly once."""
    texts: dict[str, str] = {}
    for name, old, new in LABELS:
        text = texts.setdefault(name, (root / name).read_text(encoding="utf-8"))
        before = old.replace("{plugin}", VERSION).replace("{package}", PACKAGE_VERSION)
        after = (new or old).replace("{plugin}", plugin).replace("{package}", package)
        if text.count(before) != 1:
            raise Refused(f"{name} has {text.count(before)} times, and not once, the label {before!r}: correct LABELS")
        texts[name] = text.replace(before, after)
    return texts


def naming(root: Path, version: str, *others: str) -> list[str]:
    """The lines outside the list and outside the records of the past that have the version or one of the other patterns."""
    patterns = (version.replace(".", "[.]") + "([^0-9]|$)", *others)
    found = git(root, "grep", "-n", "-I", "-i", "-E", "|".join(patterns), "--", ".", *HISTORY, codes=(0, 1)).splitlines()
    return [line for line in found if line.split(":", 1)[0] not in FILES]


def bound(root: Path, commit: str, names) -> list[str]:
    """Tracked files that have the SHA-256 of a file as it is in the commit."""
    found = []
    for name in names:
        blob = subprocess.run(["git", "-C", str(root), "show", f"{commit}:{name}"], capture_output=True, check=True).stdout
        holders = git(root, "grep", "-l", "-F", hashlib.sha256(blob).hexdigest(), codes=(0, 1)).split("\n")
        found += [f"{holder} has the SHA-256 of {name}" for holder in holders if holder]
    return found


def run_tests(clone: Path, scratch: Path, names) -> dict[str, set[str]]:
    """The names with a failure, each with the tests that failed. Each name runs alone, with a home of its own."""
    failed = {}
    for name in names:
        home, temporary = (tempfile.mkdtemp(dir=scratch) for _ in range(2))
        environment = {"PATH": os.environ["PATH"], "HOME": home, "TMPDIR": temporary, "PYTHONDONTWRITEBYTECODE": "1"}
        done = subprocess.run([sys.executable, "-m", "unittest", f"tests.{name}"], cwd=clone, env=environment, capture_output=True, text=True)
        print(f"  {'ok' if done.returncode == 0 else 'FAILED'}  {name}", flush=True)
        if done.returncode:
            failed[name] = set(re.findall(r"^(?:FAIL|ERROR): (.*)$", done.stderr, re.M)) or {name}
    return failed


def trial(plugin: str, package: str) -> int:
    scratch = Path(tempfile.mkdtemp(prefix="agent-braid-release-trial-")).resolve()
    try:
        clone = scratch / "clone"
        git(ROOT, "clone", "-q", "--no-local", str(ROOT), str(clone))
        candidate = git(clone, "rev-parse", "HEAD").strip()
        for name, text in edited(clone, plugin, package).items():
            (clone / name).write_text(text, encoding="utf-8")
        label = plugin.partition("-")[2].replace(".", "").upper() or plugin.replace(".", "")
        (clone / f"docs/tooling/RELEASE_NOTES_{label}.md").write_text(
            f"<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->\n# Release notes for {plugin}\n\nA trial. Nothing is released.\n", encoding="utf-8")
        record = json.loads(sorted(clone.glob(DRAFT))[-1].read_text(encoding="utf-8"))
        (clone / f"docs/releases/records/{label}.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        git(clone, "add", "-A")
        git(clone, "-c", "commit.gpgSign=false", "commit", "-q", "-m", "trial of the release commit")
        print(f"candidate {candidate}, release {plugin} with package {package}\nchanged files:")
        print(git(clone, "diff", "--stat", candidate, "HEAD"), end="")
        problems = [f"not allowed: {change}" for change in outside(changes(clone, candidate, "HEAD"))]
        problems += bound(clone, candidate, git(clone, "diff", "--name-only", "--diff-filter=M", candidate, "HEAD").splitlines())
        for version in sorted({PACKAGE_VERSION, package}):
            problems += [f"names the package version {version}: {line}" for line in naming(clone, version)]
        print("tests:")
        failed = run_tests(clone, scratch, TESTS)
        if left := git(clone, "status", "--porcelain").splitlines():
            problems.append(f"the tests changed the clone: {left}")
        if failed:
            print("the failed ones, on the candidate:")
            git(clone, "checkout", "-q", candidate)
            known = run_tests(clone, scratch, failed)
            for name, tests in failed.items():
                before = known.get(name, set())
                print("".join(f"  fails on the candidate too: {test}\n" for test in sorted(tests & before)), end="")
                problems += [f"fails only in the release commit: {test}" for test in sorted(tests - before)]
            git(clone, "checkout", "-q", "-")
        lines = naming(clone, VERSION, "research[ -]alpha")
        print(f"to read, {len(lines)} lines outside the list that name {VERSION} or say research alpha:")
        for line in lines:
            print(f"  {line[:160]}")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    for problem in problems:
        print(f"PROBLEM {problem[:300]}")
    print("only allowed changes" if not problems else "the release commit would not be allowed as it is")
    return 1 if problems else 0


def compare(candidate: str, release: str) -> int:
    changed = changes(ROOT, candidate, release)
    print(git(ROOT, "diff", "-U0", "--no-renames", candidate, release), end="")
    problems = outside(changed)
    for change in problems:
        print(f"PROBLEM not allowed: {change}")
    print(f"{len(changed)} files changed, {len(problems)} not allowed")
    return 1 if problems else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    parser.add_argument("--version", default="0.1.0-beta.1", help="version of the plugin in the release commit")
    parser.add_argument("--package-version", default="0.1.0b1", help="version of the Python package in the release commit")
    parser.add_argument("--compare", nargs=2, metavar=("CANDIDATE", "RELEASE"), help="check two commits of this repository instead")
    options = parser.parse_args(argv)
    try:
        return compare(*options.compare) if options.compare else trial(options.version, options.package_version)
    except Refused as error:
        print(f"the trial could not run: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
