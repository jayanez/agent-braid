#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Try one real Git against repositories whose own configuration names programs, and say which of them start.

    python3 scripts/try_old_git.py --git /path/to/git --output record.json [--expect 2.30.2]

The repositories are made in a temporary directory. ``planted`` names a file system monitor and has a hook file.
``partial`` misses one object that no source changes, and a promisor remote names the program that would send it.
``beside`` is an ordinary directory of a repository that names no program, and next to it stands ``beside.git``, which is
``partial`` as a bare repository: a fetch from ``beside`` opens that one. ``foreign`` is ``partial`` as another user owns it:
only root can make it, so elsewhere it is listed as not observed.
First come the controls: plain Git must start each program, or its absence later proves nothing. Then every way into a
repository is tried: the analysis of commits and of a working tree, the replay of ``analyze``, the private run of
``prepare``, the parallel integration command, the registration and the hook check. The rules that are checked:

- no planted program starts, with any Git;
- before 2.31 each way is refused with one fixed reason, and the hook check answers ``{}`` and records ``git-unavailable``;
- from 2.31 on, commits and working trees are answered, also in ``partial``, and the hook check records no failure;
- before 2.45.1 the replay, the private run and the integration command refuse ``partial`` with one fixed reason, and the
  integration command, which accepts every owner, refuses ``foreign`` with the same one. The three refuse ``beside`` with
  another fixed reason.

Whether plain Git starts the program of the promisor remote in a fetch from one of these three is recorded and not required:
Git releases that correct CVE-2024-32465 no longer do. Exit status: 0 all rules hold, 1 one does not, 2 the trial could not
run. No network, no login. The parallel integration command needs a limit of memory that macOS does not have; there it is
listed as not observed.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_braid import git_analysis_env as environment, git_replay, git_runtime, plugin_notices, plugin_registry  # noqa: E402
from agent_braid.git_adapter import analyze_git_with_provenance  # noqa: E402

FETCHING = ("replay", "prepare", "integration")
ANOTHER_USER = 65534  # nobody
PROGRAMS = ("monitor", "hook", "transport")
IDENTITY = {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "T",
            "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_AUTHOR_DATE": "2026-01-01T00:00:00+00:00",
            "GIT_COMMITTER_DATE": "2026-01-01T00:00:00+00:00"}  # so all repositories have the same commits


class Fixture:
    """The repositories below ``root`` and what their programs wrote."""

    def __init__(self, root: Path, *, foreign: bool = False):
        self.root, self.home, self.ran = root.resolve(), root.resolve() / "home", root.resolve() / "ran"
        self.home.mkdir()
        self.ran.mkdir()
        self.planted, self.partial = self.root / "planted", self.root / "partial"
        self.base, self.tips, self.both = self._repository(self.planted)
        self.beside = self.root / "holder" / "beside"
        shutil.copytree(self.planted, self.beside.parent)
        self._repository(self.partial)
        for name in PROGRAMS:
            program = self.root / name
            program.write_text(f"#!/bin/sh\n: > '{self.ran / name}'\nexit 1\n")
            program.chmod(0o755)
        self.git(self.planted, "config", "core.fsmonitor", self.root / "monitor")
        (self.planted / ".git/hooks").mkdir(exist_ok=True)
        (self.planted / ".git/hooks/post-index-change").symlink_to(self.root / "hook")
        blob = self.git(self.partial, "rev-parse", "HEAD:c.txt")
        (self.partial / ".git/objects" / blob[:2] / blob[2:]).unlink()
        self.blob = blob
        for key, value in (("core.repositoryFormatVersion", "1"), ("extensions.partialClone", "promise"),
                           ("remote.promise.url", self.partial.as_uri()), ("remote.promise.promisor", "true"),
                           ("remote.promise.uploadpack", self.root / "transport")):
            self.git(self.partial, "config", key, value)
        self.beside.mkdir()
        shutil.copytree(self.partial / ".git", self.beside.with_suffix(".git"))
        self.git(self.beside.with_suffix(".git"), "config", "core.bare", "true")
        self.foreign = self.root / "foreign" if foreign else None
        if self.foreign:
            shutil.copytree(self.partial, self.foreign, symlinks=True)
            for path in (self.foreign, *self.foreign.rglob("*")):
                os.chown(path, ANOTHER_USER, ANOTHER_USER, follow_symlinks=False)
        self.touch()
        self.started()

    def environment(self, **more) -> dict[str, str]:
        return {"PATH": os.environ["PATH"], "HOME": str(self.home), "TMPDIR": tempfile.gettempdir(), "LC_ALL": "C",
                "GIT_CONFIG_NOSYSTEM": "1", **IDENTITY, **{name: str(value) for name, value in more.items()}}

    def run(self, directory, *args, **more) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(directory), *map(str, args)], capture_output=True, text=True,
                              env=self.environment(**more), timeout=60)

    def git(self, directory, *args, **more) -> str:
        done = self.run(directory, *args, **more)
        if done.returncode:
            raise RuntimeError(f"git {args[0]} failed: {done.stderr.strip()}")
        return done.stdout.strip()

    def _repository(self, path: Path) -> tuple[str, dict[str, str], str]:
        """``left`` changes a.txt, ``right`` changes b.txt and ``moved`` an entry of a submodule. The last tree has the first two."""
        path.mkdir()
        self.git(path, "init", "-q")
        for name in "abc":
            (path / f"{name}.txt").write_text(f"base {name}\n")
        self.git(path, "add", "a.txt", "b.txt", "c.txt")
        self.git(path, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},sub")
        (path / "sub").mkdir()  # as in a clone whose submodules are not checked out
        self.git(path, "commit", "-q", "-m", "base")
        base = self.git(path, "rev-parse", "HEAD")
        made = {}
        for name, files in (("left", "a"), ("right", "b"), ("both", "ab"), ("moved", "")):
            index = {"GIT_INDEX_FILE": path / ".git" / f"index-{name}"}
            self.git(path, "read-tree", base, **index)
            for file in files:
                (self.home / "content").write_text(f"changed {file}\n")
                blob = self.git(path, "hash-object", "-w", self.home / "content")
                self.git(path, "update-index", "--cacheinfo", f"100644,{blob},{file}.txt", **index)
            if name == "moved":
                self.git(path, "update-index", "--cacheinfo", f"160000,{'2' * 40},sub", **index)
            made[name] = self.git(path, "write-tree", **index)
        tips = {name: self.git(path, "commit-tree", made[name], "-p", base, "-m", name) for name in ("left", "right", "moved")}
        for name, tip in tips.items():
            self.git(path, "update-ref", f"refs/heads/{name}", tip)
        return base, tips, made["both"]

    def touch(self) -> None:
        """Only the date of a file differs from the index, so that a diff of the working tree writes the index again."""
        os.utime(self.planted / "b.txt", (1, 1))
        (self.planted / "a.txt").write_text("edited a\n")

    def started(self) -> list[str]:
        """The programs that started since the last call."""
        found = sorted(entry.name for entry in self.ran.iterdir())
        for name in found:
            (self.ran / name).unlink()
        return found

    def request(self, repository: Path, *, worktree: bool = False, left: str = "left") -> dict:
        source = {"kind": "worktree", "path": str(repository)} if worktree else {"kind": "commit", "revision": self.tips[left]}
        return {"gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(repository), "baseRevision": self.base,
                "operations": [{"instanceId": name, "attemptId": name + "-1", "source": source, "dependencies": [],
                                "uncertainPaths": []}
                               for name, source in (("left", source),
                                                    ("right", {"kind": "commit", "revision": self.tips["right"]}))]}

    def controls(self) -> dict[str, list[str]]:
        """What plain Git starts."""
        found = {}
        self.run(self.planted, "status")
        found["status in planted"] = self.started()
        self.run(self.planted, "diff", self.base, self.tips["moved"])
        found["diff of a submodule entry in planted"] = self.started()
        self.run(self.partial, "cat-file", "-p", self.blob, GIT_NO_LAZY_FETCH="0")
        found["cat-file in partial"] = self.started()
        for repository in filter(None, (self.partial, self.beside, self.foreign)):
            scratch = self.root / f"scratch-{repository.name}.git"
            self.git(self.root, "init", "-q", "--bare", scratch)
            self.run(scratch, "fetch", "-q", "--depth=1", "--", repository, self.base, GIT_ALLOW_PROTOCOL="file")
            found[f"fetch from {repository.name}"] = self.started()
        return found

    # The ways into a repository. Each returns what it answered, in one line.
    def analysis(self, repository: Path) -> str:
        report, _ = analyze_git_with_provenance(self.request(repository), allow_moved_base=True, textual_merge=True)
        return report["interactions"][0]["classification"]

    def worktree(self, repository: Path) -> str:
        self.touch()
        report, _ = analyze_git_with_provenance(self.request(repository, worktree=True), allow_moved_base=True,
                                                textual_merge=True)
        return report["interactions"][0]["classification"]

    def submodule(self, repository: Path) -> str:
        """The replay refuses a source that moves a submodule entry, after it has read its diff."""
        request = self.request(repository, left="moved")
        report, _ = analyze_git_with_provenance(request, allow_moved_base=True, textual_merge=True)
        try:
            git_replay.produce(request)
        except git_replay.InvalidGitReplay:
            pass
        return report["interactions"][0]["classification"]

    def replay(self, repository: Path) -> str:
        return git_replay.produce(self.request(repository))[0]["result"]

    def prepare(self, repository: Path) -> str:
        request = self.request(repository)
        operations = [{**operation, "declaredWrites": [path]}
                      for operation, path in zip(request["operations"], ("a.txt", "b.txt"))]
        manifest = git_runtime.prepare_run({
            "gitRuntimeRequestVersion": git_runtime.VERSION, "repository": str(repository), "baseRevision": self.base,
            "operations": operations, "order": ["left", "right"], "expectedFinalTree": self.both}, self.root / "run")
        return "prepared" if manifest["steps"][-1]["outputTree"] == self.both else "another tree"

    def integration(self, repository: Path) -> str:
        request, report = self.home / "request.json", self.home / "report.json"
        target = self.git(self.planted, "symbolic-ref", "HEAD")  # the same in each; Git does not answer in ``foreign``
        request.write_text(json.dumps({
            "gitIntegrationPrototypeRequestVersion": "0.1.0-alpha", "repository": str(repository),
            "baseRevision": self.base, "targetRef": target, "operations": [
                {"instanceId": name, "attemptId": name + "-1", "source": {"kind": "commit", "revision": revision},
                 "dependencies": [], "reads": [], "writes": [path], "sharedResources": [], "footprintComplete": True}
                for name, revision, path in (("left", self.tips["left"], "a.txt"), ("right", self.tips["right"], "b.txt"))]}))
        self.started()  # the question for the branch is of this script
        answer = self.command("prototype-git", str(request), "--report-output", str(report))
        return answer.get("reason") or answer["status"]

    def registration(self, repository: Path) -> str:
        home = self.root / "state"
        preview = plugin_registry.plan_setup(home, [repository])
        return plugin_registry.apply(home, preview, preview["previewDigest"])["status"]

    def hook(self, repository: Path) -> str:
        """In a repository that is registered: also where this Git refuses to register it. The answer, then what was recorded."""
        with mock.patch.object(plugin_registry, "_require_git"):
            self.registration(repository)
        self.started()
        self.touch()
        answers = " ".join(json.dumps(self.command("plugin", "hook-check", "--handler", handler, "--home", str(self.root / "state"),
                                                data={"session_id": "s", "cwd": str(repository), **fields}))
                        for handler, fields in (
                            ("H1", {"hook_event_name": "Stop", "stop_hook_active": False, "background_tasks": []}),
                            ("H2", {"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                    "tool_input": {"command": "git merge right"}})))
        record = self.root / "state" / plugin_notices.DIRECTORY / plugin_notices.LOG
        return " ".join([answers, *(line.split()[-1] for line in (record.read_text().splitlines() if record.exists() else ()))])

    def command(self, *args: str, data: dict | None = None) -> dict:
        done = subprocess.run([sys.executable, "-B", "-m", "agent_braid", *args], cwd=ROOT, env=self.environment(), timeout=120,
                              input=json.dumps(data) if data else None, capture_output=True, text=True)
        return json.loads(done.stdout)


@contextmanager
def only_this_git(git: Path):
    with mock.patch.dict(os.environ, {"PATH": f"{git.parent}{os.pathsep}{os.environ['PATH']}"}):
        yield


def expected(way: str, repository: str, version: tuple[int, ...]) -> str:
    """The answer that is due; empty when only the programs count."""
    if version < environment.MINIMUM_GIT:
        return " ".join(["{} {}"] + ["guard-error:git-unavailable"] * 2) if way == "hook" else environment.GIT_TOO_OLD
    if repository == "foreign" and way != "integration":
        return ""  # Git refuses the owner first, if this release looks at it
    if repository != "planted" and way in FETCHING and version < environment.NO_LAZY_FETCH_GIT:
        return environment.GIT_CONFIGURATION if repository == "beside" else environment.GIT_FETCHES
    # Below 2.38 there is no `git merge-tree --write-tree`, so the integration command has no tree to compare.
    merges = version >= (2, 38)
    answers = {"analysis": "independent-candidate", "worktree": "independent-candidate", "submodule": "unknown",
               "replay": "equivalent-observed", "prepare": "prepared", "integration": "completed" if merges else "inconclusive",
               "registration": "configured", "hook": "{} {}"}
    # With a newer Git the missing object is an error of the fetch.
    return "" if repository != "planted" and way in FETCHING else answers[way]


def trial(root: Path, *, integration: bool, foreign: bool = False) -> dict:
    """The record of the Git that is first on ``PATH``."""
    version = environment.git_version(environment.analysis_environment())
    if version is None:
        raise RuntimeError("this Git gives no version")
    fixture = Fixture(root, foreign=foreign)
    controls = fixture.controls()
    wrong = []
    if ({"monitor", "hook"} - set(controls["status in planted"]) or controls["cat-file in partial"] != ["transport"]
            or "monitor" not in controls["diff of a submodule entry in planted"]):
        wrong.append("a control: plain Git did not start a planted program")
    tries = []
    for repository in filter(None, (fixture.planted, fixture.partial, fixture.beside, fixture.foreign)):
        for way in ("analysis", "submodule", "worktree", "replay", "prepare", "integration", "registration", "hook"):
            if way == "integration" and not integration or repository != fixture.planted and way not in ("analysis", *FETCHING):
                continue
            fixture.started()
            try:
                answer = getattr(fixture, way)(repository)
            except ValueError as exc:
                answer = str(exc)
            started, due = fixture.started(), expected(way, repository.name, version)
            row = {"repository": repository.name, "way": way, "answer": answer.replace(str(fixture.root), "<root>"),
                   "started": started}
            tries.append(row)
            if started or (due and answer != due):
                wrong.append(f"{way} in {repository.name}: expected {due or 'no program'}")
    return {"git": ".".join(map(str, version)), "platform": f"{platform.system()} {platform.machine()}", "controls": controls,
            "tries": tries, "wrong": wrong,
            "notObserved": [name for name, seen in (("the parallel integration command", integration),
                                                    ("a repository of another user", foreign)) if not seen]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--git", type=Path, required=True, help="the program to try; its directory goes first on PATH")
    parser.add_argument("--expect", help="the version it must have, such as 2.30.2")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        with only_this_git(args.git.absolute()), tempfile.TemporaryDirectory(prefix="old-git-") as directory:
            record = trial(Path(directory), integration=platform.system() == "Linux", foreign=os.geteuid() == 0)
        if args.expect and record["git"] != args.expect:
            raise RuntimeError(f"the Git that ran is {record['git']}, not {args.expect}")
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError, KeyError) as exc:
        record = {"error": f"{type(exc).__name__}: {exc}"}
    text = json.dumps(record, indent=2, sort_keys=True)
    args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 2 if "error" in record else 1 if record["wrong"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
