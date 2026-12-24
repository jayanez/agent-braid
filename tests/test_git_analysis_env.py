# SPDX-License-Identifier: AGPL-3.0-only

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from agent_braid.git_adapter import InvalidGitAnalysis, analyze_git_with_provenance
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

    def test_repository_clean_filter_leaves_commit_sources_allowed(self):
        _git(self.repo, "config", "filter.probe.clean", str(self.script()))
        (self.repo / ".gitattributes").write_text("*.txt filter=probe\n")
        report, _ = analyze_git_with_provenance(self.request())
        self.assertEqual(report["interactions"][0]["classification"], "independent-candidate")
        self.assertFalse(self.marker.exists())

    def test_an_explicit_environment_is_used_as_given(self):
        env = analysis_environment()
        with patch("agent_braid.git_adapter.analysis_environment") as default:
            analyze_git_with_provenance(self.request(), env=env)
        default.assert_not_called()


if __name__ == "__main__":
    unittest.main()
