# SPDX-License-Identifier: AGPL-3.0-only
"""A working-tree source: what Git does not compare there never makes a pair independent."""

from __future__ import annotations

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
from agent_braid import git_adapter
from agent_braid.git_adapter import analyze_git_with_provenance
from agent_braid.system_one_shadow import REASON_TABLE
from agent_braid.tooling_mcp import ToolingConfig, ToolingService
from scripts import run_false_safe_corpus as corpus_runner

INDEPENDENT = "independent-candidate"
BASE = {"a.txt": "a\n", "c.txt": "c\n", "src/app.py": "app\n", ".gitignore": "ignored.txt\nbuild/\n*.log\n"}


class HiddenTestCase(unittest.TestCase):
    """``repo`` is the main checkout on ``main``; ``tree()`` adds a linked worktree at the base."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        home = self.root / "home"
        home.mkdir()
        self.env = corpus_runner._git_env(home)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.base = self.commit(None, "base", BASE)
        self.git("update-ref", "refs/heads/main", self.base)
        self.git("reset", "-q", "--hard", self.base)
        # The user's ignore file is whatever a test names, never the one of the person who runs the tests.
        self.user_ignore = None
        patcher = patch.object(git_adapter, "user_excludes_file", lambda _budget=None: self.user_ignore)
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, *args, cwd=None) -> str:
        return corpus_runner._git(cwd or self.repo, self.env, *args)

    def commit(self, parent, name, write, branch=True) -> str:
        commit = corpus_runner._commit(self.repo, self.env, parent, name, write=write)
        if parent and branch:
            self.git("update-ref", f"refs/heads/{name}", commit)
        return commit

    def tree(self, name="tree") -> Path:
        path = self.root / name
        self.git("worktree", "add", "-q", "--detach", str(path), self.base)
        return path

    def request(self, left, right, base=None) -> dict:
        def source(value):
            return {"kind": "worktree", "path": str(value)} if isinstance(value, Path) else {
                "kind": "commit", "revision": value}
        return {"gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(self.repo),
                "baseRevision": base or self.base,
                "operations": [{"instanceId": name, "attemptId": name + "-1", "source": source(value),
                                "dependencies": [], "uncertainPaths": []}
                               for name, value in (("left", left), ("right", right))]}

    def pair(self, left, right, **options):
        """The one interaction and the provenance, with the options of the tool surface unless given."""
        options = {"allow_moved_base": True, "textual_merge": True, **options}
        report, provenance = analyze_git_with_provenance(self.request(left, right), **options)
        interaction, = report["interactions"]
        self.assertFalse(report["executionAuthorization"])
        for sentence in interaction["reasons"]:
            self.assertIn(sentence, REASON_TABLE)
        self.assertEqual(report["summary"]["classifications"][interaction["classification"]], 1)
        self.report = report
        return interaction, provenance

    def assert_hidden(self, interaction, sentence, path):
        self.assertEqual(interaction["classification"], "unknown", interaction)
        self.assertEqual(interaction["reasons"][0], sentence)
        self.assertEqual(interaction["constraints"], ["serialize-unless-stronger-evidence"])
        self.assertEqual(interaction["evidence"]["assuranceClass"], 0)
        self.assertNotIn("completenessBasis", interaction)
        # The path is named where the caller reads it: the resource of the other source.
        self.assertTrue(any(resource.endswith("/" + path) for resource in interaction["sharedResources"]),
                        interaction["sharedResources"])


class IndexMarkTests(HiddenTestCase):
    def marked(self, flag):
        tree = self.tree("tree" + flag)
        self.git("update-index", flag, "a.txt", cwd=tree)
        (tree / "a.txt").write_text("a edited in the tree\n")
        (tree / "c.txt").write_text("c edited in the tree\n")
        return tree

    def test_an_edit_under_an_index_mark_against_a_branch_that_edits_the_file_is_never_independent(self):
        branch = self.commit(self.base, "branch", {"a.txt": "a edited in the branch\n"})
        for flag in ("--assume-unchanged", "--skip-worktree"):
            with self.subTest(flag=flag):
                tree = self.marked(flag)
                interaction, provenance = self.pair(tree, branch)
                self.assert_hidden(interaction, reasons.HIDDEN_INDEX_MARK, "a.txt")
                # Git still does not list the file as a change of the tree, and the adapter invents none.
                self.assertEqual([item["path"] for item in provenance["operations"][0]["changes"]], ["c.txt"])
                self.git("update-index", flag.replace("--", "--no-"), "a.txt", cwd=tree)
                self.assertEqual(self.pair(tree, branch)[0]["classification"], "conflicting")  # the remedy of the sentence

    def test_a_mark_on_a_path_that_the_other_source_leaves_alone_changes_nothing(self):
        branch = self.commit(self.base, "branch", {"src/app.py": "app edited\n"})
        interaction, _ = self.pair(self.marked("--assume-unchanged"), branch)
        self.assertEqual(interaction["classification"], INDEPENDENT)
        self.assertEqual(interaction["reasons"][0], reasons.PATHS_DISJOINT)
        self.assertEqual(interaction["sharedResources"], [])

    def test_a_marked_file_that_was_deleted_and_a_mark_under_a_name_in_another_letter_case(self):
        tree = self.tree()
        self.git("update-index", "--assume-unchanged", "a.txt", "src/app.py", cwd=tree)
        (tree / "a.txt").unlink()
        (tree / "c.txt").write_text("visible\n")
        for name, write in (("edits", {"a.txt": "branch\n"}), ("case", {"SRC/app.py": "branch\n"})):
            with self.subTest(branch=name):
                interaction, _ = self.pair(tree, self.commit(self.base, name, write))
                self.assertEqual(interaction["classification"], "unknown")
                self.assertEqual(interaction["reasons"][0], reasons.HIDDEN_INDEX_MARK)

    def test_two_working_trees_that_mark_the_same_path_are_never_independent(self):
        trees = []
        for name in ("one", "two"):
            tree = self.tree(name)
            self.git("update-index", "--assume-unchanged", "a.txt", cwd=tree)
            (tree / "a.txt").write_text(f"a edited in {name}\n")
            (tree / f"{name}.txt").write_text("visible\n")
            trees.append(tree)
        interaction, _ = self.pair(*trees)
        self.assertEqual(interaction["classification"], "unknown")
        self.assertEqual(interaction["reasons"][0], reasons.HIDDEN_INDEX_MARK)
        self.git("update-index", "--no-assume-unchanged", "a.txt", cwd=trees[1])
        self.git("update-index", "--assume-unchanged", "c.txt", cwd=trees[1])
        open_edit, _ = self.pair(*trees)  # two now holds its edit of a.txt in the open, and one still hides its own
        self.assert_hidden(open_edit, reasons.HIDDEN_INDEX_MARK, "a.txt")
        (trees[1] / "a.txt").write_text("a\n")
        self.assertEqual(self.pair(*trees)[0]["classification"], INDEPENDENT)  # marks on two different paths

    def test_a_sparse_checkout_is_not_a_hidden_change(self):
        """Skip-worktree on files that are absent is the normal state of a sparse checkout."""
        wide = self.commit(self.base, "wide", {f"big/d{index % 20}/f{index}.txt": "big\n" for index in range(400)},
                           branch=False)
        tree = self.root / "sparse"
        self.git("worktree", "add", "-q", "--detach", "--no-checkout", str(tree), wide)
        self.git("sparse-checkout", "set", "--cone", "src", cwd=tree)
        self.git("checkout", "-q", "--detach", wide, cwd=tree)
        self.assertFalse((tree / "big").exists())
        self.assertIn("S big/d0/f0.txt", self.git("ls-files", "-v", cwd=tree))
        (tree / "src" / "app.py").write_text("app edited in the tree\n")
        branch = corpus_runner._commit(self.repo, self.env, wide, "far", write={"big/d0/f0.txt": "branch\n"})
        report, _ = analyze_git_with_provenance(self.request(tree, branch, base=wide),
                                                allow_moved_base=True, textual_merge=True)
        interaction, = report["interactions"]
        self.assertEqual(interaction["classification"], INDEPENDENT, interaction["reasons"])
        # A file that is there in spite of its mark is one that Git does not compare.
        self.git("config", "--worktree", "core.sparseCheckout", "false", cwd=tree)
        (tree / "big" / "d0").mkdir(parents=True)
        (tree / "big" / "d0" / "f0.txt").write_text("written behind the mark\n")
        report, _ = analyze_git_with_provenance(self.request(tree, branch, base=wide),
                                                allow_moved_base=True, textual_merge=True)
        interaction, = report["interactions"]
        self.assertNotEqual(interaction["classification"], INDEPENDENT)


class IgnoredFileTests(HiddenTestCase):
    def test_an_ignored_file_on_a_path_that_a_branch_tracks_is_never_independent(self):
        for path in ("ignored.txt", "build/o.txt", "deep/er/trace.log"):
            with self.subTest(path=path):
                tree = self.tree("tree-" + path.replace("/", "-"))
                (tree / path).parent.mkdir(parents=True, exist_ok=True)
                (tree / path).write_text("written in the tree\n")
                (tree / "c.txt").write_text("visible\n")
                branch = self.commit(self.base, "tracks-" + path.replace("/", "-"), {path: "tracked in the branch\n"})
                self.assert_hidden(self.pair(tree, branch)[0], reasons.HIDDEN_UNTRACKED, path)
                self.assert_hidden(self.pair(branch, tree)[0], reasons.HIDDEN_UNTRACKED, path)

    def test_a_file_hidden_by_the_exclude_file_or_by_the_ignore_file_of_the_user(self):
        branch = self.commit(self.base, "adds", {"notes/private.md": "branch\n"})
        tree = self.tree()
        (tree / "notes").mkdir()
        (tree / "notes" / "private.md").write_text("tree\n")
        (tree / "c.txt").write_text("visible\n")
        self.assertEqual(self.pair(tree, branch)[0]["classification"], "conflicting")  # in the open
        exclude = Path(self.git("rev-parse", "--git-path", "info/exclude", cwd=tree))
        exclude.parent.mkdir(exist_ok=True)
        exclude.write_text("private.md\n")
        self.assert_hidden(self.pair(tree, branch)[0], reasons.HIDDEN_UNTRACKED, "notes/private.md")
        exclude.write_text("")
        self.user_ignore = str(self.root / "user-ignore")
        Path(self.user_ignore).write_text("notes/\n")
        self.assert_hidden(self.pair(tree, branch)[0], reasons.HIDDEN_UNTRACKED, "notes/private.md")

    def test_ignored_files_on_paths_that_nobody_else_writes_are_normal(self):
        branch = self.commit(self.base, "branch", {"src/app.py": "app edited\n", "builder/x": "near the name\n"})
        trees = []
        for name in ("one", "two"):
            tree = self.tree(name)
            (tree / "build" / "deep").mkdir(parents=True)
            for index in range(30):
                (tree / "build" / "deep" / f"o{index}.o").write_text("object\n")
            (tree / "ignored.txt").write_text("local\n")
            (tree / "run.log").write_text("log\n")
            (tree / f"{name}.txt").write_text("visible\n")
            trees.append(tree)
        for left, right in ((trees[0], branch), (trees[0], trees[1])):
            interaction, _ = self.pair(left, right)
            self.assertEqual(interaction["classification"], INDEPENDENT, interaction["reasons"])
            self.assertEqual(interaction["sharedResources"], [])
        self.assertTrue(any("ignored files" in limit for limit in self.report["limits"]))

    def test_the_ignored_files_are_listed_by_directory_and_not_one_by_one(self):
        tree = self.tree()
        (tree / "build").mkdir()
        for index in range(50):
            (tree / "build" / f"o{index}.o").write_text("object\n")
        seen = []
        original = git_adapter._listing

        def recording(cwd, *args, **options):
            names = original(cwd, *args, **options)
            if "--ignored" in args:
                seen.append(names)
            return names
        with patch.object(git_adapter, "_listing", recording):
            self.pair(tree, self.commit(self.base, "branch", {"src/app.py": "app edited\n"}))
        self.assertEqual(seen, [[b"build/"]])


class StatAndCacheTests(HiddenTestCase):
    def test_an_edit_that_keeps_size_and_time_is_seen_whatever_the_repository_trusts(self):
        tree = self.tree()
        old = (978_307_200, 978_307_200)  # 2001: long before the index was written, so the entry is not racy
        os.utime(tree / "a.txt", old)
        self.git("update-index", "--refresh", cwd=tree)
        self.git("config", "core.trustctime", "false")
        self.git("config", "core.checkStat", "minimal")
        time.sleep(1.1)  # Git compares whole seconds of the change time on some builds
        (tree / "a.txt").write_text("b\n")
        os.utime(tree / "a.txt", old)
        self.assertEqual(self.git("diff", "--name-only", cwd=tree), "")  # Git, as the repository sets it, sees nothing
        _, provenance = self.pair(tree, self.commit(self.base, "branch", {"src/app.py": "app edited\n"}))
        self.assertEqual(provenance["operations"][0]["changes"], [{"status": "M", "path": "a.txt"}])

    def test_a_new_file_is_listed_with_an_untracked_cache_that_does_not_know_it(self):
        """The adapter passes no option against that cache: `git ls-files` does not use it, in either of its modes."""
        branch = self.commit(self.base, "branch", {"a.txt": "edited\n"})
        self.git("config", "core.untrackedCache", "true")
        for mode in ("normal", "all"):
            with self.subTest(mode=mode):
                tree = self.tree("tree-" + mode)
                self.git("config", "status.showUntrackedFiles", mode)
                self.git("update-index", "--untracked-cache", cwd=tree)
                self.git("status", cwd=tree)
                before = os.stat(tree / "src")
                (tree / "src" / "new.py").write_text("new\n")
                os.utime(tree / "src", ns=(before.st_atime_ns, before.st_mtime_ns))
                _, provenance = self.pair(tree, branch)
                self.assertEqual(provenance["operations"][0]["changes"], [{"status": "A", "path": "src/new.py"}])

    def test_a_submodule_at_another_commit_is_a_change_whatever_the_repository_ignores(self):
        link = "1" * 40
        with_link = corpus_runner._commit(self.repo, self.env, self.base, "link", write={})
        index = {**self.env, "GIT_INDEX_FILE": str(self.repo / ".git" / "index-link")}
        corpus_runner._git(self.repo, index, "read-tree", self.base)
        corpus_runner._git(self.repo, index, "update-index", "--add", "--cacheinfo", f"160000,{link},sub")
        with_link = corpus_runner._git(self.repo, self.env, "commit-tree", corpus_runner._git(self.repo, index, "write-tree"),
                                       "-p", self.base, "-m", "link")
        tree = self.root / "super"
        self.git("worktree", "add", "-q", "--detach", str(tree), with_link)
        self.git("init", "-q", str(tree / "sub"))
        (tree / "sub" / "f").write_text("f\n")
        self.git("add", "f", cwd=tree / "sub")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "sub", cwd=tree / "sub")
        self.git("config", "diff.ignoreSubmodules", "all")
        self.git("config", "submodule.sub.ignore", "all")
        self.git("config", "submodule.sub.url", str(tree / "sub"))
        self.assertEqual(self.git("diff", "--name-only", with_link, cwd=tree), "")  # hidden from the user's own diff
        branch = corpus_runner._commit(self.repo, self.env, with_link, "far", write={"a.txt": "edited\n"})
        report, provenance = analyze_git_with_provenance(self.request(tree, branch, base=with_link),
                                                         allow_moved_base=True, textual_merge=True)
        self.assertEqual(provenance["operations"][0]["changes"], [{"status": "B", "path": "sub"}])
        self.assertEqual(report["interactions"][0]["classification"], "unknown")


class NestedRepositoryTests(HiddenTestCase):
    """The layout Claude Code makes: a linked worktree below the main checkout, not ignored."""

    def setUp(self):
        super().setUp()
        self.nested = self.repo / ".claude" / "worktrees" / "agent-1"
        self.git("worktree", "add", "-q", "--detach", str(self.nested), self.base)
        (self.nested / "a.txt").write_text("a edited by the agent\n")
        (self.repo / "c.txt").write_text("c edited in the main checkout\n")
        self.results = self.root / "results"
        self.results.mkdir()

    def test_the_main_checkout_with_a_nested_worktree_is_answered(self):
        far = self.commit(self.base, "far", {"src/app.py": "app edited\n"})
        interaction, provenance = self.pair(self.repo, far)
        self.assertEqual(interaction["classification"], INDEPENDENT, interaction["reasons"])
        self.assertEqual(provenance["operations"][0]["changes"], [{"status": "M", "path": "c.txt"}])
        # Against the nested worktree itself the paths of each decide: they are two checkouts.
        self.assertEqual(self.pair(self.repo, self.nested)[0]["classification"], INDEPENDENT)
        (self.nested / "c.txt").write_text("c edited by the agent\n")
        self.assertEqual(self.pair(self.repo, self.nested)[0]["classification"], "conflicting")

    def test_a_branch_that_writes_where_the_nested_repository_is_gets_unknown(self):
        below = self.commit(self.base, "below", {".claude/worktrees/agent-1/a.txt": "tracked there\n"})
        self.assert_hidden(self.pair(self.repo, below)[0], reasons.HIDDEN_NESTED, ".claude/worktrees/agent-1/a.txt")
        other = self.repo / "vendor" / "lib"
        other.mkdir(parents=True)
        self.git("init", "-q", str(other))
        above = self.commit(self.base, "above", {"vendor": "a file\n"})
        self.assert_hidden(self.pair(self.repo, above)[0], reasons.HIDDEN_NESTED, "vendor")

    def test_the_tool_answers_and_a_refusal_with_a_fixed_text_says_its_reason(self):
        far = self.commit(self.base, "far", {"src/app.py": "app edited\n"})
        service = ToolingService(ToolingConfig(self.repo, self.results))
        request = self.request(self.repo, far)

        def call():
            return service.invoke("analyze-work", {"kind": "git", "request": request}, threading.Event())
        envelope = call()
        self.assertEqual(envelope["status"], "ok", envelope["summary"])
        self.assertEqual(envelope["result"]["report"]["interactions"][0]["classification"], INDEPENDENT)
        (self.repo / "big.bin").write_bytes(b"x" * (git_adapter.MAX_GIT_OUTPUT + 1))
        envelope = call()
        self.assertEqual(envelope["status"], "refused")
        self.assertEqual(envelope["summary"], "analyze-work refused: changed file exceeds 8 MB")


class UnchangedWorktreeTests(HiddenTestCase):
    def test_a_working_tree_with_no_change_yet_is_unknown_as_a_branch_with_none_is(self):
        far = self.commit(self.base, "far", {"src/app.py": "app edited\n"})
        tree = self.tree()
        interaction, _ = self.pair(tree, far)
        self.assertEqual(interaction["classification"], "unknown")
        self.assertEqual(interaction["reasons"][0], reasons.WORKTREE_UNCHANGED)
        self.assertEqual(reasons.REASON_CODES[reasons.WORKTREE_UNCHANGED], "no-effects")
        branch, _ = self.pair(self.base, far)
        self.assertEqual((branch["classification"], branch["reasons"][0]), ("unknown", reasons.SOURCE_MERGED))
        (tree / "c.txt").write_text("the work\n")
        self.assertEqual(self.pair(tree, far)[0]["classification"], INDEPENDENT)

    def test_an_ignored_file_alone_is_no_change(self):
        far = self.commit(self.base, "far", {"src/app.py": "app edited\n"})
        tree = self.tree()
        (tree / "ignored.txt").write_text("local\n")
        interaction, _ = self.pair(tree, far)
        self.assertEqual((interaction["classification"], interaction["reasons"][0]),
                         ("unknown", reasons.WORKTREE_UNCHANGED))

    def test_replay_and_the_runtime_keep_the_observed_fact(self):
        """Without the analysis options the request is a record of finished work, and an empty diff is its content."""
        far = self.commit(self.base, "far", {"src/app.py": "app edited\n"})
        interaction, _ = self.pair(self.tree(), far, allow_moved_base=False, textual_merge=False)
        self.assertEqual(interaction["classification"], INDEPENDENT)


class DeletedWorktreeTests(HiddenTestCase):
    GONE = "The registered worktree no longer exists"

    def call(self, service, request):
        return service.invoke("analyze-work", {"kind": "git", "request": request}, threading.Event())

    def test_a_registered_worktree_that_was_deleted_is_named_as_such_with_the_remedy(self):
        results = self.root / "results"
        results.mkdir()
        far = self.commit(self.base, "far", {"src/app.py": "app edited\n"})
        tree = self.tree()
        (tree / "c.txt").write_text("visible\n")
        request = self.request(tree, far)
        running = ToolingService(ToolingConfig(self.repo, results, worktree_roots=(tree,)))
        self.assertEqual(self.call(running, request)["status"], "ok")
        shutil.rmtree(tree)
        started_after = ToolingService(ToolingConfig(self.repo, results, stale_worktree_roots=(tree,)))
        for service in (running, started_after):
            envelope = self.call(service, request)
            self.assertEqual(envelope["status"], "refused")
            self.assertIn(self.GONE + " at /operations/0/source/path", envelope["summary"])
            self.assertIn("plugin setup --prune-stale", envelope["summary"])
            self.assertIn("plugin doctor", envelope["summary"])
            self.assertNotIn(str(tree), envelope["summary"])

    def test_a_path_that_was_never_registered_gets_the_one_refusal_that_says_nothing_of_it(self):
        results = self.root / "results"
        results.mkdir()
        far = self.commit(self.base, "far", {"src/app.py": "app edited\n"})
        service = ToolingService(ToolingConfig(self.repo, results))
        answers = {self.call(service, self.request(path, far))["summary"]
                   for path in (self.root / "absent", self.root / "home")}
        self.assertEqual(len(answers), 1)
        self.assertNotIn(self.GONE, answers.pop())


if __name__ == "__main__":
    unittest.main()
