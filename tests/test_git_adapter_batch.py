# SPDX-License-Identifier: AGPL-3.0-only
"""The Git adapter reads many changed files with few commands and answers as it did with one command per file.

`previous_mode` and `previous_snapshot` are the implementation before the change (commit 729bc86a), kept here only
as the reference of the differential tests. They share the helpers that did not change.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import random
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from agent_braid import git_adapter
from agent_braid.analysis import exact_keys, _canonical
from agent_braid.git_adapter import (
    FILE_BYTES, MAX_GIT_OUTPUT, InvalidGitAnalysis, analyze_git_with_provenance, _EMPTY_SNAPSHOT, _decode, _git_result,
    _parse_name_status, _repo_root, _require, _resolve, _start, _text,
)
from agent_braid.git_analysis_env import analysis_environment
from agent_braid.git_process import GitCommandBudget, GitInfrastructureFailure


def _git(*args, **options) -> bytes:
    """The adapter's `_git` without the rule on commands: the reference runs `git show` and `git ls-tree`, as it did."""
    with patch.object(git_adapter, "analysis_command", tuple):
        return git_adapter._git(*args, **options)


def previous_mode(output: bytes, label: str) -> str | None:
    if not output:
        return None
    entry = output.split(b"\0", 1)[0]
    header, separator, _ = entry.partition(b"\t")
    _require(bool(separator), f"malformed {label}")
    mode = header.split(b" ", 1)[0]
    try:
        value = mode.decode("ascii")
    except UnicodeDecodeError as exc:
        raise InvalidGitAnalysis(f"invalid mode in {label}") from exc
    _require(value.isdigit(), f"malformed mode in {label}")
    return value


def previous_snapshot(root: Path, base: str, source: dict,
              env: dict[str, str] | None = None,
              budget: GitCommandBudget | None = None,
              pointer: str | None = None,
              history: dict | None = None,
              excludes: str | None = None,
              unobserved: dict | None = None,
              ask_place: bool = True) -> tuple[list[tuple[str, str]], str, str]:
    kind = source.get("kind")
    here = pointer or ""
    _require(kind in {"commit", "worktree"}, "unsupported Git source kind",
             pointer=f"{here}/kind" if pointer is not None else None,
             expected="one of commit, worktree")
    if pointer is None:
        _require(set(source) == ({"kind", "revision"} if kind == "commit" else {"kind", "path"}),
                 "invalid Git source")
    else:
        exact_keys(source, {"kind", "revision"} if kind == "commit" else {"kind", "path"},
                   "invalid Git source", here)
    if kind == "commit":
        resolved = _resolve(root, source["revision"], env, budget,
                            f"{here}/revision" if pointer is not None else None)
        start = _start(root, base, resolved, "commit source", env=env, budget=budget,
                       pointer=f"{here}/revision" if pointer is not None else None,
                       history=history, commit=True)
        if start is None:
            return [], resolved, _EMPTY_SNAPSHOT
        raw = _git(root, "diff", "--no-ext-diff", "--no-textconv", "--name-status", "-z",
                   "--no-renames", start, resolved, "--", env=env, budget=budget)
        payload = _git(root, "diff", "--no-ext-diff", "--no-textconv", "--binary",
                       "--no-renames", start, resolved, "--", env=env, budget=budget)
        changes = _parse_name_status(raw)
        classified = []
        for status, path in changes:
            if status in {"A", "M"}:
                mode = previous_mode(_git(root, "ls-tree", "-z", resolved, "--", path,
                                  env=env, budget=budget), "tree entry")
                if mode in {"120000", "160000"}:
                    status = "B"
                else:
                    content = _git(root, "show", f"{resolved}:{path}", env=env, budget=budget)
                    if b"\0" in content:
                        status = "B"
            classified.append((status, path))
        changes = classified
        return changes, resolved, hashlib.sha256(payload).hexdigest()
    _require(kind == "worktree", "unsupported Git source kind")
    worktree = _repo_root(Path(source["path"]), env, budget, ask_place=ask_place)
    head = _resolve(worktree, "HEAD", env, budget)
    at_path = f"{here}/path" if pointer is not None else None
    common_root = _text(_git(root, "rev-parse", "--git-common-dir", env=env, budget=budget),
                        "common directory")
    common_worktree = _text(
        _git(worktree, "rev-parse", "--git-common-dir", env=env, budget=budget),
        "common directory",
    )
    common_root_path = (root / common_root).resolve() if not Path(common_root).is_absolute() else Path(common_root).resolve()
    common_worktree_path = ((worktree / common_worktree).resolve()
                            if not Path(common_worktree).is_absolute() else Path(common_worktree).resolve())
    _require(common_root_path == common_worktree_path,
             "worktree does not belong to the declared repository", pointer=at_path,
             expected="a worktree of the declared repository")
    # Git runs clean and process filters when it reads working-tree files; commit sources never do.
    filters = _git_result(worktree, "config", "-z", "--get-regexp", r"^filter\..*\.(clean|process)$",
                          env=env, budget=budget, allow_failure=True)
    _require(filters.returncode in {0, 1}, "Git configuration observation failed")
    _require(not any(entry.partition(b"\n")[2].strip() for entry in filters.stdout.split(b"\0")),
             "worktree source has a repository clean or process filter", pointer=at_path,
             expected="a commit source, or a repository without such a filter")
    start = _start(worktree, base, head, "worktree HEAD", env=env, budget=budget, pointer=at_path,
                   history=history, commit=False)
    if start is None:
        return [], f"worktree:{head}", _EMPTY_SNAPSHOT
    # Without --ignore-submodules Git runs a status in every checked-out submodule, under that
    # submodule's own configuration (its filters included). "dirty" still compares its commit.
    raw = _git(worktree, "diff", "--no-ext-diff", "--no-textconv", "--ignore-submodules=dirty",
               "--name-status", "-z", "--no-renames", start, "--", env=env, budget=budget)
    # The user's ignore file counts as in Git: only when the repository configuration names none.
    ignore: tuple[str, ...] = ()
    if excludes is not None:
        own = _git_result(worktree, "config", "--get", "core.excludesFile", env=env, budget=budget,
                          allow_failure=True)
        _require(own.returncode in {0, 1}, "Git configuration observation failed")
        if own.returncode == 1:
            ignore = ("-c", f"core.excludesFile={excludes}")
    untracked = _git(worktree, *ignore, "ls-files", "-z", "--others", "--exclude-standard",
                     env=env, budget=budget)
    changes = _parse_name_status(raw)
    untracked_paths = [_decode(item, "untracked path") for item in untracked.split(b"\0") if item]
    changes.extend(("A", path) for path in untracked_paths)
    classified = []
    for status, path in changes:
        candidate = worktree / path
        if status in {"A", "M"}:
            mode = previous_mode(
                _git(worktree, "ls-files", "--stage", "-z", "--", path,
                     env=env, budget=budget),
                "index entry",
            )
            if candidate.is_symlink() or mode in {"120000", "160000"}:
                status = "B"
            elif candidate.is_file():
                resolved_candidate = candidate.resolve()
                _require(resolved_candidate.is_relative_to(worktree), "changed path escapes worktree")
                data = resolved_candidate.read_bytes()
                _require(len(data) <= MAX_GIT_OUTPUT, "changed file exceeds 8 MB")
                if b"\0" in data:
                    status = "B"
            else:
                status = "B"
        classified.append((status, path))
    changes = classified
    payload = _git(worktree, "diff", "--no-ext-diff", "--no-textconv", "--ignore-submodules=dirty",
                   "--binary", "--no-renames", start, "--", env=env, budget=budget)
    hashes = []
    for name in sorted(untracked_paths):
        candidate = worktree / name
        if candidate.is_symlink():
            data = os.readlink(candidate).encode("utf-8", "surrogateescape")
        else:
            candidate = candidate.resolve()
            _require(candidate.is_relative_to(worktree) and candidate.is_file(),
                     "unsafe or non-file untracked path")
            data = candidate.read_bytes()
        _require(len(data) <= MAX_GIT_OUTPUT, "untracked file exceeds 8 MB")
        hashes.append((name, hashlib.sha256(data).hexdigest()))
    fingerprint = hashlib.sha256(payload + _canonical(hashes)).hexdigest()
    return changes, f"worktree:{head}", fingerprint


IDENTITY = {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "T",
            "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
ODD_NAMES = [
    "plain.txt", "two\nlines.txt", 'double"quote', "single'quote", "back\\slash", "tab\there", "caf\u00e9.txt",
    "\u65e5\u672c\u8a9e/\u6587\u5b57.md", " leading and trailing ", "-dash", "--cached", "glob*.txt", "[ab]?.py", "a.py", "b1.py",
    ":(glob)x", ":!excluded", "dir/-n", "dir/deep/er/file", "dir.txt", "dir-x", "100644 blob", "name\twith 3 parts", "~1", "HEAD",
]
CONTENTS = [b"", b"\n", b"text\n", b"no newline", b"caf\xc3\xa9\n", b"\xff\xfe not utf-8\n", b"\0", b"last\0", b"\0first",
            b"blob 5\n", b"0" * 40 + b" missing\n", b"line\r\n" * 40, b"x" * 9000, b"x" * 9000 + b"\0"]


def git(repo, *args, data=None):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, input=data,
                          env={**os.environ, **IDENTITY}).stdout


def quoted(path):
    return b'"' + b"".join(b"\\%03o" % byte for byte in path) + b'"'


def raw(path):
    return path if isinstance(path, bytes) else path.encode()


class BatchTestCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        # On macOS Git would otherwise rewrite a decomposed name on the command line (see DecomposedNameTests).
        git(self.repo, "config", "core.precomposeunicode", "false")

    def commits(self, **trees):
        """Write `main` and its child branches from `{path: (mode, content or object id)}`, without a checkout."""
        stream = [b"feature done\n"]
        for name, tree in trees.items():
            stream.append(b"commit refs/heads/%s\ncommitter T <t@example.invalid> 0 +0000\ndata 0\n" % name.encode())
            if name != "main":
                stream.append(b"from refs/heads/main\ndeleteall\n")
            for path, (mode, content) in tree.items():
                if mode == "160000":
                    stream.append(b"M 160000 %s %s\n" % (content.encode(), quoted(raw(path))))
                else:
                    stream.append(b"M %s inline %s\ndata %d\n%s\n"
                                  % (mode.encode(), quoted(raw(path)), len(content), content))
            stream.append(b"\n")
        stream.append(b"done\n")
        git(self.repo, "fast-import", "--quiet", "--force", data=b"".join(stream))

    def worktree(self, name, branch="main"):
        path = self.root / name
        git(self.repo, "worktree", "add", "-q", "--detach", str(path), branch)
        return path

    def source(self, source):
        return {"kind": "worktree", "path": str(source)} if isinstance(source, Path) else {
            "kind": "commit", "revision": source}

    def request(self, left="left", right="right"):
        return {"gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(self.repo), "baseRevision": "main",
                "operations": [{"instanceId": name, "attemptId": f"{name}-1", "source": self.source(source),
                                "dependencies": [], "uncertainPaths": []}
                               for name, source in (("left", left), ("right", right))]}

    def budget(self, **limits):
        scratch = tempfile.TemporaryDirectory(dir=self.root)
        self.addCleanup(scratch.cleanup)
        return GitCommandBudget(temp_root=Path(scratch.name),
                                **{"max_commands": 100_000, "max_output_bytes": 1 << 28, "wall_seconds": 300.0, **limits})

    def outcome(self, call):
        try:
            return "answer", call()
        except (InvalidGitAnalysis, GitInfrastructureFailure, OSError) as exc:
            return "refusal", type(exc), str(exc), getattr(exc, "pointer", None), getattr(exc, "expected", None)

    def both(self, source, budget=None, env=None):
        """The observation of one source by the previous implementation and by this one."""
        env = analysis_environment() if env is None else env
        base = git(self.repo, "rev-parse", "main").decode().strip()
        results = [self.outcome(lambda: snapshot(self.repo, base, self.source(source), env,
                                                 self.budget(**budget) if budget is not None else None, "/source"))
                   for snapshot in (previous_snapshot, git_adapter._snapshot)]
        return results

    def assert_same(self, source, budget=None, env=None):
        previous, current = self.both(source, budget, env)
        self.assertEqual(current, previous)
        return current


class CommitDifferentialTests(BatchTestCase):
    def random_tree(self, rng, base=None):
        def entry():
            kind = rng.random()
            if kind < 0.1:
                return "120000", rng.choice([b"target", b"caf\xc3\xa9", b"../outside"])
            if kind < 0.2:
                return "160000", "%040x" % rng.randrange(1, 9)
            return rng.choice(["100644", "100644", "100755"]), rng.choice(CONTENTS)
        if base is None:
            return {name: entry() for name in ODD_NAMES if rng.random() < 0.7}
        tree = {}
        for name in ODD_NAMES:
            step = rng.random()
            if name in base and step < 0.4:
                tree[name] = base[name]
            elif name in base and step < 0.5 and base[name][0].startswith("100"):  # only the mode
                tree[name] = ("100755" if base[name][0] == "100644" else "100644", base[name][1])
            elif step < 0.8:
                tree[name] = entry()
        if rng.random() < 0.3 and "a.py" in tree:  # a file becomes a directory
            del tree["a.py"]
            tree["a.py/inside"] = entry()
        return tree

    def test_random_commits_are_observed_as_before(self):
        rng, seen = random.Random(20261225), set()
        for round_number in range(5):
            base = self.random_tree(rng)
            self.commits(main=base or {"x": ("100644", b"x")}, left=self.random_tree(rng, base),
                         right=self.random_tree(rng, base))
            for number, branch in enumerate(("left", "right")):
                limits = [None, {}, {"max_command_output_bytes": 2 << 20}][(round_number + number) % 3]
                # Small batches in every second round: the answer does not depend on how contents are grouped.
                with self.subTest(round=round_number, branch=branch), \
                        patch.object(git_adapter, "BATCH_BYTES", 9100 if round_number % 2 else 4_000_000):
                    result = self.assert_same(branch, limits)
                    self.assertEqual(result[0], "answer", result)
                    seen.update(status for status, _ in result[1][0])
        self.assertEqual(seen, {"A", "M", "D", "T", "B"})

    def test_the_whole_report_and_provenance_are_the_same(self):
        rng = random.Random(7)
        base = self.random_tree(rng)
        self.commits(main=base, left=self.random_tree(rng, base), right=self.random_tree(rng, base))
        request = self.request()
        for options in ({}, {"allow_moved_base": True, "textual_merge": True}):
            current = analyze_git_with_provenance(request, **options)
            with patch.object(git_adapter, "_snapshot", previous_snapshot):
                self.assertEqual(analyze_git_with_provenance(request, **options), current)

    def test_an_invalid_utf_8_name_is_refused_as_before(self):
        self.commits(main={"x": ("100644", b"x")}, left={"x": ("100644", b"x"), b"bad\xff": ("100644", b"y")})
        for limits in (None, {}):
            result = self.assert_same("left", limits)
            self.assertEqual(result[2], "invalid UTF-8 in changed path")

    def test_files_at_the_size_limit(self):
        """Small patches of large files: the limit that counts is that of the file itself."""
        def text(size, last):
            return b"a" * 70 + b"\n" + (b"b" * 79 + b"\n") * ((size - 71) // 80) + last * ((size - 71) % 80)
        kibibytes = 8 * 1024 * 1024
        cases = {
            "below": ([MAX_GIT_OUTPUT], "answer", "answer"),
            "above": ([MAX_GIT_OUTPUT + 1], "refusal", "refusal"),
            "over-the-budget": ([kibibytes + 1], "refusal", "refusal"),
            "first-counts": ([MAX_GIT_OUTPUT + 1, kibibytes + 1], "refusal", "refusal"),
            "first-counts-reversed": ([kibibytes + 1, MAX_GIT_OUTPUT + 1], "refusal", "refusal"),
        }
        trees = {"main": {}}
        for case, (sizes, _, _) in cases.items():
            for index, size in enumerate(sizes):
                trees["main"][f"{case}-{index}"] = ("100644", text(size, b"x"))
        for case, (sizes, _, _) in cases.items():
            tree = dict(trees["main"])
            for index, size in enumerate(sizes):
                tree[f"{case}-{index}"] = ("100644", text(size, b"y"))
            tree["small"] = ("100644", b"small\n")
            trees[case] = tree
        self.commits(**trees)
        messages = {}
        for case, (_, plain, budgeted) in cases.items():
            for limits, expected in ((None, plain), ({}, budgeted)):
                with self.subTest(case=case, budget=limits is not None):
                    if max(cases[case][0]) > FILE_BYTES:  # refused with another reason, before the diff
                        previous, result = self.both(case, limits)
                        self.assertEqual(previous[0], "refusal")
                    else:
                        result = self.assert_same(case, limits)
                    self.assertEqual(result[0], expected, result)
                    messages.setdefault(result[2] if expected == "refusal" else None, set()).add(case)
        self.assertEqual(messages, {None: {"below"}, "Git observation exceeds 8 MB": {"above"},
                                    "Git observation failed: a changed file exceeds 8 MB before or after the change":
                                        {"over-the-budget", "first-counts", "first-counts-reversed"}})
        # Without a budget nothing stops a command that prints too much, so such a file is not even read.
        name = git(self.repo, "rev-parse", "above:above-0").decode().strip()
        with patch.object(git_adapter, "_git", wraps=git_adapter._git) as commands, \
                self.assertRaisesRegex(InvalidGitAnalysis, "exceeds 8 MB"):
            git_adapter._nul_in_blobs(self.repo, [name], analysis_environment())
        self.assertEqual(commands.call_count, 1)

    def test_a_file_above_the_limit_is_refused_before_git_compares_its_lines(self):
        """Before or after the change, in a commit and in a working tree; for short lines Git needs a lot of memory."""
        large, small = b"a\n" * 600, b"a\n" * 500
        self.commits(main={"shrinks": ("100644", large), "grows": ("100644", small), "goes": ("100644", large),
                           "stays": ("100644", large), "x": ("100644", b"x\n")},
                     **{name: {**{other: ("100644", large if other in {"shrinks", "goes", "stays"} else small)
                                  for other in ("shrinks", "grows", "goes", "stays") if (name, other) != ("goes", "goes")},
                               "x": ("100644", b"x\n"), **change}
                        for name, change in (("shrinks", {"shrinks": ("100644", small)}), ("grows", {"grows": ("100644", large)}),
                                             ("goes", {}), ("other", {"x": ("100644", b"y\n")}))})
        tree = self.worktree("tree")
        sources = {name: name for name in ("shrinks", "grows", "goes", "other")}
        original, commands = git_adapter._git, []

        def recording(*args, **options):
            commands.append(args)
            return original(*args, **options)
        with patch.object(git_adapter, "FILE_BYTES", 1100), patch.object(git_adapter, "_git", recording):
            for name in ("shrinks", "goes", "other"):  # a new version on disk has its own limit
                git(tree, "checkout", "-q", "--detach", "main")
                git(tree, "checkout", "-q", "--force", "--detach", name)
                git(tree, "reset", "-q", "--soft", "main")
                for source in (sources[name], tree):
                    commands.clear()
                    outcome = self.outcome(lambda source=source: git_adapter._snapshot(
                        self.repo, "main", self.source(source), analysis_environment(), self.budget()))
                    with self.subTest(name=name, source=type(source).__name__):
                        self.assertEqual(outcome[0], "answer" if name == "other" else "refusal", outcome)
                        self.assertEqual(any("--binary" in command for command in commands), name == "other")
                        if name != "other":
                            self.assertEqual(outcome[2], "Git observation failed: a changed file exceeds 8 MB before or after "
                                                         "the change")
            self.assertEqual(self.outcome(lambda: git_adapter._snapshot(
                self.repo, "main", self.source("grows"), analysis_environment(), self.budget()))[0], "refusal")

    def test_an_object_read_alone_keeps_its_place_after_a_batch(self):
        names = [git(self.repo, "hash-object", "-w", "--stdin", data=data).decode().strip()
                 for data in (b"\0", b"text\n" * 100, b"small\n")]
        with patch.object(git_adapter, "BATCH_BYTES", 200):
            self.assertEqual(git_adapter._nul_in_blobs(self.repo, names, analysis_environment()), [True, False, False])

    def test_many_files_in_one_commit(self):
        """1,100 changes against the previous implementation (most are deletions, which it read with no command each),
        and 1,500 added or edited files against what the test wrote."""
        base = {f"pkg{index % 9}/old {index}.txt": ("100644", b"old %d\n" % index) for index in range(1000)}
        left = {name: ("100644", CONTENTS[index % len(CONTENTS)] + b"!") for index, name in enumerate(list(base)[:60])}
        left.update({f"new/{index}": ("100644", CONTENTS[index % len(CONTENTS)]) for index in range(100)})
        right = {name: ("100644", CONTENTS[index % len(CONTENTS)] + b"!") for index, name in enumerate(base)}
        right.update({f"new/{index}": ("100644", CONTENTS[index % len(CONTENTS)]) for index in range(500)})
        self.commits(main=base, left=left, right=right)
        self.assertEqual(len(self.assert_same("left", {})[1][0]), 1100)
        changes = git_adapter._snapshot(self.repo, "main", self.source("right"), analysis_environment(), self.budget())[0]
        self.assertEqual(sorted(changes), sorted(
            ("B" if b"\0" in content else "M" if name in base else "A", name) for name, (_, content) in right.items()))

    def test_a_textconv_an_external_diff_and_a_filter_never_run(self):
        marker, tool = self.root / "ran", self.root / "tool.sh"
        tool.write_text(f"#!/bin/sh\necho ran >> '{marker}'\ncat \"$@\"\n")
        tool.chmod(0o755)
        self.commits(main={".gitattributes": ("100644", b"* diff=probe filter=probe\n"), "a": ("100644", b"a")},
                     left={".gitattributes": ("100644", b"* diff=probe filter=probe\n"), "a": ("100644", b"b")})
        for key in ("diff.probe.textconv", "diff.probe.command", "diff.external", "filter.probe.clean",
                    "filter.probe.smudge", "filter.probe.process"):
            git(self.repo, "config", key, str(tool))
        self.assertEqual(self.assert_same("left")[1][0], [("M", "a")])
        self.assertFalse(marker.exists())

    def test_a_missing_object_is_refused_and_not_fetched(self):
        self.commits(main={"a": ("100644", b"a\n"), "b": ("100644", b"b\n")},
                     left={"a": ("100644", b"edited\n"), "b": ("100755", b"b\n")})
        git(self.repo, "config", "uploadpack.allowFilter", "true")
        git(self.repo, "config", "uploadpack.allowAnySHA1InWant", "true")
        partial = self.root / "partial"
        git(self.root, "clone", "-q", "--no-checkout", "--filter=blob:none", self.repo.as_uri(), str(partial))
        git(partial, "branch", "left", "origin/left")
        def objects():
            return sorted(str(path) for path in (partial / ".git" / "objects").rglob("*"))
        before, self.repo = objects(), partial
        for limits in (None, {}):
            result = self.assert_same("left", limits)
            self.assertIn("Git observation failed", result[2])
        self.assertEqual(objects(), before)

    def test_an_object_that_disappears_before_its_contents_are_read_is_refused(self):
        self.commits(main={"a": ("100644", b"a\n")}, left={"a": ("100644", b"edited\n")})
        name = "f" * 40
        text = "Git observation failed: an object of the source is missing"  # the listing says so; nothing asks Git again
        for limits in (None, {}):
            with self.assertRaises(InvalidGitAnalysis) as caught:
                git_adapter._nul_in_blobs(self.repo, [git(self.repo, "rev-parse", "left:a").decode().strip(), name],
                                          analysis_environment(), None if limits is None else self.budget())
            self.assertEqual(str(caught.exception), text)

    def test_a_reply_that_does_not_match_the_request_is_refused(self):
        name = "1" * 40
        for listing, contents in ((b"", b""), (b"blob 3\nblob 3\n", b""), (b"blob 3\n", b"blob 3\nabc"),
                                  (b"blob 3\n", b"blob 4\nabcd\n"), (b"blob 3\n", b"blob 3\nabc\nblob 1\nx\n"),
                                  (b"blob 3\n", b"blob 3\nabcd"), (b"blob 3\n", b"blob 9\nabc\n"), (b"blob 3\n", b"")):
            with self.subTest(listing=listing, contents=contents), \
                    patch.object(git_adapter, "_git", side_effect=[listing, contents]), \
                    self.assertRaisesRegex(InvalidGitAnalysis, "malformed Git object"):
                git_adapter._nul_in_blobs(self.repo, [name])


class WorktreeDifferentialTests(BatchTestCase):
    NAMES = [name for name in ODD_NAMES if name != "dir/deep/er/file"]

    def edit(self, rng, tree):
        """Random staged and unstaged changes of every kind, on the real file system."""
        for name in self.NAMES:
            path, step = tree / name, rng.randrange(12)
            path.parent.mkdir(parents=True, exist_ok=True)
            present = path.is_symlink() or path.exists()
            if step == 0 and present:
                path.unlink()
            elif step == 1:
                if present:
                    path.unlink()
                path.symlink_to(rng.choice(["nowhere", "plain.txt"]))
            elif step in (2, 3, 4, 5, 6):
                if path.is_symlink():
                    path.unlink()
                path.write_bytes(rng.choice(CONTENTS))
            elif step == 7 and present and not path.is_symlink():
                path.chmod(0o755)
            if step in (0, 1, 2, 3, 7) and (present or path.is_symlink() or path.exists()):  # staged
                git(tree, "--literal-pathspecs", "add", "-A", "--", name)
                if step == 3 and rng.random() < 0.4:  # and then removed, or edited again
                    path.unlink()
                elif step == 3:
                    path.write_bytes(rng.choice(CONTENTS))
            elif step == 4:
                git(tree, "--literal-pathspecs", "add", "-N", "--", name)

    def test_random_working_trees_are_observed_as_before(self):
        rng, seen = random.Random(94), set()
        for round_number in range(4):
            base = {name: (("120000", b"plain.txt") if rng.random() < 0.15 else ("100644", rng.choice(CONTENTS)))
                    for name in self.NAMES if rng.random() < 0.6}
            self.commits(main={**base, "x": ("100644", b"x")})
            tree = self.worktree(f"tree-{round_number}")
            self.edit(rng, tree)
            before = git(tree, "status", "--porcelain=v2", "-z"), (Path(git(tree, "rev-parse", "--absolute-git-dir")
                                                                        .decode().strip()) / "index").read_bytes()
            with self.subTest(round=round_number), \
                    patch.object(git_adapter, "INDEX_PATH_BYTES", 40 if round_number % 2 else 64_000):
                result = self.assert_same(tree, {} if round_number % 2 else None)
                self.assertEqual(result[0], "answer", result)
                seen.update(status for status, _ in result[1][0])
            index = Path(git(tree, "rev-parse", "--absolute-git-dir").decode().strip()) / "index"
            self.assertEqual((git(tree, "status", "--porcelain=v2", "-z"), index.read_bytes()), before)
        self.assertLessEqual({"A", "M", "D", "B"}, seen)

    def test_kinds_of_index_entries(self):
        """A mode that only the index knows, a file in place of a directory, a gitlink, a conflict."""
        link = "1" * 40
        self.commits(main={"file": ("100644", b"one\n"), "sub": ("160000", link), "gone": ("100644", b"gone\n")},
                     left={"file": ("100644", b"two\n"), "sub": ("160000", link), "gone": ("100644", b"gone\n")})
        tree = self.worktree("tree")
        blob = git(tree, "hash-object", "-w", "--stdin", data=b"target").decode().strip()
        entries = [f"120000 {blob} 0\tstaged-link", f"120000 {blob} 0\tdir/a-link", f"100644 {blob} 0\tdir/b",
                   f"160000 {'2' * 40} 0\tsub", f"160000 {'3' * 40} 0\tother-sub",
                   f"120000 {blob} 1\tconflict", f"100644 {blob} 2\tconflict", f"100644 {blob} 3\tconflict"]
        git(tree, "update-index", "-z", "--index-info", data="".join(f"{entry}\0" for entry in entries).encode())
        (tree / "staged-link").write_text("a regular file\n")
        (tree / "dir").write_text("a file where the index has a directory\n")
        (tree / "conflict").write_text("a regular file\n")
        (tree / "gone").unlink()
        (tree / "gone").mkdir()
        (tree / "nested").mkdir()
        git(tree / "nested", "init", "-q")
        (tree / "nested" / "f").write_text("f")
        git(tree / "nested", "add", "f")
        git(tree / "nested", "commit", "-q", "-m", "nested")
        for size in (1, 64_000):
            with patch.object(git_adapter, "INDEX_PATH_BYTES", size):
                # A repository below the working tree was refused; now its path is one that Git does not read.
                previous, current = self.both(tree, {})
                self.assertEqual(previous[:3], ("refusal", InvalidGitAnalysis, "unsafe or non-file untracked path"))
                self.assertEqual(current[0], "answer", current)
                self.assertNotIn("nested", {path.split("/")[0] for _, path in current[1][0]})
        git(tree, "rm", "-q", "--cached", "conflict")
        (tree / "nested" / ".git").rename(self.root / "moved-git")
        for size in (1, 64_000):
            with patch.object(git_adapter, "INDEX_PATH_BYTES", size):
                result = self.assert_same(tree, {})
                self.assertEqual(result[0], "answer", result)
                statuses = dict((path, status) for status, path in result[1][0])
                # "dir" is untracked, and the first index entry below it is a symbolic link.
                self.assertEqual([statuses[name] for name in ("staged-link", "dir", "nested/f")], ["B", "B", "A"])

    def test_a_gitlink_in_the_index_over_a_regular_file(self):
        self.commits(main={"file": ("100644", b"one\n")})
        tree = self.worktree("tree")
        git(tree, "update-index", "-z", "--index-info", data=f"160000 {'4' * 40} 0\tfile\0".encode())
        (tree / "file").write_text("two\n")
        result = self.assert_same(tree, {})
        self.assertEqual([path for _, path in result[1][0]], ["file"])
        self.assertEqual(result[1][0][0][0], "B")

    def test_large_and_unsafe_files(self):
        self.commits(main={"tracked": ("100644", b"a" * 100 + b"\n" + b"b" * MAX_GIT_OUTPUT)})
        cases = {
            "tracked-too-large": lambda tree: (tree / "tracked").write_bytes(b"c" + b"b" * MAX_GIT_OUTPUT),
            "untracked-at-the-limit": lambda tree: (tree / "new").write_bytes(b"n" * MAX_GIT_OUTPUT),
            "untracked-too-large": lambda tree: (tree / "new").write_bytes(b"n" * (MAX_GIT_OUTPUT + 1)),
            "untracked-link": lambda tree: (tree / "link").symlink_to(self.root / "outside"),
            "file-behind-a-linked-directory": lambda tree: self.link_a_directory(tree),
        }
        messages = {}
        for case, change in cases.items():
            tree = self.worktree(case)
            change(tree)
            for limits in (None, {}):
                with self.subTest(case=case, budget=limits is not None):
                    result = self.assert_same(tree, limits)
                    messages.setdefault(case, result[2] if result[0] == "refusal" else None)
        self.assertEqual(messages["untracked-at-the-limit"], None)
        self.assertEqual(messages["untracked-too-large"], "changed file exceeds 8 MB")

    def link_a_directory(self, tree):
        (tree / "dir").mkdir()
        (tree / "dir" / "f").write_text("f\n")
        git(tree, "add", "dir/f")
        outside = self.root / "outside-directory"
        outside.mkdir()
        (outside / "f").write_text("outside\n")
        (tree / "dir" / "f").unlink()
        (tree / "dir").rmdir()
        (tree / "dir").symlink_to(outside)

    def test_an_untracked_name_that_is_not_utf_8_is_refused_as_before(self):
        self.commits(main={"x": ("100644", b"x")})
        tree = self.worktree("tree")
        try:
            (Path(os.fsdecode(os.fsencode(tree) + b"/bad\xff"))).write_bytes(b"x")
        except OSError:
            self.skipTest("this file system takes no name that is not UTF-8")
        self.assertEqual(self.assert_same(tree, {})[2], "invalid UTF-8 in untracked path")

    def test_the_index_is_asked_with_literal_paths_in_any_environment(self):
        self.commits(main={"x": ("100644", b"x")})
        tree = self.worktree("tree")
        for name in ("!link", "staged"):
            (tree / name).symlink_to("x")
        for name in ("*", ":!staged", "x"):
            (tree / name).write_text("text\n")
        git(tree, "add", "-A")
        (tree / "staged").unlink()
        (tree / "staged").write_text("text\n")  # only the index says that this is a symbolic link
        env = analysis_environment()
        del env["GIT_LITERAL_PATHSPECS"]
        changes = git_adapter._snapshot(self.repo, "main", self.source(tree), env, self.budget())[0]
        self.assertEqual(sorted(changes), [("A", "*"), ("A", ":!staged"), ("B", "!link"), ("B", "staged"), ("M", "x")])


class DecomposedNameTests(BatchTestCase):
    def test_a_decomposed_name_in_a_commit_is_answered_on_every_platform(self):
        """The one input that is answered now and was not on macOS: with `core.precomposeunicode`, which `git init`
        sets there, Git composes a name it gets on the command line and then does not find it in the commit."""
        git(self.repo, "config", "core.precomposeunicode", "true")
        self.commits(main={"x": ("100644", b"x")},
                     left={"x": ("100644", b"x"), "e\u0301.txt": ("100644", b"y"), "e\u0301.bin": ("100644", b"\0")})
        previous, current = self.both("left", {})
        self.assertEqual(sorted(current[1][0]), [("A", "e\u0301.txt"), ("B", "e\u0301.bin")])
        if previous[0] == "answer":
            self.assertEqual(current, previous)
        else:
            self.assertEqual(previous[2], "Git observation failed: show")


class ObservationTests(BatchTestCase):
    def recorded(self, request, **options):
        calls = []

        def recording(original):
            def run(cwd, *args, **settings):
                calls.append((args, settings.get("input_bytes")))
                return original(cwd, *args, **settings)
            return run
        with patch.object(git_adapter, "_git_result", recording(git_adapter._git_result)), \
                patch.object(git_adapter, "_git_stream", recording(git_adapter._git_stream)):
            analyze_git_with_provenance(request, **options)
        return calls

    def test_the_number_of_commands_does_not_grow_with_the_files(self):
        counts = {}
        for number in (3, 300):
            base = {f"left/{index}": ("100644", b"base\n") for index in range(number)}
            self.commits(main=base, right={**base, "r": ("100644", b"r")},
                         left={name: ("100644", b"left\n") for name in base})
            tree = self.worktree(f"tree-{number}")
            for name in base:
                (tree / name).write_text("tree\n")
            for left in ("left", tree):
                calls = self.recorded(self.request(left))
                counts.setdefault(type(left), []).append(len(calls))
        for kind, (few, many) in counts.items():
            self.assertEqual(few, many, kind)
            self.assertLess(many, 50)  # a working tree: seven commands more, once, for what Git hides, and its index is found

    def test_git_gets_object_ids_and_never_a_path_on_its_input(self):
        self.commits(main={"x": ("100644", b"x")}, right={"y": ("100644", b"y")},
                     left={name: ("100644", b"text\n") for name in ODD_NAMES})
        calls = self.recorded(self.request())
        inputs = [(args, data) for args, data in calls if data is not None]
        self.assertEqual(len(inputs), 8)  # sizes and contents, two observations, two sources
        for args, data in inputs:
            self.assertEqual(args[0], "cat-file")
            self.assertRegex(data, rb"\A(?:[0-9a-f]{40}\n)+\Z")
        for args, _ in calls:
            self.assertFalse(set(args) & (set(ODD_NAMES) - {"HEAD"}))

    def test_a_source_that_changes_between_the_two_observations_is_refused(self):
        self.commits(main={"x": ("100644", b"x\n")}, right={"x": ("100644", b"x\n"), "y": ("100644", b"y")},
                     left={"x": ("100644", b"one\n")}, later={"x": ("100644", b"two\n")})
        tree = self.worktree("tree")
        (tree / "x").write_text("one\n")
        changes = {"left": lambda: git(self.repo, "update-ref", "refs/heads/left", "refs/heads/later"),
                   tree: lambda: (tree / "x").write_text("two\n")}
        original = git_adapter._snapshot
        for source, change in changes.items():
            calls = []

            def observed(*args, **options):
                result = original(*args, **options)
                calls.append(1)
                if len(calls) == 1:
                    change()
                return result
            with self.subTest(source=str(source)), patch.object(git_adapter, "_snapshot", observed), \
                    self.assertRaisesRegex(InvalidGitAnalysis, "changed during observation"):
                analyze_git_with_provenance(self.request(source))

    def test_the_budget_of_the_caller_stops_a_batch(self):
        self.commits(main={"x": ("100644", b"x\n")}, right={"y": ("100644", b"y")},
                     left={f"f{index}": ("100644", b"\0" * 200_000) for index in range(30)})
        cancelled = threading.Event()
        cancelled.set()
        categories = []
        for limits in ({"max_output_bytes": 3_000_000}, {"max_commands": 5}, {"wall_seconds": 0.0},
                       {"cancel_event": cancelled}):
            previous, current = self.both("left", limits)
            self.assertEqual(current, previous)
            categories.append(current[1].category)
        self.assertEqual(categories, ["output-limit", "command-limit", "timeout", "cancelled"])

    def test_the_index_is_asked_for_a_bounded_length_of_paths_at_a_time(self):
        self.commits(main={f"file-{index}": ("100644", b"x") for index in range(10)})  # 7 bytes each with its separator
        tree = self.worktree("tree")
        with patch.object(git_adapter, "INDEX_PATH_BYTES", 28), \
                patch.object(git_adapter, "_git", wraps=git_adapter._git) as commands:
            modes = git_adapter._index_modes(tree, [f"file-{index}" for index in range(10)] + ["none"],
                                             analysis_environment())
        self.assertEqual(modes, {f"file-{index}": "100644" for index in range(10)})
        self.assertEqual([len(call.args) - 5 for call in commands.call_args_list], [4, 4, 3])

    def test_contents_are_read_in_bounded_batches(self):
        self.commits(main={"x": ("100644", b"x\n")},
                     left={f"f{index}": ("100644", bytes([index + 1]) * 1_500_000) for index in range(4)})
        names = [git(self.repo, "rev-parse", f"left:f{index}").decode().strip() for index in range(4)]
        original, sizes = git_adapter._git, []

        def recording(*args, **options):
            output = original(*args, **options)
            sizes.append(len(output))
            return output
        for limits, commands in ((None, 3), ({}, 3), ({"max_command_output_bytes": 2 << 20}, 5)):
            sizes.clear()
            with patch.object(git_adapter, "_git", recording):
                found = git_adapter._nul_in_blobs(self.repo, names, analysis_environment(),
                                                  None if limits is None else self.budget(**limits))
            self.assertEqual((found, len(sizes)), ([False] * 4, commands))
            self.assertLessEqual(max(sizes), git_adapter.BATCH_BYTES)


if __name__ == "__main__":
    unittest.main()
