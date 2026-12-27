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

from .git_analysis_env import analysis_command, analysis_environment
from .git_process import (
    GitCommandBudget, GitExecutionCancelled, GitInfrastructureFailure, run_git,
)

MINIMUM_GIT = (2, 38)
MAX_MERGES = 528  # 32 sources: 496 pairs, and each source with the base tip
WALL_SECONDS = 60.0

REASONS = (
    "git-too-old", "repository-unavailable", "invalid-commit", "merge-limit", "git-failed",
    "worktree-source",  # set by the adapter: a working tree is not a commit
    "timeout", "output-limit", "scratch-limit", "command-limit", "process-start-failure",
    "resource-limit-unavailable", "git-infrastructure-failure",
)

ATTRIBUTES_LIMIT = (
    "The textual merge check applies no .gitattributes, merge driver or repository merge setting; "
    "a clean result is not evidence of independence."
)

_OID = re.compile(r"^[0-9a-f]{40}$")
_VERSION = re.compile(rb"^git version (\d+)\.(\d+)")


def _unavailable(reason: str) -> dict:
    return {"status": "unavailable", "reason": reason}


def _failure(exc: GitInfrastructureFailure) -> dict:
    if isinstance(exc, GitExecutionCancelled):
        raise exc
    return _unavailable(exc.category if exc.category in REASONS else "git-infrastructure-failure")


def _parse_version(output: bytes) -> tuple[int, int] | None:
    match = _VERSION.match(output)
    return (int(match.group(1)), int(match.group(2))) if match else None


def _git_version(cwd: Path, env: dict[str, str], budget: GitCommandBudget) -> tuple[int, int] | None:
    """Major and minor Git version, or ``None`` when the output is not recognized."""
    result = run_git(cwd, analysis_command(("version",)), env=env, budget=budget, allow_failure=True)
    return _parse_version(result.stdout) if result.returncode == 0 else None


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
        self._temporary: tempfile.TemporaryDirectory | None = None
        self._budget: GitCommandBudget | None = None

    def __enter__(self) -> "TextualMerge":
        self._temporary = tempfile.TemporaryDirectory(prefix="agent-braid-merge-")
        root = Path(self._temporary.name)
        self._budget = GitCommandBudget(temp_root=root, wall_seconds=self.wall_seconds, max_commands=self.max_merges + 8,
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
        version = _git_version(root, self.env, self._budget)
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

    def merge(self, left: str, right: str) -> dict:
        """Merge two full commit ids; the answer does not depend on their order."""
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
            self._results[key] = self._run(*key)
        return dict(self._results[key])

    def _run(self, left: str, right: str) -> dict:
        try:
            result = run_git(self.scratch,
                             analysis_command(("merge-tree", "--write-tree", "--no-messages", left, right)),
                             env=self.env, budget=self._budget, allow_failure=True)
        except GitInfrastructureFailure as exc:
            return _failure(exc)
        first = result.stdout.split(b"\n", 1)[0].decode("ascii", "replace")
        if result.returncode in {0, 1} and _OID.fullmatch(first):
            return {"status": "clean" if result.returncode == 0 else "conflict"}
        return _unavailable("git-failed")
