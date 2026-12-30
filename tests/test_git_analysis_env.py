# SPDX-License-Identifier: AGPL-3.0-only

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from agent_braid import cli, git_adapter, git_counterexamples, git_replay, system_one_verified_acquisition, tooling_capture
from agent_braid.git_adapter import InvalidGitAnalysis, analyze_git_with_provenance
from agent_braid import git_analysis_env
from agent_braid.git_analysis_env import analysis_environment


ROOT = Path(__file__).resolve().parents[1]


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], text=True, capture_output=True,
                          check=True).stdout


def _repository(path, files):
    path.mkdir()
    _git(path, "init", "-q", "-b", "main")
    _git(path, "config", "user.name", "Agent Braid Test")
    _git(path, "config", "user.email", "test@example.invalid")
    for name, content in files.items():
        (path / name).write_text(content)
    _git(path, "add", *files)
    _git(path, "commit", "-q", "-m", "base")
    return _git(path, "rev-parse", "HEAD").strip()


class AnalysisEnvironmentTests(unittest.TestCase):
    def test_no_command_starts_a_git_of_the_current_directory(self):
        with tempfile.TemporaryDirectory() as place:
            root = Path(place).resolve()
            commit = _repository(root / "repo", {"a": "a\n"})
            marker, planted = root / "ran", root / "repo" / "git"
            planted.write_text(f"#!/bin/sh\n: > '{marker}'\nexit 1\n")
            planted.chmod(0o755)
            request = root / "request.json"
            request.write_text(json.dumps({"gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(root / "repo"),
                                           "baseRevision": commit, "operations": [
                {"instanceId": name, "attemptId": name, "dependencies": [], "uncertainPaths": [],
                 "source": {"kind": "commit", "revision": commit}} for name in ("one", "two")]}))
            command = [sys.executable, "-m", "agent_braid", "analyze-git", str(request), "--provenance-output", str(root / "p.json")]
            done = subprocess.run(command, cwd=root / "repo", capture_output=True, text=True, env={
                "PATH": ".:" + os.environ["PATH"], "HOME": str(root), "PYTHONPATH": str(Path(__file__).resolve().parents[1])})
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertFalse(marker.exists())

    def test_the_command_line_cleans_the_search_path_for_what_it_starts(self):
        """The analysis cleans its own, so the test above does not hold this line."""
        with tempfile.TemporaryDirectory() as place, patch.dict(os.environ, {"PATH": ".:/usr/bin::/bin"}), \
                contextlib.redirect_stderr(io.StringIO()):
            cli.main(["analyze-git", f"{place}/missing.json", "--provenance-output", f"{place}/p.json"])
            self.assertEqual(os.environ["PATH"], "/usr/bin:/bin")

    def test_no_private_environment_keeps_a_relative_entry_of_the_search_path(self):
        """The servers that do not start through ``cli.main`` use them for ``analyze`` and ``prepare``."""
        with tempfile.TemporaryDirectory() as place, patch.dict(os.environ, {"PATH": ".:/usr/bin::bin:/bin"}):
            for made in (git_replay._sanitized_environment(Path(place) / "home"), system_one_verified_acquisition._env()):
                self.assertEqual(made["PATH"], "/usr/bin:/bin")
            script = "import os; print(os.environ['PATH'])"
            done = git_counterexamples._run_supervised([sys.executable, "-c", script], b"", 20)
            self.assertEqual(done["stdout"].decode().strip(), "/usr/bin:/bin")
            with patch.object(git_adapter.subprocess, "run", side_effect=OSError) as run, \
                    self.assertRaises(tooling_capture.CaptureAdmissionError):
                tooling_capture._git_head(Path(place))
            self.assertEqual(run.call_args.kwargs["env"]["PATH"], "/usr/bin:/bin")

    def test_only_allowlisted_variables_are_inherited(self):
        inherited = {
            "PATH": "/usr/bin:/bin", "HOME": "/somewhere/else", "XDG_CONFIG_HOME": "/somewhere/xdg",
            "GIT_DIR": "/other/.git", "GIT_WORK_TREE": "/other", "GIT_INDEX_FILE": "/other/index",
            "GIT_OBJECT_DIRECTORY": "/other/objects", "GIT_EXTERNAL_DIFF": "/bin/false",
            "GIT_CONFIG_PARAMETERS": "'core.fsmonitor=/bin/false'", "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "core.fsmonitor", "GIT_CONFIG_VALUE_0": "/bin/false",
            "GIT_SSH_COMMAND": "/bin/false", "UNRELATED": "value",
        }
        with patch.dict(os.environ, inherited, clear=True):
            env = analysis_environment()
        self.assertEqual(env["PATH"], "/usr/bin:/bin")
        for value, kept in ((".:/usr/bin", "/usr/bin"), (":/usr/bin:", "/usr/bin"), ("bin:/usr/bin:../x:/bin", "/usr/bin:/bin"),
                            ("", os.defpath), (".", os.defpath)):
            with self.subTest(value), patch.dict(os.environ, {"PATH": value}, clear=True):
                self.assertEqual(analysis_environment()["PATH"], kept)
        for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                     "GIT_EXTERNAL_DIFF", "GIT_CONFIG_PARAMETERS", "GIT_SSH_COMMAND", "UNRELATED"):
            self.assertNotIn(name, env)
        self.assertEqual(env["HOME"], os.devnull)
        self.assertEqual(env["XDG_CONFIG_HOME"], os.devnull)
        self.assertEqual(env["GIT_CONFIG_GLOBAL"], os.devnull)
        self.assertEqual(env["GIT_CONFIG_NOSYSTEM"], "1")
        self.assertEqual(env["GIT_LITERAL_PATHSPECS"], "1")
        self.assertEqual(env["GIT_NO_REPLACE_OBJECTS"], "1")
        self.assertEqual(env["GIT_NO_LAZY_FETCH"], "1")
        self.assertEqual(env["GIT_OPTIONAL_LOCKS"], "0")
        count = int(env["GIT_CONFIG_COUNT"])
        config = {env[f"GIT_CONFIG_KEY_{index}"]: env[f"GIT_CONFIG_VALUE_{index}"]
                  for index in range(count)}
        self.assertEqual(config["core.fsmonitor"], "false")
        self.assertEqual(config["core.hooksPath"], os.devnull)
        self.assertEqual(config["core.attributesFile"], os.devnull)
        self.assertEqual({name for name in env if name.startswith("GIT_CONFIG_KEY_")},
                         {f"GIT_CONFIG_KEY_{index}" for index in range(count)})

    def test_each_call_returns_a_fresh_mapping(self):
        first = analysis_environment()
        first["GIT_DIR"] = "/other/.git"
        self.assertNotIn("GIT_DIR", analysis_environment())


class InheritedEnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name).resolve()
        self.repo = self.root / "repo"
        self.base = _repository(self.repo, {"a.txt": "base a\n", "b.txt": "base b\n"})
        self.left = self.branch("left", "a.txt", "left\n")
        self.right = self.branch("right", "b.txt", "right\n")
        self.other = self.root / "other"
        _repository(self.other, {"zzz.txt": "other\n"})
        self.marker = self.root / "marker"

    def tearDown(self):
        self.temporary.cleanup()

    def branch(self, name, path, content):
        _git(self.repo, "checkout", "-q", "-b", name, self.base)
        (self.repo / path).write_text(content)
        _git(self.repo, "add", path)
        _git(self.repo, "commit", "-q", "-m", name)
        commit = _git(self.repo, "rev-parse", "HEAD").strip()
        _git(self.repo, "checkout", "-q", "main")
        return commit

    def request(self, left=None, right=None):
        return {
            "gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(self.repo),
            "baseRevision": "main",
            "operations": [
                {"instanceId": "left", "attemptId": "left-1",
                 "source": left or {"kind": "commit", "revision": "left"},
                 "dependencies": [], "uncertainPaths": []},
                {"instanceId": "right", "attemptId": "right-1",
                 "source": right or {"kind": "commit", "revision": "right"},
                 "dependencies": [], "uncertainPaths": []},
            ],
        }

    def redirect(self):
        return {"GIT_DIR": str(self.other / ".git"), "GIT_WORK_TREE": str(self.other),
                "GIT_INDEX_FILE": str(self.other / ".git" / "index")}

    def script(self, name="tool.sh"):
        path = self.root / name
        path.write_text(f"#!/bin/sh\necho ran >> '{self.marker}'\ncat\n")
        path.chmod(0o755)
        return path

    def test_inherited_git_dir_work_tree_and_index_do_not_redirect_the_analysis(self):
        expected = analyze_git_with_provenance(self.request())
        self.assertEqual(expected[1]["baseCommit"], self.base)
        with patch.dict(os.environ, self.redirect()):
            observed = analyze_git_with_provenance(self.request())
        self.assertEqual(observed, expected)
        self.assertEqual([item["resolvedSource"] for item in observed[1]["operations"]],
                         [self.left, self.right])

    def test_inherited_git_variables_do_not_redirect_a_worktree_source(self):
        (self.repo / "a.txt").write_text("edited in the worktree\n")
        request = self.request(left={"kind": "worktree", "path": str(self.repo)})
        index = (self.repo / ".git" / "index").read_bytes()
        with patch.dict(os.environ, self.redirect()):
            _, provenance = analyze_git_with_provenance(request)
        self.assertEqual(provenance["operations"][0]["changes"], [{"status": "M", "path": "a.txt"}])
        self.assertEqual((self.repo / ".git" / "index").read_bytes(), index)

    def test_cli_ignores_inherited_git_variables(self):
        request = self.root / "request.json"
        request.write_text(json.dumps(self.request()))
        provenance = self.root / "provenance.json"
        result = subprocess.run(
            [sys.executable, "-m", "agent_braid", "analyze-git", str(request),
             "--provenance-output", str(provenance)],
            cwd=ROOT, capture_output=True, text=True, env={**os.environ, **self.redirect()},
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(provenance.read_text())["baseCommit"], self.base)

    def test_user_level_clean_filter_and_external_diff_do_not_run(self):
        home = self.root / "home"
        home.mkdir()
        tool = self.script()
        (home / ".gitconfig").write_text(
            f"[filter \"probe\"]\n\tclean = {tool}\n[diff]\n\texternal = {tool}\n"
            f"[core]\n\tfsmonitor = {tool}\n"
        )
        (self.repo / ".gitattributes").write_text("*.txt filter=probe\n")
        (self.repo / "a.txt").write_text("edited in the worktree\n")
        request = self.request(left={"kind": "worktree", "path": str(self.repo)})
        with patch.dict(os.environ, {"HOME": str(home), "GIT_EXTERNAL_DIFF": str(tool)}):
            os.environ.pop("GIT_CONFIG_GLOBAL", None)
            os.environ.pop("XDG_CONFIG_HOME", None)
            report, provenance = analyze_git_with_provenance(request)
        self.assertFalse(self.marker.exists())
        self.assertIn({"status": "M", "path": "a.txt"}, provenance["operations"][0]["changes"])
        self.assertFalse(report["executionAuthorization"])

    def test_repository_fsmonitor_does_not_run(self):
        _git(self.repo, "config", "core.fsmonitor", str(self.script()))
        (self.repo / "a.txt").write_text("edited in the worktree\n")
        analyze_git_with_provenance(self.request(left={"kind": "worktree", "path": str(self.repo)}))
        self.assertFalse(self.marker.exists())

    def test_repository_clean_filter_refuses_a_worktree_source_with_its_reason(self):
        _git(self.repo, "config", "filter.probe.clean", str(self.script()))
        (self.repo / ".gitattributes").write_text("*.txt filter=probe\n")
        (self.repo / "a.txt").write_text("edited in the worktree\n")
        request = self.request(left={"kind": "worktree", "path": str(self.repo)})
        with self.assertRaisesRegex(InvalidGitAnalysis, "clean or process filter") as caught:
            analyze_git_with_provenance(request)
        self.assertEqual(caught.exception.pointer, "/operations/0/source/path")
        self.assertNotIn(str(self.repo), str(caught.exception))
        self.assertFalse(self.marker.exists())

    def test_repository_process_filter_refuses_a_worktree_source(self):
        _git(self.repo, "config", "filter.probe.process", str(self.script()))
        (self.repo / ".gitattributes").write_text("*.txt filter=probe\n")
        (self.repo / "a.txt").write_text("edited in the worktree\n")
        request = self.request(left={"kind": "worktree", "path": str(self.repo)})
        with self.assertRaisesRegex(InvalidGitAnalysis, "clean or process filter"):
            analyze_git_with_provenance(request)
        self.assertFalse(self.marker.exists())

    def test_a_clean_filter_of_a_submodule_does_not_run(self):
        library = self.root / "library"
        _repository(library, {"s.txt": "library\n"})
        _git(self.repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q",
             library.as_uri(), "sm")
        _git(self.repo, "commit", "-q", "-m", "add the submodule")
        submodule = self.repo / "sm"
        _git(submodule, "config", "filter.probe.clean", str(self.script()))
        (submodule / ".gitattributes").write_text("*.txt filter=probe\n")
        (submodule / "s.txt").write_text("LIBRARY\n")  # same size: Git has to read the content
        request = self.request(left={"kind": "worktree", "path": str(self.repo)})
        request["baseRevision"] = self.base
        report, provenance = analyze_git_with_provenance(request)
        self.assertFalse(self.marker.exists())
        self.assertIn({"status": "B", "path": "sm"}, provenance["operations"][0]["changes"])
        self.assertEqual(report["interactions"][0]["classification"], "unknown")
        self.assertIn(git_adapter.WORKTREE_LIMIT, report["limits"])
        self.assertIn(git_adapter.USER_CONFIGURATION_LIMIT, report["limits"])
        # The submodule sentence holds in any environment; the other describes the default one only.
        report, _ = analyze_git_with_provenance(request, env=analysis_environment())
        self.assertIn(git_adapter.WORKTREE_LIMIT, report["limits"])
        self.assertNotIn(git_adapter.USER_CONFIGURATION_LIMIT, report["limits"])
        self.assertFalse(self.marker.exists())
        # The gitlink itself is still compared: a submodule at another commit is a change.
        _git(self.repo, "branch", "later")
        # Plumbing only: "git commit" would run the filter itself.
        moved = _git(submodule, "-c", "user.name=T", "-c", "user.email=t@example.invalid",
                     "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "moved").strip()
        _git(submodule, "update-ref", "HEAD", moved)
        request = self.request(left={"kind": "worktree", "path": str(self.repo)},
                               right={"kind": "commit", "revision": "later"})
        _, provenance = analyze_git_with_provenance(request)
        self.assertEqual(provenance["operations"][0]["changes"], [{"status": "B", "path": "sm"}])
        self.assertFalse(self.marker.exists())

    def test_commit_sources_carry_no_working_tree_limit(self):
        for env in (None, analysis_environment()):
            report, _ = analyze_git_with_provenance(self.request(), env=env)
            self.assertNotIn(git_adapter.WORKTREE_LIMIT, report["limits"])
            self.assertNotIn(git_adapter.USER_CONFIGURATION_LIMIT, report["limits"])

    def test_the_two_working_tree_sentences_say_different_things(self):
        self.assertIn("submodule", git_adapter.WORKTREE_LIMIT)
        self.assertNotIn("user", git_adapter.WORKTREE_LIMIT)
        self.assertIn("user Git configuration", git_adapter.USER_CONFIGURATION_LIMIT)
        self.assertNotIn("submodule", git_adapter.USER_CONFIGURATION_LIMIT)

    def test_repository_clean_filter_leaves_commit_sources_allowed(self):
        _git(self.repo, "config", "filter.probe.clean", str(self.script()))
        (self.repo / ".gitattributes").write_text("*.txt filter=probe\n")
        report, _ = analyze_git_with_provenance(self.request())
        self.assertEqual(report["interactions"][0]["classification"], "independent-candidate")
        self.assertFalse(self.marker.exists())

    def test_an_explicit_environment_is_used_and_closed(self):
        env = analysis_environment()
        with patch("agent_braid.git_adapter.analysis_environment") as default:
            analyze_git_with_provenance(self.request(), env=env)
        default.assert_not_called()
        _git(self.repo, "config", "core.fsmonitor", str(self.script()))
        (self.repo / "a.txt").write_text("edited in the worktree\n")
        env = {"PATH": os.environ["PATH"], "HOME": str(self.root)}  # nothing in it turns the monitor off
        analyze_git_with_provenance(self.request(left={"kind": "worktree", "path": str(self.repo)}), env=env)
        self.assertFalse(self.marker.exists())


class UserIgnoreFileTests(unittest.TestCase):
    """Two working trees with disjoint edits and one file that only the user's ignore file ignores."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name).resolve()
        self.repo = self.root / "repo"
        self.base = _repository(self.repo, {"a.txt": "base a\n", "b.txt": "base b\n"})
        self.trees = []
        for name, path in (("left", "a.txt"), ("right", "b.txt")):
            tree = self.root / name
            _git(self.repo, "worktree", "add", "-q", "-b", name, str(tree), self.base)
            (tree / path).write_text(f"{name}\n")
            (tree / ".DS_Store").write_text(f"finder data of {name}\n")
            self.trees.append(tree)
        self.home = self.root / "home"
        self.home.mkdir()

    def tearDown(self):
        self.temporary.cleanup()

    def analyze(self, env=None, with_report=False):
        request = {
            "gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(self.repo),
            "baseRevision": "main",
            "operations": [
                {"instanceId": tree.name, "attemptId": f"{tree.name}-1",
                 "source": {"kind": "worktree", "path": str(tree)},
                 "dependencies": [], "uncertainPaths": []}
                for tree in self.trees
            ],
        }
        with patch.dict(os.environ, {"HOME": str(self.home), "GIT_DIR": str(self.root / "none")}):
            os.environ.pop("GIT_CONFIG_GLOBAL", None)
            os.environ.pop("XDG_CONFIG_HOME", None)
            report, provenance = analyze_git_with_provenance(request, env=env)
        paths = [sorted(change["path"] for change in operation["changes"])
                 for operation in provenance["operations"]]
        result = report["interactions"][0]["classification"], paths
        return (report, result) if with_report else result

    def test_without_a_user_ignore_file_the_shared_file_is_a_conflict(self):
        self.assertEqual(self.analyze(), ("conflicting", [[".DS_Store", "a.txt"], [".DS_Store", "b.txt"]]))

    def test_the_configured_user_ignore_file_is_applied(self):
        (self.home / "ignore-list").write_text(".DS_Store\n")
        (self.home / ".gitconfig").write_text("[core]\n\texcludesFile = ~/ignore-list\n")
        self.assertEqual(self.analyze(), ("independent-candidate", [["a.txt"], ["b.txt"]]))

    def test_an_ignore_file_named_in_an_included_configuration_file_is_applied(self):
        (self.home / "ignore-list").write_text(".DS_Store\n")
        (self.home / "extra.gitconfig").write_text("[core]\n\texcludesFile = ~/ignore-list\n")
        (self.home / ".gitconfig").write_text("[include]\n\tpath = extra.gitconfig\n")
        self.assertEqual(self.analyze(), ("independent-candidate", [["a.txt"], ["b.txt"]]))

    def test_an_ignore_file_named_in_a_conditionally_included_file_is_not_applied(self):
        # Git applies it inside the repository; the lookup runs outside, where "gitdir:" has
        # nothing to match. The known difference is pinned: the file is reported as a change.
        (self.home / "ignore-list").write_text(".DS_Store\n")
        (self.home / "extra.gitconfig").write_text("[core]\n\texcludesFile = ~/ignore-list\n")
        (self.home / ".gitconfig").write_text(
            f"[includeIf \"gitdir:{self.root.as_posix()}/\"]\n\tpath = extra.gitconfig\n")
        inside = subprocess.run(
            ["git", "-C", str(self.trees[0]), "config", "--type=path", "--get", "core.excludesFile"],
            env={"PATH": os.environ["PATH"], "HOME": str(self.home), "GIT_CONFIG_NOSYSTEM": "1"},
            capture_output=True, text=True, check=False)
        self.assertEqual(inside.stdout.strip(), str(self.home / "ignore-list"), inside.stderr)
        with patch.dict(os.environ, {"HOME": str(self.home)}):
            os.environ.pop("GIT_CONFIG_GLOBAL", None)
            os.environ.pop("XDG_CONFIG_HOME", None)
            self.assertIsNone(git_analysis_env.user_excludes_file())
        self.assertEqual(self.analyze(), ("conflicting", [[".DS_Store", "a.txt"], [".DS_Store", "b.txt"]]))

    def test_a_git_that_does_not_start_leaves_no_user_ignore_file(self):
        with patch.object(git_analysis_env, "run_git", side_effect=git_analysis_env.GitProcessStartFailure("no")):
            self.assertIsNone(git_analysis_env.user_excludes_file())

    def test_a_caller_environment_gets_no_user_ignore_file_and_no_user_configuration_limit(self):
        (self.home / "ignore-list").write_text(".DS_Store\n")
        (self.home / ".gitconfig").write_text("[core]\n\texcludesFile = ~/ignore-list\n")
        report, (classification, paths) = self.analyze(env=analysis_environment(), with_report=True)
        self.assertEqual((classification, paths), ("conflicting", [[".DS_Store", "a.txt"], [".DS_Store", "b.txt"]]))
        self.assertIn(git_adapter.WORKTREE_LIMIT, report["limits"])
        self.assertNotIn(git_adapter.USER_CONFIGURATION_LIMIT, report["limits"])
        # The same request without an environment: the ignore file is applied and the limit says so.
        report, (classification, paths) = self.analyze(with_report=True)
        self.assertEqual((classification, paths), ("independent-candidate", [["a.txt"], ["b.txt"]]))
        self.assertIn(git_adapter.WORKTREE_LIMIT, report["limits"])
        self.assertIn(git_adapter.USER_CONFIGURATION_LIMIT, report["limits"])

    def test_the_default_user_ignore_file_is_applied(self):
        (self.home / ".config" / "git").mkdir(parents=True)
        (self.home / ".config" / "git" / "ignore").write_text(".DS_Store\n")
        self.assertEqual(self.analyze(), ("independent-candidate", [["a.txt"], ["b.txt"]]))

    def test_a_repository_ignore_rule_still_overrides_the_user_ignore_file(self):
        (self.home / ".config" / "git").mkdir(parents=True)
        (self.home / ".config" / "git" / "ignore").write_text(".DS_Store\n")
        (self.repo / ".git" / "info" / "exclude").write_text("!.DS_Store\n")
        self.assertEqual(self.analyze()[0], "conflicting")

    def test_a_repository_excludes_file_replaces_the_user_ignore_file(self):
        (self.home / ".config" / "git").mkdir(parents=True)
        (self.home / ".config" / "git" / "ignore").write_text(".DS_Store\n")
        (self.root / "empty-list").write_text("")
        _git(self.repo, "config", "core.excludesFile", str(self.root / "empty-list"))
        self.assertEqual(self.analyze()[0], "conflicting")

    def test_user_configuration_is_read_for_the_ignore_file_only(self):
        marker = self.root / "marker"
        tool = self.root / "tool.sh"
        tool.write_text(f"#!/bin/sh\necho ran >> '{marker}'\ncat\n")
        tool.chmod(0o755)
        (self.home / "ignore-list").write_text(".DS_Store\n")
        (self.home / ".gitconfig").write_text(
            f"[core]\n\texcludesFile = ~/ignore-list\n\tfsmonitor = {tool}\n"
            f"[filter \"probe\"]\n\tclean = {tool}\n[diff]\n\texternal = {tool}\n")
        for tree in self.trees:
            (tree / ".gitattributes").write_text("*.txt filter=probe\n")
        self.assertEqual(self.analyze()[1], [[".gitattributes", "a.txt"], [".gitattributes", "b.txt"]])
        self.assertFalse(marker.exists())

    def test_the_question_for_the_user_ignore_file_starts_no_git_of_the_current_directory(self):
        """Asked directly: ``cli.main`` cleans the search path too, and would hide it."""
        marker, planted = self.root / "ran", self.root / "git"
        planted.write_text(f"#!/bin/sh\n: > '{marker}'\nexit 1\n")
        planted.chmod(0o755)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)
        with patch.dict(os.environ, {"PATH": ".:" + os.environ["PATH"]}):
            git_analysis_env.user_excludes_file()
        self.assertFalse(marker.exists())

    def test_no_home_means_no_user_ignore_file(self):
        with patch.dict(os.environ, {"PATH": os.environ["PATH"]}, clear=True):
            self.assertIsNone(git_analysis_env.user_excludes_file())
        with patch.dict(os.environ, {"HOME": str(self.home)}):
            os.environ.pop("GIT_CONFIG_GLOBAL", None)
            os.environ.pop("XDG_CONFIG_HOME", None)
            self.assertIsNone(git_analysis_env.user_excludes_file())


if __name__ == "__main__":
    unittest.main()
