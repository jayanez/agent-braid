# SPDX-License-Identifier: AGPL-3.0-only
"""Textual merge check of two commits that writes nothing to the repository.

``TextualMerge`` runs ``git merge-tree --write-tree`` in a temporary bare
repository whose only link to the analyzed repository is an
``objects/info/alternates`` entry. Git reads the commits through that entry
and writes the merged trees and blobs to the temporary repository, which is
deleted on exit. The analyzed repository gets no new or changed object, ref,
index or working-tree file, and its configuration is not read, so no merge
driver, filter or hook defined there runs. Its files are not untouched in every
respect: when a merged tree or blob already exists there as a loose object, Git
updates the modification time of that object file, with the same content.

Use
---

``with TextualMerge(repository, cancel_event=...) as merge:``
    ``merge.merge(left, right)`` takes two full commit ids and returns
    ``{"status": "clean"}``, ``{"status": "conflict"}`` or
    ``{"status": "unavailable", "reason": <token from REASONS>}``. The object
    fits the ``textualMerge`` fields of the report and provenance schemas.

Rules
-----

- ``clean`` only for exit code 0 with a tree id on the first output line;
  ``conflict`` only for exit code 1 with a tree id. Any other exit code or
  output, a time or resource limit, Git older than 2.38, a failed setup and a
  merge beyond ``max_merges`` are ``unavailable``. Unavailable is never clean.
- ``file-too-large``: Git merges the content of a file that both sides changed,
  and for very short lines it needs about 100 times the size of the file as
  memory. No system limit does the same on macOS and Linux, so the sizes are
  asked first, and a file above ``FILE_BYTES`` in either side or in a merge base
  is not merged, whatever it holds. When a side renames a directory, Git moves
  the new files of the other side with it, and one can meet another file there.
  So where a side deletes a file, the limit also counts for a new file and a new
  or changed file of the other side with the same last name, in any directory.
  Every other file that one side alone changed is taken whole and has no limit.
  A file that a side renamed can be up to twice as large as the one that was
  looked at.
- A cancellation (``GitExecutionCancelled``) propagates to the caller.
- The check has its own time budget (``wall_seconds`` for all merges of one
  instance), so a slow merge cannot use up the budget of the caller.
- Several threads may merge different pairs with one instance at the same time.

Limit
-----

The temporary repository has no working tree and no configuration of the
analyzed repository. ``.gitattributes`` files, merge drivers and merge
settings are therefore not applied: a path the repository merges with a
custom or ``union`` driver can be reported as a conflict, and a path marked
binary or ``-merge`` is merged as text. ``ATTRIBUTES_LIMIT`` states this for
reports. A clean result is not evidence that two changes are independent.
"""

from __future__ import annotations

from pathlib import Path
import re
import tempfile
import threading

from .git_analysis_env import (
    analysis_command, analysis_environment, check_budget, git_version as _git_version, temporary_directory,
)
from .git_process import (
    GitCommandBudget, GitExecutionCancelled, GitInfrastructureFailure, run_git,
)

MINIMUM_GIT = (2, 38)
MAX_MERGES = 64
WALL_SECONDS = 60.0
FILE_BYTES = 8 * 1024 * 1024  # of one version of a file whose content Git compares or merges

REASONS = (
    "git-too-old", "repository-unavailable", "invalid-commit", "merge-limit", "git-failed",
    "file-too-large",
    "worktree-source",  # set by the adapter: a working tree is not a commit
    "timeout", "output-limit", "scratch-limit", "command-limit", "process-start-failure",
    "resource-limit-unavailable", "git-infrastructure-failure",
)

ATTRIBUTES_LIMIT = (
    "The textual merge check applies no .gitattributes, merge driver or repository merge setting; "
    "a clean result is not evidence of independence."
)

_OID = re.compile(r"^[0-9a-f]{40}$")


def _unavailable(reason: str) -> dict:
    return {"status": "unavailable", "reason": reason}


def _failure(exc: GitInfrastructureFailure) -> dict:
    if isinstance(exc, GitExecutionCancelled):
        raise exc
    return _unavailable(exc.category if exc.category in REASONS else "git-infrastructure-failure")


class TextualMerge:
    """Merge commit pairs of one repository in a temporary bare repository."""

    def __init__(self, repository: Path, *, env: dict[str, str] | None = None,
                 cancel_event: threading.Event | None = None,
                 wall_seconds: float = WALL_SECONDS, max_merges: int = MAX_MERGES) -> None:
        self.repository = Path(repository)
        self.env = analysis_environment() if env is None else env
        self.cancel_event = cancel_event
        self.wall_seconds = wall_seconds
        self.max_merges = max_merges
        self.scratch: Path | None = None
        self._down: dict | None = _unavailable("repository-unavailable")
        self._results: dict[tuple[str, str], dict] = {}
        self._sizes: dict[str, int] = {}
        self._asking = threading.Lock()
        self._changes: dict[tuple[str, str], dict[bytes, bytes] | None] = {}
        self._temporary: tempfile.TemporaryDirectory | None = None
        self._budget: GitCommandBudget | None = None

    def __enter__(self) -> "TextualMerge":
        self._temporary = temporary_directory("agent-braid-merge-")
        root = Path(self._temporary.name)
        # The lists of changed files are long where a branch is far from its base.
        self._budget = GitCommandBudget(temp_root=root, wall_seconds=self.wall_seconds, max_commands=2048,
                                        max_output_bytes=256 * 1024 * 1024, max_command_output_bytes=64 * 1024 * 1024,
                                        cancel_event=self.cancel_event)
        try:
            self._down = self._prepare(root)
        except GitInfrastructureFailure as exc:
            try:
                self._down = _failure(exc)
            except GitExecutionCancelled:
                self._temporary.cleanup()
                raise
        except (OSError, UnicodeError):
            self._down = _unavailable("repository-unavailable")
        return self

    def __exit__(self, *_exc: object) -> None:
        if self._temporary is not None:
            self._temporary.cleanup()

    def _prepare(self, root: Path) -> dict | None:
        """Create the temporary repository; return why merges are unavailable, or ``None``."""
        version = _git_version(self.env, self._budget)
        if version is not None and version < MINIMUM_GIT:
            return _unavailable("git-too-old")
        common = run_git(self.repository, analysis_command(("rev-parse", "--git-common-dir")), env=self.env,
                         budget=self._budget, allow_failure=True)
        if common.returncode:
            return _unavailable("repository-unavailable")
        objects = (self.repository / common.stdout.decode("utf-8").strip()).resolve() / "objects"
        # An alternates line cannot hold a line break, and a leading quote or '#' changes its meaning.
        if not objects.is_dir() or "\n" in str(objects) or str(objects)[:1] in {'"', "#"}:
            return _unavailable("repository-unavailable")
        scratch = root / "scratch.git"
        made = run_git(root, analysis_command(("init", "--bare", "--template=", "-q", str(scratch))), env=self.env,
                       budget=self._budget, allow_failure=True)
        if made.returncode:
            return _unavailable("repository-unavailable")
        (scratch / "objects" / "info").mkdir(parents=True, exist_ok=True)
        (scratch / "objects" / "info" / "alternates").write_text(str(objects) + "\n", encoding="utf-8")
        self.scratch = scratch
        return None

    def merge(self, left: str, right: str, base: str | None = None) -> dict:
        """Merge two full commit ids; the answer does not depend on their order.

        ``base`` is their only merge base, from a caller that knows it. It saves the question for the check of the
        sizes; Git finds the base of the merge itself.
        """
        if self._budget is None:
            raise RuntimeError("TextualMerge is used as a context manager")
        if self._down is not None:
            return dict(self._down)
        if not (isinstance(left, str) and isinstance(right, str)
                and _OID.fullmatch(left) and _OID.fullmatch(right)):
            return _unavailable("invalid-commit")
        key = (min(left, right), max(left, right))
        if key not in self._results:
            if len(self._results) >= self.max_merges:
                return _unavailable("merge-limit")
            self._results[key] = self._run(*key, base)
        return dict(self._results[key])

    def _git(self, *args: str, given: bytes | None = None):
        return run_git(self.scratch, analysis_command(args), env=self.env, budget=self._budget, allow_failure=True,
                       input_bytes=given, poll_interval=0.002)  # several short commands for each merge

    def _obstacle(self, left: str, right: str, known: str | None) -> str | None:
        """Why the content of the files that both sides changed is not merged: a token from ``REASONS``, or ``None``."""
        objects: set[str] = set()
        pending, seen = [(left, right)], set()
        while pending:
            pair = pending.pop()
            seen.add(pair)
            bases = [known]
            if known is None:
                found = self._git("merge-base", "--all", *pair)
                bases = found.stdout.decode("ascii", "replace").split()
                if found.returncode or not all(map(_OID.fullmatch, bases)):
                    return "git-failed"
            # Git merges several bases with each other first, by the same rules.
            pending.extend(two for two in zip(bases, bases[1:]) if two not in seen)
            for base in bases:
                sides = [self._changed(base, side) for side in pair]
                if None in sides:
                    return "git-failed"
                left_side, right_side = sides
                if len(bases) > 1:  # a file that one side changed can meet a change between the bases
                    names = left_side.keys() | right_side.keys()
                else:  # one new file on both sides is taken as it is; one that both deleted can have two new names
                    names = {name for name in left_side.keys() & right_side.keys()
                             if left_side[name] != right_side[name] or left_side[name].endswith(b" D")}
                for name in names:
                    check_budget(self._budget)
                    objects.update(*(self._files(side[name]) for side in sides if name in side))
                if any(line.endswith(b" D") for side in sides for line in side.values()):  # perhaps a renamed directory
                    for line in self._namesakes(*sides) | self._namesakes(*reversed(sides)):
                        check_budget(self._budget)
                        objects.update(self._files(line))
        ask = [name for name in objects if name not in self._sizes]
        if ask:
            sizes = self._git("cat-file", "--batch-check=%(objectsize)", given="".join(f"{name}\n" for name in ask).encode())
            lines = sizes.stdout.split()
            if sizes.returncode or len(lines) != len(ask) or not all(map(bytes.isdigit, lines)):
                return "git-failed"  # an object that is missing gives two words
            self._sizes.update(zip(ask, map(int, lines)))
        return "file-too-large" if any(self._sizes[name] > FILE_BYTES for name in objects) else None

    def _changed(self, base: str, side: str) -> dict[bytes, bytes] | None:
        """Path to ``:<old mode> <new mode> <old id> <new id> <status>`` for each file that ``side`` changed; None on failure."""
        with self._asking:  # threads that wait for the same list ask Git once
            if (base, side) not in self._changes:
                listed = self._git("diff-tree", "-r", "-z", base, side, "--")
                parts = listed.stdout.split(b"\0")
                self._changes[base, side] = (None if listed.returncode or len(parts) % 2 == 0
                                             else dict(zip(parts[1::2], parts[::2])))
        return self._changes[base, side]

    def _namesakes(self, one: dict[bytes, bytes], other: dict[bytes, bytes]) -> set[bytes]:
        """The lines of each new file of ``one`` and of the files of ``other`` that differ from it and have its last name.

        Thousands of files can have one last name, so each name is handled once: when both sides have a line of it and
        there are two different ones, every line of it has another one that it faces.
        """
        named: dict[bytes, tuple[set[bytes], set[bytes]]] = {}
        for which, side in enumerate((one, other)):
            for name, line in side.items():
                check_budget(self._budget)
                if not line.endswith(b" D") if which else line.endswith(b" A"):
                    named.setdefault(name.rpartition(b"/")[2], (set(), set()))[which].add(line)
        found: set[bytes] = set()
        for new, facing in named.values():
            if new and facing and len(new | facing) > 1:
                found |= new | facing
        return found

    @staticmethod
    def _files(header: bytes) -> list[str]:
        """The ids of the old and the new file of one line of a raw diff, without a side that is absent or a submodule."""
        old_mode, new_mode, old, new, _ = header.decode("ascii").removeprefix(":").split(" ")
        return [name for mode, name in ((old_mode, old), (new_mode, new)) if mode not in {"000000", "160000"}]

    def _run(self, left: str, right: str, base: str | None) -> dict:
        try:
            obstacle = self._obstacle(left, right, base)
            if obstacle is not None:
                return _unavailable(obstacle)
            result = self._git("merge-tree", "--write-tree", "--no-messages", left, right)
        except GitInfrastructureFailure as exc:
            return _failure(exc)
        first = result.stdout.split(b"\n", 1)[0].decode("ascii", "replace")
        if result.returncode in {0, 1} and _OID.fullmatch(first):
            return {"status": "clean" if result.returncode == 0 else "conflict"}
        return _unavailable("git-failed")
