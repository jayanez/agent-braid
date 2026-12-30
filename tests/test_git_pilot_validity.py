# SPDX-License-Identifier: AGPL-3.0-only
"""Git sources: what the index alone holds, sources that share history, and a working tree that is in use."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import unittest
from unittest.mock import patch

from agent_braid import analysis
from agent_braid import analysis_reasons as reasons
from agent_braid import git_adapter
from agent_braid.git_adapter import analyze_git_with_provenance
from agent_braid.git_analysis_env import UnsafeGitCommand
from agent_braid.git_process import GitCommandBudget, GitExecutionCancelled, GitExecutionTimeout, GitProcessStartFailure
from agent_braid.tooling_mcp import ToolingConfig, ToolingService
from scripts import run_false_safe_corpus as corpus_runner
from tests.test_git_worktree_hidden import INDEPENDENT, HiddenTestCase


CHANGED = "changed during observation; ask again when nothing writes to it$"


class ValidityTestCase(HiddenTestCase):
    def classes(self, sources, **options):
        """``{(left, right): interaction}`` for several named sources."""
        request = self.request(self.base, self.base)
        request["operations"] = [
            {"instanceId": name, "attemptId": name + "-1", "dependencies": [], "uncertainPaths": [],
             "source": {"kind": "worktree", "path": str(value)} if isinstance(value, Path) else
                       {"kind": "commit", "revision": value}}
            for name, value in sources.items()]
        options = {"allow_moved_base": True, "textual_merge": True, **options}
        report, _ = analyze_git_with_provenance(request, **options)
        self.assertEqual(sum(report["summary"]["classifications"].values()), len(report["interactions"]))
        return {(item["left"], item["right"]): item for item in report["interactions"]}


class SkipWorktreeTests(ValidityTestCase):
    def test_a_skip_worktree_file_that_was_deleted_or_renamed_outside_a_sparse_checkout_is_hidden(self):
        branch = self.commit(self.base, "branch", {"a.txt": "a edited in the branch\n"})
        for name in ("deleted", "renamed"):
            with self.subTest(change=name):
                tree = self.tree(name)
                self.git("update-index", "--skip-worktree", "a.txt", cwd=tree)
                if name == "deleted":
                    (tree / "a.txt").unlink()
                else:
                    (tree / "a.txt").rename(tree / "moved.txt")
                (tree / "c.txt").write_text("visible\n")
                self.assert_hidden(self.pair(tree, branch)[0], reasons.HIDDEN_INDEX_MARK, "a.txt")
                plain, _ = self.pair(tree, branch, allow_moved_base=False, textual_merge=False)
                self.assertEqual((plain["classification"], plain["reasons"][0]), ("unknown", reasons.HIDDEN_INDEX_MARK))

    def test_the_check_of_a_sparse_entry_does_not_look_through_a_link(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "x").write_text("outside the tree\n")
        tree = self.root / "plain"
        (tree / "real").mkdir(parents=True)
        (tree / "real" / "x").write_text("x\n")
        os.symlink(outside, tree / "dir")
        asked = []
        lstat = os.lstat

        def recording(path, *args, **options):
            asked.append(os.fsdecode(path))
            return lstat(path, *args, **options)
        with patch.object(git_adapter.os, "lstat", recording):
            there = git_adapter._Disk(tree)
            self.assertTrue(there.holds("dir/x"))       # a link on the way: taken as there, and not followed
            self.assertTrue(there.holds("real/x"))
            self.assertTrue(there.holds("real"))
            self.assertFalse(there.holds("real/y"))
            self.assertFalse(there.holds("gone/deep/x"))
            self.assertTrue(there.holds("real/x/below"))  # a file where the path goes on
        self.assertNotIn(str(tree / "dir" / "x"), asked)
        self.assertFalse(any(path.startswith(str(outside)) for path in asked))


class StagedOnlyTests(ValidityTestCase):
    def staged(self, name, path, text):
        tree = self.tree(name)
        (tree / path).write_text(text)
        self.git("add", path, cwd=tree)
        (tree / "c.txt").write_text("visible\n")
        return tree

    def test_a_change_that_only_the_index_holds_is_never_independent(self):
        edits = self.commit(self.base, "edits", {"a.txt": "a edited in the branch\n"})
        adds = self.commit(self.base, "adds", {"new.txt": "added in the branch\n"})
        undone = self.staged("undone", "a.txt", "staged\n")
        (undone / "a.txt").write_text("a\n")
        deleted = self.staged("deleted", "new.txt", "staged\n")
        (deleted / "new.txt").unlink()
        for tree, branch, path in ((undone, edits, "a.txt"), (deleted, adds, "new.txt")):
            with self.subTest(path=path):
                interaction, provenance = self.pair(tree, branch)
                self.assert_hidden(interaction, reasons.HIDDEN_STAGED, path)
                self.assertEqual([item["path"] for item in provenance["operations"][0]["changes"]], ["c.txt"])
                self.assert_hidden(self.pair(branch, tree)[0], reasons.HIDDEN_STAGED, path)
                plain, _ = self.pair(tree, branch, allow_moved_base=False, textual_merge=False)
                self.assertEqual(plain["classification"], "unknown")
        self.assertEqual(self.pair(undone, adds)[0]["classification"], INDEPENDENT)  # staged on another path
        self.git("restore", "--staged", "a.txt", cwd=undone)  # the remedy of the sentence
        self.assertEqual(self.pair(undone, edits)[0]["classification"], INDEPENDENT)

    def test_a_staged_change_that_the_files_also_show_is_an_ordinary_change(self):
        edits = self.commit(self.base, "edits", {"a.txt": "a edited in the branch\n"})
        tree = self.staged("open", "a.txt", "staged and still there\n")
        interaction, _ = self.pair(tree, edits)
        self.assertEqual((interaction["classification"], interaction["reasons"][0]),
                         ("conflicting", reasons.OVERLAPPING_WRITE))
        self.assertNotIn(reasons.HIDDEN_STAGED, interaction["reasons"])  # the files show it: nothing is hidden

    def test_a_working_tree_past_the_base_whose_files_undo_a_committed_change(self):
        """The index is compared with the commit the source starts from, not with its ``HEAD``."""
        edits = self.commit(self.base, "edits", {"a.txt": "a edited in the branch\n"})
        ahead = self.commit(self.base, "ahead", {"a.txt": "a committed in the tree\n"}, branch=False)
        tree = self.root / "ahead"
        self.git("worktree", "add", "-q", "--detach", str(tree), ahead)
        (tree / "a.txt").write_text("a\n")               # as in the base again, in the files only
        (tree / "c.txt").write_text("visible\n")
        self.assert_hidden(self.pair(tree, edits)[0], reasons.HIDDEN_STAGED, "a.txt")
        plain, _ = self.pair(tree, edits, allow_moved_base=False, textual_merge=False)
        self.assertEqual((plain["classification"], plain["reasons"][0]), ("unknown", reasons.HIDDEN_STAGED))

    def test_an_ignored_file_of_one_working_tree_on_a_path_that_only_the_index_of_the_other_holds(self):
        hides = self.tree("hides")
        (hides / "ignored.txt").write_text("local\n")
        (hides / "c.txt").write_text("visible\n")
        stages = self.tree("stages")
        (stages / "ignored.txt").write_text("to be tracked\n")
        self.git("add", "-f", "ignored.txt", cwd=stages)
        (stages / "ignored.txt").unlink()
        (stages / "src" / "app.py").write_text("visible in the other\n")
        for left, right in ((hides, stages), (stages, hides)):
            for options in ({}, {"allow_moved_base": False, "textual_merge": False}):
                with self.subTest(left=left.name, options=options):
                    interaction, _ = self.pair(left, right, **options)
                    self.assertEqual((interaction["classification"], interaction["reasons"][0]),
                                     ("unknown", reasons.HIDDEN_UNTRACKED))
        nested = self.tree("nested")
        (nested / "vendor").mkdir()
        self.git("init", "-q", str(nested / "vendor" / "lib"))  # another repository where the other stages a file
        (nested / "c.txt").write_text("visible\n")
        below = self.tree("below")
        (below / "vendor" / "lib").mkdir(parents=True)
        (below / "vendor" / "lib" / "f.txt").write_text("to be tracked\n")
        self.git("add", "vendor/lib/f.txt", cwd=below)
        (below / "vendor" / "lib" / "f.txt").unlink()
        (below / "src" / "app.py").write_text("visible in the other\n")
        interaction, _ = self.pair(nested, below)
        self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.HIDDEN_NESTED))
        (hides / "ignored.txt").unlink()
        self.assertEqual(self.pair(hides, stages)[0]["classification"], INDEPENDENT)

    def test_two_working_trees_that_stage_or_mark_one_path(self):
        one = self.staged("one", "a.txt", "staged in one\n")
        (one / "a.txt").write_text("a\n")
        two = self.staged("two", "a.txt", "staged in two\n")
        (two / "a.txt").write_text("a\n")
        (two / "c.txt").write_text("c\n")  # as in the base: the two trees show different files
        (two / "src" / "app.py").write_text("visible in two\n")
        interaction, _ = self.pair(one, two)
        self.assertEqual((interaction["classification"], interaction["reasons"][0]), ("unknown", reasons.HIDDEN_STAGED))
        self.git("restore", "--staged", "a.txt", cwd=two)
        self.git("update-index", "--assume-unchanged", "a.txt", cwd=two)
        interaction, _ = self.pair(one, two)
        self.assertEqual(interaction["classification"], "unknown")
        self.assertEqual(set(interaction["reasons"][:2]), {reasons.HIDDEN_STAGED, reasons.HIDDEN_INDEX_MARK})


class SharedHistoryTests(ValidityTestCase):
    def setUp(self):
        super().setUp()
        self.first = self.commit(self.base, "first", {"a.txt": "a edited by first\n"})
        # On top of first: restores what first changed, and adds a file.
        self.second = self.commit(self.first, "second", {"a.txt": "a\n", "added.txt": "added by second\n"})

    def assert_ordered(self, interaction):
        self.assertEqual(interaction["classification"], "ordered", interaction)
        self.assertEqual(interaction["reasons"][0], reasons.SOURCE_ANCESTRY)
        self.assertIn("serialize-or-isolate", interaction["constraints"])
        self.assertNotIn("requires-execution-contract-before-parallelism", interaction["constraints"])
        self.assertEqual(interaction["evidence"]["assuranceClass"], 0)
        self.assertNotIn("completenessBasis", interaction)
        self.assertNotIn(reasons.PATHS_DISJOINT, interaction["reasons"])  # no leave to run them side by side

    def test_a_commit_on_top_of_the_other_is_ordered_whatever_its_paths(self):
        for options in ({}, {"allow_moved_base": False, "textual_merge": False}):
            with self.subTest(options=options):
                self.assert_ordered(self.pair(self.first, self.second, **options)[0])
                self.assert_ordered(self.pair(self.second, self.first, **options)[0])
        self.assertEqual(self.report["summary"]["classifications"]["ordered"], 1)
        stacked = self.commit(self.first, "stacked", {"c.txt": "c edited on top of first\n"})
        self.assert_ordered(self.pair(self.first, stacked)[0])  # both change a.txt from the base: no conflict, an order

    def test_two_sources_at_one_commit_and_three_in_a_line(self):
        self.assert_ordered(self.pair(self.second, self.second)[0])
        third = self.commit(self.second, "third", {"added.txt": "a\n", "src/app.py": "third\n"})
        apart = self.commit(self.base, "apart", {"apart.txt": "apart\n"})
        found = self.classes({"a-first": self.first, "b-second": self.second, "c-third": third, "d-apart": apart})
        for pair in (("a-first", "b-second"), ("b-second", "c-third"), ("a-first", "c-third")):
            self.assert_ordered(found[pair])
        for name in ("b-second", "c-third"):
            self.assertEqual(found[name, "d-apart"]["classification"], INDEPENDENT)

    def test_a_working_tree_whose_head_descends_from_a_commit_source_is_ordered_after_it(self):
        tree = self.root / "ahead"
        self.git("worktree", "add", "-q", "--detach", str(tree), self.first)
        (tree / "a.txt").write_text("a\n")              # undoes first in the files
        (tree / "c.txt").write_text("the work\n")
        self.assert_ordered(self.pair(tree, self.first)[0])

    def test_a_commit_on_top_of_the_head_of_a_working_tree_is_never_independent_of_it(self):
        tree = self.root / "below"
        self.git("worktree", "add", "-q", "--detach", str(tree), self.first)
        (tree / "a.txt").write_text("a\n")
        (tree / "c.txt").write_text("uncommitted work\n")
        interaction, _ = self.pair(tree, self.second)
        self.assertEqual((interaction["classification"], interaction["reasons"][0]),
                         ("unknown", reasons.SHARED_HISTORY))

    def test_two_branches_that_share_a_commit_the_base_does_not_hold(self):
        reverts = self.commit(self.first, "reverts", {"a.txt": "a\n", "one.txt": "one\n"})
        keeps = self.commit(self.first, "keeps", {"two.txt": "two\n"})
        interaction, _ = self.pair(reverts, keeps)
        self.assertEqual((interaction["classification"], interaction["reasons"][0]),
                         ("unknown", reasons.SHARED_HISTORY))
        plain, _ = self.pair(reverts, keeps, allow_moved_base=False, textual_merge=False)
        self.assertEqual(plain["classification"], "unknown")

    def test_sources_that_share_nothing_but_the_base_are_not_related(self):
        apart = self.commit(self.base, "apart", {"apart.txt": "apart\n"})
        self.assertEqual(self.pair(self.second, apart)[0]["classification"], INDEPENDENT)
        # A commit source that is the base itself is an ancestor of everything, and no source of its own work.
        plain, _ = self.pair(self.base, apart, allow_moved_base=False, textual_merge=False)
        self.assertEqual(plain["classification"], INDEPENDENT)
        tree = self.tree()
        (tree / "c.txt").write_text("the work\n")
        self.assertEqual(self.pair(tree, apart)[0]["classification"], INDEPENDENT)

    def test_a_history_that_hides_its_parents_is_never_independent(self):
        """``B`` made on ``A`` undoes it. A graft cuts the two apart; so does a shallow file, one merge further."""
        first = self.commit(self.base, "one", {"a.txt": "a edited\n"})
        undone = self.commit(first, "undone", {"a.txt": "a\n", "d.txt": "d\n"})
        apart = self.commit(self.base, "beside", {"beside.txt": "beside\n"})
        plain = {"allow_moved_base": False, "textual_merge": False}
        information = self.repo / ".git" / "info"
        information.mkdir(exist_ok=True)
        (information / "grafts").write_text(f"{undone} {self.base}\n")
        for options in (plain, {}):
            for pair in ((first, undone), (undone, first), (undone, apart)):
                with self.subTest(cut="graft", options=options):
                    interaction, _ = self.pair(*pair, **options)
                    self.assertEqual(interaction["classification"], "unknown")
                    self.assertIn(reasons.HISTORY_INCOMPLETE, interaction["reasons"])
        (information / "grafts").unlink()
        tree = self.git("rev-parse", undone + "^{tree}")
        merge = self.git("commit-tree", tree, "-p", self.base, "-p", undone, "-m", "merge")
        self.git("branch", "merged", merge)
        self.assert_ordered(self.pair(first, merge)[0])
        (self.repo / ".git" / "shallow").write_text(undone + "\n")
        for options in (plain, {}):
            for pair in ((first, merge), (merge, first)):
                with self.subTest(cut="shallow", options=options):
                    interaction, _ = self.pair(*pair, **options)
                    self.assertEqual((interaction["classification"], interaction["reasons"][0]),
                                     ("unknown", reasons.HISTORY_INCOMPLETE))
            self.assertEqual(self.pair(first, apart, **options)[0]["classification"], INDEPENDENT)
        self.assert_ordered(self.pair(undone, merge)[0])  # what the clone does show still counts
        # Two sources that each reach a cut commit: each of them loses its independence of a third.
        lost = self.commit(self.base, "lost", {"lost.txt": "lost\n"})
        tree = self.git("rev-parse", lost + "^{tree}")
        other = self.git("commit-tree", tree, "-p", self.base, "-p", lost, "-m", "other")
        self.git("branch", "other", other)
        (self.repo / ".git" / "shallow").write_text(f"{undone}\n{lost}\n")
        pairs = self.classes({"cut-1": merge, "cut-2": other, "third": apart})
        self.assertEqual({pair: item["classification"] for pair, item in pairs.items()}, dict.fromkeys(
            (("cut-1", "cut-2"), ("cut-1", "third"), ("cut-2", "third")), "unknown"))
        (self.repo / ".git" / "shallow").unlink()
        self.assertEqual(self.pair(merge, apart)[0]["classification"], INDEPENDENT)

    def test_a_graft_that_makes_the_history_a_cycle_is_never_independent(self):
        onto = self.commit(self.base, "onto", {"n.txt": "n\n"}, branch=False)
        first = self.commit(onto, "one", {"a.txt": "a edited\n"})
        undone = self.commit(first, "undone", {"a.txt": "a\n", "d.txt": "d\n"})
        (self.repo / ".git" / "info").mkdir(exist_ok=True)
        (self.repo / ".git" / "info" / "grafts").write_text(f"{onto} {self.base} {first}\n")
        for options in ({}, {"allow_moved_base": True, "textual_merge": True}):
            with self.subTest(options=options):
                report, _ = analyze_git_with_provenance(self.request(first, undone, base=onto), **options)
                self.assertEqual(report["interactions"][0]["classification"], "unknown")
                self.assertIn(reasons.HISTORY_INCOMPLETE, report["interactions"][0]["reasons"])

    def test_a_graft_leaves_no_pair_of_a_larger_request_independent(self):
        first = self.commit(self.base, "one", {"a.txt": "a edited\n"})
        undone = self.commit(first, "undone", {"a.txt": "a\n", "d.txt": "d\n"})
        apart = self.commit(self.base, "beside", {"beside.txt": "beside\n"})
        (self.repo / ".git" / "info").mkdir(exist_ok=True)
        (self.repo / ".git" / "info" / "grafts").write_text(f"{undone} {self.base}\n")
        found = self.classes({"a-apart": apart, "b-first": first, "c-undone": undone},
                             allow_moved_base=False, textual_merge=False)
        self.assertEqual([item["classification"] for item in found.values()], ["unknown"] * 3)

    def test_a_source_that_the_base_holds_already_is_related_to_nothing_in_either_order(self):
        apart = self.commit(self.base, "beside", {"beside.txt": "beside\n"})
        for sources in ((self.first, apart), (apart, self.first)):
            report, _ = analyze_git_with_provenance(self.request(*sources, base=self.second),
                                                    allow_moved_base=True, textual_merge=True)
            pair, = report["interactions"]
            self.assertEqual(pair["classification"], "unknown")
            self.assertIn(reasons.SOURCE_MERGED, pair["reasons"])
            self.assertNotIn(reasons.SHARED_HISTORY, pair["reasons"])

    def test_a_second_root_in_a_full_clone_cuts_nothing(self):
        apart = self.commit(self.base, "beside", {"beside.txt": "beside\n"})
        root = self.commit(None, "imported", {"imported.txt": "imported\n"})
        tree = self.git("rev-parse", apart + "^{tree}")
        merge = self.git("commit-tree", tree, "-p", self.base, "-p", root, "-m", "import")
        self.git("branch", "with-import", merge)
        far = self.commit(self.base, "far", {"far.txt": "far\n"})
        self.assertEqual(self.pair(merge, far)[0]["classification"], INDEPENDENT)

    def test_the_order_of_the_sources_and_one_on_the_base_do_not_matter(self):
        tree = self.root / "past"
        self.git("worktree", "add", "-q", "--detach", str(tree), self.first)
        (tree / "a.txt").write_text("a\n")
        (tree / "c.txt").write_text("the work\n")
        for pair in ((tree, self.second), (self.second, tree)):  # the commit does not hold what the tree did not commit
            self.assertEqual(self.pair(*pair)[0]["classification"], "unknown")
        for pair in ((tree, self.first), (self.first, tree)):
            self.assert_ordered(self.pair(*pair)[0])
        found = self.classes({"a-first": self.first, "b-second": self.second, "c-base": self.base},
                             allow_moved_base=False, textual_merge=False)
        self.assertEqual({pair: item["classification"] for pair, item in found.items()},
                         {("a-first", "b-second"): "ordered", ("a-first", "c-base"): INDEPENDENT,
                          ("b-second", "c-base"): INDEPENDENT})

    def test_a_long_history_past_the_base_is_read_piece_by_piece_and_never_refused(self):
        reach = git_adapter._Reach({"b": 1, "c": 2, "d": 4})
        for piece in (b"d a", b"\nb a\nc", b" a x\na ba", b"se\nx", b"\n"):
            reach(piece)
        self.assertEqual((reach.tips, reach.sets, reach.open), ({"d": 4, "b": 1, "c": 2}, {1, 2, 4, 7}, 2))
        self.assertEqual(reach.waiting, {"base": 7})  # only what is still to come is kept
        with self.assertRaisesRegex(git_adapter.InvalidGitAnalysis, "malformed Git commit listing"):
            reach(b"stranger base\n")
        commits = [self.second]
        for number in range(12):
            commits.append(self.commit(commits[-1], f"long{number}", {"long.txt": f"{number}\n"}))
        budget = GitCommandBudget(temp_root=self.root, max_command_output_bytes=500)
        request = self.request(self.second, commits[-1])
        report, _ = analyze_git_with_provenance(request, budget=budget)  # 14 commits of 82 bytes
        self.assert_ordered(report["interactions"][0])

    def test_sources_behind_a_moved_base_are_related_by_their_own_commits_only(self):
        moved = self.commit(self.base, "moved", {"moved.txt": "the base went on\n"}, branch=False)
        apart = self.commit(self.base, "apart", {"apart.txt": "apart\n"})
        report, _ = analyze_git_with_provenance(self.request(self.first, apart, base=moved),
                                                allow_moved_base=True, textual_merge=True)
        self.assertEqual(report["interactions"][0]["classification"], INDEPENDENT)
        report, _ = analyze_git_with_provenance(self.request(self.first, self.second, base=moved),
                                                allow_moved_base=True, textual_merge=True)
        self.assert_ordered(report["interactions"][0])


class MidwayTests(ValidityTestCase):
    """A working tree that a merge, a rebase or another stopped command left between two commits."""

    def assert_midway(self, interaction):
        self.assertEqual((interaction["classification"], interaction["reasons"][0]),
                         ("unknown", reasons.WORKTREE_MIDWAY), interaction)
        self.assertEqual(interaction["constraints"], ["serialize-unless-stronger-evidence"])
        self.assertEqual(interaction["evidence"]["assuranceClass"], 0)

    def test_a_merge_that_is_not_committed_is_never_independent_of_the_merged_source(self):
        first = self.commit(self.base, "first", {"a.txt": "a edited by first\n"})
        apart = self.commit(self.base, "apart", {"src/app.py": "apart\n"})
        tree = self.tree()
        self.git("merge", "-q", "--no-commit", "--no-ff", first, cwd=tree)
        self.git("checkout", "-q", self.base, "--", "a.txt", cwd=tree)  # backs the merged change out, index and file
        (tree / "d.txt").write_text("added in the tree\n")
        for options in ({}, {"allow_moved_base": False, "textual_merge": False}):
            with self.subTest(options=options):
                self.assert_midway(self.pair(tree, first, **options)[0])
                self.assert_midway(self.pair(first, tree, **options)[0])
        self.assert_midway(self.pair(tree, apart)[0])  # every pair of that tree, until the merge is made or given up
        report, _ = analyze_git_with_provenance(self.request(first, apart), allow_moved_base=True, textual_merge=True)
        self.assertEqual(report["interactions"][0]["classification"], INDEPENDENT)
        self.git("merge", "--abort", cwd=tree)  # the remedy of the sentence
        (tree / "d.txt").write_text("added in the tree\n")
        self.assertEqual(self.pair(tree, first)[0]["classification"], INDEPENDENT)

    def test_a_rebase_that_stopped_is_never_independent(self):
        onto = self.commit(self.base, "onto", {"n.txt": "the base went on\n"}, branch=False)
        one = self.commit(self.base, "one", {"c.txt": "c by one\n"}, branch=False)
        two = self.commit(one, "two", {"z.txt": "z by two\n"}, branch=False)
        branch = self.commit(onto, "branch", {"z.txt": "z by the branch\n"})
        tree = self.root / "rebasing"
        self.git("worktree", "add", "-q", "--detach", str(tree), two)
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("rebase", "-q", "-x", "exit 1", onto, cwd=tree)  # stops after the first commit: z.txt is not replayed
        self.assertFalse((tree / "z.txt").exists())
        for options in ({"allow_moved_base": True, "textual_merge": True}, {}):
            with self.subTest(options=options):
                report, _ = analyze_git_with_provenance(self.request(tree, branch, base=onto), **options)
                self.assert_midway(report["interactions"][0])
        self.git("rebase", "--abort", cwd=tree)  # the remedy of the sentence: the tree is on its two commits again
        report, _ = analyze_git_with_provenance(self.request(tree, branch, base=onto), allow_moved_base=True,
                                                textual_merge=True)
        self.assertEqual((report["interactions"][0]["classification"], report["interactions"][0]["reasons"][0]),
                         ("conflicting", reasons.OVERLAPPING_WRITE))

    def test_every_mark_of_a_stopped_command_counts_and_nothing_else_in_the_git_directory(self):
        branch = self.commit(self.base, "branch", {"src/app.py": "app edited\n"})
        tree = self.tree()
        (tree / "c.txt").write_text("visible\n")
        directory = Path(self.git("rev-parse", "--absolute-git-dir", cwd=tree))
        self.assertEqual(self.pair(tree, branch)[0]["classification"], INDEPENDENT)
        for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "REBASE_HEAD", "BISECT_LOG", "rebase-merge",
                     "rebase-apply", "sequencer"):
            with self.subTest(mark=name):
                if "-" in name or name == "sequencer":
                    (directory / name).mkdir()
                else:
                    (directory / name).write_text(self.base + "\n")
                self.assert_midway(self.pair(tree, branch)[0])
                plain, _ = self.pair(tree, branch, allow_moved_base=False, textual_merge=False)
                self.assert_midway(plain)
                if (directory / name).is_dir():
                    (directory / name).rmdir()
                else:
                    (directory / name).unlink()
        (directory / "ORIG_HEAD").write_text(self.base + "\n")  # left by a finished command
        (directory / "SQUASH_MSG").write_text("squashed\n")
        self.assertEqual(self.pair(tree, branch)[0]["classification"], INDEPENDENT)
        self.assertEqual(reasons.REASON_CODES[reasons.WORKTREE_MIDWAY], "history-incomplete")
        self.assertIn("then ask again", reasons.WORKTREE_MIDWAY)


class SparseSettingTests(ValidityTestCase):
    def test_the_setting_alone_is_no_sparse_checkout(self):
        """``core.sparseCheckout`` left true in the shared configuration, and no pattern file in the working tree."""
        self.git("config", "core.sparseCheckout", "true")
        branch = self.commit(self.base, "branch", {"a.txt": "a edited in the branch\n"})
        tree = self.tree()
        self.git("update-index", "--skip-worktree", "a.txt", cwd=tree)
        (tree / "a.txt").unlink()
        (tree / "c.txt").write_text("visible\n")
        self.assert_hidden(self.pair(tree, branch)[0], reasons.HIDDEN_INDEX_MARK, "a.txt")


class WorkingTreeInUseTests(ValidityTestCase):
    def test_what_a_tree_hides_is_listed_between_its_two_observations(self):
        edits = self.commit(self.base, "edits", {"a.txt": "a edited in the branch\n"})
        adds = self.commit(self.base, "adds", {"gen.dat": "added in the branch\n"})
        exclude = Path(self.git("rev-parse", "--path-format=absolute", "--git-path", "info/exclude"))
        exclude.parent.mkdir(exist_ok=True)
        for moment, branch in (("mark", edits), ("rule", adds)):
            tree = self.tree(moment)
            if moment == "mark":
                self.git("update-index", "--skip-worktree", "a.txt", cwd=tree)
                (tree / "a.txt").write_text("a edited behind the mark\n")
            else:
                exclude.write_text("gen.dat\n")
                (tree / "gen.dat").write_text("written in the tree\n")
            (tree / "c.txt").write_text("visible\n")
            original, order = git_adapter._hidden, []
            snapshot = git_adapter._snapshot

            def unhiding(place, *args, **options):
                if place["worktree"] == tree:
                    order.append("hidden")
                    if moment == "mark":
                        self.git("update-index", "--no-skip-worktree", "a.txt", cwd=tree)
                    else:
                        exclude.write_text("")
                return original(place, *args, **options)

            def recording(*args, **options):
                order.append("snapshot")
                return snapshot(*args, **options)
            with self.subTest(moment=moment), patch.object(git_adapter, "_hidden", unhiding), \
                    patch.object(git_adapter, "_snapshot", recording):
                # What stopped being hidden just before the listing is seen by the observation that follows it.
                with self.assertRaisesRegex(git_adapter.InvalidGitAnalysis, CHANGED):
                    self.pair(tree, branch)
                self.assertEqual(order[:3], ["snapshot", "hidden", "snapshot"])

    def test_the_stream_gives_git_no_input_and_its_failures_are_the_ones_of_any_command(self):
        listing = ("ls-files", "-v", "-z")
        started = []
        popen = subprocess.Popen

        def recording(command, **options):
            started.append(options)
            return popen(command, **options)
        with patch.object(git_adapter.subprocess, "Popen", recording):
            git_adapter._git_stream(self.repo, *listing, env=self.env, budget=None, sink=lambda _chunk: None)
        self.assertEqual(started[0]["stdin"], subprocess.DEVNULL)  # never the input of the server that asks

        def failing(command, **options):
            raise OSError("no such program")
        with patch.object(git_adapter.subprocess, "Popen", failing):
            with self.assertRaises(git_adapter.InvalidGitAnalysis):
                git_adapter._git_stream(self.repo, *listing, env=self.env, budget=None, sink=lambda _chunk: None)
            with self.assertRaises(GitProcessStartFailure):
                git_adapter._git_stream(self.repo, *listing, env=self.env, budget=GitCommandBudget(temp_root=self.root),
                                        sink=lambda _chunk: None)
        budget = GitCommandBudget(temp_root=self.root)
        with patch.object(GitCommandBudget, "_sample_child_usage", autospec=True) as sampled:
            git_adapter._git_stream(self.repo, *listing, env=self.env, budget=budget, sink=lambda _chunk: None)
        self.assertEqual(sampled.call_count, 1)  # the time and memory of the command are counted like any other

    def test_an_ignored_file_that_appears_during_the_observation_does_not_fail_the_call(self):
        branch = self.commit(self.base, "branch", {"src/app.py": "app edited\n"})
        tree = self.tree()
        (tree / "c.txt").write_text("visible\n")
        original, calls = git_adapter._snapshot, []

        def churning(*args, **options):
            result = original(*args, **options)
            calls.append(1)
            (tree / f"run{len(calls)}.log").write_text("written by a test run\n")
            (tree / "build").mkdir(exist_ok=True)
            (tree / "build" / f"o{len(calls)}").write_text("object\n")
            return result
        with patch.object(git_adapter, "_snapshot", churning):
            interaction, _ = self.pair(tree, branch)
        self.assertGreaterEqual(len(calls), 2)
        self.assertEqual(interaction["classification"], INDEPENDENT, interaction["reasons"])

    def test_a_visible_change_during_the_observation_is_still_refused(self):
        branch = self.commit(self.base, "branch", {"src/app.py": "app edited\n"})
        tree = self.tree()
        (tree / "c.txt").write_text("visible\n")
        original, calls = git_adapter._snapshot, []

        def writing(*args, **options):
            result = original(*args, **options)
            calls.append(1)
            (tree / "c.txt").write_text(f"visible, {len(calls)}\n")
            return result
        with patch.object(git_adapter, "_snapshot", writing):
            with self.assertRaisesRegex(git_adapter.InvalidGitAnalysis, CHANGED):
                self.pair(tree, branch)

    def big(self, sparse):
        # 3,000 entries in one command: a listing of about 130 kB, over the limits these tests set.
        index = {**self.env, "GIT_INDEX_FILE": str(self.repo / ".git" / f"index-wide-{sparse}")}
        blob = corpus_runner._git(self.repo, self.env, "hash-object", "-w", "--stdin", data=b"x\n")
        corpus_runner._git(self.repo, index, "read-tree", self.base)
        corpus_runner._git(self.repo, index, "update-index", "--index-info", data="".join(
            f"100644 {blob}\tpackages/p{number % 40}/src/component{number}.test.tsx\n" for number in range(3000)).encode())
        wide = corpus_runner._git(self.repo, self.env, "commit-tree", corpus_runner._git(self.repo, index, "write-tree"),
                                  "-p", self.base, "-m", "wide")
        tree = self.root / ("sparse" if sparse else "full")
        self.git("worktree", "add", "-q", "--detach", "--no-checkout", str(tree), wide)
        if sparse:
            self.git("sparse-checkout", "set", "--cone", "src", cwd=tree)
        self.git("checkout", "-q", "--detach", wide, cwd=tree)
        (tree / "src" / "app.py").write_text("app edited in the tree\n")
        branch = corpus_runner._commit(self.repo, self.env, wide, "far", write={"a.txt": "branch\n"})
        return self.request(tree, branch, base=wide)

    def test_the_index_listing_is_read_as_a_stream_and_is_under_no_output_limit(self):
        for sparse in (False, True):
            request = self.big(sparse)
            with self.subTest(sparse=sparse, budget=False), patch.object(git_adapter, "MAX_GIT_OUTPUT", 40_000):
                report, _ = analyze_git_with_provenance(request, allow_moved_base=True, textual_merge=True)
                self.assertEqual(report["interactions"][0]["classification"], INDEPENDENT)
            with self.subTest(sparse=sparse, budget=True), tempfile.TemporaryDirectory() as scratch:
                budget = GitCommandBudget(temp_root=Path(scratch), max_command_output_bytes=40_000)
                report, _ = analyze_git_with_provenance(request, allow_moved_base=True, textual_merge=True,
                                                        budget=budget)
                self.assertEqual(report["interactions"][0]["classification"], INDEPENDENT)
                self.assertLess(budget.output_bytes, 40_000)  # the listing is not kept, so it is not counted

    def test_marks_in_a_large_index_are_still_found(self):
        request = self.big(sparse=False)
        tree = Path(request["operations"][0]["source"]["path"])
        self.git("update-index", "--assume-unchanged", "a.txt", cwd=tree)
        (tree / "a.txt").write_text("behind the mark\n")
        with patch.object(git_adapter, "MAX_GIT_OUTPUT", 40_000):
            report, _ = analyze_git_with_provenance(request, allow_moved_base=True, textual_merge=True)
        self.assertEqual(report["interactions"][0]["reasons"][0], reasons.HIDDEN_INDEX_MARK)

    def test_the_marks_are_read_from_pieces_and_are_bounded(self):
        def listed(names: bytes) -> bytes:  # as ``git ls-files -v --stage -z`` writes them
            return b"".join(b"%s 100644 %s 0\t%s\0" % (name[:1], b"0" * 40, name[2:]) for name in names.split(b"\0") if name)
        marks = git_adapter._Marks(self.repo, None)
        whole = listed(b"H a.txt\0h marked.txt\0S skipped.txt\0s both.txt\0H tail.txt")
        for start in range(0, len(whole), 37):
            marks(whole[start:start + 37])
        self.assertEqual(marks.names, ["marked.txt", "skipped.txt", "both.txt"])
        self.assertEqual(marks.rest, b"")
        sparse = git_adapter._Marks(self.repo, git_adapter._Disk(self.repo))  # as in a sparse checkout: a.txt is there
        sparse(listed(b"S a.txt\0S gone/away.txt\0h gone/marked.txt\0S caf\xe9.txt"))
        self.assertEqual(sparse.names, ["a.txt", "gone/marked.txt"])
        with patch.object(git_adapter, "MAX_GIT_OUTPUT", 12):
            with self.assertRaisesRegex(git_adapter.InvalidGitAnalysis, "marked index entries exceed") as caught:
                git_adapter._Marks(self.repo, None)(listed(b"h 123456.txt\0h 7.txt"))
        self.assertTrue(caught.exception.fixed)

    def test_the_stream_stops_on_cancellation_on_a_refusal_of_its_sink_and_on_a_failure_of_git(self):
        listing = ("ls-files", "-v", "-z")
        cancel = threading.Event()

        def cancelling(_chunk):
            cancel.set()
            time.sleep(0.4)
        with tempfile.TemporaryDirectory() as scratch:
            budget = GitCommandBudget(temp_root=Path(scratch), cancel_event=cancel)
            with self.assertRaises(GitExecutionCancelled):
                git_adapter._git_stream(self.repo, *listing, env=self.env, budget=budget, sink=cancelling)
            self.assertEqual(budget.commands, 1)
            with self.assertRaises(GitExecutionCancelled):  # the budget refuses the next command before it starts
                git_adapter._git_stream(self.repo, *listing, env=self.env, budget=budget, sink=cancelling)

        def refusing(_chunk):
            raise git_adapter.InvalidGitAnalysis("refused by the sink")
        for budget in (None, GitCommandBudget(temp_root=self.root)):
            with self.subTest(budget=budget is not None):
                with self.assertRaisesRegex(git_adapter.InvalidGitAnalysis, "refused by the sink"):
                    git_adapter._git_stream(self.repo, *listing, env=self.env, budget=budget, sink=refusing)
                with self.assertRaisesRegex(git_adapter.InvalidGitAnalysis, "could not be made"):
                    git_adapter._git_stream(self.repo, "ls-files", "--no-such-option", env=self.env, budget=budget,
                                            sink=lambda _chunk: None)
                seen = []
                git_adapter._git_stream(self.repo, *listing, env=self.env, budget=budget, sink=seen.append)
                self.assertIn(b"H a.txt\0", b"".join(seen))
        with self.assertRaises(UnsafeGitCommand):
            git_adapter._git_stream(self.repo, "status", env=self.env, budget=None, sink=seen.append)

    def test_a_listing_that_does_not_end_is_stopped_at_the_time_limit_of_a_command(self):
        popen = subprocess.Popen

        def endless(_command, **options):
            return popen([sys.executable, "-c", "import time; time.sleep(60)"], **options)
        for budget, failure in ((None, git_adapter.InvalidGitAnalysis),
                                (GitCommandBudget(temp_root=self.root), GitExecutionTimeout)):
            with self.subTest(budget=budget is not None), patch.object(git_adapter, "COMMAND_SECONDS", 0.3), \
                    patch.object(git_adapter.subprocess, "Popen", endless):
                start = time.monotonic()
                with self.assertRaises(failure):
                    git_adapter._git_stream(self.repo, "ls-files", "-v", "-z", env=self.env, budget=budget,
                                            sink=lambda _chunk: None)
                self.assertLess(time.monotonic() - start, 20)

    def test_the_hidden_paths_of_a_source_are_listed_once(self):
        tree = self.tree()
        (tree / "c.txt").write_text("visible\n")
        seen, streamed = [], []

        def recording(original, found):
            def run(cwd, *args, **options):
                found.append(args)
                return original(cwd, *args, **options)
            return run
        with patch.object(git_adapter, "_git", recording(git_adapter._git, seen)), \
                patch.object(git_adapter, "_git_stream", recording(git_adapter._git_stream, streamed)):
            self.pair(tree, self.commit(self.base, "branch", {"src/app.py": "app edited\n"}))
        # What is read once is read to its end, so not through `_git`: see `_listing`.
        for option in ("--ignored", "--cached"):
            self.assertEqual([sum(option in args for args in found) for found in (seen, streamed)], [0, 1], option)
        self.assertFalse(any("core.untrackedCache=false" in args for args in (*seen, *streamed)))

    def test_a_name_that_is_not_utf8_among_the_hidden_ones_does_not_fail_the_call(self):
        tree = self.tree()
        (tree / "c.txt").write_text("visible\n")
        (tree / "ignored.txt").write_text("local\n")
        original = git_adapter._listing

        def with_bytes(cwd, *args, **options):
            names = original(cwd, *args, **options)
            return [*names, b"caf\xe9.log", b"build\xff/"] if "--ignored" in args else names
        branch = self.commit(self.base, "branch", {"src/app.py": "app edited\n"})
        tracks = self.commit(self.base, "tracks", {"ignored.txt": "tracked\n"})
        with patch.object(git_adapter, "_listing", with_bytes):
            self.assertEqual(self.pair(tree, branch)[0]["classification"], INDEPENDENT)
            self.assert_hidden(self.pair(tree, tracks)[0], reasons.HIDDEN_UNTRACKED, "ignored.txt")


class IgnoredDirectoryTests(ValidityTestCase):
    def test_a_whole_ignored_directory_hides_only_what_is_there(self):
        tree = self.tree()
        (tree / "build" / "deep").mkdir(parents=True)
        (tree / "build" / "o.txt").write_text("object\n")
        (tree / "build" / "deep" / "p.txt").write_text("object\n")
        (tree / "only" / "deep").mkdir(parents=True)
        (tree / "only" / "deep" / "z.log").write_text("log\n")
        (tree / "c.txt").write_text("visible\n")
        for name, path, hidden in (("beside", "build/settings.json", False), ("same", "build/o.txt", True),
                                   ("below", "build/o.txt/inner", True), ("dir", "build/deep", True),
                                   ("under", "build/deep/q.txt", False), ("sibling", "only/other.txt", False),
                                   ("case", "Build/x.txt", True), ("log", "only/deep/z.log", True)):
            with self.subTest(path=path):
                interaction, _ = self.pair(tree, self.commit(self.base, name, {path: "tracked in the branch\n"}))
                if hidden:
                    self.assert_hidden(interaction, reasons.HIDDEN_UNTRACKED, path)
                else:
                    self.assertEqual(interaction["classification"], INDEPENDENT, interaction["reasons"])
                    self.assertEqual(interaction["sharedResources"], [])

    def exact(self):
        """``os.lstat`` as on a file system that tells letter cases and normalization forms apart."""
        lstat = os.lstat

        def exact_lstat(path, *args, **options):
            name = os.fsdecode(path)
            # The root has no name to compare; the look at who can change the place asks for it.
            if os.path.basename(name) and os.path.basename(name) not in os.listdir(os.path.dirname(name) or "."):
                raise FileNotFoundError(name)
            return lstat(path, *args, **options)
        return patch.object(git_adapter.os, "lstat", exact_lstat)

    def test_a_name_in_another_spelling_below_a_whole_ignored_directory_is_there(self):
        """Where the file system keeps ``Out.o`` and ``out.o`` apart, the look at one name finds nothing."""
        tree = self.tree()
        (tree / "build" / "Deep").mkdir(parents=True)
        (tree / "build" / "Out.o").write_text("object\n")
        (tree / "build" / "Deep" / "caf\u00e9.o").write_text("object\n")
        (tree / "c.txt").write_text("visible\n")
        with self.exact():
            there = git_adapter._Disk(tree)
            self.assertFalse(there.holds("build/out.o"))  # the exact look, as for the entries of a sparse checkout
            self.assertTrue(there.holds("build/out.o", spellings=True))
            self.assertTrue(there.holds("build/deep/new.o", spellings=True))
            self.assertTrue(there.holds("build/Deep/cafe\u0301.o", spellings=True))
            self.assertFalse(there.holds("build/Deep/other.o", spellings=True))
            self.assertFalse(there.holds("build/gone/out.o", spellings=True))
            with patch.object(git_adapter, "DIRECTORY_NAMES", 1):  # too many names to compare: taken as there
                self.assertTrue(git_adapter._Disk(tree).holds("build/other.o", spellings=True))
            for name, path, hidden in (("case", "build/out.o", True), ("above", "build/deep/new.o", True),
                                       ("other", "build/Deep/new.o", False)):
                with self.subTest(path=path):
                    interaction, _ = self.pair(tree, self.commit(self.base, name, {path: "tracked in the branch\n"}))
                    if hidden:
                        self.assert_hidden(interaction, reasons.HIDDEN_UNTRACKED, path)
                    else:
                        self.assertEqual(interaction["classification"], INDEPENDENT, interaction["reasons"])

    def test_an_ignored_name_beside_the_directory_that_meets_the_path_in_another_spelling(self):
        """As a file system that keeps ``build`` and ``BUILD`` apart lists it: an ignored file below ``BUILD``."""
        tree = self.tree()
        (tree / "build").mkdir()
        (tree / "build" / "o.txt").write_text("object\n")
        (tree / "c.txt").write_text("visible\n")
        branch = self.commit(self.base, "branch", {"build/new.txt": "tracked in the branch\n"})
        self.assertEqual(self.pair(tree, branch)[0]["classification"], INDEPENDENT)
        original = git_adapter._listing

        def with_another(cwd, *args, **options):
            names = original(cwd, *args, **options)
            return [*names, b"BUILD/new.txt"] if "--ignored" in args else names
        with patch.object(git_adapter, "_listing", with_another):
            self.assert_hidden(self.pair(tree, branch)[0], reasons.HIDDEN_UNTRACKED, "build/new.txt")

    def test_the_ignored_names_are_indexed_once_whatever_the_other_source_adds_below_the_directory(self):
        tree = self.tree()
        (tree / "build").mkdir()
        (tree / "build" / "keep.bin").write_text("object\n")
        for number in range(300):
            (tree / f"run{number}.log").write_text("log\n")
        (tree / "c.txt").write_text("visible\n")
        built = []

        class Counting(git_adapter._Paths):
            def __init__(self, *args):
                built.append(1)
                super().__init__(*args)
        counts = []
        for files in (2, 60):
            branch = self.commit(self.base, f"adds{files}", {f"build/gen/f{number}.txt": "x\n" for number in range(files)})
            built.clear()
            with patch.object(git_adapter, "_Paths", Counting):
                self.assertEqual(self.pair(tree, branch)[0]["classification"], INDEPENDENT)
            counts.append(len(built))
        self.assertEqual(counts[0], counts[1])  # not one index for each path of the other source
        self.assertLessEqual(counts[1], 4)

    def test_paths_without_some_of_them_is_the_index_of_the_others(self):
        names = ["build", "Build", "build/o.txt", "dist", "lib/a", "Lib/b", "caf\u00e9", "cafe\u0301/x", "run.log",
                 "a/b/c", "a/B/d", "x y", "node_modules"]
        asked = names + ["build/new.txt", "BUILD/new.txt", "dist/gen/x", "lib/c", "a/b", "a", "other", "LIB/a",
                         "node_modules/pkg/index.js", "cafe\u0301"]
        whole = git_adapter._Paths(names)
        for without in ([], ["build"], ["dist"], ["build", "Build"], ["lib/a"], ["a/b/c", "a/B/d"], ["node_modules"]):
            rest = git_adapter._Paths([name for name in names if name not in without])
            for path in asked:
                with self.subTest(without=without, path=path):
                    self.assertEqual(whole.meets(path, without), rest.meets(path))
        self.assertTrue(whole.meets("dist/gen/x"))
        self.assertFalse(whole.meets("dist/gen/x", ["dist"]))

    def test_thousands_of_spellings_are_asked_in_seconds_and_a_late_or_cancelled_call_stops_inside_the_list(self):
        names = ["".join(letter.upper() if number >> bit & 1 else letter for bit, letter in enumerate("abcdefghijklm")) + "/f"
                 for number in range(8000)]
        started = time.monotonic()
        index = git_adapter._Paths(names)
        self.assertTrue(all(index.meets(name + "x") for name in names))
        self.assertFalse(git_adapter._Paths(names[:1]).meets(names[0] + "x"))
        self.assertFalse(index.meets(names[0] + "x", names[1:]))
        self.assertTrue(index.meets(names[0] + "x", names[2:]))
        self.assertLess(time.monotonic() - started, 5)
        cancel = threading.Event()
        for error, options, stop in ((GitExecutionCancelled, {"cancel_event": cancel}, lambda budget: cancel.set()),
                                     (GitExecutionTimeout, {}, lambda budget: setattr(budget, "wall_seconds", 0))):
            for left, right in ((["other"], names), (names, ["other"])):
                budget, seen = GitCommandBudget(temp_root=self.root, **options), []

                def listed(items):
                    for item in items:
                        seen.append(item)
                        if len(seen) == 40:
                            stop(budget)
                        yield item
                cancel.clear()
                with self.subTest(error=error.__name__, indexed=len(right)), self.assertRaises(error):
                    git_adapter._paths_overlap(*((listed(side) if len(side) > 1 else side) for side in (left, right)), budget)
                self.assertEqual(len(seen), 40)

    def test_paths_in_too_many_nested_directories_are_refused_before_they_fill_the_memory(self):
        deep = ["/".join([f"d{number}"] * 480 + ["f"]) for number in range(200)]
        with self.assertRaisesRegex(git_adapter.InvalidGitAnalysis, "too many nested directories") as caught:
            git_adapter._Paths(deep)
        self.assertTrue(caught.exception.fixed)
        self.assertTrue(git_adapter._Paths(deep[:50]).meets("d0/d0"))
        with patch.object(git_adapter, "INDEX_SIZE", 20_000):  # a directory that paths share counts once
            git_adapter._Paths([f"a/b/c/{number}" for number in range(10)])
            spellings = ["/".join("dD"[number >> bit & 1] for bit in range(4)) + "/f" for number in range(16)]
            for names in ([f"{number}/b/c/d" for number in range(10)], spellings, [f"{number}" * 100 for number in range(60)]):
                with self.assertRaises(git_adapter.InvalidGitAnalysis):
                    git_adapter._Paths(names)

    def test_the_estimate_of_an_index_stays_above_its_memory(self):
        shapes = {
            "own directories": ["/".join([f"d{number}"] * 60 + ["f"]) for number in range(60)],
            "shared directories": [f"packages/p{number // 20}/src/lib/file-{number}.js" for number in range(3000)],
            "one directory": [f"dir/{number}" for number in range(3000)],
            "spellings": ["/".join(("A" if number >> bit & 1 else "a") for bit in range(7)) + "/d" * 40 + "/f"
                          for number in range(100)],
            "folded slash": ["\uff0f".join(["ab"] * 60) + str(number) for number in range(60)],
            "one folded name": ["\uff0f".join(["a"] * 1500)],
            "short names": ["/".join(["ab"] * 40) + f"/{number}" for number in range(1000)],
            "short names that are not Latin": ["/".join(["\u0436"] * 40) + f"/{number}" for number in range(1000)],
            "one symbol": ["/".join(["\U0001f600"] * 40) + f"/{number}" for number in range(1000)],
            "expanding letters": ["/".join(["\ufdfa" * 20] * 5) + str(number) for number in range(200)],
        }
        for shape, names in shapes.items():
            with self.subTest(shape=shape):
                tracemalloc.start()
                index = git_adapter._Paths(names)
                used = tracemalloc.get_traced_memory()[0]
                tracemalloc.stop()
                self.assertGreater(index.size, used)
                self.assertLess(index.size, 8 * used)  # and near enough to refuse no ordinary repository

    def test_one_name_that_folds_to_many_segments_is_refused_before_it_is_indexed(self):
        with patch.object(git_adapter._Paths, "_count") as counted, \
                self.assertRaisesRegex(git_adapter.InvalidGitAnalysis, "too many nested directories"):
            git_adapter._Paths(["\uff0f".join(["a"] * 20_000)])
        counted.assert_not_called()

    def test_the_layout_of_an_agent_host_keeps_its_answers(self):
        """`.claude/` ignored as a whole, with a linked worktree below it: a branch that adds a setting is independent."""
        self.git("worktree", "add", "-q", "--detach", str(self.repo / ".claude" / "worktrees" / "agent-1"), self.base)
        exclude = Path(self.git("rev-parse", "--path-format=absolute", "--git-path", "info/exclude"))
        exclude.parent.mkdir(exist_ok=True)
        exclude.write_text(".claude/\nnode_modules/\n.venv/\n")
        for name in ("node_modules/pkg", ".venv/lib"):
            (self.repo / name).mkdir(parents=True)
            (self.repo / name / "index.js").write_text("vendored\n")
        (self.repo / "c.txt").write_text("c edited in the main checkout\n")
        adds = self.commit(self.base, "adds", {".claude/settings.json": "{}\n", "package.json": "{}\n"})
        interaction, _ = self.pair(self.repo, adds)
        self.assertEqual(interaction["classification"], INDEPENDENT, interaction["reasons"])
        inside = self.commit(self.base, "inside", {".claude/worktrees/agent-1/a.txt": "tracked there\n"})
        self.assert_hidden(self.pair(self.repo, inside)[0], reasons.HIDDEN_UNTRACKED, ".claude/worktrees/agent-1/a.txt")

    def test_a_nested_repository_has_a_remedy_of_its_own(self):
        nested = self.repo / "tools" / "agent-1"
        self.git("worktree", "add", "-q", "--detach", str(nested), self.base)
        (self.repo / "c.txt").write_text("c edited in the main checkout\n")
        below = self.commit(self.base, "below", {"tools/agent-1/a.txt": "tracked there\n"})
        interaction, _ = self.pair(self.repo, below)
        self.assert_hidden(interaction, reasons.HIDDEN_NESTED, "tools/agent-1/a.txt")
        self.assertIn("a source of its own", reasons.HIDDEN_NESTED)
        self.assertNotIn("commit it", reasons.HIDDEN_NESTED)
        self.assertNotIn("nested", reasons.HIDDEN_UNTRACKED)
        self.assertEqual(reasons.REASON_CODES[reasons.HIDDEN_NESTED], "external-effect")
        self.assertEqual(reasons.REASON_CODES[reasons.HIDDEN_STAGED], "external-effect")
        self.assertEqual(reasons.REASON_CODES[reasons.SHARED_HISTORY], "source-ancestry")


class ObservedBasisTests(ValidityTestCase):
    def test_an_independent_git_pair_is_not_said_to_be_declared_only(self):
        tree = self.tree()
        (tree / "c.txt").write_text("visible\n")
        interaction, _ = self.pair(tree, self.commit(self.base, "branch", {"src/app.py": "app edited\n"}))
        self.assertEqual(interaction["classification"], INDEPENDENT)
        self.assertNotIn("completenessBasis", interaction)
        plain, _ = self.pair(tree, self.commit(self.base, "other", {"a.txt": "edited\n"}),
                             allow_moved_base=False, textual_merge=False)
        self.assertNotIn("completenessBasis", plain)

    def test_a_declared_aim_pair_still_says_so(self):
        def record(name, resource):
            return {"aimVersion": "0.2.0-draft", "instanceId": name, "attemptId": name, "dependencies": [],
                    "definition": {"id": "d", "digest": "sha256:" + "0" * 64}, "inputDigest": "sha256:" + "0" * 64,
                    "readVersions": {}, "evidence": [{"method": "declared"}],
                    "effects": {"declared": [{"kind": "write", "resource": resource}], "inferred": [], "observed": [],
                                "coverage": {"status": "complete", "domain": "d", "method": "m"}}}
        interaction, = analysis.analyze([record("one", "repo://app/a"), record("two", "repo://app/b")])["interactions"]
        self.assertEqual(interaction["completenessBasis"], "declared-not-observed")


class FingerprintTests(ValidityTestCase):
    def test_the_fingerprint_holds_an_edit_that_keeps_size_and_time_whatever_the_repository_trusts(self):
        tree = self.tree()
        old = (978_307_200, 978_307_200)
        os.utime(tree / "a.txt", old)
        self.git("update-index", "--refresh", cwd=tree)
        self.git("config", "core.trustctime", "false")
        self.git("config", "core.checkStat", "minimal")
        branch = self.commit(self.base, "branch", {"src/app.py": "app edited\n"})
        time.sleep(1.1)
        snapshots = []
        for text in ("b\n", "d\n"):
            (tree / "a.txt").write_text(text)
            os.utime(tree / "a.txt", old)
            _, provenance = self.pair(tree, branch)
            self.assertEqual(provenance["operations"][0]["changes"], [{"status": "M", "path": "a.txt"}])
            snapshots.append(provenance["operations"][0]["snapshot"])
        self.assertNotEqual(*snapshots)


class RecreatedRootTests(ValidityTestCase):
    def test_a_stale_root_that_exists_again_gets_the_ordinary_refusal(self):
        results = self.root / "results"
        results.mkdir()
        far = self.commit(self.base, "far", {"src/app.py": "app edited\n"})
        tree = self.tree()
        (tree / "c.txt").write_text("visible\n")
        service = ToolingService(ToolingConfig(self.repo, results, stale_worktree_roots=(tree,)))
        envelope = service.invoke("analyze-work", {"kind": "git", "request": self.request(tree, far)}, threading.Event())
        self.assertEqual(envelope["status"], "refused")
        self.assertNotIn("no longer exists", envelope["summary"])
        self.assertIn("outside the configured source root or operator allowlist", envelope["summary"])


if __name__ == "__main__":
    unittest.main()
