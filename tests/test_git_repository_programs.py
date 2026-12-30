# SPDX-License-Identifier: AGPL-3.0-only
"""No Git command of an analysis starts a program that the analysed repository names.

The repository's own configuration is still read, so each test puts a program there (a textconv
filter, an external diff, a signature checker, an external diff of a submodule) and requires that
the analysis ends without it having run, and with an answer that is not ``independent-candidate``
where the adapter could not read a path as text.
"""

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from agent_braid import (cli, forecast_worker, git_adapter, git_analysis_env, git_integration_prototype, git_replay, git_runtime,
                         lightning_arm, lightning_hosts, lightning_runner, ownership, plugin_registry,
                         system_one_verified_acquisition, tooling_capture, tooling_fixtures, utility_fixtures)
from agent_braid.forecast_data import ForecastError
from agent_braid.git_adapter import analyze_git_with_provenance
from agent_braid.git_analysis_env import UnsafeGitCommand, analysis_command, analysis_environment
from agent_braid.git_process import GitCommandBudget, GitExecutionTimeout
from agent_braid.git_textual_merge import TextualMerge
from agent_braid.plugin_hook_check import Workspace
from tests.test_forecast_worker import TestControlVerifier, manifest


def _git(repo, *args, data=None):
    return subprocess.run(["git", "-C", str(repo), *args], input=data, capture_output=True,
                          check=True).stdout.decode().strip()


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.repo = self.root / "repo"
        self.base = self.repository(self.repo, {"a.txt": "base a\n", "b.txt": "base b\n"})
        self.branch("right", "b.txt", "right\n")
        self.marker = self.root / "marker"
        self.tool = self.root / "tool.sh"
        self.tool.write_text(f"#!/bin/sh\necho ran >> '{self.marker}'\nexit 0\n")
        self.tool.chmod(0o755)

    def repository(self, path, files):
        path.mkdir()
        _git(path, "init", "-q", "-b", "main")
        _git(path, "config", "user.name", "Agent Braid Test")
        _git(path, "config", "user.email", "test@example.invalid")
        for name, content in files.items():
            (path / name).write_text(content)
        _git(path, "add", *files)
        _git(path, "commit", "-q", "-m", "base")
        return _git(path, "rev-parse", "HEAD")

    def branch(self, name, path, content):
        _git(self.repo, "checkout", "-q", "-b", name, self.base)
        (self.repo / path).write_text(content)
        _git(self.repo, "add", path)
        _git(self.repo, "commit", "-q", "-m", name)
        _git(self.repo, "checkout", "-q", "main")

    def request(self, left, right=None, base="main"):
        return {
            "gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(self.repo), "baseRevision": base,
            "operations": [
                {"instanceId": "left", "attemptId": "left-1", "source": left,
                 "dependencies": [], "uncertainPaths": []},
                {"instanceId": "right", "attemptId": "right-1",
                 "source": right or {"kind": "commit", "revision": "right"},
                 "dependencies": [], "uncertainPaths": []},
            ],
        }

    def smuggle(self, kind):
        """A branch whose tree names an object of ``kind`` as the regular file ``a.txt``."""
        if kind == "commit":
            # With a signature, so that a command that shows the commit would also check it.
            body = (f"tree {_git(self.repo, 'rev-parse', 'main^{tree}')}\n"
                    "author T <t@example.invalid> 1 +0000\ncommitter T <t@example.invalid> 1 +0000\n"
                    "gpgsig -----BEGIN PGP SIGNATURE-----\n \n -----END PGP SIGNATURE-----\n\nsigned\n")
            name = _git(self.repo, "hash-object", "-t", "commit", "-w", "--stdin", data=body.encode())
        elif kind == "tag":
            _git(self.repo, "tag", "-a", "-m", "annotated", "annotated", "main")
            name = _git(self.repo, "rev-parse", "annotated")
        else:
            name = _git(self.repo, "rev-parse", "main^{tree}")
        attributes = _git(self.repo, "hash-object", "-w", "--stdin", data=b"* diff=probe\n")
        unchanged = _git(self.repo, "rev-parse", "main:b.txt")
        entries = b"".join(b"100644 " + path + b"\0" + bytes.fromhex(value) for path, value in (
            (b".gitattributes", attributes), (b"a.txt", name), (b"b.txt", unchanged)))
        # Git takes the attributes of a commit that it shows from the checkout, not from that commit.
        (self.repo / ".git" / "info" / "attributes").write_text("* diff=probe\n")
        tree = _git(self.repo, "hash-object", "-t", "tree", "-w", "--literally", "--stdin", data=entries)
        commit = _git(self.repo, "commit-tree", tree, "-p", self.base, "-m", "crafted")
        _git(self.repo, "branch", "-f", "crafted", commit)


class SmuggledObjectTests(Fixture):
    """A tree entry with a file mode that names a commit, a tag or a tree."""

    ROUTES = {
        "textconv": ("diff.probe.textconv",),
        "external diff": ("diff.external",),
        "external diff of the driver": ("diff.probe.command",),
        "signature check": ("gpg.program", "log.showSignature"),
    }

    def test_no_program_of_the_repository_runs_and_the_path_is_not_text(self):
        for kind in ("commit", "tag", "tree"):
            self.smuggle(kind)
            for route, keys in self.ROUTES.items():
                with self.subTest(kind=kind, route=route):
                    for key in keys:
                        _git(self.repo, "config", key, "true" if key == "log.showSignature" else str(self.tool))
                    try:
                        for env in (None, analysis_environment()):
                            report, provenance = analyze_git_with_provenance(
                                self.request({"kind": "commit", "revision": "crafted"}), env=env)
                    finally:
                        for key in keys:
                            _git(self.repo, "config", "--unset", key)
                    ran = self.marker.exists()
                    self.marker.unlink(missing_ok=True)
                    self.assertFalse(ran, "a program named by the repository ran")
                    self.assertIn({"status": "B", "path": "a.txt"}, provenance["operations"][0]["changes"])
                    self.assertEqual(report["interactions"][0]["classification"], "unknown")

    def test_the_same_answer_under_a_budget(self):
        self.smuggle("commit")
        _git(self.repo, "config", "diff.probe.textconv", str(self.tool))
        with tempfile.TemporaryDirectory() as scratch:
            report, _ = analyze_git_with_provenance(
                self.request({"kind": "commit", "revision": "crafted"}),
                budget=GitCommandBudget(temp_root=Path(scratch)), allow_moved_base=True, textual_merge=True)
        self.assertFalse(self.marker.exists())
        self.assertEqual(report["interactions"][0]["classification"], "unknown")

    def test_a_missing_object_is_refused(self):
        entries = b"100644 a.txt\0" + bytes.fromhex("12" * 20)
        tree = _git(self.repo, "hash-object", "-t", "tree", "-w", "--literally", "--stdin", data=entries)
        _git(self.repo, "branch", "-f", "crafted", _git(self.repo, "commit-tree", tree, "-p", self.base, "-m", "x"))
        with self.assertRaises(git_adapter.InvalidGitAnalysis):
            analyze_git_with_provenance(self.request({"kind": "commit", "revision": "crafted"}))

    def test_a_blob_too_large_for_a_batch_is_read_without_a_program(self):
        _git(self.repo, "config", "diff.probe.textconv", str(self.tool))
        _git(self.repo, "config", "diff.external", str(self.tool))
        for name, content, status in (("text", "x" * 4096 + "\n", "M"), ("binary", "x" * 4096 + "\0", "B")):
            with self.subTest(name):
                _git(self.repo, "checkout", "-q", "-B", "large", self.base)
                (self.repo / ".gitattributes").write_text("* diff=probe\n")
                (self.repo / "a.txt").write_text(content)
                _git(self.repo, "add", ".gitattributes", "a.txt")
                _git(self.repo, "commit", "-q", "-m", "large")
                _git(self.repo, "checkout", "-q", "main")
                with patch.object(git_adapter, "BATCH_BYTES", 1024):
                    _, provenance = analyze_git_with_provenance(self.request({"kind": "commit", "revision": "large"}))
                self.assertIn({"status": status, "path": "a.txt"}, provenance["operations"][0]["changes"])
                self.assertFalse(self.marker.exists())


class SubmoduleFixture(Fixture):
    """``diff.submodule=diff`` makes Git start a second ``git diff`` inside the submodule, under its configuration."""

    def setUp(self):
        super().setUp()
        library = self.root / "library"
        self.repository(library, {"s.txt": "library\n"})
        _git(self.repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", library.as_uri(), "sm")
        _git(self.repo, "commit", "-q", "-m", "add the submodule")
        self.with_submodule = _git(self.repo, "rev-parse", "HEAD")
        self.submodule = self.repo / "sm"
        (self.submodule / "s.txt").write_text("moved\n")
        _git(self.submodule, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-q", "-am", "moved")
        _git(self.repo, "config", "diff.submodule", "diff")
        _git(self.submodule, "config", "diff.external", str(self.tool))


class SubmoduleTests(SubmoduleFixture):
    def test_a_moved_gitlink_between_commits_runs_nothing(self):
        _git(self.repo, "checkout", "-q", "-b", "moved")
        _git(self.repo, "add", "sm")
        _git(self.repo, "commit", "-q", "-m", "move the submodule")
        _git(self.repo, "checkout", "-q", "main")
        _git(self.repo, "branch", "other", self.with_submodule)
        self.marker.unlink(missing_ok=True)  # the commands of the fixture are not the analysis
        request = self.request({"kind": "commit", "revision": "moved"}, {"kind": "commit", "revision": "other"},
                               base=self.with_submodule)
        report, provenance = analyze_git_with_provenance(request)
        self.assertFalse(self.marker.exists(), "the external diff of the submodule ran")
        self.assertEqual(provenance["operations"][0]["changes"], [{"status": "B", "path": "sm"}])
        self.assertEqual(report["interactions"][0]["classification"], "unknown")

    def test_a_moved_gitlink_runs_nothing_in_a_replay(self):
        _git(self.repo, "checkout", "-q", "-b", "moved")
        _git(self.repo, "add", "sm")
        _git(self.repo, "commit", "-q", "-m", "move the submodule")
        _git(self.repo, "checkout", "-q", "main")
        _git(self.repo, "branch", "other", self.with_submodule)
        self.marker.unlink(missing_ok=True)
        with self.assertRaises(git_replay.InvalidGitReplay):
            git_replay.produce(self.request({"kind": "commit", "revision": "moved"},
                                            {"kind": "commit", "revision": "other"}, base=self.with_submodule))
        self.assertFalse(self.marker.exists(), "the external diff of the submodule ran")

    def test_a_moved_gitlink_in_the_working_tree_runs_nothing(self):
        _git(self.repo, "branch", "other", self.with_submodule)
        self.marker.unlink(missing_ok=True)
        request = self.request({"kind": "worktree", "path": str(self.repo)}, {"kind": "commit", "revision": "other"},
                               base=self.with_submodule)
        _, provenance = analyze_git_with_provenance(request)
        self.assertFalse(self.marker.exists(), "the external diff of the submodule ran")
        self.assertEqual(provenance["operations"][0]["changes"], [{"status": "B", "path": "sm"}])


# Settings that name a program and that a repository can hold. Not all of them: a missing object, the hook forms and
# the filters have their own tests.
PROGRAM_SETTINGS = """
[core]
\taskPass = {tool}
\talternateRefsCommand = {tool}
\teditor = {tool}
\tfsmonitor = {tool}
\tgitProxy = {tool}
\thooksPath = {hooks}
\tpager = {tool}
\tsshCommand = {tool}
[alias]
\tcat-file = !{tool}
\tdiff = !{tool}
\tremote-file = !{tool}
[credential]
\thelper = !{tool}
[diff]
\texternal = {tool}
\tsubmodule = diff
\ttool = mine
[diff "mine"]
\tcommand = {tool}
\ttextconv = {tool}
[difftool "mine"]
\tcmd = {tool}
[filter "mine"]
\tclean = {tool}
\tprocess = {tool}
\tsmudge = {tool}
[gc]
\trecentObjectsHook = {tool}
[gpg]
\tprogram = {tool}
[gpg "ssh"]
\tdefaultKeyCommand = {tool}
\tprogram = {tool}
[hook]
\tevent = post-index-change
\tcommand = {tool}
[hook "mine"]
\tevent = post-index-change
\tevent = reference-transaction
\tcommand = {tool}
[interactive]
\tdiffFilter = {tool}
[log]
\tshowSignature = true
[merge]
\tdefault = mine
\ttool = mine
[merge "mine"]
\tdriver = {tool}
[mergetool "mine"]
\tcmd = {tool}
[pager]
\tdiff = {tool}
\tconfig = {tool}
[remote "origin"]
\turl = ssh://localhost/none
\treceivepack = {tool}
\tuploadpack = {tool}
\tvcs = ext
[sequence]
\teditor = {tool}
[trailer "mine"]
\tcmd = {tool}
[uploadpack]
\tpackObjectsHook = {tool}
"""


class EveryProgramTests(SubmoduleFixture):
    """All of ``PROGRAM_SETTINGS`` at once, in the repository and in its submodule, for the tools that read commits."""

    def setUp(self):
        super().setUp()
        self.branch("left", "a.txt", "left\n")
        _git(self.repo, "checkout", "-q", "-b", "moved")
        _git(self.repo, "add", "sm")
        _git(self.repo, "commit", "-q", "-m", "move the submodule")
        _git(self.repo, "checkout", "-q", "main")
        hooks = self.root / "hooks"
        hooks.mkdir()
        for name in ("post-index-change", "reference-transaction", "post-checkout", "pre-auto-gc"):
            (hooks / name).symlink_to(self.tool)
        for directory in (self.repo / ".git", self.repo / ".git" / "modules" / "sm"):
            with open(directory / "config", "a", encoding="utf-8") as config:
                config.write(PROGRAM_SETTINGS.format(tool=self.tool, hooks=hooks))
            (directory / "info").mkdir(exist_ok=True)
            (directory / "info" / "attributes").write_text("* diff=mine merge=mine filter=mine\n")
        subprocess.run(["git", "-C", str(self.repo), "status"], capture_output=True, check=False)
        self.assertTrue(self.marker.exists(), "the settings start nothing, so the tests below would prove nothing")
        self.marker.unlink()

    def prepare(self, left, right, base, writes):
        tree = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(self.repo), "merge-tree", "--write-tree",
                               left, right], capture_output=True, check=True).stdout.decode().split()[0]
        self.marker.unlink(missing_ok=True)
        return git_runtime.prepare_run({
            "gitRuntimeRequestVersion": git_runtime.VERSION, "repository": str(self.repo), "baseRevision": base,
            "expectedFinalTree": tree, "order": ["left", "right"],
            "operations": [{"instanceId": name, "attemptId": name + "-1", "source": {"kind": "commit", "revision": commit},
                            "dependencies": [], "uncertainPaths": [], "declaredWrites": [path]}
                           for name, commit, path in zip(("left", "right"), (left, right), writes)]}, self.root / "run")

    def test_ordinary_commits_are_answered_and_nothing_starts(self):
        left, right = (_git(self.repo, "rev-parse", name) for name in ("left", "right"))
        request = self.request({"kind": "commit", "revision": left}, {"kind": "commit", "revision": right}, base=self.base)
        for options in ({}, {"allow_moved_base": True, "textual_merge": True}):
            report, _ = analyze_git_with_provenance(request, **options)
            self.assertEqual(report["interactions"][0]["classification"], "independent-candidate")
        self.assertEqual(git_replay.produce(request)[0]["result"], "equivalent-observed")
        self.assertFalse(self.marker.exists())
        self.prepare(left, right, self.base, ("a.txt", "b.txt"))
        self.assertFalse(self.marker.exists())

    def test_a_moved_submodule_starts_nothing(self):
        moved = _git(self.repo, "rev-parse", "moved")
        _git(self.repo, "branch", "-f", "right", self.with_submodule)
        self.marker.unlink(missing_ok=True)
        request = self.request({"kind": "commit", "revision": "moved"}, base=self.with_submodule)
        for options in ({}, {"allow_moved_base": True, "textual_merge": True}):
            analyze_git_with_provenance(request, **options)
        with self.assertRaises(git_replay.InvalidGitReplay):
            git_replay.produce(request)
        self.assertFalse(self.marker.exists())
        with self.assertRaises(ValueError):
            self.prepare(moved, self.with_submodule, self.with_submodule, ("sm", "a.txt"))
        self.assertFalse(self.marker.exists())

    def test_the_prototype_starts_nothing(self):
        real = GitCommandBudget
        request = {"gitIntegrationPrototypeRequestVersion": "0.1.0-alpha", "repository": str(self.repo),
                   "baseRevision": self.base, "targetRef": "refs/heads/target", "operations": [
                       {"instanceId": name, "attemptId": name + "-1",
                        "source": {"kind": "commit", "revision": _git(self.repo, "rev-parse", name)}, "dependencies": [],
                        "reads": [], "writes": [path], "sharedResources": [], "footprintComplete": True}
                       for name, path in (("left", "a.txt"), ("right", "b.txt"))]}
        _git(self.repo, "-c", "core.fsmonitor=false", "update-ref", "refs/heads/target", self.base)
        self.marker.unlink(missing_ok=True)  # the hook of the configuration sees that ref
        with patch.object(git_integration_prototype, "GitCommandBudget",  # macOS cannot limit the memory of a child
                          lambda **values: real(**{**values, "max_process_address_space_bytes": None})):
            self.assertEqual(git_integration_prototype.run_prototype(request)["status"], "completed")
        self.assertFalse(self.marker.exists())

    def test_uncommitted_work_is_refused_and_nothing_starts(self):
        with self.assertRaises(git_adapter.InvalidGitAnalysis):
            analyze_git_with_provenance(self.request({"kind": "worktree", "path": str(self.repo)}))
        self.assertFalse(self.marker.exists())

    def test_uncommitted_work_without_the_refused_settings_starts_nothing(self):
        for name in ("filter.mine", "hook.mine", "hook"):
            _git(self.repo, "-c", "core.fsmonitor=false", "config", "--remove-section", name)
        for path in (self.repo / "a.txt", self.repo / "b.txt"):
            os.utime(path, (1, 1))
        (self.repo / "a.txt").write_text("edited\n")
        self.marker.unlink(missing_ok=True)
        report, _ = analyze_git_with_provenance(self.request({"kind": "worktree", "path": str(self.repo)}, base=self.base))
        self.assertEqual(len(report["interactions"]), 1)
        self.assertFalse(self.marker.exists())


class CandidateCheckoutTests(Fixture):
    """``tooling_capture`` asks whether the candidate checkout is clean."""

    def test_a_setting_that_starts_a_program_starts_nothing(self):
        (self.repo / ".git" / "info" / "attributes").write_text("* filter=mine\n")
        for key, refused in (("core.fsmonitor", False), ("filter.mine.clean", True), ("filter.mine.process", True),
                             ("hook.mine.command", True)):
            with self.subTest(key):
                _git(self.repo, "config", key, str(self.tool))
                (self.repo / "a.txt").write_text("base A\n")
                self.marker.unlink(missing_ok=True)
                if refused:
                    with self.assertRaises(tooling_capture.CaptureAdmissionError):
                        tooling_capture._git_dirty(self.repo)
                else:
                    self.assertTrue(tooling_capture._git_dirty(self.repo))
                self.assertFalse(self.marker.exists())
                _git(self.repo, "config", "--unset", key)

    def test_a_git_that_ignores_the_overrides_is_refused(self):
        with patch.object(git_analysis_env, "git_version", return_value=(2, 30, 9)), \
                self.assertRaises(tooling_capture.CaptureAdmissionError) as caught:
            tooling_capture._git_dirty(self.repo)
        self.assertEqual(str(caught.exception.__cause__), git_analysis_env.GIT_TOO_OLD)

    def test_every_kind_of_uncommitted_work_is_seen(self):
        self.assertFalse(tooling_capture._git_dirty(self.repo))
        os.utime(self.repo / "a.txt", (1, 1))
        self.assertFalse(tooling_capture._git_dirty(self.repo))
        (self.repo / "new.txt").write_text("new\n")
        self.assertTrue(tooling_capture._git_dirty(self.repo))
        (self.repo / "new.txt").unlink()
        self.repository(self.repo / "nested", {"n.txt": "n\n"})
        self.assertTrue(tooling_capture._git_dirty(self.repo))
        shutil.rmtree(self.repo / "nested")
        (self.repo / "a.txt").write_text("staged\n")
        _git(self.repo, "add", "a.txt")
        (self.repo / "a.txt").write_text("base a\n")  # as in HEAD again, and the index is not
        self.assertTrue(tooling_capture._git_dirty(self.repo))


class CandidateSubmoduleTests(SubmoduleFixture):
    def test_a_checkout_with_a_submodule_is_refused_and_nothing_starts(self):
        _git(self.submodule, "config", "core.fsmonitor", str(self.tool))
        _git(self.repo, "add", "sm")
        _git(self.repo, "commit", "-q", "-m", "moved")
        (self.submodule / "s.txt").write_text("edited\n")
        self.marker.unlink(missing_ok=True)
        with self.assertRaisesRegex(tooling_capture.CaptureAdmissionError, "submodule"):
            tooling_capture._git_dirty(self.repo)
        self.assertFalse(self.marker.exists())


class OnePlaceTests(Fixture):
    """Every Git command of an analysis is built by ``analysis_command``."""

    def test_commands_that_can_start_a_program_are_refused(self):
        for args in (("show", "HEAD"), ("log", "-1"), ("status",), ("submodule", "status"), ("fetch",), ("checkout", "x"),
                     ("gc",), ("-c", "a=b", "show"), (), ("-c",), ("diff", "--ext-diff"), ("diff", "--textconv"),
                     ("diff", "--submodule=diff"), ("diff-tree", "--submodule"), ("diff", "--ignore-submodules=none"),
                     ("diff", "--ignore-submodules=all"), ("diff-tree", "--ignore-submodules"), ("cat-file", "--textconv", "x"),
                     ("cat-file", "--textcon", "x"), ("cat-file", "--filter", "x"), ("cat-file", "--t", "x"),
                     ("cat-file", "--f", "x"),
                     ("cat-file", "--filters", "x"), ("--exec-path=/tmp", "diff")):
            with self.subTest(args), self.assertRaises(UnsafeGitCommand):
                analysis_command(args)

    def test_every_diff_gets_the_four_options(self):
        self.assertEqual(analysis_command(("diff", "--raw", "a", "b", "--")),
                         ("diff", "--no-ext-diff", "--no-textconv", "--submodule=short", "--ignore-submodules=dirty",
                          "--raw", "a", "b", "--"))
        self.assertEqual(analysis_command(("-c", "core.excludesFile=x", "diff-tree", "--no-textconv", "-r", "a")),
                         ("-c", "core.excludesFile=x", "diff-tree", "--no-ext-diff", "--submodule=short",
                          "--ignore-submodules=dirty", "--no-textconv", "-r", "a"))
        built = analysis_command(("diff", "--raw", "a", "b", "--"))
        self.assertEqual(analysis_command(built), built)
        # After `--` an argument is a path, whatever it looks like.
        self.assertEqual(analysis_command(("diff", "--", "--textconv"))[-2:], ("--", "--textconv"))
        self.assertEqual(analysis_command(("rev-parse", "HEAD")), ("rev-parse", "HEAD"))
        self.assertIn("--text", analysis_command(("diff", "--text", "a", "b")))  # not the start of a refused option there

    def test_the_ownership_commands_keep_their_two_commands_in_their_exact_forms(self):
        for form in git_analysis_env.AUDIT_FORMS:
            self.assertEqual(analysis_command((*form, "x")), (*form, "x"))
            self.assertNotIn(form[0], git_analysis_env.READ_COMMANDS)
        for args in (("status",), ("status", "--porcelain=v1", "-z", "--untracked-files=all"), ("worktree", "add", "x"), ("worktree", "list"),
                     ("ls-tree", "HEAD"), ("-c", "a=b", "ls-tree", "-r", "-z", "--full-tree")):
            with self.subTest(args), self.assertRaises(UnsafeGitCommand):
                analysis_command(args)
        source = (Path(git_analysis_env.__file__).parent / "ownership_cli.py").read_text()
        for form in git_analysis_env.AUDIT_FORMS:
            self.assertIn(", ".join(f'"{word}"' for word in form), source)

    def test_every_command_that_an_analysis_starts_is_an_allowed_one(self):
        log = self.root / "git.log"
        fake = self.root / "bin"
        fake.mkdir()
        real = subprocess.run(["/bin/sh", "-c", "command -v git"], capture_output=True, check=True).stdout.decode().strip()
        (fake / "git").write_text(f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> '{log}'\nexec '{real}' \"$@\"\n")
        (fake / "git").chmod(0o755)
        self.branch("left", "a.txt", "left\n")
        (self.repo / "a.txt").write_text("edited\n")
        with patch.dict(os.environ, {"PATH": f"{fake}{os.pathsep}{os.environ['PATH']}"}), \
                tempfile.TemporaryDirectory() as scratch:
            for budget in (None, GitCommandBudget(temp_root=Path(scratch))):
                for left in ({"kind": "worktree", "path": str(self.repo)}, {"kind": "commit", "revision": "left"}):
                    analyze_git_with_provenance(self.request(left), budget=budget, allow_moved_base=True,
                                                textual_merge=True)
        seen = set()
        for line in log.read_text().splitlines():
            if line.startswith("config --global "):
                continue  # the user's ignore file, asked outside the repository (git_analysis_env)
            words = line.split(" ")
            self.assertEqual(words[0], "-C", line)
            words = words[2:]
            while words[0] == "-c":
                words = words[2:]
            seen.add(words[0])
            self.assertIn(words[0], git_analysis_env.READ_COMMANDS, line)
            if words[0] in ("diff", "diff-tree"):
                for option in git_analysis_env.DIFF_OPTIONS:
                    self.assertIn(option, words, line)
        self.assertLessEqual({"diff", "cat-file", "ls-files", "rev-parse", "merge-tree"}, seen)

    def test_the_hook_check_and_the_merge_build_their_commands_there(self):
        with tempfile.TemporaryDirectory() as scratch:
            budget = GitCommandBudget(temp_root=Path(scratch))
            workspace = Workspace(self.repo, {}, analysis_environment(), budget, 0.0, self.repo / '.git')
            self.assertEqual(workspace.git("rev-parse", "HEAD").decode().strip(), self.base)
            with self.assertRaises(UnsafeGitCommand):
                workspace.git("show", "HEAD")
        with patch("agent_braid.git_textual_merge.analysis_command", side_effect=analysis_command) as built:
            with TextualMerge(self.repo) as merge:
                self.assertEqual(merge.merge(self.base, self.base)["status"], "clean")
        self.assertEqual([call.args[0][0] for call in built.call_args_list],  # the version is asked in git_analysis_env
                         ["rev-parse", "init", "merge-base", "diff-tree", "merge-tree"])



class ConfiguredCommandTests(Fixture):
    """Programs that the configuration of the repository names for a command that only reads."""

    def edited(self):
        (self.repo / "a.txt").write_text("edited a\n")
        os.utime(self.repo / "b.txt", (1, 1))  # only its date differs, so Git writes its index again
        return {"kind": "worktree", "path": str(self.repo)}

    def missing(self):
        """``b.txt`` of ``right`` is not here, and a remote that promises it names the program that sends it."""
        blob = _git(self.repo, "rev-parse", "right:b.txt")
        (self.repo / ".git" / "objects" / blob[:2] / blob[2:]).unlink()
        for name, value in (("core.repositoryFormatVersion", "1"), ("extensions.partialClone", "promise"),
                            ("remote.promise.url", self.repo.as_uri()), ("remote.promise.promisor", "true"),
                            ("remote.promise.uploadpack", str(self.tool))):
            _git(self.repo, "config", name, value)

    def test_a_hook_that_the_configuration_defines_refuses_the_working_tree_and_not_its_commits(self):
        source = self.edited()
        config = self.repo / ".git" / "config"
        before = config.read_text()
        for section in ('[hook "mine"]', "[hook]", "[HOOK]", '[hook ""]', "[hook.mine]"):
            config.write_text(f'{before}{section}\n\tevent = post-index-change\n\tcommand = "{self.tool}"\n\tcommand =\n')
            for options in ({}, {"allow_moved_base": True, "textual_merge": True}):
                with self.subTest(section=section, options=options):
                    self.marker.unlink(missing_ok=True)
                    with self.assertRaisesRegex(git_adapter.InvalidGitAnalysis, "hook command") as caught:
                        analyze_git_with_provenance(self.request(source), **options)
                    self.assertEqual(caught.exception.pointer, "/operations/0/source/path")
                    self.assertTrue(caught.exception.fixed)
                    self.assertFalse(self.marker.exists())
        config.write_text(f"{before}[hook]\n\tevent = post-index-change\n\tcommand = \"{self.tool}\"\n")
        self.branch("left", "a.txt", "left\n")
        self.marker.unlink(missing_ok=True)  # `git checkout` of the test may have started it
        report, _ = analyze_git_with_provenance(self.request({"kind": "commit", "revision": "left"}))
        self.assertEqual(report["interactions"][0]["classification"], "independent-candidate")
        self.assertFalse(self.marker.exists())

    def test_no_missing_object_is_asked_for(self):
        self.branch("left", "a.txt", "left\n")
        self.missing()
        request = self.request({"kind": "commit", "revision": "left"})
        with self.assertRaises(git_adapter.InvalidGitAnalysis):
            analyze_git_with_provenance(request)
        with self.assertRaises(git_replay.InvalidGitReplay):
            git_replay.produce(request)
        self.assertFalse(self.marker.exists())

    def test_a_git_that_does_not_know_the_setting_starts_no_transport_either(self):
        self.branch("left", "a.txt", "left\n")
        self.missing()
        fixed = {name: value for name, value in git_analysis_env.FIXED.items() if name != "GIT_NO_LAZY_FETCH"}
        started = patch.object(git_analysis_env, "FIXED", fixed)  # as a Git before 2.45 reads it
        started.start()
        self.addCleanup(started.stop)
        self.assertNotIn("GIT_NO_LAZY_FETCH", analysis_environment())
        allowed = fixed["GIT_ALLOW_PROTOCOL"]
        self.assertIn("\n", allowed)  # a word, or words, would allow a helper, or an alias, of that name
        for helper in (None, allowed, *allowed.split()):
            if helper is not None:
                _git(self.repo, "config", "remote.promise.vcs", helper)
                name = f"remote-{helper}"
                if "\n" not in name:  # Git accepts no such section
                    _git(self.repo, "config", f"alias.{name}", f"!{self.tool}")
                    _git(self.repo, "config", f"alias.{name}.command", f"!{self.tool}")
            with self.subTest(helper=helper), self.assertRaises(git_adapter.InvalidGitAnalysis):
                analyze_git_with_provenance(self.request({"kind": "commit", "revision": "left"}))
            self.assertFalse(self.marker.exists())

    def test_an_acquisition_starts_no_transport_without_a_name(self):
        """An empty list of transports has one entry, the empty name, so Git allowed an alias of ``remote-``."""
        self.missing()
        _git(self.repo, "config", "remote.promise.vcs", "")
        _git(self.repo, "config", "alias.remote-", f"!{self.tool}")
        reader = system_one_verified_acquisition._Reader(
            self.repo, GitCommandBudget(temp_root=self.root / "none"), lambda _: 10 ** 10, lambda *_: None)
        blob = _git(self.repo, "rev-parse", "right:b.txt")
        self.assertNotEqual(reader.git("cat-file", "-s", blob, allow_failure=True).returncode, 0)
        self.assertFalse(self.marker.exists())

    def test_a_configuration_that_cannot_be_read_refuses_the_working_tree(self):
        source, real = self.edited(), git_adapter._git_result

        def failing(cwd, *args, **options):
            result = real(cwd, *args, **options)
            return SimpleNamespace(returncode=2, stdout=b"") if "--get-regexp" in args else result
        with patch.object(git_adapter, "_git_result", side_effect=failing), \
                self.assertRaisesRegex(git_adapter.InvalidGitAnalysis, "configuration observation failed"):
            analyze_git_with_provenance(self.request(source))


class RuntimeQuestionTests(Fixture):
    def test_what_the_runtime_asks_of_the_source_has_the_environment_of_an_analysis(self):
        self.branch("left", "a.txt", "left\n")
        seen, run = [], git_runtime.run_owned_git

        def spy(where, args, **options):
            seen.append((where, args, options["env"]))
            return run(where, args, **options)
        with patch.object(git_runtime, "run_owned_git", spy):
            EveryProgramTests.prepare(self, _git(self.repo, "rev-parse", "left"), _git(self.repo, "rev-parse", "right"),
                                      self.base, ("a.txt", "b.txt"))
        asked = [env for where, _, env in seen if where == self.repo]
        self.assertEqual(asked, [analysis_environment()])


class OwnershipCommandTests(Fixture):
    """The four ownership commands read Git as an analysis does: no program of the repository starts."""

    def setUp(self):
        super().setUp()
        hooks = self.root / "hooks"
        hooks.mkdir()
        (hooks / "post-index-change").symlink_to(self.tool)
        _git(self.repo, "config", "core.fsmonitor", str(self.tool))
        _git(self.repo, "config", "core.hooksPath", str(hooks))
        self.declaration = self.root / "declaration.json"
        self.declare({"commit": self.base})

    def declare(self, base):
        self.declaration.write_text(json.dumps({
            "schemaVersion": ownership.SCHEMA_VERSION, "base": base,
            "units": [{"id": name, "surface": "workflow-tracks", "reads": [], "writes": [path], "complete": True}
                      for name, path in (("u", "a.txt"), ("other", "b.txt"))]}))

    def command(self, *argv):
        out, self.error = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(self.error):
            return cli.main([str(argument) for argument in argv]), out.getvalue()

    def recovery(self, repository, source):
        code, output = self.command("report-recovery", self.declaration, "--repository", repository, "--source", f"u={source}")
        self.assertEqual(code, 0, output)
        unit = next(unit for unit in json.loads(output)["units"] if unit["id"] == "u")
        return unit.get("unknownReason", unit["classification"])

    def configured(self, directory, section):
        """``section`` in the configuration in ``directory``, and an attribute that gives every file its filter."""
        with open(directory / "config", "a", encoding="utf-8") as config:
            config.write(section)
        (directory / "info").mkdir(exist_ok=True)
        (directory / "info" / "attributes").write_text("* filter=mine\n")

    def starts(self, *command):
        """The control: Git itself starts the program for ``command``."""
        self.marker.unlink(missing_ok=True)
        subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", f"core.hooksPath={os.devnull}", "-C", str(self.repo),
                        *command], capture_output=True, check=False, timeout=30)
        self.assertTrue(self.marker.exists(), "Git starts nothing here, so this test would prove nothing")
        self.marker.unlink()

    def test_a_working_tree_that_needs_a_program_is_refused_and_a_commit_is_answered(self):
        config = self.repo / ".git" / "config"
        before = config.read_text()
        for number, (reason, section) in enumerate((
                ("clean or process filter", f'[filter "mine"]\n\tclean = {self.tool}\n'),
                ("clean or process filter", f'[filter "mine"]\n\tprocess = {self.tool}\n'),
                ("hook command", f'[hook "mine"]\n\tevent = post-index-change\n\tcommand = {self.tool}\n')), start=1):
            with self.subTest(section):
                config.write_text(before)
                self.configured(self.repo / ".git", section)
                (self.repo / "a.txt").write_text(f"changed {section}\n")
                os.utime(self.repo / "b.txt", (number, number))  # a time that the index does not have, so that Git writes it again
                self.starts("status")
                os.utime(self.repo / "b.txt", (number + 10, number + 10))
                receipt = self.root / "receipt"
                check = ("check-ownership", self.declaration, "--repository", self.repo, "--output", receipt)
                for tree in (("--source", f"u=worktree:{self.repo}"), ("--shared-tree", self.repo)):
                    code, output = self.command(*check, *tree)
                    self.assertEqual((code, json.loads(output)["errorCode"]), (2, "ERR-UNOBSERVABLE-SOURCE"))
                    self.assertEqual(self.error.getvalue(), f"worktree source has a repository {reason}\n")
                    self.assertFalse(receipt.exists())
                self.assertEqual(self.recovery(self.repo, f"worktree:{self.repo}"), "unobservable")
                code, output = self.command(*check, "--source", "u=commit:right")
                self.assertEqual(code, 0, output)
                self.assertIn('"observation": "observed"', receipt.read_text())
                receipt.unlink()
                self.assertEqual(self.recovery(self.repo, "commit:right"), "dirty")
                self.assertEqual(self.command("audit-isolation", "--repository", self.repo)[0], 0)
                self.assertEqual(self.command("expand-ownership", self.declaration, "--repository", self.repo)[0], 0)
                self.assertFalse(self.marker.exists())

    def test_a_submodule_starts_nothing_and_leaves_open_what_is_uncommitted(self):
        library = self.root / "library"
        self.repository(library, {"s.txt": "library\n"})
        plain = ("-c", "core.fsmonitor=false", "-c", "protocol.file.allow=always")
        _git(self.repo, *plain, "submodule", "add", "-q", library.as_uri(), "sm")
        _git(self.repo, *plain, "commit", "-q", "-m", "add the submodule")
        linked = self.root / "linked"
        _git(self.repo, *plain, "worktree", "add", "-q", "--detach", linked)
        for number, section in enumerate((f"[core]\n\tfsmonitor = {self.tool}\n", f'[filter "mine"]\n\tclean = {self.tool}\n',
                                          f'[filter "mine"]\n\tprocess = {self.tool}\n')):
            with self.subTest(section):
                inner = self.repo / ".git" / "modules" / "sm"
                (inner / "config").write_text((library / ".git" / "config").read_text() + "[core]\n\tworktree = ../../../sm\n")
                self.configured(inner, section)
                (self.repo / "sm" / "s.txt").write_text(f"edited{number}\n")  # the size of before, so that Git reads it
                # The settings of a command line reach the Git inside, so the control has none for the monitor.
                _git(self.repo, "config", "core.fsmonitor", "false")
                self.marker.unlink(missing_ok=True)
                subprocess.run(["git", "-C", str(self.repo), "status"], capture_output=True, check=False, timeout=30)
                self.assertTrue(self.marker.exists(), "Git starts nothing in the submodule, so this test would prove nothing")
                _git(self.repo, "config", "core.fsmonitor", str(self.tool))
                self.marker.unlink(missing_ok=True)
                self.assertEqual(self.recovery(self.repo, f"worktree:{self.repo}"), "unobservable")
                receipt = self.root / f"receipt-{number}"
                code, output = self.command("check-ownership", self.declaration, "--repository", self.repo, "--source",
                                            f"u=worktree:{self.repo}", "--output", receipt)
                self.assertEqual(code, 0, output)
                self.assertFalse(self.marker.exists())
        # In a linked working tree the directory of the submodule is empty, so nothing can be uncommitted in it.
        self.assertEqual(self.recovery(self.repo, f"worktree:{linked}"), "dirty")
        self.assertFalse(self.marker.exists())

    def test_an_old_git_is_refused_before_it_reads_the_repository(self):
        log, place = self.root / "git.log", self.root / "bin"
        place.mkdir()
        real = subprocess.run(["/bin/sh", "-c", "command -v git"], capture_output=True, check=True).stdout.decode().strip()
        # A Git before 2.31 does not read GIT_CONFIG_COUNT, so it would start the monitor.
        (place / "git").write_text(f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> '{log}'\ncase \"$*\" in *version) echo 'git version 2.30.9'; "
                                   f"exit;; esac\nunset GIT_CONFIG_COUNT\nexec '{real}' \"$@\"\n")
        (place / "git").chmod(0o755)
        source = ("--source", f"u=worktree:{self.repo}")
        with patch.dict(os.environ, {"PATH": f"{place}{os.pathsep}{os.environ['PATH']}"}):
            (self.repo / "a.txt").write_text("changed\n")
            subprocess.run(["git", "-C", str(self.repo), "diff"], env=analysis_environment(), capture_output=True, check=False)
            self.assertTrue(self.marker.exists(), "the stand-in starts nothing, so this test would prove nothing")
            self.marker.unlink()
            log.unlink()
            for argv in (("check-ownership", self.declaration, "--repository", self.repo, *source, "--output", self.root / "no"),
                         ("report-recovery", self.declaration, "--repository", self.repo, *source),
                         ("expand-ownership", self.declaration, "--repository", self.repo)):
                with self.subTest(argv[0]):
                    code, output = self.command(*argv)
                    self.assertEqual((code, json.loads(output)["errorCode"]), (2, "ERR-UNOBSERVABLE-SOURCE"))
                    self.assertEqual(self.error.getvalue(), git_analysis_env.GIT_TOO_OLD + "\n")
            code, output = self.command("audit-isolation", "--repository", self.repo)
            self.assertEqual((code, {row["outcome"] for row in json.loads(output)["observations"]}), (0, {"unknown"}))
        self.assertEqual({line.rpartition(" ")[2] for line in log.read_text().splitlines()}, {"version"})
        self.assertFalse(self.marker.exists())

    def test_a_command_without_the_values_of_an_analysis_gets_them(self):
        (self.repo / "a.txt").write_text("changed\n")
        subprocess.run(["git", "-C", str(self.repo), "diff"], capture_output=True, check=False, timeout=30)
        self.assertTrue(self.marker.exists(), "the monitor does not start here, so this test would prove nothing")
        self.marker.unlink()
        for env in (None, {"PATH": os.environ["PATH"]}):
            with self.subTest(env=env is not None):
                answer = git_adapter._git_result(self.repo, "diff", "--raw", "HEAD", "--", env=env)
                self.assertEqual((answer.returncode, answer.stdout.endswith(b"\ta.txt\n")), (0, True), answer.stderr)
                self.assertFalse(self.marker.exists())

    def test_no_setting_about_dates_hides_an_edit(self):
        edited = self.repo / "a.txt"
        os.utime(edited, (1, 1))  # older than the index, or Git reads the file whatever its date says
        quiet = ("-c", "core.fsmonitor=false")
        _git(self.repo, *quiet, "config", "core.trustctime", "false")
        _git(self.repo, *quiet, "config", "core.checkStat", "minimal")
        _git(self.repo, *quiet, "update-index", "--refresh")
        time.sleep(1.1)  # Git compares whole seconds of the change time on some builds
        snapshots = set()
        for number, (text, unknown) in enumerate((("edit a\n", []), ("edit b\n", []), ("edit\0c\n", ["binary"]))):
            with self.subTest(text):
                edited.write_text(text)
                os.utime(edited, (1, 1))
                self.assertEqual(_git(self.repo, *quiet, "diff", "--name-only"), "", "Git sees the edit, so this test would prove nothing")
                receipt = self.root / f"receipt-{number}"
                code, output = self.command("check-ownership", self.declaration, "--repository", self.repo, "--source",
                                            f"u=worktree:{self.repo}", "--output", receipt)
                self.assertEqual(code, 0, output)
                snapshots.add(json.loads(output)["snapshot"])
                unit = next(unit for unit in json.loads(receipt.read_text())["units"] if unit["id"] == "u")
                self.assertEqual([entry["reason"] for entry in unit.get("unknown", [])], unknown)
                self.assertEqual(unit.get("declaredNotObserved", []), [])
                self.assertEqual(self.recovery(self.repo, f"worktree:{self.repo}"), "dirty")
        self.assertEqual(len(snapshots), 3)

    def test_a_marked_index_entry_leaves_open_what_is_uncommitted(self):
        quiet = ("-c", "core.fsmonitor=false")
        for mark in ("assume-unchanged", "skip-worktree"):
            with self.subTest(mark):
                _git(self.repo, *quiet, "update-index", f"--{mark}", "a.txt")
                (self.repo / "a.txt").write_text("edited\n")
                self.assertEqual(self.recovery(self.repo, f"worktree:{self.repo}"), "unobservable")
                _git(self.repo, *quiet, "update-index", f"--no-{mark}", "a.txt")
                self.assertEqual(self.recovery(self.repo, f"worktree:{self.repo}"), "dirty")
                (self.repo / "a.txt").write_text("base a\n")
        # What a sparse checkout left out is not there, so it holds no work.
        _git(self.repo, *quiet, "sparse-checkout", "set", "--no-cone", "/a.txt")
        self.assertFalse((self.repo / "b.txt").exists())
        self.assertEqual(self.recovery(self.repo, f"worktree:{self.repo}"), "untouched")
        (self.repo / "b.txt").write_text("edited\n")
        self.assertNotEqual(self.recovery(self.repo, f"worktree:{self.repo}"), "untouched")

    def check(self, name, *source):
        """The unit `u` and the changes of nobody in the receipt, or None after a refusal."""
        receipt = self.root / f"receipt-{name}"
        code, output = self.command("check-ownership", self.declaration, "--repository", self.repo, "--output", receipt, *source)
        self.assertEqual(code == 0, receipt.exists(), output)
        if code:
            self.assertEqual((code, json.loads(output)["errorCode"]), (2, "ERR-UNOBSERVABLE-SOURCE"))
            return None
        found = json.loads(receipt.read_text())
        return next(unit for unit in found["units"] if unit["id"] == "u"), found["unattributedWriters"]

    def test_no_receipt_for_a_working_tree_with_a_file_that_git_does_not_compare(self):
        quiet = ("-c", "core.fsmonitor=false")

        def ignored_by_a_setting():
            _git(self.repo, *quiet, "config", "core.ignoreStat", "true")
            _git(self.repo, *quiet, "checkout", "-q", "right")
            _git(self.repo, *quiet, "checkout", "-q", "main")
        marks = (("set", lambda: _git(self.repo, *quiet, "update-index", "--assume-unchanged", "b.txt")),
                 ("skip", lambda: _git(self.repo, *quiet, "update-index", "--skip-worktree", "b.txt")),
                 ("setting", ignored_by_a_setting))
        for name, mark in marks:
            with self.subTest(name):
                mark()
                (self.repo / "b.txt").write_text("outside the declaration\n")
                self.assertEqual(_git(self.repo, *quiet, "diff", "--name-only"), "", "Git sees the edit, so this proves nothing")
                for source in (("--source", f"u=worktree:{self.repo}"), ("--shared-tree", self.repo)):
                    self.assertIsNone(self.check(name, *source))
                    self.assertEqual(self.error.getvalue(),
                                     "worktree source has an index entry marked assume-unchanged or skip-worktree\n")
                self.assertIsNotNone(self.check(f"{name}-commit", "--source", "u=commit:right"))
                _git(self.repo, *quiet, "update-index", "--no-assume-unchanged", "b.txt")
                _git(self.repo, *quiet, "update-index", "--no-skip-worktree", "b.txt")
                unit, _ = self.check(f"{name}-taken-away", "--source", f"u=worktree:{self.repo}")
                self.assertEqual(unit["siblingAreaWrites"], [{"path": "b.txt", "ownerUnit": "other"}])
                (self.repo / "b.txt").write_text("base b\n")

    def test_a_sparse_checkout_gets_a_receipt_also_in_a_linked_working_tree(self):
        linked = self.root / "linked"
        _git(self.repo, "-c", "core.fsmonitor=false", "worktree", "add", "-q", "--detach", linked)
        for tree in (linked, self.repo):
            _git(tree, "-c", "core.fsmonitor=false", "sparse-checkout", "set", "--no-cone", "/a.txt")
            self.assertFalse((tree / "b.txt").exists())
            (tree / "a.txt").write_text("edited\n")
            unit, _ = self.check(f"sparse-{tree.name}", "--source", f"u=worktree:{tree}")
            self.assertEqual(unit, {"id": "u", "observation": "observed", "coverage": "complete"})

    def test_a_submodule_with_files_is_unknown_and_an_empty_one_is_not(self):
        library = self.root / "library"
        self.repository(library, {"s.txt": "library\n"})
        plain = ("-c", "core.fsmonitor=false", "-c", "protocol.file.allow=always")
        _git(self.repo, *plain, "submodule", "add", "-q", library.as_uri(), "sm")
        _git(self.repo, *plain, "commit", "-q", "-m", "add the submodule")
        linked = self.root / "linked"
        _git(self.repo, *plain, "worktree", "add", "-q", "--detach", linked)
        self.declare({"commit": _git(self.repo, "rev-parse", "HEAD")})
        (self.repo / "sm" / "s.txt").write_text("edited\n")
        for tree, unknown in ((self.repo, [{"path": "sm", "reason": "submodule"}]), (linked, [])):
            with self.subTest(tree.name):
                (tree / "a.txt").write_text("edited\n")
                unit, _ = self.check(f"unit-{tree.name}", "--source", f"u=worktree:{tree}")
                self.assertEqual((unit.get("unknown", []), unit["coverage"]), (unknown, "partial" if unknown else "complete"))
                _, unattributed = self.check(f"shared-{tree.name}", "--shared-tree", tree)
                self.assertEqual([entry["path"] for entry in unattributed], ["a.txt", *(entry["path"] for entry in unknown)])

    def test_a_submodule_that_a_file_replaced_is_in_the_receipt_once(self):
        library = self.root / "library"
        self.repository(library, {"s.txt": "library\n"})
        plain = ("-c", "core.fsmonitor=false", "-c", "protocol.file.allow=always")
        for name, commit in (("sm", True), ("staged", False)):  # one that the base has, and one that only the index has
            _git(self.repo, *plain, "submodule", "add", "-q", library.as_uri(), name)
            if commit:
                _git(self.repo, *plain, "commit", "-q", "-m", "add the submodule")
                self.declare({"commit": _git(self.repo, "rev-parse", "HEAD")})
        for name in ("sm", "staged"):
            shutil.rmtree(self.repo / name)
            (self.repo / name).write_text("a file\n")
        unit, _ = self.check("replaced", "--source", f"u=worktree:{self.repo}")
        self.assertEqual((unit["unknown"], unit["coverage"]), ([{"path": "sm", "reason": "unsupported"}], "partial"))
        self.assertEqual(unit["undeclaredWrites"], [".gitmodules", "staged"])
        _, unattributed = self.check("replaced-shared", "--shared-tree", self.repo)
        self.assertEqual([entry["path"] for entry in unattributed], [".gitmodules", "sm", "staged"])

    def test_neither_the_monitor_nor_a_hook_file_starts(self):
        (self.repo / "a.txt").write_text("changed\n")
        subprocess.run(["git", "-C", str(self.repo), "status"], capture_output=True, check=False)
        self.assertTrue(self.marker.exists(), "the settings start nothing, so this test would prove nothing")
        self.marker.unlink()
        source = ("--source", f"u=worktree:{self.repo}")
        for argv in (("check-ownership", self.declaration, "--repository", self.repo, *source, "--output", self.root / "receipt"),
                     ("report-recovery", self.declaration, "--repository", self.repo, *source),
                     ("audit-isolation", "--repository", self.repo)):
            with self.subTest(argv[0]):
                code, output = self.command(*argv)
                self.assertEqual(code, 0, output)
                self.assertFalse(self.marker.exists())
        self.assertIn('"observation": "observed"', (self.root / "receipt").read_text())

    def test_no_hook_file_starts_when_git_writes_the_index_again(self):
        _git(self.repo, "config", "--unset", "core.fsmonitor")  # it has the same marker
        source = ("--source", f"u=worktree:{self.repo}")

        dates = iter((1, 2, 3))  # each one differs from the date that Git wrote in the index before

        def only_the_date_differs():
            os.utime(self.repo / "a.txt", (0, next(dates)))
            self.marker.unlink(missing_ok=True)
        only_the_date_differs()
        _git(self.repo, "diff", self.base)
        self.assertTrue(self.marker.exists(), "Git starts no hook here, so this test would prove nothing")
        for argv in (("check-ownership", self.declaration, "--repository", self.repo, *source, "--output", self.root / "receipt"),
                     ("report-recovery", self.declaration, "--repository", self.repo, *source)):
            with self.subTest(argv[0]):
                only_the_date_differs()
                code, output = self.command(*argv)
                self.assertEqual(code, 0, output)
                self.assertFalse(self.marker.exists())

    def test_a_partial_clone_is_refused_until_its_objects_are_here(self):
        _git(self.repo, "config", "uploadpack.allowFilter", "true")
        clone = self.root / "partial"
        _git(self.root, "clone", "-q", "--filter=blob:none", self.repo.as_uri(), clone)
        given = (self.declaration, "--repository", clone, "--source", "u=commit:origin/right")
        code, output = self.command("check-ownership", *given, "--output", self.root / "refused")
        self.assertEqual(code, 2, output)
        self.assertFalse((self.root / "refused").exists())
        self.assertIn('"unknownReason": "unobservable"', self.command("report-recovery", *given)[1])
        _git(clone, "diff", "--numstat", self.base, "origin/right")  # Git fetches what this comparison needs
        code, output = self.command("check-ownership", *given, "--output", self.root / "receipt")
        self.assertEqual(code, 0, output)
        self.assertIn('"classification": "published"', self.command("report-recovery", *given)[1])

    def test_a_message_names_the_command_and_not_the_options_before_it(self):
        failed, late = git_adapter.GitCommandFailure("no"), subprocess.TimeoutExpired("git", 1)
        for budget, started, error in ((GitCommandBudget(temp_root=self.root), (git_adapter, "run_git"), failed),
                                       (None, (git_adapter.subprocess, "run"), late)):
            for options in ((), ("-c", "core.warnAmbiguousRefs=true")):
                with self.subTest(error=error, options=options), patch.object(*started, side_effect=error), \
                        self.assertRaisesRegex(git_adapter.InvalidGitAnalysis, "^Git observation failed: rev-parse"):
                    git_adapter._git_result(self.repo, *options, "rev-parse", "HEAD", budget=budget)

    def test_a_missing_object_is_not_fetched(self):
        _git(self.repo, "config", "remote.origin.url", f"ext::{self.tool}")
        _git(self.repo, "config", "remote.origin.promisor", "true")
        _git(self.repo, "config", "protocol.ext.allow", "always")
        name = _git(self.repo, "rev-parse", "right:b.txt")
        (self.repo / ".git" / "objects" / name[:2] / name[2:]).unlink()
        _git(self.repo, "-c", "core.fsmonitor=false", "checkout", "-q", "-b", "other")
        self.marker.unlink(missing_ok=True)
        older = {name: value for name, value in git_analysis_env.FIXED.items() if name != "GIT_NO_LAZY_FETCH"}
        for fixed in (git_analysis_env.FIXED, older):  # a Git before 2.45 does not know that setting
            with self.subTest(older=fixed is older), patch.object(git_analysis_env, "FIXED", fixed):
                code, output = self.command("check-ownership", self.declaration, "--repository", self.repo, "--source",
                                            "u=commit:right", "--output", self.root / "receipt")
                self.assertEqual(code, 2, output)
                self.assertFalse(self.marker.exists())

    def test_a_base_that_is_a_tag_and_a_branch_is_refused(self):
        _git(self.repo, "tag", "right", "main")
        for name, code in (("right", 2), ("refs/heads/right", 0), ("main", 0)):
            with self.subTest(name):
                self.declare({"ref": name})
                self.assertEqual(self.command("expand-ownership", self.declaration, "--repository", self.repo)[0], code)

    def test_a_tag_with_the_name_head_does_not_stop_a_working_tree(self):
        _git(self.repo, "update-ref", "refs/tags/HEAD", "right")
        self.assertEqual(git_adapter._resolve(self.repo, "HEAD"), self.base)


class HelperTests(unittest.TestCase):
    """The helpers of the laboratory, also when a program calls them without the command line, which cleans the search path.

    ``forecast_lab.git_fixture`` is not one of these: retained evidence binds the bytes of its module."""

    def test_a_relative_entry_of_the_search_path_is_not_used(self):
        with tempfile.TemporaryDirectory() as directory:
            marker, planted = Path(directory, "marker"), Path(directory, "git")
            planted.write_text(f"#!/bin/sh\necho ran >> '{marker}'\nexit 1\n")
            planted.chmod(0o755)
            inventory = tooling_fixtures.load_inventory(source_checkout=True)
            fixture = next(item for item in inventory.fixtures if item.definition["kind"] == "git-runtime")
            with contextlib.chdir(directory), patch.dict(os.environ, {"PATH": f".:{os.environ['PATH']}"}):
                tooling_fixtures.materialize_fixture(inventory, fixture.fixture_id, Path(directory, "made"))
                worker = SimpleNamespace(private_config=directory)
                for env in (utility_fixtures._environment(Path(directory)), forecast_worker.DockerCPUWorker._env(worker)):
                    self.assertTrue(all(os.path.isabs(entry) for entry in env["PATH"].split(os.pathsep)))
            self.assertFalse(marker.exists())

    def test_a_container_engine_in_the_current_directory_is_not_used(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.chdir(directory), \
                socket.socket(socket.AF_UNIX) as engine:
            engine.bind("engine.sock")
            checkpoint = Path(directory, "checkpoint").resolve()
            checkpoint.mkdir(0o700)
            changed = manifest()
            changed["checkpointDirectory"] = str(checkpoint)
            for name in changed["files"]:
                (checkpoint / name).write_bytes(b"synthetic")
                (checkpoint / name).chmod(0o600)
                changed["files"][name] = hashlib.sha256(b"synthetic").hexdigest()
            Path("docker").write_text("#!/bin/sh\n")
            Path("docker").chmod(0o755)
            worker = forecast_worker.DockerCPUWorker(changed, artifact_verifier=TestControlVerifier())
            worker.manifest["engineSocket"] = "engine.sock"  # the absolute path can be too long for a socket
            with patch.dict(os.environ, {"PATH": f".:{directory}/empty"}), \
                    self.assertRaisesRegex(ForecastError, "^docker-unavailable$"):
                worker._checkpoint(time.monotonic() + 2, threading.Event())

    def test_a_git_in_the_current_directory_is_not_started(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            repo, here, marker = root / "repo", root / "here", root / "marker"
            repo.mkdir()
            here.mkdir()
            (repo / "skill.md").write_text("seed\n")
            _git(repo, "init", "-q")
            _git(repo, "add", "skill.md")
            _git(repo, "-c", "user.name=Agent Braid Test", "-c", "user.email=test@example.invalid", "commit", "-q", "-m", "base")
            head = _git(repo, "rev-parse", "HEAD")
            (here / "git").write_text(f"#!/bin/sh\necho ran >> '{marker}'\nexit 1\n")
            (here / "git").chmod(0o755)
            seed = {"commit": head, "workingTree": False, "seedSkillSha256": hashlib.sha256(b"seed\n").hexdigest()}

            def refused(call, *args):
                with self.assertRaises(lightning_runner.RunnerError) as caught:
                    call(*args)
                return caught.exception.code

            with contextlib.chdir(here), patch.dict(os.environ, {"PATH": f".:{os.environ['PATH']}"}), \
                    patch.object(lightning_runner, "checkout_root", return_value=repo):
                for name, call, expected in (
                        ("plugin_registry._git", lambda: plugin_registry._git("-C", str(repo), "rev-parse", "HEAD").stdout,
                         head.encode() + b"\n"),
                        ("source_skill, final", lambda: lightning_arm.source_skill("final", "skill.md", repo)[1]["commit"], head),
                        ("source_skill, baseline", lambda: refused(lightning_arm.source_skill, "baseline", "skill.md", repo),
                         "config-shape"),
                        ("journaled_seed", lambda: lightning_arm.journaled_seed(repo, "skill.md", seed), "seed\n"),
                        ("build_pinned_plugin", lambda: refused(lightning_runner.build_pinned_plugin, "0" * 40, root / "work", root),
                         "source-unavailable")):
                    with self.subTest(name):
                        marker.unlink(missing_ok=True)
                        try:
                            self.assertEqual(call(), expected)
                        finally:
                            self.assertFalse(marker.exists(), "the planted program started")

    def test_the_copy_of_the_search_path_gives_the_same_answer(self):
        for value in ("", ".", ":/bin", ".:/bin::rel/bin:/usr/bin"):
            with self.subTest(value), patch.dict(os.environ, {"PATH": value}):
                self.assertEqual(lightning_runner._search_path(), git_analysis_env.absolute_search_path(value))

    def test_a_run_starts_no_ps_and_no_sandbox_exec_from_the_current_directory(self):
        # Both calls are refused early here, after the line that cleans the search path of the process
        calls = {"run": lambda: lightning_runner.run(None, {"rollout": {"parallel": 1}}, prompt_set="spec090-gate-a-twin"),
                 "run_lab_session": lambda: lightning_runner.run_lab_session(
                     None, "r1", None, arms={}, prompt_file="", blocks=[], prompt_set="", config={"rollout": {"parallel": 1}},
                     model=None)}
        for name, call in calls.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as directory:
                marker = Path(directory).resolve() / "marker"
                for program in ("ps", "sandbox-exec"):
                    Path(directory, program).write_text(f"#!/bin/sh\necho ran >> '{marker}'\n")
                    Path(directory, program).chmod(0o755)
                with contextlib.chdir(directory), patch.dict(os.environ, {"PATH": f".:{os.environ['PATH']}"}):
                    with self.assertRaises(lightning_runner.RunnerError) as caught:
                        call()
                    self.assertEqual(caught.exception.code, "owner-yes-missing")
                    self.assertTrue(lightning_hosts.process_list())
                    tool = lightning_hosts.OsSandbox([]).tool
                self.assertFalse(marker.exists(), "the planted ps started")
                self.assertTrue(tool is None or os.path.isabs(tool), tool)

    def test_a_host_in_the_current_directory_is_not_found(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "claude").write_text("#!/bin/sh\n")
            Path(directory, "claude").chmod(0o755)
            with contextlib.chdir(directory), patch.dict(os.environ, {"PATH": f".:{directory}/empty"}):
                self.assertIsNone(lightning_runner._host_binary("claude-code"))


class PipeTests(Fixture):
    def test_a_pipe_in_the_place_of_an_ignore_or_attributes_file_waits_no_longer_than_the_call(self):
        for name in (".gitignore", ".git/info/exclude", ".gitattributes", ".git/info/attributes"):
            with self.subTest(name):
                path = self.repo / name
                path.parent.mkdir(exist_ok=True)
                path.unlink(missing_ok=True)
                os.mkfifo(path)
                (self.repo / "a.txt").write_text("changed\n")
                with self.assertRaises(GitExecutionTimeout):
                    analyze_git_with_provenance(self.request({"kind": "worktree", "path": str(self.repo)}),
                                                budget=GitCommandBudget(temp_root=self.root, wall_seconds=2))
                path.unlink()


if __name__ == "__main__":
    unittest.main()
