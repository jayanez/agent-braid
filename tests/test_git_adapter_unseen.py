# SPDX-License-Identifier: AGPL-3.0-only
"""What Git leaves out of a listing without a failure, and what an analysis must leave as it was."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from agent_braid import analysis_reasons as reasons
from agent_braid import git_adapter, git_analysis_env
from agent_braid.git_adapter import InvalidGitAnalysis, analyze_git_with_provenance
from agent_braid.git_analysis_env import DIFF_OPTIONS, UnsafeGitCommand, analysis_command
from agent_braid.git_process import GitCommandBudget, GitExecutionCancelled, GitExecutionTimeout
from tests.test_git_worktree_hidden import INDEPENDENT, HiddenTestCase


def listing(root: Path) -> dict[str, bytes]:
    return {str(path.relative_to(root)): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


class SubmoduleSettingTests(HiddenTestCase):
    """A setting that hides a submodule hides no change of it; `.gitmodules` comes with a clone."""

    def setUp(self):
        super().setUp()
        self.first, self.second, self.third = ("%040x" % number for number in (1, 2, 3))

    def link(self, parent, name, commit, *, ignore=None, path=None) -> str:
        """A commit whose entry ``lib`` is a submodule at ``commit``, with a file of its own."""
        self.git("read-tree", parent)
        self.git("update-index", "--add", "--cacheinfo", f"160000,{commit},lib")
        files = {path or name: name + "\n"}
        if ignore:
            files[".gitmodules"] = f'[submodule "lib"]\n\tpath = lib\n\turl = ../lib\n\tignore = {ignore}\n'
        for file, text in files.items():
            blob = subprocess.run(["git", "-C", str(self.repo), "hash-object", "-w", "--stdin"], input=text.encode(),
                                  env=self.env, capture_output=True, check=True).stdout.decode().strip()
            self.git("update-index", "--add", "--cacheinfo", f"100644,{blob},{file}")
        found = self.git("commit-tree", "-p", parent, "-m", name, self.git("write-tree").strip()).strip()
        self.git("update-ref", f"refs/heads/{name}", found)
        self.git("read-tree", "HEAD")
        return found

    def settings(self):
        """Each way to hide the submodule, as a committed file or as a configuration of the repository."""
        yield "committed", self.link(self.base, "with-setting", self.first, ignore="all", path="n")
        plain = self.link(self.base, "plain", self.first, path="n")
        for name in ("submodule.lib.ignore", "diff.ignoreSubmodules"):
            self.git("config", name, "all")
            yield name, plain
            self.git("config", "--unset", name)

    def analysis(self, base, left, right):
        report, provenance = analyze_git_with_provenance(self.request(left, right, base), allow_moved_base=True,
                                                         textual_merge=True)
        return report["interactions"][0], provenance

    def test_the_same_move_in_two_branches_is_seen(self):
        for setting, base in self.settings():
            with self.subTest(setting=setting):
                left = self.link(base, "one", self.second)
                right = self.link(base, "two", self.second)
                interaction, provenance = self.analysis(base, left, right)
                self.assertNotEqual(interaction["classification"], INDEPENDENT)
                for operation in provenance["operations"]:
                    self.assertIn("lib", [change["path"] for change in operation["changes"]])

    def test_two_moves_are_seen_also_where_the_textual_merge_is_not_available(self):
        for setting, base in self.settings():
            with self.subTest(setting=setting), patch("agent_braid.git_textual_merge.MINIMUM_GIT", (99, 0)):
                interaction, _ = self.analysis(base, self.link(base, "one", self.second), self.link(base, "two", self.third))
                self.assertEqual(interaction["textualMerge"]["status"], "unavailable")
                self.assertNotEqual(interaction["classification"], INDEPENDENT)

    def test_a_base_that_made_the_same_move_has_drifted(self):
        for setting, base in self.settings():
            with self.subTest(setting=setting):
                left, right = self.link(base, "one", self.second), self.commit(base, "two", {"two": "two\n"})
                moved = self.link(base, "moved", self.second)
                interaction, _ = self.analysis(moved, left, right)
                self.assertNotEqual(interaction["classification"], INDEPENDENT)
                self.assertIn(reasons.BASE_DRIFT, interaction["reasons"])

    def test_no_command_of_an_analysis_can_leave_the_option_out(self):
        self.assertIn("--ignore-submodules=dirty", analysis_command(("diff", "a", "b", "--")))
        self.assertIn("--ignore-submodules=dirty", DIFF_OPTIONS)
        for value in ("", "=all", "=untracked", "=none"):
            with self.assertRaises(UnsafeGitCommand):
                analysis_command(("diff", "--ignore-submodules" + value, "a", "--"))
        with self.assertRaises(UnsafeGitCommand):
            analysis_command(("diff-tree", "--ignore-submodules=all", "a", "b", "--"))

    def test_a_submodule_checked_out_in_two_working_trees_is_not_independent(self):
        base = self.link(self.base, "with-lib", self.first)
        trees = []
        for name in ("one", "two"):
            tree = self.tree(name)
            self.git("reset", "-q", "--hard", base, cwd=tree)
            (tree / name).write_text(name)
            trees.append(tree)
        def pair(left, right):
            report, _ = analyze_git_with_provenance(self.request(left, right, base), allow_moved_base=True, textual_merge=True)
            return report["interactions"][0]
        self.assertEqual(pair(*trees)["classification"], INDEPENDENT)  # nothing is checked out at lib
        for number, tree in enumerate(trees):
            (tree / "lib").mkdir(exist_ok=True)
            self.git("init", "-q", cwd=tree / "lib")
            (tree / "lib" / "work").write_text("not committed\n")
            self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "x",
                     cwd=tree / "lib")
            self.git("update-index", "--cacheinfo", f"160000,{self.git('rev-parse', 'HEAD', cwd=tree / 'lib').strip()},lib",
                     cwd=tree)
        interaction = pair(*trees)
        self.assertEqual(interaction["classification"], "unknown")
        self.assertIn(reasons.HIDDEN_SUBMODULE, interaction["reasons"])


class PrivateIndexTests(HiddenTestCase):
    def index(self, tree: Path) -> Path:
        path = Path(self.git("rev-parse", "--git-path", "index", cwd=tree).strip())
        return path if path.is_absolute() else tree / path

    def test_an_analysis_leaves_the_index_and_every_other_file_of_git_as_they_were(self):
        """A file that was saved again with the same text makes `git diff` write the index."""
        right = self.commit(self.base, "right", {"r": "r\n"})
        for name in ("main", "linked", "split", "split by a setting"):
            with self.subTest(name=name):
                tree = self.repo if name == "main" else self.tree(name)
                if name == "split":
                    self.git("update-index", "--split-index", cwd=tree)
                elif name == "split by a setting":
                    self.git("config", "core.splitIndex", "true")
                (tree / "a.txt").write_text("edited\n")
                saved = tree / "c.txt"
                saved.write_text(BASE_TEXT := saved.read_text())
                os.utime(saved, (1_000_000_000, 1_000_000_000))
                before, date = listing(self.repo / ".git"), self.index(tree).stat().st_mtime_ns
                interaction, _ = self.pair(tree, right)
                self.assertEqual(interaction["classification"], INDEPENDENT, interaction)
                self.assertEqual(listing(self.repo / ".git"), before)
                self.assertEqual(self.index(tree).stat().st_mtime_ns, date)
                self.assertEqual(saved.read_text(), BASE_TEXT)
                self.git("diff", cwd=tree)
                self.assertNotEqual(listing(self.repo / ".git"), before, "the case would write the index")
                self.git("checkout", "-q", "--", ".", cwd=tree)

    def test_a_sparse_index_with_staged_work_leaves_no_object_in_the_repository(self):
        """Git expands a sparse index to list it, and writes a tree object for each directory it had to build."""
        for place in ("plain", 'a "quoted": place', "a\nline"):
            with self.subTest(place):
                repo = self.root / place
                subprocess.run(["git", "clone", "-q", "--no-local", str(self.repo), str(repo)], check=True, capture_output=True)
                for directory in ("d0/sub", "d1", "d2"):
                    (repo / directory).mkdir(parents=True)
                    (repo / directory / "f").write_text("f\n")
                self.git("add", "-A", cwd=repo)
                self.git("commit", "-q", "-m", "directories", cwd=repo)
                base = self.git("rev-parse", "HEAD", cwd=repo).strip()
                self.git("sparse-checkout", "set", "--cone", "--sparse-index", "d0", cwd=repo)
                (repo / "d0/sub/f").write_text("staged\n")
                self.git("add", "d0/sub/f", cwd=repo)
                before = listing(repo / ".git")
                _, provenance = analyze_git_with_provenance({**self.request(repo, base, base), "repository": str(repo)})
                self.assertIn("d0/sub/f", str(provenance["operations"][0]))
                self.assertEqual(listing(repo / ".git"), before)
        # The case would write them: Git itself does, with the same listing.
        subprocess.run(["git", "-C", str(repo), "ls-files", "-v", "--stage"], check=True, capture_output=True)
        self.assertNotEqual(set(listing(repo / ".git/objects")), {name[8:] for name in before if name.startswith("objects/")})

    def test_an_index_of_any_size_is_bounded_and_its_copy_can_be_cancelled(self):
        tree, scratch = self.tree(), self.root / "scratch"
        scratch.mkdir()
        index, cancel = self.index(tree), threading.Event()
        with index.open("r+b") as stream:
            stream.truncate(git_adapter.INDEX_BYTES)
        cancelled = GitCommandBudget(temp_root=self.root / "empty", cancel_event=cancel)
        late = GitCommandBudget(temp_root=self.root / "empty", wall_seconds=60)
        original = git_adapter._git

        def after(event):
            def run(*arguments, **options):
                output = original(*arguments, **options)
                event()
                return output
            return run

        for budget, event, error in ((cancelled, cancel.set, GitExecutionCancelled),
                                     (late, lambda: setattr(late, "wall_seconds", 0), GitExecutionTimeout)):
            with self.subTest(error.__name__), patch("tempfile.tempdir", str(scratch)), \
                    patch.object(git_adapter, "_git", after(event)), self.assertRaises(error):
                with git_adapter._private_index(tree, None, budget):
                    self.fail("the copy went on")
            self.assertEqual(list(scratch.iterdir()), [])
        with index.open("r+b") as stream:
            stream.truncate(git_adapter.INDEX_BYTES + 1)
        with self.assertRaisesRegex(InvalidGitAnalysis, "exceeds 512 MB"):
            with git_adapter._private_index(tree, None, None):
                self.fail("it was copied")

    def test_a_working_tree_without_an_index_is_answered_and_one_that_cannot_be_read_is_refused(self):
        tree, right = self.tree(), self.commit(self.base, "right", {"r": "r\n"})
        index = self.index(tree)
        index.unlink()
        self.assertNotEqual(self.pair(tree, right)[0]["classification"], INDEPENDENT)
        index.symlink_to(index.name)  # a link to itself
        with self.assertRaisesRegex(InvalidGitAnalysis, "could not be copied") as caught:
            with git_adapter._private_index(tree, None, None):
                self.fail("it was copied")
        self.assertTrue(caught.exception.fixed)

    def test_the_copy_keeps_the_date_so_an_edit_of_the_same_size_is_seen(self):
        """Git trusts the size and date of a file older than its index; a copy with a new date would hide this one."""
        tree, right = self.tree(), self.commit(self.base, "right", {"a.txt": "z\n"})
        (tree / "own").write_text("own\n")  # without another change the source would be empty, and so never independent
        moment = (1_700_000_000, 1_700_000_000)
        file, index = tree / "a.txt", self.index(tree)
        file.write_text("a\n")
        os.utime(file, moment)
        self.git("update-index", "--refresh", cwd=tree)
        os.utime(index, moment)
        file.write_text("b\n")
        os.utime(file, moment)
        with patch.object(git_adapter, "_STRICT_STAT", ("-c", "core.trustctime=false")):
            self.assertEqual(self.pair(tree, right)[0]["classification"], "conflicting")

    def test_a_temporary_directory_in_the_working_tree_is_no_change_of_it(self):
        tree, right = self.tree(), self.commit(self.base, "right", {"r": "r\n"})
        (tree / "own").write_text("own\n")
        (tree / "tmp").mkdir()
        with patch("tempfile.tempdir", str(tree / "tmp")):
            interaction, provenance = self.pair(tree, right)
        self.assertEqual(interaction["classification"], INDEPENDENT, interaction)
        self.assertEqual([change["path"] for change in provenance["operations"][0]["changes"]], ["own"])

    def test_the_copies_are_deleted(self):
        tree, right = self.tree(), self.commit(self.base, "right", {"r": "r\n"})
        scratch = self.root / "scratch"
        scratch.mkdir()
        with patch("tempfile.tempdir", str(scratch)):
            self.pair(tree, right)
        self.assertEqual(list(scratch.iterdir()), [])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs a named pipe")
    def test_an_index_that_is_no_file_is_refused_at_once(self):
        tree, right = self.tree(), self.commit(self.base, "right", {"r": "r\n"})
        index = self.index(tree)
        index.unlink()
        os.mkfifo(index)
        with patch.object(git_adapter, "COMMAND_SECONDS", 2.0), self.assertRaisesRegex(InvalidGitAnalysis, "is not a file"):
            self.pair(tree, right)


class DiskTests(HiddenTestCase):
    def test_the_index_is_asked_once_for_each_working_tree_and_only_in_its_copy(self):
        tree = self.tree()
        (tree / "own").write_text("own\n")
        others = [self.commit(self.base, f"other{number}", {"a.txt": f"{number}\n", f"new{number}": "x\n"}) for number in range(3)]
        seen = []
        original = git_adapter._index_modes

        def modes(worktree, paths, env=None, budget=None):
            seen.append((paths, "GIT_INDEX_FILE" in (env or {})))
            return original(worktree, paths, env, budget)

        with patch.object(git_adapter, "_index_modes", modes):
            request = self.request(tree, others[0])
            request["operations"] += [{**request["operations"][1], "instanceId": f"more-{commit}", "attemptId": f"{commit}-1", "source": {
                "kind": "commit", "revision": commit}} for commit in others[1:]]
            report, _ = analyze_git_with_provenance(request)
        self.assertEqual([item["classification"] for item in report["interactions"] if "left" in (item["left"], item["right"])],
                         [INDEPENDENT] * 3, report["interactions"])
        self.assertEqual([paths for paths, _ in seen if paths == ["a.txt"]], [["a.txt"]])
        self.assertTrue(all(private for _, private in seen))

    def test_a_submodule_behind_a_link_is_hidden_and_not_looked_at(self):
        tree, outside = self.tree(), self.root / "outside"
        (outside / "lib").mkdir(parents=True)
        (tree / "d").symlink_to(outside)
        marks = git_adapter._Marks(tree, None)
        with patch("os.scandir", side_effect=AssertionError("it was listed")):
            self.assertTrue(marks._filled(b"d/lib"))
        (tree / "empty").mkdir()
        self.assertFalse(marks._filled(b"empty"))
        self.assertFalse(marks._filled(b"absent/lib"))
        with patch("os.scandir", side_effect=PermissionError):
            self.assertTrue(marks._filled(b"empty"))


class MessageTests(HiddenTestCase):
    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "root opens every directory")
    def test_a_directory_that_git_cannot_open_is_not_taken_as_empty(self):
        tree = self.tree()
        (tree / "own").write_text("own\n")
        closed = tree / "data"
        closed.mkdir()
        (closed / "conf").write_text("mine\n")
        closed.chmod(0)
        self.addCleanup(closed.chmod, 0o700)
        interaction, _ = self.pair(tree, self.commit(self.base, "right", {"data/conf": "theirs\n"}))
        self.assert_hidden(interaction, reasons.HIDDEN_UNREADABLE, "data/conf")
        away, _ = self.pair(tree, self.commit(self.base, "away", {"other": "x\n"}))
        self.assertEqual(away["classification"], INDEPENDENT)

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "root opens every directory")
    def test_two_working_trees_with_one_unreadable_directory_are_not_compared(self):
        trees = [self.tree("one"), self.tree("two")]
        for number, tree in enumerate(trees):
            (tree / f"own{number}").write_text("own\n")
            (tree / "data").mkdir()
            (tree / "data" / "f").write_text(f"{number}\n")
            (tree / "data").chmod(0)
            self.addCleanup((tree / "data").chmod, 0o700)
        interaction, _ = self.pair(*trees)
        self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.HIDDEN_UNREADABLE))

    def test_a_bad_line_in_a_file_of_the_project_changes_no_answer(self):
        """The file is committed, so with an answer of `unknown` no working tree of the project would get another one."""
        for number, (name, content) in enumerate(((".gitattributes", "!lib/** text\n"), (".gitattributes", "*.png binary,-diff\n"),
                                                  ("lib/.gitattributes", "[attr]macro -text\n"),
                                                  (".gitattributes", "*.png " + "a" * 2100 + "\n"),
                                                  (".gitattributes", None), (".gitignore", None))):
            with self.subTest(name=name, content=content):
                tree = self.tree(f"tree{number}")
                (tree / "lib").mkdir()
                (tree / "lib" / "x").write_text("x\n")
                self.git("add", "lib/x", cwd=tree)
                (tree / name).unlink(missing_ok=True)
                if content is None:
                    (tree / name).symlink_to("a.txt")
                else:
                    (tree / name).write_text(content)
                self.git("add", "-f", name, cwd=tree)
                self.git("commit", "-q", "-m", "project", cwd=tree)
                base = self.git("rev-parse", "HEAD", cwd=tree).strip()
                (tree / "own").write_text("own\n")
                for file in ("c.txt", "lib/x"):
                    os.utime(tree / file, (1_000_000_000, 1_000_000_000))  # so Git compares it, and reads the attributes
                read = []
                original = git_adapter._unread
                with patch.object(git_adapter, "_unread", lambda messages: read.extend(messages) or original(messages)):
                    report, _ = analyze_git_with_provenance(self.request(tree, self.commit(base, f"right{number}", {"r": "r\n"}), base))
                self.assertTrue(read, "the case would make Git write a message")
                self.assertEqual(report["interactions"][0]["classification"], INDEPENDENT, read)

    def test_an_unknown_message_of_git_makes_every_pair_unknown(self):
        self.assertEqual(git_adapter._unread([]), ([], False))
        self.assertEqual(git_adapter._unread([b"warning: could not open directory 'q dir'x/in/': Permission denied"] * 2),
                         (["q dir'x/in"], False))
        self.assertEqual(git_adapter._unread([b"warning: could not open directory 'a?b/': Permission denied"]), ([], True))
        self.assertEqual(git_adapter._unread([b"warning: unable to access 'sub/dir/.git': Permission denied"]), ([], True))
        for name in (b"x? is not a valid attribute name: y", b"[attr]? not allowed: .gitattributes:1"):
            self.assertEqual(git_adapter._unread([b"warning: could not open directory '" + name + b"/': Permission denied"]), ([], True))
        self.assertEqual(git_adapter._unread([b"warning: could not open directory 'x is not a valid attribute name: y",
                                              b"hint: z/': Permission denied"]), ([], True))
        self.assertEqual(git_adapter._unread([b"warning: unable to access 'x.gitignore': Permission denied"]), ([], True))
        for harmless in (b"warning: in the working copy of 'a', LF will be replaced by CRLF the next time Git touches it",
                         b"warning: LF will be replaced by CRLF in a.",
                         b"ignoring XTRA extension",
                         b"The file will have its original line endings in your working directory"):
            self.assertEqual(git_adapter._unread([harmless]), ([], False), harmless)
        original = git_adapter._git_result

        tree, right = self.tree(), self.commit(self.base, "right", {"r": "r\n"})
        (tree / "own").write_text("own\n")
        for option in ("--others", "--raw"):  # the two listings of what changed
            def warned(cwd, *args, **options):
                found = original(cwd, *args, **options)
                if cwd == tree and option in args and "--ignored" not in args:
                    return subprocess.CompletedProcess(args, 0, found.stdout, b"warning: something new\n")
                return found
            with self.subTest(option), patch.object(git_adapter, "_git_result", warned):
                interaction, _ = self.pair(tree, right)
                self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.WORKTREE_UNREAD))

    def test_a_line_ending_message_hides_nothing(self):
        self.git("config", "core.autocrlf", "true")
        tree, right = self.tree(), self.commit(self.base, "right", {"r": "r\n"})
        (tree / "a.txt").write_bytes(b"edited\n")
        self.assertEqual(self.pair(tree, right)[0]["classification"], INDEPENDENT)


class CancellationTests(HiddenTestCase):
    """A cancelled call stops in each kind of command, the merges as text and the user's ignore file among them."""

    def slow(self, word: str) -> tuple[dict, Path]:
        """An environment whose `git` waits when an argument is `word`, and says that it started."""
        real, tools = shutil.which("git"), self.root / f"tools-{word}"
        tools.mkdir()
        program = tools / "git"
        program.write_text(f'#!/bin/sh\nfor each in "$@"; do\n  if [ "$each" = {word} ]; then\n    : > "{tools}/started"\n'
                           f'    exec sleep 60\n  fi\ndone\nexec "{real}" "$@"\n')
        program.chmod(0o755)
        return {"PATH": f"{tools}{os.pathsep}{os.environ['PATH']}"}, tools / "started"

    def test_the_time_limit_of_the_call_is_not_taken_as_no_ignore_file(self):
        budget = GitCommandBudget(temp_root=self.root, wall_seconds=0)
        with self.assertRaises(GitExecutionTimeout):
            git_analysis_env.user_excludes_file(budget)

    def test_a_cancelled_call_ends_within_two_seconds(self):
        left, right = self.commit(self.base, "left", {"l": "l\n"}), self.commit(self.base, "right", {"r": "r\n"})
        for word in ("merge-tree", "core.excludesFile", "diff"):
            environment, started = self.slow(word)
            cancel = threading.Event()
            with self.subTest(word), tempfile.TemporaryDirectory() as scratch, patch.dict(os.environ, environment), \
                    patch.object(git_adapter, "user_excludes_file", git_analysis_env.user_excludes_file):
                def cancelling():
                    while not started.exists():
                        time.sleep(0.01)
                    self.moment = time.monotonic()
                    cancel.set()
                threading.Thread(target=cancelling, daemon=True).start()
                with self.assertRaises(GitExecutionCancelled):
                    analyze_git_with_provenance(self.request(left, right), allow_moved_base=True, textual_merge=True,
                                                budget=GitCommandBudget(temp_root=Path(scratch), cancel_event=cancel))
                self.assertLess(time.monotonic() - self.moment, 2)


class LimitTextTests(HiddenTestCase):
    def test_an_executable_bit_that_the_repository_does_not_track_is_a_limit_that_the_report_names(self):
        self.git("config", "core.fileMode", "false")
        tree = self.tree()
        (tree / "own").write_text("own\n")
        (tree / "a.txt").chmod(0o755)
        interaction, provenance = self.pair(tree, self.commit(self.base, "right", {"a.txt": "x\n"}))
        self.assertEqual([change["path"] for change in provenance["operations"][0]["changes"]], ["own"])
        self.assertEqual(interaction["classification"], INDEPENDENT)
        text = " ".join(self.report["limits"])
        for words in ("core.fileMode to false", "ignored files", "The repository's own Git configuration is still read"):
            self.assertIn(words, text)


class MarkedAndGoneTests(HiddenTestCase):
    def test_a_marked_file_that_is_not_on_disk_leaves_no_pair_independent(self):
        base = self.commit(self.base, "directory", {"old/f": "f\n" * 20})
        right = self.commit(base, "right", {"old/g": "g\n"})
        for mark in ("--assume-unchanged", "--skip-worktree"):
            with self.subTest(mark):
                tree = self.tree(mark.strip("-"))
                self.git("checkout", "-q", "--detach", base, cwd=tree)
                (tree / "a.txt").write_text("edited\n")
                self.git("update-index", mark, "old/f", cwd=tree)
                report, _ = analyze_git_with_provenance(self.request(tree, right, base))
                self.assertEqual(report["interactions"][0]["classification"], INDEPENDENT)
                (tree / "old").rename(tree / "ignored.txt")
                report, _ = analyze_git_with_provenance(self.request(tree, right, base))
                self.assertEqual((report["interactions"][0]["classification"], report["interactions"][0]["reasons"][0]),
                                 ("unknown", reasons.HIDDEN_INDEX_MARK))

    def test_in_a_sparse_checkout_only_a_file_that_was_not_checked_out_is_no_loss(self):
        base = self.commit(self.base, "directory", {"old/f": "f\n" * 20, "away/f": "x\n"})
        tree = self.tree()
        self.git("checkout", "-q", "--detach", base, cwd=tree)
        self.git("sparse-checkout", "set", "--cone", "old", cwd=tree)
        self.assertFalse((tree / "away").exists())
        (tree / "a.txt").write_text("edited\n")
        self.git("update-index", "--assume-unchanged", "away/f", "old/f", cwd=tree)
        right = self.commit(base, "right", {"old/g": "g\n"})
        report, _ = analyze_git_with_provenance(self.request(tree, right, base))
        self.assertEqual(report["interactions"][0]["classification"], INDEPENDENT)
        (tree / "old").rename(tree / "ignored.txt")
        report, _ = analyze_git_with_provenance(self.request(tree, right, base))
        self.assertEqual((report["interactions"][0]["classification"], report["interactions"][0]["reasons"][0]),
                         ("unknown", reasons.HIDDEN_INDEX_MARK))


class CommittedAndUndoneTests(HiddenTestCase):
    def test_a_commit_that_the_index_and_the_files_put_back_still_counts(self):
        tree = self.tree()
        self.git("reset", "-q", "--hard", self.commit(self.base, "work", {"a.txt": "committed\n", "w": "w\n"}), cwd=tree)
        self.git("checkout", "-q", self.base, "--", "a.txt", cwd=tree)
        interaction, provenance = self.pair(tree, self.commit(self.base, "right", {"a.txt": "theirs\n"}))
        self.assertEqual([change["path"] for change in provenance["operations"][0]["changes"]], ["w"])
        self.assert_hidden(interaction, reasons.HIDDEN_COMMITTED, "a.txt")
        away, _ = self.pair(tree, self.commit(self.base, "away", {"other": "x\n"}))
        self.assertEqual(away["classification"], INDEPENDENT)

    def test_two_working_trees_that_both_put_a_commit_back_are_not_independent(self):
        trees = []
        for name in ("one", "two"):
            tree = self.tree(name)
            self.git("reset", "-q", "--hard", self.commit(self.base, f"work-{name}", {"a.txt": f"{name}\n", name: "w\n"}), cwd=tree)
            self.git("checkout", "-q", self.base, "--", "a.txt", cwd=tree)
            trees.append(tree)
        interaction, _ = self.pair(*trees)
        self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.HIDDEN_COMMITTED))

    def test_a_directory_that_the_commit_renamed_and_the_files_put_back_leaves_no_pair_independent(self):
        base = self.commit(self.base, "directory", {"old/f": "f\n" * 20, "old/h": "h\n" * 20})
        tree = self.tree()
        self.git("checkout", "-q", "--detach", base, cwd=tree)
        self.git("mv", "old", "new", cwd=tree)
        self.git("commit", "-q", "-m", "renamed", cwd=tree)
        head = self.git("rev-parse", "HEAD", cwd=tree).strip()
        self.git("rm", "-q", "-r", "--cached", "new", cwd=tree)
        shutil.rmtree(tree / "new")
        self.git("checkout", "-q", base, "--", "old", cwd=tree)
        (tree / "a.txt").write_text("edited\n")
        right = self.commit(base, "right", {"old/g": "g\n"})
        self.assertNotEqual(subprocess.run(["git", "-C", str(self.repo), "merge-tree", "--write-tree", head, right],
                                           capture_output=True).returncode, 0)
        def ask():
            report, provenance = analyze_git_with_provenance(self.request(tree, right, base))
            return report["interactions"][0], [change["path"] for change in provenance["operations"][0]["changes"]]
        interaction, changed = ask()
        self.assertEqual(changed, ["a.txt"])
        self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.HIDDEN_COMMITTED))
        for name in ("f", "h"):
            with (tree / "old" / name).open("a") as stream:
                stream.write("edited\n")
        for stage in (False, True):
            with self.subTest("put back and edited", staged=stage):
                if stage:
                    self.git("add", "old", cwd=tree)
                interaction, changed = ask()
                self.assertEqual(changed, ["a.txt", "old/f", "old/h"])
                self.assertEqual((interaction["classification"], interaction["reasons"][0]),
                                 ("unknown", reasons.HIDDEN_COMMITTED))

    def test_a_directory_that_only_the_index_renamed_leaves_no_pair_independent(self):
        base = self.commit(self.base, "directory", {"old/f": "f\n" * 20})
        tree = self.tree()
        self.git("checkout", "-q", "--detach", base, cwd=tree)
        self.git("mv", "old", "new", cwd=tree)
        shutil.rmtree(tree / "new")
        (tree / "old").mkdir()
        (tree / "old" / "f").write_text("f\n" * 20 + "edited\n")
        self.git("add", "-N", "old/f", cwd=tree)
        report, _ = analyze_git_with_provenance(self.request(tree, self.commit(base, "right", {"old/g": "g\n"}), base))
        interaction, = report["interactions"]
        self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.HIDDEN_STAGED))

    def test_an_ordinary_deletion_in_a_commit_adds_no_reason_of_hidden_work(self):
        tree = self.tree()
        self.git("rm", "-q", "a.txt", cwd=tree)
        self.git("commit", "-q", "-m", "deleted", cwd=tree)
        interaction, _ = self.pair(tree, self.commit(self.base, "right", {"r": "r\n"}))
        self.assertNotIn(reasons.HIDDEN_COMMITTED, interaction["reasons"])
        self.assertNotIn(reasons.HIDDEN_STAGED, interaction["reasons"])


class AmbiguousNameTests(HiddenTestCase):
    def test_a_tag_with_the_name_of_a_branch_is_refused(self):
        """Git takes the tag; an older tag `main` would hide what the branch has since."""
        moved = self.commit(self.base, "moved", {"a.txt": "moved\n"})
        self.git("update-ref", "refs/heads/work", moved)
        self.git("update-ref", "refs/tags/work", self.base)
        right = self.commit(self.base, "right", {"r": "r\n"})
        for setting in ("true", "false"):
            self.git("config", "core.warnAmbiguousRefs", setting)
            for left, base, pointer in (("work", self.base, "/operations/0/source/revision"), (moved, "work", "/baseRevision"),
                                        ("work~0", self.base, "/operations/0/source/revision")):
                with self.subTest(setting=setting, left=left, base=base), self.assertRaises(InvalidGitAnalysis) as caught:
                    analyze_git_with_provenance(self.request(left, right, base), allow_moved_base=True, textual_merge=True)
                self.assertEqual(caught.exception.pointer, pointer)
                self.assertIn("ambiguous", str(caught.exception))
                self.assertTrue(caught.exception.fixed)
        self.assertNotIn("a.txt", str(caught.exception))
        self.assertEqual(self.pair("refs/heads/work", right)[0]["classification"], INDEPENDENT)

    def test_a_tag_named_like_a_commit_id_does_not_take_the_id(self):
        """Whoever can push a tag to a remote could else refuse every analysis of a commit."""
        left, right = self.commit(self.base, "left", {"a.txt": "left\n"}), self.commit(self.base, "right", {"r": "r\n"})
        self.git("update-ref", f"refs/tags/{left}", right)
        self.git("update-ref", f"refs/tags/{self.base}", right)
        for name in (left, left.upper()):
            with self.subTest(name):
                interaction, provenance = self.pair(name, right)
                self.assertEqual(interaction["classification"], INDEPENDENT)
                self.assertIn(left, json.dumps(provenance))

    def test_a_ref_or_a_file_named_like_a_commit_id_blocks_no_answer(self):
        """One pushed tag or one merged file is enough to make them."""
        self.git("reset", "-q", "--hard", self.base)
        (self.repo / "new").write_text("new\n")
        right = self.commit(self.base, "right", {"r": "r\n"})
        request = self.request(right, right)
        request["operations"][0]["source"] = {"kind": "worktree", "path": str(self.repo)}
        def answer():
            report, _ = analyze_git_with_provenance(request, allow_moved_base=True, textual_merge=True)
            return report["interactions"][0]["classification"]
        self.assertEqual(answer(), INDEPENDENT)
        self.git("update-ref", f"refs/tags/{self.base}", right)
        self.assertEqual(answer(), INDEPENDENT)
        left = self.commit(self.base, "left", {"l": "l\n"})
        for name in (self.base, left, right):
            (self.repo / name).write_text("a file\n")
        self.assertEqual(answer(), INDEPENDENT)
        self.assertEqual(self.pair(left, right)[0]["classification"], INDEPENDENT)

    def test_a_short_id_with_a_tag_of_that_name_is_refused(self):
        """Git takes the tag for it: only the full id is the commit whatever refs there are."""
        left, right = self.commit(self.base, "left", {"a.txt": "left\n"}), self.commit(self.base, "right", {"r": "r\n"})
        self.git("update-ref", f"refs/tags/{left[:10]}", right)
        with self.assertRaisesRegex(InvalidGitAnalysis, "ambiguous"):
            self.pair(left[:10], right)

    def test_a_working_tree_that_does_not_hold_the_directory_is_refused(self):
        """``core.worktree`` names a directory below: the edits of the repository itself would not be seen."""
        left, right = self.commit(self.base, "left", {"a.txt": "left\n"}), self.commit(self.base, "right", {"r": "r\n"})
        below = self.repo / "below"
        below.mkdir()
        self.assertEqual(git_adapter._repo_root(below.resolve()), self.repo.resolve())
        other = below.resolve().with_name("BELOW")
        if other.exists():  # a file system that does not tell letter cases apart
            self.assertEqual(git_adapter._repo_root(other), self.repo.resolve())
            self.assertTrue(os.path.samefile(git_adapter._repo_root(Path(str(self.repo.resolve()).upper())), self.repo))
        self.git("config", "core.worktree", str(below))
        with self.assertRaisesRegex(InvalidGitAnalysis, "another working tree or other Git data there than its own"):
            self.pair(left, right)
        with self.assertRaisesRegex(InvalidGitAnalysis, "does not hold it"):  # a caller that does not ask for the place
            git_adapter._repo_root(self.repo, ask_place=False)


class RenamedDirectoryTests(HiddenTestCase):
    """The base renamed a directory: two sources with no path in common conflict, and each merges with the base."""

    def setUp(self):
        super().setUp()
        def text(*groups):  # a similarity that Git finds for a rename, and one that it does not
            return "".join(f"line {name} {number}\n" for name, count in groups for number in range(count))
        self.fork = self.commit(self.base, "fork", {"old/f": text(("shared", 35), ("old", 65))})
        self.git("read-tree", self.fork)
        self.git("rm", "-q", "--cached", "old/f")
        blob = subprocess.run(["git", "-C", str(self.repo), "hash-object", "-w", "--stdin"], env=self.env, check=True,
                              input=text(("shared", 35), ("new", 65)).encode(), capture_output=True).stdout.decode().strip()
        self.git("update-index", "--add", "--cacheinfo", f"100644,{blob},new/f")
        self.moved = self.git("commit-tree", "-p", self.fork, "-m", "moved", self.git("write-tree").strip()).strip()
        self.git("read-tree", "HEAD")
        self.behind = self.commit(self.fork, "behind", {"old/g": "g\n"})
        self.text = text(("shared", 35), ("old", 50), ("new", 15))
        self.ahead = self.commit(self.moved, "ahead", {"new/f": self.text})

    def analysis(self, left, right, **options):
        report, _ = analyze_git_with_provenance(self.request(left, right, self.moved), allow_moved_base=True,
                                                textual_merge=True, **options)
        return report["interactions"][0]

    def test_a_cancelled_or_late_call_stops_between_two_pairs(self):
        """The base is asked once for two starts, so no Git command stops the pairs after the first."""
        sources = [self.commit(start, f"{number}-{start}", {f"new/n{number}": "n\n"}) for start in (self.fork, self.moved) for number in range(3)]
        asked, cancel = [], threading.Event()
        budget = GitCommandBudget(temp_root=self.root, cancel_event=cancel, wall_seconds=300)
        original = git_adapter._base_in_doubt
        for stop, error in ((cancel.set, GitExecutionCancelled), (lambda: setattr(budget, "wall_seconds", 0), GitExecutionTimeout)):
            def ask(*args):
                asked.append(args)
                stop()
                return original(*args)
            asked.clear()
            cancel.clear()
            request = self.request(*sources[:2], self.moved)
            request["operations"] = [{**request["operations"][0], "instanceId": f"s{number}", "attemptId": f"s{number}",
                                      "source": {"kind": "commit", "revision": source}} for number, source in enumerate(sources)]
            with self.subTest(error.__name__), patch.object(git_adapter, "_base_in_doubt", ask), self.assertRaises(error):
                analyze_git_with_provenance(request, allow_moved_base=True, budget=budget)
            self.assertEqual(len(asked), 1)

    def test_the_merge_of_the_pair_finds_it(self):
        self.assertEqual(self.analysis(self.ahead, self.behind)["classification"], "conflicting")

    def test_a_pair_behind_a_moved_base_is_unknown_without_that_merge(self):
        tree = self.tree()
        self.git("reset", "-q", "--hard", self.moved, cwd=tree)
        (tree / "new" / "f").write_text(self.text)
        interaction = self.analysis(tree, self.behind)
        self.assertEqual(interaction["textualMerge"], {"status": "unavailable", "reason": "worktree-source"})
        self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.DIRECTORY_REMOVED))

    def test_so_is_a_pair_beyond_the_limit_of_merges_and_one_that_nobody_asked_to_merge(self):
        original = git_adapter.TextualMerge
        with patch.object(git_adapter, "TextualMerge", lambda *arguments, **options: original(
                *arguments, max_merges=1, **options)):  # the one of the source behind the base
            interaction = self.analysis(self.ahead, self.behind)
        self.assertEqual(interaction["textualMerge"]["reason"], "merge-limit")
        self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.DIRECTORY_REMOVED))
        report, _ = analyze_git_with_provenance(self.request(self.ahead, self.behind, self.moved), allow_moved_base=True)
        self.assertEqual(report["interactions"][0]["reasons"][0], reasons.DIRECTORY_REMOVED)

    def test_a_source_that_adds_to_a_directory_that_the_base_removed_is_never_independent(self):
        """Every merge of two is clean; the third finds that the other source brought a file like the removed one."""
        text = self.git("show", f"{self.fork}:old/f")
        other = self.commit(self.fork, "other", {"new/z": text + "more\n"})
        first = self.git("merge-tree", "--write-tree", self.moved, other).strip()
        both = self.git("commit-tree", "-p", self.moved, "-p", other, "-m", "first", first).strip()
        self.assertNotEqual(subprocess.run(["git", "-C", str(self.repo), "merge-tree", "--write-tree", both, self.behind],
                                           env=self.env, capture_output=True).returncode, 0)
        for pair in ((self.behind, other), (other, self.behind)):
            interaction = self.analysis(*pair)
            self.assertEqual(interaction["textualMerge"]["status"], "clean")
            self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.DIRECTORY_REMOVED))
        below = self.commit(self.fork, "below", {"old/deeper/g": "g\n"})
        self.assertEqual(self.analysis(below, other)["reasons"][0], reasons.DIRECTORY_REMOVED)
        # A directory with another name that begins like it, and one that keeps a file, are not gone.
        beside = self.commit(self.fork, "beside", {"older/g": "g\n", "old-g": "g\n"})
        self.assertEqual(self.analysis(beside, other)["classification"], INDEPENDENT)
        self.fork = self.commit(self.fork, "kept", {"old/kept": "kept\n"})
        self.git("read-tree", self.fork)
        self.git("rm", "-q", "--cached", "old/f")
        self.moved = self.git("commit-tree", "-p", self.fork, "-m", "one file less", self.git("write-tree").strip()).strip()
        self.git("read-tree", "HEAD")
        sources = [self.commit(self.fork, name, {path: "g\n"}) for name, path in (("into", "old/g"), ("away", "away"))]
        self.assertEqual(self.analysis(*sources)["classification"], INDEPENDENT)

    def test_a_base_that_deleted_nothing_leaves_a_working_tree_and_an_older_branch_independent(self):
        """The most common question: work on the tip of the base against a branch from before it."""
        branch = self.commit(self.base, "older", {"old-work": "x\n"})
        tip = self.commit(self.base, "tip", {"unrelated": "x\n", "a.txt": "edited in the base\n"})
        tree = self.tree()
        self.git("reset", "-q", "--hard", tip, cwd=tree)
        (tree / "own").write_text("own\n")
        for left in (tree, self.commit(tip, "newer", {"own": "own\n"})):
            report, _ = analyze_git_with_provenance(self.request(left, branch, tip), allow_moved_base=True, textual_merge=True)
            self.assertEqual(report["interactions"][0]["classification"], INDEPENDENT)

    def test_nor_does_one_that_deleted_a_file_change_the_answer_for_a_branch_that_only_edits(self):
        tree = self.tree()
        self.git("reset", "-q", "--hard", self.moved, cwd=tree)
        (tree / "new" / "f").write_text(self.text)
        self.assertEqual(self.analysis(tree, self.commit(self.fork, "edits", {"a.txt": "edited\n"}))["classification"], INDEPENDENT)

    def without(self, commit, path):
        """A commit after ``commit`` that deletes ``path``."""
        self.git("read-tree", commit)
        self.git("rm", "-q", "--cached", path)
        gone = self.git("commit-tree", "-p", commit, "-m", f"no {path}", self.git("write-tree").strip()).strip()
        self.git("read-tree", "HEAD")
        return gone

    def test_a_file_that_the_base_deleted_elsewhere_changes_no_answer(self):
        """No directory is gone, or the older source adds nothing: Git moves nothing, and the paths decide."""
        start = self.commit(self.fork, "start", {"lib/kept": "x\n", "lib/gone": "x\n"})
        gone = self.without(start, "lib/gone")
        tip = self.commit(gone, "tip", {"later": "x\n"})
        tree = self.tree()
        self.git("reset", "-q", "--hard", tip, cwd=tree)
        (tree / "own").write_text("own\n")
        adds, other = (self.commit(start, name, {f"lib/{name}": "x\n"}) for name in ("adds", "other"))
        report, _ = analyze_git_with_provenance(self.request(tree, adds, tip), allow_moved_base=True, textual_merge=True)
        self.assertEqual(report["interactions"][0]["classification"], INDEPENDENT)
        self.assertEqual(self.limited(adds, other, tip, 2)["classification"], INDEPENDENT)
        after = self.commit(gone, "after", {"new": "x\n"})
        self.assertEqual(self.limited(self.commit(start, "edits", {"a.txt": "mine\n"}), after, tip, 2)["classification"], INDEPENDENT)
        self.assertEqual(self.limited(adds, after, tip, 2)["reasons"][0], reasons.BASE_BETWEEN)
        report, _ = analyze_git_with_provenance(self.request(adds, after, tip), allow_moved_base=True, textual_merge=True)
        self.assertEqual(report["interactions"][0]["classification"], INDEPENDENT)  # their merge settles it

    def limited(self, left, right, base, merges):
        original = git_adapter.TextualMerge
        with patch.object(git_adapter, "TextualMerge", lambda *arguments, **options: original(
                *arguments, max_merges=merges, **options)):
            report, _ = analyze_git_with_provenance(self.request(left, right, base), allow_moved_base=True, textual_merge=True)
        interaction, = report["interactions"]
        self.assertEqual(interaction["textualMerge"]["reason"], "merge-limit")
        return interaction

    def test_a_directory_that_the_base_renamed_and_put_back_between_two_sources_is_in_doubt_without_their_merge(self):
        """The diff of the base shows nothing, and one source starts in between."""
        back = self.commit(self.moved, "back", {"old/f": self.git("show", f"{self.fork}:old/f")})
        between = self.commit(self.moved, "between", {"own": "own\n"})
        for pair in ((self.behind, between), (between, self.behind)):
            interaction = self.limited(*pair, back, 2)
            self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.BASE_BETWEEN))

    def test_branches_cut_one_after_another_from_a_base_that_deleted_nothing_keep_their_answer(self):
        second = self.commit(self.fork, "second", {"second": "x\n"})
        tip = self.commit(second, "tip", {"third": "x\n"})
        sources = [self.commit(start, f"from-{name}", {name: "x\n"}) for start, name in ((self.fork, "one"), (second, "two"))]
        self.assertEqual(self.limited(*sources, tip, 2)["classification"], INDEPENDENT)

    def test_a_path_that_the_base_changed_and_put_back_between_two_sources_is_in_doubt_without_their_merge(self):
        """The later source carries the change of the base, and the earlier one changes the same path."""
        changed = self.commit(self.fork, "changed", {"a.txt": "of the base\n"})
        back = self.commit(changed, "back", {"a.txt": self.git("show", f"{self.fork}:a.txt") + "\n", "more": "x\n"})
        earlier, later = self.commit(self.fork, "earlier", {"a.txt": "mine\n"}), self.commit(changed, "later", {"own": "own\n"})
        self.assertNotEqual(subprocess.run(["git", "-C", str(self.repo), "merge-tree", "--write-tree", earlier, later],
                                           env=self.env, capture_output=True).returncode, 0)
        for pair in ((earlier, later), (later, earlier)):
            interaction = self.limited(*pair, back, 2)
            self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.BASE_BETWEEN))

    def test_so_is_a_path_that_the_base_added_and_took_away_again_where_the_earlier_source_adds(self):
        """The later source only edits, so nothing but the change of the base meets the earlier one."""
        for mine, theirs in (("n", "n"), ("m", "m/x")):
            with self.subTest(mine=mine, base=theirs):
                added = self.commit(self.fork, "added", {theirs: "of the base\n"})
                back = self.without(added, theirs)
                earlier, later = self.commit(self.fork, "earlier", {mine: "mine\n"}), self.commit(added, "later", {"a.txt": "own\n"})
                self.assertNotEqual(subprocess.run(["git", "-C", str(self.repo), "merge-tree", "--write-tree", earlier, later],
                                                   env=self.env, capture_output=True).returncode, 0)
                interaction = self.limited(earlier, later, back, 2)
                self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.BASE_BETWEEN))

    def merges(self, *order):
        """Merge commits one after another; the contents at the end, or ``None`` at a conflict."""
        head = order[0]
        for other in order[1:]:
            done = subprocess.run(["git", "-C", str(self.repo), "merge-tree", "--write-tree", head, other], env=self.env,
                                  capture_output=True, text=True)
            if done.returncode:
                return None
            head = self.git("commit-tree", "-p", head, "-p", other, "-m", "merge", done.stdout.split()[0]).strip()
        return self.git("ls-tree", "-r", head)

    def test_a_directory_that_the_base_made_and_renamed_since_the_earlier_start_leaves_no_pair_independent(self):
        """Every merge of two is clean. The two sources first and then the base is a conflict."""
        made = self.commit(self.fork, "made", {"d/f": self.text})
        tip = self.commit(self.without(made, "d/f"), "tip", {"e/f": self.text})
        earlier = self.commit(self.fork, "earlier", {"d/j": "j\n"})
        for name, files in (("edits", {"a.txt": "mine\n"}), ("adds", {"own": "own\n"})):
            later = self.commit(made, name, files)
            self.assertIsNotNone(self.merges(tip, earlier, later))
            self.assertIsNone(self.merges(earlier, later, tip))
            for options in ({"textual_merge": True}, {}):
                report, _ = analyze_git_with_provenance(self.request(earlier, later, tip), allow_moved_base=True, **options)
                self.assertEqual((report["interactions"][0]["classification"], report["interactions"][0]["reasons"][0]),
                                 ("unknown", reasons.BASE_BETWEEN))

    def test_a_file_that_the_base_took_in_and_reverted_and_a_source_still_brings_leaves_no_pair_independent(self):
        """Every merge is clean, and the file is lost when the two sources are merged first."""
        took = self.commit(self.fork, "took", {"feature": "feature\n"})
        tip = self.without(took, "feature")
        earlier, later = self.commit(self.fork, "earlier", {"feature": "feature\n"}), self.commit(took, "later", {"own": "own\n"})
        self.assertIn("feature", self.merges(tip, earlier, later))
        self.assertNotIn("feature", self.merges(earlier, later, tip))
        report, _ = analyze_git_with_provenance(self.request(earlier, later, tip), allow_moved_base=True, textual_merge=True)
        interaction, = report["interactions"]
        self.assertEqual(interaction["textualMerge"]["status"], "clean")
        self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.BASE_BETWEEN))

    def test_the_base_between_two_sources_is_read_only_for_a_pair_with_no_other_reason(self):
        changed = self.commit(self.fork, "changed", {"a.txt": "of the base\n"})
        tip = self.commit(changed, "tip", {"more": "x\n"})
        drifted, later = self.commit(self.fork, "drifted", {"a.txt": "mine\n"}), self.commit(changed, "later", {"own": "own\n"})
        with patch.object(git_adapter, "_base_between", side_effect=AssertionError("not needed")):
            self.assertEqual(self.limited(drifted, later, tip, 2)["reasons"][0], reasons.BASE_DRIFT)

    def test_two_sources_whose_starts_are_not_in_line_are_in_doubt_without_their_merge(self):
        sides = [self.commit(self.fork, name, {name: "x\n"}) for name in ("one", "two")]
        tree = self.git("merge-tree", "--write-tree", *sides).strip()
        tip = self.git("commit-tree", "-p", sides[0], "-p", sides[1], "-m", "both", tree).strip()
        sources = [self.commit(side, f"from-{number}", {f"own{number}": "x\n"}) for number, side in enumerate(sides)]
        interaction = self.limited(*sources, tip, 2)
        self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.BASE_BETWEEN))


class NotListedTests(HiddenTestCase):
    """Two working trees with something on one path that Git does not name, and what only the disk shows."""

    def test_two_nested_repositories_on_one_path(self):
        trees = [self.tree(name) for name in ("one", "two")]
        for tree in trees:
            (tree / tree.name).write_text("own\n")
            self.git("init", "-q", str(tree / "ven"))
        self.assertEqual(self.pair(*trees)[0]["reasons"][0], reasons.HIDDEN_NESTED)

    def test_files_in_the_directory_of_a_submodule_that_was_never_checked_out(self):
        self.git("update-index", "--add", "--cacheinfo", f"160000,{1:040x},lib")
        base = self.git("commit-tree", "-p", self.base, "-m", "lib", self.git("write-tree").strip()).strip()
        trees = [self.tree(name) for name in ("one", "two")]
        for tree in trees:
            self.git("reset", "-q", "--hard", base, cwd=tree)
            (tree / tree.name).write_text("own\n")
        def pair():
            report, _ = analyze_git_with_provenance(self.request(*trees, base), allow_moved_base=True, textual_merge=True)
            return report["interactions"][0]
        self.assertEqual(pair()["classification"], INDEPENDENT)
        for tree in trees:
            (tree / "lib" / "x").write_text("own\n")
        self.assertEqual(pair()["reasons"][0], reasons.HIDDEN_SUBMODULE)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs a named pipe")
    def test_what_no_listing_names_is_found_on_the_disk(self):
        tree = self.tree()
        (tree / "own").write_text("own\n")
        (tree / "run").mkdir()
        os.mkfifo(tree / "run" / "pipe")
        (tree / "empty" / "below").mkdir(parents=True)
        for number, path in enumerate(("run/pipe", "empty")):
            with self.subTest(path):
                other = self.commit(self.base, f"r{number}", {path: "x\n"})
                self.assert_hidden(self.pair(tree, other)[0], reasons.HIDDEN_ON_DISK, path)
                self.assert_hidden(self.pair(other, tree)[0], reasons.HIDDEN_ON_DISK, path)
        # A tracked file that the other source edits is on the disk too, and says nothing.
        self.assertEqual(self.pair(tree, self.commit(self.base, "edit", {"a.txt": "x\n"}))[0]["classification"], INDEPENDENT)

    def test_a_name_in_another_letter_case_is_not_lost(self):
        self.git("config", "core.ignoreCase", "true")
        tree = self.tree()
        if (tree / "A.TXT").exists():  # here the disk joins the two names
            (tree / "own").write_text("own\n")
            self.assertNotEqual(self.pair(tree, self.commit(self.base, "right", {"A.TXT": "x\n"}))[0]["classification"],
                                INDEPENDENT)
            return
        other = self.tree("other")
        for each in (tree, other):
            (each / "A.TXT").write_text(each.name)
        self.assertNotEqual(self.pair(tree, other)[0]["classification"], INDEPENDENT)

    def test_a_stopped_cherry_pick_in_a_repository_with_reftable(self):
        made = subprocess.run(["git", "init", "-q", "-b", "main", "--ref-format=reftable", str(self.root / "reftable")],
                              env=self.env, capture_output=True)
        if made.returncode:
            self.skipTest("this Git has no reftable")
        self.repo = self.root / "reftable"
        self.base = self.commit(None, "base", {"a.txt": "a\n"})
        self.git("update-ref", "refs/heads/main", self.base)
        self.git("reset", "-q", "--hard", self.base)
        right = self.commit(self.base, "right", {"r": "r\n"})
        for command in ("cherry-pick", "revert"):
            with self.subTest(command):
                tree = self.tree(command)
                (tree / "own").write_text("own\n")
                self.assertEqual(self.pair(tree, right)[0]["classification"], INDEPENDENT)
                directory = self.git("rev-parse", "--absolute-git-dir", cwd=tree).strip()
                self.assertTrue(Path(directory, "reftable").is_dir())
                self.git("update-ref", command.upper().replace("-", "_") + "_HEAD", right, cwd=tree)
                self.assertEqual(self.pair(tree, right)[0]["reasons"][0], reasons.WORKTREE_MIDWAY)

    def test_a_listing_that_is_read_once_is_read_to_its_end(self):
        """`run_git` gives its reader one second and then takes what it has; `_listing` waits for the end."""
        self.commit(self.base, "many", {f"f{number}": "x\n" for number in range(40)})
        names = git_adapter._listing(self.repo, "diff", "--name-only", "-z", self.base, "many", "--", env=self.env, budget=None)
        self.assertEqual(len(names), 40)
        with patch.object(git_adapter, "MAX_GIT_OUTPUT", 20), self.assertRaisesRegex(InvalidGitAnalysis, "exceeds 8 MB"):
            git_adapter._listing(self.repo, "diff", "--name-only", "-z", self.base, "many", "--", env=self.env, budget=None)


if __name__ == "__main__":
    unittest.main()
