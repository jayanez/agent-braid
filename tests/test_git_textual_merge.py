# SPDX-License-Identifier: AGPL-3.0-only

from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from agent_braid import git_textual_merge
from agent_braid.git_process import (
    GitCommandResult, GitExecutionCancelled, GitExecutionTimeout,
)
from agent_braid.git_textual_merge import TextualMerge


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], text=True, capture_output=True,
                          check=True).stdout


class TextualMergeTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name).resolve()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        _git(self.repo, "init", "-q", "-b", "main")
        _git(self.repo, "config", "user.name", "Agent Braid Test")
        _git(self.repo, "config", "user.email", "test@example.invalid")
        (self.repo / "a.txt").write_text("base a\n")
        (self.repo / "b.txt").write_text("base b\n")
        _git(self.repo, "add", "a.txt", "b.txt")
        _git(self.repo, "commit", "-q", "-m", "base")
        self.base = _git(self.repo, "rev-parse", "HEAD").strip()
        self.left = self.branch("left", "a.txt", "left\n")
        self.right = self.branch("right", "b.txt", "right\n")
        self.clash = self.branch("clash", "a.txt", "clash\n")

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

    def objects(self):
        return sorted(str(path.relative_to(self.repo)) for path in (self.repo / ".git").rglob("*"))

    def test_clean_and_conflicting_merges_are_told_apart(self):
        with TextualMerge(self.repo) as merge:
            self.assertEqual(merge.merge(self.left, self.right), {"status": "clean"})
            self.assertEqual(merge.merge(self.left, self.clash), {"status": "conflict"})
            self.assertEqual(merge.merge(self.clash, self.left), {"status": "conflict"})

    def test_nothing_is_written_to_the_repository(self):
        before = self.objects()
        status = _git(self.repo, "status", "--porcelain=v1")
        with TextualMerge(self.repo) as merge:
            scratch = merge.scratch
            self.assertEqual(merge.merge(self.left, self.clash)["status"], "conflict")
            self.assertEqual(merge.merge(self.left, self.right)["status"], "clean")
            self.assertTrue(any((scratch / "objects").glob("[0-9a-f][0-9a-f]/*")))
        self.assertFalse(scratch.exists())
        self.assertEqual(self.objects(), before)
        self.assertEqual(_git(self.repo, "status", "--porcelain=v1"), status)

    def test_a_repository_merge_driver_does_not_run(self):
        marker = self.root / "marker"
        driver = self.root / "driver.sh"
        driver.write_text(f"#!/bin/sh\necho ran >> '{marker}'\nexit 0\n")
        driver.chmod(0o755)
        _git(self.repo, "config", "merge.probe.driver", f"{driver} %O %A %B")
        (self.repo / ".gitattributes").write_text("*.txt merge=probe\n")
        _git(self.repo, "add", ".gitattributes")
        _git(self.repo, "commit", "-q", "-m", "attributes")
        base = _git(self.repo, "rev-parse", "HEAD").strip()
        tips = []
        for name in ("one", "two"):
            _git(self.repo, "checkout", "-q", "-b", name, base)
            (self.repo / "a.txt").write_text(name + "\n")
            _git(self.repo, "commit", "-q", "-am", name)
            tips.append(_git(self.repo, "rev-parse", "HEAD").strip())
        _git(self.repo, "checkout", "-q", "main")
        with TextualMerge(self.repo) as merge:
            # The driver would report success; without it the two edits conflict.
            self.assertEqual(merge.merge(*tips), {"status": "conflict"})
        self.assertFalse(marker.exists())

    def test_an_unexpected_exit_code_is_unavailable_never_clean(self):
        with TextualMerge(self.repo) as merge:
            self.assertEqual(merge.merge(self.left, "f" * 40),
                             {"status": "unavailable", "reason": "git-failed"})
            self.assertEqual(merge.merge(self.left, "main"),
                             {"status": "unavailable", "reason": "invalid-commit"})
        for code, stdout in ((0, b""), (0, b"not an object id\n"), (2, self.left.encode() + b"\n"),
                             (129, b""), (-9, b"")):
            with self.subTest(code=code, stdout=stdout), TextualMerge(self.repo) as merge:
                with patch.object(git_textual_merge, "run_git",
                                  return_value=GitCommandResult(stdout, b"", code)):
                    self.assertEqual(merge.merge(self.left, self.right),
                                     {"status": "unavailable", "reason": "git-failed"})

    def test_git_older_than_2_38_is_unavailable(self):
        with patch.object(git_textual_merge, "_git_version", return_value=(2, 37, 9)):
            with TextualMerge(self.repo) as merge:
                self.assertEqual(merge.merge(self.left, self.right),
                                 {"status": "unavailable", "reason": "git-too-old"})

    def test_a_timeout_is_unavailable_and_a_cancellation_propagates(self):
        with TextualMerge(self.repo) as merge:
            with patch.object(git_textual_merge, "run_git", side_effect=GitExecutionTimeout("slow")):
                self.assertEqual(merge.merge(self.left, self.right),
                                 {"status": "unavailable", "reason": "timeout"})
        with TextualMerge(self.repo, wall_seconds=0.0) as merge:
            self.assertEqual(merge.merge(self.left, self.right),
                             {"status": "unavailable", "reason": "timeout"})
        cancel = threading.Event()
        with TextualMerge(self.repo, cancel_event=cancel) as merge:
            cancel.set()
            with self.assertRaises(GitExecutionCancelled):
                merge.merge(self.left, self.right)

    def test_merges_beyond_the_limit_are_unavailable(self):
        with TextualMerge(self.repo, max_merges=1) as merge:
            self.assertEqual(merge.merge(self.left, self.right), {"status": "clean"})
            self.assertEqual(merge.merge(self.right, self.left), {"status": "clean"})
            self.assertEqual(merge.merge(self.left, self.clash),
                             {"status": "unavailable", "reason": "merge-limit"})

    def test_a_large_file_that_both_sides_changed_is_not_merged(self):
        """The size counts in either side and in the base, and only where Git would merge the content."""
        lines = [f"line {number}\n" for number in range(200)]
        self.base = self.branch("grown", "a.txt", "".join(lines))
        top = self.branch("top", "a.txt", "".join(["top\n", *lines[1:]]))
        end = self.branch("end", "a.txt", "".join([*lines[:-1], "end\n"]))
        cut, less = self.branch("cut", "a.txt", "cut\n"), self.branch("less", "a.txt", "less\n")  # large only in the base
        large = {"status": "unavailable", "reason": "file-too-large"}
        elsewhere = self.branch("elsewhere", "b.txt", "elsewhere\n")
        for limit, both, one in ((1000, large, "clean"), (10_000, {"status": "clean"}, "clean")):
            with self.subTest(limit=limit), patch.object(git_textual_merge, "FILE_BYTES", limit), \
                    patch.object(git_textual_merge, "run_git", wraps=git_textual_merge.run_git) as commands, \
                    TextualMerge(self.repo) as merge:
                self.assertEqual(merge.merge(top, end), both)
                self.assertEqual(any("merge-tree" in call.args[1] for call in commands.call_args_list), both != large)
                self.assertEqual(merge.merge(cut, less), large if both == large else {"status": "conflict"})
                self.assertEqual(merge.merge(top, elsewhere)["status"], one)  # taken whole from one side
        # A side that renames the file still has its content merged.
        _git(self.repo, "checkout", "-q", "-b", "renames", self.base)
        _git(self.repo, "mv", "a.txt", "moved.txt")
        _git(self.repo, "commit", "-q", "-m", "renames")
        renames = _git(self.repo, "rev-parse", "HEAD").strip()
        with patch.object(git_textual_merge, "FILE_BYTES", 1000), TextualMerge(self.repo) as merge:
            self.assertEqual(merge.merge(renames, top), large)

    def test_a_large_new_file_that_meets_another_one_through_a_renamed_directory_is_not_merged(self):
        """Git moves the new file of one side into the directory that the other side renamed, and merges two contents."""
        def commit(name, start, files, *command):
            _git(self.repo, "checkout", "-q", "-b", name, start)
            if command:
                _git(self.repo, *command)
            for path, content in files.items():
                (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
                (self.repo / path).write_text(content)
            _git(self.repo, "add", "-A")
            _git(self.repo, "commit", "-q", "-m", name)
            return _git(self.repo, "rev-parse", "HEAD").strip()

        big, move = "line\n" * 400, ("mv", "x", "y")
        base = commit("before", self.base, {"x/one": "one\n" * 9, "x/two": "two\n" * 9})
        adds = commit("adds", base, {"x/new": big})
        large = {"status": "unavailable", "reason": "file-too-large"}
        moves = {"both": commit("moves", base, {"y/new": big + "end\n"}, *move),
                 "one": commit("moves-small", base, {"y/new": "small\n"}, *move)}
        for name, side in moves.items():
            with self.subTest(large=name), TextualMerge(self.repo) as merge:
                self.assertEqual(merge.merge(side, adds), {"status": "conflict"})  # the two contents did meet
            for pair in ((side, adds), (adds, side)):
                with self.subTest(large=name, first=pair[0] == side), patch.object(git_textual_merge, "FILE_BYTES", 1000), \
                        TextualMerge(self.repo) as merge:
                    self.assertEqual(merge.merge(*pair), large)
        # A large file that meets no other one stays without a limit: another last name, the same new file, nothing moved.
        alone = commit("alone", base, {"y/other": "small\n"}, *move)
        same = [commit(name, base, {"z/new": big, **more}, *command)
                for name, more, command in (("same-1", {}, move), ("same-2", {"b.txt": "changed\n"}, ()))]
        apart = commit("apart", base, {"w/new": "small\n"})
        with patch.object(git_textual_merge, "FILE_BYTES", 1000), TextualMerge(self.repo) as merge:
            for left, right in ((alone, adds), same, (apart, adds)):
                self.assertNotEqual(merge.merge(left, right), large)

    def test_thousands_of_files_with_one_last_name_take_little_time_and_can_be_cancelled(self):
        def side(letter, count, status="A"):
            return {f"{letter}{number}/index.js".encode(): f":0 1 {letter} {number} {status}".encode() for number in range(count)}
        with TextualMerge(self.repo) as merge:
            one, other = side("a", 20_000), side("b", 20_000)
            start = time.monotonic()
            self.assertEqual(merge._namesakes(one, other), {*one.values(), *other.values()})
            self.assertLess(time.monotonic() - start, 5)  # 15 s when each file was compared with all of the others
            same, changed, gone = side("a", 1), side("b", 1, "M"), side("b", 9, "D")
            for left, right, found in ((same, same, set()), (same, gone, set()), (changed, same, set()), ({}, one, set()),
                                       (same, changed, {*same.values(), *changed.values()}),
                                       (same, side("a", 2), {*side("a", 2).values()}), (side("a", 2), same, {*side("a", 2).values()}),
                                       (same, {b"x/other.js": b":0 1 b 0 M"}, set())):
                self.assertEqual(merge._namesakes(left, right), found)
        cancel = threading.Event()
        with TextualMerge(self.repo, cancel_event=cancel) as merge:
            cancel.set()
            with self.assertRaises(GitExecutionCancelled):
                merge._namesakes(one, other)

    def test_a_base_that_the_caller_knows_saves_the_question(self):
        base = _git(self.repo, "merge-base", self.left, self.clash).strip()
        with patch.object(git_textual_merge, "run_git", wraps=git_textual_merge.run_git) as commands, \
                TextualMerge(self.repo) as merge:
            self.assertEqual(merge.merge(self.left, self.clash, base), {"status": "conflict"})
            asked = [call.args[1][0] for call in commands.call_args_list]
            self.assertNotIn("merge-base", asked)
            self.assertEqual(asked[-4:], ["diff-tree", "diff-tree", "cat-file", "merge-tree"])
        with patch.object(git_textual_merge, "FILE_BYTES", 6), TextualMerge(self.repo) as merge:  # the base has 7 bytes
            self.assertEqual(merge.merge(self.left, self.clash, base)["reason"], "file-too-large")

    def test_a_large_file_that_changed_between_two_merge_bases_is_not_merged(self):
        big = self.branch("big", "a.txt", "line\n" * 400)
        ids = []
        for name, first, second in (("cross-1", big, self.right), ("cross-2", self.right, big)):
            _git(self.repo, "checkout", "-q", "-b", name, first)
            _git(self.repo, "merge", "-q", "--no-edit", second)
            (self.repo / name).write_text(name)
            _git(self.repo, "add", name)
            _git(self.repo, "commit", "-q", "-m", name)
            ids.append(_git(self.repo, "rev-parse", "HEAD").strip())
        self.assertEqual(len(_git(self.repo, "merge-base", "--all", *ids).split()), 2)
        with TextualMerge(self.repo) as merge:
            self.assertEqual(merge.merge(*ids), {"status": "clean"})
        with patch.object(git_textual_merge, "FILE_BYTES", 1000), TextualMerge(self.repo) as merge:
            self.assertEqual(merge.merge(*ids), {"status": "unavailable", "reason": "file-too-large"})

    def test_a_directory_that_is_not_a_repository_is_unavailable(self):
        plain = self.root / "plain"
        plain.mkdir()
        with TextualMerge(plain) as merge:
            self.assertEqual(merge.merge(self.left, self.right),
                             {"status": "unavailable", "reason": "repository-unavailable"})

    def test_reasons_fit_the_schema_pattern(self):
        import re
        for reason in git_textual_merge.REASONS:
            self.assertRegex(reason, re.compile(r"^[a-z][a-z0-9-]{0,63}$"))


if __name__ == "__main__":
    unittest.main()
