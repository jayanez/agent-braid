# SPDX-License-Identifier: AGPL-3.0-only
"""Read-only Git snapshots translated to AIM 0.2 records.

``analyze_git_with_provenance(request, *, env=None, budget=None,
allow_moved_base=False, textual_merge=False)`` returns ``(report, provenance)``.

``env``
    Environment of every Git command. ``None`` means
    ``git_analysis_env.analysis_environment()``: nothing but an allowlist is
    inherited, and the user's ignore file is still applied to untracked files
    (``git_analysis_env.user_excludes_file``). A caller that passes its own
    environment keeps it as given, with no ignore file added: replay, the
    runtime and the integration prototype do that. The tool surface calls
    with ``env=None`` and passes the two options below as keywords.

Worktree sources
    Read with ``--ignore-submodules=dirty``: Git does not run a status inside
    a submodule, so nothing a submodule configures runs. A submodule checked
    out at another commit is still a change of its path; uncommitted changes
    inside a submodule are not observed. A repository clean or process filter
    is refused. Every report with a worktree source carries
    ``WORKTREE_LIMIT``, the submodule sentence: it holds whatever environment
    is used. ``USER_CONFIGURATION_LIMIT`` is added only when the caller passed
    no environment: it describes that environment, and says nothing of one
    the caller built.

What Git does not compare in a working tree
    ``git diff`` and the list of untracked files leave out what the working
    tree hides, so the adapter asks for it (``_unobserved``) and a pair is
    ``independent-candidate`` only when neither source hides a path that the
    other changes:

    - an index entry marked assume-unchanged, and one marked skip-worktree
      whose file is there. Git takes such a file as unchanged without a look
      at it. A skip-worktree entry with no file is the normal state of a
      sparse checkout: nothing is written there, and it is not counted;
    - a file that an ignore rule hides: ``.gitignore``, the repository's
      ``info/exclude``, and the user's ignore file when it applies;
    - another repository or worktree below the working tree, which Git names
      and does not read. It used to be refused; now its path is unobserved.

    These paths are no change of the source: the record, its digests and the
    provenance are as without them. When a changed path of the other source
    meets one of them under the rule of ``footprint_overlap`` (the same path,
    one inside the other, or a spelling that some file system joins), the
    pair gets ``HIDDEN_INDEX_MARK`` or ``HIDDEN_UNTRACKED``, an
    ``independent-candidate`` becomes ``unknown``, and the resources of those
    changes are added to ``sharedResources``, which is where the caller reads
    the path. Two working trees that mark one path are treated the same way.
    Ignored files of two working trees are not compared with each other: a
    build directory in each is normal. The sentences name the remedy; after
    it the pair is answered from the files.

    Stat data that the repository tells Git not to trust (``core.trustctime``,
    ``core.checkStat``) is compared all the same, and no cache of untracked
    files is used. ``--ignore-submodules=dirty`` is given on the command
    line, where it goes before ``diff.ignoreSubmodules`` and
    ``submodule.<name>.ignore``: a submodule at another commit is a change
    whatever they say.

    Still not observed, and said in ``UNOBSERVED_LIMIT`` of every report with
    a worktree source: a hidden file on a path that no other source of the
    request changes; a change of the executable bit alone where the
    repository sets ``core.fileMode`` to false. Also not observed: an edit
    that keeps the size of a file and sets its modification time back, when
    its change time falls in the same second as the one the index holds
    (Git compares whole seconds on some builds).

``allow_moved_base`` (analysis only)
    By default ``baseRevision`` must be an ancestor of every source, because
    replay and the runtime rebuild the exact patch from it; a source that
    does not descend from it is refused with its reason. With this option a
    source is compared from its merge base with ``baseRevision`` instead. Then:

    - the base changes since that merge base are compared with the source's
      own changes (``footprint_overlap``); an overlap gives ``BASE_DRIFT``;
    - a commit source is merged with the base tip (``git_textual_merge``); a
      conflict gives ``BASE_TEXTUAL_CONFLICT``. A merge that is not available
      (a worktree source, old Git, a limit, a failure) gives
      ``TEXTUAL_UNAVAILABLE``: not available never counts as clean;
    - a commit source with no change of its own gives ``SOURCE_MERGED``,
      several merge bases give ``MERGE_BASE_AMBIGUOUS``, a grafts file or a
      replace ref gives ``HISTORY_INCOMPLETE``, and so does a shallow clone
      when the base is not a visible ancestor of the source. The grafts file
      and the replace refs are not read: one replace ref anywhere in the
      repository, whatever object it replaces, gives ``HISTORY_INCOMPLETE``
      for every source;
    - no pair with such a source is ``independent-candidate``: it becomes
      ``unknown`` and carries the reason. No common ancestor is refused.

    Each operation of the provenance then carries ``mergeBase`` (when one was
    determined) and ``baseTextualMerge`` (when the base has moved for it).

``textual_merge``
    Every pair gets a ``textualMerge`` result and its reason. A conflict
    makes the pair ``conflicting`` unless a dependency orders it. A clean or
    unavailable result of the pair's own merge never changes a
    classification. The provenance gains a ``textualMerge`` list.

A source with no change
    The adapter tells the analyzer that its records are observations
    (``analyze(..., observed=True)``; no other caller does), so a source whose
    diff is empty is a fact and not a missing declaration: its pairs can be
    ``independent-candidate``. That holds only where the adapter observed the
    whole of it, which is a source that descends from ``baseRevision`` and
    has no uncertain path. Otherwise the pair is never independent:

    - an uncertain path makes the coverage ``partial``, and a history that
      settles no merge base makes it ``unknown`` (``HISTORY_INCOMPLETE``,
      ``MERGE_BASE_AMBIGUOUS``);
    - behind a moved base (``allow_moved_base``) a source with no change of
      its own gives ``NO_EFFECTS``: the empty diff is against an older
      commit and says nothing of the base tip. ``SOURCE_MERGED`` and an
      unavailable merge with the base tip (``TEXTUAL_UNAVAILABLE``) apply as
      for any other source;
    - the pair's own merge (``textual_merge``) is extra evidence. When it is
      not available the class is the one the paths give, for an empty source
      as for any other.

    One empty source gets two answers by option. A commit source that is
    ``baseRevision`` itself is an observed fact without ``allow_moved_base``,
    and its pairs can be ``independent-candidate``; with the option it gives
    ``SOURCE_MERGED`` and its pairs are ``unknown``. A working tree on the
    base with no change is the same: an observed fact without the option,
    and ``WORKTREE_UNCHANGED`` with it, so its pairs are ``unknown``. The
    answer with the option is the more conservative of the two.

    Why ``unknown`` and not a reason beside ``independent-candidate``: the
    option is the one of the tool surface, where the question comes before or
    during the work. A working tree with nothing written says nothing of the
    work that will be written there, and "footprints are disjoint" about an
    empty footprint reads as leave to run it beside anything. A caller acts
    on the class and on the counts of the summary, not on a second reason
    line. The same question about a branch already answered ``unknown``
    (``SOURCE_MERGED``), so one rule now holds for both kinds of source.
    Nothing is lost: a working tree that will stay empty needs no ordering.
    Replay and the runtime call without the option, on records of finished
    work, and keep the observed fact.

Number of commands
    One observation of a source runs a bounded number of Git commands, not a
    number for each changed file. For a commit source the modes and object ids
    come from one ``git diff --raw``, the sizes from one ``git cat-file
    --batch-check`` and the contents from ``git cat-file --batch``, which gets
    object ids on its standard input and never a path; for a worktree source
    the index entries come from ``git ls-files --stage``, one command for each
    ``INDEX_PATH_BYTES`` of changed paths, and what Git does not compare from
    two more commands: ``git ls-files -v``, one line for each index entry, and
    the ignored files with a directory of them as one name. The first is the
    only output that grows with the size of the repository: under the 8 MB
    limit of one command that is about 240,000 files with paths of 30 bytes
    (measured: 33 bytes for each file), and a larger index is refused
    (``output-limit``). A batch holds at most
    ``BATCH_BYTES`` of contents, so that is what is in memory at a time. A
    file that does not fit in a batch is read by a command of its own
    (``git cat-file blob``), under the same limit as any other output (8 MB).
    Each source is still observed twice, by separate commands.

Programs that the repository names
    Every command is built by ``git_analysis_env.analysis_command``: no
    command shows a commit, and every diff has no external diff, no textconv
    and a submodule as its two commit ids, whatever the repository or a
    submodule configures. A file entry of a tree that names a commit, a tag
    or a tree is a binary change (``B``), so its pairs are ``unknown``; an
    entry whose object is missing is refused.

A reason that changes a pair's class is listed before the path sentences.

With both options off the report and the provenance have the fields they had
before the options existed. Added reasons come from ``analysis_reasons``.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess

from . import analysis_reasons as reasons
from . import git_place
from .analysis import InvalidAnalysis, analyze, exact_keys, _canonical, _digest
from .footprint_overlap import _first_names, _fold_path
from .git_analysis_env import analysis_command, analysis_environment, user_excludes_file
from .git_process import GitCommandBudget, GitCommandFailure, run_git
from .git_textual_merge import ATTRIBUTES_LIMIT, TextualMerge


REQUEST_VERSION = "0.1.0-alpha"
MAX_GIT_OUTPUT = 8_000_000
BATCH_BYTES = 4_000_000  # contents that one `git cat-file --batch` returns
INDEX_PATH_BYTES = 64_000  # path bytes on the command line of one `git ls-files --stage`
MOVED_BASE_LIMIT = (
    "A moved base is accepted for analysis only; replay and execution need a base revision "
    "that is an ancestor of every source."
)
WORKTREE_LIMIT = (
    "A working-tree source is read without entering submodules: uncommitted changes inside a "
    "submodule are not observed."
)
USER_CONFIGURATION_LIMIT = (
    "A working-tree source is read without user Git configuration other than the ignore file: a "
    "file that a user-level filter or line-ending setting would normalize can count as changed."
)
UNOBSERVED_LIMIT = (
    "In a working-tree source Git does not compare ignored files, nested repositories or index entries marked "
    "assume-unchanged or skip-worktree: a pair is unknown when the other source changes such a path, and such a file "
    "anywhere else is not observed. Where the repository sets core.fileMode to false, a change of the executable "
    "bit alone is not observed either."
)
# What the repository tells Git not to compare of a file's stat data is compared all the same: a
# difference only makes Git read the file, so a setting can no longer hide an edit that kept size and time.
_STRICT_STAT = ("-c", "core.trustctime=true", "-c", "core.checkStat=default")
_EMPTY_SNAPSHOT = hashlib.sha256(b"").hexdigest()


class InvalidGitAnalysis(InvalidAnalysis):
    """The Git request or observed repository state is unsupported.

    ``fixed`` says that the whole text is made of constants of this module, with no path, request
    value or Git output in it, so a tool surface can show it as the reason of the refusal. It is
    true for every refusal of ``_require`` and false for one raised with what Git printed.
    """

    fixed = False


def _require(condition: bool, message: str, *, pointer: str | None = None,
             expected: str | None = None) -> None:
    """Refuse with a message made of constants: never a path, a request value or Git output."""
    if not condition:
        error = InvalidGitAnalysis(message, pointer=pointer, expected=expected)
        error.fixed = True
        raise error


def _git_result(cwd: Path, *args: str, env: dict[str, str] | None = None,
                budget: GitCommandBudget | None = None,
                allow_failure: bool = False, input_bytes: bytes | None = None):
    args = analysis_command(args)  # the one place that decides what a Git command of an analysis may be
    if budget is not None:
        try:
            return run_git(cwd, args, env=env or os.environ.copy(), budget=budget,
                           allow_failure=allow_failure, input_bytes=input_bytes)
        except GitCommandFailure as exc:
            raise InvalidGitAnalysis(f"Git observation failed: {args[0]}") from exc
    try:
        return subprocess.run(
            ["git", "-C", str(cwd), *args], capture_output=True, check=False,
            env=env, timeout=30, input=input_bytes,
        )
    except subprocess.TimeoutExpired as exc:
        raise InvalidGitAnalysis(f"Git observation failed: {args[0]} timed out") from exc


def _git(cwd: Path, *args: str, env: dict[str, str] | None = None,
         budget: GitCommandBudget | None = None, input_bytes: bytes | None = None) -> bytes:
    process = _git_result(cwd, *args, env=env, budget=budget, input_bytes=input_bytes)
    if process.returncode:
        reason = process.stderr.decode("utf-8", "replace").strip()
        raise InvalidGitAnalysis(f"Git observation failed: {reason or args[0]}")
    _require(len(process.stdout) <= MAX_GIT_OUTPUT, "Git observation exceeds 8 MB")
    return process.stdout


def _decode(output: bytes, label: str) -> str:
    try:
        return output.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InvalidGitAnalysis(f"invalid UTF-8 in {label}") from exc


def _text(output: bytes, label: str) -> str:
    return _decode(output, label).strip()


def _nul_in_blobs(root: Path, objects: list[str], env: dict[str, str] | None = None,
                  budget: GitCommandBudget | None = None) -> list[bool]:
    """Whether each object is not text: a blob with a NUL byte, or no blob at all. In the order of ``objects``."""
    if not objects:
        return []
    form = "%(objecttype) %(objectsize)"
    headers = _git(root, "cat-file", "--buffer", f"--batch-check={form}", env=env, budget=budget,
                   input_bytes="".join(f"{name}\n" for name in objects).encode()).splitlines()
    _require(len(headers) == len(objects), "malformed Git object listing")
    limit = BATCH_BYTES if budget is None else min(BATCH_BYTES, budget.max_command_output_bytes // 2)
    found: list[bool] = []
    batch: list[tuple[str, bytes, int]] = []

    def read_batch() -> None:
        if not batch:
            return
        output = _git(root, "cat-file", "--buffer", f"--batch={form}", env=env, budget=budget,
                      input_bytes="".join(f"{name}\n" for name, _, _ in batch).encode())
        start = 0
        for _, header, size in batch:
            content = start + len(header) + 1
            end = content + size
            _require(output[start:content] == header + b"\n" and output[end:end + 1] == b"\n",
                     "malformed Git object contents")
            found.append(output.find(b"\0", content, end) != -1)
            start = end + 1
        _require(start == len(output), "malformed Git object contents")
        batch.clear()

    used = 0
    for name, header in zip(objects, headers):
        kind, _, digits = header.partition(b" ")
        _require(kind in {b"blob", b"commit", b"tag", b"tree"} and digits.isdigit(),
                 "Git observation failed: an object of the source is missing")
        size = int(digits)
        cost = size + len(header) + 2
        alone = kind != b"blob" or cost > limit
        if alone or used + cost > limit:
            read_batch()  # what comes first in path order is also refused first
            used = 0
        if kind != b"blob":
            # A file entry that names a commit, a tag or a tree. It is not text, and no command is asked to print
            # it: `git show` would run the textconv filter and the signature checker that the repository names.
            found.append(True)
        elif alone:
            # Too large for a batch: read alone, by object id, which applies no attribute of a path.
            _require(budget is not None or size <= MAX_GIT_OUTPUT, "Git observation exceeds 8 MB")
            found.append(b"\0" in _git(root, "cat-file", "blob", name, env=env, budget=budget))
        else:
            batch.append((name, header, size))
            used += cost
    read_batch()
    return found


def _index_modes(worktree: Path, paths: list[str], env: dict[str, str] | None = None,
                 budget: GitCommandBudget | None = None) -> dict[str, str]:
    """Mode of the first index entry at or below each path; a path with no entry is left out."""
    env = {**(os.environ if env is None else env), "GIT_LITERAL_PATHSPECS": "1"}
    groups: list[list[str]] = []
    used = INDEX_PATH_BYTES
    for path in paths:
        length = len(path.encode()) + 1
        if used + length > INDEX_PATH_BYTES:
            groups.append([])
            used = 0
        groups[-1].append(path)
        used += length
    modes: dict[str, str] = {}
    for group in groups:
        output = _git(worktree, "ls-files", "--stage", "-z", "--", *group, env=env, budget=budget)
        first: dict[bytes, str] = {}
        for entry in output.split(b"\0")[:-1]:
            header, separator, name = entry.partition(b"\t")
            mode = header.split(b" ", 1)[0]
            _require(bool(separator) and mode.isdigit(), "malformed index entry")
            while name:  # the entry itself, then each directory above it
                first.setdefault(name, mode.decode("ascii"))
                name = name.rpartition(b"/")[0]
        modes.update((path, first[path.encode()]) for path in group if path.encode() in first)
    return modes


def _read_bounded(path: Path) -> bytes:
    """The file, or one byte more than ``MAX_GIT_OUTPUT`` of a larger one."""
    with path.open("rb") as stream:
        return stream.read(MAX_GIT_OUTPUT + 1)


def confirm_place(root: Path, shared: Path, budget: GitCommandBudget) -> None:
    """Ask Git which repository it reads in `root`; ``git_place.Elsewhere`` unless it is the one of ``git_place.place``."""
    git_place.confirm(root, shared, _git(root, *git_place.QUESTION, env=analysis_environment(), budget=budget))


def _repo_root(path: Path, env: dict[str, str] | None = None,
               budget: GitCommandBudget | None = None) -> Path:
    root = Path(_text(_git(path, "rev-parse", "--show-toplevel", env=env, budget=budget),
                      "repository root"))
    _require(root.is_absolute() and root.is_dir(), "repository must be a non-bare worktree")
    root = root.resolve()
    # `core.worktree` can name the checkout of another repository, and every later command runs in `root`.
    _require(root == path or _git_directory(root, env, budget) == _git_directory(path, env, budget),
             "the Git data of the directory names a working tree of another repository")
    return root


def _git_directory(path: Path, env: dict[str, str] | None, budget: GitCommandBudget | None) -> Path:
    return Path(_text(_git(path, "rev-parse", "--absolute-git-dir", env=env, budget=budget),
                      "Git directory")).resolve()


def _common_identity(root: Path, base: str, env: dict[str, str] | None = None,
                     budget: GitCommandBudget | None = None) -> str:
    roots = _text(_git(root, "rev-list", "--max-parents=0", base, env=env, budget=budget),
                  "root commits").splitlines()
    _require(bool(roots), "repository has no root commit")
    return hashlib.sha256("\n".join(sorted(roots)).encode()).hexdigest()


def _resolve(root: Path, revision: str, env: dict[str, str] | None = None,
             budget: GitCommandBudget | None = None, pointer: str | None = None) -> str:
    _require(isinstance(revision, str) and revision.strip(), "invalid Git revision",
             pointer=pointer, expected="a non-blank string" if pointer is not None else None)
    if pointer is None:
        output = _git(root, "rev-parse", "--verify", f"{revision}^{{commit}}", env=env, budget=budget)
    else:
        # The revision is a request value: the refusal names its place, never the value or Git's message.
        found = {"pointer": pointer, "expected": "an existing local branch, tag or commit"}
        _require(not revision.startswith("-"), "revision not found", **found)
        process = _git_result(root, "rev-parse", "--verify", f"{revision}^{{commit}}",
                              env=env, budget=budget, allow_failure=True)
        _require(process.returncode == 0, "revision not found", **found)
        output = process.stdout
    value = _text(output, "revision")
    _require(len(value) == 40 and all(char in "0123456789abcdef" for char in value),
             "revision did not resolve to a commit")
    return value


def _is_ancestor(root: Path, base: str, source: str,
                 env: dict[str, str] | None = None,
                 budget: GitCommandBudget | None = None) -> bool:
    process = _git_result(root, "merge-base", "--is-ancestor", base, source,
                          env=env, budget=budget, allow_failure=True)
    _require(process.returncode in {0, 1}, "Git ancestry observation failed")
    return process.returncode == 0


def _merge_bases(root: Path, base: str, tip: str, env: dict[str, str] | None = None,
                 budget: GitCommandBudget | None = None) -> list[str]:
    process = _git_result(root, "merge-base", "--all", base, tip, env=env, budget=budget,
                          allow_failure=True)
    _require(process.returncode in {0, 1}, "Git ancestry observation failed")
    return sorted(_decode(process.stdout, "merge bases").split())


def _history_cut(where: Path, env: dict[str, str] | None = None,
                 budget: GitCommandBudget | None = None) -> bool:
    """A shallow clone: parents are missing, so a merge base may not be the real one."""
    return _text(_git(where, "rev-parse", "--is-shallow-repository", env=env, budget=budget),
                 "shallow state") != "false"


def _history_rewritten(where: Path, env: dict[str, str] | None = None,
                       budget: GitCommandBudget | None = None) -> bool:
    """A grafts file or a replace ref: a commit can show parents it does not have."""
    grafts = Path(_text(_git(where, "rev-parse", "--git-path", "info/grafts", env=env, budget=budget),
                        "grafts path"))
    grafts = grafts if grafts.is_absolute() else where / grafts
    if grafts.exists():
        return True
    return bool(_git(where, "for-each-ref", "--count=1", "refs/replace/", env=env, budget=budget).strip())


def _start(where: Path, base: str, tip: str, label: str, *, env: dict[str, str] | None,
           budget: GitCommandBudget | None, pointer: str | None, history: dict | None,
           commit: bool) -> str | None:
    """Commit the source is compared from, or ``None`` when the history does not settle one.

    ``history`` is ``None`` for the strict rule (the base is an ancestor of the source). Otherwise
    it is filled with ``mergeBase`` and with the ``reason`` that keeps the source from being
    independent of anything.
    """
    if history is None:
        _require(_is_ancestor(where, base, tip, env, budget),
                 f"base revision is not an ancestor of the {label}", pointer=pointer,
                 expected="a source that descends from baseRevision, or moved-base analysis")
        return base
    history.clear()
    # Rewritten parents can make any commit look like an ancestor, so this comes first.
    if _history_rewritten(where, env, budget):
        history["reason"] = reasons.HISTORY_INCOMPLETE
        return None
    if _is_ancestor(where, base, tip, env, budget):
        merge_base = base
    elif _history_cut(where, env, budget):
        history["reason"] = reasons.HISTORY_INCOMPLETE
        return None
    else:
        bases = _merge_bases(where, base, tip, env, budget)
        _require(bool(bases), f"the {label} shares no history with the base revision",
                 pointer=pointer, expected="a source with a common ancestor with baseRevision")
        if len(bases) > 1:
            history["reason"] = reasons.MERGE_BASE_AMBIGUOUS
            return None
        merge_base = bases[0]
    history["mergeBase"] = merge_base
    if commit and merge_base == tip:
        history["reason"] = reasons.SOURCE_MERGED
    return merge_base


def _folded(path: str) -> tuple[str, ...]:
    """The folded path ``footprint_overlap`` compares; the empty tuple is the root.

    No element is empty or holds a ``/``: ``_fold_path`` splits a segment on the separator that
    normalization produces, and returns the root for a path with a piece that reads as ``..``.
    """
    return tuple(_fold_path([segment for segment in path.split("/") if segment not in ("", ".")]))


def _segments(path: str) -> list[str]:
    return [segment for segment in path.split("/") if segment not in ("", ".")]


def _spellings(path: str):
    """``((directory, folded name), segment)`` for each directory of a path and the name by which the path goes on."""
    segments = _segments(path)
    for position, name in enumerate(_first_names(segments)):
        if name is not None:
            yield (tuple(segments[:position]), name), segments[position]


class _Paths:
    """Git paths, indexed to ask whether a path is not disjoint from one of them under ``footprint_overlap``.

    Two Git paths are not disjoint there when the folded segments of one are a prefix of the
    other's (the same file, a directory above it, or a case or normalization variant), or when
    they part at one folded name in two spellings (``Lib/a`` and ``lib/b``). A path whose
    segments all fold to nothing, or with a piece that folds to ``..``, is the root, a prefix of
    every path. ``tests/test_git_adapter_moved_base.py`` holds ``meets`` equal to one ``overlap``
    call for each pair, on listed and on random paths.
    """

    def __init__(self, paths) -> None:
        self.files, self.above, self.spelled = set(), set(), {}
        for path in paths:
            key = _folded(path)
            self.files.add(key)
            self.above.update(key[:length] for length in range(len(key)))
            for place, segment in _spellings(path):
                self.spelled.setdefault(place, set()).add(segment)

    def meets(self, path: str) -> bool:
        key = _folded(path)
        if key in self.files or key in self.above or any(key[:length] in self.files for length in range(len(key))):
            return True
        return any(self.spelled.get(place, {segment}) != {segment} for place, segment in _spellings(path))


def _paths_overlap(left: list[str], right: list[str]) -> bool:
    """True unless every pair of observed Git paths is disjoint under ``footprint_overlap`` (``_Paths``)."""
    index = _Paths(right)
    return any(index.meets(path) for path in left)


def _unobserved(worktree: Path, ignore: tuple[str, ...], env: dict[str, str] | None,
                budget: GitCommandBudget | None) -> dict[str, list[str]]:
    """Paths of a working tree whose files Git does not compare, in two commands whatever their number.

    ``marked`` are index entries that Git takes as unchanged without a look at the file: every
    entry marked assume-unchanged, and an entry marked skip-worktree whose file is there. A
    skip-worktree entry with no file is the normal state of a sparse checkout and is left out.
    ``untracked`` are the files that an ignore rule hides; a directory with nothing but such
    files is one name, so a build directory costs one line.
    """
    marked = []
    for entry in _git(worktree, "ls-files", "-v", "-z", env=env, budget=budget).split(b"\0"):
        tag, name = entry[:1], entry[2:]  # "H name"; a lower-case tag is assume-unchanged, S is skip-worktree
        if tag.islower() or tag == b"S" and os.path.lexists(os.path.join(os.fsencode(worktree), name)):
            marked.append(_decode(name, "index path"))
    ignored = _git(worktree, *ignore, "ls-files", "-z", "--others", "--ignored", "--exclude-standard",
                   "--directory", env=env, budget=budget)
    return {"marked": marked,
            "untracked": [_decode(item, "ignored path").rstrip("/") for item in ignored.split(b"\0") if item]}


def _parse_name_status(output: bytes) -> list[tuple[str, str]]:
    parts = output.split(b"\0")
    if parts and parts[-1] == b"":
        parts.pop()
    _require(len(parts) % 2 == 0, "malformed Git name-status output")
    changes = []
    for index in range(0, len(parts), 2):
        status = _decode(parts[index], "change status")
        path = _decode(parts[index + 1], "changed path")
        _require(path and not path.startswith("/") and "\x00" not in path,
                 "unsafe changed path")
        changes.append((status, path))
    return changes


def _snapshot(root: Path, base: str, source: dict,
              env: dict[str, str] | None = None,
              budget: GitCommandBudget | None = None,
              pointer: str | None = None,
              history: dict | None = None,
              excludes: str | None = None,
              unobserved: dict | None = None) -> tuple[list[tuple[str, str]], str, str]:
    """Changes, resolved source and fingerprint of one source.

    ``unobserved``, when given, is filled for a worktree source with the paths that Git does not
    compare there (``_unobserved``, and the nested repositories among the untracked paths).
    """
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
        raw = _git(root, "diff", "--no-ext-diff", "--no-textconv", "--raw", "--no-abbrev", "-z",
                   "--no-renames", start, resolved, "--", env=env, budget=budget)
        payload = _git(root, "diff", "--no-ext-diff", "--no-textconv", "--binary",
                       "--no-renames", start, resolved, "--", env=env, budget=budget)
        changes, blobs = [], {}
        for position, (header, path) in enumerate(_parse_name_status(raw)):
            fields = header.split(" ")  # :<old mode> <new mode> <old id> <new id> <status>
            _require(len(fields) == 5 and header.startswith(":"), "malformed Git raw diff output")
            _, mode, _, name, status = fields
            if status in {"A", "M"}:
                if mode in {"120000", "160000"}:
                    status = "B"
                else:
                    blobs[position] = name
            changes.append((status, path))
        for position, binary in zip(blobs, _nul_in_blobs(root, list(blobs.values()), env, budget)):
            if binary:
                changes[position] = ("B", changes[position][1])
        return changes, resolved, hashlib.sha256(payload).hexdigest()
    _require(kind == "worktree", "unsupported Git source kind")
    worktree = _repo_root(Path(source["path"]).expanduser().resolve(), env, budget)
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
    raw = _git(worktree, *_STRICT_STAT, "diff", "--no-ext-diff", "--no-textconv", "--ignore-submodules=dirty",
               "--name-status", "-z", "--no-renames", start, "--", env=env, budget=budget)
    # The user's ignore file counts as in Git: only when the repository configuration names none.
    ignore: tuple[str, ...] = ()
    if excludes is not None:
        own = _git_result(worktree, "config", "--get", "core.excludesFile", env=env, budget=budget,
                          allow_failure=True)
        _require(own.returncode in {0, 1}, "Git configuration observation failed")
        if own.returncode == 1:
            ignore = ("-c", f"core.excludesFile={excludes}")
    ignore += ("-c", "core.untrackedCache=false")  # the directories are read, never a cache of their times
    untracked = _git(worktree, *ignore, "ls-files", "-z", "--others", "--exclude-standard",
                     env=env, budget=budget)
    changes = _parse_name_status(raw)
    untracked_paths = [_decode(item, "untracked path") for item in untracked.split(b"\0") if item]
    # A name that ends in a slash is another repository or worktree below this one. Git does not read
    # its files, and they are not a change of this source: the path is unobserved, like an ignored one.
    nested = [path.rstrip("/") for path in untracked_paths if path.endswith("/")]
    untracked_paths = [path for path in untracked_paths if not path.endswith("/")]
    if unobserved is not None:
        unobserved.clear()
        unobserved.update(_unobserved(worktree, ignore, env, budget))
        unobserved["untracked"] += nested
    changes.extend(("A", path) for path in untracked_paths)
    modes = _index_modes(worktree, [path for status, path in changes if status in {"A", "M"}],
                         env, budget)
    classified = []
    for status, path in changes:
        candidate = worktree / path
        if status in {"A", "M"}:
            if candidate.is_symlink() or modes.get(path) in {"120000", "160000"}:
                status = "B"
            elif candidate.is_file():
                resolved_candidate = candidate.resolve()
                _require(resolved_candidate.is_relative_to(worktree), "changed path escapes worktree")
                data = _read_bounded(resolved_candidate)
                _require(len(data) <= MAX_GIT_OUTPUT, "changed file exceeds 8 MB")
                if b"\0" in data:
                    status = "B"
            else:
                status = "B"
        classified.append((status, path))
    changes = classified
    payload = _git(worktree, *_STRICT_STAT, "diff", "--no-ext-diff", "--no-textconv", "--ignore-submodules=dirty",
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
            data = _read_bounded(candidate)
        _require(len(data) <= MAX_GIT_OUTPUT, "untracked file exceeds 8 MB")
        hashes.append((name, hashlib.sha256(data).hexdigest()))
    fingerprint = hashlib.sha256(payload + _canonical(hashes)).hexdigest()
    return changes, f"worktree:{head}", fingerprint


def _record(operation: dict, repo_id: str, base: str, root: Path,
            env: dict[str, str] | None = None,
            budget: GitCommandBudget | None = None, pointer: str | None = None,
            moved: bool = False, excludes: str | None = None) -> tuple[dict, dict]:
    """Return the AIM record and its observation; with ``moved`` the observation has a ``history``.

    The observation also has ``unobserved`` (``_snapshot``) and ``resources``, the resource of each
    changed path; the caller takes both out before the observation is stored.
    """
    required = {"instanceId", "attemptId", "source", "dependencies", "uncertainPaths"}
    here = pointer or ""
    at = (lambda name: f"{here}/{name}") if pointer is not None else (lambda name: None)
    if pointer is None:
        _require(set(operation) == required, "invalid Git operation fields")
    else:
        exact_keys(operation, required, "invalid Git operation fields", here)
    for name in ("instanceId", "attemptId"):
        _require(isinstance(operation[name], str) and operation[name].strip(), f"invalid {name}",
                 pointer=at(name), expected="a non-blank string" if pointer is not None else None)
    dependencies = operation["dependencies"]
    uncertain = operation["uncertainPaths"]
    for name, items in (("dependencies", dependencies), ("uncertainPaths", uncertain)):
        _require(isinstance(items, list), f"invalid {name}", pointer=at(name),
                 expected="an array of nonempty strings" if pointer is not None else None)
        for index, item in enumerate(items):
            _require(isinstance(item, str) and bool(item), f"invalid {name}",
                     pointer=at(f"{name}/{index}"),
                     expected="a nonempty string" if pointer is not None else None)
    _require(isinstance(operation["source"], dict), "invalid Git source", pointer=at("source"),
             expected="an object describing a commit or worktree source" if pointer is not None else None)
    unobserved, unobserved_again = {}, {}
    if moved:
        history, again = {}, {}
        before = _snapshot(root, base, operation["source"], env, budget, at("source"), history, excludes, unobserved)
        after = _snapshot(root, base, operation["source"], env, budget, at("source"), again, excludes,
                          unobserved_again)
        _require(history == again, "Git source changed during observation")
    else:
        history = None
        before = _snapshot(root, base, operation["source"], env, budget, at("source"), None, excludes, unobserved)
        after = _snapshot(root, base, operation["source"], env, budget, at("source"), None, excludes,
                          unobserved_again)
    _require(before == after and unobserved == unobserved_again, "Git source changed during observation")
    changes, resolved, snapshot = before
    undetermined = False
    if history is not None:
        merge_base = history.get("mergeBase")
        undetermined = merge_base is None
        history["reasons"] = [history.pop("reason")] if "reason" in history else []
        history["commit"] = None if resolved.startswith("worktree:") else resolved
        history["baseMoved"] = merge_base not in {None, base}
        if history["baseMoved"]:
            drift = _git(root, "diff", "--no-ext-diff", "--no-textconv", "--name-only", "-z",
                         "--no-renames", merge_base, base, "--", env=env, budget=budget)
            if _paths_overlap([_decode(item, "changed path") for item in drift.split(b"\0") if item],
                              [path for _, path in changes]):
                history["reasons"].append(reasons.BASE_DRIFT)
            if not changes:
                # Nothing of its own behind a base that moved: not a fact about the base tip.
                history["reasons"].append(reasons.NO_EFFECTS)
        elif not changes and not undetermined and history["commit"] is None:
            # A working tree on the base with nothing written: the work has not started, or it is hidden.
            history["reasons"].append(reasons.WORKTREE_UNCHANGED)
    effects = []
    resources = {}
    partial = False
    for status, path in sorted(changes, key=lambda item: (item[1], item[0])):
        resource = f"git://{repo_id}/{path}"
        if path in uncertain or status not in {"A", "M", "D"}:
            resource = f"git-unsupported://{repo_id}/{path}?operation={operation['instanceId']}"
            kind, partial = "unknown", True
        elif status == "D":
            resource = f"git-unsupported://{repo_id}/{path}?operation={operation['instanceId']}"
            kind, partial = "unknown", True
        else:
            kind = "write"
        effects.append({"kind": kind, "resource": resource})
        resources[path] = resource
    if uncertain:
        partial = True
    observation = {
        "base": base, "resolvedSource": resolved, "snapshot": f"sha256:{snapshot}",
        "changes": changes, "uncertainPaths": sorted(uncertain),
    }
    if history is not None:
        observation["mergeBase"] = history.get("mergeBase")
    record = {
        "aimVersion": "0.2.0-draft",
        "instanceId": operation["instanceId"],
        "attemptId": operation["attemptId"],
        "definition": {"id": "git-change-set", "digest": _digest(observation)},
        "inputDigest": _digest({"operation": operation, "observation": observation}),
        "dependencies": dependencies,
        "readVersions": {},
        "effects": {
            "declared": [], "inferred": [], "observed": effects,
            "coverage": {
                "status": "unknown" if undetermined else "partial" if partial else "complete",
                "domain": "Git tracked and non-ignored untracked path mutations",
                "method": "read-only Git snapshot",
            },
        },
        "evidence": [{
            "property": "independence", "method": "declared",
            "domain": "syntactic Git path identity only",
            "assumptions": ["Git observations are stable", "Hidden semantic effects are outside coverage"],
            "observationContract": "Resolved commits, diff bytes, and untracked content hashes",
            "executionContract": "No execution authorization; read-only analysis only",
            "assuranceClass": 1,
        }],
    }
    observation = {**observation, "unobserved": unobserved, "resources": resources}
    if history is not None:
        observation["history"] = history
    return record, observation


_UNOBSERVED = (("marked", reasons.HIDDEN_INDEX_MARK), ("untracked", reasons.HIDDEN_UNTRACKED))


def _unobserved_pairs(report: dict, sources: dict[str, dict]) -> dict[tuple[str, str], list[str]]:
    """The reasons of each pair in which one source changes a path that the other does not observe.

    ``sources`` maps an operation to its ``unobserved`` paths and to the ``resources`` of its
    changed paths. The resources of the changes that met such a path are added to the pair's
    ``sharedResources``: that is where the caller reads which path it is. Two sources that both
    mark one path in the index hide it from each other, and get the reason too. Ignored files of
    two working trees are not compared with each other: each tree has its own.
    """
    indexes: dict[tuple[str, str], _Paths] = {}

    def index(name: str, cause: str) -> _Paths | None:
        paths = sources[name]["unobserved"].get(cause)
        if paths and (name, cause) not in indexes:
            indexes[name, cause] = _Paths(paths)
        return indexes.get((name, cause))

    found = {}
    for interaction in report["interactions"]:
        added, shared = [], set()
        for mine, theirs in ((interaction["left"], interaction["right"]), (interaction["right"], interaction["left"])):
            for cause, sentence in _UNOBSERVED:
                hidden = index(mine, cause)
                if hidden is None:
                    continue
                met = [resource for path, resource in sources[theirs]["resources"].items() if hidden.meets(path)]
                shared.update(met)
                if met or cause == "marked" and mine == interaction["left"] and any(
                        hidden.meets(path) for path in sources[theirs]["unobserved"].get("marked", ())):
                    added.append(sentence)
        if added:
            found[interaction["left"], interaction["right"]] = list(dict.fromkeys(added))
            interaction["sharedResources"] = sorted({*interaction["sharedResources"], *shared})
    return found


def _amend(report: dict, histories: dict[str, dict], base: str, root: Path,
           env: dict[str, str], budget: GitCommandBudget | None, textual_merge: bool,
           unobserved: dict[tuple[str, str], list[str]]) -> list[dict]:
    """Run the textual merges and apply their results, the history reasons and the reasons of
    unobserved paths (``_unobserved_pairs``) to the pairs.

    Returns the pair results for the provenance. An ``ordered`` pair keeps its class; a textual
    conflict makes any other pair ``conflicting``; a history reason or an unobserved path makes an
    ``independent-candidate`` pair ``unknown``. A source behind a moved base whose merge with the
    base tip is not available has such a reason: only a completed, clean merge leaves it without
    one. Nothing here makes a pair more permissive.
    """
    worktree = {"status": "unavailable", "reason": "worktree-source"}
    pairs: list[dict] = []
    if textual_merge or any(history["baseMoved"] for history in histories.values()):
        with TextualMerge(root, env=env,
                          cancel_event=budget.cancel_event if budget is not None else None) as merger:
            for _, history in sorted(histories.items()):
                if history["baseMoved"]:
                    result = merger.merge(history["commit"], base) if history["commit"] else dict(worktree)
                    history["baseTextualMerge"] = result
                    if result["status"] == "conflict":
                        history["reasons"].append(reasons.BASE_TEXTUAL_CONFLICT)
                    elif result["status"] != "clean":
                        history["reasons"].append(reasons.TEXTUAL_UNAVAILABLE)
            for interaction in report["interactions"] if textual_merge else ():
                left = histories.get(interaction["left"], {}).get("commit")
                right = histories.get(interaction["right"], {}).get("commit")
                result = merger.merge(left, right) if left and right else dict(worktree)
                interaction["textualMerge"] = result
                pairs.append({"left": interaction["left"], "right": interaction["right"], **result})
        report["limits"].append(ATTRIBUTES_LIMIT)
    sentence = {"clean": reasons.TEXTUAL_CLEAN, "conflict": reasons.TEXTUAL_CONFLICT,
                "unavailable": reasons.TEXTUAL_UNAVAILABLE}
    for interaction in report["interactions"]:
        added = unobserved.get((interaction["left"], interaction["right"]), []) + [
            reason for name in (interaction["left"], interaction["right"])
            for reason in histories.get(name, {}).get("reasons", [])]
        merge = interaction.get("textualMerge")
        current = interaction["classification"]
        changed = None
        if merge is not None and merge["status"] == "conflict" and current in {
                "independent-candidate", "unknown"}:
            changed = ("conflicting", "serialize-or-isolate")
        elif added and current == "independent-candidate":
            changed = ("unknown", "serialize-unless-stronger-evidence")
        if merge is not None:
            added.append(sentence[merge["status"]])
        added = list(dict.fromkeys(added))
        if changed is not None:
            interaction["classification"], constraint = changed
            interaction["constraints"] = sorted(
                (set(interaction["constraints"]) - {"requires-execution-contract-before-parallelism",
                                                    "serialize-unless-stronger-evidence"}) | {constraint})
            interaction["evidence"]["assuranceClass"] = 0
            interaction.pop("completenessBasis", None)
            # What changed the class comes first; the path sentences it overrules follow.
            interaction["reasons"] = added + [reason for reason in interaction["reasons"]
                                              if reason not in added]
        else:
            interaction["reasons"].extend(
                reason for reason in added if reason not in interaction["reasons"])
    counts = report["summary"]["classifications"]
    for name in counts:
        counts[name] = sum(item["classification"] == name for item in report["interactions"])
    return pairs


def analyze_git_with_provenance(value: object, *, env: dict[str, str] | None = None,
                                budget: GitCommandBudget | None = None,
                                allow_moved_base: bool = False,
                                textual_merge: bool = False) -> tuple[dict, dict]:
    """Return a report plus its separate, structured Git observation artifact.

    ``allow_moved_base`` and ``textual_merge`` are analysis options (see the module text); replay
    and the runtime leave them off.
    """
    own_environment = env is None
    excludes = user_excludes_file() if own_environment else None
    env = analysis_environment() if own_environment else env
    _require(isinstance(value, dict), "Git analysis request must be an object",
             pointer="", expected="an object")
    exact_keys(value, {"gitAnalysisRequestVersion", "repository", "baseRevision", "operations"},
               "invalid Git analysis request fields", "")
    _require(value["gitAnalysisRequestVersion"] == REQUEST_VERSION,
             "unsupported Git analysis request version", pointer="/gitAnalysisRequestVersion",
             expected="the constant " + REQUEST_VERSION)
    _require(isinstance(value["repository"], str) and value["repository"].strip(),
             "invalid repository", pointer="/repository", expected="a non-blank string")
    _require(isinstance(value["baseRevision"], str) and value["baseRevision"].strip(),
             "invalid Git revision", pointer="/baseRevision", expected="a non-blank string")
    operations = value["operations"]
    _require(isinstance(operations, list) and len(operations) >= 2,
             "at least two Git operations are required", pointer="/operations",
             expected="an array of at least two operations")
    for index, operation in enumerate(operations):
        _require(isinstance(operation, dict), "Git operations must be objects",
                 pointer=f"/operations/{index}", expected="an operation object")
    root = _repo_root(Path(value["repository"]).expanduser().resolve(), env, budget)
    base = _resolve(root, value["baseRevision"], env, budget, "/baseRevision")
    repo_id = _common_identity(root, base, env, budget)
    records, observations = [], []
    for index, operation in enumerate(operations):
        record, observation = _record(operation, repo_id, base, root, env, budget,
                                      f"/operations/{index}", moved=allow_moved_base,
                                      excludes=excludes)
        records.append(record)
        observations.append((operation["instanceId"], observation))
    histories = {identifier: observation.pop("history") for identifier, observation in observations
                 if "history" in observation}
    sources = {identifier: {name: observation.pop(name) for name in ("unobserved", "resources")}
               for identifier, observation in observations}
    if textual_merge:
        for (identifier, observation), operation in zip(observations, operations):
            histories.setdefault(identifier, {
                "reasons": [], "baseMoved": False,
                "commit": observation["resolvedSource"] if operation["source"]["kind"] == "commit" else None,
            })
    report = analyze({
        "analysisInputVersion": "0.1.0-alpha",
        "source": {"kind": "git-worktree-adapter", "description": "Stable read-only Git snapshots"},
        "operations": records,
    }, observed=True)
    report["limits"].append(
        "Git coverage is syntactic and excludes ignored files, hidden effects, and undeclared semantics."
    )
    if any(operation["source"]["kind"] == "worktree" for operation in operations):
        report["limits"].append(WORKTREE_LIMIT)
        report["limits"].append(UNOBSERVED_LIMIT)
        if own_environment:
            report["limits"].append(USER_CONFIGURATION_LIMIT)
    unobserved = _unobserved_pairs(report, sources)
    merges = []
    if histories or unobserved:
        if allow_moved_base:
            report["limits"].append(MOVED_BASE_LIMIT)
        merges = _amend(report, histories, base, root, env, budget, textual_merge, unobserved)
    report["analysisId"] = _digest({**report, "analysisId": None})
    provenance = {
        "gitAnalysisProvenanceVersion": REQUEST_VERSION,
        "reportInputDigest": report["inputDigest"],
        "repositoryId": f"sha256:{repo_id}",
        "baseCommit": base,
        "operations": [
            {
                "instanceId": identifier,
                "resolvedSource": observation["resolvedSource"],
                "snapshot": observation["snapshot"],
                "changes": [
                    {"status": status, "path": path}
                    for status, path in observation["changes"]
                ],
                "uncertainPaths": observation["uncertainPaths"],
                **{name: histories[identifier][name] for name in ("mergeBase", "baseTextualMerge")
                   if histories.get(identifier, {}).get(name) is not None},
            }
            for identifier, observation in sorted(observations, key=lambda item: item[0])
        ],
        **({"textualMerge": merges} if textual_merge else {}),
        "observationContract": "Resolved commits, read-only diff bytes, and non-ignored untracked content hashes.",
        "executionAuthorization": False,
    }
    return report, provenance


def analyze_git(value: object) -> dict:
    """Analyze stable Git snapshots and discard the separate provenance artifact."""
    return analyze_git_with_provenance(value)[0]
