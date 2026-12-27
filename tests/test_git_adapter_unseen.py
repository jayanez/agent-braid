# SPDX-License-Identifier: AGPL-3.0-only
"""What Git leaves out of a listing without a failure, and what an analysis must leave as it was."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from agent_braid import analysis_reasons as reasons
from agent_braid import git_adapter
from agent_braid.git_adapter import InvalidGitAnalysis, analyze_git_with_provenance
from agent_braid.git_analysis_env import DIFF_OPTIONS, UnsafeGitCommand, analysis_command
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
        for name in ("main", "linked", "split"):
            with self.subTest(name=name):
                tree = self.repo if name == "main" else self.tree(name)
                if name == "split":
                    self.git("update-index", "--split-index", cwd=tree)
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

    def test_an_analysis_does_not_take_or_need_the_lock_of_the_index(self):
        tree, right = self.tree(), self.commit(self.base, "right", {"r": "r\n"})
        (tree / "a.txt").write_text("edited\n")
        lock = Path(str(self.index(tree)) + ".lock")
        lock.write_text("held by another command")
        self.assertEqual(self.pair(tree, right)[0]["classification"], INDEPENDENT)
        self.assertEqual(lock.read_text(), "held by another command")

    def test_the_copy_keeps_the_date_so_an_edit_of_the_same_size_is_seen(self):
        """Git trusts the size and date of a file older than its index; a copy with a new date would hide this one."""
        tree, right = self.tree(), self.commit(self.base, "right", {"a.txt": "z\n"})
        moment = (1_700_000_000, 1_700_000_000)
        file, index = tree / "a.txt", self.index(tree)
        file.write_text("a\n")
        os.utime(file, moment)
        self.git("update-index", "--refresh", cwd=tree)
        os.utime(index, moment)
        file.write_text("b\n")
        os.utime(file, moment)
        with patch.object(git_adapter, "_STRICT_STAT", ("-c", "core.trustctime=false")):
            self.assertNotEqual(self.pair(tree, right)[0]["classification"], INDEPENDENT)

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
        with patch.object(git_adapter, "COMMAND_SECONDS", 2.0), self.assertRaises(InvalidGitAnalysis):
            self.pair(tree, right)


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

    def test_an_unknown_message_of_git_makes_every_pair_unknown(self):
        self.assertEqual(git_adapter._unread([]), ([], False))
        self.assertEqual(git_adapter._unread([b"warning: could not open directory 'q dir'x/in/': Permission denied"] * 2),
                         (["q dir'x/in"], False))
        self.assertEqual(git_adapter._unread([b"warning: could not open directory 'a?b/': Permission denied"]), ([], True))
        self.assertEqual(git_adapter._unread([b"warning: unable to access '.gitignore': Permission denied"]), ([], True))
        for harmless in (b"warning: in the working copy of 'a', LF will be replaced by CRLF the next time Git touches it",
                         b"warning: LF will be replaced by CRLF in a.",
                         b"The file will have its original line endings in your working directory"):
            self.assertEqual(git_adapter._unread([harmless]), ([], False), harmless)
        original = git_adapter._git_result

        def warned(cwd, *args, **options):
            found = original(cwd, *args, **options)
            if "--others" in args and "--ignored" not in args:
                return subprocess.CompletedProcess(args, 0, found.stdout, b"warning: something new\n")
            return found
        tree, right = self.tree(), self.commit(self.base, "right", {"r": "r\n"})
        (tree / "own").write_text("own\n")
        with patch.object(git_adapter, "_git_result", warned):
            interaction, _ = self.pair(tree, right)
        self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.WORKTREE_UNREAD))

    def test_a_line_ending_message_hides_nothing(self):
        self.git("config", "core.autocrlf", "true")
        tree, right = self.tree(), self.commit(self.base, "right", {"r": "r\n"})
        (tree / "a.txt").write_bytes(b"edited\n")
        self.assertEqual(self.pair(tree, right)[0]["classification"], INDEPENDENT)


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


if __name__ == "__main__":
    unittest.main()
